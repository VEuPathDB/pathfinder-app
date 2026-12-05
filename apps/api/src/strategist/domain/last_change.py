"""The most recent change to a strategy: what it did and the result's count
before and after it."""

from __future__ import annotations

from collections.abc import Callable

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict
from veupathdb.domain.strategy import StrategyAst, StrategyStepNode, walk

from strategist.domain.count_words import counted
from strategist.domain.strategy.ast_diff import StepMark, removed_nodes, step_diffs
from strategist.domain.strategy.combine_naming import step_label
from strategist.domain.strategy.revision import strategy_revision

_BUILT = "built the strategy"
_CHANGED = "changed the strategy"


class LastChange(CamelModel):
    """The strategy's most recent change, and the result's count on each side."""

    model_config = ConfigDict(frozen=True)

    # What the change did, as one clause: "deleted <step>", "built the strategy".
    what: str
    before: int | None = None
    after: int | None = None

    def count(self, side: str) -> int | None:
        """The count on one side, ``before`` or ``after``; None for another word."""
        match side:
            case "before":
                return self.before
            case "after":
                return self.after
            case _:
                return None

    def line(self, noun: str) -> str:
        sides = ", ".join(self._side(side, noun) for side in ("before", "after"))
        return f"Last change: {self.what}; {sides}"

    def _side(self, side: str, noun: str) -> str:
        count = self.count(side)
        return (
            f"count {side} not recorded"
            if count is None
            else f"{counted(count, noun)} {side}"
        )

    def redacted(self, redact: Callable[[str], str]) -> LastChange:
        return self.model_copy(update={"what": redact(self.what)})


def _root_count(ast: StrategyAst) -> int | None:
    return (ast.step_counts or {}).get(ast.root.id)


def _named(verb: str, nodes: list[StrategyStepNode]) -> list[str]:
    return [f"{verb} {' and '.join(step_label(n) for n in nodes)}"] if nodes else []


def _source_of(
    node: StrategyStepNode, earlier: list[StrategyStepNode]
) -> StrategyStepNode | None:
    return next(
        (
            e
            for e in earlier
            if (e.search_name, e.parameters) == (node.search_name, node.parameters)
        ),
        None,
    )


def _what(previous: StrategyAst, latest: StrategyAst) -> str:
    """The searches the change deleted, copied and added, and the steps it
    edited. A combine that a delete or an add takes with it is not named, and a
    copy of a search the strategy held is named by its source."""
    diffs = step_diffs(previous, latest)
    deleted = [
        n for n in removed_nodes(previous, latest) if n.infer_kind() != "combine"
    ]
    earlier = [n for n in walk(previous.root) if n.infer_kind() != "combine"]
    new = [
        d.node
        for d in diffs
        if d.mark is StepMark.ADDED and d.node.infer_kind() != "combine"
    ]
    sources = [_source_of(n, earlier) for n in new]
    copied = [source for source in sources if source is not None]
    added = [n for n, source in zip(new, sources, strict=True) if source is None]
    edited = [d.node for d in diffs if d.mark in {StepMark.CHANGED, StepMark.REWIRED}]
    clauses = [
        *_named("deleted", deleted),
        *_named("copied", copied),
        *_named("added", added),
        *_named("edited", edited),
    ]
    return ", ".join(clauses) or _CHANGED


def change_between(previous: StrategyAst | None, latest: StrategyAst) -> LastChange:
    """The change from ``previous`` to ``latest``; no previous tree is a build."""
    return LastChange(
        before=None if previous is None else _root_count(previous),
        after=_root_count(latest),
        what=_BUILT if previous is None else _what(previous, latest),
    )


def change_since(
    found: StrategyAst | None, found_change: LastChange | None, live: StrategyAst | None
) -> LastChange | None:
    """The last change as of the live tree. ``found`` is the tree the message
    found and ``found_change`` the change that made it; a tree the turn did not
    move keeps that change, with the live count after it."""
    if live is None:
        return None
    if found is not None and strategy_revision(found) == strategy_revision(live):
        if found_change is None:
            return None
        return found_change.model_copy(update={"after": _root_count(live)})
    return change_between(found, live)


__all__ = ["LastChange", "change_between", "change_since"]
