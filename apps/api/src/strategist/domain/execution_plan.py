"""Typed live plan and step-tracker state emitted as data-execution-plan."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final, Literal

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict

EXECUTION_PLAN_PART: Final = "data-execution-plan"

type PlanStepStatus = Literal["pending", "in_progress", "done", "failed", "skipped"]

_ACTIVE_STATUSES: frozenset[PlanStepStatus] = frozenset({"pending", "in_progress"})


class ExecutionPlanStep(CamelModel):
    """One plain-English step in an execution plan."""

    model_config = ConfigDict(frozen=True)

    id: str
    title: str
    status: PlanStepStatus = "pending"
    note: str | None = None


class ExecutionPlan(CamelModel):
    """Live checklist tracking a planner/executor turn."""

    model_config = ConfigDict(frozen=True)

    id: str
    goal: str
    planner_model: str | None = None
    executor_model: str | None = None
    steps: tuple[ExecutionPlanStep, ...] = ()

    @classmethod
    def from_titles(
        cls,
        *,
        plan_id: str,
        goal: str,
        titles: Sequence[str],
        planner_model: str | None = None,
        executor_model: str | None = None,
    ) -> ExecutionPlan:
        """Build a fresh plan with the first step marked ``in_progress``."""
        steps = tuple(
            ExecutionPlanStep(
                id=f"s{index + 1}",
                title=title.strip(),
                status="in_progress" if index == 0 else "pending",
            )
            for index, title in enumerate(titles)
            if title.strip()
        )
        return cls(
            id=plan_id,
            goal=goal.strip(),
            planner_model=planner_model,
            executor_model=executor_model,
            steps=steps,
        )

    def with_step_status(
        self,
        step_id: str,
        status: PlanStepStatus,
        *,
        note: str | None = None,
        next_step_id: str | None = None,
    ) -> ExecutionPlan:
        """Return a copy with ``step_id`` updated (and ``next_step_id`` started if given)."""
        clean_note = note.strip() if note and note.strip() else None
        advancing = status == "in_progress" or (
            next_step_id is not None and next_step_id != step_id
        )
        updated: list[ExecutionPlanStep] = []
        for step in self.steps:
            if step.id == step_id:
                updated.append(
                    step.model_copy(
                        update={
                            "status": status,
                            "note": clean_note if clean_note is not None else step.note,
                        }
                    )
                )
            elif next_step_id is not None and step.id == next_step_id:
                updated.append(step.model_copy(update={"status": "in_progress"}))
            elif advancing and step.status == "in_progress":
                updated.append(step.model_copy(update={"status": "done"}))
            else:
                updated.append(step)
        return self.model_copy(update={"steps": tuple(updated)})

    def with_revised_steps(self, titles: Sequence[str]) -> ExecutionPlan:
        """Keep finished steps and replace unfinished ones with ``titles``."""
        kept = [step for step in self.steps if step.status == "done"]
        start = len(kept) + 1
        added = [
            ExecutionPlanStep(
                id=f"s{start + idx}",
                title=title.strip(),
                status="in_progress" if idx == 0 else "pending",
            )
            for idx, title in enumerate(titles)
            if title.strip()
        ]
        return self.model_copy(update={"steps": (*kept, *added)})

    def mark_remaining_done(self) -> ExecutionPlan:
        """Mark active pending/in-progress steps done when a turn finishes cleanly."""
        updated = tuple(
            step.model_copy(update={"status": "done"})
            if step.status in _ACTIVE_STATUSES
            else step
            for step in self.steps
        )
        return self.model_copy(update={"steps": updated})

    def has_failed_steps(self) -> bool:
        return any(step.status == "failed" for step in self.steps)

    def checklist_text(self) -> str:
        lines = [f"Goal: {self.goal}"]
        for step in self.steps:
            suffix = f" ({step.note})" if step.note else ""
            lines.append(f"- [{step.status}] {step.id}: {step.title}{suffix}")
        return "\n".join(lines)


__all__ = [
    "EXECUTION_PLAN_PART",
    "ExecutionPlan",
    "ExecutionPlanStep",
    "PlanStepStatus",
]
