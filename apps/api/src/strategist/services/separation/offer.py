"""A separation run's result as the report Strategist shows and the offer it builds.

The spec is the measured tree itself: each leaf is a criterion bound to the
candidate's own search and wire parameters, and each carries the counts its
step returned as its reason.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from typing import NamedTuple
from uuid import UUID

from pydantic import TypeAdapter
from veupathdb.domain.strategy import CombineOp
from veupathdb_mcp.catalog import ParameterInfo
from veupathdb_mcp.separation import (
    MeasuredCandidate,
    SeparationNode,
    SeparationRequest,
    SeparationResult,
    SkipReason,
    TooFewControls,
)

from strategist.domain.evidence import ControlSetEvidence, ControlTestEvidence
from strategist.domain.gene_homes import TRANSCRIPT_RECORD_CLASS
from strategist.domain.separation import (
    SKIPPED_EXAMPLES,
    MeasuredCriterion,
    OfferedLeaf,
    SeparationOffer,
    SeparationReport,
    SkippedCriterion,
)
from strategist.domain.strategy.operational_spec import (
    Criterion,
    CriterionRole,
    OperationalSpec,
    SpecStructure,
    StructureNode,
)
from strategist.domain.strategy.step_rationale import ControlsRationale, ControlsSource
from strategist.domain.strategy.value_binding import bind_values
from strategist.services.evidence.control_enrichment import control_enrichment
from strategist.services.strategies.sheet_params import (
    SheetReads,
    read_sheets,
    unread_sheets,
)

# The record type every separation run measures.
# A catalog or thread candidate's basis names where it came from, not what it finds.
_NAMED_BY_ITS_SEARCH = frozenset({"catalog", "thread"})
_SOURCE: TypeAdapter[ControlsSource] = TypeAdapter(ControlsSource)


class _Reading(NamedTuple):
    sheets: Mapping[str, Sequence[ParameterInfo]]
    radio_pairs: Mapping[str, Mapping[str, str]]


def _controls(measured: MeasuredCandidate) -> ControlTestEvidence:
    return ControlTestEvidence(
        tested_label=measured.candidate.display_name,
        positive=ControlSetEvidence(
            returned=measured.positive.recovered_ids,
            not_returned=measured.positive.missed_ids,
        ),
        negative=ControlSetEvidence(
            returned=measured.negative.admitted_ids,
            not_returned=measured.negative.excluded_ids,
        ),
    )


def _rationale(measured: MeasuredCandidate, task_id: UUID) -> ControlsRationale:
    candidate = measured.candidate
    return ControlsRationale(
        task_id=str(task_id),
        search_name=candidate.search_name,
        source=_SOURCE.validate_python(candidate.source.value),
        basis=candidate.basis,
        sources=[] if candidate.reference is None else [candidate.reference],
        informs=measured.informs,
        recovered=measured.positive.intersection_count,
        positives=measured.positive.controls_count,
        admitted=measured.negative.intersection_count,
        negatives=measured.negative.controls_count,
        result_size=measured.result_size,
    )


def _criterion(
    measured: MeasuredCandidate,
    role: CriterionRole,
    task_id: UUID,
    reading: _Reading,
) -> Criterion:
    candidate = measured.candidate
    text = (
        candidate.display_name
        if candidate.source.value in _NAMED_BY_ITS_SEARCH
        else f"{candidate.display_name}: {candidate.basis}"
    )
    return Criterion(
        id=candidate.id,
        text=text,
        search_name=candidate.search_name,
        search_display_name=candidate.display_name,
        record_class=TRANSCRIPT_RECORD_CLASS,
        role=role,
        radio_pairs=dict(reading.radio_pairs.get(candidate.search_name, {})),
        resolved_params=bind_values(
            candidate.parameters,
            "card",
            reading.sheets.get(candidate.search_name, ()),
            str(task_id),
        ),
        rationale=_rationale(measured, task_id),
    )


def _roles(node: SeparationNode, role: CriterionRole) -> dict[str, CriterionRole]:
    """Each leaf's role: the tree's first leaf seeds, a right input takes its operator's.

    Inside an excluded branch, an intersected input still excludes and a
    subtracted input keeps genes back, so it filters.
    """
    if node.kind == "leaf":
        return {str(node.candidate_id): role}
    left, right = node.inputs
    excluded = role == "exclude"
    right_role: CriterionRole
    match node.operator:
        case CombineOp.INTERSECT:
            right_role = "exclude" if excluded else "filter"
        case CombineOp.MINUS:
            right_role = "filter" if excluded else "exclude"
        case _:
            right_role = role if excluded else "seed"
    return _roles(left, role) | _roles(right, right_role)


def _structure(node: SeparationNode) -> StructureNode:
    if node.kind == "leaf":
        return StructureNode(kind="leaf", criterion_id=node.candidate_id)
    return StructureNode(
        kind="combine",
        operator=node.operator,
        inputs=[_structure(child) for child in node.inputs],
    )


def _offer(
    result: SeparationResult, task_id: UUID, reading: _Reading
) -> SeparationOffer | None:
    tree, positive, negative = result.tree, result.positive, result.negative
    if tree is None or positive is None or negative is None:
        return None
    by_id = {m.candidate.id: m for m in result.measured}
    roles = _roles(tree, "seed")
    criteria = [
        _criterion(by_id[cid], role, task_id, reading) for cid, role in roles.items()
    ]
    read_positive = ControlSetEvidence(
        returned=positive.recovered_ids, not_returned=positive.missed_ids
    )
    read_negative = ControlSetEvidence(
        returned=negative.admitted_ids, not_returned=negative.excluded_ids
    )
    return SeparationOffer(
        task_id=str(task_id),
        site_id=result.site_id,
        mode=result.mode,
        spec=OperationalSpec(
            goal=(
                f"Separate {len(result.positives)} positive genes from "
                f"{len(result.negatives)} negative genes"
            ),
            criteria=criteria,
            structure=SpecStructure(root=_structure(tree)),
        ),
        positive=read_positive,
        negative=read_negative,
        enrichment=control_enrichment(read_positive, read_negative),
        result_size=result.result_size,
        separates=result.separates,
        predicted_matches_read=result.predicted_matches_read,
        leaves=[
            OfferedLeaf(
                criterion_id=cid,
                display_name=by_id[cid].candidate.display_name,
                controls=_controls(by_id[cid]),
            )
            for cid in roles
        ],
    )


def _measured(measured: MeasuredCandidate) -> MeasuredCriterion:
    candidate = measured.candidate
    return MeasuredCriterion(
        candidate_id=candidate.id,
        search_name=candidate.search_name,
        display_name=candidate.display_name,
        source=_SOURCE.validate_python(candidate.source.value),
        basis=candidate.basis,
        reference=candidate.reference,
        result_size=measured.result_size,
        recovered=measured.positive.intersection_count,
        positives=measured.positive.controls_count,
        admitted=measured.negative.intersection_count,
        negatives=measured.negative.controls_count,
        informs=measured.informs,
    )


def separation_report(
    result: SeparationResult,
    *,
    task_id: UUID,
    sheets: SheetReads,
    radio_pairs: Mapping[str, Mapping[str, str]],
) -> SeparationReport:
    """The report of one run: its offer, its measurements, its skips and its cost.

    ``sheets`` are the published sheets of the measured searches, which each
    offered value is read on, or why one was not read, and ``radio_pairs`` the
    pairs each one declares.
    """
    skipped = Counter[SkipReason](s.reason for s in result.skipped)
    return SeparationReport(
        task_id=str(task_id),
        site_id=result.site_id,
        mode=result.mode,
        offer=_offer(result, task_id, _Reading(read_sheets(sheets), radio_pairs)),
        measured=[_measured(m) for m in result.measured],
        skipped_by_reason=dict(sorted(skipped.items())),
        skipped_examples=[
            SkippedCriterion(
                search_name=s.search_name,
                source=_SOURCE.validate_python(s.source.value),
                basis=s.basis,
                reason=s.reason,
                detail=s.detail,
            )
            for s in result.skipped[:SKIPPED_EXAMPLES]
        ],
        unresolved_positive=result.unresolved_positive,
        unresolved_negative=result.unresolved_negative,
        shortfall=result.shortfall,
        charged_requests=result.charged_requests,
        budget=result.budget,
        sheets_not_read=unread_sheets(sheets),
    )


def too_few_controls_report(
    short: TooFewControls,
    *,
    task_id: UUID,
    site_id: str,
    request: SeparationRequest,
) -> SeparationReport:
    return SeparationReport(
        task_id=str(task_id),
        site_id=site_id,
        mode=request.mode,
        offer=None,
        measured=[],
        unresolved_positive=short.unresolved_positive,
        unresolved_negative=short.unresolved_negative,
        shortfall=[short.sentence],
        charged_requests=short.charged_requests,
        budget=request.budget,
    )


__all__ = ["TRANSCRIPT_RECORD_CLASS", "separation_report", "too_few_controls_report"]
