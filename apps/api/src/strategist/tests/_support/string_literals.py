from __future__ import annotations

import ast


def _text(node: ast.AST) -> str | None:
    match node:
        case ast.Constant(value=str() as text):
            return text
        case ast.JoinedStr(values=parts):
            return "".join(filter(None, map(_text, parts)))
        case _:
            return None
