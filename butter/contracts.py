"""Shared data contracts for the Butter audit pipeline.

Every stage reads and writes plain dicts shaped as below, so the modules stay
independent and can be built in parallel. Do not change these shapes without
updating docs/DECISIONS.md. stdlib only.

Pipeline:
    site_audit.audit_site(domain)            -> SiteAudit
    questions.generate(domain, audit)        -> list[Question]
    proxy.run(questions, domain, backend)    -> ProxyResult
    collect_ai.collect(questions, engines)   -> AIResult
    competitor_profile.profile(domains)      -> list[CompetitorProfile]
    assemble(...)                            -> ReportData
    report_build.build(ReportData, out_dir)  -> {"html": path, "pdf": path|None}
"""
from __future__ import annotations

from typing import Optional, TypedDict


class PageRecord(TypedDict):
    url: str
    status: int
    title: str
    desc: str
    h1_count: int
    h1: str
    words: int
    images: int
    images_missing_alt: int
    schema_types: list[str]
    has_date: bool
    has_author: bool
    tables: int
    issues: list[str]          # e.g. ["thin", "multi_h1", "no_alt", "no_article_schema"]


class SiteAudit(TypedDict):
    domain: str
    pages: list[PageRecord]
    site: dict                 # page_count, images, images_missing_alt, thin_pages,
                               # multi_h1_pages, schema_inventory, sameas,
                               # ready_score (float 0-100), ready_components (dict)


class Question(TypedDict):
    id: str                    # "q01"
    intent: str                # best_lawyer|cost|eligibility|comparison|howto|risk|news|adjacent
    prompt: str


class ProxyHit(TypedDict):
    rank: int
    url: str
    domain: str
    title: str


class ProxyQuestion(TypedDict):
    id: str
    intent: str
    prompt: str
    top: list[ProxyHit]
    client_present: bool
    client_rank: Optional[int]


class ProxyResult(TypedDict):
    backend: str
    questions: list[ProxyQuestion]
    aggregate: dict            # presence, presence_n, top3, top3_n, per_intent,
                               # share_of_voice (list[dict]), source_map (list[dict])


class AIAnswer(TypedDict):
    id: str
    engine: str                # gemini|chatgpt|ai_mode
    mode: str                  # grounded|browser|mock
    run: int
    mentioned: bool
    recommended: bool
    cited: bool
    competitors: list[str]
    sources: list[str]
    answer_path: str           # raw answer saved to disk
    timestamp: str


class AIResult(TypedDict):
    engines: list[str]
    runs: int
    answers: list[AIAnswer]
    aggregate: dict            # per_engine {questions,mentioned,recommended,cited,rate,ci},
                               # competitor_counts dict
    mock: bool


class CompetitorProfile(TypedDict):
    domain: str
    type: str                  # firm|marketplace|directory|media|government|blog
    llms_txt_ok: bool
    sitemap_size: int
    robots_ai_allowed: int     # count of AI crawlers allowed
    schema_types: list[str]
    pricing_visible: bool
    review_visible: bool
    ready_score: Optional[float]
    questions_appeared: int
    top3: int
    visibility_points: int
    note: str                  # e.g. "blocked to our script"


class Fix(TypedDict):
    n: int
    finding: str
    action: str
    impact: str
    priority: str              # Critical|High|Medium|Low
    owner: str
    effort: str
    kpi: str
    done_when: str


class PageToWrite(TypedDict):
    title: str
    question: str
    who_ranks_top3: list[str]
    outline: list[str]


class ReportData(TypedDict):
    brand: str
    domain: str
    date: str
    mock: bool
    site_audit: SiteAudit
    proxy: ProxyResult
    ai: AIResult
    competitors: list[CompetitorProfile]
    fixes: list[Fix]
    pages_to_write: list[PageToWrite]
    templates: dict            # llms_txt, website_schema, person_schema, cost_page, hub
    scorecard: list[dict]      # metric, baseline, target_day90
    roadmap: dict              # {"30": [...], "60": [...], "90": [...]}
    why_not_recommended: list[str]
    limits: list[str]
