"""Tier preset registry - maps (assistant, provider, tier) to per-role configs.

Each cloud provider's tiers are derived from the ranks of its catalog entries,
and auto-populate an assistant's roles with a model and a reasoning effort. The frontend fetches these via
``GET /api/v1/tiers`` so it never hardcodes model assignments, and each agent
applies the configured tier beneath an explicit per-role user pick.

A preset names the roles of the assistant it belongs to; a role a preset omits
falls back to that agent's compile-time model.
"""

from dataclasses import dataclass
from typing import Final, Literal

from assistant_core.platform.pydantic_base import CamelModel
from assistant_core.platform.types import ModelProvider, ReasoningEffort, TierName
from pydantic import ConfigDict

from strategist.domain.provider_keys import KEYABLE_PROVIDERS, KeyableProvider
from strategist.platform.config import get_settings
from strategist.platform.identity import AUDIT_ASSISTANT_ID, STRATEGIST_ASSISTANT_ID
from strategist.platform.model_catalog import (
    EXPLORE_MODELS,
    get_model_catalog,
    provider_default,
)
from strategist.platform.model_entry import (
    ModelEntry,
    TierRank,
    validate_lineup,
)

__all__ = [
    "AUDITOR_ROLE",
    "AUDIT_ROLES",
    "EXPLORE_ROLE",
    "KNOWN_ROLES",
    "OWN_KEY_TIER_PRESETS",
    "REVIEW_ROLE",
    "TIER_PRESETS",
    "PhaseTierConfig",
    "PlanExecutePair",
    "TierPreset",
    "deployment_role_config",
    "derive_tiers",
    "explore_config",
    "get_tier_preset",
    "plan_execute_pairs",
    "resolve_phase_tier_config",
    "resolve_plan_execute_pair",
    "role_model",
    "tier_model",
]


class PhaseTierConfig(CamelModel):
    """Model + reasoning effort for a single role."""

    model_config = ConfigDict(frozen=True, protected_namespaces=())

    model_id: str
    reasoning_effort: ReasoningEffort


class TierPreset(CamelModel):
    """One assistant's roles, each with the model and effort this tier runs it on."""

    model_config = ConfigDict(frozen=True)

    roles: dict[str, PhaseTierConfig]

    def for_role(self, role: str) -> PhaseTierConfig | None:
        """The config this preset carries for ``role``, or ``None`` when the
        preset does not cover it."""
        return self.roles.get(role)


class PlanExecutePair(CamelModel):
    """Per-provider planner (balanced) and executor (fast) model pair."""

    model_config = ConfigDict(frozen=True)

    planner: PhaseTierConfig
    executor: PhaseTierConfig


@dataclass(frozen=True)
class _Tier:
    """The two models one tier runs: the one that reasons, and the cheaper one."""

    thinker: PhaseTierConfig
    worker: PhaseTierConfig


type _Pick = Literal[TierRank, "default"]
type _Slot = tuple[_Pick, ReasoningEffort]

_RANKS_DOWN: tuple[TierRank, ...] = ("flagship", "standard", "small")

# The thinker slot, then the worker slot, of each tier.
_SHAPES: dict[TierName, tuple[_Slot, _Slot]] = {
    "quality": (("flagship", "high"), ("standard", "medium")),
    "balanced": (("standard", "medium"), ("small", "medium")),
    "default": (("default", "medium"), ("default", "medium")),
    "fast": (("small", "low"), ("small", "low")),
}


def _model_at(
    entries: tuple[ModelEntry, ...], provider: ModelProvider, pick: _Pick
) -> str:
    """The provider's entry at ``pick``, or at the next rank down it has.

    A validated lineup holds a small entry, so the search always ends.
    """
    if pick == "default":
        return provider_default(provider, entries).id
    return next(
        entry.id
        for rank in _RANKS_DOWN[_RANKS_DOWN.index(pick) :]
        for entry in entries
        if entry.provider == provider and entry.rank == rank
    )


def derive_tiers(
    entries: tuple[ModelEntry, ...], provider: ModelProvider
) -> dict[TierName, _Tier]:
    """The provider's tiers, read from the ranks of its catalog entries.

    A tier whose two slots land on one model runs it at the thinker's effort.

    :raises ValueError: If the entries break a rule of ``validate_lineup``.
    """
    validate_lineup(entries)
    tiers: dict[TierName, _Tier] = {}
    for name, ((think_pick, think_effort), (work_pick, work_effort)) in _SHAPES.items():
        thinker = PhaseTierConfig(
            model_id=_model_at(entries, provider, think_pick),
            reasoning_effort=think_effort,
        )
        worker_id = _model_at(entries, provider, work_pick)
        worker = (
            thinker
            if worker_id == thinker.model_id
            else PhaseTierConfig(model_id=worker_id, reasoning_effort=work_effort)
        )
        tiers[name] = _Tier(thinker=thinker, worker=worker)
    return tiers


_DEPLOYMENT_PAYS = tuple(e for e in get_model_catalog() if e.deployment_may_pay)

_BY_PROVIDER: dict[KeyableProvider, dict[TierName, _Tier]] = {
    provider: derive_tiers(_DEPLOYMENT_PAYS, provider) for provider in KEYABLE_PROVIDERS
}

_OWN_KEY_BY_PROVIDER: dict[KeyableProvider, dict[TierName, _Tier]] = {
    provider: derive_tiers(get_model_catalog(), provider)
    for provider in KEYABLE_PROVIDERS
}


EXPLORE_ROLE: Final = "explore"


def explore_config(
    provider: KeyableProvider, name: TierName, tier: _Tier
) -> PhaseTierConfig:
    return PhaseTierConfig(
        model_id=EXPLORE_MODELS[provider][name],
        reasoning_effort=tier.thinker.reasoning_effort,
    )


def _strategist_preset(
    provider: KeyableProvider, name: TierName, tier: _Tier
) -> TierPreset:
    return TierPreset(roles={EXPLORE_ROLE: explore_config(provider, name, tier)})


AUDITOR_ROLE = "auditor"
REVIEW_ROLE = "audit_review"
AUDIT_ROLES: frozenset[str] = frozenset({AUDITOR_ROLE, REVIEW_ROLE})


def _audit_preset(tier: _Tier) -> TierPreset:
    return TierPreset(roles={AUDITOR_ROLE: tier.thinker, REVIEW_ROLE: tier.worker})


type _Presets = dict[str, dict[ModelProvider, dict[TierName, TierPreset]]]


def _presets(by_provider: dict[KeyableProvider, dict[TierName, _Tier]]) -> _Presets:
    return {
        STRATEGIST_ASSISTANT_ID: {
            provider: {
                name: _strategist_preset(provider, name, tier)
                for name, tier in tiers.items()
            }
            for provider, tiers in by_provider.items()
        },
        AUDIT_ASSISTANT_ID: {
            provider: {name: _audit_preset(tier) for name, tier in tiers.items()}
            for provider, tiers in by_provider.items()
        },
    }


# The presets a turn the deployment pays for runs, and the server's own default.
TIER_PRESETS: _Presets = _presets(_BY_PROVIDER)

# The presets a researcher's own key for the provider runs.
OWN_KEY_TIER_PRESETS: _Presets = _presets(_OWN_KEY_BY_PROVIDER)

# Every role a request may pin a model for. The audit roles run on their tier
# alone, so the chat boundary refuses a pick for either of them.
KNOWN_ROLES: frozenset[str] = (
    frozenset(
        role
        for by_provider in TIER_PRESETS.values()
        for by_tier in by_provider.values()
        for preset in by_tier.values()
        for role in preset.roles
    )
    - AUDIT_ROLES
)


def get_tier_preset(
    assistant_id: str,
    provider: ModelProvider,
    tier: TierName,
) -> TierPreset | None:
    """The preset for ``(assistant_id, provider, tier)``, or ``None`` when
    unconfigured.

    ``custom`` is deliberately unconfigured: it means the user pinned models
    per role, so there is no preset to apply.
    """
    return TIER_PRESETS.get(assistant_id, {}).get(provider, {}).get(tier)


def resolve_phase_tier_config(
    assistant_id: str,
    provider: ModelProvider,
    tier: TierName,
    role: str,
) -> PhaseTierConfig | None:
    """The configured model + effort for one role, or ``None`` when the tier
    does not cover this assistant, this provider or this role (caller falls
    back to the agent's own model)."""
    preset = get_tier_preset(assistant_id, provider, tier)
    if preset is None:
        return None
    return preset.for_role(role)


def tier_model(
    assistant_id: str,
    provider: ModelProvider,
    tier: TierName,
    role: str,
    *,
    compile_time: str,
) -> str:
    config = resolve_phase_tier_config(assistant_id, provider, tier, role)
    return compile_time if config is None else config.model_id


def deployment_role_config(assistant_id: str, role: str) -> PhaseTierConfig | None:
    settings = get_settings()
    return resolve_phase_tier_config(
        assistant_id, settings.default_provider, settings.default_tier, role
    )


def role_model(assistant_id: str, role: str, *, compile_time: str) -> str:
    settings = get_settings()
    return tier_model(
        assistant_id,
        settings.default_provider,
        settings.default_tier,
        role,
        compile_time=compile_time,
    )


def plan_execute_pairs(
    *, own_key: bool = False
) -> dict[ModelProvider, PlanExecutePair]:
    """Return each keyable provider's balanced planner + fast executor model pair."""
    source = _OWN_KEY_BY_PROVIDER if own_key else _BY_PROVIDER
    return {
        provider: PlanExecutePair(
            planner=tiers["balanced"].thinker,
            executor=tiers["balanced"].worker,
        )
        for provider, tiers in source.items()
    }


def resolve_plan_execute_pair(
    provider: ModelProvider | None = None,
    *,
    own_key: bool = False,
) -> PlanExecutePair:
    """Resolve the active Plan & execute pair for ``provider`` (or deployment default)."""
    pairs = plan_execute_pairs(own_key=own_key)
    if provider is not None and provider in pairs:
        return pairs[provider]
    default_provider = get_settings().default_provider
    if default_provider in pairs:
        return pairs[default_provider]
    return pairs["openai"]
