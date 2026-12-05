"""Ollama local provider. OpenAI-compatible API served at localhost, no key."""
from __future__ import annotations

from .openai_compat import OpenAICompatProvider


class OllamaProvider(OpenAICompatProvider):
    name = "ollama"
    key_env = None
    requires_key = False
    category = "local"
    approx_cost_per_request = 0.0  # runs on your own hardware

    def default_model(self) -> str:
        return "llama3"

    def __init__(self, model: str | None = None, base_url: str | None = None,
                 key_env: str | None = None, **kwargs):
        base_url = base_url or "http://localhost:11434/v1"
        super().__init__(model=model, base_url=base_url, key_env=key_env, **kwargs)
