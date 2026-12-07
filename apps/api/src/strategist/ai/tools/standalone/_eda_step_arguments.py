"""The place an export call names, as its argument types."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from veupathdb.domain.strategy import CombineOp


class _Argument(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class IntoSlot(_Argument):
    kind: Literal["into_slot"]
    attach_to_step_id: str = Field(description="The combine step to wire this into.")
    slot: Literal["primary", "secondary"] = Field(
        description="Which input of that combine to fill. It must be empty."
    )


class InPlaceOf(_Argument):
    kind: Literal["replace"]
    replace_step_id: str = Field(description="The step this export takes the place of.")


class BesideRoot(_Argument):
    kind: Literal["beside_root"]
    operator: CombineOp = Field(
        description="The operator of the new combine over the old root and the export."
    )


StrategyPlacement = Annotated[
    IntoSlot | InPlaceOf | BesideRoot, Field(discriminator="kind")
]


def replaced_step(placement: StrategyPlacement | None) -> str | None:
    match placement:
        case InPlaceOf(replace_step_id=step_id):
            return step_id
        case _:
            return None


__all__ = [
    "BesideRoot",
    "InPlaceOf",
    "IntoSlot",
    "StrategyPlacement",
    "replaced_step",
]
