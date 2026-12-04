"""Fingerprint of what a strategy computes, ignoring what it happened to return.

A chat transcript reports counts that were true at the time of writing. Editing
the strategy afterwards leaves those numbers on screen with nothing marking
them historical. Stamping each assistant turn with the revision it observed,
and comparing that against the live one, is what lets the UI say "superseded"
without rewriting history.

Only inputs are hashed: every step setting and the tree shape, each
parameter in a form a reordered pick does not move. Counts, WDK ids, validations and display labels are excluded so a
refresh never masquerades as an edit.
"""

from __future__ import annotations

import hashlib
import json

from pydantic import TypeAdapter, ValidationError
from veupathdb import JSONObject, JSONValue, get_logger
from veupathdb.domain.parameters import MultiPickValue, ParamValue
from veupathdb.domain.strategy import (
    StepSettings,
    StrategyAst,
    StrategyStep,
    StrategyStepNode,
    rebuild_tree,
)

from strategist.domain.unread import Unread

__all__ = [
    "answer_revision",
    "answer_revision_of_raw",
    "parse_strategy_ast",
    "step_revision",
    "strategy_revision",
    "strategy_revision_of_raw",
    "without_wdk_ids",
    "without_wdk_readings",
]

logger = get_logger(__name__)

_VALUE: TypeAdapter[ParamValue] = TypeAdapter(ParamValue)
_MAX_REASONS = 5

_INPUT_KEYS: tuple[str, ...] = tuple(
    field.alias or name for name, field in StepSettings.model_fields.items()
)

_REVISION_LENGTH = 16


def _canonical(value: ParamValue) -> JSONValue:
    match value:
        case MultiPickValue():
            held = json.loads(json.dumps(value.identity(), default=sorted))
            value = value.model_copy(update={"values": held})
        case _:
            pass
    dumped: JSONValue = _VALUE.dump_python(
        value, by_alias=True, mode="json", exclude_none=True
    )
    return dumped


def _node_inputs(node: StrategyStepNode) -> JSONObject:
    dumped = node.model_dump(
        by_alias=True,
        mode="json",
        exclude_none=True,
        exclude={"primary_input", "secondary_input"},
    )
    inputs: JSONObject = {key: dumped[key] for key in _INPUT_KEYS if key in dumped}
    if node.parameters:
        inputs["parameters"] = {
            name: _canonical(value) for name, value in node.parameters.items()
        }
    if node.primary_input is not None:
        inputs["primaryInput"] = _node_inputs(node.primary_input)
    if node.secondary_input is not None:
        inputs["secondaryInput"] = _node_inputs(node.secondary_input)
    return inputs


def _fingerprint(inputs: JSONObject) -> str:
    canonical = json.dumps(inputs, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()[:_REVISION_LENGTH]


def strategy_revision(ast: StrategyAst | None) -> str:
    """Return a stable fingerprint of the strategy's inputs, ``""`` if absent."""
    if ast is None:
        return ""
    return _fingerprint(
        {
            "recordType": ast.record_type,
            "root": _node_inputs(ast.root),
            # A step added but not yet combined is still a change the agent
            # must not write over, so it has to move the fingerprint.
            "detachedRoots": [_node_inputs(n) for n in ast.detached_roots],
        }
    )


def step_revision(steps: dict[str, StrategyStep], step_id: str) -> str:
    if step_id not in steps:
        return ""
    return _fingerprint(_node_inputs(rebuild_tree(step_id, steps)))


def answer_revision(ast: StrategyAst | None) -> str:
    """Fingerprint what the strategy's root computes, ``""`` if absent.

    A step not yet combined is not in the root's answer, so it moves nothing.
    """
    if ast is None:
        return ""
    return strategy_revision(ast.model_copy(update={"detached_roots": []}))


def parse_strategy_ast(raw: JSONObject | None) -> StrategyAst | Unread | None:
    """Read a persisted AST payload; ``None`` when it holds no tree."""
    if not raw or "root" not in raw:
        return None
    try:
        return StrategyAst.model_validate(raw)
    except ValidationError as exc:
        logger.warning("Failed to parse plan payload", error=str(exc))
        return Unread(
            reason="; ".join(
                f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}"
                for error in exc.errors()[:_MAX_REASONS]
            )
        )


def strategy_revision_of_raw(raw: JSONObject | None) -> str:
    """Fingerprint a persisted AST payload; ``""`` when it holds no tree."""
    match parse_strategy_ast(raw):
        case Unread():
            return _unread_revision(raw)
        case parsed:
            return strategy_revision(parsed)


def answer_revision_of_raw(raw: JSONObject | None) -> str:
    match parse_strategy_ast(raw):
        case Unread():
            return _unread_revision(raw)
        case parsed:
            return answer_revision(parsed)


def _unread_revision(raw: JSONObject | None) -> str:
    canonical = json.dumps(raw, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()[:_REVISION_LENGTH]


_READINGS = {
    "step_counts": None,
    "step_validations": None,
    "wdk_push_errors": None,
}

_READING_KEYS = frozenset(
    {
        "stepCounts",
        "step_counts",
        "stepValidations",
        "step_validations",
        "wdkPushErrors",
        "wdk_push_errors",
    },
)

_STEP_ID_KEYS = frozenset({"wdkStepIds", "wdk_step_ids"})


def _trimmed(
    raw: JSONObject,
    dropped: dict[str, None],
    keys: frozenset[str],
) -> JSONObject:
    """Drop through the model when the tree parses, by key when it does not.

    A stored AST that no longer validates must still lose its WDK state, or
    a thread that adopts it points at another thread's steps.
    """
    match parse_strategy_ast(raw):
        case StrategyAst() as ast:
            return ast.model_copy(update=dropped).model_dump(
                by_alias=True,
                exclude_none=True,
                mode="json",
            )
        case _:
            return {key: value for key, value in raw.items() if key not in keys}


def without_wdk_readings(raw: JSONObject) -> JSONObject:
    """The AST without the WDK readings a stored snapshot cannot vouch for.

    Counts, validations and push errors were measured against a tree that has
    moved since. The step ids stay: the snapshot recorded them.
    """
    return _trimmed(raw, _READINGS, _READING_KEYS)


def without_wdk_ids(raw: JSONObject) -> JSONObject:
    """The AST as a plan alone: no WDK step ids and no WDK readings."""
    return _trimmed(
        raw,
        {**_READINGS, "wdk_step_ids": None},
        _READING_KEYS | _STEP_ID_KEYS,
    )
