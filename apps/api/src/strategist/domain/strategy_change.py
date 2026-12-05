from __future__ import annotations

from collections.abc import Mapping, Sequence
from enum import StrEnum
from typing import Final

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field, computed_field
from veupathdb.domain.parameters import ParamValue
from veupathdb.domain.strategy import CombineOp, StrategyAst, StrategyStepNode, walk
from veupathdb_mcp.catalog import ParameterInfo

from strategist.domain.private_inputs import inputs_for_viewer
from strategist.domain.root_genes import GeneMoves
from strategist.domain.strategy.ast_diff import (
    StepDiff,
    StepMark,
    removed_nodes,
    step_diffs,
)
from strategist.domain.strategy.build_outcome import citable_count
from strategist.domain.strategy.combine_naming import (
    combine_display_name,
    given_by_a_researcher,
    step_label,
)
from strategist.domain.strategy.value_binding import plain_value
from strategist.domain.strategy.value_label import value_label

STRATEGY_CHANGE_PART: Final = "data-strategy-change"
_COMBINE: Final = "Combine"
_ARROW: Final = "->"

type Sheets = Mapping[str, Sequence[ParameterInfo]]


class ChangeKind(StrEnum):
    ADDED = "added"
    CHANGED = "changed"
    REMOVED = "removed"


_VERB: Final[dict[ChangeKind, str]] = {
    ChangeKind.ADDED: "Added",
    ChangeKind.CHANGED: "Changed",
    ChangeKind.REMOVED: "Removed",
}
_STARTED: Final = "Started with"


class SettingMove(CamelModel):
    model_config = ConfigDict(frozen=True)

    name: str = ""
    before: str | None = None
    after: str | None = None

    @property
    def text(self) -> str:
        values = [v for v in (self.before, self.after) if v is not None]
        moved = f" {_ARROW} ".join(values)
        return " ".join(part for part in (self.name, moved) if part)


class ChangeRow(CamelModel):
    model_config = ConfigDict(frozen=True)

    kind: ChangeKind
    step: str
    settings: tuple[SettingMove, ...] = ()

    @computed_field
    def verb(self) -> str:
        return self.verb_word()

    @computed_field
    def text(self) -> str:
        return self.line()

    def verb_word(self) -> str:
        return _VERB[self.kind]

    def line(self) -> str:
        shown = ", ".join(move.text for move in self.settings)
        match self.kind:
            case ChangeKind.ADDED if shown:
                return f"{self.step} ({shown})"
            case ChangeKind.CHANGED if shown:
                return f"{self.step}: {shown}"
            case _:
                return self.step


class HeadlineClause(CamelModel):
    model_config = ConfigDict(frozen=True)

    kind: ChangeKind
    verb: str
    rest: str


class VersionStep(CamelModel):
    model_config = ConfigDict(frozen=True)

    id: str
    display_name: str
    search_name: str
    kind: str
    operator: CombineOp | None = None
    primary_input_step_id: str | None = None
    secondary_input_step_id: str | None = None
    estimated_size: int | None = None
    mark: StepMark


class StrategyChange(CamelModel):
    model_config = ConfigDict(frozen=True)

    revision_id: int
    root_step_id: str | None = None
    steps: tuple[VersionStep, ...] = ()
    step_count: int = 0
    rows: tuple[ChangeRow, ...] = Field(min_length=1)
    headline: tuple[HeadlineClause, ...] = Field(min_length=1)
    count_before: int | None = None
    count_after: int | None = None
    added: GeneMoves | None = None
    dropped: GeneMoves | None = None
    private_input: bool = False

    def for_a_viewer(self) -> StrategyChange:
        if not self.private_input:
            return self
        return self.model_copy(
            update={
                "added": None if self.added is None else self.added.withheld(),
                "dropped": None if self.dropped is None else self.dropped.withheld(),
            }
        )


def _count(ast: StrategyAst, step_id: str) -> int | None:
    return citable_count(
        step_id, counts=ast.step_counts or {}, refused=ast.wdk_push_errors or {}
    )


def _is_search(node: StrategyStepNode) -> bool:
    return node.infer_kind() != "combine"


class _Labels:
    def __init__(self, node: StrategyStepNode, sheets: Sheets) -> None:
        self.sheet = list(sheets.get(node.search_name, ()))
        self.infos = {info.name: info for info in self.sheet}
        self.shown = inputs_for_viewer(
            node.parameters, include_account_reads=False
        ).shown

    def shown_in_order(self, names: set[str]) -> list[str]:
        listed = [info.name for info in self.sheet if info.name in names]
        return [
            name
            for name in [*listed, *sorted(names - set(listed))]
            if self._visible(name)
        ]

    def _visible(self, name: str) -> bool:
        info = self.infos.get(name)
        return info is None or (info.is_visible and not info.site_set)

    def name(self, name: str) -> str:
        info = self.infos.get(name)
        return name if info is None else info.display_name

    def value(self, name: str) -> str | None:
        value: ParamValue | None = self.shown.get(name)
        if value is None:
            return None
        info = self.infos.get(name)
        label = "" if info is None else value_label(value, info, self.sheet)
        return label or plain_value(value)


def _added_settings(node: StrategyStepNode, sheets: Sheets) -> tuple[SettingMove, ...]:
    labels = _Labels(node, sheets)
    return tuple(
        SettingMove(name=labels.name(name), after=after)
        for name in labels.shown_in_order(set(node.parameters))
        if (after := labels.value(name))
    )


def _changed_settings(diff: StepDiff, sheets: Sheets) -> tuple[SettingMove, ...]:
    was, node = diff.was, diff.node
    if was is None:
        return ()
    if was.operator is not None and node.operator is not None:
        if was.operator == node.operator:
            return ()
        return (
            SettingMove(
                before=combine_display_name(was.operator),
                after=combine_display_name(node.operator),
            ),
        )
    old, new = _Labels(was, sheets), _Labels(node, sheets)
    moves: list[SettingMove] = []
    for name in new.shown_in_order(set(diff.moved_parameters())):
        before, after = old.value(name), new.value(name)
        moves.append(
            SettingMove(name=new.name(name))
            if before is None or after is None
            else SettingMove(name=new.name(name), before=before, after=after)
        )
    return tuple(moves)


def _changed_name(node: StrategyStepNode) -> str:
    if node.operator is None or given_by_a_researcher(
        node.display_name, node.search_name
    ):
        return step_label(node)
    return _COMBINE


def _rows(
    diffs: Sequence[StepDiff], gone: Sequence[StrategyStepNode], sheets: Sheets
) -> list[ChangeRow]:
    return [
        *(
            ChangeRow(
                kind=ChangeKind.ADDED,
                step=step_label(d.node),
                settings=_added_settings(d.node, sheets),
            )
            for d in diffs
            if d.mark is StepMark.ADDED and _is_search(d.node)
        ),
        *(
            ChangeRow(
                kind=ChangeKind.CHANGED,
                step=_changed_name(d.node),
                settings=_changed_settings(d, sheets),
            )
            for d in diffs
            if d.mark is StepMark.CHANGED
        ),
        *(
            ChangeRow(kind=ChangeKind.REMOVED, step=step_label(node))
            for node in gone
            if _is_search(node)
        ),
    ]


def _steps(count: int) -> str:
    return "1 step" if count == 1 else f"{count} steps"


def _headline(rows: Sequence[ChangeRow], *, started: bool) -> list[HeadlineClause]:
    match rows:
        case [ChangeRow(kind=ChangeKind.CHANGED) as row]:
            return [
                HeadlineClause(kind=row.kind, verb=row.verb_word(), rest=row.line())
            ]
        case [row]:
            verb = _STARTED if started else row.verb_word()
            return [HeadlineClause(kind=row.kind, verb=verb, rest=row.step)]
    clauses: list[HeadlineClause] = []
    for kind in ChangeKind:
        count = sum(1 for row in rows if row.kind is kind)
        if count == 0:
            continue
        first = not clauses
        verb = _STARTED if started else _VERB[kind]
        clauses.append(
            HeadlineClause(
                kind=kind,
                verb=verb if first else verb.lower(),
                rest=_steps(count) if first else str(count),
            )
        )
    return clauses


def searches_to_label(
    before: StrategyAst | None, after: StrategyAst | None
) -> set[str]:
    """The searches whose sheets name the values a change row shows."""
    return {
        d.node.search_name
        for d in step_diffs(before, after)
        if d.mark in {StepMark.ADDED, StepMark.CHANGED} and _is_search(d.node)
    }


def _version_step(ast: StrategyAst, diff: StepDiff) -> VersionStep:
    node = diff.node
    return VersionStep(
        id=node.id,
        display_name=step_label(node),
        search_name=node.search_name,
        kind=node.infer_kind(),
        operator=node.operator,
        primary_input_step_id=node.primary_input_id,
        secondary_input_step_id=node.secondary_input_id,
        estimated_size=_count(ast, node.id),
        mark=diff.mark,
    )


def _reads_a_private_input(*asts: StrategyAst | None) -> bool:
    return any(
        inputs_for_viewer(node.parameters, include_account_reads=False).withheld
        for ast in asts
        if ast is not None
        for node in walk(ast.root)
    )


def strategy_change(
    *,
    revision_id: int,
    before: StrategyAst | None,
    after: StrategyAst | None,
    sheets: Sheets,
    moved: tuple[GeneMoves, GeneMoves] | None = None,
) -> StrategyChange | None:
    diffs = step_diffs(before, after)
    gone = removed_nodes(before, after)
    rows = _rows(diffs, gone, sheets)
    if not rows:
        return None
    return StrategyChange(
        revision_id=revision_id,
        root_step_id=None if after is None else after.root.id,
        steps=() if after is None else tuple(_version_step(after, d) for d in diffs),
        step_count=sum(1 for d in diffs if _is_search(d.node)),
        rows=tuple(rows),
        headline=tuple(_headline(rows, started=before is None)),
        count_before=None if before is None else _count(before, before.root.id),
        count_after=None if after is None else _count(after, after.root.id),
        added=None if moved is None else moved[0],
        dropped=None if moved is None else moved[1],
        private_input=_reads_a_private_input(before, after),
    )


__all__ = [
    "STRATEGY_CHANGE_PART",
    "ChangeKind",
    "ChangeRow",
    "HeadlineClause",
    "SettingMove",
    "Sheets",
    "StrategyChange",
    "VersionStep",
    "searches_to_label",
    "strategy_change",
]
