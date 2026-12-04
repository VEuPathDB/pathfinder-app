"""A toxodb strategy of nine steps, with the ids a live turn wrote."""

from __future__ import annotations

import pytest
from veupathdb.domain.parameters import ParamValue
from veupathdb.domain.strategy import CombineOp
from veupathdb.wdk import WDKNumberParam, WDKSearch, WDKStringParam

from strategist.ai.graph.runtime import AgentDeps
from strategist.tests._support.recorded_searches import serve_stated_reads

from ._strategy_edit_stubs import combine, leaf, seed

TM = "step_4f51bc4f"
SIGNAL = "step_044e4c5c"
PROFILE = "step_4951705a"
MIC2 = "step_780fd940"
RON2 = "step_fb1f017c"
TM_JOIN = "step_79b8b72b"
SIMILARITY_JOIN = "step_7eca55ff"
PROFILE_JOIN = "step_811d87da"
ROOT = "step_95c8dca2"

WDK_STEP_IDS = {
    TM: 101,
    SIGNAL: 102,
    PROFILE: 103,
    MIC2: 104,
    RON2: 105,
    TM_JOIN: 201,
    SIMILARITY_JOIN: 202,
    PROFILE_JOIN: 203,
    ROOT: 204,
}
PERCENTILE = "min_expression_percentile"
_CASE_SEARCH = WDKSearch(
    url_segment="GenesByTaxon",
    parameters=[
        WDKNumberParam(name=PERCENTILE),
        *(
            WDKStringParam(name=name)
            for name in ("ProfileGeneId", "ProfileNumToReturn", "profile_pattern")
        ),
    ],
)


def serve_the_case_reads(monkeypatch: pytest.MonkeyPatch) -> None:
    """Read a stated value by the kinds the case's steps carry."""
    serve_stated_reads(monkeypatch, [_CASE_SEARCH])


def measured_deps(*, mic2_params: dict[str, ParamValue] | None = None) -> AgentDeps:
    """The strategy, with MIC2 holding ``mic2_params``."""
    return seed(
        combine(
            ROOT,
            combine(TM_JOIN, leaf(TM), leaf(SIGNAL), op=CombineOp.UNION),
            combine(
                PROFILE_JOIN,
                leaf(PROFILE),
                combine(
                    SIMILARITY_JOIN,
                    leaf(MIC2, mic2_params),
                    leaf(RON2),
                    CombineOp.UNION,
                ),
            ),
        ),
        wdk_step_ids=dict(WDK_STEP_IDS),
    )
