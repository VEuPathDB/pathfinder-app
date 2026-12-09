"""The structural signature of a strategy, and the difference report of one case.

The signature drops step ids and parameter values, so two builds of the same
shape compare equal. A failing case reports every difference it found, each
naming the field, the expectation and what the run produced, and carries the
graded distance beside the verdict.
"""

from __future__ import annotations

from collections.abc import Sequence

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field
from veupathdb.domain.parameters import PhyleticTree
from veupathdb.domain.strategy import StrategyAst, StrategyStepNode, fold, walk

from strategist.domain.follow_ups import FollowUpRows
from strategist.domain.strategy.step_words import StepWords
from strategist.evals.canonical_structure import NO_STRATEGY, canonical_structure
from strategist.evals.case import EvalCase, ExpectedOutcome, GateEnd, ShownEnd
from strategist.evals.difference import CaseDifference
from strategist.evals.distance import (
    ComparisonNode,
    StrategyDistance,
    strategy_distance,
)
from strategist.evals.expressions import expression_differences
from strategist.evals.geneset import (
    GeneSetMetrics,
    GeneSetObservation,
    GoldGeneSet,
    gene_set_differences,
)
from strategist.evals.parameter_scoring import expected_tree, parameter_differences
from strategist.evals.phrases import (
    PhraseTexts,
    holds_phrase,
    phrase_differences,
    shown,
    stated_counts,
    states_count,
)
from strategist.evals.record_scoring import record_differences
from strategist.evals.reply_checks import reply_outcome_differences
from strategist.evals.title_scoring import title_differences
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


class ToolRead(CamelModel):
    model_config = ConfigDict(frozen=True)

    tool: str
    output: str


class ObservedOutcome(CamelModel):
    """What one run of a case produced."""

    model_config = ConfigDict(frozen=True)

    built_strategy: bool
    structure: str | None = None
    record_type: str | None = None
    step_count: int | None = None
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
    root_count: int | None = None
    gene_ids: list[str] | None = None
    # None when the last turn stopped on a gate no card shows, such as a task.
    ends_on: GateEnd | None = None
    offered_rows: FollowUpRows = Field(default_factory=FollowUpRows)
    tool_reads: list[ToolRead] = Field(default_factory=list)
    # The tool of each refused call over every turn of the case, in order.
    refused_tools: list[str] = Field(default_factory=list)
    consult_options: list[str] = Field(default_factory=list)
    verdicts: dict[str, ObservedVerdict] = Field(default_factory=dict)

    @property
    def offered_steps(self) -> list[str]:
        return [row.label for row in self.offered_rows.rows if row.kind == "add_step"]

    @property
    def shown_end(self) -> ShownEnd | None:
        if self.ends_on == "none" and self.offered_steps:
            return "rows"
        return self.ends_on

    @property
    def shown_options(self) -> list[str]:
        if self.shown_end == "rows":
            return self.offered_steps
        return self.consult_options


class CaseScore(CamelModel):
    """The verdict on one case, the differences behind it, and how far off it is."""

    model_config = ConfigDict(frozen=True)

    name: str
    passed: bool
    differences: list[CaseDifference] = Field(default_factory=list)
    distance: StrategyDistance | None = None
    gene_set: GeneSetMetrics | None = None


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
    *,
    skip_structure: bool = False,
) -> list[CaseDifference]:
    expected = case.expected
    compared: tuple[tuple[str, object | None, object | None], ...] = (
        *(
            ()
            if skip_structure
            else (
                (
                    "structure",
                    None
                    if expected.structure is None
                    else canonical_structure(expected.structure),
                    canonical_structure(observed.structure or NO_STRATEGY),
                ),
                ("stepCount", expected.step_count, observed.step_count),
                ("rootOperator", expected.root_operator, observed.root_operator),
            )
        ),
        ("recordType", expected.record_type, observed.record_type),
        (
            "stepIdsUnchanged",
            expected.step_ids_unchanged,
            observed.step_ids_unchanged,
        ),
        (
            "finalCountBelowEveryInput",
            expected.final_count_below_every_input,
            observed.final_count_below_every_input,
        ),
    )
    differences = [
        CaseDifference(field=field, expected=str(want), actual=str(got))
        for field, want, got in compared
        if want is not None and want != got
    ]
    accepted = expected.accepted_ends()
    if accepted and observed.shown_end not in accepted:
        differences.append(
            CaseDifference(
                field="endsOn",
                expected=" | ".join(sorted(accepted)),
                actual=str(observed.shown_end),
            )
        )
    unit = expected.counts_in_genes
    if (
        observed.counts_in_genes is not None
        and unit is not None
        and unit != observed.counts_in_genes
    ):
        differences.append(
            CaseDifference(
                field="countsInGenes",
                expected=str(unit),
                actual=str(observed.counts_in_genes),
            )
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
            consult_options=observed.shown_options,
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
    if sourced_counts(expected=case.expected, observed=observed):
        return []
    return [
        CaseDifference(
            field="countSource",
            expected=(
                f"a count {' | '.join(source.read_tools)} returned, "
                f"named as {' | '.join(source.read_names)}, or "
                f"{' | '.join(source.count_tools)} of {source.built_structure}"
            ),
            actual=text[:200],
        )
    ]


def sourced_counts(
    *, expected: ExpectedOutcome, observed: ObservedOutcome
) -> list[int]:
    source = expected.count_source
    if source is None:
        return []
    text = shown(observed.facts_text, observed.reply_text)
    named = any(holds_phrase(name, text) for name in source.read_names)
    records = [
        read.output
        for read in observed.tool_reads
        if source.reads_record(read.tool, named=named)
    ]
    counted = source.counts((read.tool, read.output) for read in observed.tool_reads)
    return [
        count
        for count in stated_counts(text)
        if count in counted or any(states_count(record, count) for record in records)
    ]


def answered_count(expected: ExpectedOutcome, observed: ObservedOutcome) -> int | None:
    recorded = expected.root_count
    if observed.built_strategy or expected.count_source is None or recorded is None:
        return observed.root_count
    sourced = sourced_counts(expected=expected, observed=observed)
    return min(sourced, key=lambda count: abs(count - recorded.count), default=None)


def _distance(case: EvalCase, observed: ObservedOutcome) -> StrategyDistance | None:
    wanted = expected_tree(case.expected)
    if wanted is None or observed.tree is None:
        return None
    return strategy_distance(wanted, observed.tree)


def score_case(
    case: EvalCase,
    observed: ObservedOutcome,
    taxonomy: PhyleticTree | None = None,
    *,
    gold_sets: Sequence[GoldGeneSet] = (),
) -> CaseScore:
    """Compare one run against its case. Every difference is reported."""
    distance = _distance(case, observed)
    build = _build_difference(case, observed)
    if build is not None:
        return CaseScore(
            name=case.name,
            passed=False,
            differences=[build],
            distance=distance,
        )
    gene_set, gene_diffs = gene_set_differences(
        GeneSetObservation(
            built_strategy=observed.built_strategy,
            record_type=observed.record_type,
            gene_ids=observed.gene_ids,
            reply_text=observed.reply_text,
            facts_text=observed.facts_text,
        ),
        gold_sets,
        threshold=case.expected.jaccard_threshold,
    )
    differences = (
        _value_differences(case, observed, skip_structure=bool(gold_sets))
        + gene_diffs
        + reply_outcome_differences(
            reply_states_root_count=case.expected.reply_states_root_count,
            exact_answer_count=case.expected.exact_answer_count,
            reply_text=observed.reply_text,
            facts_text=observed.facts_text,
            root_count=observed.root_count,
            built_strategy=observed.built_strategy,
        )
        + parameter_differences(case.expected.parameters, observed.tree)
        + expression_differences(case.expected.expressions, observed.tree, taxonomy)
        + _phrase_differences(case, observed)
        + _count_source_differences(case, observed)
        + title_differences(
            case,
            built_strategy=observed.built_strategy,
            facts_text=observed.facts_text,
            reply_text=observed.reply_text,
            step_titles=observed.step_titles,
            step_reasons=observed.step_reasons,
        )
        + record_differences(case.expected, observed.turn_record_ids)
        + verdict_differences(case.expected, observed.verdicts)
    )
    return CaseScore(
        name=case.name,
        passed=not differences,
        differences=differences,
        distance=distance,
        gene_set=gene_set,
    )


__all__ = [
    "CaseScore",
    "ObservedOutcome",
    "ToolRead",
    "answered_count",
    "final_count_below_every_input",
    "root_count",
    "root_operator",
    "score_case",
    "sourced_counts",
    "step_reasons",
    "step_titles",
    "structure_signature",
]
