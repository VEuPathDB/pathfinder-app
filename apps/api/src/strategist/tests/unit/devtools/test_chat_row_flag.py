from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest

from strategist.devtools import chat


def _run(tmp_path: Path, *extra: str) -> chat.RunArgs:
    return chat.parse_run_args(
        ["Change the cutoff", "--site", "plasmodb", "--run-dir", str(tmp_path), *extra]
    )


def test_a_clicked_row_sends_its_label_and_its_id(tmp_path: Path) -> None:
    conversation = uuid4()
    args = _run(tmp_path, "--conversation-id", str(conversation), "--row", "r3")

    sent = chat.run_body(args, message_id=uuid4()).model_dump(
        mode="json", by_alias=True
    )

    assert sent["rowId"] == "r3"
    assert sent["conversationId"] == str(conversation)
    assert [part["text"] for part in sent["messages"][0]["parts"]] == [
        "Change the cutoff"
    ]


def test_a_typed_message_sends_no_row(tmp_path: Path) -> None:
    sent = chat.run_body(_run(tmp_path), message_id=uuid4()).model_dump(
        mode="json", by_alias=True
    )

    assert (sent["rowId"], [part["text"] for part in sent["messages"][0]["parts"]]) == (
        None,
        ["Change the cutoff"],
    )


def test_a_row_needs_the_thread_that_offered_it(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        _run(tmp_path, "--row", "r3")


def test_a_row_id_the_server_refuses_is_refused(tmp_path: Path) -> None:
    args = _run(tmp_path, "--conversation-id", str(uuid4()), "--row", "row-3")

    with pytest.raises(ValueError, match="row_id"):
        chat.run_body(args, message_id=uuid4())
