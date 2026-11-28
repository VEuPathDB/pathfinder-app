"""What a sub-agent dispatch carries from the thread into its tool state."""

from __future__ import annotations

from decimal import Decimal

from assistant_core.platform.types import PaidBy
from pydantic_ai.models.test import TestModel
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.usage import RunUsage
from veupathdb.domain.parameters import PhrasingMatch, VocabLookup
from veupathdb.domain.strategy import CombineOp

from strategist.ai.agents.lookup_record import LookupRecord
from strategist.ai.capabilities.metering import RunPricing
from strategist.ai.graph._lead_capture import LeadRunCapture, absorb_sub_agent_usage
from strategist.ai.graph.state import PipelineState
from strategist.ai.lead.derive import derive_ledger
from strategist.ai.lead.dispatch_context import agent_deps_for, inner_context
from strategist.ai.lead.intent import IntentClassification, UserIntent
from strategist.ai.lead.sub_agent_tools import SubAgentRunUsage
from strategist.domain.message_reading import StatedCombine, StatedRequest
from strategist.domain.strategy.constraints import (
    ConstraintKind,
    organism_hints_from,
)
from strategist.domain.strategy.named_combine import NamedCombine
from strategist.domain.strategy.operational_spec import (
    Criterion,
    OperationalSpec,
    SpecStructure,
    StructureNode,
)
from strategist.domain.strategy.operator_reads import OperatorReading
from strategist.tests._support.run_context import run_context_for
from strategist.tests.unit.ai.lead.conftest import (
    lead_deps,
    pipeline_state,
    requirement,
    user_intent,
)

_HINT_PROMPT = "Find P. falciparum mass-spec samples."
_COMBINATION_PROMPT = "Kinases with mass spec evidence or DeRisi expression."
_MOTIF = "[TG].{5,6}YGCACACAN[TCA]H"
_TURN_ONE = (
    "Find A. gambiae midgut protease genes conserved across mosquito species "
    f"that are near the motif {_MOTIF} on the genome."
)
_TURN_TWO = (
    "Conserved = has an ortholog in at least two other mosquito species. "
    "Near = within 1 kb upstream of the motif. Go ahead."
)


def _threaded_state(
    prompt: str, intent: UserIntent, site_id: str = "plasmodb"
) -> PipelineState:
    state = pipeline_state(site_id, user_prompt=prompt)
    state.domain.record_intent(intent, request_text=prompt)
    return state


def test_only_the_organism_requirements_are_hints() -> None:
    requirements = [
        requirement(ConstraintKind.DATA_TYPE, "data type", "RNA-Seq"),
        requirement(ConstraintKind.ORGANISM, "organism", "Plasmodium falciparum"),
        requirement(ConstraintKind.FOLD_CHANGE, "fold change", "2"),
    ]

    assert organism_hints_from(requirements) == ["Plasmodium falciparum"]


def test_the_stated_order_is_kept() -> None:
    requirements = [
        requirement(ConstraintKind.ORGANISM, "organism", "Plasmodium falciparum"),
        requirement(ConstraintKind.UNTYPED, "other", "kinase"),
        requirement(ConstraintKind.ORGANISM, "organism", "Anopheles gambiae"),
    ]

    assert organism_hints_from(requirements) == [
        "Plasmodium falciparum",
        "Anopheles gambiae",
    ]


def test_a_repeated_organism_is_one_hint() -> None:
    requirements = [
        requirement(ConstraintKind.ORGANISM, "organism", "Plasmodium falciparum"),
        requirement(ConstraintKind.ORGANISM, "organism", "Plasmodium falciparum"),
    ]

    assert organism_hints_from(requirements) == ["Plasmodium falciparum"]


def test_no_requirement_is_no_hint() -> None:
    assert organism_hints_from([]) == []


def test_the_dispatch_deps_carry_the_organism_hints() -> None:
    intent = user_intent(
        IntentClassification.NEW_STRATEGY,
        inferred_goal="mass-spec samples",
        explicit_constraints=[
            requirement(ConstraintKind.ORGANISM, "organism", "Plasmodium falciparum"),
        ],
    )

    deps = agent_deps_for(
        lead_deps(_threaded_state(_HINT_PROMPT, intent), intent=intent),
        call_id="call_test",
    )

    assert deps.agent_state.organism_hints == ["Plasmodium falciparum"]


def test_the_dispatch_deps_carry_the_operators_the_words_read_as() -> None:
    intent = user_intent(IntentClassification.NEW_STRATEGY)
    state = _threaded_state(_COMBINATION_PROMPT, intent)
    state.domain.spec_before_dispatch = OperationalSpec(
        criteria=[Criterion(id=cid, text=cid) for cid in ("c_ms", "c_derisi")],
        structure=SpecStructure(
            root=StructureNode(
                kind="combine",
                operator=CombineOp.INTERSECT,
                inputs=[
                    StructureNode(kind="leaf", criterion_id="c_ms"),
                    StructureNode(kind="leaf", criterion_id="c_derisi"),
                ],
            )
        ),
        operator_reads=[
            OperatorReading(
                criteria=["c_derisi", "c_ms"],
                built=CombineOp.INTERSECT,
                read="disagrees",
                read_operator=CombineOp.UNION,
            )
        ],
    )

    deps = agent_deps_for(lead_deps(state, intent=intent), call_id="call_test")

    assert deps.agent_state.read_operators == frozenset({CombineOp.UNION})


def _turn_one_intent() -> UserIntent:
    return user_intent(
        IntentClassification.NEW_STRATEGY,
        inferred_goal="midgut proteases near a motif",
        explicit_constraints=[
            requirement(ConstraintKind.ORGANISM, "organism", "Anopheles gambiae"),
            requirement(ConstraintKind.UNTYPED, "regulatory motif", _MOTIF),
        ],
    )


def _turn_two_intent() -> UserIntent:
    return user_intent(
        IntentClassification.CLARIFICATION_RESPONSE,
        inferred_goal="confirm the definitions and proceed",
        explicit_constraints=[
            requirement(
                ConstraintKind.UNTYPED, "motif proximity", "within 1 kb upstream"
            ),
        ],
    )


def _two_turn_state() -> PipelineState:
    state = pipeline_state("vectorbase", user_prompt=_TURN_ONE)
    state.domain.record_intent(_turn_one_intent(), request_text=_TURN_ONE)
    state.user_prompt = _TURN_TWO
    state.domain.record_intent(_turn_two_intent(), request_text=_TURN_TWO)
    return state


def test_the_clarification_turn_ledger_carries_the_first_turn_values() -> None:
    ledger = derive_ledger(_two_turn_state(), _turn_two_intent())

    values = {g.constraint.requested_value for g in ledger.constraints.grounded}
    assert {"Anopheles gambiae", _MOTIF, "within 1 kb upstream"} <= values


def test_the_frame_deps_goal_carries_the_original_request_and_the_answer() -> None:
    deps = lead_deps(_two_turn_state(), intent=_turn_two_intent())

    goal = agent_deps_for(
        deps, call_id="call_test"
    ).agent_state.operational_spec_draft.goal

    assert _TURN_ONE in goal
    assert _TURN_TWO in goal
    assert goal.index(_TURN_ONE) < goal.index(_TURN_TWO)


def test_the_pinned_summary_lists_every_stated_requirement() -> None:
    summary = derive_ledger(_two_turn_state(), _turn_two_intent()).render_summary()

    assert "Anopheles gambiae" in summary
    assert _MOTIF in summary
    assert "within 1 kb upstream" in summary


def test_the_summary_marks_a_requirement_the_message_did_not_state() -> None:
    """A value the classifier composed is captured, and it is not the user's."""
    composed = "Return the top 100 genes for each profile"
    intent = user_intent(
        IntentClassification.NEW_STRATEGY,
        inferred_goal="mass-spec samples",
        explicit_constraints=[
            requirement(
                ConstraintKind.ORGANISM, "organism", "Plasmodium falciparum"
            ).model_copy(update={"quote": "P. falciparum"}),
            requirement(ConstraintKind.UNTYPED, "profile breadth", composed),
        ],
    )
    state = _threaded_state(_HINT_PROMPT, intent)

    summary = derive_ledger(state, intent).render_summary()

    assert (
        f"### Captured for the user, not stated by them\n- profile breadth (untyped): {composed!r}"
        in summary
    )
    assert (
        "- R1: organism (organism): 'Plasmodium falciparum' -> provisional" in summary
    )


def test_the_summary_caps_the_requirement_list() -> None:
    intent = user_intent(
        IntentClassification.NEW_STRATEGY,
        inferred_goal="many",
        explicit_constraints=[
            requirement(ConstraintKind.UNTYPED, f"r{i}", f"requirement {i}")
            for i in range(30)
        ],
    )
    prompt = "I need " + ", ".join(f"requirement {i}" for i in range(30))
    state = pipeline_state("vectorbase", user_prompt=prompt)
    state.domain.record_intent(intent, request_text=prompt)

    summary = derive_ledger(state, intent).render_summary()

    assert summary.count("-> provisional") == 20
    assert "10 more stated earlier" in summary


def test_the_commit_context_carries_the_criteria_the_spec_states() -> None:
    """An edit pushed from a dispatch reaches the commit path holding them."""
    state = pipeline_state()
    state.domain.operational_spec = OperationalSpec(
        goal="kinases",
        criteria=[
            Criterion(id="step_a", text="kinase domain", search_name="GenesByInterpro"),
            Criterion(id="step_b", text="GO term", search_name="GenesByGoTerm"),
        ],
    )

    context = agent_deps_for(
        lead_deps(state), call_id="call_test"
    ).to_strategy_context()

    assert context.stated_criteria == frozenset({"step_a", "step_b"})


def test_a_lookup_one_pass_ran_does_not_reach_the_next_pass() -> None:
    """A pick binds from a lookup of its own pass only."""
    deps = lead_deps(pipeline_state("vectorbase", user_prompt=_HINT_PROMPT))
    first = agent_deps_for(deps, call_id="call_test").agent_state
    first.record_lookup(
        "GenesByInterproDomain",
        "domain_typeahead",
        VocabLookup(
            terms=["odorant binding"],
            matches=[
                PhrasingMatch(
                    term="odorant binding",
                    phrasing="odorant binding",
                    reach="phrase",
                    values=["PF01395"],
                )
            ],
        ),
        (),
    )

    second = agent_deps_for(deps, call_id="call_test").agent_state

    assert (
        first.looked_up,
        second.looked_up,
    ) == (
        {
            ("GenesByInterproDomain", "domain_typeahead"): LookupRecord(
                matched={"PF01395": "odorant binding"}
            )
        },
        {},
    )


def _combines_read(*combines: StatedCombine) -> UserIntent:
    return UserIntent(
        classification=IntentClassification.EDIT_STRATEGY,
        inferred_goal="flip a combine",
        request=StatedRequest(combines=list(combines)),
    )


def test_the_turns_placed_combine_and_the_found_tree_reach_the_tool_state() -> None:
    state = pipeline_state("plasmodb", user_prompt="flip it, please")
    found = OperationalSpec(
        criteria=[Criterion(id="a", text="a"), Criterion(id="b", text="b")],
        structure=SpecStructure(
            root=StructureNode(
                kind="combine",
                operator=CombineOp.INTERSECT,
                inputs=[
                    StructureNode(kind="leaf", criterion_id="a"),
                    StructureNode(kind="leaf", criterion_id="b"),
                ],
            )
        ),
    )
    state.domain.spec_before_dispatch = found

    intent = _combines_read(
        StatedCombine(quote="flip it", operator=CombineOp.UNION, position="root")
    )

    tool_state = agent_deps_for(
        lead_deps(state, intent=intent), call_id="call_test"
    ).agent_state

    assert tool_state.named_combine == NamedCombine(
        position="root", operator=CombineOp.UNION
    )
    assert tool_state.held_structure == found.structure


def test_the_turns_stated_operators_reach_the_tool_state() -> None:
    state = pipeline_state("plasmodb", user_prompt="Undo that, keep the intersection.")
    intent = _combines_read(
        StatedCombine(quote="keep the intersection", operator=CombineOp.INTERSECT)
    )

    tool_state = agent_deps_for(
        lead_deps(state, intent=intent), call_id="call_test"
    ).agent_state

    assert tool_state.stated_operators == frozenset({CombineOp.INTERSECT})


class _Hosted(WrapperModel):
    @property
    def system(self) -> str:
        return "openai"

    @property
    def base_url(self) -> str:
        return "https://api.openai.com/v1"


def _hosted() -> _Hosted:
    return _Hosted(TestModel(model_name="gpt-4o"))


def test_a_metered_run_is_recorded_on_the_call_that_ran_it() -> None:
    recorded: list[SubAgentRunUsage] = []
    deps = lead_deps(pipeline_state(user_prompt="q"), record_usage=recorded.append)
    usage = RunUsage(input_tokens=1000, output_tokens=200)
    meter = agent_deps_for(deps, call_id="call_investigate").meter
    assert meter is not None

    meter(usage, _hosted())

    assert recorded == [
        SubAgentRunUsage(
            usage=usage,
            model_name="gpt-4o",
            provider_name="openai",
            provider_url="https://api.openai.com/v1",
            parent_tool_call_id="call_investigate",
            paid_by=PaidBy.DEPLOYMENT,
            billed=True,
        )
    ]


def test_the_turn_prices_a_metered_run_as_the_quota_does() -> None:
    capture = LeadRunCapture()
    deps = lead_deps(
        pipeline_state(user_prompt="q"),
        record_usage=lambda info: absorb_sub_agent_usage(capture, info),
    )
    usage = RunUsage(input_tokens=1000, output_tokens=200)
    meter = agent_deps_for(deps, call_id="call_investigate").meter
    assert meter is not None

    meter(usage, _hosted())

    assert capture.sub_agent_cost == RunPricing.of(_hosted()).cost(usage)
    assert capture.sub_agent_cost == Decimal("0.004500")


def test_a_tool_on_the_lead_meters_under_its_own_call() -> None:
    recorded: list[SubAgentRunUsage] = []
    deps = lead_deps(pipeline_state(user_prompt="q"), record_usage=recorded.append)
    meter = inner_context(run_context_for(deps, "call_investigate")).deps.meter
    assert meter is not None

    meter(RunUsage(input_tokens=5), _hosted())

    assert [one.parent_tool_call_id for one in recorded] == ["call_investigate"]
