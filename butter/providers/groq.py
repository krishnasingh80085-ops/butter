"""Groq provider. OpenAI-compatible API, very fast inference."""
from __future__ import annotations

from .openai_compat import OpenAICompatProvider


class GroqProvider(OpenAICompatProvider):
    name = "groq"
    key_env = "GROQ_API_KEY"
    category = "api"
    approx_cost_per_request = 0.0002  # llama-3.3-70b-versatile

    def default_model(self) -> str:
        return "llama-3.3-70b-versatile"

    def __init__(self, model: str | None = None, base_url: str | None = None,
                 key_env: str | None = None, **kwargs):
        base_url = base_url or "https://api.groq.com/openai/v1"
        super().__init__(model=model, base_url=base_url, key_env=key_env, **kwargs)
