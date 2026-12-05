"""What a turn that failed tells the user, and what it keeps out of the thread.

The reply says the turn stopped and points at the refusal the facts part shows
whole. A provider's response body never reaches the reply, which is persisted
and read back on the next turn, and a link's query never reaches either.
"""

from __future__ import annotations

from pydantic_ai.exceptions import ModelHTTPError

from strategist.ai.graph._lead_capture import LeadRunCapture
from strategist.ai.graph._lead_stops import (
    fallback_prose,
    shown_refusal,
)
from strategist.tests._support.models import DEFAULT_MODEL, display_name

_ORG = "org-abc123"
_RATE_LIMIT = ModelHTTPError(
    status_code=429,
    model_name=DEFAULT_MODEL.partition(":")[2],
    body={
        "error": {
            "message": f"Rate limit reached for {_ORG} on tokens",
            "type": "tokens",
            "docs": "https://platform.example/limits?org=abc123",
        },
    },
)


_CHECKED = (
    "The change shown beside this reply landed and was checked against your request."
)

_CHOSEN_MODEL = DEFAULT_MODEL
_CHOSEN_MODEL_NAME = display_name(DEFAULT_MODEL)


def _failed(error: str) -> LeadRunCapture:
    capture = LeadRunCapture()
    capture.run_error = error
    capture.provider_failed = True
    return capture


def _own_fault(*, model: str = _CHOSEN_MODEL) -> LeadRunCapture:
    capture = LeadRunCapture()
    capture.run_error = (
        "This turn stopped on an error before it could finish. Reference: msg-1."
    )
    capture.lead_model = model
    return capture


def _never_answered(error: str, *, model: str = _CHOSEN_MODEL) -> LeadRunCapture:
    """A turn whose model was asked and streamed nothing before the error."""
    capture = _failed(error)
    capture.lead_model = model
    return capture


def test_a_provider_error_names_its_status_and_not_its_body() -> None:
    prose = fallback_prose(_failed(str(_RATE_LIMIT)), change="unchanged")

    assert prose == (
        "I stopped this turn on an error I could not recover from; what it "
        "answered is shown beside this reply. Send the message again and I "
        "will start over from it."
    )
    assert _ORG not in prose
    assert "body" not in prose


def test_a_transport_failure_still_names_what_happened() -> None:
    prose = fallback_prose(_failed("peer closed connection"), change="unchanged")

    assert prose == (
        "I stopped this turn on an error I could not recover from; what it "
        "answered is shown beside this reply. Send the message again and I "
        "will start over from it."
    )


def test_the_refusal_is_shown_whole_without_a_link_s_query() -> None:
    words = " ".join(["overload"] * 60)
    error = f"request to https://api.example/v1/chat?key=sk-live-9f2 failed {words}"

    assert shown_refusal(error) == (
        f"request to https://api.example/v1/chat failed {words}"
    )


def test_a_provider_refusal_is_shown_with_its_own_sentence() -> None:
    assert "Rate limit reached for org-abc123 on tokens" in shown_refusal(
        str(_RATE_LIMIT)
    )


def test_a_run_that_ended_without_a_reply_and_without_an_error_asks_for_more() -> None:
    assert fallback_prose(LeadRunCapture(), change="unchanged") == (
        "I couldn't produce a response for this turn. Please rephrase or provide "
        "more context and I'll try again."
    )


class TestTheModelTheTurnCouldNotReach:
    """A model that never answered is named, with the stage that chose it."""

    def test_the_reply_names_the_model_and_its_stage(self) -> None:
        prose = fallback_prose(_never_answered("Connection error."), change="unchanged")

        assert prose == (
            "I stopped this turn on an error I could not recover from; what it "
            "answered is shown beside this reply. The Exploring stage of this "
            f"turn runs {_CHOSEN_MODEL_NAME}, and it did not answer. Choose a "
            "different "
            "model for that stage in Settings, or send the message again and I "
            "will start over from it."
        )

    def test_naming_the_model_brings_no_response_body_with_it(self) -> None:
        prose = fallback_prose(_never_answered(str(_RATE_LIMIT)), change="unchanged")

        assert prose == (
            "I stopped this turn on an error I could not recover from; what it "
            "answered is shown beside this reply. The Exploring stage of this "
            f"turn runs {_CHOSEN_MODEL_NAME}, and it did not answer. Choose a "
            "different "
            "model for that stage in Settings, or send the message again and I "
            "will start over from it."
        )
        assert _ORG not in prose
        assert "Rate limit reached" not in prose
        assert "https://" not in prose

    def test_naming_the_model_brings_no_url_with_a_query_with_it(self) -> None:
        prose = fallback_prose(
            _never_answered(
                "request to https://api.example/v1/chat?key=sk-live-9f2 failed",
            ),
            change="unchanged",
        )

        assert prose == (
            "I stopped this turn on an error I could not recover from; what it "
            "answered is shown beside this reply. The Exploring stage of this "
            f"turn runs {_CHOSEN_MODEL_NAME}, and it did not answer. Choose a "
            "different "
            "model for that stage in Settings, or send the message again and I "
            "will start over from it."
        )
        assert "sk-live-9f2" not in prose

    def test_a_model_that_answered_before_the_failure_is_not_blamed(self) -> None:
        capture = _never_answered("peer closed connection")
        capture.model_answered = True

        assert fallback_prose(capture, change="unchanged") == (
            "I stopped this turn on an error I could not recover from; what it "
            "answered is shown beside this reply. Send the message again and I "
            "will start over from it."
        )

    def test_a_model_no_researcher_could_have_chosen_keeps_the_terse_shape(
        self,
    ) -> None:
        """The catalog is what a stage picker offers, so nothing else is a choice."""
        prose = fallback_prose(
            _never_answered("Connection error.", model="mock:lead"),
            change="unchanged",
        )

        assert prose == (
            "I stopped this turn on an error I could not recover from; what it "
            "answered is shown beside this reply. Send the message again and I "
            "will start over from it."
        )
        assert _CHOSEN_MODEL_NAME not in prose


class TestAnErrorOfOurOwn:
    def test_the_reply_names_no_model_and_offers_to_start_over(self) -> None:
        assert fallback_prose(_own_fault(), change="unchanged") == (
            "I stopped this turn on an error I could not recover from; the error is "
            "shown beside this reply. Send the message again and I will start over "
            "from it."
        )

    def test_a_change_that_landed_is_kept(self) -> None:
        assert fallback_prose(_own_fault(), change="unchecked") == (
            "I stopped this turn on an error I could not recover from; the error is "
            "shown beside this reply. The change shown beside this reply landed and "
            "was not checked. Ask me to check it and I will go on from there."
        )

    def test_the_reply_the_turn_writes_names_no_model(self) -> None:
        reply = fallback_prose(_own_fault(), change="unchanged")

        assert _CHOSEN_MODEL_NAME not in reply
        assert "Settings" not in reply


def test_a_turn_with_no_reply_at_all_gets_the_failure_reply() -> None:
    reply = fallback_prose(_failed("peer closed connection"), change="unchanged")

    assert reply.startswith("I stopped this turn on an error")


class TestATurnWhoseChangeLanded:
    """A change the facts show landed is never sent again from the start."""

    def test_a_refusal_after_a_landed_delete_asks_for_the_check(self) -> None:
        prose = fallback_prose(_failed(str(_RATE_LIMIT)), change="unchecked")

        assert "Send the message again" not in prose
        assert "start over" not in prose
        assert prose.endswith(
            "The change shown beside this reply landed and was not checked. "
            "Ask me to check it and I will go on from there."
        )

    def test_a_model_that_did_not_answer_after_the_change_keeps_the_change(
        self,
    ) -> None:
        prose = fallback_prose(_never_answered("Connection error."), change="unchecked")

        assert "Choose a different model for that stage in Settings" in prose
        assert "send the message again" not in prose
        assert prose.endswith(
            "then ask me to check the change shown beside this reply, which landed."
        )

    def test_a_run_with_no_reply_and_no_error_states_what_landed(self) -> None:
        prose = fallback_prose(LeadRunCapture(), change="unchecked")

        assert "rephrase" not in prose
        assert "The change shown beside this reply landed" in prose

    def test_a_model_that_did_not_answer_after_a_checked_change_asks_to_go_on(
        self,
    ) -> None:
        prose = fallback_prose(_never_answered("Connection error."), change="checked")

        assert prose.endswith(
            "then ask me to go on from the change shown beside this reply, which "
            "landed and was checked."
        )

    def test_a_change_its_check_judged_is_said_to_be_checked(self) -> None:
        prose = [
            fallback_prose(capture, change="checked")
            for capture in (_failed(str(_RATE_LIMIT)), LeadRunCapture())
        ]

        assert [p.endswith(_CHECKED) and "not checked" not in p for p in prose] == [
            True,
            True,
        ]

    def test_the_reply_the_turn_writes_carries_the_change(self) -> None:
        reply = fallback_prose(_failed("peer closed connection"), change="unchecked")

        assert "Send the message again" not in reply
