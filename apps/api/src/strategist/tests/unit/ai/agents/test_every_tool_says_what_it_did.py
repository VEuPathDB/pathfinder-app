from __future__ import annotations

import pytest
from pydantic import JsonValue

from strategist.ai.agents.tool_declarations import (
    TOOL_DECLARATIONS,
    TOOL_WORDS,
    joined,
)
from strategist.ai.agents.tool_effect import ToolDeclaration, ToolEffect
from strategist.ai.agents.tool_reads import READ_TOOLS
from strategist.domain.work_lines import ToolWords, WorkCall, WorkLines
from strategist.tests._support.tool_names import served_tool_names, tool_parameters


def _calls(tool: str, *args: dict[str, JsonValue]) -> list[WorkCall]:
    words = TOOL_WORDS[tool]
    return [
        WorkCall(
            call_id=f"c{index}",
            role=TOOL_DECLARATIONS[tool].effect.role,
            words=words,
            target=words.target_of(given),
            status="ok",
        )
        for index, given in enumerate(args)
    ]


def _facts(calls: list[WorkCall]) -> list[str]:
    return [line.action for line in WorkLines.of(calls).lines]


def test_the_words_are_plain_ascii_with_no_digit() -> None:
    said = [
        word
        for words in TOOL_WORDS.values()
        for word in (words.verb, words.one, words.noun, words.many, words.base)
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


def test_the_lookups_before_a_build_say_what_each_read() -> None:
    lookups = [
        *_calls("get_record_types", {}),
        *_calls("search_for_searches", {"query": "a"}, {"query": "b"}, {"query": "c"}),
        *_calls("list_transforms", {}),
        *_calls(
            "get_search_overview",
            {"search_name": "GenesWithSignalPeptide"},
            {"search_name": "GenesByTaxon"},
            {"search_name": "GenesByOrthologPattern"},
        ),
        *_calls("lookup_phyletic_codes", {"query": "Fungi"}),
    ]
    numbered = [
        call.model_copy(update={"call_id": f"l{index}"})
        for index, call in enumerate(lookups)
    ]
    build = _calls("build_strategy", {})[0].model_copy(update={"call_id": "b"})

    assert [line.lookups for line in WorkLines.of([*numbered, build]).lines] == [
        (
            "read the record types, ran 3 search lookups, read the transform searches, "
            "read the details of 3 searches, looked up species codes for a taxon"
        )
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


def test_a_repeated_check_of_one_gene_counts_one_gene_model() -> None:
    checks = _calls(
        "audit_gene_length", {"gene": "PF3D7_0100100"}, {"gene": "PF3D7_0100100"}
    )

    assert _facts(checks) == ["Checked 1 gene model"]


def test_every_lookup_names_the_arguments_that_pick_its_target() -> None:
    held = tool_parameters()

    assert [
        (name, declared.words.by)
        for name, declared in TOOL_DECLARATIONS.items()
        if declared.effect.role == "lookup"
        and (
            declared.words.by is None
            or (name in held and not set(declared.words.by) <= held[name])
        )
    ] == []


def test_the_join_refuses_a_tool_declared_twice() -> None:
    with pytest.raises(ValueError, match="Declared twice: read_gene_record"):
        joined(READ_TOOLS, {"read_gene_record": READ_TOOLS["read_gene_record"]})


def test_every_tool_with_a_line_says_what_it_is_doing() -> None:
    assert [
        name
        for name, declared in TOOL_DECLARATIONS.items()
        if declared.effect.role != "ask" and not declared.words.doing
    ] == []


def test_a_lookup_without_its_doing_words_is_refused() -> None:
    with pytest.raises(ValueError, match="says what it is doing"):
        ToolDeclaration(
            effect=ToolEffect.READS,
            words=ToolWords(
                verb="Read", one="a set", noun="set", many="sets", base="Read"
            ),
        )


def test_an_action_without_its_doing_words_is_refused() -> None:
    with pytest.raises(ValueError, match="says what it is doing"):
        ToolDeclaration(
            effect=ToolEffect.WRITES,
            words=ToolWords(verb="Saved", one="a set", noun="set", many="sets"),
        )


def test_every_declaration_names_its_base_form() -> None:
    assert [
        name for name, declared in TOOL_DECLARATIONS.items() if not declared.words.base
    ] == []


def test_a_declaration_without_its_base_form_is_refused() -> None:
    with pytest.raises(ValueError, match="base form"):
        ToolDeclaration(
            effect=ToolEffect.WRITES,
            words=ToolWords(
                verb="Saved", one="a set", noun="set", many="sets", doing="Saving"
            ),
        )


def test_a_missed_call_reads_in_its_base_form() -> None:
    declined = _calls("delete_step", {"step_id": "s2"})[0].model_copy(
        update={"status": "declined"}
    )

    assert [(line.action, line.result) for line in WorkLines.of([declined]).lines] == [
        ("Remove a step", "Declined")
    ]


def test_a_named_target_is_an_argument_the_tool_takes() -> None:
    held = tool_parameters()

    assert [
        (name, declared.words.named_by)
        for name, declared in TOOL_DECLARATIONS.items()
        if declared.words.named_by is not None
        and name in held
        and declared.words.named_by not in held[name]
    ] == []


def test_research_searches_are_targeted_by_their_query() -> None:
    assert {name: TOOL_WORDS[name].by for name in served_tool_names()} == {
        "research_web_search": ("query",),
        "research_literature_search": ("query",),
    }
