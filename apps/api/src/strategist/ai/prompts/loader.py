"""The message-reading guide the reader reads, from the file beside this module."""

from functools import lru_cache
from pathlib import Path

_PROMPTS_DIR = Path(__file__).resolve().parent


@lru_cache(maxsize=1)
def load_reading_guide() -> tuple[str, str]:
    intro, _, off_topic = (
        (_PROMPTS_DIR / "message_reading.md").read_text().partition("\n## off_topic\n")
    )
    return intro.strip(), off_topic.strip()
