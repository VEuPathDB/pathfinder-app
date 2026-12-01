"""A commit reads the thread's name and sends it, or the request's for none."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import pytest
from assistant_core.platform.db import async_session_factory
from veupathdb.domain.strategy import StepKind, StrategyStep

from strategist.domain.strategy.operations import ReplaceStrategyOp
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.persistence.models import ConversationStrategyView
from strategist.services.strategies import (
    _tree_write,
    commit,
    commit_tree,
    naming,
    persist,
)
from strategist.services.strategies.commit import apply_and_commit
from strategist.services.strategies.context import StrategyMutationContext
from strategist.services.strategies.naming import (
    name_wdk_carries,
    rename_strategy_everywhere,
)
from strategist.services.strategies.sync_state import WDKSyncState
from strategist.tests.unit.ai.tools._strategy_edit_stubs import (
    StubAPI,
    install_stub_api,
    leaf,
)
from strategist.tests.unit.services.strategies._thread_names import (
    Sets,
    Threads,
    thread_row,
)

_REQUEST = "find kinases\n in P. falciparum"
_PROVISIONAL = "find kinases in P. falciparum"
_PLACEHOLDERS = ("New Conversation", "New Conversation (1)")


@pytest.fixture(autouse=True)
def sets(monkeypatch: pytest.MonkeyPatch) -> Sets:
    held = Sets()
    monkeypatch.setattr(naming, "GeneSetService", lambda _store: held)
    monkeypatch.setattr(naming, "get_gene_set_store", lambda: None)
    return held


def _write_through(monkeypatch: pytest.MonkeyPatch, threads: Threads) -> StubAPI:
    api = install_stub_api(monkeypatch)

    @asynccontextmanager
    async def _scope(*_args: Any) -> AsyncIterator[None]:
        yield None

    for module in (naming, persist):
        monkeypatch.setattr(module, "strategy_write_scope", _scope)
        monkeypatch.setattr(module, "ConversationRepository", lambda _s: threads)
    monkeypatch.setattr(naming, "strategy_write_lock", _scope)
    monkeypatch.setattr(naming, "get_strategy_api", lambda _site: api)
    monkeypatch.setattr(commit_tree, "put_the_tree", _tree_write.put_the_tree)
    monkeypatch.setattr(
        commit,
        "persist_strategy_ast_to_conversation",
        persist.persist_strategy_ast_to_conversation,
    )
    return api


def _session(threads: Threads, graph_name: str) -> StrategySession:
    session = StrategySession(site_id="plasmodb")
    session.graph = StrategyGraph(
        graph_id=str(threads.conversation.id), name=graph_name, site_id="plasmodb"
    )
    session.graph.record_type = "transcript"
    session.sync_state = WDKSyncState()
    return session


def _deps(threads: Threads, session: StrategySession) -> StrategyMutationContext:
    return StrategyMutationContext(
        site_id="plasmodb",
        strategy_session=session,
        conversation_id=threads.conversation.id,
        user_prompt=_REQUEST,
    )


def _sent_names(api: StubAPI) -> list[object]:
    return [
        call.kwargs["name"]
        for call in api.calls
        if call.name in {"create_strategy", "update_strategy"}
    ]


async def test_an_unnamed_thread_sends_the_request_over_the_graphs_copy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    threads = thread_row(name="", ast_name="New Conversation")
    threads.strategy = ConversationStrategyView()
    api = _write_through(monkeypatch, threads)
    session = _session(threads, "New Conversation")

    await apply_and_commit(
        deps=_deps(threads, session), op=ReplaceStrategyOp(root=leaf("step_a"))
    )

    assert session.graph is not None
    assert (_sent_names(api), threads.ast_name, session.graph.name) == (
        [_PROVISIONAL],
        _PROVISIONAL,
        _PROVISIONAL,
    )


async def test_a_rename_between_two_commits_reaches_the_second(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    threads = thread_row(name="Kinase hunt", ast_name=None)
    threads.strategy = ConversationStrategyView()
    api = _write_through(monkeypatch, threads)
    session = _session(threads, "Kinase hunt")
    deps = _deps(threads, session)
    await apply_and_commit(deps=deps, op=ReplaceStrategyOp(root=leaf("step_a")))

    await rename_strategy_everywhere(
        threads.conversation.id,
        "Exported kinases",
        session_factory=async_session_factory,
    )
    await apply_and_commit(deps=deps, op=ReplaceStrategyOp(root=leaf("step_b")))

    second = api.named("update_strategy")[-1].kwargs
    assert (second["step_tree"] is not None, second["name"], threads.ast_name) == (
        True,
        "Exported kinases",
        "Exported kinases",
    )


@pytest.mark.parametrize("request_text", ["", " \n", _REQUEST, "New"])
def test_no_name_wdk_carries_is_the_placeholder(request_text: str) -> None:
    root = StrategyStep(id="step_a", kind=StepKind.SEARCH, search_name="GenesByTaxon")

    carried = name_wdk_carries("", request_text, root)

    assert (carried != "", carried.startswith(_PLACEHOLDERS)) == (True, False)


def test_a_request_with_no_words_takes_the_root_steps_name() -> None:
    root = StrategyStep(
        id="step_a",
        kind=StepKind.SEARCH,
        search_name="GenesByTaxon",
        display_name="Genes by taxonomy",
    )

    assert name_wdk_carries("", "﻿ ", root) == "Genes by taxonomy"


def test_a_named_thread_keeps_its_name() -> None:
    root = StrategyStep(id="step_a", kind=StepKind.SEARCH, search_name="GenesByTaxon")

    assert name_wdk_carries("Kinase hunt", _REQUEST, root) == "Kinase hunt"
