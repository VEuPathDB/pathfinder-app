from __future__ import annotations

from dataclasses import replace

import pytest
from pydantic import JsonValue
from pydantic_ai import RunContext
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel
from veupathdb.domain.parameters import MultiPickValue
from veupathdb.domain.strategy import CombineOp, StrategyStepNode, flatten_tree

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.single.check_strategy import check_strategy
from strategist.domain.exchanges import Exchange
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.domain.strategy.strategy_check import AskedValue, StrategyCheck
from strategist.services.strategies.sync_state import WDKSyncState
from strategist.tests._support.run_context import lead_run_context
from strategist.tests._support.tool_returns import returned

CF = "Cytauxzoon felis strain Winnie"
ASKED = [
    AskedValue(search_name="GenesWithSignalPeptide", parameter="organism", value=[CF])
]
LINE = (
    "signal: Signal peptide | search=GenesWithSignalPeptide | operator=None "
    f'| inputs=[] | parameters={{"organism": ["{CF}"]}} | count=288 genes'
)


class Judge:
    def __init__(self, verdict: dict[str, JsonValue]) -> None:
        self.verdict = verdict
        self.prompts: list[str] = []
        self.instructions: list[str | None] = []

    def answer(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        match messages:
            case [
                ModelRequest(parts=[UserPromptPart(content=str() as prompt)]) as asked
            ]:
                self.instructions.append(asked.instructions)
                self.prompts.append(prompt)
            case _:
                pytest.fail(f"the judge was asked {messages}")
        return ModelResponse(
            parts=[ToolCallPart(info.output_tools[0].name, self.verdict)]
        )


def judged_session() -> StrategySession:
    session = StrategySession(site_id="piroplasmadb")
    graph = StrategyGraph(graph_id="g1", name="Signal", site_id="piroplasmadb")
    graph.record_type = "transcript"
    graph.steps = flatten_tree(
        StrategyStepNode(
            id="signal",
            search_name="GenesWithSignalPeptide",
            display_name="Signal peptide",
            parameters={"organism": MultiPickValue(values=[CF])},
        )
    )
    graph.recompute_roots()
    session.graph = graph
    session.sync_state = WDKSyncState(step_counts={"signal": 288})
    return session


def judged_context(
    judge: Judge, session: StrategySession | None = None
) -> RunContext[LeadDeps]:
    ctx = lead_run_context(
        site_id="piroplasmadb",
        user_prompt="Only the ones in Winnie, please.",
        strategy_session=session or judged_session(),
    )
    ctx.deps.state.domain.exchanges = [
        Exchange(
            said="Genes with a GPI anchor or a signal peptide.", reply="Built it."
        ),
        Exchange(reply="A background task finished.", kind="task_result"),
        Exchange(said="Keep the signal peptide step.", kind="card_answer"),
    ]
    return replace(ctx, model=FunctionModel(judge.answer))


async def checked(
    ctx: RunContext[LeadDeps],
    asked: list[AskedValue],
    asked_operators: list[CombineOp] | None = None,
) -> StrategyCheck:
    return returned(await check_strategy(ctx, asked, asked_operators), StrategyCheck)
