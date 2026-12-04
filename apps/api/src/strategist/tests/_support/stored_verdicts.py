from __future__ import annotations

from assistant_core.platform.types import JSONObject
from pydantic_ai.ui.vercel_ai.response_types import DataChunk

from strategist.domain.evidence import EvidenceCard
from strategist.services.eval_data.chunk_reader import (
    EVIDENCE_CARD,
    LEDGER_UPDATE,
    DigestView,
    LedgerData,
    VerificationView,
)


def verdict_chunk(digest: DigestView | None) -> JSONObject:
    ledger = LedgerData(verification=VerificationView(digest=digest))
    return DataChunk(
        type=LEDGER_UPDATE, data=ledger.model_dump(by_alias=True, mode="json")
    ).model_dump(by_alias=True, mode="json", exclude_none=True)


def evidence_chunk(card: EvidenceCard) -> JSONObject:
    return DataChunk(
        type=EVIDENCE_CARD, data=card.model_dump(by_alias=True, mode="json")
    ).model_dump(by_alias=True, mode="json", exclude_none=True)
