from strategist.domain.caveats import Caveat
from strategist.domain.removal_facts import RemovalFact
from strategist.domain.turn_facts import SavedSetFact, StepFact, TurnFacts
from strategist.domain.zero_combine import ZeroCombineCaveat

_JOINED = StepFact(
    step_id="step_join",
    display_name="Signal peptides without fungal orthologs",
    count=498,
    removals=[
        RemovalFact(
            input_name="Predicted signal peptide in P. falciparum 3D7",
            input_count=649,
            removed=151,
        )
    ],
)


def test_a_combine_row_names_its_step_and_no_operator() -> None:
    stored = StepFact.model_validate(
        {
            "stepId": "step_join",
            "displayName": "Signal peptides without fungal orthologs",
            "operator": "INTERSECT",
            "count": 498,
        }
    )

    assert stored.lines() == ["Signal peptides without fungal orthologs: 498 genes"]


def test_a_step_row_carries_the_words_it_shows() -> None:
    shown = _JOINED.model_dump(by_alias=True, mode="json")

    assert (shown["countText"], shown["removalLines"]) == (
        "498 genes",
        [
            (
                "Removed 151 of the 649 genes in "
                "Predicted signal peptide in P. falciparum 3D7"
            )
        ],
    )


def test_a_step_counted_before_the_edit_says_both_counts() -> None:
    edited = _JOINED.model_copy(update={"count_before": 375})

    assert edited.model_dump(by_alias=True)["countText"] == (
        "498 genes, 375 genes before this turn's edit"
    )


def test_the_facts_carry_the_result_and_size_words() -> None:
    facts = TurnFacts(steps=[_JOINED], root_count=498, root_count_before=375)
    shown = facts.model_dump(by_alias=True, mode="json")

    assert (shown["resultText"], shown["sizeText"]) == (
        "Result: 498 genes, 375 genes before this turn's edit",
        "498 genes",
    )


def test_a_saved_set_carries_its_line() -> None:
    saved = SavedSetFact(kind="gene_set", name="secreted", count=12)

    assert saved.model_dump(by_alias=True)["text"] == (
        "Saved gene set secreted, 12 genes"
    )


def test_the_summary_label_counts_its_caveats_in_words() -> None:
    caveat = ZeroCombineCaveat(
        operator="INTERSECT",
        inside="a",
        inside_count=3,
        outside="b",
        outside_count=4,
        all_among=False,
    )
    held: list[list[Caveat]] = [[], [caveat], [caveat, caveat]]
    shown = [
        TurnFacts(caveats=caveats).model_dump(by_alias=True)["caveatsText"]
        for caveats in held
    ]

    assert shown == [None, "1 caveat", "2 caveats"]
