"""What a test reads back after a turn: the live steps and the committed ops.

Both are stated in wire form, so an assertion names the value VEuPathDB is
sent rather than the Python object that carries it.
"""

from __future__ import annotations

from veupathdb.domain.parameters import ParamValue, to_wire


def wire(params: dict[str, ParamValue]) -> dict[str, str]:
    return {name: to_wire(value) for name, value in params.items()}
