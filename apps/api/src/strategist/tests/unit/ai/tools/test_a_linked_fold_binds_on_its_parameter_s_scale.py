"""A number a criterion binds on a log2 parameter is the stated fold cut when the
linked requirement states that cut on the fold scale, and binds at its log2."""

from __future__ import annotations

from veupathdb.domain.parameters import StringValue

from strategist.ai.tools.standalone._frame_proposals import CriterionCall
from strategist.ai.tools.standalone._frame_sources import on_the_sites_scale
from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
    FoldChangeValue,
)
from strategist.domain.strategy.operational_spec import RequirementLink
from strategist.tests.unit.ai.tools.test_frame_spec import param_info

_SHEET = [param_info("fold_change", display_name="log2(Fold Change)")]
_HELD = Constraint(
    id="r_fold",
    kind=ConstraintKind.FOLD_CHANGE,
    requested_value="at least 1.5-fold",
    label="at least 1.5-fold",
    quote="1.5-fold",
    source=ConstraintSource.USER_EXPLICIT,
    value=FoldChangeValue(cut=1.5, direction="up"),
)


_CORRECTION = (
    "fold_change (log2(Fold Change)) takes a log2 value, so '1.5-fold' "
    'binds as "0.585"'
)


def _call() -> CriterionCall:
    return CriterionCall(
        criterion_id="c1",
        search_name="GenesByRNASeqFoldChange",
        text="up 1.5-fold",
        params={"fold_change": "1.5"},
        values={"fold_change": StringValue(value="1.5")},
    )


def test_a_linked_fold_cut_binds_at_its_log2() -> None:
    call, corrections = on_the_sites_scale(
        _call(),
        _SHEET,
        [RequirementLink(requirement=_HELD.id, param="fold_change")],
        [_HELD],
    )

    assert (call.values["fold_change"], corrections) == (
        StringValue(value="0.585"),
        [_CORRECTION],
    )


def test_a_number_no_linked_requirement_states_binds_as_sent() -> None:
    call, corrections = on_the_sites_scale(_call(), _SHEET, [], [_HELD])

    assert (call.values["fold_change"], corrections) == (StringValue(value="1.5"), [])
