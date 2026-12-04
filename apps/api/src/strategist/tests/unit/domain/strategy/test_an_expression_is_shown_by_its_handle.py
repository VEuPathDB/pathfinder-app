from __future__ import annotations

from pydantic import TypeAdapter
from veupathdb.domain.parameters import NumberValue, StringValue
from veupathdb_mcp.catalog import PhyleticPattern

from strategist.domain.strategy.expression_handles import (
    expression_handle,
    stated_text,
    stated_values,
)
from strategist.domain.strategy.operational_spec import Criterion, OperationalSpec
from strategist.tests._support.bound_values import bound

_EXPRESSION = " OR ".join(f"pfal={k} AND tgon>={k + 1}" for k in range(400))
_HELD = "APIC>=1T AND MAMM=0T"
_ADAPTER: TypeAdapter[PhyleticPattern] = TypeAdapter(PhyleticPattern)
_PATTERN = _ADAPTER.validate_python(
    {"kind": "count", "of": {"kind": "codes", "codes": ["APIC"]}, "condition": "absent"}
)


def _spec() -> OperationalSpec:
    return OperationalSpec(
        criteria=[
            Criterion(
                id="c_groups",
                text="groups",
                search_name="GroupsByPhyleticPattern",
                resolved_params=bound(
                    {"phyletic_expression": StringValue(value=_HELD)}
                ),
            )
        ]
    )


def test_a_handle_names_its_expression_by_content() -> None:
    handle = expression_handle(_EXPRESSION)

    assert (handle.startswith("expr:"), len(handle), handle) == (
        True,
        17,
        expression_handle(str(_EXPRESSION)),
    )
    assert expression_handle(_HELD) != handle


def test_an_expression_is_shown_by_its_handle_and_any_other_value_as_stated() -> None:
    shown = stated_values(
        {
            "phyletic_expression": StringValue(value=_EXPRESSION),
            "min_count": NumberValue(value=2),
        }
    )

    assert shown == {
        "phyletic_expression": expression_handle(_EXPRESSION),
        "min_count": 2,
    }
    assert stated_text(
        "phyletic_expression", StringValue(value=_HELD)
    ) == expression_handle(_HELD)
