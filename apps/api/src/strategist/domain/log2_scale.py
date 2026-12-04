"""The scale a parameter's value is on, log2 or fold, and a number written on one
scale written on the other."""

from __future__ import annotations

import math
from typing import Literal

Scale = Literal["log2", "fold"]

# A fold written with three significant digits comes back from a log2 value
# written at three decimals.
_LOG2_DECIMALS = 3


def on_scale(number: float, stated: Scale, site: Scale) -> float:
    """A number written on one scale, written on the site's."""
    if stated == site:
        return number
    if site == "log2":
        return round(math.log2(number), _LOG2_DECIMALS)
    return 2**number


__all__ = [
    "Scale",
    "on_scale",
]
