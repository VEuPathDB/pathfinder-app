from __future__ import annotations

from strategist.ai.audit.run_tools import build_run_toolset
from strategist.ai.lead._lead_instructions import LEAD_INSTRUCTIONS
from strategist.ai.lead.guarantees import registered_tools
from strategist.ai.lead.lead_agent import build_lead_agent
from strategist.domain.read_facts import read_fact
from strategist.domain.statistic_facts import StatisticFact, StatisticRowFact
from strategist.domain.turn_facts import TurnFacts

_AUDIT_TOOLS = frozenset(
    {
        "plan_gene_model_audit",
        "start_gene_model_audit",
        "list_audit_runs",
        "read_audit_run",
        "review_audit_run",
        "list_audit_findings",
        "read_audit_findings",
        "investigate_gene_models",
    }
)
_AUDITOR_TOOLS = _AUDIT_TOOLS - {"investigate_gene_models"}


def test_the_lead_registers_no_audit_tool() -> None:
    names = frozenset(registered_tools(build_lead_agent().toolsets))

    assert names & _AUDIT_TOOLS == frozenset()


def test_the_audit_assistant_keeps_the_audit_tools() -> None:
    assert frozenset(build_run_toolset().tools) >= _AUDITOR_TOOLS


def test_the_lead_instructions_name_no_audit_tool() -> None:
    assert [name for name in sorted(_AUDIT_TOOLS) if name in LEAD_INSTRUCTIONS] == []


def test_audit_facts_reach_the_wire_capped() -> None:
    fact = StatisticFact(
        id="stat_audit",
        kind="audit_plan",
        title="Audit plan",
        rows=[
            StatisticRowFact(name=f"scope.targets.{k}", value=f"EXA_{k:04d}")
            for k in range(600)
        ],
    )
    facts = TurnFacts(reads=[read_fact(fact)])

    (shown,) = facts.model_dump(by_alias=True, mode="json")["reads"]
    assert (len(shown["rows"]), shown["rows"][0]) == (
        40,
        {"label": "scope targets", "value": "EXA_0000"},
    )
