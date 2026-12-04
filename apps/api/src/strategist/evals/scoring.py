"""The structural signature of a strategy, and the difference report of one case.

The signature drops step ids and parameter values, so two builds of the same
shape compare equal. A failing case reports every difference it found, each
naming the field, the expectation and what the run produced, and carries the
graded distance beside the verdict.
"""

from __future__ import annotations

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field
from veupathdb.domain.parameters import PhyleticTree
from veupathdb.domain.strategy import StrategyAst, StrategyStepNode, fold, walk

from strategist.domain.modes import BuildAgent
from strategist.domain.strategy.step_rationale import said_beside
from strategist.domain.strategy.step_words import StepWords
from strategist.evals.canonical_structure import NO_STRATEGY, canonical_structure
from strategist.evals.case import EvalCase, GateEnd
from strategist.evals.check_counts import CheckCounts, check_differences
from strategist.evals.difference import CaseDifference
from strategist.evals.distance import (
    ComparisonNode,
    StrategyDistance,
    strategy_distance,
    tree_from_signature,
)
from strategist.evals.expressions import expression_differences
from strategist.evals.phrases import (
    PhraseTexts,
    holds_phrase,
    phrase_differences,
    shown,
    states_count,
)
from strategist.evals.verdict_scoring import ObservedVerdict, verdict_differences


def _node_signature(node: StrategyStepNode, inputs: list[str]) -> str:
    kind = node.infer_kind()
    slots = [*inputs, "?", "?"]
    if kind == "combine":
        operator = node.operator.value if node.operator else "?"
        return f"({slots[0]} {operator} {slots[1]})"
    if kind == "transform":
        return f"{node.search_name}({slots[0]})"
    return node.search_name


def structure_signature(ast: StrategyAst) -> str:
    """The shape of *ast* as one string: search names and operators, no ids."""
    return fold(ast.root, _node_signature)


def step_titles(ast: StrategyAst) -> list[str]:
    """The title of every step that runs a search, combines left out."""
    nodes = [*walk(ast.root)]
    for detached in ast.detached_roots:
        nodes.extend(walk(detached))
    return [node.display_label for node in nodes if node.infer_kind() != "combine"]


def step_reasons(ast: StrategyAst) -> list[tuple[str, str]]:
    """The title and the recorded term of every step that says why it runs its search."""
    words = StepWords.of(ast)
    nodes = [node for root in (ast.root, *ast.detached_roots) for node in walk(root)]
    return [
        (node.display_label, reason.term)
        for node in nodes
        if (reason := words.rationale_of(node.id, node.search_name)) is not None
    ]


def root_operator(ast: StrategyAst) -> str | None:
    """The root combine's operator, or None when the root combines nothing."""
    root = ast.root
    if root.infer_kind() != "combine" or root.operator is None:
        return None
    return root.operator.value


def root_count(ast: StrategyAst) -> int | None:
    """The count the site answered for the root step, or None when it answered none."""
    return (ast.step_counts or {}).get(ast.root.id)


def final_count_below_every_input(ast: StrategyAst) -> bool | None:
    """Whether the root's count is strictly below every search step's count.

    None when the root combines nothing or a count is missing.
    """
    inputs = [node.id for node in walk(ast.root) if node.infer_kind() != "combine"]
    counts = ast.step_counts or {}
    if root_operator(ast) is None or ast.root.id not in counts:
        return None
    if not all(step_id in counts for step_id in inputs):
        return None
    final = counts[ast.root.id]
    return all(final < counts[step_id] for step_id in inputs)


class ObservedOutcome(CamelModel):
    """What one run of a case produced."""

    model_config = ConfigDict(frozen=True)

    built_strategy: bool
    build_agent: BuildAgent = "pipeline"
    structure: str | None = None
    record_type: str | None = None
    step_count: int | None = None
    verified: bool | None = None
    step_ids_unchanged: bool | None = None
    tree: ComparisonNode | None = None
    step_titles: list[str] = Field(default_factory=list)
    # The title and the recorded term of each step that says why it runs.
    step_reasons: list[tuple[str, str]] = Field(default_factory=list)
    reply_text: str = ""
    # The facts part the last turn showed beside its reply, one line each.
    facts_text: str = ""
    # The reply each turn ended on, in turn order; the last is ``reply_text``.
    turn_replies: list[str] = Field(default_factory=list)
    # The record ids each turn's facts listed or read, then those its reply
    # linked, in turn order.
    turn_record_ids: list[list[str]] = Field(default_factory=list)
    # The facts part each turn showed, in turn order; empty where it showed none.
    turn_facts: list[str] = Field(default_factory=list)
    # None when no strategy was built, so no step holds a count.
    counts_in_genes: bool | None = None
    root_operator: str | None = None
    final_count_below_every_input: bool | None = None
    # The checks on the site of the strategy, or None when no check judged it.
    checks: CheckCounts | None = None
    root_count: int | None = None
    # None when the last turn stopped on a gate no card shows, such as a task.
    ends_on: GateEnd | None = None
    offered_rows: bool = False
    # The tool of each refused call over every turn of the case, in order.
    refused_tools: list[str] = Field(default_factory=list)
    # Applied values the request did not state, or None when nothing counted them.
    assumed: int | None = None
    consult_options: list[str] = Field(default_factory=list)
    verdicts: dict[str, ObservedVerdict] = Field(default_factory=dict)

    def shows_end(self, end: GateEnd) -> bool:
        if end == self.ends_on:
            return True
        return (
            end == "consult"
            and self.build_agent == "single"
            and self.ends_on == "none"
            and self.offered_rows
        )


class CaseScore(CamelModel):
    """The verdict on one case, the differences behind it, and how far off it is."""

    model_config = ConfigDict(frozen=True)

    name: str
    passed: bool
    differences: list[CaseDifference] = Field(default_factory=list)
    distance: StrategyDistance | None = None


def _build_difference(
    case: EvalCase,
    observed: ObservedOutcome,
) -> CaseDifference | None:
    expected = case.expected.builds_strategy
    if expected is None or expected == observed.built_strategy:
        return None
    return CaseDifference(
        field="builtStrategy",
        expected=str(case.expected.builds_strategy).lower(),
        actual=observed.structure or str(observed.built_strategy).lower(),
    )


def _value_differences(
    case: EvalCase,
    observed: ObservedOutcome,
) -> list[CaseDifference]:
    expected = case.expected
    compared: tuple[tuple[str, object | None, object | None], ...] = (
        (
            "structure",
            None
            if expected.structure is None
            else canonical_structure(expected.structure),
            canonical_structure(observed.structure or NO_STRATEGY),
        ),
        ("recordType", expected.record_type, observed.record_type),
        ("stepCount", expected.step_count, observed.step_count),
        ("verified", expected.verified, observed.verified),
        (
            "stepIdsUnchanged",
            expected.step_ids_unchanged,
            observed.step_ids_unchanged,
        ),
        ("rootOperator", expected.root_operator, observed.root_operator),
        (
            "finalCountBelowEveryInput",
            expected.final_count_below_every_input,
            observed.final_count_below_every_input,
        ),
        ("countsInGenes", expected.counts_in_genes, observed.counts_in_genes),
    )
    differences = [
        CaseDifference(field=field, expected=str(want), actual=str(got))
        for field, want, got in compared
        if want is not None and want != got
    ]
    if expected.ends_on is not None and not observed.shows_end(expected.ends_on):
        differences.append(
            CaseDifference(
                field="endsOn", expected=expected.ends_on, actual=str(observed.ends_on)
            )
        )
    # A run that counted no assumed values says nothing about them.
    stated, assumed = expected.assumed_stated, observed.assumed
    if stated is not None and assumed is not None and stated != assumed:
        differences.append(
            CaseDifference(
                field="assumedStated", expected=str(stated), actual=str(assumed)
            ),
        )
    return differences


def _phrase_differences(
    case: EvalCase,
    observed: ObservedOutcome,
) -> list[CaseDifference]:
    return phrase_differences(
        case.expected,
        PhraseTexts(
            reply=observed.reply_text,
            facts=observed.facts_text,
            turn_replies=observed.turn_replies,
            turn_facts=observed.turn_facts,
            consult_options=observed.consult_options,
        ),
    )


def _count_source_differences(
    case: EvalCase,
    observed: ObservedOutcome,
) -> list[CaseDifference]:
    source, recorded = case.expected.count_source, case.expected.root_count
    if source is None or recorded is None:
        return []
    if observed.built_strategy:
        built = canonical_structure(observed.structure or NO_STRATEGY)
        if built == canonical_structure(source.built_structure):
            return []
        return [
            CaseDifference(
                field="countSource",
                expected=source.built_structure,
                actual=observed.structure or NO_STRATEGY,
            )
        ]
    text = shown(observed.facts_text, observed.reply_text)
    named = any(holds_phrase(name, text) for name in source.read_names)
    if named and states_count(text, recorded.count):
        return []
    return [
        CaseDifference(
            field="countSource",
            expected=f"{recorded.count:,} from {' | '.join(source.read_names)}",
            actual=observed.reply_text[:200],
        )
    ]


def _title_differences(
    case: EvalCase,
    observed: ObservedOutcome,
) -> list[CaseDifference]:
    """What the turn showed names what runs, and no step is titled by the
    forbidden words."""
    text = shown(observed.facts_text, observed.reply_text)
    reply = text.casefold()
    differences: list[CaseDifference] = []
    if case.expected.reply_names_its_searches:
        unnamed = [t for t in observed.step_titles if t.casefold() not in reply]
        if unnamed or (not observed.built_strategy and "?" not in reply):
            differences.append(
                CaseDifference(
                    field="replyNamesItsSearches",
                    expected=", ".join(unnamed) or "a question",
                    actual=observed.reply_text[:200],
                ),
            )
    unreasoned = [
        title
        for title, term in observed.step_reasons
        if not said_beside(text, title, term)
    ]
    if case.expected.reply_gives_its_reasons and unreasoned:
        differences.append(
            CaseDifference(
                field="replyGivesItsReasons",
                expected=", ".join(unreasoned),
                actual=observed.reply_text[:200],
            ),
        )
    titled = [
        title
        for title in observed.step_titles
        for phrase in case.expected.step_titles_omit
        if phrase.casefold() in title.casefold()
    ]
    if titled:
        differences.append(
            CaseDifference(
                field="stepTitlesOmit",
                expected=", ".join(case.expected.step_titles_omit),
                actual=", ".join(titled),
            ),
        )
    return differences


def _expected_tree(case: EvalCase) -> ComparisonNode | None:
    """The shape the case states, carrying the parameters it names."""
    if case.expected.structure is None:
        return None
    return _with_parameters(
        tree_from_signature(case.expected.structure),
        case.expected.parameters,
    )


def _with_parameters(
    node: ComparisonNode,
    by_search: dict[str, dict[str, str]],
) -> ComparisonNode:
    return node.model_copy(
        update={
            "parameters": dict(by_search.get(node.search_name, {})),
            "children": tuple(
                _with_parameters(child, by_search) for child in node.children
            ),
        },
    )


def _parameter_differences(
    case: EvalCase,
    observed: ObservedOutcome,
) -> list[CaseDifference]:
    """One difference per named parameter the produced strategy disagrees on."""
    if not case.expected.parameters or observed.tree is None:
        return []
    produced = _parameters_by_search(observed.tree)
    differences: list[CaseDifference] = []
    for search, wanted in sorted(case.expected.parameters.items()):
        steps = produced.get(search, [])
        for name, value in sorted(wanted.items()):
            got = (
                ["(no such search)"]
                if not steps
                else [carried.get(name, "(unset)") for carried in steps]
            )
            differences.extend(
                CaseDifference(
                    field=f"parameters.{search}.{name}",
                    expected=value,
                    actual=actual,
                )
                for actual in dict.fromkeys(got)
                if actual != value
            )
    return differences


def _parameters_by_search(node: ComparisonNode) -> dict[str, list[dict[str, str]]]:
    """The parameters of every step, grouped by the search each runs."""
    carried: dict[str, list[dict[str, str]]] = {}
    if node.parameters:
        carried[node.search_name] = [dict(node.parameters)]
    for child in node.children:
        for search, steps in _parameters_by_search(child).items():
            carried.setdefault(search, []).extend(steps)
    return carried


def _record_differences(
    case: EvalCase,
    observed: ObservedOutcome,
) -> list[CaseDifference]:
    """Each turn that shows other records than the earlier turn it names, or
    names a turn that showed none."""
    shown = observed.turn_record_ids

    def ids(turn: int) -> list[str]:
        return shown[turn] if turn < len(shown) else []

    return [
        CaseDifference(
            field=f"sameRecordsAs[{turn}]",
            expected=", ".join(ids(earlier)),
            actual=", ".join(ids(turn)),
        )
        for turn, earlier in sorted(case.expected.same_records_as.items())
        if not ids(earlier) or set(ids(turn)) != set(ids(earlier))
    ]


def _distance(case: EvalCase, observed: ObservedOutcome) -> StrategyDistance | None:
    wanted = _expected_tree(case)
    if wanted is None or observed.tree is None:
        return None
    return strategy_distance(wanted, observed.tree)


def score_case(
    case: EvalCase, observed: ObservedOutcome, taxonomy: PhyleticTree | None = None
) -> CaseScore:
    """Compare one run against its case. Every difference is reported."""
    case = case.model_copy(
        update={"expected": case.expected.graded_on(observed.build_agent)}
    )
    distance = _distance(case, observed)
    build = _build_difference(case, observed)
    if build is not None:
        return CaseScore(
            name=case.name,
            passed=False,
            differences=[build],
            distance=distance,
        )
    differences = (
        _value_differences(case, observed)
        + _parameter_differences(case, observed)
        + expression_differences(case.expected.expressions, observed.tree, taxonomy)
        + _phrase_differences(case, observed)
        + _count_source_differences(case, observed)
        + _title_differences(case, observed)
        + check_differences(case.expected, observed.checks)
        + _record_differences(case, observed)
        + verdict_differences(case.expected, observed.verdicts)
    )
    return CaseScore(
        name=case.name,
        passed=not differences,
        differences=differences,
        distance=distance,
    )


__all__ = [
    "CaseScore",
    "ObservedOutcome",
    "final_count_below_every_input",
    "root_count",
    "root_operator",
    "score_case",
    "step_reasons",
    "step_titles",
    "structure_signature",
]
