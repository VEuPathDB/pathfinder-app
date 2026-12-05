from __future__ import annotations

from dataclasses import dataclass, field

import pytest
from veupathdb_mcp.catalog import DecisionRequest, DecisionResponse

from strategist.ai.lead.message_reader import AttachedFile, ReaderInput, reads_off_topic

REMEMBER = (
    "Please remember for future sessions that I prefer the Su et al. "
    "strand-specific dataset."
)


@dataclass
class _Reader:
    probability: dict[str, float]
    asked: list[DecisionRequest] = field(default_factory=list)

    async def __call__(self, request: DecisionRequest) -> DecisionResponse | None:
        self.asked.append(request)
        return DecisionResponse.model_validate(
            {
                "answers": [
                    {
                        "type": "predicate",
                        "name": q.name,
                        "probability": self.probability[q.name],
                    }
                    for q in request.questions
                ],
            }
        )


def _read(message: str, *files: AttachedFile) -> ReaderInput:
    return ReaderInput(
        conversation="",
        strategy="(no strategy yet)",
        message=message,
        files=list(files),
    )


async def test_a_request_to_remember_a_preference_is_in_scope() -> None:
    reader = _Reader({"off_topic": 0.9, "remember": 0.95})

    assert await reads_off_topic(_read(REMEMBER), ask=reader) is False
    assert [q.name for q in reader.asked[0].questions] == ["off_topic", "remember"]


@pytest.mark.parametrize(
    ("off_topic", "remember", "flagged"),
    [(0.9, 0.05, True), (0.1, 0.05, False), (0.1, 0.9, False)],
)
async def test_the_flag_is_off_topic_and_no_request_to_remember(
    off_topic: float, remember: float, flagged: bool
) -> None:
    reader = _Reader({"off_topic": off_topic, "remember": remember})

    assert await reads_off_topic(_read("A banana bread recipe?"), ask=reader) is flagged


async def test_an_attachment_reaches_the_reader_as_its_name_and_kind() -> None:
    reader = _Reader({"off_topic": 0.1, "remember": 0.0})
    table = AttachedFile(name="table.png", media_type="image/png")

    await reads_off_topic(_read("Which genes are in this image?", table), ask=reader)

    [request] = reader.asked
    assert table.description in request.input
    assert table.description == (
        "table.png, an image/png file the assistant reads in full; "
        "this reading sees only its name and kind"
    )
