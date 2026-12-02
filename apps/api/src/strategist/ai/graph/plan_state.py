from __future__ import annotations

from typing import Literal

from pydantic import Field
from veupathdb.domain.strategy import StrategyAst

from strategist.ai.graph.thread_requirements import ThreadRequirements
from strategist.domain.pending_plan import PendingPlan, WaitsOn, pending_plan
from strategist.domain.strategy.build_blocker import (
    BuildBlocker,
    build_blocker,
    waits_on_an_answer,
)
from strategist.domain.strategy.constraints import Constraint
from strategist.domain.strategy.operational_spec import OperationalSpec
from strategist.domain.strategy.organism_picks import asked_organisms
from strategist.domain.strategy.organism_remedy import OrthologyReach
from strategist.domain.strategy.requirement_lifecycle import (
    RetiredRequirement,
    followed_links,
    relinked,
)
from strategist.domain.strategy.site_set_reads import SiteSetReads


class PlanState(ThreadRequirements):
    operational_spec: OperationalSpec | None = None
    # The last spec the strategy was made to answer to, and the tree it held at
    # that moment. An edit is planned against the first; everything between the
    # second and the live tree was written outside this thread.
    answered_spec: OperationalSpec | None = None
    answered_graph: StrategyAst | None = None
    site_set: SiteSetReads = Field(default_factory=SiteSetReads, exclude=True)
    orthology_reach: OrthologyReach = Field(
        default_factory=OrthologyReach, exclude=True
    )

    def _hold(self, live: list[Constraint], retired: list[RetiredRequirement]) -> None:
        moved = followed_links(self.retired_requirements, retired, live)
        super()._hold(live, retired)
        if self.operational_spec is not None:
            self.operational_spec = relinked(self.operational_spec, moved)

    def organisms_asked(self) -> list[str]:
        spec = self.operational_spec
        criteria = [] if spec is None else spec.criteria
        return [
            pick.quote
            for _, pick in asked_organisms(
                self.requirements, self.organism_picks, criteria
            )
        ]

    def build_blocker(self) -> BuildBlocker | None:
        return build_blocker(
            self.operational_spec, self.open_questions, self.organisms_asked()
        )

    def waits_on_the_researcher(self, *, the_pass_asks: bool = False) -> bool:
        return the_pass_asks or waits_on_an_answer(self.build_blocker())

    def pending_plan(self, *, the_pass_asks: bool = False) -> PendingPlan | None:
        return pending_plan(
            self.answered_spec,
            self.operational_spec,
            sets_the_site=self.site_set.sets_the_site,
            waits_on=self._plan_waits_on(the_pass_asks=the_pass_asks),
        )

    def _plan_waits_on(self, *, the_pass_asks: bool) -> WaitsOn:
        if self.waits_on_the_researcher(the_pass_asks=the_pass_asks):
            return "answer"
        spec = self.operational_spec
        return "research" if spec is not None and spec.unfinished else "build"

    def withdraw_the_pending_plan(self) -> Literal["pending_plan", "unpushed_plan"]:
        waited = self.waits_on_the_researcher()
        self.operational_spec = (
            None
            if self.answered_spec is None
            else self.answered_spec.model_copy(deep=True)
        )
        self.open_questions = []
        return "pending_plan" if waited else "unpushed_plan"
