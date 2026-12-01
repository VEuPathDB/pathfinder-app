import pytest
from pydantic_ai import ModelRetry

from strategist.ai.lead.edit_messages import wdk_refused_the_written_step_message
from strategist.ai.tools.standalone.strategy_refusals import wdk_refused_the_edit
from strategist.domain.strategy.build_outcome import StepPushFailure
from strategist.services.strategies.commit import CommitResult

_DETAIL = "organism takes a value, not the empty value []."


def test_a_refused_value_says_veupathdb_does_not_accept_it() -> None:
    result = CommitResult(
        description="",
        failures=[StepPushFailure("step_t", "GenesByTaxon", _DETAIL, 422)],
    )

    with pytest.raises(ModelRetry) as retried:
        wdk_refused_the_edit(result)

    assert str(retried.value).startswith(
        "WDK_REJECTED: VEuPathDB does not accept the values written on step_t."
    )


def test_the_edit_message_quotes_the_reason_without_a_reply_from_the_site() -> None:
    message = wdk_refused_the_written_step_message(
        _DETAIL, steps=["step_t"], params=["organism"]
    )

    assert message.startswith(
        "VEuPathDB does not accept the values this edit writes on step_t, for "
        f'organism: "{_DETAIL}".'
    )
