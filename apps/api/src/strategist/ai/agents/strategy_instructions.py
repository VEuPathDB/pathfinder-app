"""Pinned instructions that describe Strategist's strategy work: the system
prompt, the in-progress spec, the open parameter sheets, the live graph, the
ledger and the searches FRAME inspected."""

from __future__ import annotations

import json
from collections.abc import Mapping

from pydantic_ai.tools import RunContext
from veupathdb.domain.strategy import StepValidationErrors, StrategyStep

from strategist.ai.agents.criterion_lines import criterion_label, criterion_runs
from strategist.ai.agents.param_vocab_render import render_param_vocab
from strategist.ai.agents.pinned_sheets import blocks_within_budget
from strategist.ai.agents.state import PinnedSheet, SearchOverview
from strategist.ai.graph.runtime import AgentDeps
from strategist.ai.prompts.loader import load_system_prompt
from strategist.domain.strategy.analysis_binding import AnalysisKind
from strategist.domain.strategy.build_outcome import built_counts
from strategist.domain.strategy.expression_handles import (
    stated_text,
)
from strategist.domain.strategy.genome_group_steps import (
    criterion_as_stated,
    reading_line,
)
from strategist.domain.strategy.operational_spec import Criterion, RequirementLink
from strategist.domain.strategy.requirement_reports import (
    numbered_requirements,
    requirements_block,
)
from strategist.domain.strategy.types import SyncStateProtocol
from strategist.services.eda.export import exported_analysis


def base_system_prompt(ctx: RunContext[AgentDeps]) -> str:
    return load_system_prompt(include_site_hints=True)


_SHEETS_HEADER = (
    "# Open parameter sheets\n"
    "Each block below stays here until its criterion is decided."
)
_SHEET_GUIDANCE = (
    "Copy params_template into `set_criterion(params)`. These are the only "
    "parameter names this search has, and a value must be copied from the "
    "vocabulary shown here."
)
_FRESH_GUIDANCE = (
    "Only the parameters whose vocabulary changed once their parents were "
    "bound, NOT the whole sheet. Re-call `set_criterion` with the params you "
    "sent plus a value from each of these."
)
_CUT_NOTE = (
    "the pinned sheets are over budget, so this one holds names only; use "
    "get_parameter_options(search_name, parameter_id, query=...) to reach an entry"
)


def _sheet_block(criterion_id: str, sheet: PinnedSheet) -> str:
    if sheet.opened:
        runs = f" ({sheet.what_runs})" if sheet.what_runs else ""
        lines = [
            f"### sheet for {criterion_id} -> {sheet.search_name}{runs}",
            _SHEET_GUIDANCE,
            f"params_template: {json.dumps(sheet.params_template())}",
        ]
    else:
        lines = [
            f"### fresh vocabularies for {criterion_id} -> {sheet.search_name}",
            _FRESH_GUIDANCE,
        ]
    if sheet.redecide:
        lines.append(
            f"decide again under the bound parents: {json.dumps(sheet.redecide)}"
        )
    lines.append(
        json.dumps(
            [
                entry.model_dump(by_alias=True, mode="json", exclude_none=True)
                for entry in sheet.entries
            ]
        )
    )
    return "\n".join(lines)


def _without_vocabulary(sheet: PinnedSheet) -> PinnedSheet:
    return sheet.model_copy(
        update={
            "entries": [
                entry.model_copy(
                    update={"vocabulary": [], "vocabulary_note": _CUT_NOTE}
                )
                for entry in sheet.entries
            ]
        }
    )


def pinned_frame_sheets(ctx: RunContext[AgentDeps]) -> str | None:
    """The parameter sheets FRAME has open, with the values it copies from."""
    sheets = ctx.deps.agent_state.open_sheets
    if not sheets:
        return None
    blocks = blocks_within_budget(
        list(sheets),
        lambda cid: _sheet_block(cid, sheets[cid]),
        lambda cid: _sheet_block(cid, _without_vocabulary(sheets[cid])),
    )
    return "\n\n".join([_SHEETS_HEADER, *blocks])


def pinned_requirements(ctx: RunContext[AgentDeps]) -> str | None:
    """The requirements the researcher stated, each under the number a report names."""
    return requirements_block(ctx.deps.agent_state.stated_requirements)


def _link_text(number: str, link: RequirementLink) -> str:
    if link.result_size:
        return f"{number} on the result size"
    cut = "" if link.statistic == "unspecified" else f" ({link.statistic})"
    return f"{number} on {link.param or 'no one parameter'}{cut}"


def _answers_line(criterion: Criterion, numbers: Mapping[str, str]) -> str | None:
    shown = [
        _link_text(numbers[link.requirement], link)
        for link in criterion.answers
        if link.requirement in numbers
    ]
    return f"answers: {', '.join(shown)}" if shown else None


def pinned_frame_workspace(ctx: RunContext[AgentDeps]) -> str | None:
    state = ctx.deps.agent_state
    spec = state.operational_spec_draft
    numbers = {
        c.id: number
        for number, c in numbered_requirements(state.stated_requirements).items()
    }
    if not spec.criteria and not spec.dropped:
        return None
    lines = [
        "# FRAME workspace (in-progress spec)",
        (
            "Values shown here are already bound and are preserved unless the "
            "request changes them, except under a reading line, which says what "
            "they are. An answers line names the requirements a criterion "
            "answers and the parameter that carries each."
        ),
    ]
    for c in spec.criteria:
        slots = [s.param_name for s in c.open_params]
        line = f"- [{c.id}] {criterion_label(c, 60)} -> {criterion_runs(c)}"
        if slots:
            line += f" | open: {slots}"
        lines.append(line)
        lines.extend(
            f"    {note}"
            for note in [reading_line(c), _answers_line(c, numbers)]
            if note
        )
        lines.extend(
            f"    {name}={stated_text(name, value)}"
            for name, value in criterion_as_stated(c).param_values.items()
        )
    if spec.dropped:
        lines.append("dropped: " + "; ".join(d.text for d in spec.dropped))
    lines.append(
        f"structure_set={spec.structure is not None} "
        f"ready_to_build={spec.ready_to_build}"
    )
    return "\n".join(lines)


def _render_step_header(step_id: str, step: StrategyStep) -> list[str]:
    kind = step.kind.value
    parts: list[str] = [f"{step_id}:"]

    if kind == "combine":
        op = step.operator or "?"
        primary = step.primary_input_id or "?"
        secondary = step.secondary_input_id or "?"
        parts.append(f"{op}({primary}, {secondary})")
    elif kind == "transform":
        parts.append(f"{step.search_name} [transform]")
        input_id = step.primary_input_id or "?"
        parts.append(f"input={input_id}")
    else:
        parts.append(f"{step.search_name} [leaf]")

    if step.display_name:
        parts.append(f'"{step.display_name}"')
    return parts


def _refusals(errors: StepValidationErrors | None) -> str:
    if errors is None:
        return ""
    keyed = [
        f"{param}: {message}"
        for param, messages in errors.by_key.items()
        for message in messages
    ]
    return "; ".join([*errors.general, *keyed])


def _render_step_suffix(
    step_id: str,
    sync_state: SyncStateProtocol | None,
    *,
    is_root: bool,
) -> str:
    count = built_counts(None, sync_state).of(step_id)
    wdk_id = sync_state.wdk_step_ids.get(step_id) if sync_state else None
    push_error = sync_state.wdk_push_errors.get(step_id) if sync_state else None
    validation = sync_state.step_validations.get(step_id) if sync_state else None

    suffix_parts: list[str] = []
    if count is not None:
        suffix_parts.append(f"{count:,} genes")
    if wdk_id is not None:
        suffix_parts.append(f"wdk={wdk_id}")
    if is_root:
        suffix_parts.append("root")
    if push_error:
        suffix_parts.append(f"ERROR: {push_error}")
    if validation and not validation.is_valid:
        refused = _refusals(validation.errors)
        suffix_parts.append(f"INVALID: {refused}" if refused else "INVALID")
    if suffix_parts:
        return f"-> {', '.join(suffix_parts)}"
    return ""


def _render_step_params(step: StrategyStep, kind: AnalysisKind | None) -> str:
    """Renders the parameters of one step as a single indented line.

    A step that exports an analysis is rendered by what it selects, never by
    its document.
    """
    binding = exported_analysis(kind, step.parameters)
    if binding is not None:
        return f"\n  selects: {binding.words}"
    if not step.parameters:
        return ""
    param_strs = [
        f"{name}={stated_text(name, value)}" for name, value in step.parameters.items()
    ]
    return "\n  " + ", ".join(param_strs)


def pinned_graph_state(ctx: RunContext[AgentDeps]) -> str | None:
    """Renders the live strategy graph so a tool result does not carry the
    full snapshot."""
    session = ctx.deps.strategy_session
    graph = session.get_graph(None)
    if not graph or not graph.steps:
        return None

    sync_state = session.sync_state
    lines: list[str] = []
    for step_id, step in graph.steps.items():
        parts = _render_step_header(step_id, step)
        suffix = _render_step_suffix(
            step_id, sync_state, is_root=step_id in graph.roots
        )
        if suffix:
            parts.append(suffix)
        line = " ".join(parts)
        if step.kind.value != "combine":
            line += _render_step_params(step, graph.analysis_kind_of(step_id))
        lines.append(line)

    header = f"Current strategy graph ({len(graph.steps)} steps):"
    wdk_strategy_id = sync_state.wdk_strategy_id if sync_state else None
    if wdk_strategy_id:
        header += f" wdk_strategy={wdk_strategy_id}"
    return header + "\n\n" + "\n\n".join(lines)


def pinned_ledger(ctx: RunContext[AgentDeps]) -> str | None:
    """The Lead's investigation ledger (curated structured state) - what's
    framed, discovered, planned, built, verified. Read-only shared context so
    a sub-agent knows what's already resolved and doesn't redo or re-ask it."""
    summary = ctx.deps.ledger_summary
    if not summary.strip():
        return None
    return f"## Investigation ledger (read-only)\n{summary}"


def pinned_discovered_searches(ctx: RunContext[AgentDeps]) -> str | None:
    """Render the searches FRAME has inspected so far.

    FRAME's catalog tools commit each search into
    ``agent_state.discovered_searches`` as they inspect it, and it is
    persisted on the graph state so later turns see it too. This is a cache
    of what the catalog returned, not the source of truth for the plan --
    that is the ``OperationalSpec``. Recovery and verification read it to
    know what is available without re-reading FRAME's tool trace. Includes
    vocabulary snapshots captured by ``get_parameter_options`` so values are
    copied verbatim instead of guessed.
    """
    searches = ctx.deps.agent_state.discovered_searches
    if not searches:
        return None
    lines = ["## Discovered searches", ""]
    for name in sorted(searches):
        lines.extend(_render_search(name, searches[name]))
    return "\n".join(lines)


def _render_search(name: str, ov: SearchOverview) -> list[str]:
    out = [f"- `{name}` ({ov.record_type}) - {ov.display_name}"]
    if ov.required_params:
        out.append(f"    required params: {', '.join(ov.required_params)}")
    if ov.param_vocab:
        out.append("    param_vocab (copy values verbatim):")
        for pname in sorted(ov.param_vocab):
            out.extend(render_param_vocab(pname, ov.param_vocab[pname], indent=6))
    return out
