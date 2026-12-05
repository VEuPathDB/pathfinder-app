from __future__ import annotations

from pydantic_ai.ui.vercel_ai.request_types import FileUIPart

from strategist.ai.graph.runtime import Context
from strategist.ai.graph.state import PipelineState
from strategist.ai.lead.message_reader import (
    AttachedFile,
    ReaderInput,
    reads_off_topic,
)
from strategist.ai.scripted import scripted
from strategist.domain.exchanges import exchanges_text
from strategist.domain.strategy.session import StrategyGraph
from strategist.platform.model_keys import is_mock_deployment


def _strategy(graph: StrategyGraph | None) -> tuple[str, list[str]]:
    if graph is None or not graph.steps:
        return "(no strategy yet)", []
    steps = [
        f"{step.id}: {step.display_label}"
        + (
            f" ({step.operator.value} of {', '.join(step.input_ids())})"
            if step.operator is not None
            else ""
        )
        for step in graph.steps.values()
    ]
    return f"{graph.name}: {len(steps)} steps", steps


async def read_off_topic(state: PipelineState, context: Context) -> bool:
    if is_mock_deployment():
        return scripted().off_topic(state)
    strategy, steps = _strategy(context.strategy_session.get_graph(None))
    return await reads_off_topic(
        ReaderInput(
            conversation=exchanges_text(state.domain.exchanges),
            strategy=strategy,
            steps=steps,
            message=state.user_prompt,
            files=[
                AttachedFile(
                    name=part.filename or "an unnamed file", media_type=part.media_type
                )
                for part in state.user_parts
                if isinstance(part, FileUIPart)
            ],
        )
    )


__all__ = ["read_off_topic"]
