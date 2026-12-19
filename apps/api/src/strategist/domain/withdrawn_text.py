"""The mark on a streamed text part the runtime discarded, and the reply text a
reader of the chunk log takes from the parts it was not put on."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from pydantic import BaseModel, ConfigDict, Field, JsonValue

_OWNER = "strategist"

type TextMetadata = Mapping[str, Mapping[str, JsonValue]]


class _Mark(BaseModel):
    model_config = ConfigDict(extra="ignore")

    withdrawn: bool = False


class _MarkedMetadata(BaseModel):
    model_config = ConfigDict(extra="ignore")

    strategist: _Mark = Field(default_factory=_Mark)


def withdrawn_metadata(given: TextMetadata | None) -> dict[str, dict[str, JsonValue]]:
    """The metadata of a text part's end, marked as withdrawn."""
    kept = {owner: dict(entries) for owner, entries in (given or {}).items()}
    return {**kept, _OWNER: _Mark(withdrawn=True).model_dump()}


def is_withdrawn(metadata: TextMetadata | None) -> bool:
    return _MarkedMetadata.model_validate(metadata or {}).strategist.withdrawn


@dataclass
class ShownText:
    """The text parts of one message, each joined by its id, in the order they
    began."""

    _parts: dict[str, list[str]] = field(default_factory=dict)
    _withdrawn: set[str] = field(default_factory=set)

    def read(
        self, kind: str, part_id: str, delta: str, metadata: TextMetadata | None
    ) -> None:
        match kind:
            case "text-start":
                self._parts.setdefault(part_id, [])
            case "text-delta":
                self._parts.setdefault(part_id, []).append(delta)
            case "text-end" if is_withdrawn(metadata):
                self._withdrawn.add(part_id)
            case _:
                return

    def texts(self) -> list[str]:
        return [
            "".join(deltas)
            for part_id, deltas in self._parts.items()
            if part_id not in self._withdrawn
        ]

    def text(self) -> str:
        return "\n\n".join(part.strip() for part in self.texts() if part.strip())


__all__ = ["ShownText", "TextMetadata", "is_withdrawn", "withdrawn_metadata"]
