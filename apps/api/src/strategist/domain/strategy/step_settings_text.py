from __future__ import annotations

from collections.abc import Callable

from veupathdb.domain.strategy import (
    ColocationParams,
    StepSettings,
)

from strategist.domain.strategy.operational_spec import Criterion

__all__ = [
    "OWN_LINES",
    "colocation_text",
    "criterion_settings",
    "settings_text",
]

OWN_LINES = frozenset({"search_name", "parameters"})
_NAMED_FIRST = ("operation", "strand")
_USUAL = ColocationParams().model_dump(by_alias=True)


def colocation_text(params: ColocationParams) -> str:
    stated = params.model_dump(by_alias=True)
    rest = [
        f"{name} {value}"
        for name, value in stated.items()
        if name not in _NAMED_FIRST and value != _USUAL[name]
    ]
    return f"colocation {', '.join([*(stated[n] for n in _NAMED_FIRST), *rest])}"


def _operator(settings: StepSettings) -> str | None:
    return None if settings.operator is None else f"operator {settings.operator.value}"


def _colocation(settings: StepSettings) -> str | None:
    params = settings.colocation_params
    return None if params is None else colocation_text(params)


def _filters(settings: StepSettings) -> str | None:
    if not settings.filters:
        return None
    return f"filters {', '.join(f.name for f in settings.filters)}"


def _weight(settings: StepSettings) -> str | None:
    return None if settings.wdk_weight is None else f"weight {settings.wdk_weight}"


def _expanded_strategy(settings: StepSettings) -> str | None:
    if settings.expanded_strategy_id is None or settings.expanded_name is not None:
        return None
    return f"expands strategy {settings.expanded_strategy_id}"


def _expanded_name(settings: StepSettings) -> str | None:
    name = settings.expanded_name
    return None if name is None else f'expands "{name}"'


_TEXTS: dict[str, Callable[[StepSettings], str | None]] = {
    "operator": _operator,
    "colocation_params": _colocation,
    "filters": _filters,
    "wdk_weight": _weight,
    "expanded_strategy_id": _expanded_strategy,
    "expanded_name": _expanded_name,
}


def settings_text(settings: StepSettings) -> str:
    texts = (
        _TEXTS[name](settings)
        for name in StepSettings.model_fields
        if name not in OWN_LINES
    )
    return ", ".join(text for text in texts if text)


def criterion_settings(criterion: Criterion) -> str:
    return settings_text(StepSettings(wdk_weight=criterion.weight))
