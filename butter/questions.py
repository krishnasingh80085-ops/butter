"""Buyer-question generator for the Butter search proxy.

Builds the fixed 80-question probe set (8 intents x 10) that a buyer would
plausibly type into a search box. The set is site-driven: service names come
from an explicit ``services`` list, from a SiteAudit's page urls and titles, or
from the domain homepage. The intents are legal and immigration flavoured, so
the generic fallback assumes that niche. Pass ``services`` for any other niche.

Questions can be saved to JSON, edited by hand, and loaded back, so an operator
can fix an awkward prompt without touching code.

stdlib only. No network in tests: pass services or an audit to stay offline.
"""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

from .contracts import Question

INTENTS = [
    "best_lawyer",
    "cost",
    "eligibility",
    "comparison",
    "howto",
    "risk",
    "news",
    "adjacent",
]

# Roles that already end a service phrase. If a term ends with one of these we
# do not append " lawyer" again.
_ROLE_WORDS = {
    "lawyer", "lawyers", "attorney", "attorneys", "firm", "firms",
    "consultant", "consultants", "service", "services", "platform",
    "platforms", "agency", "advisor", "adviser", "specialist", "help",
}

# Page words that are never a service name.
_GENERIC_PAGE_WORDS = {
    "home", "about", "contact", "contacts", "services", "service", "blog",
    "news", "pricing", "price", "reviews", "review", "team", "careers",
    "career", "login", "signin", "signup", "privacy", "terms", "faq", "help",
    "site", "official", "welcome", "best", "top", "guide", "index", "page",
    "category", "categories", "tag", "tags", "author", "search", "en",
    "us", "uk", "ca", "au", "www", "html", "php", "aspx", "domain",
    "example", "untitled", "default", "coming", "soon", "loading", "error",
}

_GENERIC_TITLE_WORDS = _GENERIC_PAGE_WORDS | {
    "the", "and", "for", "with", "your", "you", "our", "how", "what", "why",
    "get", "got", "start", "started", "apply", "application", "online",
    "expert", "experts", "trusted", "leading", "professional", "solutions",
    "solution", "company", "companies", "group", "global", "international",
    "consulting",
}

# Generic terms used when nothing site-specific can be derived. The intent set
# is legal/immigration, so this is the honest default for that niche.
_GENERIC_SERVICES = [
    "immigration lawyer",
    "visa application",
    "work visa",
    "business immigration",
]

_ALTERNATES = [
    "doing it yourself",
    "a cheap online service",
    "a local consultant",
]

_CYCLE_SUFFIXES = ["", " for beginners", " step by step", " for small business"]

_TEMPLATES: dict[str, list[str]] = {
    "best_lawyer": [
        "best {s} for founders",
        "top rated {s} in {year}",
        "who is the best {s} for a startup",
        "best {s} reviews from clients",
        "reddit best {s} recommendations",
        "{s} near me reviews",
        "recommended {s} for small business owners",
        "best online {s} for international clients",
        "which {s} should i hire",
        "best {s} for tech founders",
    ],
    "cost": [
        "how much does {s} cost",
        "{s} fees explained",
        "{s} cost for founders in {year}",
        "average price of {s}",
        "is {s} worth the cost",
        "cheapest {s} for startups",
        "reddit how much did you pay for {s}",
        "{s} pricing breakdown",
        "hourly rate for {s}",
        "hidden fees in {s}",
    ],
    "eligibility": [
        "am i eligible for {s}",
        "{s} eligibility requirements",
        "who qualifies for {s}",
        "{s} requirements for founders",
        "can a startup apply for {s}",
        "{s} eligibility checklist",
        "reddit {s} eligibility experience",
        "do i qualify for {s}",
        "{s} minimum requirements",
        "{s} eligibility for international applicants",
    ],
    "comparison": [
        "{a} vs {b}",
        "{a} vs {b} which is better for founders",
        "{a} or {b} reddit",
        "{a} compared to {b}",
        "{a} vs {b} cost and timeline",
        "should i choose {a} or {b}",
        "{a} vs {b} for startups reddit",
        "difference between {a} and {b}",
        "{a} vs {b} pros and cons",
        "{a} vs {b} which is faster",
    ],
    "howto": [
        "how to apply for {s}",
        "how to choose {s}",
        "{s} step by step guide",
        "how long does {s} take",
        "how to prepare for {s}",
        "how to start {s} as a founder",
        "reddit how to do {s} yourself",
        "documents needed for {s}",
        "how to appeal a {s} decision",
        "how to get {s} approved faster",
    ],
    "risk": [
        "{s} rejection reasons",
        "{s} risks for founders",
        "common mistakes in {s}",
        "what happens if {s} is denied",
        "{s} scam warning reddit",
        "is {s} risky",
        "{s} fraud and how to avoid it",
        "reddit {s} problems",
        "{s} denial rate",
        "how to avoid problems with {s}",
    ],
    "news": [
        "{s} news {year}",
        "latest {s} rule changes",
        "{s} update this month",
        "new {s} law {year}",
        "{s} policy news",
        "{s} news reddit",
        "recent {s} court decision",
        "{s} announcement today",
        "{s} changes for founders {year}",
        "what changed in {s} this year",
    ],
    "adjacent": [
        "best {s} alternatives",
        "{s} consultant vs lawyer",
        "do i need {s} or can i do it myself",
        "{s} tools for founders",
        "{s} help without a lawyer",
        "best platform for {s}",
        "reddit {s} alternatives",
        "{s} services for small business",
        "who else can help with {s}",
        "{s} checklist template",
    ],
}


def _normalize_domain(domain: str) -> str:
    d = (domain or "").strip().lower()
    d = re.sub(r"^https?://", "", d)
    d = d.split("/")[0]
    return d.removeprefix("www.")


def _clean_term(term: str) -> str:
    t = re.sub(r"[^a-z0-9\s\-\+\.]", " ", (term or "").lower())
    t = " ".join(t.split())
    return t.strip(" -.")


def _coerce_services(raw) -> list[str]:
    """Accept list[str], list[dict] or a single string; return clean terms."""
    out: list[str] = []
    if raw is None:
        return out
    if isinstance(raw, str):
        raw = [raw]
    for item in raw:
        if isinstance(item, dict):
            term = (item.get("name") or item.get("service") or item.get("title")
                    or item.get("label") or "")
        else:
            term = str(item)
        term = _clean_term(term)
        if not term or term in _GENERIC_PAGE_WORDS:
            continue
        if term not in out:
            out.append(term)
    return out


def _tokens(text: str) -> list[str]:
    return [w for w in re.split(r"[^a-z0-9\+\-]+", (text or "").lower()) if w]


def _phrase_from_text(text: str, brand: str, max_words: int = 3) -> str:
    words = []
    for tok in _tokens(text):
        if tok in _GENERIC_TITLE_WORDS or tok in _GENERIC_PAGE_WORDS:
            continue
        if len(tok) > 3 and brand and tok in brand:
            continue
        if tok.isdigit():
            continue
        words.append(tok)
        if len(words) >= max_words:
            break
    phrase = " ".join(words)
    return phrase if len(phrase) >= 4 else ""


def _phrase_from_path(url: str) -> str:
    try:
        path = urlparse(url).path or ""
    except Exception:
        return ""
    segments = [s for s in path.split("/") if s and not s.lower().endswith(
        (".html", ".php", ".aspx", ".htm"))]
    if not segments:
        return ""
    words = []
    parts = [p for p in segments[-1].replace("_", "-").split("-") if p]
    merged: list[str] = []
    j = 0
    while j < len(parts):
        if len(parts[j]) == 1 and j + 1 < len(parts) and parts[j + 1][:1].isdigit():
            merged.append(parts[j] + "-" + parts[j + 1])
            j += 2
        else:
            merged.append(parts[j])
            j += 1
    for chunk in merged:
        tok = _clean_term(chunk)
        if not tok or tok in _GENERIC_PAGE_WORDS or tok.isdigit():
            continue
        words.append(tok)
    phrase = " ".join(words[:3])
    return phrase if len(phrase) >= 4 else ""


def _services_from_audit(audit: dict) -> list[str]:
    domain = _normalize_domain(audit.get("domain", ""))
    brand = domain.split(".")[0]
    out: list[str] = []
    for page in audit.get("pages", []) or []:
        candidates = [
            _phrase_from_path(page.get("url", "")),
            _phrase_from_text(page.get("title", ""), brand),
            _phrase_from_text(page.get("h1", ""), brand),
        ]
        for cand in candidates:
            cand = _clean_term(cand)
            if cand and cand not in out:
                out.append(cand)
    return out[:6]


def _services_from_site(domain: str) -> list[str]:
    """Fetch the homepage and derive candidate service terms. Offline on error."""
    try:
        from .crawl import fetch_page, parse_html
    except Exception:
        return []
    url = f"https://{domain}/"
    try:
        status, data, _ = fetch_page(url)
    except Exception:
        return []
    if status != 200:
        return []
    try:
        html = data.decode("utf-8", errors="replace")
    except Exception:
        return []
    parsed = parse_html(html, url)
    brand = domain.split(".")[0]
    out: list[str] = []
    for cand in [_phrase_from_text(parsed.get("title", ""), brand)]:
        cand = _clean_term(cand)
        if cand and cand not in out:
            out.append(cand)
    for link in parsed.get("internal_links", [])[:40]:
        if domain not in (urlparse(link).hostname or ""):
            continue
        cand = _clean_term(_phrase_from_path(link))
        if cand and cand not in out:
            out.append(cand)
    return out[:6]


def _resolve_services(domain: str, services, audit) -> list[str]:
    terms = _coerce_services(services)
    if terms:
        return terms[:8]
    if audit is not None:
        terms = _services_from_audit(audit)
        return terms[:8] if terms else list(_GENERIC_SERVICES)
    terms = _services_from_site(domain)
    return terms[:8] if terms else list(_GENERIC_SERVICES)


def _lawyer_phrase(term: str) -> str:
    last = term.split()[-1] if term.split() else ""
    if last in _ROLE_WORDS:
        return term
    return f"{term} lawyer"


def _pair(i: int, services: list[str]) -> tuple[str, str]:
    if len(services) >= 2:
        a = services[i % len(services)]
        b = services[(i + 1) % len(services)]
        return a, b
    return services[0], _ALTERNATES[i % len(_ALTERNATES)]


def _prompt_for(intent: str, i: int, services: list[str], year: int) -> str:
    template = _TEMPLATES[intent][i % len(_TEMPLATES[intent])]
    if i >= len(_TEMPLATES[intent]):
        template += _CYCLE_SUFFIXES[(i // len(_TEMPLATES[intent])) % len(_CYCLE_SUFFIXES)]
    if intent == "comparison":
        a, b = _pair(i, services)
        return template.format(a=a, b=b, year=year)
    term = services[i % len(services)]
    if intent == "best_lawyer":
        term = _lawyer_phrase(term)
    return template.format(s=term, year=year)


def generate(domain: str, services=None, audit=None, n_per_intent: int = 10) -> list[Question]:
    """Generate the buyer-question probe set.

    domain: bare domain, with or without scheme and www.
    services: optional list of service names (strings or dicts with name/title).
    audit: optional SiteAudit dict; page urls and titles drive service terms.
    n_per_intent: questions per intent, 10 by default (8 x 10 = 80).

    If neither services nor audit yields terms, the domain homepage is fetched.
    If that fails, a generic legal/immigration fallback is used.
    """
    domain = _normalize_domain(domain)
    service_list = _resolve_services(domain, services, audit)
    if not service_list:
        service_list = list(_GENERIC_SERVICES)
    n = max(0, int(n_per_intent))
    year = date.today().year
    questions: list[Question] = []
    for intent in INTENTS:
        for i in range(n):
            questions.append({
                "id": f"q{len(questions) + 1:02d}",
                "intent": intent,
                "prompt": _prompt_for(intent, i, service_list, year),
            })
    return questions


def save(questions: list[Question], path) -> None:
    """Write questions to a JSON file so an operator can edit them."""
    p = Path(path)
    if p.parent and str(p.parent) not in ("", "."):
        p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(questions, indent=2, ensure_ascii=False), encoding="utf-8")


def load(path) -> list[Question]:
    """Load a questions JSON file written by save()."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict) and "questions" in data:
        data = data["questions"]
    if not isinstance(data, list):
        raise ValueError("questions file must contain a JSON list")
    out: list[Question] = []
    for item in data:
        if not isinstance(item, dict):
            raise ValueError("each question must be an object")
        out.append({
            "id": str(item.get("id", "")),
            "intent": str(item.get("intent", "")),
            "prompt": str(item.get("prompt", "")),
        })
    return out
