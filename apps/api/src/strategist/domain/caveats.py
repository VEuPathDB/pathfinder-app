"""What the strategy does not answer as it stands: typed caveats, each worded
by one sentence of its own."""

from __future__ import annotations

from typing import Annotated

from pydantic import Discriminator

from strategist.domain.unrevisable_subset import UnrevisableSubsetCaveat
from strategist.domain.zero_combine import ZeroCombineCaveat

Caveat = Annotated[
    ZeroCombineCaveat | UnrevisableSubsetCaveat,
    Discriminator("kind"),
]

__all__ = ["Caveat"]
