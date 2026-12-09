"""Local Ollama model catalog entries loaded from ollama_models.yaml."""

import yaml
from pydantic import BaseModel, ConfigDict

from strategist.platform.model_entry import ModelEntry
from strategist.platform.paths import REPO_ROOT


class _OllamaYamlItem(BaseModel):
    """One model entry in the local-model YAML file."""

    model_config = ConfigDict(extra="ignore")

    model: str = ""
    name: str = ""
    thinking: bool = False
    context_size: int = 0


class _OllamaYamlConfig(BaseModel):
    """Top level of the local-model YAML file."""

    model_config = ConfigDict(extra="ignore")

    models: list[_OllamaYamlItem] = []


def load_ollama_models() -> tuple[ModelEntry, ...]:
    """Load local model entries from the YAML file. Return empty when absent."""
    path = REPO_ROOT / "ollama_models.yaml"
    if not path.is_file():
        return ()

    with path.open() as f:
        data = yaml.safe_load(f)

    if not data:
        return ()

    config = _OllamaYamlConfig.model_validate(data)
    entries: list[ModelEntry] = []
    seen: set[str] = set()
    for item in config.models:
        if not item.model or item.model in seen:
            continue
        entries.append(
            ModelEntry.entry(
                id=f"ollama:{item.model}",
                name=f"{item.name or item.model} (local)",
                supports_reasoning=item.thinking,
                context_size=item.context_size,
                rank="standard" if entries else "small",
                deployment_may_pay=True,
            )
        )
        seen.add(item.model)

    return tuple(entries)
