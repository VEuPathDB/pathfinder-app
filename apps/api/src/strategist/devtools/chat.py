from __future__ import annotations

import argparse
import asyncio
import os
import re
import sys
import time
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Any, Literal, get_args
from uuid import UUID, uuid4

import httpx
import structlog
from assistant_core.conversation.checkpointer import lifespan_checkpointer
from assistant_core.conversation.event_stream import (
    fetch_chunks_after,
    latest_turn_boundary,
)
from assistant_core.graph.turn_state import (
    PendingApproval,
    PendingDurableCall,
    UserQuestionAnswer,
)
from assistant_core.mcp.admission import install_admitted_sources
from assistant_core.memory.lifespan import lifespan_memory_store
from assistant_core.models.capture import capture_llm
from assistant_core.persistence.repositories.background_tasks import (
    BackgroundTaskRepository,
)
from assistant_core.platform.db import async_session_factory
from assistant_core.platform.telemetry import TurnTelemetry
from assistant_core.platform.types import ReasoningEffort
from assistant_core.registry import resolve_turn_assistant
from assistant_core.spec import AssistantSpec
from assistant_core.tasks.chat_turn import defer_chat_turn
from assistant_core.tasks.job_context import install_durable_job_context
from assistant_core.tasks.scope import attach_user_id
from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from veupathdb.devtools import capture_wdk
from veupathdb.errors import WDKLoginRequiredError
from veupathdb.wdk import password_login

from strategist.ai.conversation.request_body import ChatRequestBody
from strategist.ai.conversation.turn_runner import TurnRequest, run_turn
from strategist.assistants.registry import get_assistant_registry
from strategist.devtools import inspector, run_models
from strategist.devtools.capture import (
    LoggedCapture,
    RunCapture,
    capture_tracebacks,
    collect_worker_llm,
    local_run_root,
    reset_run_dir,
    worker_llm_dir,
)
from strategist.devtools.gates import (
    BodyCtx,
    Gate,
    GateConsultQuestion,
    approval_body,
    attached_file,
    consult_body,
    detect_gate,
    user_body,
)
from strategist.devtools.models import TURN_SETTINGS_FILE, Chunk, TurnSettings
from strategist.devtools.turn_arc import TurnArc, read_arc
from strategist.domain.modes import ThreadMode
from strategist.jobs.app import procrastinate_app
from strategist.jobs.auth_context import attach_application, attach_wdk_auth
from strategist.jobs.job_context import TurnJobContext
from strategist.jobs.payloads import ChatTurnPayload
from strategist.persistence.repositories.usage_report import (
    TurnUsageRow,
    UsageReportRepository,
)
from strategist.persistence.repositories.user import UserRepository
from strategist.platform.config import get_settings
from strategist.platform.durable_worker import no_durable_worker
from strategist.platform.model_catalog import install_catalog_prices
from strategist.platform.pinned_model import pinned_model
from strategist.platform.stage_sites import (
    SITES_CONFIG_VARIABLE,
    named_or_qa_sites_file,
    use_sites_file,
)
from strategist.platform.tiers import KNOWN_ROLES
from strategist.platform.tool_sources import admitted_tool_sources
from strategist.services.conversations.begin import begin_conversation
from strategist.services.wdk_identity import require_registered_wdk_login
from strategist.transport.http.routers.chat import refuse_unreadable_attachments

DEV_USER_ID = UUID("00000000-0000-0000-0000-0000000000c1")
RUN_ROOT = Path(os.environ.get("PF_RUN_ROOT", "/data/pf-runs"))
_MAX_RESUMES = 8
EFFORTS = get_args(ReasoningEffort.__value__)
MODES = get_args(ThreadMode.__value__)


class MissingCredentialsError(RuntimeError):
    pass


class EnvToken(BaseModel):
    model_config = ConfigDict(frozen=True)

    variable: str
    token: SecretStr

    @classmethod
    def read(cls, variable: str) -> EnvToken:
        value = os.environ.get(variable, "").strip()
        if not value:
            msg = f"${variable} is empty; it must hold the WDK token for the run"
            raise MissingCredentialsError(msg)
        return cls(variable=variable, token=SecretStr(value))


async def registered_token(token: EnvToken) -> str:
    value = token.token.get_secret_value()
    async with attach_wdk_auth(value):
        try:
            await require_registered_wdk_login()
        except WDKLoginRequiredError as refused:
            msg = f"${token.variable} holds no registered VEuPathDB login"
            raise MissingCredentialsError(msg) from refused
    return value


def identity_line(token: EnvToken | None) -> str:
    if token is not None:
        return f"identity: WDK token from ${token.variable}"
    return "identity: password sign-in (--email, else $WDK_DEV_EMAIL)"


class RunArgs(BaseModel):
    prompt: str
    site: str
    mode: ThreadMode = "build"
    conversation_id: UUID
    run_dir: Path
    mock: bool = False
    approve: Literal["prompt", "auto", "deny"] = "prompt"
    capture_wdk: bool = False
    via_worker: bool = False
    quiet: bool = False
    email: str | None = None
    password: str | None = None
    wdk_token: EnvToken | None = None
    assistant: str | None = None
    phase_models: dict[str, str] = {}
    model_all: str | None = None
    effort: ReasoningEffort | None = None
    attachments: list[Path] = []
    row: str | None = None
    # The user every turn of the run is served as.
    user_id: UUID = DEV_USER_ID


class RespondArgs(RunArgs):
    """Arguments for the respond subcommand, which answers a pending gate. There is
    no new user message, so the prompt field stays empty."""

    prompt: str = ""
    accept: bool = False
    deny: bool = False
    reason: str | None = None
    answers: list[str] = Field(default_factory=list)


class LoginUnansweredError(RuntimeError):
    """The site's login did not answer, so the turn did not run."""

    def __init__(self, site: str, failure: httpx.TransportError) -> None:
        words = re.sub(r"(?<!^)(?=[A-Z])", " ", type(failure).__name__).lower()
        super().__init__(f"{site} login did not answer ({words})")


_SITES_HELP = (
    f"sites file the turn reads (else ${SITES_CONFIG_VARIABLE}, "
    "else deploy/sites/qa.yml)"
)


class SitesChoiceError(RuntimeError):
    pass


def chosen_sites_file(named: str | None, *, via_worker: bool) -> Path:
    ambient = os.environ.get(SITES_CONFIG_VARIABLE, "").strip()
    chosen = named_or_qa_sites_file(named or ambient)
    if via_worker and chosen != Path(ambient):
        served = ambient or "the client's bundled sites file"
        msg = (
            f"--via-worker runs the turn on the worker, which reads {served}. "
            f"Pass --sites with that file, or give the stack "
            f"{SITES_CONFIG_VARIABLE}={chosen}."
        )
        raise SitesChoiceError(msg)
    return chosen


# A site's login that does not answer once is tried a second time after this pause.
LOGIN_RETRY_SECONDS = 2.0


async def _login_twice(site: str, email: str, password: str) -> str | None:
    """The token of a login the site answers on the first or the second try."""
    try:
        return await password_login(site, email, password)
    except httpx.TransportError:
        await asyncio.sleep(LOGIN_RETRY_SECONDS)
    return await password_login(site, email, password)


async def _wdk_token(args: RunArgs) -> str:
    """Resolves a real WDK auth token. Credentials come from the command line or
    the environment. Missing or rejected credentials raise, and so does a login
    the site does not answer."""

    email = args.email or os.environ.get("WDK_DEV_EMAIL")
    password = args.password or os.environ.get("WDK_DEV_PASSWORD")
    if not email or not password:
        msg = (
            "Login required for real runs. Set WDK_DEV_EMAIL and WDK_DEV_PASSWORD "
            "in .env.dev (and run with --env-file .env.dev), or pass "
            "--email/--password. Use --mock to skip login."
        )
        raise MissingCredentialsError(msg)
    try:
        token = await _login_twice(args.site, email, password)
    except httpx.TransportError as exc:
        raise LoginUnansweredError(args.site, exc) from exc
    if not token:
        msg = f"WDK login failed for {email} on site {args.site!r} (bad credentials?)."
        raise MissingCredentialsError(msg)
    return token


async def login_wdk_token(site: str, wdk_token: EnvToken | None = None) -> str:
    """Resolve a registered WDK token from *wdk_token* or ``WDK_DEV_*`` env vars."""
    if wdk_token is not None:
        return await registered_token(wdk_token)
    email = os.environ.get("WDK_DEV_EMAIL")
    password = os.environ.get("WDK_DEV_PASSWORD")
    if not email or not password:
        msg = (
            "Login required for WDK runs. Set WDK_DEV_EMAIL and WDK_DEV_PASSWORD "
            "or pass --wdk-token-env."
        )
        raise MissingCredentialsError(msg)
    try:
        token = await _login_twice(site, email, password)
    except httpx.TransportError as exc:
        raise LoginUnansweredError(site, exc) from exc
    if not token:
        msg = f"WDK login failed for {email} on site {site!r} (bad credentials?)."
        raise MissingCredentialsError(msg)
    return token


async def _optional_wdk_token(args: RunArgs) -> str | None:
    """The WDK token for the run: the one its named variable holds, else a login.
    Only the LLM is mocked, so a mocked run still logs in when credentials are
    there; without them it runs unauthenticated and pushes nothing to WDK."""
    if args.wdk_token is not None:
        return await registered_token(args.wdk_token)
    if not args.mock:
        return await _wdk_token(args)
    if not (args.email or os.environ.get("WDK_DEV_EMAIL")):
        return None
    return await _wdk_token(args)


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="strategist.devtools.chat")
    sub = p.add_subparsers(dest="command", required=True)

    run = sub.add_parser(
        "run", help="execute one chat turn in-process, capturing artifacts"
    )
    run.add_argument("prompt")
    run.add_argument("--site", required=True)
    run.add_argument(
        "--sites",
        default=None,
        metavar="PATH",
        help=_SITES_HELP,
    )
    run.add_argument("--mode", choices=MODES, default="build")
    run.add_argument("--conversation-id", default=None)
    run.add_argument("--run-dir", default=None)
    run.add_argument("--mock", action="store_true")
    run.add_argument("--approve", choices=["prompt", "auto", "deny"], default="prompt")
    run.add_argument("--capture-wdk", action="store_true")
    run.add_argument(
        "--via-worker",
        action="store_true",
        help="run the turn through the real worker (durable tools execute); "
        "LLM capture happens in the worker, events are replayed from the DB",
    )
    run.add_argument("--quiet", action="store_true")
    run.add_argument(
        "--email", default=None, help="WDK login email (else $WDK_DEV_EMAIL)"
    )
    run.add_argument(
        "--password", default=None, help="WDK login password (else $WDK_DEV_PASSWORD)"
    )
    run.add_argument(
        "--assistant",
        default=None,
        help="assistant id for a NEW conversation (else the registry default)",
    )
    _add_run_identity(run)
    run.add_argument(
        "--effort",
        choices=EFFORTS,
        default=None,
        help="reasoning effort for every role (else each role's tier effort)",
    )
    run.add_argument(
        "--attach",
        action="append",
        default=[],
        metavar="PATH",
        help="attach a local file to the message, as the composer does",
    )
    run.add_argument(
        "--row",
        default=None,
        metavar="ID",
        help="click the thread's follow-up row ID; the prompt is the row's label "
        "(needs --conversation-id)",
    )

    resp = sub.add_parser(
        "respond",
        help="answer the conversation's pending gate (found via checkpoint)",
    )
    resp.add_argument("--site", required=True)
    resp.add_argument(
        "--sites",
        default=None,
        metavar="PATH",
        help=_SITES_HELP,
    )
    resp.add_argument("--conversation-id", required=True)
    resp.add_argument("--run-dir", required=True)
    resp.add_argument("--mode", choices=MODES, default="build")
    resp.add_argument("--mock", action="store_true")
    resp.add_argument("--approve", choices=["prompt", "auto", "deny"], default="prompt")
    resp.add_argument("--capture-wdk", action="store_true")
    resp.add_argument("--via-worker", action="store_true")
    resp.add_argument("--quiet", action="store_true")
    resp.add_argument("--email", default=None)
    resp.add_argument("--password", default=None)
    resp.add_argument("--assistant", default=None)
    _add_run_identity(resp)
    resp.add_argument("--effort", choices=EFFORTS, default=None)
    resp.add_argument("--accept", action="store_true", help="approve the pending gate")
    resp.add_argument("--deny", action="store_true", help="deny the pending gate")
    resp.add_argument("--reason", default=None, help="reason for --deny")
    resp.add_argument(
        "--answer",
        action="append",
        default=[],
        metavar="QID=VALUE",
        help="consult answer (comma-separate VALUE for multi-choice)",
    )

    roles = sub.add_parser(
        "roles",
        help="print the model each role resolves to and the run's WDK identity",
    )
    roles.add_argument("--model-all", required=True, metavar="ID")
    roles.add_argument("--wdk-token-env", default=None, metavar="NAME")

    ins = sub.add_parser("inspect", help="read a captured run directory")
    ins.add_argument("run_dir")
    ins.add_argument("--failures", action="store_true")
    ins.add_argument("--anomalies", action="store_true")
    ins.add_argument("--tree", action="store_true")
    ins.add_argument("--telemetry", action="store_true")
    ins.add_argument("--tool", default=None)
    ins.add_argument("--llm", nargs="?", const="__all__", default=None, metavar="ROLE")

    diff = sub.add_parser(
        "diff", help="diff two captured runs to find the divergence point"
    )
    diff.add_argument("run_dir_a")
    diff.add_argument("run_dir_b")
    return p


def _add_run_identity(parser: argparse.ArgumentParser) -> None:
    models = parser.add_mutually_exclusive_group()
    models.add_argument("--model", action="append", default=[], metavar="ROLE=ID")
    models.add_argument(
        "--model-all",
        default=None,
        metavar="ID",
        help="one catalog model for every role, the title generator, the note "
        "compactor and the injection judge included",
    )
    parser.add_argument(
        "--wdk-token-env",
        default=None,
        metavar="NAME",
        help="read the WDK token from this environment variable, with no sign-in",
    )


def _env_token(variable: str | None) -> EnvToken | None:
    return None if variable is None else EnvToken.read(variable)


def _phase_reasoning(effort: ReasoningEffort | None) -> dict[str, ReasoningEffort]:
    """Every role at one effort, as the settings panel sets a whole tier."""
    return {} if effort is None else dict.fromkeys(KNOWN_ROLES, effort)


def parse_run_args(argv: list[str]) -> RunArgs:
    parser = _build_parser()
    ns = parser.parse_args(["run", *argv])
    if ns.row is not None and ns.conversation_id is None:
        parser.error("--row needs --conversation-id, the thread that offered the row")
    conv = UUID(ns.conversation_id) if ns.conversation_id else uuid4()
    turn_dir_name = uuid4().hex if ns.run_dir is None else ""
    run_dir = Path(ns.run_dir) if ns.run_dir else RUN_ROOT / str(conv) / turn_dir_name
    phase_models = dict(item.split("=", 1) for item in ns.model)
    return RunArgs.model_validate(
        {
            "prompt": ns.prompt,
            "site": ns.site,
            "mode": ns.mode,
            "conversation_id": conv,
            "run_dir": run_dir,
            "mock": ns.mock,
            "approve": ns.approve,
            "capture_wdk": ns.capture_wdk,
            "via_worker": ns.via_worker,
            "quiet": ns.quiet,
            "email": ns.email,
            "password": ns.password,
            "wdk_token": _env_token(ns.wdk_token_env),
            "assistant": ns.assistant,
            "phase_models": phase_models,
            "model_all": ns.model_all,
            "effort": ns.effort,
            "attachments": ns.attach,
            "row": ns.row,
        }
    )


def parse_respond_args(argv: list[str]) -> RespondArgs:
    ns = _build_parser().parse_args(["respond", *argv])
    phase_models = dict(item.split("=", 1) for item in ns.model)
    return RespondArgs.model_validate(
        {
            "site": ns.site,
            "mode": ns.mode,
            "conversation_id": UUID(ns.conversation_id),
            "run_dir": Path(ns.run_dir),
            "mock": ns.mock,
            "approve": ns.approve,
            "capture_wdk": ns.capture_wdk,
            "via_worker": ns.via_worker,
            "quiet": ns.quiet,
            "email": ns.email,
            "password": ns.password,
            "wdk_token": _env_token(ns.wdk_token_env),
            "assistant": ns.assistant,
            "phase_models": phase_models,
            "model_all": ns.model_all,
            "effort": ns.effort,
            "accept": ns.accept,
            "deny": ns.deny,
            "reason": ns.reason,
            "answers": ns.answer,
        }
    )


def route_framework_logs_to_stderr() -> None:
    """Sends framework log output to stderr so stdout carries only the trace and the
    summary.

    ``format_exc_info`` flattens a traceback before the renderer reaches it, so a
    logged exception costs a string and not a rendered stack holding every local
    of the run. The configuration is process-wide, so only a command line calls it.
    """

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.format_exc_info,
            structlog.dev.ConsoleRenderer(colors=False),
        ],
        logger_factory=structlog.PrintLoggerFactory(file=sys.stderr),
    )


_VIA_WORKER_TIMEOUT_S = 1200
_VIA_WORKER_POLL_S = 3.0


def _body_ctx(args: RunArgs) -> BodyCtx:
    return BodyCtx(
        conversation_id=args.conversation_id,
        site_id=args.site,
        mode=args.mode,
        phase_models={**args.phase_models, **run_models.pinned_phase_models()},
        phase_reasoning=_phase_reasoning(args.effort),
    )


def run_body(args: RunArgs, *, message_id: UUID) -> ChatRequestBody:
    return user_body(
        _body_ctx(args),
        message_id=message_id,
        text=args.prompt,
        files=[attached_file(path) for path in args.attachments],
        row_id=args.row,
    )


def write_turn_settings(args: RunArgs, *, assistant_id: str) -> None:
    """Record the assistant, the models and the efforts the run asked for.

    An empty map means each role runs at its tier's default.
    """
    ctx = _body_ctx(args)
    settings = TurnSettings(
        assistant_id=assistant_id,
        phase_models=ctx.phase_models,
        phase_reasoning=ctx.phase_reasoning,
    )
    args.run_dir.mkdir(parents=True, exist_ok=True)
    (args.run_dir / TURN_SETTINGS_FILE).write_text(
        settings.model_dump_json(by_alias=True, indent=2)
    )


def _current_gate(capture: RunCapture) -> Gate:
    return detect_gate(
        pending_approval=capture.pending_approval,
        tool_args=capture.tool_args_by_call,
        durable_tasks=capture.durable_tasks,
    )


async def resolve_run_assistant(
    conversation_id: UUID,
    requested_id: str | None = None,
) -> AssistantSpec:
    """The thread's assistant, the requested one when the thread is new, or the
    default. A request naming another assistant than the thread's is refused."""
    return await resolve_turn_assistant(
        registry=get_assistant_registry(),
        conversation_id=conversation_id,
        requested_id=requested_id,
    )


async def _gate_from_checkpoint(
    conversation_id: UUID,
    settings_url: str,
    requested_id: str | None = None,
) -> Gate:
    """Derives the pending gate from the conversation checkpoint, which is the single
    source of truth for what the turn waits on."""
    registry = get_assistant_registry()
    spec = await resolve_run_assistant(conversation_id, requested_id)
    async with lifespan_checkpointer(
        settings_url,
        checkpoint_types=registry.checkpoint_types(),
    ) as saver:
        graph = spec.build_graph(saver)
        config: RunnableConfig = {"configurable": {"thread_id": str(conversation_id)}}
        snapshot = await graph.aget_state(config)
    values = snapshot.values or {}
    raw_durable = values.get("pending_durable_call")
    if raw_durable:
        parked = PendingDurableCall.model_validate(raw_durable)
        return detect_gate(
            pending_approval=None,
            tool_args={},
            durable_tasks=[
                (str(call.task_id), call.durable_tool_name)
                for call in parked.durable_calls
            ],
        )
    raw_pending = values.get("pending_approval")
    if not raw_pending:
        return Gate(kind="none", message="turn complete")
    pending = PendingApproval.model_validate(raw_pending)
    return detect_gate(
        pending_approval=(pending.tool_name, pending.tool_call_id),
        tool_args={pending.tool_call_id: dict(pending.tool_args)},
        durable_tasks=[],
    )


def _write_gate(run_dir: Path, gate: Gate) -> None:
    (run_dir / "gate.json").write_text(gate.model_dump_json(indent=2, by_alias=True))


def _auto_answer(q: GateConsultQuestion) -> UserQuestionAnswer:
    chosen = [o.label for o in q.options if o.recommended]
    if not chosen and q.options:
        chosen = [q.options[0].label]
    return UserQuestionAnswer(
        question_id=q.id,
        prompt=q.prompt,
        chosen_labels=chosen,
        note="" if chosen else "proceed with defaults",
    )


def _auto_respond(
    args: RunArgs, gate: Gate, message_id: UUID
) -> ChatRequestBody | None:
    """Builds the automatic reply to a gate. None stops at the gate so the operator
    answers it."""
    if gate.kind in {"none", "durable"} or args.approve not in {"auto", "deny"}:
        return None
    if gate.kind == "consult":
        if args.approve == "deny" or gate.tool_call_id is None:
            return None
        return consult_body(
            _body_ctx(args),
            message_id=message_id,
            tool_call_id=gate.tool_call_id,
            answers=[_auto_answer(q) for q in gate.consult_questions],
        )
    if (
        gate.kind == "approval"
        and gate.tool is not None
        and gate.tool_call_id is not None
    ):
        approved = args.approve == "auto"
        return approval_body(
            _body_ctx(args),
            message_id=message_id,
            tool=gate.tool,
            tool_call_id=gate.tool_call_id,
            approved=approved,
            reason=None if approved else "auto-deny",
        )
    return None


async def _exec_one(
    args: RunArgs,
    capture: RunCapture,
    body: ChatRequestBody,
    *,
    settings_url: str,
    wdk_token: str | None,
) -> None:
    """Runs one body until it completes or reaches a gate, in process or in the worker."""
    if args.via_worker:
        await _exec_via_worker(args, capture, body, wdk_token=wdk_token)
        return
    async with AsyncExitStack() as stack:
        if args.capture_wdk:
            await stack.enter_async_context(capture_wdk(capture.run_dir))
        stack.enter_context(capture_llm(capture.run_dir))
        await stack.enter_async_context(attach_wdk_auth(wdk_token))
        await stack.enter_async_context(attach_user_id(args.user_id))
        # This process consumes no job, so a durable call is declined in
        # writing and the turn reaches its artifacts.
        stack.enter_context(no_durable_worker())
        # A strategy write defers the gene-set refresh onto the queue a worker reads.
        await stack.enter_async_context(procrastinate_app.open_async())
        # The debugger drives the turn itself, so it admits what the worker does.
        install_admitted_sources(admitted_tool_sources())
        install_catalog_prices()
        install_durable_job_context(TurnJobContext())
        registry = get_assistant_registry()
        spec = await resolve_run_assistant(body.conversation_id, args.assistant)
        saver = await stack.enter_async_context(
            lifespan_checkpointer(
                settings_url,
                checkpoint_types=registry.checkpoint_types(),
            ),
        )
        store = await stack.enter_async_context(lifespan_memory_store(settings_url))
        graph = spec.build_graph(saver)
        await run_turn(
            request=TurnRequest(body=body, user_id=args.user_id),
            spec=spec,
            compiled_graph=graph,
            memory_store=store,
            writer=await stack.enter_async_context(LoggedCapture(capture)),
        )


async def _defer_chat_turn(payload: ChatTurnPayload) -> None:
    """Defer one turn under the conversation's lock, as the API route does."""
    async with procrastinate_app.open_async():
        await defer_chat_turn(
            conversation_id=payload.body.conversation_id,
            payload=payload.model_dump(mode="json", by_alias=True),
        )


async def worker_payload(
    args: RunArgs,
    body: ChatRequestBody,
    *,
    turn_id: UUID,
    wdk_token: str | None,
) -> ChatTurnPayload:
    """The job the worker runs. It names the assistant the thread is served by."""
    spec = await resolve_run_assistant(args.conversation_id, args.assistant)
    return ChatTurnPayload(
        body=body,
        user_id=args.user_id,
        turn_id=turn_id,
        veupathdb_auth_token=wdk_token,
        capture_dir=str(worker_llm_dir(turn_id)),
        assistant_id=spec.assistant_id,
        pinned_model=pinned_model(),
    )


async def _exec_via_worker(
    args: RunArgs, capture: RunCapture, body: ChatRequestBody, *, wdk_token: str | None
) -> None:
    """Defers a real chat turn job to the worker and follows the thread's log until
    the turn ends, through every completion turn a parked durable task opens."""
    before = await latest_turn_boundary(args.conversation_id)
    payload = await worker_payload(
        args, body, turn_id=capture.turn_id, wdk_token=wdk_token
    )
    await _defer_chat_turn(payload)
    _say(args, "deferred to worker; waiting...")

    repo = BackgroundTaskRepository(session_factory=async_session_factory)
    deadline = time.monotonic() + _VIA_WORKER_TIMEOUT_S
    seen: set[str] = set()
    cursor = before
    chunks: list[dict[str, Any]] = []
    arc = TurnArc()
    while arc.state != "ended" and time.monotonic() < deadline:
        await asyncio.sleep(_VIA_WORKER_POLL_S)
        cursor, fresh = await fetch_chunks_after(args.conversation_id, cursor)
        chunks += fresh
        arc = read_arc(Chunk.model_validate(chunk) for chunk in chunks)
        active = await repo.list_active_for_conversation(
            conversation_id=args.conversation_id
        )
        lines = [f"  task {task.tool_name} [{task.status}]" for task in active]
        if arc.state == "parked":
            lines.append(f"turn parked on {', '.join(arc.parked_on)}")
        for line in lines:
            if line not in seen:
                seen.add(line)
                _say(args, line)
    if arc.state != "ended":
        _say(args, f"timed out after {_VIA_WORKER_TIMEOUT_S}s; the turn is {arc.state}")
    for chunk in chunks:
        await capture.write(chunk)
    if not collect_worker_llm(local_run_root(), capture.turn_id, args.run_dir):
        print(
            f"the worker's model requests did not reach {local_run_root()}; "
            "tools/*.json holds no output for a sub-agent's calls",
            file=sys.stderr,
        )


def _say(args: RunArgs, line: str) -> None:
    if not args.quiet:
        print(line)


async def _drive_conversation(
    args: RunArgs,
    capture: RunCapture,
    body: ChatRequestBody,
    *,
    settings_url: str,
    wdk_token: str | None,
) -> Gate:
    """Runs the body, then answers gates automatically until a gate needs the operator
    or the turn completes. Returns the final pending gate."""
    for _ in range(_MAX_RESUMES):
        capture.turn_id = uuid4()
        await _exec_one(
            args, capture, body, settings_url=settings_url, wdk_token=wdk_token
        )
        gate = _current_gate(capture)
        next_body = _auto_respond(args, gate, uuid4())
        if next_body is None:
            return gate
        body = next_body
    return _current_gate(capture)


async def drive_run(args: RunArgs) -> tuple[RunCapture, Gate]:
    """Run one prompt to completion or to a gate, and return the capture.

    The eval runner reads the capture; the command line prints it.
    """
    with run_models.pinned_run(args.model_all):
        return await _run_the_turn(args)


async def _attach_db_telemetry(capture: RunCapture) -> None:
    async with async_session_factory() as session:
        rows = await UsageReportRepository(session).turns()
    matching = [row for row in rows if row.conversation_id == capture.conversation_id]
    if not matching:
        return
    row: TurnUsageRow = matching[-1]
    capture.attach_telemetry(
        TurnTelemetry(
            input_uncached_tokens=row.input_uncached_tokens,
            cache_read_tokens=row.cache_read_tokens,
            cache_write_tokens=row.cache_write_tokens,
            output_visible_tokens=row.output_visible_tokens,
            output_reasoning_tokens=row.output_reasoning_tokens,
            embedding_tokens=row.embedding_tokens,
            requests=row.requests,
            tool_calls=row.tool_calls,
            tool_retries=row.tool_retries,
            offered_tools_count=row.offered_tools_count,
            offered_tools_chars=row.offered_tools_chars,
            model_id=row.model_id,
            reasoning_effort=row.reasoning_effort,
            paid_by=row.paid_by,
            wall_seconds=row.wall_seconds,
            top_tool_payload_chars=row.top_tool_payload_chars,
        )
    )


async def _run_the_turn(args: RunArgs) -> tuple[RunCapture, Gate]:
    async with attach_application():
        if args.mock:
            os.environ["STRATEGIST_CHAT_PROVIDER"] = "mock"
            os.environ["API_ENV"] = "test"
            get_settings.cache_clear()
        settings = get_settings()

        wdk_token = await _optional_wdk_token(args)
        if not args.quiet and args.wdk_token is not None:
            print(identity_line(args.wdk_token))
        elif not args.quiet and wdk_token is not None:
            print(f"logged in as {args.email or os.environ.get('WDK_DEV_EMAIL')}")

        spec = await resolve_run_assistant(args.conversation_id, args.assistant)
        async with async_session_factory() as session:
            await UserRepository(session).get_or_create(args.user_id)
            await begin_conversation(
                session=session,
                conversation_id=args.conversation_id,
                user_id=args.user_id,
                site_id=args.site,
                assistant_id=spec.assistant_id,
            )
            await session.commit()

        capture = RunCapture(
            conversation_id=args.conversation_id,
            turn_id=uuid4(),
            run_dir=args.run_dir,
            quiet=args.quiet,
        )
        reset_run_dir(args.run_dir)
        write_turn_settings(args, assistant_id=spec.assistant_id)
        if not args.quiet:
            print(f"conversation={args.conversation_id}")
            print(f"run-dir={args.run_dir}")
            print(f"effort={args.effort or 'tier default'}")

        body = run_body(args, message_id=capture.turn_id)
        refuse_unreadable_attachments(body, spec.assistant_id)
        with capture_tracebacks(args.run_dir):
            gate = await _drive_conversation(
                args,
                capture,
                body,
                settings_url=settings.database_url,
                wdk_token=wdk_token,
            )

        await _attach_db_telemetry(capture)
        capture.flush()
        _write_gate(args.run_dir, gate)
        return capture, gate


async def run_once(args: RunArgs) -> int:
    capture, gate = await drive_run(args)
    _report(capture, gate)
    return 1 if capture.has_error else 0


class GateResponseError(RuntimeError):
    pass


def _parse_answer(raw: str, gate: Gate) -> UserQuestionAnswer:
    qid, _, value = raw.partition("=")
    question = next((q for q in gate.consult_questions if q.id == qid), None)
    prompt = question.prompt if question is not None else ""
    if question is not None and question.kind == "free_text":
        return UserQuestionAnswer(
            question_id=qid, prompt=prompt, chosen_labels=[], note=value
        )
    labels = [v.strip() for v in value.split(",") if v.strip()]
    return UserQuestionAnswer(question_id=qid, prompt=prompt, chosen_labels=labels)


def _build_respond_body(args: RespondArgs, gate: Gate) -> ChatRequestBody:
    mid = uuid4()
    if gate.kind == "none" or gate.tool_call_id is None:
        msg = "no pending gate to respond to"
        raise GateResponseError(msg)
    if args.answers:
        return consult_body(
            _body_ctx(args),
            message_id=mid,
            tool_call_id=gate.tool_call_id,
            answers=[_parse_answer(a, gate) for a in args.answers],
        )
    if args.deny or args.accept:
        if gate.tool is None:
            msg = "gate has no approvable tool"
            raise GateResponseError(msg)
        return approval_body(
            _body_ctx(args),
            message_id=mid,
            tool=gate.tool,
            tool_call_id=gate.tool_call_id,
            approved=args.accept and not args.deny,
            reason=args.reason if args.deny else None,
        )
    msg = "nothing to respond - pass --accept / --deny / --answer"
    raise GateResponseError(msg)


async def drive_respond(args: RespondArgs) -> tuple[RunCapture, Gate] | None:
    """Answer the pending gate and run on to completion or to the next gate.

    None when no gate is pending. The eval runner reads the capture; the command
    line prints it.
    """
    with run_models.pinned_run(args.model_all):
        return await _answer_the_gate(args)


async def _answer_the_gate(args: RespondArgs) -> tuple[RunCapture, Gate] | None:
    async with attach_application():
        if args.mock:
            os.environ["STRATEGIST_CHAT_PROVIDER"] = "mock"
            os.environ["API_ENV"] = "test"
            get_settings.cache_clear()
        settings = get_settings()
        wdk_token = await _optional_wdk_token(args)

        spec = await resolve_run_assistant(args.conversation_id, args.assistant)
        async with async_session_factory() as session:
            await UserRepository(session).get_or_create(args.user_id)
            await begin_conversation(
                session=session,
                conversation_id=args.conversation_id,
                user_id=args.user_id,
                site_id=args.site,
                assistant_id=spec.assistant_id,
            )
            await session.commit()

        capture = RunCapture(
            conversation_id=args.conversation_id,
            turn_id=uuid4(),
            run_dir=args.run_dir,
            quiet=args.quiet,
        )
        capture.replay(args.run_dir)
        write_turn_settings(args, assistant_id=spec.assistant_id)
        gate = await _gate_from_checkpoint(
            args.conversation_id,
            settings.database_url,
            args.assistant,
        )
        if gate.kind == "none":
            gate = _current_gate(capture)
        if gate.kind == "none":
            return None
        body = _build_respond_body(args, gate)

        with capture_tracebacks(args.run_dir):
            final_gate = await _drive_conversation(
                args,
                capture,
                body,
                settings_url=settings.database_url,
                wdk_token=wdk_token,
            )

        await _attach_db_telemetry(capture)
        capture.flush()
        _write_gate(args.run_dir, final_gate)
        return capture, final_gate


async def run_respond(args: RespondArgs) -> int:
    answered = await drive_respond(args)
    if answered is None:
        print("no pending gate to respond to (turn already complete)")
        return 0
    capture, final_gate = answered
    _report(capture, final_gate)
    return 1 if capture.has_error else 0


def _report(capture: RunCapture, gate: Gate) -> None:
    summary = capture.summary()
    anomalies = capture.anomalies()
    print(
        f"─── summary ───  status={summary.status}  tokens={summary.tokens}  "
        f"cost=${summary.cost_usd:.3f}  toolcalls={summary.tool_calls}  "
        f"failures={summary.failures}  loop={str(summary.loop_detected).lower()}  "
        f"anomalies={len(anomalies)}"
    )
    for anomaly in anomalies:
        print(f"  ⚑ [{anomaly.severity}] {anomaly.kind}: {anomaly.message}")
    print(f"─── gate ───  {gate.kind}: {gate.message}")
    if gate.kind == "consult":
        for q in gate.consult_questions:
            opts = " | ".join(
                f"{o.label}{'*' if o.recommended else ''}" for o in q.options
            )
            print(f"  ? [{q.id}] {q.prompt}  ({opts})")
    print(f"run-dir={summary.run_dir}")


def _run_inspect(ns: argparse.Namespace) -> int:
    run_dir = Path(ns.run_dir)
    if ns.llm is not None:
        role = None if ns.llm == "__all__" else ns.llm
        print(inspector.render_llm(run_dir, role))
    elif ns.tool:
        print(inspector.render_tool(run_dir, ns.tool))
    elif ns.anomalies:
        print(inspector.render_anomalies(run_dir))
    elif ns.tree:
        print(inspector.render_tree(run_dir))
    elif ns.telemetry:
        print(inspector.render_telemetry(run_dir))
    else:
        print(inspector.render_failures(run_dir))
    return 0


def _run_roles(ns: argparse.Namespace) -> int:
    try:
        token = _env_token(ns.wdk_token_env)
        with run_models.pin_every_role(ns.model_all):
            roles = run_models.resolved_roles()
    except (MissingCredentialsError, run_models.RunModelError) as exc:
        print(exc, file=sys.stderr)
        return 2
    for line in [*run_models.role_lines(roles), identity_line(token)]:
        print(line)
    off = run_models.roles_off(ns.model_all, roles)
    if off:
        print(off, file=sys.stderr)
        return 1
    return 0


def _drive_command(command: str, argv: list[str]) -> int:
    try:
        if command == "run":
            return asyncio.run(run_once(parse_run_args(argv)))
        return asyncio.run(run_respond(parse_respond_args(argv)))
    except (
        MissingCredentialsError,
        LoginUnansweredError,
        GateResponseError,
        run_models.RunModelError,
    ) as exc:
        print(f"✖ {exc}", file=sys.stderr)
        return 2


def main() -> None:
    route_framework_logs_to_stderr()
    argv = sys.argv[1:]
    command = argv[0] if argv else ""
    if command in {"run", "respond"}:
        ns = _build_parser().parse_args(argv)
        try:
            use_sites_file(str(chosen_sites_file(ns.sites, via_worker=ns.via_worker)))
        except SitesChoiceError as exc:
            print(f"✖ {exc}", file=sys.stderr)
            sys.exit(2)
        sys.exit(_drive_command(command, argv[1:]))
    ns = _build_parser().parse_args(argv)
    if ns.command == "roles":
        sys.exit(_run_roles(ns))
    if ns.command == "inspect":
        sys.exit(_run_inspect(ns))
    if ns.command == "diff":
        print(inspector.render_diff(Path(ns.run_dir_a), Path(ns.run_dir_b)))
        sys.exit(0)


if __name__ == "__main__":
    main()
