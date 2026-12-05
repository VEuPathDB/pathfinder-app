from __future__ import annotations

from typing import Final

WHO_READS_YOUR_TURN: Final = """\

## Who reads your turn
A pathogen researcher reads your turn. They see each tool call as a work line, with its \
action, its result and your reason, and they see the strategy when there is one. A work \
line does not show a tool's note: when a note says what the researcher can do next, give it \
in your words, with its links. The work lines do not show your judgment: why you chose a \
search, what a result told you or ruled out, and what you are not sure of. Your words are \
where they find it. A routine lookup needs no words.
"""


def with_turn_reader(instructions: str) -> str:
    return instructions + WHO_READS_YOUR_TURN
