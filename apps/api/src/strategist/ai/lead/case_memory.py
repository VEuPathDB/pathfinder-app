"""The case a checked turn leaves behind.

A case records the goal that reached a count and what reached it: the strategy
the site holds, or the EDA cut a turn exported. A recovery case is added for
every search this thread emptied that the strategy now counts. The key is the
content hash, so the same case written twice is one row.
"""

from __future__ import annotations

import textwrap
from collections.abc import Mapping
from datetime import UTC, datetime

from assistant_core.memory.autowrite import MemoryCandidate
from assistant_core.memory.schemas import MemoryValue
from assistant_core.memory.tombstones import compute_content_hash
from veupathdb.domain.parameters import ParamValue, shown_stated
from veupathdb.domain.strategy import StrategyStep

from strategist.ai.graph.state import PipelineState
from strategist.domain.clipped import clipped_text
from strategist.domain.eda_thread import EdaAnalysisFacts, EdaExport
from strategist.domain.strategy.build_outcome import BuiltCounts
from strategist.domain.strategy.session import StrategyGraph

__all__ = ["collect_case_candidates", "structure_words"]

_NAME_LIMIT = 120
_SUMMARY_LIMIT = 400


def collect_case_candidates(
    state: PipelineState, *, graph: StrategyGraph | None, counts: BuiltCounts
) -> list[MemoryCandidate]:
    """The cases of one turn at the counts the session holds: the export's case
    for a turn that exported, else the strategy's case and its recoveries."""
    export = state.turn_markers.eda_export
    if export is not None:
        exported = counts.of(export.step_id)
        if exported is None:
            return []
        return [_eda_case(state, export, state.domain.eda_analysis, exported)]
    root_id = counts.root_id
    if graph is None or root_id is None or counts.root_count is None:
        return []
    searches = [graph.steps[s] for s in _searches_under(graph, root_id)]
    return [
        _outcome_case(state, graph, root_id, searches, counts.root_count),
        *_recovery_cases(state, searches, counts),
    ]


def _searches_under(graph: StrategyGraph, step_id: str) -> list[str]:
    step = graph.steps[step_id]
    if step.operator is None and step.primary_input_id is None:
        return [step_id]
    return [
        found
        for input_id in step.input_ids()
        for found in _searches_under(graph, input_id)
    ]


def structure_words(graph: StrategyGraph, step_id: str) -> str:
    step = graph.steps[step_id]
    if step.operator is None:
        return step.display_name or step.display_label
    left, right = (structure_words(graph, input_id) for input_id in step.input_ids())
    return f"({left} {step.operator.value} {right})"


def _params(values: Mapping[str, ParamValue]) -> dict[str, object]:
    return {name: shown_stated(value) for name, value in values.items()}


def _step_row(step: StrategyStep) -> dict[str, object]:
    return {"search_name": step.search_name, "params": _params(step.parameters)}


def _cut(name: str) -> str:
    """The name, cut at the last whole word that fits when it is too long."""
    if len(name) <= _NAME_LIMIT:
        return name
    return textwrap.shorten(
        name, width=_NAME_LIMIT, placeholder="...", break_on_hyphens=False
    )


def _case_value(
    state: PipelineState,
    *,
    name: str,
    summary: str,
    content: dict[str, object],
) -> MemoryCandidate:
    value = MemoryValue(
        kind="case",
        name=_cut(name),
        summary=clipped_text(summary, _SUMMARY_LIMIT),
        tags=[state.site_id] if state.site_id else [],
        site_id=state.site_id,
        content=content,
        source_conversation_id=state.conversation_id,
        created_at=datetime.now(UTC),
    )
    return value, f"case:{compute_content_hash(content)}"


def _outcome_case(
    state: PipelineState,
    graph: StrategyGraph,
    root_id: str,
    searches: list[StrategyStep],
    root_count: int,
) -> MemoryCandidate:
    goal = state.request_the_thread_answers
    structure = structure_words(graph, root_id)
    content: dict[str, object] = {
        "case": "outcome",
        "goal": goal,
        "site": state.site_id,
        "structure": structure,
        "root_count": root_count,
        "steps": [_step_row(step) for step in searches],
    }
    return _case_value(
        state,
        name=goal or f"chat-{state.conversation_id.hex[:8]}",
        summary=f"{goal} reached {root_count} results through {structure}",
        content=content,
    )


def _recovery_cases(
    state: PipelineState, searches: list[StrategyStep], counts: BuiltCounts
) -> list[MemoryCandidate]:
    goal = state.request_the_thread_answers
    counted = {step.search_name: step for step in searches if counts.of(step.id)}
    cases: list[MemoryCandidate] = []
    for entry in state.domain.zero_result_history:
        step = counted.get(entry.search_name)
        if step is None:
            continue
        params = _params(step.parameters)
        content: dict[str, object] = {
            "case": "recovery",
            "goal": goal,
            "site": state.site_id,
            "emptied_search": entry.search_name,
            "emptied_criterion": entry.criterion_text,
            "fixed_params": params,
            "root_count": counts.root_count,
        }
        rendered = ", ".join(f"{name}={value}" for name, value in params.items())
        cases.append(
            _case_value(
                state,
                name=f"{entry.search_name} returned zero for {goal}",
                summary=(
                    f"{entry.search_name} returned zero for "
                    f"{entry.criterion_text}; {rendered} returns results"
                ),
                content=content,
            )
        )
    return cases


def _volcano_cut(export: EdaExport) -> str:
    """The cut the export applied, as a phrase, or an empty string."""
    if export.effect_size_threshold is None or export.significance_threshold is None:
        return ""
    return (
        f" at |effect| >= {export.effect_size_threshold}, "
        f"p <= {export.significance_threshold}"
    )


def _eda_case(
    state: PipelineState,
    export: EdaExport,
    facts: EdaAnalysisFacts | None,
    exported_count: int,
) -> MemoryCandidate:
    """The case an EDA export leaves: the study and cut that reached a count.

    The count is the exported step's own, which is what the cut selected; the
    strategy's root can hold a different number.
    """
    goal = state.request_the_thread_answers
    study = facts.study_display_name if facts is not None else ""
    analysis = facts.display_name if facts is not None else ""
    filters = list(facts.filter_summaries) if facts is not None else []
    content: dict[str, object] = {
        "case": "eda-export",
        "goal": goal,
        "site": state.site_id,
        "study": study,
        "dataset": export.dataset_id,
        "analysis": analysis,
        "filters": filters,
        "search_name": export.search_name,
        "is_compute_backed": export.is_compute_backed,
        "effect_size_threshold": export.effect_size_threshold,
        "significance_threshold": export.significance_threshold,
        "effect_direction": export.effect_direction,
        "exported_count": exported_count,
    }
    return _case_value(
        state,
        name=goal or f"{study} export",
        summary=(
            f"{goal} reached {exported_count} results from {study}"
            f"{_volcano_cut(export)}"
        ),
        content=content,
    )
