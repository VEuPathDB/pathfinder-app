from __future__ import annotations

from strategist.ai.single.descriptions import CONSULT_DESCRIPTION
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
        "A question that compares counts is probed with probe_search and changes no "
        "step."
    ) in text
    assert "two strains" not in text


def test_where_an_organisms_genes_live_is_read_from_the_site_map() -> None:
    text = _flat(SINGLE_INSTRUCTIONS)

    assert "on the VEuPathDB site" not in text
    assert (
        "Genes of an organism this site does not hold are on another site "
        "(see The sites)."
    ) in text


def test_orthologs_in_a_genome_the_site_does_not_hold_are_found_here() -> None:
    text = _flat(SINGLE_INSTRUCTIONS)

    assert "meet only through an ortholog transform" not in text
    assert (
        "The ortholog transform (see Transforms in Site catalog) reaches only "
        "organisms held here."
    ) in text
    assert (
        "GenesByOrthologPattern finds genes here with or without orthologs in any "
        "OrthoMCL genome, held here or not."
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
        "A gene belongs to one organism, so two organisms' lists never join directly",
        "Never stand a text search in for it.",
        "writes it from codes found with lookup_phyletic_codes; never write one by hand",
    ]

    assert [fact for fact in facts if fact not in text] == []


def test_impossible_actions_build_no_strategy() -> None:
    text = _flat(SINGLE_INSTRUCTIONS)
    refuse = (
        "If the requested action or capability is impossible as asked, "
        "refuse without building or exporting a substitute, and offer what you "
        "can do instead."
    )

    assert refuse in text
    assert "never build a partial workaround." in text
    assert text.index(refuse) < text.index("Otherwise deliver a result")
    assert "WDK" not in text.split("## Vocabulary")[0]


def test_mid_turn_tool_unlocking_is_stated() -> None:
    text = _flat(SINGLE_INSTRUCTIONS)
    facts = [
        "Some tools unlock mid-turn after a prerequisite runs:",
        "opening a study analysis unlocks filtering, preview, compute, PCA, and combinable step export;",
        "building a strategy or controls unlocks their follow-ups. Run the prerequisite first.",
    ]

    assert [fact for fact in facts if fact not in text] == []


def test_clarifying_question_policy_guides_open_forks_without_blocking_defaults() -> (
    None
):
    text = _flat(SINGLE_INSTRUCTIONS)
    tools_section = text.split("## How a turn goes")[0]
    assert "consult_user" in tools_section
    assert "asking only when nothing sensible can be built" not in text
    for phrase in (
        "Clarifying questions:",
        "investigate cheap facts yourself",
        "materially different strategies",
        "recommended default on each",
        "build straight through without asking",
        "Never re-ask once answered or skipped",
    ):
        assert phrase in text

    consult = _flat(CONSULT_DESCRIPTION)
    assert "a value with no sensible default" not in consult
    assert "cannot go on without" not in consult
    for phrase in (
        "materially different strategies",
        "Check the site catalog first",
        "recommended default",
        "Do not use this when the request is already clear",
    ):
        assert phrase in consult


def test_paralog_count_guidance_covers_single_copy_and_orthomcl_split() -> None:
    text = _flat(SINGLE_INSTRUCTIONS)

    assert "GenesByParalogCount" in text
    assert "0 paralogs = single-copy" in text
    assert "off-site copy profiles live on OrthoMCL" in text
