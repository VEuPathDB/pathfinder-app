from __future__ import annotations

_RELATION_ENDS = ("<", ">", "=")


def name_joint(name: str) -> str:
    shown = name.rstrip()
    joint = " " if shown.endswith(_RELATION_ENDS) else ": "
    return f"{shown}{joint}"


def named_value(name: str, value: str) -> str:
    return f"{name_joint(name)}{value}"
