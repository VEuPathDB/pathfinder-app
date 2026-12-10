"""Materialize reference strategy trees on WDK into build-keyed gold gene sets."""

from __future__ import annotations

import datetime
import os
from collections.abc import Mapping, Sequence
from urllib.parse import urlparse

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field
from veupathdb.domain.strategy import CombineOp
from veupathdb.errors import VEuPathDBError
from veupathdb.wdk import (
    CombinedStepSpec,
    NewStepSpec,
    StrategyAPI,
    WDKSearchConfig,
    WDKStepTree,
    get_site,
    get_strategy_api,
)

from strategist.devtools.chat import EnvToken, login_wdk_token
from strategist.evals.case import EvalCase
from strategist.evals.geneset import GoldGeneSet, GoldReading, GoldStepSpec
from strategist.evals.gold_cache import GoldCache, GoldCacheEntry
from strategist.jobs.auth_context import attach_application, attach_wdk_auth
from strategist.services.gene_sets.step_genes import fetch_all_gene_ids
from strategist.services.wdk_build import site_build


class ReadingTarget(CamelModel):
    """Metadata identifying a single reading to materialize."""

    model_config = ConfigDict(frozen=True)

    case_name: str = Field(min_length=1)
    reading_index: int = Field(default=0, ge=0)
    build: str = Field(min_length=1)
    host: str = Field(min_length=1)


class DeriveFailure(CamelModel):
    """One case that failed gold materialization."""

    model_config = ConfigDict(frozen=True)

    case_name: str
    error: str


class DeriveSummary(CamelModel):
    """Result summary of a gold-derivation pass."""

    model_config = ConfigDict(frozen=True)

    derived: int
    skipped: int
    failed: int
    failures: list[DeriveFailure] = Field(default_factory=list)
    entries: list[GoldCacheEntry] = Field(default_factory=list)


async def build_gold_tree(
    api: StrategyAPI,
    record_type: str,
    tree: GoldStepSpec,
) -> tuple[int, WDKStepTree]:
    """Recursively create WDK steps for *tree* and return ``(root_id, step_tree)``."""
    node_rt = tree.record_type or record_type
    if tree.operator is not None:
        if tree.primary_input is None or tree.secondary_input is None:
            msg = f"combine node {tree.search_name} requires both inputs"
            raise ValueError(msg)
        left_id, left_tree = await build_gold_tree(api, node_rt, tree.primary_input)
        right_id, right_tree = await build_gold_tree(api, node_rt, tree.secondary_input)
        if tree.operator == CombineOp.COLOCATE:
            created = await api.create_transform_step(
                NewStepSpec(
                    search_name=tree.search_name,
                    search_config=WDKSearchConfig(parameters=tree.parameters),
                ),
                left_id,
                node_rt,
            )
        else:
            created = await api.create_combined_step(
                CombinedStepSpec(
                    primary_step_id=left_id,
                    secondary_step_id=right_id,
                    boolean_operator=tree.operator,
                ),
                node_rt,
            )
        return created.id, WDKStepTree(
            step_id=created.id,
            primary_input=left_tree,
            secondary_input=right_tree,
        )

    config = WDKSearchConfig(parameters=tree.parameters)
    if tree.primary_input is not None:
        input_id, input_tree = await build_gold_tree(api, node_rt, tree.primary_input)
        created = await api.create_transform_step(
            NewStepSpec(search_name=tree.search_name, search_config=config),
            input_id,
            node_rt,
        )
        return created.id, WDKStepTree(step_id=created.id, primary_input=input_tree)

    created = await api.create_step(
        NewStepSpec(search_name=tree.search_name, search_config=config),
        node_rt,
    )
    return created.id, WDKStepTree(step_id=created.id)


async def materialize_reading(
    site_id: str,
    reading: GoldReading,
    target: ReadingTarget,
) -> GoldGeneSet:
    """Create a temporary WDK strategy for *reading*, fetch gene IDs, and delete it."""
    api = get_strategy_api(site_id)
    root_id, step_tree = await build_gold_tree(api, reading.record_type, reading.tree)
    strategy = await api.create_strategy(
        step_tree,
        name=f"bench-gold-{target.case_name}",
        is_saved=False,
    )
    try:
        gene_ids = await fetch_all_gene_ids(api, root_id)
    finally:
        await api.delete_strategy(strategy.id)
    return GoldGeneSet(
        case_name=target.case_name,
        reading_index=target.reading_index,
        site_id=site_id,
        host=target.host,
        build=target.build,
        measured_on=datetime.datetime.now(tz=datetime.UTC).date(),
        record_type=reading.record_type,
        gene_ids=gene_ids,
    )


async def optional_wdk_token(site_id: str, wdk_token: EnvToken | None) -> str | None:
    if wdk_token is not None or os.environ.get("WDK_DEV_EMAIL"):
        return await login_wdk_token(site_id, wdk_token)
    return None


async def derive_golds(
    cases: Sequence[EvalCase],
    cache: GoldCache,
    *,
    wdk_token: EnvToken | None = None,
    upstream_hosts: Mapping[str, str] | None = None,
) -> DeriveSummary:
    """Materialize every case's gold readings on its site and save to *cache*."""
    derived = 0
    skipped = 0
    failures: list[DeriveFailure] = []
    entries: list[GoldCacheEntry] = []
    tokens: dict[str, str | None] = {}
    builds: dict[str, str] = {}
    hosts: dict[str, str] = {}

    async with attach_application():
        for case in cases:
            if not case.expected.gold_readings:
                skipped += 1
                continue
            site_id = case.site_id
            if site_id not in tokens:
                tokens[site_id] = await optional_wdk_token(site_id, wdk_token)
            async with attach_wdk_auth(tokens[site_id]):
                if site_id not in builds:
                    builds[site_id] = await site_build(site_id)
                    hosts[site_id] = (
                        (upstream_hosts or {}).get(site_id)
                        or urlparse(get_site(site_id).base_url).hostname
                        or site_id
                    )
                build = builds[site_id]
                host = hosts[site_id]
                try:
                    readings = [
                        await materialize_reading(
                            site_id,
                            reading,
                            ReadingTarget(
                                case_name=case.name,
                                reading_index=index,
                                build=build,
                                host=host,
                            ),
                        )
                        for index, reading in enumerate(case.expected.gold_readings)
                    ]
                except VEuPathDBError as exc:
                    failures.append(DeriveFailure(case_name=case.name, error=str(exc)))
                    continue
                entry = GoldCacheEntry(
                    case_name=case.name,
                    site_id=site_id,
                    host=host,
                    build=build,
                    measured_on=datetime.datetime.now(tz=datetime.UTC).date(),
                    readings=readings,
                )
                cache.save(entry)
                entries.append(entry)
                derived += 1

    return DeriveSummary(
        derived=derived,
        skipped=skipped,
        failed=len(failures),
        failures=failures,
        entries=entries,
    )


__all__ = [
    "DeriveFailure",
    "DeriveSummary",
    "ReadingTarget",
    "build_gold_tree",
    "derive_golds",
    "materialize_reading",
    "optional_wdk_token",
]
