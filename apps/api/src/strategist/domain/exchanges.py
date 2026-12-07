"""The last exchanges of a conversation as the researcher read them, which the
turn router and the message reader read."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict

EXCHANGE_WINDOW = 6

type ExchangeKind = Literal["message", "card_answer", "task_result"]


class Exchange(CamelModel):
    """One exchange: what the researcher wrote or answered, the reply they read
    with each reference rendered, and the card the reply ended on."""

    model_config = ConfigDict(frozen=True)

    kind: ExchangeKind = "message"
    said: str = ""
    reply: str = ""
    card: str = ""

    def empty(self) -> bool:
        return not (self.said or self.reply or self.card)

    def lines(self) -> list[str]:
        opening = {
            "message": f"Researcher: {self.said}",
            "card_answer": f"Researcher answered the card: {self.said}",
            "task_result": "A background task finished.",
        }[self.kind]
        return [
            opening,
            *([f"You replied: {self.reply}"] if self.reply else []),
            *([f"You asked on a card: {self.card}"] if self.card else []),
        ]


def approval_card(tool_name: str) -> str:
    return f"approve {tool_name.replace('_', ' ')}"


def kept_exchanges(held: Sequence[Exchange], exchange: Exchange) -> list[Exchange]:
    """The held exchanges with this one, the last ``EXCHANGE_WINDOW`` of them."""
    if exchange.empty():
        return list(held)
    return [*held, exchange][-EXCHANGE_WINDOW:]


def exchanges_text(exchanges: Sequence[Exchange]) -> str:
    return "\n\n".join("\n".join(exchange.lines()) for exchange in exchanges)


__all__ = [
    "EXCHANGE_WINDOW",
    "Exchange",
    "ExchangeKind",
    "approval_card",
    "exchanges_text",
    "kept_exchanges",
]
