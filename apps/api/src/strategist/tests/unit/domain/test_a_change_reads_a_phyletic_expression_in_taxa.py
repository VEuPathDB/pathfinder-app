from __future__ import annotations

from veupathdb.domain.parameters import (
    PHYLETIC_EXPRESSION_PARAM,
    PHYLETIC_EXPRESSION_SEARCH,
    StringValue,
)
from veupathdb.domain.strategy import StrategyAst, StrategyStepNode
from veupathdb_mcp.catalog import ParameterInfo

from strategist.domain.strategy_change import SettingMove, strategy_change
from strategist.tests._support.ortho_taxonomy import (
    labelled_genomes,
    recorded_ortho_taxonomy,
)

_SHEETS = {
    PHYLETIC_EXPRESSION_SEARCH: [
        ParameterInfo(
            name=PHYLETIC_EXPRESSION_PARAM,
            display_name="Expression",
            type="string",
            required=True,
            is_visible=True,
            site_set=False,
            help="",
        )
    ]
}


def _strategy(expression: str, count: int) -> StrategyAst:
    return StrategyAst(
        record_type="group",
        root=StrategyStepNode(
            id="step_pattern",
            search_name=PHYLETIC_EXPRESSION_SEARCH,
            display_name="Phyletic Pattern",
            parameters={PHYLETIC_EXPRESSION_PARAM: StringValue(value=expression)},
        ),
        step_counts={"step_pattern": count},
    )


def test_a_changed_expression_reads_in_taxon_names() -> None:
    tree = recorded_ortho_taxonomy()
    plasmodium = labelled_genomes(tree, "Plasmodium ")
    toxoplasma = "+".join(labelled_genomes(tree, "Toxoplasma gondii"))
    species = tree.species_groups(plasmodium)
    each = " AND ".join(
        [*("+".join(group.genomes) + ">=1T" for group in species), f"{toxoplasma}=0T"]
    )
    every = f"{'+'.join(plasmodium)}>={len(plasmodium)}T AND {toxoplasma}=0T"

    change = strategy_change(
        revision_id=2,
        before=_strategy(each, 832),
        after=_strategy(every, 409),
        sheets=_SHEETS,
        phyletic_tree=tree,
    )

    assert change is not None
    assert change.rows[0].settings == (
        SettingMove(
            name="Expression",
            before=(
                f"at least 1 genome in each Plasmodium species ({len(species)} "
                "species) and no genome of Toxoplasma gondii"
            ),
            after=(
                f"all {len(plasmodium)} genomes of Plasmodium and no genome of "
                "Toxoplasma gondii"
            ),
        ),
    )


def test_an_expression_without_a_taxonomy_stays_as_written() -> None:
    change = strategy_change(
        revision_id=2,
        before=None,
        after=_strategy("pfal>=1T", 9),
        sheets=_SHEETS,
    )

    assert change is not None
    assert change.rows[0].settings == (
        SettingMove(name="Expression", after="pfal>=1T"),
    )
