"""The model a call runs on, under the key that pays for it.

A researcher's live key pays for its provider; the deployment pays for the
rest, and only for a model its catalog entry lets it pay for. Every resolved model is guarded, so a provider's error body reaches no
chunk, log or trace, and a key the provider refuses, the researcher's or the
deployment's, is recorded for the turn.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from typing import Any
from weakref import WeakKeyDictionary

import httpx2
from assistant_core.errors import ModelDeclinedError
from assistant_core.models.claude_profiles import ClaudeProvider
from assistant_core.platform.logging import get_logger
from assistant_core.platform.types import ModelProvider, PaidBy
from pydantic import SecretStr
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelAPIError, ModelHTTPError
from pydantic_ai.messages import ModelMessage, ModelRequest, ModelResponse
from pydantic_ai.models import (
    Model,
    ModelRequestParameters,
    StreamedResponse,
    infer_model,
)
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.providers import Provider, infer_provider
from pydantic_ai.providers.google import GoogleProvider
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.settings import ModelSettings

from strategist.domain.provider_keys import (
    KEYABLE_PROVIDERS,
    PROVIDER_NAMES,
    KeyableProvider,
    KeyRefusal,
    NobodyPays,
    ProviderKeyring,
    RefusedKey,
    provider_name,
    provider_of,
)
from strategist.platform.config import get_settings
from strategist.platform.declined import RefusalDetails, declined_text
from strategist.platform.errors import (
    DeploymentKeyRefusedError,
    OwnKeyRequiredError,
    ProviderKeyRefusedError,
    ProviderNotConfiguredError,
    ProviderUnreachableError,
    refused_key_error,
)
from strategist.platform.key_refusals import (
    PROVIDER_ERRORS,
    classify_refusal,
    flagged_content,
    provider_failure,
)
from strategist.platform.model_catalog import deployment_may_pay, get_model_entry

logger = get_logger(__name__)

type ProviderBuilder = Callable[[KeyableProvider, SecretStr], Provider[Any]]
type KeyProbe = Callable[[KeyableProvider, str, SecretStr], Awaitable[None]]

_PROBE_TOKENS = 16
# A provider that asks the caller to wait did not judge the key.
_WAIT_STATUSES = frozenset({408, 429})
_SERVER_ERROR = 500
_PROVIDER_TIMEOUT = httpx2.Timeout(600.0, connect=30.0)
_PROVIDER_LIMITS = httpx2.Limits(max_connections=100, max_keepalive_connections=20)
_provider_clients: WeakKeyDictionary[
    asyncio.AbstractEventLoop, dict[KeyableProvider, httpx2.AsyncClient]
] = WeakKeyDictionary()


def _pooled_http_client(name: KeyableProvider) -> httpx2.AsyncClient | None:
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return None
    bucket = _provider_clients.setdefault(loop, {})
    client = bucket.get(name)
    if client is None or client.is_closed:
        client = httpx2.AsyncClient(
            timeout=_PROVIDER_TIMEOUT,
            limits=_PROVIDER_LIMITS,
        )
        bucket[name] = client
    return client


async def close_provider_clients() -> None:
    """Close pooled provider HTTP clients bound to the running event loop."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    bucket = _provider_clients.pop(loop, {})
    for client in bucket.values():
        if not client.is_closed:
            await client.aclose()


def build_provider(name: KeyableProvider, key: SecretStr) -> Provider[Any]:
    """The provider client that sends ``key``, and no key from the environment."""
    secret = key.get_secret_value()
    http_client = _pooled_http_client(name)
    match name:
        case "openai":
            return OpenAIProvider(api_key=secret, http_client=http_client)
        case "anthropic":
            return ClaudeProvider(api_key=secret, http_client=http_client)
        case "google":
            return GoogleProvider(api_key=secret, http_client=http_client)


@dataclass
class TurnKeys:
    """The keys one turn runs under, and the refusals it met on the way."""

    keyring: ProviderKeyring
    build: ProviderBuilder = build_provider
    refusals: dict[KeyableProvider, KeyRefusal] = field(default_factory=dict)
    deployment_refusals: dict[KeyableProvider, KeyRefusal] = field(default_factory=dict)


_turn_keys: ContextVar[TurnKeys | None] = ContextVar("turn_keys", default=None)


@contextmanager
def attach_keyring(
    keyring: ProviderKeyring, build: ProviderBuilder = build_provider
) -> Iterator[TurnKeys]:
    """Run a turn under ``keyring``. The keys live in this scope and nowhere else."""
    keys = TurnKeys(keyring=keyring, build=build)
    token = _turn_keys.set(keys)
    try:
        yield keys
    finally:
        _turn_keys.reset(token)


def _current() -> TurnKeys:
    return _turn_keys.get() or TurnKeys(keyring=ProviderKeyring())


def turn_refusals() -> dict[KeyableProvider, KeyRefusal]:
    """The keys a provider refused during this turn."""
    return dict(_current().refusals)


def turn_deployment_refusals() -> dict[KeyableProvider, KeyRefusal]:
    """The providers that refused the deployment's key during this turn."""
    return dict(_current().deployment_refusals)


def turn_paid_by(model_id: str) -> PaidBy:
    """Who pays for a call ``keyed_model`` resolves for ``model_id`` in this turn."""
    active = _current().keyring.active
    return PaidBy.USER if model_id.partition(":")[0] in active else PaidBy.DEPLOYMENT


class GuardedModel(WrapperModel):
    """A model whose provider errors carry the status and never the body.

    A refusal of the key is recorded for the turn and raised as the typed
    refusal of whoever pays: the researcher or the deployment.
    """

    _keys: TurnKeys
    _key_provider: KeyableProvider | None
    _paid_by: PaidBy

    def __init__(
        self,
        wrapped: Model,
        *,
        keys: TurnKeys,
        provider: KeyableProvider | None,
        paid_by: PaidBy,
    ) -> None:
        super().__init__(wrapped)
        self._keys = keys
        self._key_provider = provider
        self._paid_by = paid_by

    def _refused(self, provider: KeyableProvider, refusal: KeyRefusal) -> Exception:
        name = PROVIDER_NAMES[provider]
        if self._paid_by is PaidBy.USER:
            self._keys.refusals[provider] = refusal
            return ProviderKeyRefusedError(name, refusal)
        # A deployment model can outlive the turn that built it, so the refusal
        # goes on the turn the call runs in.
        _current().deployment_refusals[provider] = refusal
        return DeploymentKeyRefusedError(name, refusal)

    def _failure(self, error: Exception) -> Exception:
        failure = provider_failure(error)
        refusal = (
            None
            if self._key_provider is None
            else classify_refusal(self._key_provider, failure.status, failure.body)
        )
        # The operator reads what the provider did; the body stays out.
        provider_type, provider_code = failure.kind
        logger.warning(
            "model provider error",
            error_type=type(error).__name__,
            provider_type=provider_type,
            provider_code=provider_code,
            status=failure.status,
            model=self.model_name,
            paid_by=self._paid_by.value,
            refusal=None if refusal is None else refusal.value,
            provider_message=None
            if refusal is not None
            else failure.anthropic_rejection,
        )
        if self._key_provider is not None and refusal is not None:
            return self._refused(self._key_provider, refusal)
        if self._key_provider is not None and flagged_content(
            self._key_provider, failure
        ):
            return ModelDeclinedError(
                declined_text(self.model_name, RefusalDetails()),
                model_id=self.model_name,
            )
        if failure.status is None:
            return ModelAPIError(
                self.model_name,
                f"The provider did not complete the request to {self.model_name}.",
            )
        return ModelHTTPError(failure.status, self.model_name, headers=failure.headers)

    async def request(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
    ) -> ModelResponse:
        try:
            response = await super().request(
                messages, model_settings, model_request_parameters
            )
        except PROVIDER_ERRORS as error:
            failure = self._failure(error)
            prompted = _prompted_after(error, model_request_parameters)
        else:
            return response
        if prompted is not None:
            return await self.request(messages, model_settings, prompted)
        # Raised outside the handler, so the provider's error is not its context.
        raise failure

    @asynccontextmanager
    async def request_stream(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
        run_context: RunContext[Any] | None = None,
    ) -> AsyncIterator[StreamedResponse]:
        opened = False
        try:
            async with super().request_stream(
                messages, model_settings, model_request_parameters, run_context
            ) as response:
                opened = True
                yield response
        except PROVIDER_ERRORS as error:
            failure = self._failure(error)
            prompted = (
                None if opened else _prompted_after(error, model_request_parameters)
            )
        else:
            return
        if prompted is not None:
            async with self.request_stream(
                messages, model_settings, prompted, run_context
            ) as response:
                yield response
            return
        # An error the consumer's loop raised is still handled by its caller, so
        # only suppressing the context keeps it out of the traceback.
        raise failure from None


def _prompted_after(
    error: Exception, parameters: ModelRequestParameters
) -> ModelRequestParameters | None:
    """The same request with its output asked for as prompted JSON, when the
    provider would not compile its strict schema."""
    if (
        parameters.output_mode not in {"auto", "native"}
        or parameters.output_object is None
        or not provider_failure(error).schema_too_large
    ):
        return None
    return replace(parameters, output_mode="prompted", allow_text_output=True)


def _deployment_provider(name: str, keys: TurnKeys) -> Provider[Any]:
    """The deployment's own provider, sending the key its settings hold.

    A provider the deployment holds no key for is refused when it is built.
    """
    settings = get_settings()
    for keyable in KEYABLE_PROVIDERS:
        if keyable == name:
            credential = settings.deployment_credential(keyable)
            if not credential.strip():
                raise ProviderNotConfiguredError(provider_name(keyable))
            return keys.build(keyable, SecretStr(credential))
    return infer_provider(name)


def _users_key(
    provider: ModelProvider, keys: TurnKeys
) -> tuple[KeyableProvider, SecretStr] | None:
    """The researcher's key that pays for ``provider``, or None for the deployment.

    A key refused before or during this turn raises; nothing falls back.
    """
    for refused, refusal in keys.refusals.items():
        if refused == provider:
            raise ProviderKeyRefusedError(provider_name(provider), refusal)
    deployment = get_settings().deployment_providers
    match keys.keyring.statuses().payer(provider, deployment):
        case RefusedKey(refusal=refusal):
            raise refused_key_error(provider_name(provider), refusal)
        case NobodyPays():
            raise ProviderNotConfiguredError(provider_name(provider))
        case _:
            return keys.keyring.keyed(provider)


def keyed_model(model: Model | str) -> Model | str:
    """The model ``model`` names, on the key that pays for it this turn.

    A model already built, and every model of a mock deployment, pass unchanged.
    """
    if isinstance(model, Model) or is_mock_deployment():
        return model
    keys = _current()
    users_key = _users_key(provider_of(model), keys)
    if users_key is None:
        return deployment_model(model, keys)
    keyed, key = users_key
    built = infer_model(model, provider_factory=lambda _: keys.build(keyed, key))
    return GuardedModel(built, keys=keys, provider=keyed, paid_by=PaidBy.USER)


def keyed_provider(model_id: str) -> tuple[Provider[Any], PaidBy]:
    keys = _current()
    users_key = _users_key(provider_of(model_id), keys)
    if users_key is None:
        return deployment_provider(model_id), PaidBy.DEPLOYMENT
    keyed, key = users_key
    return keys.build(keyed, key), PaidBy.USER


def deployment_provider(model_id: str) -> Provider[Any]:
    require_deployment_pays(model_id)
    return _deployment_provider(provider_of(model_id), _current())


def require_deployment_pays(model_id: str) -> None:
    if deployment_may_pay(model_id):
        return
    entry = get_model_entry(model_id)
    raise OwnKeyRequiredError(
        model_id if entry is None else entry.name,
        provider_name(provider_of(model_id)),
    )


def deployment_model(model_id: str, keys: TurnKeys | None = None) -> Model:
    """``model_id`` on the deployment's key, whatever keys the turn holds.

    A model the catalog does not let the deployment pay for is refused before
    any provider is built.
    """
    require_deployment_pays(model_id)
    scope = keys or TurnKeys(keyring=ProviderKeyring(), build=_current().build)
    built = infer_model(
        model_id, provider_factory=lambda name: _deployment_provider(name, scope)
    )
    return GuardedModel(
        built,
        keys=scope,
        provider=_keyable(provider_of(model_id)),
        paid_by=PaidBy.DEPLOYMENT,
    )


def _keyable(provider: ModelProvider) -> KeyableProvider | None:
    return next((keyable for keyable in KEYABLE_PROVIDERS if keyable == provider), None)


def is_mock_deployment() -> bool:
    return get_settings().mock_provider


async def one_generation(model: Model) -> None:
    """One short generation request, which proves authentication and billing."""
    async with model:
        await model.request(
            [ModelRequest.user_text_prompt("ok")],
            {"max_tokens": _PROBE_TOKENS},
            ModelRequestParameters(),
        )


def _probe_failure(provider: KeyableProvider, error: ModelHTTPError) -> Exception:
    """A refusal refuses the key; a wait or an outage judged nothing."""
    name = PROVIDER_NAMES[provider]
    refusal = classify_refusal(provider, error.status_code, error.body)
    if refusal is not None:
        return ProviderKeyRefusedError(name, refusal, status=422)
    if error.status_code in _WAIT_STATUSES or error.status_code >= _SERVER_ERROR:
        return ProviderUnreachableError(name)
    return ProviderKeyRefusedError(name, status=422)


async def probe_key(
    provider: KeyableProvider,
    model_id: str,
    key: SecretStr,
    build: ProviderBuilder = build_provider,
) -> None:
    """Refuse a key the provider does not accept, before anything stores it.

    ``model_id`` is the provider's cheapest model; one short generation proves
    both the key and its credit.
    """
    model = infer_model(model_id, provider_factory=lambda _: build(provider, key))
    name = PROVIDER_NAMES[provider]
    try:
        await one_generation(model)
    except ModelHTTPError as error:
        failure: Exception = _probe_failure(provider, error)
    except ModelAPIError:
        failure = ProviderUnreachableError(name)
    else:
        return
    raise failure
