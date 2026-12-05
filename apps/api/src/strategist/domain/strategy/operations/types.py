from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal, get_args

from pydantic import Discriminator, Field
from veupathdb.domain.parameters import ParamValue
from veupathdb.domain.strategy import (
    ColocationParams,
    CombineOp,
    StepFilter,
    StrategyStepNode,
    generate_step_id,
)
from veupathdb.model import CamelModel


class DeleteResolution(StrEnum):
    COLLAPSE_COMBINE = "collapse-combine"
    ORPHAN_SIBLING = "orphan-sibling"
    DELETE_SUBTREE = "delete-subtree"
    PROMOTE_PRIMARY = "promote-primary"
    DELETE_STRATEGY = "delete-strategy"


class AttachNewRoot(CamelModel):
    mode: Literal["new-root"] = "new-root"


class AttachIntoSlot(CamelModel):
    mode: Literal["into-slot"] = "into-slot"
    target_step_id: str
    slot: Literal["primary", "secondary"]


AttachPoint = Annotated[
    AttachNewRoot | AttachIntoSlot,
    Discriminator("mode"),
]


class AddLeafOp(CamelModel):
    kind: Literal["addLeaf"] = "addLeaf"
    step: StrategyStepNode
    attach: AttachPoint


class CombineStep(CamelModel):
    id: str = Field(default_factory=generate_step_id)
    operator: CombineOp
    colocation_params: ColocationParams | None = None
    display_name: str | None = None


class AddCombineOp(CamelModel):
    kind: Literal["addCombine"] = "addCombine"
    step: CombineStep
    left_id: str
    right_id: str


class AddTransformOp(CamelModel):
    kind: Literal["addTransform"] = "addTransform"
    step: StrategyStepNode
    input_id: str
    mode: Literal["before-consumer", "new-root"]


class DeleteStepOp(CamelModel):
    kind: Literal["deleteStep"] = "deleteStep"
    step_id: str
    resolution: DeleteResolution


class ReplaceSubtreeOp(CamelModel):
    kind: Literal["replaceSubtree"] = "replaceSubtree"
    step_id: str
    subtree: StrategyStepNode


class UpdateStepParamsOp(CamelModel):
    kind: Literal["updateStepParams"] = "updateStepParams"
    step_id: str
    parameters: dict[str, ParamValue]


class UpdateCombineOperatorOp(CamelModel):
    kind: Literal["updateCombineOperator"] = "updateCombineOperator"
    step_id: str
    operator: CombineOp
    colocation_params: ColocationParams | None = None


class UpdateStepMetaOp(CamelModel):
    kind: Literal["updateStepMeta"] = "updateStepMeta"
    step_id: str
    display_name: str


class SetStepFilterOp(CamelModel):
    kind: Literal["setStepFilter"] = "setStepFilter"
    step_id: str
    filter: StepFilter


class UpdateStrategyMetaOp(CamelModel):
    kind: Literal["updateStrategyMeta"] = "updateStrategyMeta"
    name: str | None = None
    description: str | None = None


class DuplicateStepOp(CamelModel):
    kind: Literal["duplicateStep"] = "duplicateStep"
    source_step_id: str
    duplicate_step_id: str
    combine_step_id: str
    combine_display_name: str | None = None


class WireInputOp(CamelModel):
    kind: Literal["wireInput"] = "wireInput"
    target_step_id: str
    slot: Literal["primary", "secondary"]
    source_step_id: str


class ReplaceStrategyOp(CamelModel):
    """Whole-strategy replacement; used by undo/redo replay."""

    kind: Literal["replaceStrategy"] = "replaceStrategy"
    root: StrategyStepNode
    name: str | None = None
    description: str | None = None


GraphOperation = Annotated[
    AddLeafOp
    | AddCombineOp
    | AddTransformOp
    | DuplicateStepOp
    | DeleteStepOp
    | ReplaceSubtreeOp
    | UpdateStepParamsOp
    | UpdateCombineOperatorOp
    | UpdateStepMetaOp
    | SetStepFilterOp
    | UpdateStrategyMetaOp
    | WireInputOp
    | ReplaceStrategyOp,
    Discriminator("kind"),
]

# Every operation a batch may carry. None of them removes a step, and the three
# that would - deleteStep, replaceStrategy and replaceSubtree - go through a
# tool of their own, which decides what the removal leaves behind.
EditableOperation = Annotated[
    AddLeafOp
    | AddCombineOp
    | AddTransformOp
    | DuplicateStepOp
    | UpdateStepParamsOp
    | UpdateCombineOperatorOp
    | UpdateStepMetaOp
    | UpdateStrategyMetaOp
    | WireInputOp,
    Discriminator("kind"),
]


def _tags_of(union: object) -> frozenset[str]:
    """The ``kind`` each member of a discriminated operation union declares."""
    members = get_args(get_args(union)[0])
    return frozenset(str(model.model_fields["kind"].default) for model in members)


EDITABLE_KINDS = _tags_of(EditableOperation)
"""The tags a batch carries."""

RemovingOperation = Annotated[
    DeleteStepOp | ReplaceSubtreeOp | ReplaceStrategyOp,
    Discriminator("kind"),
]

KINDS_A_BATCH_REFUSES = _tags_of(RemovingOperation)
"""The tags only a tool of their own carries, because each removes steps."""
