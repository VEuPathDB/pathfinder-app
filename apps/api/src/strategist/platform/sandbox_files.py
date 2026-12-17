"""Provider file upload, cleanup, and generated-figure downloads for sandboxes."""

from __future__ import annotations

import base64
from collections.abc import Sequence
from typing import Any

from anthropic import AnthropicError
from assistant_core.platform.logging import get_logger
from openai import OpenAIError
from pydantic_ai import UploadedFile
from pydantic_ai.providers.openai import OpenAIProvider

from strategist.domain.code_execution import CodeExecutionImage
from strategist.platform.model_keys import keyed_provider

logger = get_logger(__name__)

_MAX_IMAGE_BYTES = 5 * 1024 * 1024
_MAX_IMAGES = 6


async def upload_sandbox_file(
    model_id: str,
    *,
    filename: str,
    data: bytes,
    media_type: str,
) -> UploadedFile | None:
    """Upload one data file under the turn's active provider key."""
    provider, _ = keyed_provider(model_id)
    if model_id.startswith("openai:") and isinstance(provider, OpenAIProvider):
        created = await provider.client.files.create(
            file=(filename, data, media_type),
            purpose="user_data",
        )
        return UploadedFile(
            file_id=created.id,
            provider_name="openai",
            media_type=media_type,
            identifier=filename,
        )
    if model_id.startswith("anthropic:"):
        client: Any = provider.client
        uploaded = await client.beta.files.upload(file=(filename, data, media_type))
        return UploadedFile(
            file_id=uploaded.id,
            provider_name="anthropic",
            media_type=media_type,
            identifier=filename,
        )
    return None


async def delete_sandbox_files(
    model_id: str,
    uploaded: Sequence[UploadedFile],
) -> list[str]:
    """Delete temporary sandbox files; return any file IDs that could not be removed."""
    if not uploaded:
        return []
    provider, _ = keyed_provider(model_id)
    failed: list[str] = []
    client: Any = provider.client
    for item in uploaded:
        try:
            if item.provider_name == "openai":
                await client.files.delete(item.file_id)
            elif item.provider_name == "anthropic":
                await client.beta.files.delete(item.file_id)
        except (OpenAIError, AnthropicError, OSError) as exc:
            logger.warning(
                "sandbox file cleanup failed",
                file_id=item.file_id,
                provider=item.provider_name,
                error=str(exc),
            )
            failed.append(item.file_id)
    return failed


async def download_anthropic_images(
    model_id: str,
    file_ids: Sequence[str],
) -> tuple[CodeExecutionImage, ...]:
    """Download image files generated inside Anthropic's code sandbox."""
    if not file_ids or not model_id.startswith("anthropic:"):
        return ()
    provider, _ = keyed_provider(model_id)
    client: Any = provider.client
    images: list[CodeExecutionImage] = []
    for file_id in file_ids[:_MAX_IMAGES]:
        try:
            meta = await client.beta.files.retrieve_metadata(file_id)
            mime_type = str(getattr(meta, "mime_type", "") or "")
            if not mime_type.startswith("image/"):
                continue
            size_bytes = int(getattr(meta, "size_bytes", 0) or 0)
            if size_bytes > _MAX_IMAGE_BYTES:
                continue
            response = await client.beta.files.download(file_id)
            raw = await response.read()
            if len(raw) > _MAX_IMAGE_BYTES:
                continue
            encoded = base64.b64encode(raw).decode("ascii")
            filename = str(getattr(meta, "filename", "Generated figure"))
            images.append(
                CodeExecutionImage(
                    data_url=f"data:{mime_type};base64,{encoded}",
                    media_type=mime_type,
                    alt=filename,
                )
            )
        except (AnthropicError, OSError, ValueError) as exc:
            logger.warning(
                "anthropic sandbox image download failed",
                file_id=file_id,
                error=str(exc),
            )
    return tuple(images)


__all__ = [
    "delete_sandbox_files",
    "download_anthropic_images",
    "upload_sandbox_file",
]
