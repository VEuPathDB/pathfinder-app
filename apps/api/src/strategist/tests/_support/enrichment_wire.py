from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

import httpx
import respx
from pydantic import BaseModel, ConfigDict, Field, JsonValue
from veupathdb.auth_context import veupathdb_auth_token_ctx
from veupathdb.wdk import get_site

from strategist.tests._support.qa_recording import SUITE_WDK_STORE, qa_recording

SITE = "plasmodb"
P3D7 = "Plasmodium falciparum 3D7"


class _Wire(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    def sent(self) -> JsonValue:
        return self.model_dump(by_alias=True, mode="json", exclude_unset=True)


class _Parameter(_Wire):
    name: str
    vocabulary: list[list[str | None]] | None = None


class _SearchData(_Wire):
    parameters: list[_Parameter]


class _Form(_Wire):
    search_data: _SearchData = Field(alias="searchData")

    def offering(self, organisms: tuple[str, ...]) -> _Form:
        vocabulary = [[name, name, None] for name in organisms]
        parameters = [
            p.model_copy(update={"vocabulary": vocabulary})
            if p.name == "organism"
            else p
            for p in self.search_data.parameters
        ]
        return self.model_copy(
            update={
                "search_data": self.search_data.model_copy(
                    update={"parameters": parameters}
                )
            }
        )


class _Created(_Wire):
    analysis_id: int = Field(alias="analysisId")


class _Analysis(_Wire):
    analysis_name: str = Field(alias="analysisName")
    ontology: str | None = None
    created: _Created
    result: dict[str, JsonValue]


class _Recording(_Wire):
    step_id: int = Field(alias="stepId")
    user_id: int = Field(alias="userId")
    forms: dict[str, _Form]
    step_count: dict[str, JsonValue] = Field(alias="stepCount")
    analyses: list[_Analysis]


class AskedAnalysis(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    analysis_name: str = Field(alias="analysisName")
    parameters: dict[str, str] = Field(default_factory=dict)


class _ReportConfig(BaseModel):
    attributes: list[str] = Field(default_factory=list)


class _Report(BaseModel):
    report_config: _ReportConfig = Field(alias="reportConfig")


@dataclass
class EnrichmentWire:
    step_id: int
    created: list[AskedAnalysis] = field(default_factory=list)
    held: dict[int, dict[str, JsonValue]] = field(default_factory=dict)


def _gene_records(genes: dict[str, int]) -> dict[str, JsonValue]:
    records: list[JsonValue] = [
        {
            "id": [{"name": "source_id", "value": f"G{organism[:4]}{n:05d}.1"}],
            "attributes": {
                "gene_source_id": f"G{organism[:4]}{n:05d}",
                "organism": f"<i>{organism}</i>",
            },
        }
        for organism, count in genes.items()
        for n in range(count)
    ]
    return {"meta": {"totalCount": len(records)}, "records": records}


def recording() -> _Recording:
    path = qa_recording(SUITE_WDK_STORE / "enrichment_on_a_plasmodb_step.json")
    return _Recording.model_validate_json(path.read_text())


def _instance(held: _Recording, asked: AskedAnalysis) -> _Analysis:
    ontology = asked.parameters.get("goAssociationsOntologies")
    return next(
        a
        for a in held.analyses
        if a.analysis_name == asked.analysis_name
        and (ontology is None or ontology.strip('"') == a.ontology)
    )


@contextmanager
def recorded_enrichment(
    organisms: tuple[str, ...] = (P3D7,),
    genes: dict[str, int] | None = None,
) -> Iterator[EnrichmentWire]:
    held = recording()
    site = get_site(SITE)
    steps = f"{site.service_url}/users/{held.user_id}/steps/{held.step_id}"
    wire = EnrichmentWire(step_id=held.step_id)
    by_id = {a.created.analysis_id: a for a in held.analyses}

    def create(request: httpx.Request) -> httpx.Response:
        asked = AskedAnalysis.model_validate_json(request.content)
        wire.created.append(asked)
        created = _instance(held, asked).created
        wire.held[created.analysis_id] = {
            "analysisId": created.analysis_id,
            "stepId": held.step_id,
            "analysisName": asked.analysis_name,
            "displayName": "Gene Ontology Enrichment",
            "parameters": dict(asked.parameters),
            "status": "COMPLETE",
        }
        return httpx.Response(200, json=created.sent())

    def instance(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=wire.held[int(request.url.path.split("/")[-1])])

    def report(request: httpx.Request) -> httpx.Response:
        asked = _Report.model_validate_json(request.content).report_config
        if "organism" in asked.attributes:
            return httpx.Response(200, json=_gene_records(genes or {P3D7: 80}))
        return httpx.Response(200, json=held.step_count)

    def result(request: httpx.Request) -> httpx.Response:
        analysis_id = int(request.url.path.split("/")[-2])
        return httpx.Response(200, json=by_id[analysis_id].result)

    token = veupathdb_auth_token_ctx.set("a-registered-token")
    try:
        with respx.mock(assert_all_mocked=True, assert_all_called=False) as router:
            router.get(f"{site.web_base_url}/app").mock(
                return_value=httpx.Response(200)
            )
            router.get(f"{site.service_url}/users/current").mock(
                return_value=httpx.Response(
                    200, json={"id": held.user_id, "isGuest": False}
                )
            )
            router.post(f"{steps}/reports/standard").mock(side_effect=report)
            router.get(f"{steps}/analyses").mock(
                side_effect=lambda _: httpx.Response(
                    200,
                    json=[
                        {"analysisId": key, "displayName": h["displayName"]}
                        for key, h in wire.held.items()
                    ],
                )
            )
            router.get(url__regex=rf"{steps}/analyses/\d+$").mock(side_effect=instance)
            for name, form in held.forms.items():
                router.get(f"{steps}/analysis-types/{name}").mock(
                    return_value=httpx.Response(
                        200, json=form.offering(organisms).sent()
                    )
                )
            router.post(f"{steps}/analyses").mock(side_effect=create)
            router.post(url__regex=rf"{steps}/analyses/\d+/result$").mock(
                return_value=httpx.Response(202, json={"status": "RUNNING"})
            )
            router.get(url__regex=rf"{steps}/analyses/\d+/result/status$").mock(
                return_value=httpx.Response(200, json={"status": "COMPLETE"})
            )
            router.get(url__regex=rf"{steps}/analyses/\d+/result$").mock(
                side_effect=result
            )
            yield wire
    finally:
        veupathdb_auth_token_ctx.reset(token)
