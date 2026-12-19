from __future__ import annotations

import pytest
from veupathdb.domain.strategy import CombineOp

from strategist.domain.eda_parts import VolcanoCut
from strategist.domain.strategy.operational_spec import (
    AnalysisCut,
    Criterion,
    OperationalSpec,
    SpecStructure,
    StructureNode,
)
from strategist.domain.strategy.reading_plan import (
    OfferedReading,
    OntoStrategy,
    picked_plan_text,
    plan_lines,
    reading_shape_refusal,
)

from ._builders import spec_joined, spec_leaf

_UP = Criterion(
    id="up",
    text="Genes higher in normal than in febrile",
    analysis_cut=AnalysisCut(
        volcano=VolcanoCut(
            effect_size_threshold=1.0,
            significance_threshold=0.05,
            effect_direction="upOnly",
        ),
        analysis_id="analysis",
        step_digest="digest",
    ),
)
_PEPTIDE = Criterion(
    id="peptide",
    text="peptide",
    search_name="GenesWithSignalPeptide",
    search_display_name="Signal Peptide Prediction",
)
_CUT_WORDS = (
    "volcano effect_size_threshold=1.0, significance_threshold=0.05, "
    "effect_direction=upOnly."
)
_REFUSED = (
    "The analysis cut up is the plan's only search, or the right input of the "
    "plan's top combine in a plan without onto_strategy: its step joins the "
    "result of the other searches. Plans that work: up alone, joined to the "
    "thread's strategy with onto_strategy when the thread holds one; the other "
    "searches combined at the top with up on the right by INTERSECT, UNION or "
    "MINUS, without onto_strategy."
)


def _leaves(node: StructureNode) -> list[str]:
    if node.kind == "leaf":
        return [node.named_criterion]
    return [name for child in node.inputs for name in _leaves(child)]


def _line(root: StructureNode, onto: CombineOp | None, *criteria: Criterion) -> str:
    spec = OperationalSpec(criteria=list(criteria), structure=SpecStructure(root=root))
    [line] = [line for line in plan_lines(spec, onto) if line.startswith("- up:")]
    return line


@pytest.mark.parametrize(
    ("root", "onto"),
    [
        (spec_leaf("up"), None),
        (spec_leaf("up"), CombineOp.INTERSECT),
        (spec_joined(CombineOp.MINUS, spec_leaf("peptide"), spec_leaf("up")), None),
        (
            spec_joined(
                CombineOp.UNION, spec_leaf("peptide"), spec_leaf("a"), spec_leaf("up")
            ),
            None,
        ),
    ],
)
def test_a_cut_alone_or_on_the_right_of_the_top_combine_is_a_plan(
    root: StructureNode, onto: CombineOp | None
) -> None:
    names = sorted(_leaves(root))

    assert [reading_shape_refusal(root, names, onto=onto, cut="up")] == [None]


@pytest.mark.parametrize(
    ("root", "onto"),
    [
        (spec_joined(CombineOp.MINUS, spec_leaf("up"), spec_leaf("peptide")), None),
        (
            spec_joined(
                CombineOp.INTERSECT,
                spec_joined(CombineOp.UNION, spec_leaf("peptide"), spec_leaf("up")),
                spec_leaf("a"),
            ),
            None,
        ),
        (
            spec_joined(CombineOp.INTERSECT, spec_leaf("peptide"), spec_leaf("up")),
            CombineOp.UNION,
        ),
    ],
)
def test_a_cut_anywhere_else_is_refused_with_the_plans_that_work(
    root: StructureNode, onto: CombineOp | None
) -> None:
    names = sorted(_leaves(root))

    assert reading_shape_refusal(root, names, onto=onto, cut="up") == _REFUSED


def test_a_cut_alone_is_placed_with_no_placement() -> None:
    assert _line(spec_leaf("up"), None, _UP) == (
        "- up: Genes higher in normal than in febrile, the open study analysis. "
        f"Place it with export_de_genes, no placement, and {_CUT_WORDS}"
    )


def test_a_cut_alone_onto_the_strategy_is_placed_beside_its_root() -> None:
    assert _line(spec_leaf("up"), CombineOp.INTERSECT, _UP) == (
        "- up: Genes higher in normal than in febrile, the open study analysis. "
        "Place it with export_de_genes, placement beside_root with operator "
        f"INTERSECT, and {_CUT_WORDS}"
    )


def test_a_cut_on_the_right_is_placed_after_the_other_searches() -> None:
    root = spec_joined(CombineOp.INTERSECT, spec_leaf("peptide"), spec_leaf("up"))

    assert _line(root, None, _PEPTIDE, _UP) == (
        "- up: Genes higher in normal than in febrile, the open study analysis. "
        "Once the plan's other searches are built, place it with export_de_genes, "
        f"placement beside_root with operator INTERSECT, and {_CUT_WORDS}"
    )


def test_a_cut_alone_onto_the_strategy_asks_for_no_second_combine() -> None:
    offered = OfferedReading(
        label="up",
        plan="Genes higher in normal than in febrile",
        gene_count=12,
        spec=OperationalSpec(
            criteria=[_UP], structure=SpecStructure(root=spec_leaf("up"))
        ),
        onto=OntoStrategy(
            operator=CombineOp.INTERSECT, root_step_id="s9", root_revision="r1"
        ),
    )

    opening = (
        "The researcher picked this plan, which Explore proposed. Build it onto the "
        "strategy the thread holds and keep every step it has: its one search is "
        "the open study analysis, and the export_study_subset or export_de_genes call below joins it to "
        "the root step s9 by INTERSECT, the root as the primary input. Make no "
        "other combine. Change it only where the site disagrees:"
    )
    placed = (
        "- up: Genes higher in normal than in febrile, the open study analysis. "
        "Place it with export_de_genes, placement beside_root with operator "
        f"INTERSECT, and {_CUT_WORDS}"
    )

    assert picked_plan_text(offered, "s9").splitlines() == [
        opening,
        placed,
        "- structure: the current strategy INTERSECT up",
    ]
