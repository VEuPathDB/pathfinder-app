from __future__ import annotations

from strategist.ai.single.instructions import SINGLE_INSTRUCTIONS


def _flat(text: str) -> str:
    return " ".join(text.split())


def test_the_ortholog_transform_is_stated_as_what_it_returns() -> None:
    text = _flat(SINGLE_INSTRUCTIONS)

    assert "transform back" not in text
    assert (
        "returns the genes of the organisms it is set to that are orthologs, or "
        "paralogs, of its input genes"
    ) in text


def test_orthologs_that_keep_the_source_organism_are_stated_as_a_fact() -> None:
    text = _flat(SINGLE_INSTRUCTIONS)
    facts = [
        'Genes "with (syntenic) orthologs in Y" are input-organism genes',
        (
            "Y's result transformed back, same settings, holds them and paralogs "
            "outside the input, which INTERSECT with it drops;"
        ),
        "a whole-genome input has none.",
        '"Their orthologs in Y" are Y genes.',
    ]

    assert [fact for fact in facts if fact not in text] == []
    assert "only an INTERSECT with the input" not in text


def test_the_count_compare_rule_lists_no_examples() -> None:
    text = _flat(SINGLE_INSTRUCTIONS)

    assert (
        "A question that compares counts is counted with count_search and changes no "
        "step."
    ) in text
    assert "two strains" not in text


def test_where_an_organism_lives_is_read_from_the_site_map() -> None:
    text = _flat(SINGLE_INSTRUCTIONS)

    assert "on the VEuPathDB site" not in text
    assert (
        "An organism this site does not hold is on another site (see The sites)."
    ) in text


def test_any_tool_that_meets_a_missing_organism_gives_the_route() -> None:
    text = _flat(SINGLE_INSTRUCTIONS)

    assert "A write tool that meets one" not in text
    assert (
        "A tool that meets one links a new conversation there: pass that route on."
    ) in text


def test_the_organism_and_phyletic_facts_stay() -> None:
    text = _flat(SINGLE_INSTRUCTIONS)
    facts = [
        "A gene belongs to one organism.",
        "genes of two organisms meet only through an ortholog transform",
        "Never stand a text search in for it.",
        "writes it from codes found with lookup_phyletic_codes; never write one by hand",
    ]

    assert [fact for fact in facts if fact not in text] == []
