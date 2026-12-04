"""The message-reading guides the reader reads, from the files beside this module."""

from functools import lru_cache
from pathlib import Path

_PROMPTS_DIR = Path(__file__).resolve().parent


def _read(filename: str) -> str:
    return (_PROMPTS_DIR / filename).read_text()


@lru_cache(maxsize=1)
def load_reading_guide() -> str:
    return _read("message_reading.md")


@lru_cache(maxsize=1)
def load_request_guide() -> str:
    return _read("stated_request.md")
