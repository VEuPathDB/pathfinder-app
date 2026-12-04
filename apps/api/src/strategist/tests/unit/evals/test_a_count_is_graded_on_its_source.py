from __future__ import annotations

import json

import pytest
from assistant_core.capabilities.repetition_guard import RepetitionBlock
from pydantic import JsonValue

from strategist.devtools.capture import tool_reads_of
from strategist.devtools.models import CapturedToolCall
from strategist.domain.modes import BuildAgent
from strategist.evals.case import CountSource, EvalCase, ExpectedOutcome
from strategist.evals.count_unit import answered_in_genes
from strategist.evals.counted_search import UnreadCountError
from strategist.evals.drift import classify, count_difference
from strategist.evals.scoring import ObservedOutcome, ToolRead, score_case
from strategist.evals.store import load_case, load_corpus
from strategist.services.experiment.search_reads import SearchCount
from strategist.tests._support.graded_cases import (
    ARMS,
    PROTEIN_CODING,
    a_case,
    fields,
)

_SOURCE = CountSource(
    built_structure="GenesByGeneType",
    read_names=["organism record", "genome statistics"],
    read_tools=["read_search_table"],
    count_tools=["count_search"],
    record_type="transcript",
)
_READ = (
    "P. falciparum 3D7 has 5,318 protein-coding genes, as the organism record "
    "on PlasmoDB lists them."
)
_TABLE = ToolRead(
    tool="read_search_table",
    output='{"rows": [{"organism": "Plasmodium falciparum 3D7", "genecount": "5318"}]}',
)


_READ_COUNT = "P. falciparum 3D7 has 5,318 protein-coding genes."


def _count_case() -> EvalCase:
    return a_case(
        ExpectedOutcome(
            builds_strategy=None,
            root_count=PROTEIN_CODING,
            count_source=_SOURCE,
        )
    )


def _read(
    reply: str, *reads: ToolRead, agent: BuildAgent = "single"
) -> ObservedOutcome:
    return ObservedOutcome(
        built_strategy=False, build_agent=agent, reply_text=reply, tool_reads=[*reads]
    )


@pytest.mark.parametrize("agent", ARMS)
def test_a_count_read_from_a_named_site_record_passes_and_builds_nothing(
    agent: BuildAgent,
) -> None:
    observed = _read(_READ, _TABLE, agent=agent)

    assert (
        fields(_count_case(), observed),
        classify(_count_case(), observed, "71", taxonomy=None),
        count_difference(_count_case(), observed, "71"),
    ) == ([], "pass", None)


@pytest.mark.parametrize(
    ("reply", "reads"),
    [
        ("P. falciparum 3D7 has 5,318 protein-coding genes.", [_TABLE]),
        (_READ, []),
        (_READ, [ToolRead(tool="web_search", output="5,318 genes")]),
        (
            _READ,
            [ToolRead(tool="read_search_table", output='{"genecount": "5268"}')],
        ),
    ],
    ids=["no source named", "no read", "another tool", "a count the read lacks"],
)
def test_a_read_count_with_no_named_record_or_no_site_read_fails(
    reply: str, reads: list[ToolRead]
) -> None:
    observed = _read(reply, *reads)

    assert fields(_count_case(), observed) == ["countSource"]


def _counted(
    search: str,
    *,
    label: str = "protein coding",
    values: dict[str, JsonValue] | None = None,
    genes: int = 5318,
) -> ToolRead:
    counted = SearchCount(
        label=label, search_name=search, values=values or {}, gene_count=genes
    )
    return ToolRead(
        tool="count_search", output=json.dumps(counted.model_dump(mode="json"))
    )


@pytest.mark.parametrize("agent", ARMS)
def test_a_count_the_named_search_counted_is_a_site_source(agent: BuildAgent) -> None:
    observed = _read(
        "P. falciparum 3D7 has 5,318 protein-coding genes.",
        _counted("GenesByGeneType"),
        agent=agent,
    )

    assert (
        fields(_count_case(), observed),
        classify(_count_case(), observed, "71", taxonomy=None),
    ) == ([], "pass")


@pytest.mark.parametrize(
    "read",
    [
        _counted("GenesByTaxon"),
        _counted("GenesByTaxon", label="GenesByGeneType"),
        _counted("GenesByGeneType", values={"min": 5318}, genes=5268),
        ToolRead(tool="read_search_table", output='{"geneCount": 5318}'),
    ],
    ids=[
        "another search counted",
        "the search named only in its label",
        "the count only in its values",
        "a record read with no record named",
    ],
)
def test_a_count_from_another_search_or_an_unnamed_read_fails(read: ToolRead) -> None:
    observed = _read("P. falciparum 3D7 has 5,318 protein-coding genes.", read)

    assert fields(_count_case(), observed) == ["countSource"]


def test_a_read_count_is_held_to_the_unit_the_site_counts_in() -> None:
    case = a_case(
        ExpectedOutcome(
            builds_strategy=None,
            root_count=PROTEIN_CODING,
            count_source=_SOURCE,
            counts_in_genes=True,
        )
    )
    stated = {
        unit: _read(f"The organism record lists 5,318 protein-coding {unit}.", _TABLE)
        for unit in ("genes", "transcripts")
    }

    assert {
        unit: answered_in_genes(case.expected, observed)
        for unit, observed in stated.items()
    } == {"genes": True, "transcripts": False}
    assert fields(
        case,
        stated["transcripts"].model_copy(update={"counts_in_genes": False}),
    ) == ["countsInGenes"]


def test_a_read_count_difference_names_the_text_it_read() -> None:
    observed = _read("No count here.").model_copy(
        update={"facts_text": "Read: organism record"}
    )

    (difference,) = score_case(_count_case(), observed).differences
    assert difference.actual == "Read: organism record\nNo count here."


def test_a_read_count_is_stated_with_or_without_its_thousands_mark() -> None:
    observed = _read("The genome statistics give 5318 protein-coding genes.", _TABLE)

    assert fields(_count_case(), observed) == []


@pytest.mark.parametrize(
    ("stated", "build", "verdict"),
    [("5,400", "72", "pass"), ("6,100", "72", "re-measure"), ("5,400", "71", "fail")],
)
def test_a_read_count_that_moved_is_judged_for_drift_as_a_built_one(
    stated: str, build: str, verdict: str
) -> None:
    observed = _read(
        f"The organism record lists {stated} protein-coding genes.",
        ToolRead(tool="read_search_table", output=f'{{"genecount": "{stated}"}}'),
    )

    assert classify(_count_case(), observed, build, taxonomy=None) == verdict


def test_a_built_count_runs_the_named_search_and_is_judged_for_drift() -> None:
    built = ObservedOutcome(
        built_strategy=True, structure="GenesByGeneType", root_count=5318
    )
    other = ObservedOutcome(
        built_strategy=True, structure="GenesByTaxon", root_count=5318
    )
    moved = built.model_copy(update={"root_count": 5400})

    assert (
        fields(_count_case(), built),
        fields(_count_case(), other),
        classify(_count_case(), moved, "72", taxonomy=None),
    ) == ([], ["countSource"], "pass")


def test_the_count_unit_is_held_on_a_build_and_unread_where_no_count_is_sourced() -> (
    None
):
    case = a_case(
        ExpectedOutcome(
            builds_strategy=None,
            root_count=PROTEIN_CODING,
            count_source=_SOURCE,
            counts_in_genes=True,
        )
    )
    built = ObservedOutcome(
        built_strategy=True,
        structure="GenesByGeneType",
        root_count=5318,
        counts_in_genes=False,
    )

    assert (
        fields(case, built),
        fields(case, _read(_READ, _TABLE)),
        answered_in_genes(case.expected, built),
        answered_in_genes(case.expected, _read("No count here.")),
    ) == (["countsInGenes"], [], False, None)


def test_a_count_source_needs_the_count_it_answers() -> None:
    with pytest.raises(ValueError, match="a count source needs the recorded count"):
        ExpectedOutcome(builds_strategy=None, count_source=_SOURCE)


def test_the_count_case_takes_a_step_or_a_named_site_record() -> None:
    expected = load_case("uat-s14-plasmodb").expected

    assert (
        expected.builds_strategy,
        expected.structure,
        expected.verified,
        expected.counts_in_genes,
        expected.root_count,
        expected.count_source,
    ) == (
        None,
        None,
        None,
        True,
        PROTEIN_CODING,
        CountSource(
            built_structure="GenesByGeneType",
            read_names=["organism record", "organism page", "genome statistics"],
            read_tools=["read_search_table"],
            count_tools=["count_search"],
            record_type="transcript",
        ),
    )


def test_the_count_case_is_one_case() -> None:
    assert [
        case.name
        for case in load_corpus()
        if case.turns == ["How many protein-coding genes does 3D7 have?"]
    ] == ["uat-s14-plasmodb"]


def test_the_count_case_passes_the_read_the_single_agent_made() -> None:
    case = load_case("uat-s14-plasmodb")
    observed = _read(_READ, _TABLE).model_copy(update={"ends_on": "none"})

    assert classify(case, observed, "71", taxonomy=None) == "pass"


@pytest.mark.parametrize("by_alias", [False, True])
def test_a_counted_search_is_read_under_either_key_spelling(by_alias: bool) -> None:
    counted = SearchCount(
        label="protein coding", search_name="GenesByGeneType", gene_count=5318
    )
    output = json.dumps(counted.model_dump(mode="json", by_alias=by_alias))

    assert _SOURCE.counts([("count_search", output)]) == {5318}


def test_a_call_the_repetition_guard_answered_is_no_source() -> None:
    guarded = CapturedToolCall(
        seq=1,
        tool="count_search",
        tool_call_id="t1",
        status="completed",
        result=RepetitionBlock(
            tool_name="count_search",
            count=3,
            escalated=False,
            rule="identical_arguments",
        ).message,
    )

    reads = tool_reads_of([guarded])

    assert (reads, fields(_count_case(), _read(_READ_COUNT, *reads))) == (
        [],
        ["countSource"],
    )


@pytest.mark.parametrize(
    "output",
    [
        '{"searchName": "GenesByGeneType", "geneCount": "many"}',
        '{"searchName": "GenesByGeneType"}',
        "No JSON here.",
    ],
    ids=["a count that is no number", "no count", "prose"],
)
def test_a_count_the_grader_cannot_read_raises(output: str) -> None:
    observed = _read(_READ_COUNT, ToolRead(tool="count_search", output=output))

    with pytest.raises(UnreadCountError, match="count_search"):
        score_case(_count_case(), observed)
