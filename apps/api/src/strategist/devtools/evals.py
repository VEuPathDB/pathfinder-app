"""The curation desk and the eval run command.

Usage::

    python -m strategist.devtools.evals staged
    python -m strategist.devtools.evals show <staging-id>
    python -m strategist.devtools.evals promote <staging-id> --name <case-name> \\
        --rationale "what this pins" [--turn ...] [--note ...]
    python -m strategist.devtools.evals corpus
    python -m strategist.devtools.evals run --sites FILE [--only NAME ...] \\
        [--out FILE] [--effort EFFORT] [--via-worker] [--mode MODE] \\
        [--model ID] [--wdk-token-env NAME] [--build-agent AGENT]

``promote`` writes the corpus file and ends the association: the staged row
keeps its content hash and loses its user, its thread and its extract.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import get_args
from uuid import UUID

from assistant_core.platform.db import async_session_factory

from strategist.devtools import chat, run_models
from strategist.devtools.chat import route_framework_logs_to_stderr
from strategist.devtools.eval_runner import (
    CorpusRun,
    assumed_label,
    refusals_label,
    run_corpus,
)
from strategist.domain.modes import BuildAgent
from strategist.evals.case import ExpectedOutcome, GatePlan
from strategist.evals.store import CORPUS_DIR, load_corpus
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
    if extract.verification is not None:
        print(f"verified   : {extract.verification.passed}")
        print(f"reason     : {extract.verification.reason}")
        evidence = extract.verification.evidence
        if evidence is not None:
            print(f"evidence   : {evidence.model_dump_json(indent=2, by_alias=True)}")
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


def _run(args: argparse.Namespace) -> int:
    try:
        sites = chat.chosen_sites_file(args.sites, via_worker=args.via_worker)
        token = (
            None
            if args.wdk_token_env is None
            else chat.EnvToken.read(args.wdk_token_env)
        )
        with run_models.pinned_run(args.model) as roles:
            identity = [] if token is None else [chat.identity_line(token)]
            run_lines = (
                [*run_models.role_lines(roles), chat.identity_line(token)]
                if roles
                else identity
            )
            return _run_and_print(args, sites, token, run_lines)
    except (
        chat.SitesChoiceError,
        chat.MissingCredentialsError,
        run_models.RunModelError,
    ) as exc:
        print(f"✖ {exc}", file=sys.stderr)
        return 2


def _run_and_print(
    args: argparse.Namespace,
    sites: Path,
    token: chat.EnvToken | None,
    run_lines: list[str],
) -> int:
    use_sites_file(str(sites))
    for line in run_lines:
        print(line)
    summary = asyncio.run(
        run_corpus(
            run_root=RUN_ROOT,
            run=CorpusRun(
                only=args.only,
                effort=args.effort,
                via_worker=args.via_worker,
                wdk_token=token,
                mode=args.mode,
                build_agent=args.build_agent,
            ),
        ),
    )
    if args.out:
        payload = summary.model_dump(by_alias=True, mode="json")
        Path(args.out).write_text(json.dumps(payload, indent=2) + "\n")
    for case in summary.cases:
        mark = "ERROR" if case.errored else _MARKS[case.verdict]
        count = "" if case.observed_count is None else f"  count {case.observed_count}"
        assumed = assumed_label(case.assumed)
        refusals = refusals_label(case.refused_tools)
        print(
            f"{mark}  {case.name}  {case.duration_seconds}s{count}  "
            f"{assumed}  {refusals}"
        )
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
        f"{assumed_label(summary.assumed)} "
        f"harness={summary.harness} provider={summary.provider} "
        f"build-agent={summary.build_agent}",
    )
    if args.out:
        print(f"summary -> {args.out}")
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="strategist.devtools.evals")
    sub = parser.add_subparsers(dest="command", required=True)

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
        required=True,
        metavar="PATH",
        help=(
            "sites file every case reads; the recorded counts were measured on "
            "the sites that file names, so a run names it every time"
        ),
    )
    run.add_argument("--only", nargs="*", default=[], metavar="NAME")
    run.add_argument("--out", default=None, metavar="FILE")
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
        "--build-agent",
        choices=get_args(BuildAgent.__value__),
        default="pipeline",
        help="the agent every thread the run opens builds with; each case is graded on it",
    )
    run.add_argument(
        "--wdk-token-env",
        default=None,
        metavar="NAME",
        help="read the WDK token from this environment variable, with no sign-in",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    route_framework_logs_to_stderr()
    args = _build_parser().parse_args(argv)
    if args.command == "staged":
        return asyncio.run(_list_staged())
    if args.command == "extract":
        return asyncio.run(_extract_now())
    if args.command == "corpus":
        return _list_corpus()
    if args.command == "show":
        return asyncio.run(_show(UUID(args.staging_id)))
    if args.command == "promote":
        return asyncio.run(_promote(args))
    return _run(args)


if __name__ == "__main__":
    sys.exit(main())
