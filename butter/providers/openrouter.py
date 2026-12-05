"""OpenRouter provider. OpenAI-compatible chat completions at a different base URL.

OpenRouter speaks the standard /chat/completions contract; we only override the
base URL, key env, default model and cost metadata.
"""
from __future__ import annotations

from .openai_compat import OpenAICompatProvider


class OpenRouterProvider(OpenAICompatProvider):
    name = "openrouter"
    key_env = "OPENROUTER_API_KEY"
    category = "api"
    approx_cost_per_request = 0.0005  # openai/gpt-4o-mini via OpenRouter

    def default_model(self) -> str:
        return "openai/gpt-4o-mini"

    def __init__(self, model: str | None = None, base_url: str | None = None,
                 key_env: str | None = None, **kwargs):
        base_url = base_url or "https://openrouter.ai/api/v1"
        super().__init__(model=model, base_url=base_url, key_env=key_env, **kwargs)
