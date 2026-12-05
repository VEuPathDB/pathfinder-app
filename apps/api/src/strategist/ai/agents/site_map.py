from __future__ import annotations

from strategist.services.site_map import site_map_lines


def with_site_map(instructions: str) -> str:
    listed = "".join(f"- {line}\n" for line in site_map_lines())
    return f"{instructions}\n## The sites\n{listed}"
