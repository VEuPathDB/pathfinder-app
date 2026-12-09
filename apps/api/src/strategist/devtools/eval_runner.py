"""Running the corpus against the pipeline, and writing the run summary.

Each case is one fresh thread, driven turn by turn end to end, exactly as a
chat turn runs. What the run produced is read back from the two durable
records: the strategy projection, and the checkpoint the turn left.

The harness is ``pydantic-evals``: it owns the dataset, the case loop and the
evaluator protocol. The summary shape is ours, so a change of harness does not
change the feed.

A run always uses the configured provider and needs a VEuPathDB login exactly
as the chat debugger does. A case that records a root count is judged against
the build each site reports at the start of the run, and a case that states
expressions against the taxonomy its site serves then.
"""

from __future__ import annotations

import datetime
import re
import shutil
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID, uuid4

from assistant_core.memory.lifespan import lifespan_memory_store
from assistant_core.memory.store import MemoryStore
from assistant_core.platform.db import async_session_factory
from assistant_core.platform.types import ReasoningEffort
from pydantic import BaseModel, ConfigDict, Field
from pydantic_evals import Case, Dataset
from pydantic_evals.evaluators import Evaluator, EvaluatorContext
from veupathdb.domain.parameters import PhyleticTree
from veupathdb.domain.strategy import StrategyAst
from veupathdb.wdk import get_strategy_api
from veupathdb_mcp.catalog import ortho_taxonomy

from strategist.ai.conversation.gene_list_marker import gene_list_marker
from strategist.ai.tools.standalone.separation import ADOPT_TOOL
from strategist.devtools.benchmark_baselines import BaselineKind, run_baseline_case
from strategist.devtools.benchmark_golds import optional_wdk_token
from strategist.devtools.benchmark_sweep import sweep_case_strategies
from strategist.devtools.capture import RunCapture
from strategist.devtools.chat import (
    EnvToken,
    LoginUnansweredError,
    RespondArgs,
    RunArgs,
    drive_respond,
    drive_run,
    registered_token,
)
from strategist.devtools.gates import Gate, consult_labels, gate_end
from strategist.devtools.transcript import facts_lines
from strategist.domain.follow_ups import FollowUpRows
from strategist.domain.modes import ThreadMode
from strategist.domain.reply_note import linked_records
from strategist.domain.turn_facts import TurnFacts
from strategist.domain.written_links import unescaped_markdown
from strategist.evals.case import EvalCase, GateAnswer, GateEnd, GatePlan
from strategist.evals.count_unit import counts_in_genes, with_read_unit
from strategist.evals.difference import CaseDifference
from strategist.evals.distance import tree_from_ast
from strategist.evals.drift import DriftVerdict, classify, count_difference
from strategist.evals.geneset import GoldGeneSet
from strategist.evals.gold_cache import GoldCache
from strategist.evals.scoring import (
    ObservedOutcome,
    ToolRead,
    answered_count,
    final_count_below_every_input,
    root_count,
    root_operator,
    score_case,
    step_reasons,
    step_titles,
    structure_signature,
)
from strategist.evals.store import attachment_paths, load_corpus
from strategist.evals.summary import CaseResult, EvalRunSummary, judged
from strategist.evals.verdict_scoring import ObservedVerdict, newest_verdicts
from strategist.jobs.auth_context import attach_application, attach_wdk_auth
from strategist.persistence.models import ConversationStrategyView
from strategist.persistence.repositories import ConversationRepository
from strategist.platform.config import get_settings
from strategist.services.audit.verdicts import conversation_verdicts
from strategist.services.gene_sets.step_genes import fetch_all_gene_ids
from strategist.services.user_data import purge_memories
from strategist.services.wdk_build import site_build

HARNESS = "pydantic-evals"
# A gene-id list goes to the model as the text the composer writes for it.
_GENE_LIST_SUFFIXES = frozenset({".csv", ".tsv", ".txt"})
_GENE_ID_HEADER = re.compile(r"^gene.?id$", re.IGNORECASE)
# The cards one turn answers before it is left as it stands.
_MAX_ANSWERS = 8


def facts_text(facts: TurnFacts | None) -> str:
    """The facts part as the turn showed it, each value with who set it; empty
    when it showed none."""
    return "" if facts is None else "\n".join(facts_lines(facts))


def records_shown(facts: TurnFacts | None, reply: str) -> list[str]:
    """The ids a turn gave as its answer: the records its reply links, else
    the ids its facts list. A check's sample beside a reply that links its own
    records is evidence, not the answer."""
    linked = linked_records(reply)
    if linked:
        return linked
    return [] if facts is None else facts.listed_record_ids()


async def persisted_strategy(conversation_id: UUID) -> ConversationStrategyView:
    async with async_session_factory() as session:
        return await ConversationRepository(session).get_strategy(conversation_id)


class NoCaseThreadError(RuntimeError):
    pass


async def persisted_wdk_step_ids(conversation_id: UUID) -> set[int]:
    """The WDK step ids the thread's persisted strategy carries right now."""
    strategy = await persisted_strategy(conversation_id)
    if not strategy.strategy_ast:
        return set()
    ast = StrategyAst.model_validate(strategy.strategy_ast)
    return set((ast.wdk_step_ids or {}).values())


@dataclass(frozen=True)
class CaseThreads:
    conversation_ids: list[UUID]
    user_id: UUID

    def __post_init__(self) -> None:
        if not self.conversation_ids:
            msg = "the case opened no thread"
            raise NoCaseThreadError(msg)


async def stored_verdicts(threads: CaseThreads) -> dict[str, ObservedVerdict]:
    async with attach_application():
        views = [
            view
            for conversation_id in threads.conversation_ids
            for view in await conversation_verdicts(conversation_id, threads.user_id)
        ]
    return newest_verdicts(views)


@dataclass(frozen=True)
class TurnsShown:
    """What the case's turns showed: each reply and the facts part beside each."""

    replies: list[str]
    facts: list[str]
    record_ids: list[list[str]] = field(default_factory=list)
    consult_options: list[str] = field(default_factory=list)
    offered_rows: FollowUpRows = field(default_factory=FollowUpRows)
    tool_reads: list[ToolRead] = field(default_factory=list)


async def observe(
    threads: CaseThreads,
    turns: TurnsShown,
    *,
    step_ids_unchanged: bool | None = None,
    ends_on: GateEnd | None = None,
    refused_tools: list[str],
) -> ObservedOutcome:
    """What the finished turns left behind, as the scorer reads it. The last
    turn is the one scored."""
    reply_text = turns.replies[-1] if turns.replies else ""
    last_facts = turns.facts[-1] if turns.facts else ""
    conversation_id = threads.conversation_ids[-1]
    strategy = await persisted_strategy(conversation_id)
    built = bool(strategy.strategy_ast)
    ast = StrategyAst.model_validate(strategy.strategy_ast) if built else None
    return ObservedOutcome(
        built_strategy=built,
        structure=structure_signature(ast) if ast is not None else None,
        record_type=strategy.record_type or None,
        step_count=strategy.step_count if built else None,
        step_ids_unchanged=step_ids_unchanged,
        tree=tree_from_ast(ast) if ast is not None else None,
        step_titles=step_titles(ast) if ast is not None else [],
        step_reasons=step_reasons(ast) if ast is not None else [],
        reply_text=reply_text,
        facts_text=last_facts,
        turn_replies=turns.replies,
        turn_facts=turns.facts,
        turn_record_ids=turns.record_ids,
        counts_in_genes=(counts_in_genes(reply_text, ast) if ast is not None else None),
        root_operator=root_operator(ast) if ast is not None else None,
        final_count_below_every_input=(
            final_count_below_every_input(ast) if ast is not None else None
        ),
        root_count=root_count(ast) if ast is not None else None,
        ends_on=ends_on,
        refused_tools=refused_tools,
        consult_options=turns.consult_options,
        offered_rows=turns.offered_rows,
        tool_reads=turns.tool_reads,
        verdicts=await stored_verdicts(threads),
    )


def _gene_list_text(path: Path) -> str:
    """The composer's text for a gene-id list: each line's first column, once."""
    firsts = (
        re.split(r"[,\t]", line)[0].strip() for line in path.read_text().splitlines()
    )
    ids = list(dict.fromkeys(f for f in firsts if f and not _GENE_ID_HEADER.match(f)))
    return gene_list_marker(path.name, ids)


def _turn_message(
    case: EvalCase,
    index: int,
    *,
    corpus_dir: Path | None = None,
) -> tuple[str, list[Path]]:
    """The turn's text with its gene-id lists appended, and the files sent inline."""
    paths = attachment_paths(case, index, directory=corpus_dir)
    lists = [p for p in paths if p.suffix.lower() in _GENE_LIST_SUFFIXES]
    inline = [p for p in paths if p not in lists]
    text = "\n\n".join([case.turns[index], *map(_gene_list_text, lists)])
    return text, inline


def _question_answers(gate: Gate, picks: list[str]) -> list[str]:
    """Each question's answer as ``respond --answer`` takes it: ``QID=VALUE``."""
    wanted = [pick.casefold() for pick in picks]
    answers: list[str] = []
    for question in gate.consult_questions:
        if question.kind == "free_text":
            # A free-text question with no pick takes the note the debugger's
            # own automatic answer sends.
            answers.append(
                f"{question.id}={'; '.join(picks) or 'proceed with defaults'}"
            )
            continue
        labels = [o.label for o in question.options]
        picked = [
            label for label in labels if any(w in label.casefold() for w in wanted)
        ]
        recommended = [o.label for o in question.options if o.recommended]
        chosen = picked or recommended or labels[:1]
        answers.append(f"{question.id}={','.join(chosen)}")
    return answers


class _CardAnswers:
    """The answer each card of one case gets: the answer the case names for the
    card's tool and turn, else its policy's. A named answer is given once."""

    def __init__(self, plan: GatePlan) -> None:
        self._plan = plan
        self._named = list(plan.answers)

    def reply(self, gate: Gate, *, turn: int, final: bool) -> GateAnswer | None:
        if gate.kind not in {"approval", "consult"} or gate.tool is None:
            return None
        for answer in self._named:
            if answer.card == gate.tool and answer.turn == turn:
                self._named.remove(answer)
                return answer
        return self._plan.default_answer(
            gate.tool, turn=turn, offer=gate.tool == ADOPT_TOOL, final=final
        )


async def _answer(
    args: RunArgs,
    answer: GateAnswer,
    gate: Gate,
    run_dir: Path,
) -> tuple[RunCapture, Gate] | None:
    """Answer the turn's pending card as ``respond`` does, from the case's answer."""
    picks = answer.picks
    return await drive_respond(
        RespondArgs(
            site=args.site,
            mode=args.mode,
            conversation_id=args.conversation_id,
            run_dir=run_dir,
            approve="prompt",
            via_worker=args.via_worker,
            quiet=True,
            wdk_token=args.wdk_token,
            assistant=args.assistant,
            effort=args.effort,
            user_id=args.user_id,
            accept=picks is None and answer.accept,
            deny=picks is None and not answer.accept,
            reason=answer.comment,
            answers=[] if picks is None else _question_answers(gate, picks),
        ),
    )


async def forget_user(user_id: UUID) -> None:
    """Delete the memories a case's user wrote, and their tombstones."""
    async with (
        attach_application(),
        lifespan_memory_store(get_settings().database_url) as raw,
        async_session_factory() as session,
    ):
        await purge_memories(MemoryStore(store=raw), session, user_id)


async def read_case_gene_ids(
    site_id: str,
    conversation_id: UUID,
    *,
    wdk_token: EnvToken | None,
) -> list[str] | None:
    """Fetch full root gene IDs from WDK for *conversation_id*, if pushed."""
    strategy = await persisted_strategy(conversation_id)
    if not strategy.strategy_ast:
        return None
    ast = StrategyAst.model_validate(strategy.strategy_ast)
    root_wdk_id = (ast.wdk_step_ids or {}).get(ast.root.id)
    if root_wdk_id is None:
        return None
    token = await optional_wdk_token(site_id, wdk_token)
    async with attach_application(), attach_wdk_auth(token):
        api = get_strategy_api(site_id)
        return await fetch_all_gene_ids(api, root_wdk_id)


async def _execute_case(case: EvalCase, run: _CaseRun) -> ObservedOutcome:
    shutil.rmtree(run.run_root / case.name, ignore_errors=True)
    try:
        return await _run_turns(case, run)
    finally:
        await forget_user(run.user_id)


async def run_one_case(
    case: EvalCase,
    *,
    run_root: Path,
    effort: ReasoningEffort | None = None,
    via_worker: bool = False,
    wdk_token: EnvToken | None = None,
    mode: ThreadMode = "build",
) -> ObservedOutcome:
    """Drive one case as a user of its own, whose memories go when it ends, so
    no case reads what another case wrote, in a run directory no earlier run
    left events in, since a card answer replays the events its directory holds."""
    return await _execute_case(
        case,
        _CaseRun(
            user_id=uuid4(),
            run_root=run_root,
            effort=effort,
            via_worker=via_worker,
            wdk_token=wdk_token,
            mode=mode,
        ),
    )


async def run_benchmark_case(
    case: EvalCase,
    *,
    run_root: Path,
    run: CorpusRun,
) -> ObservedOutcome:
    """Drive one case with optional custom attachments, gene fetch, and WDK sweep."""
    if run.corpus_dir is None and run.gold_cache_dir is None and not run.sweep_wdk:
        return await run_one_case(
            case,
            run_root=run_root,
            effort=run.effort,
            via_worker=run.via_worker,
            wdk_token=run.wdk_token,
            mode=run.mode,
        )
    return await _execute_case(
        case,
        _CaseRun(
            user_id=uuid4(),
            run_root=run_root,
            effort=run.effort,
            via_worker=run.via_worker,
            wdk_token=run.wdk_token,
            mode=run.mode,
            corpus_dir=run.corpus_dir,
            fetch_gene_ids=run.gold_cache_dir is not None,
            sweep_wdk=run.sweep_wdk,
        ),
    )


class _CaseRun(BaseModel):
    model_config = ConfigDict(frozen=True)

    user_id: UUID
    run_root: Path
    effort: ReasoningEffort | None
    via_worker: bool
    wdk_token: EnvToken | None
    mode: ThreadMode
    corpus_dir: Path | None = None
    fetch_gene_ids: bool = False
    sweep_wdk: bool = False


async def _run_turns(case: EvalCase, run: _CaseRun) -> ObservedOutcome:
    """Drive every turn of one case on a fresh thread, in order.

    The step ids are read on both sides of the last turn. A thread that held
    none before it observes nothing, because there was nothing to keep. The
    effort the run names wins over the case's. Each card gets the answer the
    case names for its tool and turn, else the case's policy's, and each
    answer writes its own run directory under the turn's.
    """
    conversation_id = uuid4()
    opened = [conversation_id]
    last = len(case.turns) - 1
    before: set[int] = set()
    replies: list[str] = []
    shown_facts: list[str] = []
    record_ids: list[list[str]] = []
    rows = FollowUpRows()
    ended = Gate(kind="none")
    refused: list[str] = []
    reads: list[ToolRead] = []
    cards = _CardAnswers(case.gates)
    try:
        for index in range(len(case.turns)):
            prompt, inline = _turn_message(case, index, corpus_dir=run.corpus_dir)
            if index in case.new_conversation_before:
                conversation_id = uuid4()
                opened.append(conversation_id)
            if index == last and last > 0:
                before = await persisted_wdk_step_ids(conversation_id)
            args = RunArgs(
                prompt=prompt,
                site=case.site_id,
                mode=run.mode,
                conversation_id=conversation_id,
                run_dir=run.run_root / case.name / f"turn-{index + 1}",
                approve="prompt",
                via_worker=run.via_worker,
                quiet=True,
                wdk_token=run.wdk_token,
                assistant=case.assistant_id,
                effort=case.effort if run.effort is None else run.effort,
                attachments=inline,
                user_id=run.user_id,
            )
            capture, ended = await drive_run(args)
            refused.extend(capture.refused_tools())
            reads.extend(capture.tool_reads())
            facts = capture.turn_facts()
            for given in range(1, _MAX_ANSWERS + 1):
                answer = cards.reply(ended, turn=index, final=index == last)
                if answer is None:
                    break
                answered = await _answer(
                    args, answer, ended, args.run_dir / f"answer-{given}"
                )
                if answered is None:
                    ended = Gate(kind="none")
                    break
                capture, ended = answered
                refused.extend(capture.refused_tools())
                reads.extend(capture.tool_reads())
                facts = capture.turn_facts() or facts
            rows = capture.offered_rows()
            rendered = capture.assistant_text()
            replies.append(unescaped_markdown(rendered))
            shown_facts.append(facts_text(facts))
            record_ids.append(records_shown(facts, rendered))
        after = await persisted_wdk_step_ids(conversation_id)
        observed = await observe(
            CaseThreads(conversation_ids=opened, user_id=run.user_id),
            TurnsShown(
                replies=replies,
                facts=shown_facts,
                record_ids=record_ids,
                consult_options=consult_labels(ended),
                offered_rows=rows,
                tool_reads=reads,
            ),
            step_ids_unchanged=(before == after) if before else None,
            ends_on=gate_end(ended),
            refused_tools=refused,
        )
        if run.fetch_gene_ids and observed.built_strategy:
            gene_ids = await read_case_gene_ids(
                case.site_id,
                opened[-1],
                wdk_token=run.wdk_token,
            )
            if gene_ids is not None:
                observed = observed.model_copy(update={"gene_ids": gene_ids})
        return with_read_unit(case.expected, observed)
    finally:
        if run.sweep_wdk and opened:
            token = await optional_wdk_token(case.site_id, run.wdk_token)
            await sweep_case_strategies(case.site_id, opened, wdk_token=token)


@dataclass
class CaseVerdict(Evaluator[EvalCase, ObservedOutcome, None]):
    """The corpus expectation, as the label the harness records: a drift verdict.

    ``builds`` holds the build each site reported at the start of the run. Each
    verdict is printed the moment it is known, so a long run shows its progress.
    """

    builds: dict[str, str]
    taxonomies: dict[str, PhyleticTree]
    gold_cache: GoldCache | None = None
    quiet: bool = False

    def evaluate(
        self,
        ctx: EvaluatorContext[EvalCase, ObservedOutcome, None],
    ) -> DriftVerdict:
        build = self.builds[ctx.inputs.site_id]
        taxonomy = self.taxonomies.get(ctx.inputs.site_id)
        gold_sets = (
            self.gold_cache.load(ctx.inputs.name, ctx.inputs.site_id, build)
            if self.gold_cache is not None
            else []
        )
        verdict = classify(
            ctx.inputs,
            ctx.output,
            build,
            taxonomy=taxonomy,
            gold_sets=gold_sets,
        )
        if not self.quiet:
            print(_progress_line(ctx, verdict, build, taxonomy, gold_sets), flush=True)
        return verdict


def refusals_label(refused_tools: list[str]) -> str:
    """The refusal count, and the refused tools in order when there are any."""
    named = f" ({', '.join(refused_tools)})" if refused_tools else ""
    return f"refusals={len(refused_tools)}{named}"


def _difference_line(difference: CaseDifference) -> str:
    """One difference as the progress line prints it, with the text it read."""
    line = (
        f"{difference.field}: expected {difference.expected!r}, "
        f"got {difference.actual!r}"
    )
    return f"{line} (read {difference.read})" if difference.read else line


def _progress_line(
    ctx: EvaluatorContext[EvalCase, ObservedOutcome, None],
    verdict: DriftVerdict,
    build: str,
    taxonomy: PhyleticTree | None,
    gold_sets: Sequence[GoldGeneSet] = (),
) -> str:
    """One case's verdict, time, root count, refusals and first difference."""
    drift = count_difference(ctx.inputs, ctx.output, build)
    named = [
        *score_case(ctx.inputs, ctx.output, taxonomy, gold_sets=gold_sets).differences,
        *([] if drift is None else [drift]),
    ]
    answered = answered_count(ctx.inputs.expected, ctx.output)
    count = "-" if answered is None else str(answered)
    first = "-" if not named else _difference_line(named[0])
    refusals = refusals_label(ctx.output.refused_tools)
    return (
        f"{verdict} {ctx.inputs.name} {round(ctx.duration, 3)}s "
        f"count={count} {refusals}  {first}"
    )


def build_dataset(
    cases: list[EvalCase],
    builds: dict[str, str],
    taxonomies: dict[str, PhyleticTree],
    *,
    gold_cache: GoldCache | None = None,
    quiet: bool = False,
) -> Dataset[EvalCase, ObservedOutcome, None]:
    """The corpus as a harness dataset, one row per case."""
    return Dataset[EvalCase, ObservedOutcome, None](
        name="strategist-logic",
        cases=[Case(name=case.name, inputs=case) for case in cases],
        evaluators=[
            CaseVerdict(
                builds=builds,
                taxonomies=taxonomies,
                gold_cache=gold_cache,
                quiet=quiet,
            )
        ],
    )


async def read_taxonomies(cases: list[EvalCase]) -> dict[str, PhyleticTree]:
    read: dict[str, PhyleticTree] = {}
    for site in sorted({case.site_id for case in cases if case.expected.expressions}):
        tree = await ortho_taxonomy(site)
        if tree is not None:
            read[site] = tree
    return read


class CorpusRun(BaseModel):
    model_config = ConfigDict(frozen=True)

    only: list[str] = Field(default_factory=list)
    effort: ReasoningEffort | None = None
    via_worker: bool = False
    wdk_token: EnvToken | None = None
    mode: ThreadMode = "build"
    corpus_dir: Path | None = None
    gold_cache_dir: Path | None = None
    seeds: int = Field(default=1, ge=1)
    concurrency: int = Field(default=1, ge=1)
    sweep_wdk: bool = False
    baseline: BaselineKind | None = None
    aggregate_only: bool = False
    model: str | None = None


_DEFAULT_RUN = CorpusRun()


async def run_corpus(
    *, run_root: Path, run: CorpusRun = _DEFAULT_RUN
) -> EvalRunSummary:
    """Run the corpus and return the summary.

    Each site's build, and the taxonomy of each site whose cases state
    expressions, is read once before the first case unless running the offline
    ``do-nothing`` baseline.
    """
    loaded = (
        load_corpus()
        if run.corpus_dir is None
        else load_corpus(directory=run.corpus_dir)
    )
    cases = [case for case in loaded if not run.only or case.name in run.only]
    if run.baseline == "do-nothing":
        builds = {case.site_id: "offline" for case in cases}
        taxonomies: dict[str, PhyleticTree] = {}
    else:
        if run.wdk_token is not None:
            await registered_token(run.wdk_token)
        builds = {site: await site_build(site) for site in {c.site_id for c in cases}}
        taxonomies = await read_taxonomies(cases)
    gold_cache = (
        GoldCache(run.gold_cache_dir) if run.gold_cache_dir is not None else None
    )
    dataset = build_dataset(
        cases,
        builds,
        taxonomies,
        gold_cache=gold_cache,
        quiet=run.aggregate_only,
    )
    # Why each case whose site login did not answer was not run.
    not_run: dict[str, str] = {}

    async def task(case: EvalCase) -> ObservedOutcome:
        try:
            if run.baseline is not None:
                return await run_baseline_case(
                    case,
                    run.baseline,
                    wdk_token=run.wdk_token,
                    model_id=run.model,
                )
            return await run_benchmark_case(case, run_root=run_root, run=run)
        except LoginUnansweredError as exc:
            not_run[case.name] = str(exc)
            raise

    report = await dataset.evaluate(
        task, max_concurrency=run.concurrency, progress=False
    )

    by_name = {case.name: case for case in cases}
    results: list[CaseResult] = []
    for reported in report.cases:
        case = by_name[reported.name]
        gold_sets = (
            gold_cache.load(case.name, case.site_id, builds[case.site_id])
            if gold_cache is not None
            else ()
        )
        result = judged(
            case,
            reported.output,
            builds[case.site_id],
            taxonomies.get(case.site_id),
            gold_sets=gold_sets,
        )
        results.append(
            result.model_copy(
                update={"duration_seconds": round(reported.task_duration, 3)}
            )
        )
    results.extend(
        CaseResult(name=failure.name, verdict="not-run", error=not_run[failure.name])
        if failure.name in not_run
        else CaseResult(name=failure.name, verdict="fail", error=failure.error_message)
        for failure in report.failures
    )
    return EvalRunSummary(
        harness=HARNESS,
        provider=get_settings().strategist_chat_provider,
        assistant_id=cases[0].assistant_id if cases else "",
        ran_at=datetime.datetime.now(tz=datetime.UTC).isoformat(timespec="seconds"),
        cases=sorted(results, key=lambda result: result.name),
    )


async def run_multi_seed(
    *, run_root: Path, run: CorpusRun = _DEFAULT_RUN
) -> list[EvalRunSummary]:
    """Run ``run.seeds`` independent passes under isolated seed directories."""
    if run.seeds == 1:
        return [await run_corpus(run_root=run_root, run=run)]
    return [
        await run_corpus(run_root=run_root / f"seed-{seed_index}", run=run)
        for seed_index in range(1, run.seeds + 1)
    ]


__all__ = [
    "HARNESS",
    "CaseThreads",
    "CorpusRun",
    "TurnsShown",
    "build_dataset",
    "facts_text",
    "observe",
    "persisted_strategy",
    "persisted_wdk_step_ids",
    "read_case_gene_ids",
    "read_taxonomies",
    "refusals_label",
    "run_benchmark_case",
    "run_corpus",
    "run_multi_seed",
    "run_one_case",
    "stored_verdicts",
]
