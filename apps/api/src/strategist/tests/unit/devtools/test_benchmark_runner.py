"""Unit tests for dev-site benchmark wiring in store and eval_runner."""

from __future__ import annotations

import datetime
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from pydantic_evals import Dataset
from veupathdb.domain.strategy import StrategyAst, StrategyStepNode

from strategist.devtools import eval_runner
from strategist.devtools.capture import RunCapture
from strategist.devtools.eval_runner import (
    CorpusRun,
    read_case_gene_ids,
    run_benchmark_case,
    run_corpus,
    run_multi_seed,
)
from strategist.devtools.gates import Gate
from strategist.evals.case import (
    CaseProvenance,
    EvalCase,
    ExpectedOutcome,
    GatePlan,
)
from strategist.evals.geneset import GoldGeneSet
from strategist.evals.gold_cache import GoldCache, GoldCacheEntry
from strategist.evals.scoring import ObservedOutcome
from strategist.evals.store import attachment_paths, write_case
from strategist.evals.summary import EvalRunSummary
from strategist.persistence.models import ConversationStrategyView


def _sample_case(
    name: str = "bench-case",
    *,
    site_id: str = "plasmodb",
    builds_strategy: bool | None = True,
    jaccard_threshold: float = 0.9,
) -> EvalCase:
    return EvalCase(
        name=name,
        turns=["find genes with signal peptides"],
        site_id=site_id,
        assistant_id="strategist",
        rationale="benchmark case",
        expected=ExpectedOutcome(
            builds_strategy=builds_strategy,
            jaccard_threshold=jaccard_threshold,
        ),
        gates=GatePlan(policy="leave"),
        provenance=CaseProvenance(
            site=site_id,
            assistant="strategist",
            origin="cataloged-failure",
            reference="bench.md",
            added_at="2026-12-09",
        ),
    )


def test_attachment_paths_uses_custom_corpus_directory(tmp_path: Path) -> None:
    case = _sample_case().model_copy(update={"attachments": {0: ["genes.tsv"]}})
    paths = attachment_paths(case, 0, directory=tmp_path)
    assert paths == [tmp_path / "files" / "genes.tsv"]


async def test_run_corpus_do_nothing_baseline_runs_offline(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    corpus_dir = tmp_path / "corpus"
    write_case(_sample_case("builds-one", builds_strategy=True), directory=corpus_dir)
    write_case(_sample_case("no-build", builds_strategy=False), directory=corpus_dir)

    async def _fail_if_called(*args: object, **kwargs: object) -> object:
        del args, kwargs
        pytest.fail("offline do-nothing baseline must not touch WDK")

    monkeypatch.setattr(eval_runner, "registered_token", _fail_if_called)
    monkeypatch.setattr(eval_runner, "site_build", _fail_if_called)
    monkeypatch.setattr(eval_runner, "read_taxonomies", _fail_if_called)

    summary = await run_corpus(
        run_root=tmp_path / "runs",
        run=CorpusRun(
            corpus_dir=corpus_dir, baseline="do-nothing", aggregate_only=True
        ),
    )

    by_name = {c.name: c for c in summary.cases}
    assert by_name["builds-one"].verdict == "fail"
    assert by_name["no-build"].verdict == "pass"


async def test_run_corpus_grades_gold_cache_jaccard_and_respects_concurrency(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    corpus_dir = tmp_path / "corpus"
    write_case(_sample_case("good-case", jaccard_threshold=0.8), directory=corpus_dir)
    write_case(_sample_case("bad-case", jaccard_threshold=0.8), directory=corpus_dir)

    gold_dir = tmp_path / "golds"
    cache = GoldCache(gold_dir)
    for name in ("good-case", "bad-case"):
        cache.save(
            GoldCacheEntry(
                case_name=name,
                site_id="plasmodb",
                host="muharram.plasmodb.org",
                build="71",
                measured_on=datetime.date(2026, 12, 9),
                readings=[
                    GoldGeneSet(
                        case_name=name,
                        reading_index=0,
                        site_id="plasmodb",
                        host="muharram.plasmodb.org",
                        build="71",
                        measured_on=datetime.date(2026, 12, 9),
                        record_type="gene",
                        gene_ids=["G1", "G2", "G3"],
                    )
                ],
            )
        )

    async def _fake_build(site_id: str) -> str:
        del site_id
        return "71"

    async def _fake_taxonomies(cases: list[EvalCase]) -> dict[str, object]:
        del cases
        return {}

    async def _fake_one(
        case: EvalCase,
        *,
        run_root: Path,
        run: CorpusRun,
    ) -> ObservedOutcome:
        del run_root
        assert run.gold_cache_dir == gold_dir
        assert run.sweep_wdk is True
        assert run.corpus_dir == corpus_dir
        genes = ["G1", "G2", "G3"] if case.name == "good-case" else ["G9"]
        return ObservedOutcome(
            built_strategy=True,
            root_count=len(genes),
            gene_ids=genes,
            reply_text=f"Found {len(genes)} genes.",
        )

    seen_concurrency: list[int | None] = []
    real_dataset_eval = Dataset.evaluate

    async def _capture_eval(
        self: Dataset[EvalCase, ObservedOutcome, None],
        task: Callable[[EvalCase], Awaitable[ObservedOutcome]],
        *,
        max_concurrency: int | None = None,
        progress: bool = True,
    ) -> object:
        seen_concurrency.append(max_concurrency)
        return await real_dataset_eval(
            self,
            task,
            max_concurrency=max_concurrency,
            progress=progress,
        )

    monkeypatch.setattr(eval_runner, "site_build", _fake_build)
    monkeypatch.setattr(eval_runner, "read_taxonomies", _fake_taxonomies)
    monkeypatch.setattr(eval_runner, "run_benchmark_case", _fake_one)
    monkeypatch.setattr(Dataset, "evaluate", _capture_eval)

    summary = await run_corpus(
        run_root=tmp_path / "runs",
        run=CorpusRun(
            corpus_dir=corpus_dir,
            gold_cache_dir=gold_dir,
            concurrency=3,
            sweep_wdk=True,
            aggregate_only=True,
        ),
    )

    assert seen_concurrency == [3]
    by_name = {c.name: c for c in summary.cases}
    assert by_name["good-case"].verdict == "pass"
    assert by_name["good-case"].gene_set is not None
    assert by_name["good-case"].gene_set.jaccard == pytest.approx(1.0)
    assert by_name["bad-case"].verdict == "fail"
    assert by_name["bad-case"].gene_set is not None
    assert by_name["bad-case"].gene_set.jaccard == pytest.approx(0.0)


class _BoomError(RuntimeError):
    pass


def _stub_sweep_deps(
    monkeypatch: pytest.MonkeyPatch,
    events: list[tuple[str, object]],
    *,
    tmp_path: Path,
    fail_observe: bool = False,
) -> None:
    async def _fake_drive_run(args: object) -> tuple[RunCapture, Gate]:
        del args
        capture = RunCapture(
            conversation_id=uuid4(),
            turn_id=uuid4(),
            run_dir=tmp_path / "cap",
            quiet=True,
        )
        return capture, Gate(kind="none")

    async def _fake_observe(
        threads: eval_runner.CaseThreads,
        turns: eval_runner.TurnsShown,
        *,
        step_ids_unchanged: bool | None = None,
        ends_on: object = None,
        refused_tools: list[str],
    ) -> ObservedOutcome:
        del turns, step_ids_unchanged, ends_on, refused_tools
        if fail_observe:
            raise _BoomError
        events.append(("observe", threads.conversation_ids))
        return ObservedOutcome(built_strategy=True, reply_text="Done")

    async def _fake_persisted_ids(conversation_id: UUID) -> set[int]:
        del conversation_id
        return {9001}

    async def _fake_read_genes(
        site_id: str,
        conversation_id: UUID,
        *,
        wdk_token: object,
    ) -> list[str]:
        del conversation_id, wdk_token
        events.append(("read_genes", site_id))
        return ["PF3D7_01", "PF3D7_02"]

    async def _fake_sweep(
        site_id: str,
        cids: list[UUID],
        *,
        wdk_token: str | None,
    ) -> int:
        events.append(("sweep", (site_id, len(cids), wdk_token)))
        return 1

    async def _fake_opt_token(site_id: str, wdk_token: object) -> str:
        del site_id, wdk_token
        return "tok-1"

    async def _fake_forget(user_id: UUID) -> None:
        events.append(("forget", user_id))

    monkeypatch.setattr(eval_runner, "drive_run", _fake_drive_run)
    monkeypatch.setattr(eval_runner, "observe", _fake_observe)
    monkeypatch.setattr(eval_runner, "persisted_wdk_step_ids", _fake_persisted_ids)
    monkeypatch.setattr(eval_runner, "read_case_gene_ids", _fake_read_genes)
    monkeypatch.setattr(eval_runner, "sweep_case_strategies", _fake_sweep)
    monkeypatch.setattr(eval_runner, "optional_wdk_token", _fake_opt_token)
    monkeypatch.setattr(eval_runner, "forget_user", _fake_forget)


async def test_run_benchmark_case_reads_genes_before_sweep(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    events: list[tuple[str, object]] = []
    _stub_sweep_deps(monkeypatch, events, tmp_path=tmp_path, fail_observe=False)
    outcome = await run_benchmark_case(
        _sample_case("sweep-case"),
        run_root=tmp_path,
        run=CorpusRun(gold_cache_dir=tmp_path / "golds", sweep_wdk=True),
    )
    assert outcome.gene_ids == ["PF3D7_01", "PF3D7_02"]
    assert [name for name, _ in events] == ["observe", "read_genes", "sweep", "forget"]


async def test_run_benchmark_case_sweeps_on_error(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    events: list[tuple[str, object]] = []
    _stub_sweep_deps(monkeypatch, events, tmp_path=tmp_path, fail_observe=True)
    with pytest.raises(_BoomError):
        await run_benchmark_case(
            _sample_case("sweep-case"),
            run_root=tmp_path,
            run=CorpusRun(sweep_wdk=True),
        )
    assert [name for name, _ in events] == ["sweep", "forget"]


async def test_read_case_gene_ids_uses_root_wdk_step_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ast = StrategyAst(
        record_type="gene",
        root=StrategyStepNode(id="root-step", search_name="GenesWithSignalPeptide"),
        wdk_step_ids={"root-step": 4242},
    )

    async def _persisted(cid: UUID) -> ConversationStrategyView:
        del cid
        return ConversationStrategyView(
            wdk_strategy_id=99,
            strategy_ast=ast.model_dump(by_alias=True),
        )

    @asynccontextmanager
    async def _noop(*args: object, **kwargs: object) -> AsyncIterator[None]:
        del args, kwargs
        yield

    seen_step_ids: list[int] = []

    async def _fake_fetch(api: object, step_id: int) -> list[str]:
        del api
        seen_step_ids.append(step_id)
        return ["PF3D7_1001", "PF3D7_1002"]

    async def _fake_token(site_id: str, wdk_token: object) -> str:
        del site_id, wdk_token
        return "tok"

    monkeypatch.setattr(eval_runner, "persisted_strategy", _persisted)
    monkeypatch.setattr(eval_runner, "attach_application", _noop)
    monkeypatch.setattr(eval_runner, "attach_wdk_auth", _noop)
    monkeypatch.setattr(eval_runner, "get_strategy_api", lambda site_id: object())
    monkeypatch.setattr(eval_runner, "fetch_all_gene_ids", _fake_fetch)
    monkeypatch.setattr(eval_runner, "optional_wdk_token", _fake_token)

    genes = await read_case_gene_ids("plasmodb", uuid4(), wdk_token=None)
    assert seen_step_ids == [4242]
    assert genes == ["PF3D7_1001", "PF3D7_1002"]


async def test_run_multi_seed_isolates_seed_directories(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    roots: list[Path] = []

    async def _fake_run_corpus(*, run_root: Path, run: CorpusRun) -> EvalRunSummary:
        del run
        roots.append(run_root)
        return EvalRunSummary(
            harness="pydantic-evals",
            provider="mock",
            assistant_id="strategist",
            ran_at="2026-12-09T00:00:00+00:00",
            cases=[],
        )

    monkeypatch.setattr(eval_runner, "run_corpus", _fake_run_corpus)
    summaries = await run_multi_seed(run_root=tmp_path, run=CorpusRun(seeds=2))

    assert len(summaries) == 2
    assert roots == [tmp_path / "seed-1", tmp_path / "seed-2"]
