from __future__ import annotations

from pydantic import JsonValue

from strategist.ai.agents.tool_declarations import TOOL_DECLARATIONS, TOOL_WORDS
from strategist.domain.work_lines import WorkCall, WorkLines


def _calls(tool: str, *args: dict[str, JsonValue]) -> list[WorkCall]:
    words = TOOL_WORDS[tool]
    return [
        WorkCall(
            call_id=f"c{index}",
            role=TOOL_DECLARATIONS[tool].effect.role,
            words=words,
            target=words.target_of(f"c{index}", dict(given)),
            status="ok",
        )
        for index, given in enumerate(args)
    ]


def _facts(calls: list[WorkCall]) -> list[str]:
    return [line.facts for line in WorkLines.of(calls).lines]


def test_the_words_are_plain_ascii_with_no_digit() -> None:
    said = [
        word
        for words in TOOL_WORDS.values()
        for word in (words.verb, words.one, words.noun, words.many)
    ]

    assert [w for w in said if not w.isascii() or any(c.isdigit() for c in w)] == []


def test_two_reads_of_the_strategy_read_it_once() -> None:
    reads = _calls("get_strategy", {}, {"summary_only": True})

    assert _facts(reads) == ["Read the strategy"]


def test_two_reads_of_one_gene_record_count_one_record() -> None:
    reads = _calls(
        "read_gene_record",
        {"gene_id": "PF3D7_0100100"},
        {"gene_id": "PF3D7_0100100"},
        {"gene_id": "PF3D7_0200200"},
    )

    assert _facts(reads) == ["Read 2 gene records"]


def test_a_gene_set_its_genes_and_the_list_read_apart() -> None:
    sets: list[dict[str, JsonValue]] = [{"gene_set_id": "a"}, {"gene_set_id": "b"}]

    assert [
        _facts(_calls("read_gene_set", *sets)),
        _facts(_calls("read_gene_ids_from_gene_set", *sets)),
        _facts(_calls("list_gene_sets", {}, {})),
    ] == [
        ["Read 2 gene sets"],
        ["Read the genes of 2 gene sets"],
        ["Listed your gene sets"],
    ]


def test_search_lookups_before_a_build_read_as_searches() -> None:
    lookups = _calls(
        "search_for_searches",
        {"query": "a"},
        {"query": "b"},
        {"query": "c"},
        {"query": "d"},
    )
    build = _calls("build_strategy", {})[0].model_copy(update={"call_id": "b"})

    assert [line.lookups for line in WorkLines.of([*lookups, build]).lines] == [
        "looked up 4 searches"
    ]


def test_parameter_reads_name_the_parameters_of_their_searches() -> None:
    reads = _calls(
        "get_parameter_options",
        {"search_name": "GenesByTaxon"},
        {"search_name": "GenesByGoTerm"},
    )

    assert _facts(reads) == ["Read the parameters of 2 searches"]


def test_web_and_literature_searches_say_how_many_ran() -> None:
    web = _calls("research_web_search", {"query": "a"}, {"query": "b"}, {"query": "c"})
    papers = _calls("research_literature_search", {"query": "a"}, {"query": "b"})

    assert [_facts(web), _facts(papers)] == [
        ["Ran 3 web searches"],
        ["Ran 2 literature searches"],
    ]


def test_two_checks_of_the_strategy_check_it_once() -> None:
    assert _facts(_calls("check_strategy", {}, {})) == ["Checked the strategy"]
