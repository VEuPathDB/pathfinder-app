from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict
from sqlalchemy import ColumnElement, Select, func

from strategist.domain.audit.findings import Certainty, ErrorType, FindingStatus
from strategist.domain.audit.scope import CheckName
from strategist.persistence.models import AuditFinding, AuditVerdict

__all__ = [
    "FindingFilter",
    "effective_certainty",
    "effective_error_type",
    "filtered",
    "not_rejected_by_review",
    "with_verdict",
]

type _Query = Select[tuple[AuditFinding]]


def effective_error_type() -> ColumnElement[str | None]:
    return func.coalesce(
        AuditVerdict.verdict["errorType"].astext, AuditFinding.error_type
    )


def effective_certainty() -> ColumnElement[str | None]:
    return func.coalesce(
        AuditVerdict.verdict["certainty"].astext, AuditFinding.certainty
    )


def not_rejected_by_review() -> ColumnElement[bool]:
    return func.coalesce(AuditVerdict.verdict["verdict"].astext, "") != "no_error"


def with_verdict[S: Select[Any]](query: S) -> S:
    return query.outerjoin(AuditVerdict, AuditVerdict.finding_id == AuditFinding.id)


class FindingFilter(BaseModel):
    model_config = ConfigDict(frozen=True)

    checks: tuple[CheckName, ...] = ()
    statuses: tuple[FindingStatus, ...] = ()
    error_types: tuple[ErrorType, ...] = ()
    certainties: tuple[Certainty, ...] = ()
    genome: str | None = None
    screened_genome: str | None = None
    sampled: bool | None = None
    named: bool | None = None
    keys: tuple[str, ...] | None = None
    excluded_keys: tuple[str, ...] = ()
    ids: tuple[int, ...] | None = None


def _by_kind[S: Select[Any]](
    query: S, where: FindingFilter, *, joined_verdict: bool = False
) -> S:
    needs_verdict = not joined_verdict and bool(where.error_types or where.certainties)
    if needs_verdict:
        query = with_verdict(query)
    if where.checks:
        query = query.where(AuditFinding.check_name.in_(where.checks))
    if where.statuses:
        query = query.where(AuditFinding.status.in_(where.statuses))
    if where.error_types:
        query = query.where(
            effective_error_type().in_(where.error_types), not_rejected_by_review()
        )
    if where.certainties:
        query = query.where(
            effective_certainty().in_(where.certainties), not_rejected_by_review()
        )
    if where.named is not None:
        named = AuditFinding.error_type.is_not(None)
        query = query.where(named if where.named else ~named)
    return query


def _by_place[S: Select[Any]](query: S, where: FindingFilter) -> S:
    if where.genome is not None:
        query = query.where(AuditFinding.genome == where.genome)
    if where.screened_genome is not None:
        query = query.where(AuditFinding.screened_genome == where.screened_genome)
    if where.sampled is not None:
        query = query.where(AuditFinding.sampled.is_(where.sampled))
    if where.keys is not None:
        query = query.where(AuditFinding.target_key.in_(where.keys))
    if where.excluded_keys:
        query = query.where(AuditFinding.target_key.not_in(where.excluded_keys))
    if where.ids is not None:
        query = query.where(AuditFinding.id.in_(where.ids))
    return query


def filtered[S: Select[Any]](
    query: S, where: FindingFilter, *, joined_verdict: bool = False
) -> S:
    return _by_place(_by_kind(query, where, joined_verdict=joined_verdict), where)
