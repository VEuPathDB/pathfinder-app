from __future__ import annotations

from typing import Final, Literal

from pydantic import BaseModel, ConfigDict

type ThreadMode = Literal["auto", "explore", "build"]
type TurnRoute = Literal["explore", "build"]
type BuildAgent = Literal["pipeline", "single"]

EXPLORE_PHASE: Final = "explore"
READINGS_PHASE: Final = "readings"
SINGLE_PHASE: Final = "single"
BUILD_PROBABILITY_FLOOR: Final = 0.65


def route_of_build_probability(probability: float | None) -> TurnRoute:
    if probability is not None and probability >= BUILD_PROBABILITY_FLOOR:
        return "build"
    return "explore"


def route_of_parked_phase(phase: str) -> TurnRoute:
    return "explore" if phase == EXPLORE_PHASE else "build"


class KeptThreadMode(BaseModel):
    model_config = ConfigDict(frozen=True, from_attributes=True)

    mode: ThreadMode = "auto"
    build_agent: BuildAgent = "pipeline"
