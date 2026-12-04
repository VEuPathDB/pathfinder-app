from __future__ import annotations

from typing import Annotated, Literal

from pydantic import ConfigDict, Discriminator, Field
from veupathdb.model import CamelModel

from strategist.domain.strategy.words import words_of


class TailRule(CamelModel):
    model_config = ConfigDict(frozen=True)

    end: Literal["low", "high"]
    percent: Literal[5, 10]


class PickTail(CamelModel):
    model_config = ConfigDict(frozen=True)

    kind: Literal["pick_tail"] = "pick_tail"
    rule: TailRule
    variable_name: str = ""


class PickClass(CamelModel):
    model_config = ConfigDict(frozen=True)

    kind: Literal["pick_class"] = "pick_class"
    entity_id: str
    variable_id: str
    value: str


OptionBinding = Annotated[PickTail | PickClass, Discriminator("kind")]


class TypedOption(CamelModel):
    """One option a question card offers, and what answering it binds."""

    model_config = ConfigDict(frozen=True)

    id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    description: str = ""
    binding: OptionBinding


def option_id(label: str) -> str:
    """The option's id: the words of its label, joined by hyphens."""
    return "-".join(words_of(label)) or label


def binding_key(option: TypedOption) -> str:
    """What answering the option binds."""
    return option.binding.model_dump_json()
