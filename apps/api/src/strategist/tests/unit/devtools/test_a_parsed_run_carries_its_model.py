from __future__ import annotations

from pathlib import Path
from uuid import UUID

import pytest

from strategist.devtools import chat
from strategist.devtools.chat import (
    drive_respond,
    drive_run,
    parse_respond_args,
    parse_run_args,
)
from strategist.platform.pinned_model import pinned_model

LUNA = "openai:gpt-6-luna"


class _StoppedError(Exception):
    pass


@pytest.fixture
def seen(monkeypatch: pytest.MonkeyPatch) -> list[str | None]:
    held: list[str | None] = []

    async def _driven(_args: object) -> None:
        held.append(pinned_model())
        raise _StoppedError

    monkeypatch.setattr(chat, "_run_the_turn", _driven)
    monkeypatch.setattr(chat, "_answer_the_gate", _driven)
    return held


async def test_a_parsed_run_drives_on_the_model_it_names(
    seen: list[str | None], tmp_path: Path
) -> None:
    args = parse_run_args(
        ["hi", "--site", "plasmodb", "--run-dir", str(tmp_path), "--model-all", LUNA]
    )

    with pytest.raises(_StoppedError):
        await drive_run(args)

    assert (args.model_all, seen) == (LUNA, [LUNA])


async def test_a_parsed_answer_drives_on_the_model_it_names(
    seen: list[str | None], tmp_path: Path
) -> None:
    args = parse_respond_args(
        [
            *("--conversation-id", str(UUID(int=1)), "--accept"),
            *("--site", "plasmodb", "--run-dir", str(tmp_path)),
            *("--model-all", LUNA),
        ]
    )

    with pytest.raises(_StoppedError):
        await drive_respond(args)

    assert (args.model_all, seen) == (LUNA, [LUNA])


async def test_a_run_that_names_no_model_pins_none(
    seen: list[str | None], tmp_path: Path
) -> None:
    args = parse_run_args(["hi", "--site", "plasmodb", "--run-dir", str(tmp_path)])

    with pytest.raises(_StoppedError):
        await drive_run(args)

    assert seen == [None]
