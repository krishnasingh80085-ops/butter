"""Provider registry. Resolves a project's provider config into instances."""
from __future__ import annotations

from ..models import BrandProject
from .anthropic import AnthropicProvider
from .base import Provider
from .mock import MockProvider
from .openai_compat import OpenAICompatProvider
from .perplexity import PerplexityProvider

PROVIDER_TYPES: dict[str, type[Provider]] = {
    "mock": MockProvider,
    "openai_compat": OpenAICompatProvider,
    "openai": OpenAICompatProvider,
    "anthropic": AnthropicProvider,
    "perplexity": PerplexityProvider,
}


def build_providers(project: BrandProject, only: list[str] | None = None) -> dict[str, Provider]:
    """Instantiate every provider the project explicitly configures.

    `only` optionally restricts to the named subset (used by the CLI --provider).
    Falls back to a single mock provider when nothing is configured.
    """
    configured = project.providers or {}
    if not configured:
        configured = {"mock": {"type": "mock"}}

    out: dict[str, Provider] = {}
    for name, cfg in configured.items():
        if only and name not in only:
            continue
        cfg = dict(cfg or {})
        ptype = cfg.pop("type", name)
        cls = PROVIDER_TYPES.get(ptype)
        if cls is None:
            raise ValueError(f"unknown provider type '{ptype}' for '{name}'")
        if ptype == "mock" or cls is MockProvider:
            out[name] = MockProvider(project=project, **cfg)
        else:
            out[name] = cls(**cfg)
    if not out:
        out["mock"] = MockProvider(project=project)
    return out


def provider_matrix(project: BrandProject) -> list[dict]:
    """Describe configured providers without making network calls."""
    return [p.config_summary() for p in build_providers(project).values()]
