from typing import Final

from strategist.ai.scripted import ScriptedDeployment
from strategist_scripted.audit.script import (
    build_audit_mock,
    build_review_mock,
    build_synthesis_mock,
)
from strategist_scripted.decisions import no_decision
from strategist_scripted.dev_routes import router
from strategist_scripted.judge import injection_judge
from strategist_scripted.models import get_mock_model

SCRIPTED: Final = ScriptedDeployment(
    model=get_mock_model,
    decisions=no_decision,
    injection_judge=injection_judge,
    auditor=build_audit_mock,
    reviewer=build_review_mock,
    synthesis=build_synthesis_mock,
    dev_router=router,
)
