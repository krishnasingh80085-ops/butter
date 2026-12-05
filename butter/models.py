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


# --- engine 01 / 03 / 05 / 06 / 07 contracts ------------------------------- #

@dataclass
class Target:
    """One engine:provider[:model] a measurement runs against. Never averaged away."""
    engine: str          # chatgpt | claude | gemini | perplexity | ai_overview | ai_mode | copilot | grok | local
    provider: str        # openai | anthropic | google | perplexity | dataforseo | brightdata | searchapi | ollama | mock
    model: str = ""
    online: bool = True

    def key(self) -> str:
        return f"{self.engine}:{self.provider}" + (f":{self.model}" if self.model else "")


@dataclass
class Entity:
    id: str
    name: str
    kind: str = "organization"  # organization | person | product | place | brand
    same_as: list[str] = field(default_factory=list)  # Schema.org sameAs URLs


@dataclass
class EntityRelationship:
    subject: str
    predicate: str  # sameAs | offers | founder | parentOf | competitor | author
    object: str


@dataclass
class Source:
    url: str
    domain: str
    category: str = "other"  # own | competitor | social | review | institutional | google | other
    authority_score: float | None = None


@dataclass
class Recommendation:
    """An evidence-backed optimization opportunity (Engine 06)."""
    id: str
    kind: str          # content | technical | entity | schema | citation | ax
    title: str
    problem: str
    evidence: list[dict[str, Any]] = field(default_factory=list)
    proposed_change: str = ""
    expected_outcome: str = ""
    confidence: float = 0.5
    difficulty: str = "medium"  # low | medium | high
    status: str = "proposed"    # proposed | approved | applied | verified | rejected


@dataclass
class Action:
    """A concrete, approval-gated change (Engine 07)."""
    id: str
    title: str
    recommendation_id: str | None = None
    diff: dict[str, Any] = field(default_factory=dict)
    status: str = "proposed"  # proposed | approved | applied | verified | rejected | rolled_back
    approved_by: str | None = None


@dataclass
class Experiment:
    """A pre-registered measurement experiment (Engine 05)."""
    id: str
    title: str
    hypothesis: str
    metric: str
    baseline_start: str | None = None
    baseline_end: str | None = None
    run_start: str | None = None
    run_end: str | None = None
    control: dict[str, Any] = field(default_factory=dict)
    status: str = "preregistered"  # preregistered | running | completed
    preregistered_at: str | None = None


@dataclass
class Schedule:
    """A recurring measurement cadence (Engine 08 automation)."""
    id: str
    cadence: str = "weekly"  # hourly | daily | weekly
    target_ids: list[str] = field(default_factory=list)
    draws: int = 1
    enabled: bool = True
