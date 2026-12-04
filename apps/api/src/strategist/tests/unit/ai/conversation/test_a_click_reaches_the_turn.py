from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from strategist.ai.conversation._turn_helpers import (
    build_turn_start,
    clicked_row_input,
)
from strategist.ai.conversation.request_body import ChatRequestBody
from strategist.domain.follow_ups import ClickedRow

MESSAGE = UUID(int=21)


def _body(**fields: Any) -> ChatRequestBody:
    return ChatRequestBody.model_validate(
        {
            "conversationId": str(uuid4()),
            "siteId": "plasmodb",
            "messages": [
                {
                    "id": str(MESSAGE),
                    "role": "user",
                    "parts": [{"type": "text", "text": "Keep those in blood stages"}],
                }
            ],
            **fields,
        }
    )


def _input(body: ChatRequestBody) -> dict[str, ClickedRow]:
    start = build_turn_start(
        body, uuid4(), turn_message_id=uuid4(), turn_start_event_id=0
    )
    return clicked_row_input(body, start)


def test_a_click_names_its_row_and_the_message_it_rode() -> None:
    assert _input(_body(rowId="r12")) == {
        "clicked_row": ClickedRow(row_id="r12", message_id=MESSAGE)
    }


def test_a_typed_message_carries_no_click() -> None:
    assert _input(_body()) == {}


def test_a_resumed_turn_carries_no_click() -> None:
    body = ChatRequestBody.model_validate(
        {
            "conversationId": str(uuid4()),
            "rowId": "r1",
            "messages": [
                {
                    "id": str(uuid4()),
                    "role": "assistant",
                    "parts": [
                        {
                            "type": "tool-remember",
                            "toolCallId": "call-1",
                            "state": "approval-responded",
                            "input": {},
                            "approval": {"id": "approval-1", "approved": True},
                        }
                    ],
                }
            ],
        }
    )
    assert body.is_approval_resume
    assert _input(body) == {}


@pytest.mark.parametrize("row_id", ["", "1", "r", "row1", "r1; drop", "r" + "1" * 40])
def test_a_row_id_out_of_shape_is_refused(row_id: str) -> None:
    with pytest.raises(ValidationError, match=r"row_id|rowId"):
        _body(rowId=row_id)
