from __future__ import annotations

from collections.abc import Mapping, Sequence
from enum import StrEnum
from typing import Final

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field, computed_field
from veupathdb.domain.parameters import (
    PHYLETIC_EXPRESSION_PARAM,
    ParamValue,
    PhyleticExpression,
    PhyleticTree,
    summarize_expression,
    to_wire,
)
from veupathdb.domain.strategy import CombineOp, StrategyAst, StrategyStepNode
from veupathdb_mcp.catalog import ParameterInfo

from strategist.domain.count_words import counted
from strategist.domain.named_value import named_value
from strategist.domain.root_genes import GeneMoves
from strategist.domain.strategy.ast_diff import (
    StepDiff,
    StepMark,
    removed_nodes,
    step_diffs,
)
from strategist.domain.strategy.build_outcome import citable_count
from strategist.domain.strategy.combine_naming import given_by_a_researcher, step_label
from strategist.domain.strategy.combine_words import combine_words
from strategist.domain.strategy.value_binding import filter_words, plain_value
from strategist.domain.strategy.value_label import value_label
from strategist.domain.strategy.value_text import summarize_list_value

STRATEGY_CHANGE_PART: Final = "data-strategy-change"
_INPUT_KINDS: Final = frozenset({"input-step", "input-dataset", "held"})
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
        if self.name and moved:
            return named_value(self.name, moved)
        return self.name or moved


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
    parameters: dict[str, ParamValue] = Field(default_factory=dict)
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

    @computed_field
    def steps_text(self) -> str:
        return counted(self.step_count, "step")

    @computed_field
    def count_text(self) -> str | None:
        if self.count_after is None:
            return None
        if self.count_before is None:
            return f"{self.count_after:,}"
        return f"{self.count_before:,} {_ARROW} {self.count_after:,}"

    @computed_field
    def added_text(self) -> str | None:
        return _moved("+", self.added)

    @computed_field
    def dropped_text(self) -> str | None:
        return _moved("-", self.dropped)


def _moved(sign: str, moves: GeneMoves | None) -> str | None:
    if moves is None:
        return None
    return f"{sign}{counted(moves.count or 0, 'gene')}"


def _count(ast: StrategyAst, step_id: str) -> int | None:
    return citable_count(
        step_id, counts=ast.step_counts or {}, refused=ast.wdk_push_errors or {}
    )


def _is_search(node: StrategyStepNode) -> bool:
    return node.infer_kind() != "combine"


class _Labels:
    def __init__(
        self, node: StrategyStepNode, sheets: Sheets, tree: PhyleticTree | None
    ) -> None:
        self.tree = tree
        self.sheet = list(sheets.get(node.search_name, ()))
        self.infos = {info.name: info for info in self.sheet}
        self.shown = {
            name: value
            for name, value in node.parameters.items()
            if value.type not in _INPUT_KINDS
        }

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
        if name == PHYLETIC_EXPRESSION_PARAM and self.tree is not None:
            parsed = PhyleticExpression.parse(to_wire(value))
            return summarize_expression(parsed, self.tree)
        info = self.infos.get(name)
        if info is not None and value.type == "filter":
            result = filter_words(value, info)
        else:
            label = "" if info is None else value_label(value, info, self.sheet)
            result = label or plain_value(value)
        if not result or result.strip().casefold() == "n/a":
            return None
        return summarize_list_value(result)


def _added_settings(
    node: StrategyStepNode, sheets: Sheets, tree: PhyleticTree | None
) -> tuple[SettingMove, ...]:
    labels = _Labels(node, sheets, tree)
    return tuple(
        SettingMove(name=labels.name(name), after=after)
        for name in labels.shown_in_order(set(node.parameters))
        if (after := labels.value(name))
    )


def _changed_settings(
    diff: StepDiff, sheets: Sheets, tree: PhyleticTree | None
) -> tuple[SettingMove, ...]:
    was, node = diff.was, diff.node
    if was is None:
        return ()
    if was.operator is not None and node.operator is not None:
        if was.operator == node.operator:
            return ()
        return (
            SettingMove(
                before=combine_words(was.operator),
                after=combine_words(node.operator),
            ),
        )
    old, new = _Labels(was, sheets, tree), _Labels(node, sheets, tree)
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
    diffs: Sequence[StepDiff],
    gone: Sequence[StrategyStepNode],
    sheets: Sheets,
    tree: PhyleticTree | None,
) -> list[ChangeRow]:
    return [
        *(
            ChangeRow(
                kind=ChangeKind.ADDED,
                step=step_label(d.node),
                settings=_added_settings(d.node, sheets, tree),
            )
            for d in diffs
            if d.mark is StepMark.ADDED and _is_search(d.node)
        ),
        *(
            ChangeRow(
                kind=ChangeKind.CHANGED,
                step=_changed_name(d.node),
                settings=_changed_settings(d, sheets, tree),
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


def _headline(rows: Sequence[ChangeRow], *, started: bool) -> list[HeadlineClause]:
    match rows:
        case [ChangeRow(kind=ChangeKind.CHANGED) as row]:
            return [
                HeadlineClause(kind=row.kind, verb=row.verb_word(), rest=row.line())
            ]
        case [row]:
            verb = _STARTED if started else row.verb_word()
            return [HeadlineClause(kind=row.kind, verb=verb, rest=row.step)]
        case _ if started:
            return [
                HeadlineClause(kind=ChangeKind.ADDED, verb="Built", rest="the strategy")
            ]
    clauses: list[HeadlineClause] = []
    for kind in ChangeKind:
        count = sum(1 for row in rows if row.kind is kind)
        if count == 0:
            continue
        first = not clauses
        verb = _VERB[kind]
        clauses.append(
            HeadlineClause(
                kind=kind,
                verb=verb if first else verb.lower(),
                rest=counted(count, "step") if first else str(count),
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
        parameters={
            k: v for k, v in node.parameters.items() if v.type not in _INPUT_KINDS
        },
        mark=diff.mark,
    )


def strategy_change(
    *,
    revision_id: int,
    before: StrategyAst | None,
    after: StrategyAst | None,
    sheets: Sheets,
    moved: tuple[GeneMoves, GeneMoves] | None = None,
    phyletic_tree: PhyleticTree | None = None,
) -> StrategyChange | None:
    diffs = step_diffs(before, after)
    gone = removed_nodes(before, after)
    rows = _rows(diffs, gone, sheets, phyletic_tree)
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
        dropped=(
            None
            if moved is None or (before is None and (moved[1].count or 0) == 0)
            else moved[1]
        ),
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
