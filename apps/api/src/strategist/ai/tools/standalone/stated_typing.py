"""The values a model states for a search, read by each parameter's rule."""

from __future__ import annotations

from collections.abc import Awaitable, Mapping, Sequence
from types import MappingProxyType
from typing import Annotated, Literal, Self

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import Discriminator, Field, JsonValue, ValidationError, model_validator
from pydantic_ai.exceptions import ModelRetry
from veupathdb.domain.parameters import PHYLETIC_EXPRESSION_PARAM, ParamValue
from veupathdb.domain.strategy import (
    COMBINE_SEARCH_NAME,
    ColocationParams,
    CombineOp,
    StrategyStepNode,
    generate_step_id,
)
from veupathdb.errors import VEuPathDBError
from veupathdb_mcp.catalog import (
    BoundValues,
    MovedParentError,
    read_stated_context,
    read_stated_parameters,
)

from strategist.ai.capabilities.error_classification import (
    ErrorCategory,
    classify_error,
)
from strategist.domain.refusal import Check, Closing, Problem, Problems, RefusalKey
from strategist.domain.strategy.expression_handles import (
    StatedContext,
    UnheldHandleError,
)
from strategist.domain.strategy.operations import (
    AddCombineOp,
    AddLeafOp,
    AddTransformOp,
    DuplicateStepOp,
    EditableOperation,
    UpdateCombineOperatorOp,
    UpdateStepMetaOp,
    UpdateStepParamsOp,
    UpdateStrategyMetaOp,
    WireInputOp,
)
from strategist.domain.strategy.operations.types import AttachPoint
from strategist.domain.strategy.session import StrategyGraph
from strategist.platform.library_refusals import library_problems
from strategist.platform.refusals import ProblemsRefusal

_NOTHING_BOUND: Mapping[str, ParamValue] = MappingProxyType({})


async def _retrying[T](search_name: str, closing: Closing, read: Awaitable[T]) -> T:
    try:
        return await read
    except VEuPathDBError as exc:
        if classify_error(exc) is ErrorCategory.TRANSIENT:
            raise
        key = RefusalKey(check=Check.STATED_VALUE, search=search_name)
        named = Problems(
            found=tuple(
                Problem(key=p.key, sentence=f"{search_name}: {p.sentence}")
                for p in library_problems(exc, key).found
            )
        )
        raise ProblemsRefusal(named, closing) from exc


def resolved_stated(
    about: StatedContext,
    search_name: str,
    stated: Mapping[str, JsonValue],
    closing: Closing,
) -> dict[str, JsonValue]:
    try:
        return about.stated(stated)
    except UnheldHandleError as exc:
        key = RefusalKey(
            check=Check.STATED_VALUE,
            search=search_name,
            parameter=PHYLETIC_EXPRESSION_PARAM,
        )
        raise ProblemsRefusal(Problems.one(key, str(exc)), closing) from exc


async def typed_values(
    about: StatedContext,
    search_name: str,
    stated: Mapping[str, JsonValue],
    *,
    record_type: str | None = None,
    bound: Mapping[str, ParamValue] = _NOTHING_BOUND,
) -> BoundValues:
    return await _retrying(
        search_name,
        "Nothing was written.",
        read_stated_parameters(
            about.site_id,
            search_name,
            resolved_stated(about, search_name, stated, "Nothing was written."),
            about=about,
            record_type=record_type,
            bound=bound,
        ),
    )


async def typed_context_read(
    about: StatedContext,
    search_name: str,
    stated: Mapping[str, JsonValue],
    *,
    record_type: str | None = None,
    bound: Mapping[str, ParamValue] = _NOTHING_BOUND,
) -> tuple[BoundValues, list[MovedParentError]]:
    return await _retrying(
        search_name,
        "Nothing was read.",
        read_stated_context(
            about.site_id,
            search_name,
            resolved_stated(about, search_name, stated, "Nothing was read."),
            about=about,
            record_type=record_type,
            bound=bound,
        ),
    )


class StatedStepNode(CamelModel):
    search_name: str | None = None
    parameters: dict[str, JsonValue] = Field(default_factory=dict)
    primary_input: StatedStepNode | None = None
    secondary_input: StatedStepNode | None = None
    operator: CombineOp | None = None
    colocation_params: ColocationParams | None = None
    display_name: str | None = None
    expanded_name: str | None = None
    wdk_weight: int | None = None
    id: str = Field(default_factory=generate_step_id)

    @model_validator(mode="after")
    def _named(self) -> Self:
        if self.search_name is None and self.secondary_input is None:
            msg = "searchName is required on a search and on a transform"
            raise ValueError(msg)
        return self

    def search_names(self) -> list[str]:
        inputs = (self.primary_input, self.secondary_input)
        below = [name for node in inputs if node for name in node.search_names()]
        return [*below, *([self.search_name] if self.search_name else [])]


async def typed_tree(about: StatedContext, node: StatedStepNode) -> StrategyStepNode:
    primary, secondary = [
        None if child is None else await typed_tree(about, child)
        for child in (node.primary_input, node.secondary_input)
    ]
    search_name = node.search_name or COMBINE_SEARCH_NAME
    parameters = await typed_values(about, search_name, node.parameters)
    try:
        return StrategyStepNode(
            id=node.id,
            search_name=search_name,
            parameters=dict(parameters),
            primary_input=primary,
            secondary_input=secondary,
            operator=node.operator,
            colocation_params=node.colocation_params,
            display_name=node.display_name,
            expanded_name=node.expanded_name,
            wdk_weight=node.wdk_weight,
        )
    except ValidationError as exc:
        raise ModelRetry(str(exc)) from exc


class StatedAddLeafOp(CamelModel):
    kind: Literal["addLeaf"] = "addLeaf"
    step: StatedStepNode
    attach: AttachPoint


class StatedAddTransformOp(CamelModel):
    kind: Literal["addTransform"] = "addTransform"
    step: StatedStepNode
    input_id: str
    mode: Literal["before-consumer", "new-root"]


class StatedUpdateStepParamsOp(CamelModel):
    kind: Literal["updateStepParams"] = "updateStepParams"
    step_id: str
    parameters: dict[str, JsonValue]


StatedOperation = Annotated[
    StatedAddLeafOp
    | AddCombineOp
    | StatedAddTransformOp
    | StatedUpdateStepParamsOp
    | DuplicateStepOp
    | UpdateCombineOperatorOp
    | UpdateStepMetaOp
    | UpdateStrategyMetaOp
    | WireInputOp,
    Discriminator("kind"),
]


async def typed_operation(
    about: StatedContext,
    op: StatedOperation,
    searches: Mapping[str, str],
    held: Mapping[str, Mapping[str, ParamValue]],
) -> EditableOperation:
    match op:
        case StatedAddLeafOp(step=step, attach=attach):
            return AddLeafOp(step=await typed_tree(about, step), attach=attach)
        case StatedAddTransformOp(step=step, input_id=input_id, mode=mode):
            tree = await typed_tree(about, step)
            return AddTransformOp(step=tree, input_id=input_id, mode=mode)
        case StatedUpdateStepParamsOp(step_id=step_id, parameters=stated):
            if step_id not in searches:
                msg = f"No step {step_id!r} runs a search. Steps: {sorted(searches)}."
                raise ModelRetry(msg)
            values = await typed_values(
                about, searches[step_id], stated, bound=held.get(step_id, {})
            )
            return UpdateStepParamsOp(step_id=step_id, parameters=dict(values))
        case _:
            return op


async def typed_operations(
    about: StatedContext, graph: StrategyGraph, ops: Sequence[StatedOperation]
) -> list[EditableOperation]:
    searches = {
        step_id: step.search_name
        for step_id, step in graph.steps.items()
        if step.search_name
    }
    held = {step_id: step.parameters for step_id, step in graph.steps.items()}
    typed: list[EditableOperation] = []
    for op in ops:
        read = await typed_operation(about, op, searches, held)
        match read:
            case AddLeafOp(step=step) | AddTransformOp(step=step):
                searches[step.id] = step.search_name
                held[step.id] = step.parameters
            case UpdateStepParamsOp(step_id=step_id, parameters=parameters):
                held[step_id] = {**held.get(step_id, {}), **parameters}
            case _:
                pass
        typed.append(read)
    return typed
