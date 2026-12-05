"""The message-reading guide the reader reads, from the file beside this module."""

from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict

_PROMPTS_DIR = Path(__file__).resolve().parent


class ReadingGuide(BaseModel):
    model_config = ConfigDict(frozen=True)

    intro: str
    questions: dict[str, str]


@lru_cache(maxsize=1)
def load_reading_guide() -> ReadingGuide:
    intro, *sections = (_PROMPTS_DIR / "message_reading.md").read_text().split("\n## ")
    parted = [section.partition("\n") for section in sections]
    return ReadingGuide(
        intro=intro.strip(),
        questions={name.strip(): text.strip() for name, _, text in parted},
    )
