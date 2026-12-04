from __future__ import annotations

import inspect
from typing import Any

import pytest
from pydantic_ai import Tool
from veupathdb_mcp import MAX_CALL_SECONDS_META_KEY
from veupathdb_mcp.server import TOOLS

from strategist.ai.tools.standalone import control_sets, gene
from strategist.ai.tools.standalone.catalog import (
    list_transforms,
    lookup_phyletic_codes,
)
from strategist.ai.tools.standalone.control_sets import build_control_set
from strategist.services.experiment.control_sourcing import ResolvedControls
from strategist.tests._support.database import detached_session
from strategist.tests._support.orthomcl_record_classes import (
    serve_orthomcl_record_classes,
)
from strategist.tests._support.run_context import lead_run_context

from .conftest import agent_run_context


def _arguments(tool: Tool[Any]) -> tuple[set[str], set[str]]:
    schema = tool.function_schema.json_schema
    return set(schema["properties"]), set(schema.get("required", []))


def test_the_transform_listing_reads_the_plans_classes_and_takes_none() -> None:
    assert _arguments(Tool(list_transforms)) == (set(), set())


@pytest.mark.parametrize(
    ("site_id", "read_under"), [("plasmodb", "transcript"), ("orthomcl", "")]
)
async def test_the_phyletic_tree_is_read_under_the_class_the_site_lists_it(
    monkeypatch: pytest.MonkeyPatch, site_id: str, read_under: str
) -> None:
    if site_id == "orthomcl":
        serve_orthomcl_record_classes(monkeypatch)
    asked: list[str] = []

    async def _lookup(_site_id: str, record_type: str, _query: str) -> dict[str, Any]:
        asked.append(record_type)
        return {"matches": [], "total": 0}

    monkeypatch.setattr("veupathdb_mcp.catalog.lookup_phyletic_codes", _lookup)

    await lookup_phyletic_codes(agent_run_context(site_id=site_id), "human")

    assert asked == [read_under]


def test_one_send_of_the_read_fits_in_the_served_tools_whole_call() -> None:
    [whole_call] = [
        meta[MAX_CALL_SECONDS_META_KEY]
        for row in TOOLS
        if row.fn.__name__ == "resolve_gene_ids_to_records"
        and (meta := row.meta) is not None
    ]

    assert (gene.RESOLVE_SEND_SECONDS, whole_call >= gene.RESOLVE_SEND_SECONDS) == (
        120,
        True,
    )


async def test_controls_on_orthomcl_are_read_as_proteins(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[str] = []

    async def _validate(
        _site_id: str, gene_ids: list[str], *, record_type: str
    ) -> ResolvedControls:
        asked.append(record_type)
        return ResolvedControls(valid_ids=gene_ids)

    async def _refuse(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError

    monkeypatch.setattr(control_sets, "validate_control_ids", _validate)
    monkeypatch.setattr(control_sets, "create_control_set", _refuse)

    with pytest.raises(RuntimeError):
        await build_control_set(
            lead_run_context(site_id="orthomcl", db_session_factory=detached_session),
            name="mammal proteins",
            positive_ids=["hsap|ENSP00000216951"],
        )

    assert asked == ["sequence", "sequence"]


def test_the_phyletic_lookup_names_its_use_on_either_kind_of_site() -> None:
    doc = " ".join((inspect.getdoc(lookup_phyletic_codes) or "").split())

    assert "included_species or excluded_species" in doc
    assert "one string with the codes separated by commas" in doc
    assert "phyletic_expression" in doc
    assert "genomes" in doc
    assert "species" in doc
    assert "under the record type the site lists that search under" in doc
