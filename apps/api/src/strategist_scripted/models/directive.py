"""The arc token a test message carries, and the arc it names.

A token that is nearly right fails: a misspelt spec must never play the echo.
"""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict

ECHO = "echo"

# Anything shaped like a token is read, so a malformed one can be refused.
_LOOSE = re.compile(r"\[\[\s*arc\s*:([^\]]*)\]\]", re.IGNORECASE)
_NAME = re.compile(r"[a-z0-9-]+")


class MalformedTokenError(ValueError):
    """A message carries a token the mock cannot read as one arc."""


class ArcDirective(BaseModel):
    """The arc a message asks the mock to play."""

    model_config = ConfigDict(frozen=True)

    arc: str = ECHO


def directive_of(text: str) -> ArcDirective:
    """The arc the token names, else the echo."""
    names: list[str] = []
    for found in _LOOSE.finditer(text):
        name = found.group(1)
        if found.group(0) != f"[[arc:{name}]]" or _NAME.fullmatch(name) is None:
            msg = f"{found.group(0)!r} is no arc token; write [[arc:<name>]]"
            raise MalformedTokenError(msg)
        names.append(name)
    if len(names) > 1:
        msg = f"A message names one arc, and this one names {names}"
        raise MalformedTokenError(msg)
    return ArcDirective(arc=names[0]) if names else ArcDirective()


def without_tokens(text: str) -> str:
    """The text a researcher wrote, with the tokens taken out."""
    return _LOOSE.sub("", text).strip()
