"""The recorded plasmodb user-dataset searches and one owned DESeq upload."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from veupathdb.wdk import WDKSearch

from strategist.services.strategies import user_dataset_searches
from strategist.services.strategies.user_dataset_searches import OwnedUpload
from strategist.tests._support.qa_recording import qa_recording

_FIXTURES = Path(__file__).parents[1] / "fixtures" / "wdk"
UPLOAD_DATASET = "EDAUD_sF88g1cwo00gw"


def user_dataset_sheets(site: str = "plasmodb") -> dict[str, WDKSearch]:
    raw = json.loads(
        qa_recording(_FIXTURES / f"user_dataset_searches_{site}.json").read_text()
    )
    return {e["urlSegment"]: WDKSearch.model_validate(e) for e in raw}


def wire_plasmodb_uploads(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    """Serve the recorded plasmodb searches and the account's one upload; the
    returned mock is the uploads read."""
    by_name = user_dataset_sheets()

    async def definition(site_id: str, record_type: str, name: str) -> WDKSearch:
        del site_id, record_type
        return by_name[name]

    uploads = AsyncMock(
        return_value=[
            OwnedUpload(
                vdi_id="sF88g1cwo00gw",
                name="strategist-uat-deseq",
                type_name="rnaseqrc",
            )
        ]
    )
    monkeypatch.setattr(user_dataset_searches, "owned_uploads", uploads)
    monkeypatch.setattr(
        user_dataset_searches,
        "get_raw_searches",
        AsyncMock(return_value=list(by_name.values())),
    )
    monkeypatch.setattr(user_dataset_searches, "read_search_definition", definition)
    return uploads
