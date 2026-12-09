"""The lineup's invariants: one smallest and one default per provider, and the
flags and prices each entry records."""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime, time
from decimal import Decimal
from typing import cast

import pytest
from assistant_core.cost import cost_for_run
from assistant_core.platform.types import ModelProvider
from assistant_core.pricing import lookup_per_mtok_prices
from pydantic_ai.usage import RunUsage

from strategist.platform.model_catalog import (
    DEFAULT_MODEL_ID,
    PRICES_AS_OF,
    deployment_may_pay,
    get_model_catalog,
    get_model_entry,
    get_smallest_model,
    provider_default,
)
from strategist.platform.model_entry import (
    CatalogMeter,
    LongPromptPrices,
    ModelEntry,
    validate_lineup,
)

_CLOUD: tuple[ModelProvider, ...] = ("openai", "anthropic", "google")


def test_every_provider_has_exactly_one_small_entry() -> None:
    counts = Counter(e.provider for e in get_model_catalog() if e.rank == "small")

    assert {p: counts[p] for p in (*_CLOUD, "mock")} == {
        "openai": 1,
        "anthropic": 1,
        "google": 1,
        "mock": 1,
    }


def test_every_cloud_provider_has_exactly_one_default_entry() -> None:
    counts = Counter(e.provider for e in get_model_catalog() if e.is_provider_default)

    assert {p: counts[p] for p in _CLOUD} == {"openai": 1, "anthropic": 1, "google": 1}


def _lineup(*specs: tuple[str, str, bool]) -> tuple[ModelEntry, ...]:
    return tuple(
        ModelEntry.entry(
            id=f"openai:{name}",
            name=name,
            rank=rank,
            is_provider_default=d,
            deployment_may_pay=True,
        )
        for name, rank, d in specs
    )


def test_a_lineup_with_one_default_and_one_small_entry_is_kept() -> None:
    lineup = _lineup(("big", "flagship", False), ("tiny", "small", True))

    assert validate_lineup(lineup) == lineup


@pytest.mark.parametrize(
    ("specs", "rule"),
    [
        ((("a", "standard", False), ("b", "small", False)), "0 default"),
        ((("a", "standard", True), ("b", "small", True)), "2 default"),
        ((("a", "standard", True),), "0 small"),
        (
            (("a", "standard", True), ("b", "standard", False), ("c", "small", False)),
            "rank 'standard' twice",
        ),
    ],
)
def test_a_lineup_that_breaks_a_rule_is_refused(
    specs: tuple[tuple[str, str, bool], ...], rule: str
) -> None:
    with pytest.raises(ValueError, match=rule):
        validate_lineup(_lineup(*specs))


def test_unranked_entries_beside_a_full_lineup_are_kept() -> None:
    lineup = _lineup(
        ("big", "flagship", False),
        ("mid", "standard", True),
        ("tiny", "small", False),
        ("newer", "unranked", False),
        ("dearer", "unranked", False),
    )

    assert validate_lineup(lineup) == lineup


def test_an_unranked_entry_is_never_the_provider_default() -> None:
    with pytest.raises(ValueError, match="is never its provider"):
        ModelEntry.entry(
            id="openai:newer", name="newer", rank="unranked", is_provider_default=True
        )


def test_the_default_model_is_the_openai_default_entry() -> None:
    assert provider_default("openai").id == DEFAULT_MODEL_ID
    assert DEFAULT_MODEL_ID == "openai:gpt-6-luna"


def test_the_lineup_names_the_decided_ids_and_ranks() -> None:
    lineup = {e.id: e.rank for e in get_model_catalog() if e.provider in _CLOUD}

    assert lineup == {
        "openai:gpt-6-luna": "small",
        "openai:gpt-6.1-terra": "standard",
        "openai:gpt-6.2-sol": "flagship",
        "openai:gpt-6.2-astra": "unranked",
        "anthropic:claude-opus-5-5": "flagship",
        "anthropic:claude-sonnet-5-5": "standard",
        "anthropic:claude-haiku-5-5": "small",
        "google:gemini-3.8-flash": "standard",
        "google:gemini-3.5-flash-lite": "small",
        "anthropic:claude-fable-5-1": "unranked",
        "google:gemini-4-neon": "flagship",
        "google:gemini-4-hydrogen": "unranked",
        "google:gemini-4-carbon": "unranked",
    }


@pytest.mark.parametrize(
    ("model_id", "prices"),
    [
        ("openai:gpt-6-luna", (0.10, 0.01, 0.50)),
        ("openai:gpt-6.1-terra", (1.00, 0.05, 5.00)),
        ("openai:gpt-6.2-sol", (2.00, 0.10, 10.00)),
        ("openai:gpt-6.2-astra", (8.00, 0.40, 40.00)),
        ("anthropic:claude-opus-5-5", (4.00, 0.20, 20.00)),
        ("anthropic:claude-sonnet-5-5", (2.00, 0.10, 10.00)),
        ("anthropic:claude-haiku-5-5", (0.10, 0.01, 0.50)),
        ("google:gemini-3.8-flash", (0.75, 0.075, 3.75)),
        ("google:gemini-3.5-flash-lite", (0.30, 0.03, 2.50)),
        ("anthropic:claude-fable-5-1", (10.00, 0.25, 50.00)),
        ("google:gemini-4-neon", (3.00, 0.15, 15.00)),
        ("google:gemini-4-hydrogen", (1.50, 0.075, 7.50)),
        ("google:gemini-4-carbon", (4.00, 0.20, 20.00)),
    ],
)
def test_an_entry_records_the_price_its_provider_publishes(
    model_id: str, prices: tuple[float, float, float]
) -> None:
    entry = get_model_entry(model_id)

    assert entry is not None
    assert (entry.input_price, entry.cached_input_price, entry.output_price) == prices


@pytest.mark.parametrize(
    "entry",
    [e for e in get_model_catalog() if e.provider in _CLOUD and e.meter is None],
    ids=lambda e: e.id,
)
def test_the_price_snapshot_meters_every_cloud_entry_the_catalog_does_not(
    entry: ModelEntry,
) -> None:
    """A model the snapshot does not know costs nothing in the spend meter."""
    snapshot = lookup_per_mtok_prices(
        entry.provider,
        entry.model_name,
        at=datetime.combine(PRICES_AS_OF, time(12), UTC),
    )

    assert (snapshot.input_, snapshot.output) == (
        entry.input_price,
        entry.output_price,
    )


@pytest.mark.parametrize(
    "entry",
    [e for e in get_model_catalog() if e.provider in _CLOUD],
    ids=lambda e: e.id,
)
def test_the_spend_meter_charges_a_run_on_every_cloud_entry(entry: ModelEntry) -> None:
    """1000 input and 100 output tokens cost a non-zero amount at today's price."""
    snapshot = lookup_per_mtok_prices(entry.provider, entry.model_name)
    cost = cost_for_run(
        usage=RunUsage(input_tokens=1000, output_tokens=100),
        model_name=entry.model_name,
        provider_name=entry.provider,
        provider_url=None,
    )

    assert snapshot.input_ is not None
    assert snapshot.output is not None
    expected = (1000 * snapshot.input_ + 100 * snapshot.output) / 1_000_000
    assert expected > 0
    assert float(cost) == pytest.approx(expected)


@pytest.mark.parametrize("provider", _CLOUD)
def test_get_smallest_model_returns_the_small_entry(provider: ModelProvider) -> None:
    entry = get_smallest_model(provider)

    assert (entry.provider, entry.rank) == (provider, "small")


def test_the_title_the_compactor_and_the_key_check_run_on_the_decided_small_entries() -> (
    None
):
    assert {p: get_smallest_model(p).id for p in _CLOUD} == {
        "openai": "openai:gpt-6-luna",
        "anthropic": "anthropic:claude-haiku-5-5",
        "google": "google:gemini-3.5-flash-lite",
    }


def test_get_smallest_model_raises_for_unknown_provider() -> None:
    # The literal type admits no unknown provider, so the cast names one.
    bogus_provider = cast("ModelProvider", "nonexistent")
    with pytest.raises(LookupError):
        get_smallest_model(bogus_provider)


def test_provider_default_raises_for_a_provider_without_one() -> None:
    with pytest.raises(LookupError):
        provider_default("mock")


# The measured answer of each provider to one 1x1 PNG and one one-page PDF
# (docs/knowledge/decisions/an-attachment-is-a-file-part-the-model-can-read.md).
_READS_FILES = {"openai": True, "google": True, "anthropic": True}


@pytest.mark.parametrize(
    "entry",
    [e for e in get_model_catalog() if e.provider in _READS_FILES],
    ids=lambda e: e.id,
)
def test_a_cloud_model_reads_the_files_its_provider_was_measured_to_read(
    entry: ModelEntry,
) -> None:
    expected = _READS_FILES[entry.provider]
    assert (entry.supports_images, entry.supports_documents) == (expected, expected)


def test_the_mock_reads_no_file() -> None:
    mock = get_model_entry("mock:deterministic")
    assert mock is not None
    assert (mock.supports_images, mock.supports_documents) == (False, False)


def test_only_a_researchers_key_pays_for_opus_fable_and_astra() -> None:
    paid = {
        e.id: e.deployment_may_pay for e in get_model_catalog() if e.provider in _CLOUD
    }

    assert paid == {
        "openai:gpt-6-luna": True,
        "openai:gpt-6.1-terra": True,
        "openai:gpt-6.2-sol": True,
        "openai:gpt-6.2-astra": False,
        "anthropic:claude-opus-5-5": False,
        "anthropic:claude-sonnet-5-5": True,
        "anthropic:claude-haiku-5-5": True,
        "google:gemini-3.8-flash": True,
        "google:gemini-3.5-flash-lite": True,
        "anthropic:claude-fable-5-1": False,
        "google:gemini-4-neon": True,
        "google:gemini-4-hydrogen": True,
        "google:gemini-4-carbon": False,
    }


def test_every_claude_entry_holds_the_measured_window() -> None:
    windows = {
        e.id: e.context_size for e in get_model_catalog() if e.provider == "anthropic"
    }

    assert set(windows.values()) == {1_000_000}


def test_a_lineup_whose_default_only_a_researchers_key_runs_is_refused() -> None:
    lineup = (
        ModelEntry.entry(
            id="openai:big",
            name="big",
            rank="flagship",
            is_provider_default=True,
            deployment_may_pay=False,
        ),
        ModelEntry.entry(
            id="openai:tiny", name="tiny", rank="small", deployment_may_pay=True
        ),
    )

    with pytest.raises(ValueError, match="the deployment pays for 0 default"):
        validate_lineup(lineup)


def test_the_catalog_prices_meter_a_haiku_run() -> None:
    usage = RunUsage(
        input_tokens=20_000,
        cache_read_tokens=10_000,
        cache_write_tokens=4_000,
        output_tokens=2_000,
    )

    cost = cost_for_run(
        usage=usage,
        model_name="claude-haiku-5-5",
        provider_name="anthropic",
        provider_url="https://api.anthropic.com",
    )

    assert cost == Decimal("0.0022")


def test_a_haiku_prompt_over_100k_tokens_pays_the_long_prompt_prices() -> None:
    cost = cost_for_run(
        usage=RunUsage(input_tokens=150_000, output_tokens=2_000),
        model_name="claude-haiku-5-5",
        provider_name="anthropic",
        provider_url="https://api.anthropic.com",
    )

    assert cost == Decimal("0.08")


@pytest.mark.parametrize(
    ("model_name", "cost"),
    [
        ("gpt-6-luna", Decimal("0.0615")),
        ("gpt-6.1-terra", Decimal("0.615")),
        ("gpt-6.2-sol", Decimal("1.23")),
        ("gpt-6.2-astra", Decimal("4.92")),
    ],
)
def test_an_openai_prompt_over_272k_tokens_pays_the_long_prompt_prices(
    model_name: str, cost: Decimal
) -> None:
    assert (
        cost_for_run(
            usage=RunUsage(input_tokens=300_000, output_tokens=2_000),
            model_name=model_name,
            provider_name="openai",
            provider_url="https://api.openai.com/v1",
        )
        == cost
    )


@pytest.mark.parametrize(
    ("input_tokens", "cost"),
    [
        (272_000, Decimal("0.0282")),
        (272_001, Decimal("0.0559002")),
    ],
)
def test_a_luna_prompt_pays_the_long_prompt_prices_only_above_272k_tokens(
    input_tokens: int, cost: Decimal
) -> None:
    assert (
        cost_for_run(
            usage=RunUsage(input_tokens=input_tokens, output_tokens=2_000),
            model_name="gpt-6-luna",
            provider_name="openai",
            provider_url="https://api.openai.com/v1",
        )
        == cost
    )


@pytest.mark.parametrize(
    ("model_id", "window"),
    [
        ("openai:gpt-6-luna", 1_050_000),
        ("openai:gpt-6.1-terra", 1_050_000),
        ("openai:gpt-6.2-sol", 1_050_000),
        ("openai:gpt-6.2-astra", 1_050_000),
        ("google:gemini-4-neon", 1_048_576),
        ("google:gemini-4-hydrogen", 1_048_576),
        ("google:gemini-4-carbon", 1_048_576),
    ],
)
def test_a_new_entry_holds_its_published_window(model_id: str, window: int) -> None:
    entry = get_model_entry(model_id)
    assert entry is not None
    assert entry.context_size == window


@pytest.mark.parametrize(
    "entry",
    [e for e in get_model_catalog() if e.meter is not None],
    ids=lambda e: e.id,
)
def test_the_runtime_reads_the_catalog_price_of_every_metered_entry(
    entry: ModelEntry,
) -> None:
    prices = lookup_per_mtok_prices(entry.provider, entry.model_name)

    assert (prices.input_, prices.cached_input, prices.output) == (
        entry.input_price,
        entry.cached_input_price,
        entry.output_price,
    )


def test_an_entry_that_does_not_say_the_deployment_pays_is_not_deployment_payable() -> (
    None
):
    entry = ModelEntry.entry(id="openai:new", name="new", rank="small")

    assert entry.deployment_may_pay is False


def test_a_model_the_catalog_does_not_hold_is_not_deployment_payable() -> None:
    assert deployment_may_pay("openai:not-in-the-catalog") is False
    assert deployment_may_pay("anthropic:claude-opus-5-5") is False
    assert deployment_may_pay("anthropic:claude-haiku-5-5") is True


@pytest.mark.parametrize(
    ("model_name", "cost"),
    [
        ("gpt-6-luna", Decimal("0.0125")),
        ("gpt-6.1-terra", Decimal("0.125")),
        ("gpt-6.2-sol", Decimal("0.25")),
        ("gpt-6.2-astra", Decimal(1)),
    ],
)
def test_an_openai_cache_write_pays_a_quarter_over_its_input_price(
    model_name: str, cost: Decimal
) -> None:
    assert (
        cost_for_run(
            usage=RunUsage(input_tokens=100_000, cache_write_tokens=100_000),
            model_name=model_name,
            provider_name="openai",
            provider_url="https://api.openai.com/v1",
        )
        == cost
    )


@pytest.mark.parametrize("long_prompt", [False, True])
def test_a_meter_whose_cache_write_costs_less_than_input_is_refused(
    long_prompt: bool,
) -> None:
    cheap = 0.05 if not long_prompt else 0.125
    with pytest.raises(ValueError, match="cache write"):
        ModelEntry.entry(
            id="openai:gpt-test",
            name="GPT test",
            description="test entry",
            rank="unranked",
            context_size=1_050_000,
            input_price=0.10,
            cached_input_price=0.01,
            output_price=0.50,
            meter=CatalogMeter(
                cache_write_price=cheap,
                long_prompt=LongPromptPrices(
                    above_tokens=272_000,
                    input_price=0.20,
                    cached_input_price=0.02,
                    cache_write_price=0.05 if long_prompt else 0.25,
                    output_price=0.75,
                ),
            ),
        )
