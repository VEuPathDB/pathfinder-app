"""The curation desk and the eval run command.

Usage::

    python -m strategist.devtools.evals staged
    python -m strategist.devtools.evals show <staging-id>
    python -m strategist.devtools.evals promote <staging-id> --name <case-name> \\
        --rationale "what this pins" [--turn ...] [--note ...]
    python -m strategist.devtools.evals corpus
    python -m strategist.devtools.evals run --sites FILE [--only NAME ...] \\
        [--out FILE] [--effort EFFORT] [--via-worker] [--mode MODE] \\
        [--model ID] [--wdk-token-env NAME]

``promote`` writes the corpus file and ends the association: the staged row
keeps its content hash and loses its user, its thread and its extract.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import signal
import sys
from collections.abc import Awaitable, Callable, Iterable
from pathlib import Path
from typing import overload
from uuid import UUID

from assistant_core.platform.db import async_session_factory
from pydantic import BaseModel

from strategist.devtools import chat, run_models
from strategist.devtools.benchmark_golds import derive_golds
from strategist.devtools.chat import route_framework_logs_to_stderr
from strategist.devtools.eval_runner import (
    CorpusRun,
    refusals_label,
    run_corpus,
    run_multi_seed,
)
from strategist.devtools.wdk_cache_proxy import WdkCacheProxy
from strategist.evals.case import ExpectedOutcome, GatePlan
from strategist.evals.gold_cache import GoldCache
from strategist.evals.stats import (
    CompareConfig,
    DecisionRule,
    SliceDelta,
    compare_arms,
    flip_rate,
)
from strategist.evals.store import CORPUS_DIR, load_corpus
from strategist.evals.summary import EvalRunSummary, SliceMetrics, aggregate_summary
from strategist.evals.triage import triage_corpus
from strategist.evals.wdk_cache import CacheStats
from strategist.persistence.repositories.eval_staging import EvalStagingRepository
from strategist.platform.stage_sites import use_sites_file
from strategist.services.eval_data.curation import (
    PromotionEdits,
    default_expectation,
    promote_staged_case,
    staged_extract,
)
from strategist.services.eval_data.extraction import extract_eval_candidates

# Beside the chat debugger's artifacts, so an eval run is inspectable with the
# same commands.
RUN_ROOT = chat.RUN_ROOT / "evals"


def _staging() -> EvalStagingRepository:
    return EvalStagingRepository(session_factory=async_session_factory)


def _origin(rated_message_id: UUID | None, turn_count: int) -> str:
    """How the row was staged: the thread's extraction, or a disliked turn."""
    if rated_message_id is None:
        return "extracted"
    return f"disliked turn {turn_count}"


async def _list_staged() -> int:
    rows = await _staging().list_staged()
    if not rows:
        print("no staged candidates")
        return 0
    for row in rows:
        extract = staged_extract(row)
        first = extract.turns[0].request if extract.turns else ""
        built = "built" if extract.strategy is not None else "no build"
        origin = _origin(row.rated_message_id, len(extract.turns))
        print(
            f"{row.id}  {row.site_id:12} {row.assistant_id:12} {built:9} "
            f"{origin:18} {first[:60]}"
        )
    print(f"{len(rows)} staged candidate(s)")
    return 0


async def _show(staging_id: UUID) -> int:
    row = await _staging().get(staging_id)
    if row is None:
        print(f"no staged case {staging_id}", file=sys.stderr)
        return 2
    extract = staged_extract(row)
    print(f"staging id : {row.id}")
    print(f"site       : {row.site_id}")
    print(f"assistant  : {row.assistant_id}")
    print(f"staged at  : {row.staged_at.isoformat()}")
    print(f"origin     : {_origin(row.rated_message_id, len(extract.turns))}")
    for index, turn in enumerate(extract.turns, 1):
        print(f"\n--- turn {index} request ---\n{turn.request}")
        if turn.reply:
            print(f"--- turn {index} reply ---\n{turn.reply}")
    if extract.strategy is not None:
        print(f"\nstructure  : {extract.strategy.structure}")
        print(f"steps      : {extract.strategy.step_count}")
    print("\nsuggested expectation:")
    print(default_expectation(row).model_dump_json(indent=2, by_alias=True))
    return 0


async def _promote(args: argparse.Namespace) -> int:
    path = await promote_staged_case(
        staging=_staging(),
        staging_id=UUID(args.staging_id),
        edits=PromotionEdits(
            name=args.name,
            rationale=args.rationale,
            turns=args.turn or None,
            expected=(
                None
                if args.expect is None
                else ExpectedOutcome.model_validate_json(args.expect)
            ),
            curator_note=args.note,
            gates=GatePlan.model_validate_json(args.gates),
        ),
    )
    print(f"promoted -> {path}")
    return 0


async def _extract_now() -> int:
    report = await extract_eval_candidates()
    print(
        f"considered={report.considered} staged={report.staged} "
        f"skipped={report.skipped}",
    )
    return 0


_BUILD_LABELS: dict[bool | None, str] = {
    True: "builds",
    False: "no build",
    None: "either",
}


def _list_corpus() -> int:
    cases = load_corpus()
    for case in cases:
        build = _BUILD_LABELS[case.expected.builds_strategy]
        print(f"{case.name:52} {case.site_id:10} {build:9} {case.provenance.origin}")
    print(f"{len(cases)} case(s) in {CORPUS_DIR}")
    return 0


_MARKS = {
    "pass": "PASS",
    "re-measure": "RE-MEASURE",
    "fail": "FAIL",
    "not-run": "NOT RUN",
}


def _read_token(wdk_token_env: str | None) -> chat.EnvToken | None:
    return None if wdk_token_env is None else chat.EnvToken.read(wdk_token_env)


def _write_json(path: Path, model: BaseModel) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = model.model_dump(by_alias=True, mode="json")
    path.write_text(json.dumps(payload, indent=2) + "\n")


def _run(args: argparse.Namespace) -> int:
    try:
        offline_do_nothing = args.baseline == "do-nothing"
        if not offline_do_nothing and args.sites is None:
            print(
                "x --sites is required unless --baseline do-nothing",
                file=sys.stderr,
            )
            return 2
        if args.via_worker and args.wdk_cache:
            print(
                "x --via-worker cannot use in-process --wdk-cache; run "
                "`cache-proxy --out-sites ...` and pass that file to the worker and --sites.",
                file=sys.stderr,
            )
            return 2
        sites = (
            None
            if offline_do_nothing
            else chat.chosen_sites_file(args.sites, via_worker=args.via_worker)
        )
        token = _read_token(args.wdk_token_env)
        with run_models.pinned_run(args.model) as roles:
            identity = [] if token is None else [chat.identity_line(token)]
            run_lines = (
                [*run_models.role_lines(roles), *identity] if roles else identity
            )
            return _run_and_print(args, sites, token, run_lines)
    except (
        chat.SitesChoiceError,
        chat.MissingCredentialsError,
        run_models.RunModelError,
    ) as exc:
        print(f"x {exc}", file=sys.stderr)
        return 2


def _print_slices(title: str, slices: list[SliceMetrics]) -> None:
    if not slices:
        return
    print(f"  {title}:")
    for s in slices:
        jac = "" if s.mean_jaccard is None else f"  meanJaccard={s.mean_jaccard:.4f}"
        print(
            f"    {s.name:20} {s.passed}/{s.case_count} "
            f"({s.pass_rate:.4f}){jac} errored={s.errored}"
        )


def _print_aggregate(summary: EvalRunSummary) -> None:
    agg = aggregate_summary(summary)
    jac = "" if agg.mean_jaccard is None else f" meanJaccard={agg.mean_jaccard:.4f}"
    print(
        f"--- {agg.passed}/{agg.case_count} passed (passRate={agg.pass_rate:.4f}{jac}, "
        f"re-measure {agg.re_measure}, failed {agg.failed}, "
        f"errored {agg.errored}, not run {agg.not_run}) "
        f"refusals={agg.refusals} harness={agg.harness} provider={agg.provider}"
    )
    _print_slices("by site", agg.by_site)
    _print_slices("by task_type", agg.by_task_type)
    _print_slices("by tool_family", agg.by_tool_family)


def _print_single_summary(
    summary: EvalRunSummary,
    *,
    aggregate_only: bool,
    run_lines: list[str],
    out: str | None,
) -> None:
    if aggregate_only:
        _print_aggregate(summary)
        for line in run_lines:
            print(line)
        if out:
            _write_json(Path(out), aggregate_summary(summary))
            print(f"summary -> {out}")
        return

    if out:
        _write_json(Path(out), summary)
    for case in summary.cases:
        mark = "ERROR" if case.errored else _MARKS[case.verdict]
        count = "" if case.observed_count is None else f"  count {case.observed_count}"
        jac = "" if case.gene_set is None else f"  jaccard {case.gene_set.jaccard:.3f}"
        refusals = refusals_label(case.refused_tools)
        print(f"{mark}  {case.name}  {case.duration_seconds}s{count}{jac}  {refusals}")
        if case.distance is not None:
            print(
                f"      distance: topology {case.distance.topology}, "
                f"searches {case.distance.search_selection}, "
                f"labelled {case.distance.labelled}, "
                f"parameter fidelity {case.distance.parameter_fidelity}",
            )
        if case.errored:
            print(f"      error: {case.error}")
        elif case.error:
            print(f"      {case.error}")
        drift = [] if case.count_drift is None else [case.count_drift]
        for difference in [*case.differences, *drift]:
            print(
                f"      {difference.field}: expected {difference.expected!r}, "
                f"got {difference.actual!r}",
            )
    for line in run_lines:
        print(line)
    print(
        f"--- {summary.passed}/{summary.case_count} passed "
        f"(re-measure {summary.re_measure}, failed {summary.failed}, "
        f"errored {summary.errored}, not run {summary.not_run}) "
        f"refusals={summary.refusals} "
        f"harness={summary.harness} provider={summary.provider}",
    )
    if out:
        print(f"summary -> {out}")


async def _run_coro_with_cache[T](
    sites: Path,
    cache_path: Path,
    coro_fn: Callable[[WdkCacheProxy], Awaitable[T]],
) -> tuple[T, CacheStats]:
    async with WdkCacheProxy(sites, cache_path) as proxy:
        use_sites_file(str(proxy.sites_file))
        result = await coro_fn(proxy)
    return result, proxy.stats


def _run_and_print(
    args: argparse.Namespace,
    sites: Path | None,
    token: chat.EnvToken | None,
    run_lines: list[str],
) -> int:
    if sites is not None:
        use_sites_file(str(sites))
    for line in run_lines:
        print(line)
    corpus_run = CorpusRun(
        only=args.only,
        effort=args.effort,
        via_worker=args.via_worker,
        wdk_token=token,
        mode=args.mode,
        corpus_dir=None if args.corpus is None else Path(args.corpus),
        gold_cache_dir=None if args.gold_cache is None else Path(args.gold_cache),
        seeds=args.seeds,
        concurrency=args.concurrency,
        sweep_wdk=args.sweep_wdk,
        baseline=args.baseline,
        aggregate_only=args.aggregate_only,
        model=args.model,
    )
    cache_path = None if args.wdk_cache is None else Path(args.wdk_cache)

    if corpus_run.seeds == 1:
        if cache_path is not None and sites is not None:
            summary, stats = asyncio.run(
                _run_coro_with_cache(
                    sites,
                    cache_path,
                    lambda _proxy: run_corpus(run_root=RUN_ROOT, run=corpus_run),
                )
            )
            print(
                f"wdk-cache: hits={stats.hits} misses={stats.misses} bypassed={stats.bypassed}"
            )
        else:
            summary = asyncio.run(run_corpus(run_root=RUN_ROOT, run=corpus_run))
        _print_single_summary(
            summary,
            aggregate_only=args.aggregate_only,
            run_lines=run_lines,
            out=args.out,
        )
        return 0

    if cache_path is not None and sites is not None:
        summaries, stats = asyncio.run(
            _run_coro_with_cache(
                sites,
                cache_path,
                lambda _proxy: run_multi_seed(run_root=RUN_ROOT, run=corpus_run),
            )
        )
        print(
            f"wdk-cache: hits={stats.hits} misses={stats.misses} bypassed={stats.bypassed}"
        )
    else:
        summaries = asyncio.run(run_multi_seed(run_root=RUN_ROOT, run=corpus_run))
    for seed_idx, summary in enumerate(summaries, start=1):
        print(f"=== seed {seed_idx}/{len(summaries)} ===")
        _print_aggregate(summary)
        if args.out:
            base = Path(args.out)
            seed_path = base.with_name(f"{base.stem}.seed-{seed_idx}{base.suffix}")
            _write_json(
                seed_path,
                aggregate_summary(summary) if args.aggregate_only else summary,
            )
    rates = [s.pass_rate for s in summaries]
    mean_rate = round(sum(rates) / len(rates), 4) if rates else 0.0
    print(
        f"=== multi-seed ({len(summaries)} seeds) "
        f"meanPassRate={mean_rate:.4f} flipRate={flip_rate(summaries):.4f} ==="
    )
    return 0


def _derive_golds_cmd(args: argparse.Namespace) -> int:
    try:
        sites = chat.chosen_sites_file(args.sites, via_worker=False)
        token = _read_token(args.wdk_token_env)
    except (chat.SitesChoiceError, chat.MissingCredentialsError) as exc:
        print(f"x {exc}", file=sys.stderr)
        return 2
    use_sites_file(str(sites))
    loaded = (
        load_corpus()
        if args.corpus is None
        else load_corpus(directory=Path(args.corpus))
    )
    only = set(args.only)
    cases = [case for case in loaded if not only or case.name in only]
    if args.wdk_cache is not None:
        summary, stats = asyncio.run(
            _run_coro_with_cache(
                sites,
                Path(args.wdk_cache),
                lambda proxy: derive_golds(
                    cases,
                    GoldCache(Path(args.out)),
                    wdk_token=token,
                    upstream_hosts=proxy.upstream_hosts,
                ),
            )
        )
        print(
            f"wdk-cache: hits={stats.hits} misses={stats.misses} bypassed={stats.bypassed}"
        )
    else:
        summary = asyncio.run(
            derive_golds(cases, GoldCache(Path(args.out)), wdk_token=token)
        )
    print(
        f"golds derived={summary.derived} skipped={summary.skipped} "
        f"failed={summary.failed}"
    )
    for failure in summary.failures:
        print(f"  FAIL {failure.case_name}: {failure.error}")
    return 0 if summary.failed == 0 else 1


def _load_summaries(paths: list[str]) -> list[EvalRunSummary]:
    loaded: list[EvalRunSummary] = []
    for raw in paths:
        path = Path(raw)
        files = sorted(path.glob("*.json")) if path.is_dir() else [path]
        loaded.extend(EvalRunSummary.model_validate_json(p.read_text()) for p in files)
    return loaded


def _format_delta(delta: SliceDelta) -> str:
    return (
        f"{delta.name:20} n={delta.n_cases} clusters={delta.n_clusters} "
        f"A={delta.arm_a:.4f} B={delta.arm_b:.4f} delta={delta.delta:+.4f} "
        f"[{delta.ci_low:+.4f}, {delta.ci_high:+.4f}] "
        f"disc=+{delta.discordant_b_better}/-{delta.discordant_a_better} "
        f"p={delta.sign_test_p:.4f}"
    )


def _compare_cmd(args: argparse.Namespace) -> int:
    arm_a = _load_summaries(args.arm_a)
    arm_b = _load_summaries(args.arm_b)
    rule = (
        None
        if args.rule is None
        else DecisionRule.model_validate_json(Path(args.rule).read_text())
    )
    report = compare_arms(
        arm_a,
        arm_b,
        CompareConfig(
            label_a=args.label_a,
            label_b=args.label_b,
            metric=args.metric,
            rule=rule,
            n_resamples=args.resamples,
            seed=args.seed,
        ),
    )
    print(
        f"Comparison {report.arm_a_label} ({report.seeds_a} seeds) -> "
        f"{report.arm_b_label} ({report.seeds_b} seeds) metric={report.metric}"
    )
    print(f"  {_format_delta(report.overall)}")
    for group_name, slices in (
        ("by_site", report.by_site),
        ("by_task_type", report.by_task_type),
        ("by_tool_family", report.by_tool_family),
    ):
        if slices:
            print(f"  {group_name}:")
            for item in slices:
                print(f"    {_format_delta(item)}")
    print(
        f"  flipRate: A={report.flip_rate_a:.4f} B={report.flip_rate_b:.4f}  "
        f"errorRate: A={report.error_rate_a:.4f} B={report.error_rate_b:.4f}"
    )
    reasons = (
        f" ({'; '.join(report.decision_reasons)})" if report.decision_reasons else ""
    )
    print(f"Decision: {report.decision}{reasons}")
    if args.out:
        _write_json(Path(args.out), report)
    return 0


def _triage_cmd(args: argparse.Namespace) -> int:
    loaded = (
        load_corpus()
        if args.corpus is None
        else load_corpus(directory=Path(args.corpus))
    )
    report = triage_corpus(loaded)
    print(f"Triage over {report.total_cases} case(s)")
    print(f"  by_site: {report.by_site}")
    print(f"  by_split: {report.by_split}")
    print(f"  by_task_type: {report.by_task_type}")
    print(
        f"  passes_do_nothing ({len(report.passes_do_nothing)}): {report.passes_do_nothing}"
    )
    print(
        f"  duplicate_turn_groups ({len(report.duplicate_turn_groups)}): {report.duplicate_turn_groups}"
    )
    print(
        f"  scripted_count_quotes ({len(report.scripted_count_quotes)}): {report.scripted_count_quotes}"
    )
    print(
        f"  product_tool_prompts ({len(report.product_tool_prompts)}): {report.product_tool_prompts}"
    )
    print(
        f"  missing_gold_readings ({len(report.missing_gold_readings)}): {report.missing_gold_readings}"
    )
    if args.out:
        _write_json(Path(args.out), report)
    return 0


async def _serve_cache_proxy(args: argparse.Namespace) -> int:
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)
    async with WdkCacheProxy(
        Path(args.sites),
        Path(args.cache),
        bind_host=args.bind_host,
        advertise_host=args.advertise_host,
        out_sites_path=Path(args.out_sites),
    ) as proxy:
        print(f"cache-proxy listening; sites -> {proxy.sites_file}", flush=True)
        await stop.wait()
        stats = proxy.stats
    print(
        f"wdk-cache: hits={stats.hits} misses={stats.misses} bypassed={stats.bypassed}"
    )
    return 0


class _EvalArgParser(argparse.ArgumentParser):
    @overload
    def parse_known_args(
        self, args: Iterable[str] | None = None, namespace: None = None
    ) -> tuple[argparse.Namespace, list[str]]: ...

    @overload
    def parse_known_args[N](
        self, args: Iterable[str] | None, namespace: N
    ) -> tuple[N, list[str]]: ...

    @overload
    def parse_known_args[N](self, *, namespace: N) -> tuple[N, list[str]]: ...

    def parse_known_args(
        self,
        args: Iterable[str] | None = None,
        namespace: object = None,
    ) -> tuple[object, list[str]]:
        parsed, remaining = super().parse_known_args(
            args,
            namespace if isinstance(namespace, argparse.Namespace) else None,
        )
        if (
            isinstance(parsed, argparse.Namespace)
            and parsed.command == "run"
            and parsed.sites is None
            and parsed.baseline != "do-nothing"
        ):
            self.error("the following arguments are required: --sites")
        return parsed, remaining


def _build_parser() -> argparse.ArgumentParser:
    parser = _EvalArgParser(prog="strategist.devtools.evals")
    sub = parser.add_subparsers(
        dest="command", required=True, parser_class=argparse.ArgumentParser
    )

    sub.add_parser("staged", help="list the candidates awaiting curation")
    sub.add_parser("extract", help="run one extraction pass now")
    sub.add_parser("corpus", help="list the promoted cases")

    show = sub.add_parser("show", help="show one candidate in full")
    show.add_argument("staging_id")

    promote = sub.add_parser("promote", help="write a candidate into the corpus")
    promote.add_argument("staging_id")
    promote.add_argument("--name", required=True, help="case name, also the file name")
    promote.add_argument("--rationale", required=True, help="what the case pins")
    promote.add_argument(
        "--turn",
        action="append",
        default=[],
        metavar="TEXT",
        help="override the request text; repeat once per turn, in order",
    )
    promote.add_argument(
        "--expect",
        default=None,
        metavar="JSON",
        help=(
            "the expectation as JSON, e.g. '{\"buildsStrategy\": false}'; "
            "defaults to what the recorded run did, which `show` prints; "
            "a disliked turn has no default and requires it"
        ),
    )
    promote.add_argument(
        "--gates",
        required=True,
        metavar="JSON",
        help=(
            'how the case meets its cards, e.g. \'{"policy": "decline-offers"}\' '
            'or \'{"policy": "leave", "answers": [{"card": "delete_step", '
            '"turn": 1}]}\''
        ),
    )
    promote.add_argument("--note", default="", help="curator note")

    run = sub.add_parser(
        "run",
        help=(
            "run the corpus through the turn pipeline on the configured provider; "
            "needs WDK_DEV_EMAIL and WDK_DEV_PASSWORD, or --wdk-token-env"
        ),
    )
    run.add_argument(
        "--sites",
        default=None,
        metavar="PATH",
        help=(
            "sites file every case reads; required unless running --baseline do-nothing"
        ),
    )
    run.add_argument("--only", nargs="*", default=[], metavar="NAME")
    run.add_argument("--out", default=None, metavar="FILE")
    run.add_argument(
        "--corpus",
        default=None,
        metavar="DIR",
        help="read eval cases from DIR instead of the shipped corpus",
    )
    run.add_argument(
        "--gold-cache",
        default=None,
        metavar="DIR",
        help="grade gene-set overlap against build-keyed golds cached under DIR",
    )
    run.add_argument(
        "--seeds", type=int, default=1, help="number of independent run seeds"
    )
    run.add_argument("--concurrency", type=int, default=1, help="max concurrent cases")
    run.add_argument(
        "--sweep-wdk",
        action="store_true",
        help="delete temporary WDK strategies created by each case after grading",
    )
    run.add_argument(
        "--baseline",
        choices=("do-nothing", "single-search", "no-tools"),
        default=None,
        help="run a comparison baseline instead of the Strategist pipeline",
    )
    run.add_argument(
        "--aggregate-only",
        action="store_true",
        help="print and write only aggregate metrics without per-case names or details",
    )
    run.add_argument(
        "--effort",
        choices=chat.EFFORTS,
        default=None,
        help=(
            "reasoning effort for every role of every case (else the case's "
            "effort, else each role's tier effort)"
        ),
    )
    run.add_argument(
        "--via-worker",
        action="store_true",
        help="run every turn through the real worker, so durable tools execute",
    )
    run.add_argument(
        "--mode",
        choices=chat.MODES,
        default="build",
        help="the thread mode every turn of every case sends",
    )
    run.add_argument(
        "--model",
        default=None,
        metavar="ID",
        help=(
            "one catalog model for every role of every case, the title generator, "
            "the note compactor and the injection judge included"
        ),
    )
    run.add_argument(
        "--wdk-token-env",
        default=None,
        metavar="NAME",
        help="read the WDK token from this environment variable, with no sign-in",
    )
    run.add_argument(
        "--wdk-cache",
        default=None,
        metavar="PATH",
        help="run behind a semantic read-through WDK/EDA SQLite cache at PATH",
    )

    derive = sub.add_parser(
        "derive-golds",
        help="materialize goldReadings into build-keyed gold gene-set cache JSON files",
    )
    derive.add_argument("--sites", required=True, metavar="PATH")
    derive.add_argument("--out", required=True, metavar="DIR")
    derive.add_argument("--corpus", default=None, metavar="DIR")
    derive.add_argument("--only", nargs="*", default=[], metavar="NAME")
    derive.add_argument("--wdk-token-env", default=None, metavar="NAME")
    derive.add_argument(
        "--wdk-cache",
        default=None,
        metavar="PATH",
        help="run behind a semantic read-through WDK/EDA SQLite cache at PATH",
    )

    cache_proxy = sub.add_parser(
        "cache-proxy",
        help="serve a standalone semantic read-through WDK/EDA cache proxy",
    )
    cache_proxy.add_argument("--sites", required=True, metavar="PATH")
    cache_proxy.add_argument("--cache", required=True, metavar="PATH")
    cache_proxy.add_argument("--out-sites", required=True, metavar="PATH")
    cache_proxy.add_argument("--bind-host", default="127.0.0.1")
    cache_proxy.add_argument("--advertise-host", default="127.0.0.1")

    compare = sub.add_parser(
        "compare",
        help="compare two multi-seed run arms with paired cluster bootstrap and sign tests",
    )
    compare.add_argument("--arm-a", nargs="+", required=True, metavar="PATH")
    compare.add_argument("--arm-b", nargs="+", required=True, metavar="PATH")
    compare.add_argument("--label-a", default="A")
    compare.add_argument("--label-b", default="B")
    compare.add_argument(
        "--metric",
        choices=("pass_rate", "mean_jaccard"),
        default="pass_rate",
    )
    compare.add_argument("--rule", default=None, metavar="PATH")
    compare.add_argument("--resamples", type=int, default=10_000)
    compare.add_argument("--seed", type=int, default=0)
    compare.add_argument("--out", default=None, metavar="FILE")

    triage = sub.add_parser(
        "triage",
        help="audit a corpus offline for trivial passes, duplicates, and missing golds",
    )
    triage.add_argument("--corpus", default=None, metavar="DIR")
    triage.add_argument("--out", default=None, metavar="FILE")
    return parser


def main(argv: list[str] | None = None) -> int:
    route_framework_logs_to_stderr()
    args = _build_parser().parse_args(argv)
    if args.command == "staged":
        code = asyncio.run(_list_staged())
    elif args.command == "extract":
        code = asyncio.run(_extract_now())
    elif args.command == "corpus":
        code = _list_corpus()
    elif args.command == "show":
        code = asyncio.run(_show(UUID(args.staging_id)))
    elif args.command == "promote":
        code = asyncio.run(_promote(args))
    elif args.command == "derive-golds":
        code = _derive_golds_cmd(args)
    elif args.command == "compare":
        code = _compare_cmd(args)
    elif args.command == "triage":
        code = _triage_cmd(args)
    elif args.command == "cache-proxy":
        code = asyncio.run(_serve_cache_proxy(args))
    else:
        code = _run(args)
    return code


if __name__ == "__main__":
    sys.exit(main())
