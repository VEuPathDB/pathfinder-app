from __future__ import annotations

from typing import Final, Literal

from pydantic import BaseModel, ConfigDict

type ThreadMode = Literal["auto", "explore", "build"]
type TurnRoute = Literal["explore", "build"]

EXPLORE_PHASE: Final = "explore"
SINGLE_PHASE: Final = "single"
PLAN_EXECUTE_PHASE: Final = "plan_execute"
PARKED_PHASES: Final = frozenset({EXPLORE_PHASE, SINGLE_PHASE, PLAN_EXECUTE_PHASE})


def route_of_parked_phase(phase: str) -> TurnRoute:
    del phase
    return "build"


class KeptThreadMode(BaseModel):
    model_config = ConfigDict(frozen=True, from_attributes=True)

    mode: ThreadMode = "auto"
