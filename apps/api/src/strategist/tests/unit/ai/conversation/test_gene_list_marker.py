"""The text a message carries for an attached gene-id list, written and read in one place."""

from __future__ import annotations

import re
from pathlib import Path

from strategist.ai.conversation.gene_list_marker import gene_list_marker

_ADAPTER_TEST = (
    Path(__file__).resolve().parents[8]
    / "apps"
    / "web"
    / "src"
    / "features"
    / "conversation"
    / "runtime"
    / "chatAttachmentAdapter.test.ts"
)


def _adapter_texts() -> list[str]:
    """Every gene-list sentence the browser adapter's tests expect it to write."""
    return re.findall(
        r'text: "(Attached (?:gene-ID list from|file) [^"]+)"',
        _ADAPTER_TEST.read_text(),
    )


def test_the_api_writes_the_sentences_the_browser_adapter_writes() -> None:
    assert _adapter_texts() == [
        gene_list_marker("controls.csv", ["PF3D7_0100100", "PF3D7_0200200"]),
        gene_list_marker("empty.csv", []),
    ]
