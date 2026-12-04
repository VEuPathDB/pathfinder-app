from __future__ import annotations

_RELATION_ENDS = ("<", ">", "=")


def named_value(name: str, value: str) -> str:
    shown = name.rstrip()
    joint = " " if shown.endswith(_RELATION_ENDS) else ": "
    return f"{shown}{joint}{value}"
