from veupathdb.domain.parameters import StringValue
from veupathdb.domain.strategy import StrategyAst, StrategyStepNode
from veupathdb_mcp.catalog import ParameterInfo

from strategist.domain.strategy_change import strategy_change

_PATTERN = "GenesByOrthologPattern"


def _info(name: str, display: str) -> ParameterInfo:
    return ParameterInfo(
        name=name,
        display_name=display,
        type="string",
        required=True,
        is_visible=True,
        site_set=False,
        help="",
    )


def test_an_empty_species_list_is_left_out_of_the_row() -> None:
    added = StrategyAst(
        record_type="transcript",
        root=StrategyStepNode(
            id="step_orth",
            search_name=_PATTERN,
            display_name="No ortholog in Fungi",
            parameters={
                "included_species": StringValue(value="n/a"),
                "organism": StringValue(value="Plasmodium falciparum 3D7"),
            },
        ),
        step_counts={"step_orth": 2632},
    )
    sheets = {
        _PATTERN: [
            _info("included_species", "Included Species"),
            _info("organism", "Organism"),
        ]
    }

    change = strategy_change(revision_id=1, before=None, after=added, sheets=sheets)

    assert change is not None
    assert [row.line() for row in change.rows] == [
        "No ortholog in Fungi (Organism Plasmodium falciparum 3D7)"
    ]
