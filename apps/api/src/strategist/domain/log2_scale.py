"""The scale a parameter's value is on, log2 or fold, and a number written on one
scale written on the other."""

from __future__ import annotations

import math
import re
from typing import Literal

Scale = Literal["log2", "fold"]

# A display name that names the log2 scale holds a log2 value; one that names
# a fold, and no log2, holds a fold.
_LOG2 = re.compile(r"\blog\s*2(?![\d.])", re.IGNORECASE)
_FOLD = re.compile(r"\bfold\b", re.IGNORECASE)
# A fold written with three significant digits comes back from a log2 value
# written at three decimals.
_LOG2_DECIMALS = 3


def scale_of(display_name: str) -> Scale | None:
    """The scale a parameter's display name names, if any."""
    if _LOG2.search(display_name):
        return "log2"
    if _FOLD.search(display_name):
        return "fold"
    return None


def on_scale(number: float, stated: Scale, site: Scale) -> float:
    """A number written on one scale, written on the site's."""
    if stated == site:
        return number
    if site == "log2":
        return round(math.log2(number), _LOG2_DECIMALS)
    return 2**number


def fold_label(display_name: str, value: str) -> str:
    """The fold a numeric value of a log2 parameter stands for, else nothing."""
    if scale_of(display_name) != "log2":
        return ""
    try:
        exponent = float(value)
    except ValueError:
        return ""
    return f"{2**exponent:.3g}-fold"


__all__ = [
    "Scale",
    "fold_label",
    "on_scale",
    "scale_of",
]
