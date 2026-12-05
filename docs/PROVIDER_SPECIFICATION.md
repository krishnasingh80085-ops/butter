# Butter — Provider specification

A provider implements the `Provider` ABC (`providers/base.py`): `name`, `key_env`,
`requires_key`, `category` (`api` | `scraped` | `local`), `default_model()`,
`api_key()`, `available()` (true when no key required or key present), `query(...)`
-> `ProviderResponse`, `config_summary()`.

`ProviderResponse` = text + citations + model + provider + raw dict + latency + error.

Rules:

- A provider is only called when configured in `butter.json` AND its key is present.
- `category` marks whether it's a model API, a scraped consumer SERP, or local.
- Never represent a model-API response as the consumer-facing surface of that AI
  product — targets stay distinct and are never averaged away.
- Cost: each adapter carries an `approx_cost_per_request` class attr.
- Errors normalize to `ProviderResponse(error=...)`, never raise.

Adapters (built/planned): `mock` (deterministic fixture), `perplexity`,
`anthropic`, `openai_compat` (OpenAI/DeepSeek/Groq/Ollama/OpenRouter via
`/chat/completions`), `gemini`, `openrouter`, `groq`, `ollama` (local, no key),
`dataforseo` (scraped SERP / AI Overview), `searchapi`, `brightdata`.

Live adapters are fixture-tested (recorded responses); live smoke tests run only
when keys and budget allow.
