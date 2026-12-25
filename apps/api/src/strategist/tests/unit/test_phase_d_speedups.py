"""Unit tests verifying Phase D speedup invariants across judge, search count,
summary views, step results, and user repository reads."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast
from uuid import uuid4

import pytest
from assistant_core.persistence.models import Conversation
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.settings import ModelSettings
from pydantic_ai.usage import RunUsage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from veupathdb.domain.parameters import StringValue
from veupathdb.wdk import WDKAnswer, WDKAnswerMeta, WDKRecordType, WDKSearch, WDKStep

from strategist.ai.single import check_strategy
from strategist.persistence.models import (
    AuditFinding,
    AuditVerdict,
    ConversationStrategyView,
    User,
)
from strategist.persistence.repositories.audit_finding_filter import (
    FindingFilter,
    filtered,
)
from strategist.persistence.repositories.user import UserRepository
from strategist.services.conversations import responses, step_results
from strategist.services.conversations.step_results import (
    ResolvedStep,
    StepResultsQuery,
)
from strategist.services.experiment import search_reads
from strategist.services.experiment.variant_comparison import VariantSpec
from strategist.services.strategies.result_list import result_list_url


async def test_strategy_judge_uses_lightweight_non_reasoning_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[ModelSettings | None] = []

    class _FakeResult:
        output = SimpleNamespace(contradictions=list)

    async def _fake_run(
        _prompt: str,
        *,
        model: object,
        model_settings: ModelSettings | None = None,
        usage: object = None,
    ) -> _FakeResult:
        del model, usage
        seen.append(model_settings)
        return _FakeResult()

    def _model(_msgs: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        return ModelResponse(parts=[TextPart(content="ok")])

    monkeypatch.setattr(check_strategy._judge, "run", _fake_run)
    ctx: Any = SimpleNamespace(
        model=FunctionModel(_model),
        model_settings={"thinking": {"type": "enabled"}, "timeout": 12.0},
        usage=RunUsage(),
    )

    mismatches = await check_strategy._judged(ctx, "check")

    assert mismatches == []
    assert seen == [{"max_tokens": 2048, "timeout": 12.0}]


async def test_search_count_requests_zero_records_and_no_attributes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[tuple[tuple[str, ...], int]] = []

    async def _fake_run(
        site_id: str,
        spec: VariantSpec,
        *,
        attributes: tuple[str, ...] = (),
        every_transcript: bool = False,
        num_records: int = 50_000,
    ) -> WDKAnswer:
        del site_id, spec, every_transcript
        captured.append((tuple(attributes), num_records))
        return WDKAnswer(
            meta=WDKAnswerMeta(total_count=42),
            records=[],
        )

    monkeypatch.setattr(search_reads, "run_variant_search", _fake_run)
    spec = VariantSpec(
        label="v1",
        search_name="GenesByText",
        record_type="transcript",
        parameters={"text_expression": StringValue(value="kinase")},
    )

    counted = await search_reads.search_count("plasmodb", spec)

    assert counted.gene_count == 42
    assert captured == [((), 0)]


def test_build_conversation_summary_reads_deferred_summary_columns() -> None:
    now = datetime(2026, 12, 25, tzinfo=UTC)
    conversation = Conversation(
        id=uuid4(),
        user_id=uuid4(),
        assistant_id="strategist",
        site_id="plasmodb",
        name="Kinases",
        created_at=now,
        updated_at=now,
    )
    strategy = ConversationStrategyView(
        record_type="transcript",
        wdk_strategy_id=101,
        step_count=3,
        strategy_ast={},
        strategy_revision="rev-abc",
        description="Deferred description",
        root_wdk_step_id=505,
    )

    summary = responses.build_conversation_summary(conversation, strategy)

    assert summary.description == "Deferred description"
    assert summary.strategy_revision == "rev-abc"
    assert summary.step_count == 3
    assert summary.wdk_url == result_list_url("plasmodb", 101, 505)


async def test_user_repo_returns_existing_user_without_insert() -> None:
    user_id = uuid4()
    existing = User(id=user_id, external_id="researcher@upenn.edu")
    executed: list[object] = []

    class _FakeScalar:
        def scalar_one_or_none(self) -> User:
            return existing

    class _FakeSession:
        async def get(self, model: Any, key: Any, **_kwargs: Any) -> Any:
            assert model is User
            assert key == user_id
            return existing

        async def execute(self, stmt: Any, *_args: Any, **_kwargs: Any) -> Any:
            executed.append(stmt)
            return _FakeScalar()

    repo = UserRepository(cast("AsyncSession", _FakeSession()))
    found_by_id = await repo.get_or_create(user_id)
    found_by_ext = await repo.get_or_create_by_external_id("researcher@upenn.edu")

    assert found_by_id is existing
    assert found_by_ext is existing
    assert len(executed) == 1
    assert str(executed[0]).lstrip().startswith("SELECT")


async def test_read_step_results_reuses_resolved_step_without_second_fetch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    step = WDKStep.model_validate(
        {
            "id": 9,
            "searchName": "GenesByText",
            "recordClassName": "transcript",
            "estimatedSize": 1,
            "searchConfig": {"parameters": {}},
        }
    )
    record_type = WDKRecordType.model_validate(
        {
            "urlSegment": "transcript",
            "name": "transcript",
            "displayName": "Gene",
            "displayNamePlural": "Genes",
            "recordIdAttributeName": "primary_key",
            "attributes": [
                {
                    "name": "primary_key",
                    "displayName": "Gene ID",
                    "isInReport": True,
                    "columnDataType": "STRING",
                }
            ],
        }
    )
    search = WDKSearch.model_validate(
        {
            "urlSegment": "GenesByText",
            "displayName": "Text",
            "defaultAttributes": ["primary_key"],
            "dynamicAttributes": [],
        }
    )
    resolved = ResolvedStep(
        conversation_id=uuid4(),
        site_id="plasmodb",
        wdk_strategy_id=10,
        wdk_step_id=9,
        step=step,
        record_class="transcript",
        record_type=record_type,
        search=search,
        fields=list(record_type.attributes),
    )

    async def _resolve(*_args: object, **_kwargs: object) -> ResolvedStep:
        return resolved

    class _FakeAPI:
        async def get_step_records(
            self, *_args: object, **_kwargs: object
        ) -> WDKAnswer:
            return WDKAnswer(meta=WDKAnswerMeta(total_count=0), records=[])

    monkeypatch.setattr(step_results, "resolve_step", _resolve)
    monkeypatch.setattr(step_results, "get_strategy_api", lambda _site: _FakeAPI())

    result = await step_results.read_step_results(
        AsyncSession(),
        resolved.conversation_id,
        uuid4(),
        StepResultsQuery(),
    )

    assert result.total == 0
    assert result.wdk_step_id == 9


def test_audit_findings_filter_joins_audit_verdicts_exactly_once() -> None:
    run_id = uuid4()
    where = FindingFilter(error_types=("truncated_model",), certainties=("high",))
    dialect = create_async_engine("postgresql+asyncpg://strategist@db/pf").dialect

    findings_query = filtered(
        select(AuditFinding, AuditVerdict)
        .outerjoin(AuditVerdict, AuditVerdict.finding_id == AuditFinding.id)
        .where(AuditFinding.run_id == run_id),
        where,
        joined_verdict=True,
    )
    count_query = filtered(
        select(AuditFinding).where(AuditFinding.run_id == run_id),
        where,
    )

    findings_sql = str(findings_query.compile(dialect=dialect))
    count_sql = str(count_query.compile(dialect=dialect))
    assert findings_sql.count("LEFT OUTER JOIN audit_verdicts") == 1
    assert count_sql.count("LEFT OUTER JOIN audit_verdicts") == 1
