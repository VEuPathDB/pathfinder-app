from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Literal

from assistant_core.platform.pydantic_base import CamelModel, computed
from pydantic import ConfigDict, Field, model_validator

from strategist.domain.strategy.expression_handles import stated_text
from strategist.domain.strategy.operational_spec import Criterion, OperationalSpec
from strategist.domain.strategy.spec_diff import CriterionChange, SpecDiff, diff_specs
from strategist.domain.strategy.spec_reconciliation import (
    spec_without_pending_analyses,
)

_WAITS_ON = {
    "answer": "Not applied, waiting on your answer: ",
    "build": "Not applied until the strategy is built: ",
    "research": "Not applied, the plan is not finished: ",
}

WaitsOn = Literal["answer", "build", "research"]


class PendingPlan(CamelModel):
    model_config = ConfigDict(frozen=True)

    text: str = Field(exclude=True)
    waits_on: WaitsOn = Field(default="answer", exclude=True)

    @model_validator(mode="before")
    @classmethod
    def _read_back(cls, data: object) -> object:
        match data:
            case {"rendered": str() as rendered, **rest} if "text" not in rest:
                for waits_on, prefix in _WAITS_ON.items():
                    if rendered.startswith(prefix):
                        return {"text": rendered[len(prefix) :], "waits_on": waits_on}
        return data

    @computed
    def rendered(self) -> str:
        return _WAITS_ON[self.waits_on] + self.text


def pending_change_lines(
    pending: SpecDiff, planned: OperationalSpec, held: OperationalSpec
) -> list[str]:
    by_plan = {c.id: c for c in planned.criteria}
    by_strategy = {c.id: c for c in held.criteria}
    lines = [
        found
        for change in pending.changes
        if (found := _pending_line(change, by_plan, by_strategy))
    ]
    if pending.structure_changed:
        lines.append("- the plan combines the steps in another way than the strategy.")
    return lines


def _pending_line(
    change: CriterionChange,
    planned: Mapping[str, Criterion],
    held: Mapping[str, Criterion],
) -> str:
    cid = change.criterion_id
    if change.disposition == "dropped":
        criterion = held[cid]
        return (
            f"- [{cid}] {criterion.text[:60]} is dropped in this spec and the "
            f"strategy still runs it."
        )
    if change.disposition == "added":
        return f"- [{cid}] {planned[cid].text[:60]} has no step on the strategy yet."
    if change.disposition == "changed":
        moved = ", ".join(
            f"{name}={_stated_or_unset(planned[cid], name)}"
            for name in change.changed_params
        )
        running = ", ".join(
            f"{name}={_stated_or_unset(held[cid], name)}"
            for name in change.changed_params
        )
        return f"- [{cid}] states {moved}; the strategy runs {running}."
    return ""


def _stated_or_unset(criterion: Criterion, name: str) -> str:
    value = criterion.param_values.get(name)
    return "(unset)" if value is None else stated_text(name, value)


def pending_plan(
    held: OperationalSpec | None,
    planned: OperationalSpec | None,
    *,
    sets_the_site: Callable[[str, str], bool],
    waits_on: WaitsOn,
) -> PendingPlan | None:
    if planned is None:
        return None
    strategy = OperationalSpec() if held is None else held
    plan = spec_without_pending_analyses(planned)
    diff = diff_specs(strategy, plan, sets_the_site=sets_the_site)
    lines = pending_change_lines(diff, plan, strategy)
    if not lines:
        return None
    return PendingPlan(text="\n".join(lines), waits_on=waits_on)
