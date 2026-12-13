from __future__ import annotations

from strategist.devtools.models import CapturedModelRequest, Chunk, decode_errors

PYDANTIC_FAILURE = """9 validation errors:
```json
[
  {
    "type": "dict_type",
    "loc": ["steps", 0, "parameters", "text_search_organism"],
    "msg": "Input should be an object",
    "input": ["Aedes aegypti LVP_AGWG"]
  }
]
```"""

APP_MISSING = (
    '{"ok": false, "code": "VALIDATION_ERROR", '
    '"message": "Missing required parameters: document_type", '
    '"details": {"errors": [{"context": {"recordType": "transcript", '
    '"searchName": "GenesByText", "missing": ["document_type"]}}]}}'
)

UNKNOWN_KEYS = (
    "One or more planned step parameters reference unknown keys:\n"
    "  - on 'GenesByText': parameter 'document_type' does not exist. "
    "Did you mean: ['text_fields']? "
    "Valid params: ['text_expression', 'text_fields', 'text_search_organism']"
)


def test_decode_pydantic_style_extracts_loc_and_type() -> None:
    errs = decode_errors(PYDANTIC_FAILURE)
    assert len(errs) == 1
    e = errs[0]
    assert e.kind == "type_error"
    assert e.param == "text_search_organism"
    assert e.loc == ["steps", "0", "parameters", "text_search_organism"]
    assert "object" in e.message


def test_decode_app_missing_required_extracts_param_and_search() -> None:
    errs = decode_errors(APP_MISSING)
    missing = [
        (e.kind, e.search_name, e.param) for e in errs if e.kind == "missing_required"
    ]
    assert missing == [("missing_required", "GenesByText", "document_type")]


def test_decode_unknown_keys_extracts_param_and_search() -> None:
    errs = decode_errors(UNKNOWN_KEYS)
    unknown = [
        (e.kind, e.search_name, e.param) for e in errs if e.kind == "unknown_param"
    ]
    assert unknown == [("unknown_param", "GenesByText", "document_type")]


def test_decode_garbage_never_raises() -> None:
    assert decode_errors("not json at all, just prose") == []
    assert decode_errors("") == []


def test_chunk_parses_envelope_fields() -> None:
    c = Chunk.model_validate(
        {
            "type": "tool-approval-request",
            "approvalId": "call_x",
            "toolCallId": "call_x",
        }
    )
    assert c.type == "tool-approval-request"
    assert c.tool_call_id == "call_x"


def test_a_retried_call_returned_nothing_the_capture_reads() -> None:
    request = CapturedModelRequest.model_validate(
        {
            "messages": [
                {
                    "parts": [
                        {
                            "part_kind": "tool-return",
                            "tool_call_id": "c1",
                            "content": "Name another search.",
                            "outcome": "retried",
                        },
                        {
                            "part_kind": "tool-return",
                            "tool_call_id": "c2",
                            "content": {"count": 132},
                            "outcome": "success",
                        },
                    ]
                }
            ]
        }
    )

    assert request.tool_returns() == {"c2": {"count": 132}}


def test_captured_request_accepts_null_tool_call_id_on_tool_availability_delta() -> (
    None
):
    request = CapturedModelRequest.model_validate(
        {
            "messages": [
                {
                    "parts": [
                        {
                            "part_kind": "tool-return",
                            "tool_call_id": "c1",
                            "content": {"ok": True},
                            "outcome": "success",
                        },
                        {
                            "part_kind": "tool-availability-delta",
                            "tool_call_id": None,
                            "tools_added": ["clear_strategy", "map_orthologs"],
                        },
                    ]
                }
            ]
        }
    )

    assert request.tool_returns() == {"c1": {"ok": True}}
