from __future__ import annotations

from pydantic import ValidationError

from strategist.services.experiment.search_reads import SearchCount


class UnreadCountError(ValueError):
    pass


def counted_search(tool: str, output: str) -> SearchCount:
    try:
        return SearchCount.model_validate_json(output)
    except ValidationError as exc:
        msg = f"a {tool} output is no SearchCount: {output[:200]}"
        raise UnreadCountError(msg) from exc


__all__ = ["UnreadCountError", "counted_search"]
