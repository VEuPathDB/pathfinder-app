"""A batch in the catalog's own form."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from types import MappingProxyType

from veupathdb.domain import SearchContext
from veupathdb.domain.parameters import ParamValue
from veupathdb.domain.strategy import StepValidation, wdk_search_name
from veupathdb_mcp.catalog import (
    ValidationCallbacks,
    make_validation_callbacks,
    validate_parameters,
)

from strategist.domain.strategy.operations import GraphOperation, UpdateStepParamsOp
from strategist.domain.strategy.session import StrategyGraph
from strategist.services.strategies.record_classes import search_record_types
from strategist.services.strategies.step_search import names_a_wdk_question

NO_VERDICTS: Mapping[str, StepValidation] = MappingProxyType({})


def unmoved(
    values: Mapping[str, ParamValue], held: Mapping[str, ParamValue]
) -> dict[str, ParamValue]:
    """The values a node carries that the step already holds, in the held form."""
    return {
        name: held[name]
        for name, value in values.items()
        if name in held and held[name] == value
    }


async def _canonical_params_op(
    op: UpdateStepParamsOp,
    *,
    graph: StrategyGraph,
    validations: Mapping[str, StepValidation],
    site_id: str,
    callbacks: ValidationCallbacks,
) -> UpdateStepParamsOp:
    step = graph.get_step(op.step_id)
    if step is None or not names_a_wdk_question(step):
        return op
    name = wdk_search_name(step)
    listed = await search_record_types(site_id, [name])
    search = SearchContext(site_id, step.record_class or listed.get(name, ""), name)
    validated = await validate_parameters(
        search,
        stated=dict(op.parameters),
        context=step.parameters,
        held_validation=validations.get(step.id),
        callbacks=callbacks,
        about=None,
    )
    return op.model_copy(
        update={
            "parameters": {
                name: validated.params[name]
                for name in op.parameters
                if name in validated.params
            }
        }
    )


async def canonical_ops(
    *,
    graph: StrategyGraph,
    site_id: str,
    ops: Sequence[GraphOperation],
    validations: Mapping[str, StepValidation] = NO_VERDICTS,
) -> list[GraphOperation]:
    callbacks = make_validation_callbacks(site_id)
    canonical: list[GraphOperation] = []
    for op in ops:
        match op:
            case UpdateStepParamsOp():
                canonical.append(
                    await _canonical_params_op(
                        op,
                        graph=graph,
                        validations=validations,
                        site_id=site_id,
                        callbacks=callbacks,
                    )
                )
            case _:
                canonical.append(op)
    return canonical
