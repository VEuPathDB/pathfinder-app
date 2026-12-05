from __future__ import annotations

from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo

from strategist.ai.single.check_strategy import JUDGE_VERDICT


def judge_reply(info: AgentInfo) -> ModelResponse | None:
    if not any(tool.name == JUDGE_VERDICT for tool in info.output_tools):
        return None
    return ModelResponse(
        parts=[ToolCallPart(JUDGE_VERDICT, {"matches_the_request": True})]
    )
