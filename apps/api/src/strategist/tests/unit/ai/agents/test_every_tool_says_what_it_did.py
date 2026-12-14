from __future__ import annotations

import pytest

from strategist.ai.agents.tool_declarations import (
    TOOL_DECLARATIONS,
    TOOL_WORDS,
    joined,
)
from strategist.ai.agents.tool_effect import ToolDeclaration, ToolEffect
from strategist.ai.agents.tool_reads import READ_TOOLS
from strategist.domain.work_lines import ToolWords, WorkCall, WorkLines
from strategist.tests._support.tool_names import tool_parameters


def _calls(tool: str, count: int = 1) -> list[WorkCall]:
    return [
        WorkCall(call_id=f"c{index}", words=TOOL_WORDS[tool], status="ok")
        for index in range(count)
    ]


def _facts(calls: list[WorkCall]) -> list[str]:
    return [line.action for line in WorkLines.of(calls).lines]


def test_the_words_are_plain_ascii_with_no_digit() -> None:
    said = [
        word
        for words in TOOL_WORDS.values()
        for word in (words.verb, words.one, words.doing, words.base)
    ]

    assert [w for w in said if not w.isascii() or any(c.isdigit() for c in w)] == []


def test_each_read_of_the_strategy_is_its_own_line() -> None:
    assert _facts(_calls("get_strategy", 2)) == [
        "Read the strategy",
        "Read the strategy",
    ]


def test_a_gene_set_and_the_list_read_apart() -> None:
    assert [
        *_facts(_calls("read_gene_set")),
        *_facts(_calls("list_gene_sets")),
    ] == ["Read a gene set", "Listed your gene sets"]


def test_draft_tools_say_what_they_did() -> None:
    assert [
        *_facts(_calls("probe_search")),
        *_facts(_calls("combine_drafts")),
        *_facts(_calls("diff_steps")),
        *_facts(_calls("commit_strategy")),
    ] == [
        "Checked searches",
        "Combined steps",
        "Compared gene sets",
        "Saved the strategy",
    ]


def test_the_reads_before_a_build_each_say_what_they_read() -> None:
    tools = [
        "list_columns",
        "search_for_searches",
        "read_records",
        "get_search_overview",
        "get_parameter_options",
        "lookup_phyletic_codes",
        "build_strategy",
    ]
    calls = [
        call.model_copy(update={"call_id": f"c{index}"})
        for index, tool in enumerate(tools)
        for call in _calls(tool)
    ]

    assert _facts(calls) == [
        "Listed the columns of records or a step",
        "Searched available searches",
        "Read records",
        "Read the details of a search",
        "Read the parameters of a search",
        "Looked up species codes for a taxon",
        "Built the strategy",
    ]


def test_web_and_literature_searches_each_keep_a_line() -> None:
    assert [
        *_facts(_calls("research_web_search", 2)),
        *_facts(_calls("research_literature_search")),
        *_facts(_calls("research_read_paper")),
    ] == [
        "Ran a web search",
        "Ran a web search",
        "Ran a literature search",
        "Read a paper",
    ]


def test_each_check_of_a_gene_model_is_its_own_line() -> None:
    assert _facts(_calls("audit_gene_length", 2)) == [
        "Checked a gene model",
        "Checked a gene model",
    ]


def test_each_result_read_is_its_own_line() -> None:
    assert [
        *_facts(_calls("read_records", 2)),
        *_facts(_calls("run_enrichment")),
    ] == ["Read records", "Read records", "Ran an enrichment"]


def test_the_join_refuses_a_tool_declared_twice() -> None:
    with pytest.raises(ValueError, match="Declared twice: read_genes"):
        joined(READ_TOOLS, {"read_genes": READ_TOOLS["read_genes"]})


def test_every_tool_with_a_line_says_what_it_is_doing() -> None:
    assert [
        name
        for name, declared in TOOL_DECLARATIONS.items()
        if declared.effect.draws_a_line and not declared.words.doing
    ] == []


def test_a_lookup_without_its_doing_words_is_refused() -> None:
    with pytest.raises(ValueError, match="says what it is doing"):
        ToolDeclaration(
            effect=ToolEffect.READS,
            words=ToolWords(verb="Read", one="a set", base="Read"),
        )


def test_an_action_without_its_doing_words_is_refused() -> None:
    with pytest.raises(ValueError, match="says what it is doing"):
        ToolDeclaration(
            effect=ToolEffect.WRITES,
            words=ToolWords(verb="Saved", one="a set"),
        )


def test_every_declaration_names_its_base_form() -> None:
    assert [
        name for name, declared in TOOL_DECLARATIONS.items() if not declared.words.base
    ] == []


def test_a_declaration_without_its_base_form_is_refused() -> None:
    with pytest.raises(ValueError, match="base form"):
        ToolDeclaration(
            effect=ToolEffect.WRITES,
            words=ToolWords(verb="Saved", one="a set", doing="Saving"),
        )


def test_a_missed_call_reads_in_its_base_form() -> None:
    declined = _calls("delete_step")[0].model_copy(update={"status": "declined"})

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
        and declared.words.named_by.split(".", 1)[0] not in held[name]
    ] == []
