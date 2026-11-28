from collections.abc import Callable
from dataclasses import replace
from typing import Any

from strategist.ai.scripted import ScriptedDeployment
from strategist_scripted import SCRIPTED
from strategist_scripted.models.approval import approval_answer


def scripted_with(**changes: Any) -> Callable[[], ScriptedDeployment]:
    changed = replace(SCRIPTED, **changes)
    return lambda: changed


def approving(*replies: str) -> Callable[[], ScriptedDeployment]:
    return scripted_with(
        approval=lambda words: approval_answer(approved=words in replies)
    )
