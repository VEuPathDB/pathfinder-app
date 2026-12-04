from datetime import UTC, datetime
from typing import Annotated, Literal, Protocol

from assistant_core.graph.tool_summary import count_noun, with_summary
from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field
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
from strategist.ai.tools.standalone._expression_handles import held_handle
from strategist.domain.strategy.computed_groups import COMPUTED_ROUTE, HeldComparison
from strategist.domain.strategy.pattern_sets import (
    SetSize,
    counts_beyond_their_sets,
    set_sizes,
)

PHYLETIC_EXPRESSION_SEND_SECONDS = 300
_INTRO = """\
Write OrthoMCL's phyletic_expression from a pattern, check it against the
site's taxonomy, and count the groups it returns."""
_PATTERN_GRAMMAR = """\
Describe the groups you want; the tool writes the expression. Codes are clade
or genome codes from lookup_phyletic_codes. A genome with no protein in a group
counts 0, so at_most and fewer_than include groups absent from the set.

A pattern is one of these, nested freely:
- count: {"kind": "count", "of": SET, "measure": M, "condition": C,
  "value": V}. M is genomes (genomes of the set holding a protein), proteins
  (the group's proteins over the set) or share (percent of the set's genomes
  holding a protein). C is at_least, at_most, exactly, more_than or
  fewer_than. {"kind": "count", "of": SET, "condition": "absent"} is no
  protein in any genome of the set, with no measure and no value.
- compare: {"kind": "compare", "left": SET, "right": SET, "reading": R,
  "condition": C, "factor": F} holds when left C F times right, F defaulting
  to 1. per_genome answers a question about each genome: every genome of
  left against every genome of right. totals answers a question about the
  sets pooled: all proteins of left against all proteins of right. averages
  answers a question about proteins per genome, an average or a ratio: each
  set's proteins divided by its genome count. A comparison of two sets of
  genomes is a compare, never a count over one genome of each.
- all_of, any_of, none_of: {"kind": "all_of", "terms": [PATTERN, ...]} holds
  when every term holds, any_of when one does, none_of when none does.

A SET is one of:
- {"kind": "codes", "codes": ["X"]}: clade X; ["A", "B"] is genomes A and B
  read together; ["ALL"] is every genome.
- {"kind": "all_except", "codes": ["X"]}: every genome outside clade X.
- {"kind": "each_species_of", "codes": ["X"]}: the count holds within every
  species of clade X, each on its own.
- {"kind": "each_genome_of", "codes": ["X"]}: the count holds in every genome
  of clade X, each on its own.
compare takes codes and all_except only. State a share of a set's genomes
with measure share: the tool reads each set's genome count from the site's
taxonomy, and refuses a genome count larger than the set holds. A pattern
nests at most 8 levels and holds at most 128 terms."""
_RESULT_FIELDS = """\
reading (the expression in words), groups (the
groups it returns), codes (the codes it names) and sets (each set the
pattern names with the genomes its codes cover on the site's taxonomy).
A genome count you state comes from sets, never from your own count."""
_TOO_LARGE = """\
A pattern the site could not read or count within the call
budget is refused with its size; narrow it and call again."""
_BUILT_RESULT = f"""\
The result gives handle, {_RESULT_FIELDS}
The expression itself stays with the conversation: bind phyletic_expression to the handle, such as
"expr:3f2a9c01b7de", in this pass or a later one, or offer it as a value of
a question. {_TOO_LARGE}

A compare that is the whole pattern and whose expression passes the site's
caps comes back with route "computed": the same groups the expression
would select, counted from each set's per-group protein counts in at most
24 requests. It gives groups, bothHeld, leftOnly, rightOnly, ties,
residualGroups, each set's genomes, species, groups and proteins, the
requests spent and factId, and holds the group ids under a "groups:"
handle. Saving them as a step uploads them to the researcher's account:
set_criterion takes the handle as computed_groups on a turn that asks for a
strategy or answers the card that offers the save. The computed route
refuses at_least, at_most and exactly (they hold at 0 against 0); state
more_than or fewer_than. A per_genome compare that reads more than 24
requests needs a background task and is refused; compare averages or totals.
A route "expression" answer is a live search, bound as above."""
_WRITTEN_RESULT = f"""\
The result gives expression, {_RESULT_FIELDS}
Bind expression to {PHYLETIC_EXPRESSION_PARAM} of {PHYLETIC_EXPRESSION_SEARCH}
exactly as it stands. {_TOO_LARGE}

A compare that is the whole pattern may come back with route "computed": its
groups counted with no expression. Report that count and build no step from it."""
BUILD_PHYLETIC_DESCRIPTION = "\n\n".join([_INTRO, _PATTERN_GRAMMAR, _BUILT_RESULT])
WRITE_PHYLETIC_DESCRIPTION = "\n\n".join([_INTRO, _PATTERN_GRAMMAR, _WRITTEN_RESULT])
DescribedPattern = Annotated[
    PhyleticPattern, Field(description="The groups to select, as described above.")
]


class BuiltExpression(CamelModel):
    model_config = ConfigDict(frozen=True)

    route: Literal["expression"] = "expression"
    handle: str
    reading: str
    groups: int
    codes: tuple[str, ...]
    sets: tuple[SetSize, ...] = ()


class WrittenExpression(CamelModel):
    model_config = ConfigDict(frozen=True)

    route: Literal["expression"] = "expression"
    expression: str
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
    ctx: RunContext[AgentDeps],
    pattern: PhyleticPattern,
    answer: ComputedComparisonResult,
) -> ComputedComparison:
    held = HeldComparison(
        pattern=pattern, answer=answer, computed_on=datetime.now(UTC).date()
    )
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
    beyond = [] if tree is None else counts_beyond_their_sets(pattern, tree)
    if beyond:
        raise ModelRetry(" ".join(count.sentence for count in beyond))
    try:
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


async def build_phyletic_expression(
    ctx: RunContext[AgentDeps],
    pattern: DescribedPattern,
) -> ToolReturn[BuiltExpression | ComputedComparison]:
    built, tree = await _answered(ctx, pattern, tool="build_phyletic_expression")
    match built:
        case ComputedComparisonResult():
            shown = _computed(ctx, pattern, built)
            return with_summary(shown, _computed_line(shown), ctx=ctx)
    held = BuiltExpression(
        handle=held_handle(
            ctx.deps.agent_state, built.expression, pattern, built.reading
        ),
        reading=built.reading,
        groups=built.groups,
        codes=built.codes,
        sets=() if tree is None else set_sizes(pattern, tree),
    )
    return with_summary(held, count_noun(held.groups, "group"), ctx=ctx)


async def write_phyletic_expression(
    ctx: RunContext[AgentDeps],
    pattern: DescribedPattern,
) -> ToolReturn[WrittenExpression | ComputedComparison]:
    built, tree = await _answered(ctx, pattern, tool="write_phyletic_expression")
    match built:
        case ComputedComparisonResult():
            shown = _computed(ctx, pattern, built)
            return with_summary(shown, _computed_line(shown), ctx=ctx)
    written = WrittenExpression(
        expression=built.expression,
        reading=built.reading,
        groups=built.groups,
        codes=built.codes,
        sets=() if tree is None else set_sizes(pattern, tree),
    )
    return with_summary(written, count_noun(written.groups, "group"), ctx=ctx)
