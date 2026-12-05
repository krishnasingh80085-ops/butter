"""Domain models shared across the pipeline."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Competitor:
    name: str
    aliases: list[str] = field(default_factory=list)
    domains: list[str] = field(default_factory=list)

    def all_names(self) -> list[str]:
        return [self.name, *self.aliases]


@dataclass
class Prompt:
    id: str
    text: str
    tags: list[str] = field(default_factory=list)
    intent: str = "commercial"  # commercial | informational | comparative | navigational


@dataclass
class BrandProject:
    id: str
    name: str
    website: str = ""
    description: str = ""
    industry: str = ""
    aliases: list[str] = field(default_factory=list)
    domains: list[str] = field(default_factory=list)
    competitors: list[Competitor] = field(default_factory=list)
    prompts: list[Prompt] = field(default_factory=list)
    providers: dict[str, dict[str, Any]] = field(default_factory=dict)

    def all_brand_names(self) -> list[str]:
        return [self.name, *self.aliases]

    def brand_domains(self) -> set[str]:
        doms = set(self.domains)
        if self.website:
            doms.add(strip_scheme(self.website))
        return {d.lower().removeprefix("www.") for d in doms if d}

    def competitor_domains(self) -> set[str]:
        out: set[str] = set()
        for c in self.competitors:
            for d in c.domains:
                if d:
                    out.add(d.lower().removeprefix("www."))
        return out


def strip_scheme(url: str) -> str:
    u = url.strip().lower()
    for prefix in ("https://", "http://"):
        if u.startswith(prefix):
            u = u[len(prefix):]
    return u.split("/")[0].removeprefix("www.")


@dataclass
class ProviderResponse:
    text: str
    citations: list[str]
    model: str
    provider: str
    raw: dict[str, Any] = field(default_factory=dict)
    latency_ms: int = 0
    error: str | None = None


@dataclass
class AnswerAnalysis:
    brand_mentioned: bool
    brand_position: int | None  # 1-based among brand+competitors, None if absent
    brand_sentiment: str  # positive | neutral | negative
    mentions: list[dict[str, Any]]  # {entity, is_brand, position, count, sentiment, snippet}
    citations: list[dict[str, Any]]  # {url, domain, category, is_brand}
