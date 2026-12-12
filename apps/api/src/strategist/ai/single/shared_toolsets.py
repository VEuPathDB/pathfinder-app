from __future__ import annotations

from typing import Any

from pydantic_ai import RunContext, Tool
from pydantic_ai.toolsets import AbstractToolset, FunctionToolset

from strategist.ai.graph.runtime import one_toolset
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.retrieval_toolset import recording_retrievals
from strategist.ai.tools.standalone.control_sets import (
    offered_where_control_set_attached,
)
from strategist.ai.tools.standalone.optimization import (
    optimize_search_parameters,
    sweep_can_run,
)
from strategist.ai.tools.toolsets._refusals import RefusalMemoryToolset
from strategist.platform.refusals import KeyedRefusalToolset


def turn_tool_sources(ctx: RunContext[LeadDeps]) -> AbstractToolset[Any] | None:
    return recording_retrievals(one_toolset(ctx.deps.runtime.tool_sources), ctx.deps)


def build_sweep_toolset() -> AbstractToolset[LeadDeps]:
    base: FunctionToolset[LeadDeps] = FunctionToolset(
        tools=[
            Tool(
                optimize_search_parameters,
                sequential=True,
                requires_approval=True,
                max_retries=3,
                args_validator=sweep_can_run,
                prepare=offered_where_control_set_attached,
            ),
        ],
    )
    return KeyedRefusalToolset(wrapped=RefusalMemoryToolset(wrapped=base))
