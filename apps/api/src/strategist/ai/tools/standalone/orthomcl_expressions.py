from datetime import UTC, datetime
from typing import Annotated, Literal, Protocol

from assistant_core.graph.tool_summary import count_noun, with_summary
from assistant_core.platform.pydantic_base import CamelModel
from assistant_core.platform.types import JSONObject
from pydantic import ConfigDict, Field, TypeAdapter, WithJsonSchema
from pydantic import ValidationError as PydanticValidationError
from pydantic_ai import ModelRetry, RunContext
from pydantic_ai.messages import ToolReturn
from pydantic_ai.tools import ToolDefinition
from veupathdb.domain.parameters import (
    PHYLETIC_EXPRESSION_PARAM,
    PHYLETIC_EXPRESSION_SEARCH,
    PhyleticTree,
)
from veupathdb.errors import (
    DataParsingError,
    ValidationError,
    VEuPathDBError,
    WDKError,
)
from veupathdb_mcp.catalog import (
    PhyleticExpressionResult,
    PhyleticPattern,
    ortho_taxonomy,
    serves_ortho_taxonomy,
)
from veupathdb_mcp.wdk import (
    ComparisonOutOfTimeError,
    ComparisonRequestsError,
    ComputedComparisonResult,
    ComputedSet,
    GenomePastCloudCapError,
    GroupCloudCappedError,
    NestedCompareTooLargeError,
    answer_phyletic_pattern,
)

from strategist.ai.capabilities.site_reads import read_in_time, site_data_failure
from strategist.ai.graph.runtime import AgentDeps
from strategist.domain.strategy.computed_groups import COMPUTED_ROUTE, HeldComparison
from strategist.domain.strategy.expression_handles import expression_handle
from strategist.domain.strategy.pattern_sets import (
    SetSize,
    counts_beyond_their_sets,
    set_sizes,
)

PHYLETIC_EXPRESSION_SEND_SECONDS = 300
_PATTERN_ADAPTER: TypeAdapter[PhyleticPattern] = TypeAdapter(PhyleticPattern)
WRITE_PHYLETIC_DESCRIPTION = f"""\
Write OrthoMCL's {PHYLETIC_EXPRESSION_PARAM} and count its groups.

Simple use: pass present_in (with optional min_genomes) and/or absent_from \
using codes from lookup_phyletic_codes or taxonomy names (clade, genus, species, \
genome; genus/species covers all strains). Omitting min_genomes requires >=1 \
genome in every taxon listed in present_in; setting min_genomes requires at \
least that many genomes across present_in pooled.

Complex use: pass pattern AST (do not mix with shorthand), max depth 8, max 128 terms:
- count: {{"kind": "count", "of": SET, "measure": "genomes"|"proteins"|"share", \
"condition": "at_least"|"at_most"|"exactly"|"more_than"|"fewer_than", "value": N}} \
or {{"kind": "count", "of": SET, "condition": "absent"}}. Missing genomes count 0.
- compare: {{"kind": "compare", "left": SET, "right": SET, "reading": \
"per_genome"|"totals"|"averages", "condition": C, "factor": F=1}} (codes/all_except sets only).
- combinators: {{"kind": "all_of"|"any_of"|"none_of", "terms": [...]}}.
- SET: {{"kind": "codes"|"all_except"|"each_species_of"|"each_genome_of", "codes": ["X", ...], \
"excluding": [...]}} (["ALL"] for all genomes; excluding optional on non-all_except).

Returns handle, reading, groups, codes, sets (read genome counts from sets). \
Bind handle verbatim to {PHYLETIC_EXPRESSION_PARAM} of {PHYLETIC_EXPRESSION_SEARCH}. \
If route="computed", report groups directly without building a step. Narrow if refused for size."""
DescribedPattern = Annotated[
    PhyleticPattern | JSONObject | None,
    WithJsonSchema(
        {
            "type": "object",
            "description": "Complex pattern AST (count, compare, all_of, any_of, none_of).",
        }
    ),
]


class WrittenExpression(CamelModel):
    model_config = ConfigDict(frozen=True)

    route: Literal["expression"] = "expression"
    handle: str
    reading: str
    groups: int
    codes: tuple[str, ...]
    sets: tuple[SetSize, ...] = ()


class ComputedComparison(CamelModel):
    model_config = ConfigDict(frozen=True)

    route: Literal["computed"] = "computed"
    handle: str
    reading: str
    groups: int
    both_held: int
    left_only: int
    right_only: int
    ties: int
    residual_groups: int
    sets: tuple[ComputedSet, ComputedSet]
    probe_requests: int
    compute_requests: int
    computed_on: str

    @classmethod
    def of(cls, held: HeldComparison) -> ComputedComparison:
        answer = held.answer
        return cls(
            handle=held.handle,
            reading=answer.reading,
            groups=answer.groups,
            both_held=answer.both_held,
            left_only=answer.left_only,
            right_only=answer.right_only,
            ties=answer.ties,
            residual_groups=answer.residual_groups,
            sets=answer.sets,
            probe_requests=answer.probe_requests,
            compute_requests=answer.compute_requests,
            computed_on=held.computed_on.isoformat(),
        )


def _builder_limit(refused: ValidationError, tool: str) -> str:
    limit = refused.detail or refused.title
    match refused:
        case (
            ComparisonOutOfTimeError()
            | ComparisonRequestsError()
            | GroupCloudCappedError()
            | GenomePastCloudCapError()
            | NestedCompareTooLargeError()
        ):
            stopped = (
                f"{tool} stopped the comparison after it sent requests the site "
                "answered"
            )
        case _:
            stopped = f"{tool} refused the pattern before the site ran it"
    return (
        f"{stopped}: {limit} This is the builder's own limit, not a site failure: "
        "correct or narrow the pattern and build it again. A requirement no pattern "
        "within the limit states is never site_refused_the_search."
    )


async def _written(
    ctx: RunContext[AgentDeps], pattern: PhyleticPattern, tool: str
) -> PhyleticExpressionResult | ComputedComparisonResult:
    refused_searches = ctx.deps.agent_state.refused_searches
    try:
        return await answer_phyletic_pattern(ctx.deps.site_id, pattern)
    except WDKError as refused:
        answer = f"HTTP {refused.status}: {refused.detail}"
        refused_searches[PHYLETIC_EXPRESSION_SEARCH] = answer
        raise
    except DataParsingError as unreadable:
        said = unreadable.detail or unreadable.title
        refused_searches[PHYLETIC_EXPRESSION_SEARCH] = said
        failed = site_data_failure(tool, said)
        raise failed from unreadable


def _computed(
    ctx: RunContext[AgentDeps], answer: ComputedComparisonResult
) -> ComputedComparison:
    held = HeldComparison(answer=answer, computed_on=datetime.now(UTC).date())
    ctx.deps.agent_state.computed_comparisons[held.handle] = held
    return ComputedComparison.of(held)


def _computed_line(shown: ComputedComparison) -> str:
    return f"{count_noun(shown.groups, 'group')}, {COMPUTED_ROUTE}"


class HoldsTheSite(Protocol):
    @property
    def site_id(self) -> str: ...


async def offered_where_the_taxonomy_is(
    ctx: RunContext[HoldsTheSite], tool_def: ToolDefinition
) -> ToolDefinition | None:
    try:
        served = await serves_ortho_taxonomy(ctx.deps.site_id)
    except VEuPathDBError:
        return tool_def
    return tool_def if served else None


async def _answered(
    ctx: RunContext[AgentDeps], pattern: PhyleticPattern, *, tool: str
) -> tuple[PhyleticExpressionResult | ComputedComparisonResult, PhyleticTree | None]:
    tree = await ortho_taxonomy(ctx.deps.site_id)
    try:
        beyond = [] if tree is None else counts_beyond_their_sets(pattern, tree)
        if beyond:
            raise ModelRetry(" ".join(count.sentence for count in beyond))
        built = await read_in_time(
            tool,
            "the phyletic expression's group counts",
            lambda: _written(ctx, pattern, tool),
            budget_seconds=PHYLETIC_EXPRESSION_SEND_SECONDS,
        )
    except ValidationError as exc:
        limit = exc.detail or exc.title
        ctx.deps.agent_state.builder_refusals[PHYLETIC_EXPRESSION_SEARCH] = limit
        raise ModelRetry(_builder_limit(exc, tool)) from exc
    return built, tree


def _validate_pattern(raw: object) -> PhyleticPattern:
    try:
        return _PATTERN_ADAPTER.validate_python(raw)
    except PydanticValidationError as exc:
        msg = f"Invalid phyletic pattern: {exc}"
        raise ModelRetry(msg) from exc


def _shorthand_terms(
    present_in: list[str] | None,
    absent_from: list[str] | None,
    min_genomes: int | None,
) -> list[JSONObject]:
    if min_genomes is not None and not present_in:
        msg = "min_genomes requires present_in."
        raise ModelRetry(msg)
    terms: list[JSONObject] = []
    if present_in and min_genomes is not None:
        terms.append(
            {
                "kind": "count",
                "of": {"kind": "codes", "codes": list(present_in)},
                "measure": "genomes",
                "condition": "at_least",
                "value": min_genomes,
            }
        )
    elif present_in:
        terms.extend(
            {
                "kind": "count",
                "of": {"kind": "codes", "codes": [code]},
                "measure": "genomes",
                "condition": "at_least",
                "value": 1,
            }
            for code in present_in
        )
    if absent_from:
        terms.append(
            {
                "kind": "count",
                "of": {"kind": "codes", "codes": list(absent_from)},
                "condition": "absent",
            }
        )
    return terms


def _resolve_pattern(
    pattern: PhyleticPattern | JSONObject | None,
    *,
    present_in: list[str] | None,
    absent_from: list[str] | None,
    min_genomes: int | None,
) -> PhyleticPattern:
    has_shorthand = any(v is not None for v in (present_in, absent_from, min_genomes))
    if pattern is not None and has_shorthand:
        msg = (
            "Pass either pattern or shorthand arguments (present_in/absent_from/min_genomes), "
            "not both."
        )
        raise ModelRetry(msg)
    if pattern is not None:
        return _validate_pattern(pattern)
    terms = _shorthand_terms(present_in, absent_from, min_genomes)
    if not terms:
        msg = "Pass pattern, present_in, or absent_from."
        raise ModelRetry(msg)
    raw: object = terms[0] if len(terms) == 1 else {"kind": "all_of", "terms": terms}
    return _validate_pattern(raw)


async def write_phyletic_expression(
    ctx: RunContext[AgentDeps],
    pattern: DescribedPattern = None,
    *,
    present_in: Annotated[
        list[str] | None,
        Field(
            description="Taxa or clade/genome codes where orthologs must be present."
        ),
    ] = None,
    absent_from: Annotated[
        list[str] | None,
        Field(description="Taxa or clade/genome codes where orthologs must be absent."),
    ] = None,
    min_genomes: Annotated[
        int | None,
        Field(ge=1, description="Minimum genomes across present_in pooled."),
    ] = None,
) -> ToolReturn[WrittenExpression | ComputedComparison]:
    resolved = _resolve_pattern(
        pattern,
        present_in=present_in,
        absent_from=absent_from,
        min_genomes=min_genomes,
    )
    built, tree = await _answered(ctx, resolved, tool="write_phyletic_expression")
    match built:
        case ComputedComparisonResult():
            shown = _computed(ctx, built)
            return with_summary(
                shown,
                action="Wrote a phyletic pattern",
                result=_computed_line(shown),
                ctx=ctx,
            )
    handle = expression_handle(built.expression)
    ctx.deps.agent_state.written_expressions[handle] = built.expression
    written = WrittenExpression(
        handle=handle,
        reading=built.reading,
        groups=built.groups,
        codes=built.codes,
        sets=() if tree is None else set_sizes(resolved, tree),
    )
    return with_summary(
        written,
        action="Wrote a phyletic pattern",
        result=count_noun(written.groups, "group"),
        ctx=ctx,
    )
