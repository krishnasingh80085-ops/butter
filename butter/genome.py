"""Prompt genome — structured prompt dimensions. Owner: agent A (Prompt Intelligence).
Turn a prompt into dimensions: intent, entities, audience, constraints, location,
budget, decision_stage, comparison_axis, use_case, question_type. Deterministic
(taxonomy + regex/heuristics). CLI: butter genome <prompt> [--json].
"""
from __future__ import annotations
import json
import re

from .research import classify_intent

# --------------------------------------------------------------------------- #
# taxonomy
# --------------------------------------------------------------------------- #

_CATEGORY_TERMS = [
    ("customer relationship management", "CRM"),
    ("crm software", "CRM"),
    ("crm", "CRM"),
    ("project management tool", "Project Management"),
    ("project management", "Project Management"),
    ("email marketing", "Email Marketing"),
    ("marketing automation", "Marketing Automation"),
    ("social media management", "Social Media Management"),
    ("social media", "Social Media"),
    ("help desk", "Help Desk"),
    ("helpdesk", "Help Desk"),
    ("live chat", "Live Chat"),
    ("business intelligence", "Business Intelligence"),
    ("data warehouse", "Data Warehouse"),
    ("website builder", "Website Builder"),
    ("landing page", "Landing Page"),
    ("web hosting", "Web Hosting"),
    ("hosting", "Web Hosting"),
    ("accounting software", "Accounting"),
    ("accounting", "Accounting"),
    ("payroll", "Payroll"),
    ("e-commerce", "E-commerce"),
    ("ecommerce", "E-commerce"),
    ("analytics", "Analytics"),
    ("saas", "SaaS"),
    ("erp", "ERP"),
    ("hris", "HRIS"),
    ("recruiting software", "Recruiting"),
    ("recruiting", "Recruiting"),
    ("cms", "CMS"),
    ("database", "Database"),
]

_ENTITY_SKIP = {
    "best", "top", "cheap", "cheapest", "affordable", "the", "a", "an",
    "what", "how", "why", "which", "who", "when", "where", "is", "are",
    "does", "do", "should", "can", "will", "vs", "versus", "compare",
    "comparison", "for", "with", "and", "or", "to", "of", "in", "on",
    "under", "over", "new", "leading", "good", "great", "most",
}

_PROPER_RE = re.compile(r"\b[A-Z][a-zA-Z0-9&.'-]{1,}\b")

_AUDIENCE_MAP = [
    ("small business", "small-business"),
    ("small businesses", "small-business"),
    ("startups", "startups"),
    ("startup", "startups"),
    ("start-up", "startups"),
    ("enterprise", "enterprise"),
    ("teams", "teams"),
    ("team", "teams"),
    ("freelancers", "freelancers"),
    ("freelancer", "freelancers"),
    ("solopreneur", "solopreneurs"),
    ("agencies", "agencies"),
    ("agency", "agencies"),
    ("beginners", "beginners"),
    ("beginner", "beginners"),
    ("developers", "developers"),
    ("developer", "developers"),
    ("nonprofits", "nonprofits"),
    ("nonprofit", "nonprofits"),
    ("non-profit", "nonprofits"),
    ("students", "students"),
    ("10-person", "small-team"),
    ("b2b", "b2b"),
]

_USE_CASES = [
    ("for startups", "startups"),
    ("for small business", "small-business"),
    ("for enterprise", "enterprise"),
    ("for teams", "teams"),
    ("for freelancers", "freelancers"),
    ("for ecommerce", "ecommerce"),
    ("for e-commerce", "ecommerce"),
    ("for agencies", "agencies"),
    ("for email marketing", "email-marketing"),
    ("for project management", "project-management"),
    ("for marketing", "marketing"),
    ("for sales", "sales"),
    ("for developers", "developers"),
    ("for nonprofits", "nonprofits"),
    ("for real estate", "real-estate"),
    ("for accounting", "accounting"),
    ("for recruiting", "recruiting"),
    ("for healthcare", "healthcare"),
]

_LOCATIONS = [
    "united states", "usa", "uk", "united kingdom", "canada", "australia",
    "india", "europe", "germany", "france", "london", "new york",
    "san francisco", "singapore", "dubai", "uae",
]


def _entities(text: str) -> list[str]:
    t = (text or "").strip()
    low = t.lower()
    out: list[str] = []
    for key, label in _CATEGORY_TERMS:
        if key in low:
            out.append(label)
    for m in _PROPER_RE.finditer(t):
        w = m.group(0)
        if w.lower() in _ENTITY_SKIP:
            continue
        out.append(w)
    seen: set[str] = set()
    result: list[str] = []
    for e in out:
        if e.lower() not in seen:
            seen.add(e.lower())
            result.append(e)
    return result


def _audience(text: str) -> str:
    t = " " + (text or "").lower() + " "
    for key, label in _AUDIENCE_MAP:
        if key in t:
            return label
    return "general"


def _constraints(text: str) -> list[str]:
    t = " " + (text or "").lower() + " "
    out: list[str] = []
    if re.search(r"\$\s?\d", text) or re.search(r"under\s+\$?\d", t):
        out.append("budget")
    if any(k in t for k in ("free", "freemium", "free tier")):
        out.append("free")
    if any(k in t for k in ("open source", "open-source", "self-hosted",
                            "self hosted", "on-premise", "on premise")):
        out.append("deployment")
    if any(k in t for k in ("mac", "windows", "linux", "ios", "android")):
        out.append("platform")
    if any(k in t for k in ("10-person", "people", "users", "employees", "seats")):
        out.append("team-size")
    if re.search(r"\b20\d{2}\b", text):
        out.append("recency")
    if any(k in t for k in ("integration", "integrates with", "slack", "zapier")):
        out.append("integrations")
    if any(k in t for k in ("gdpr", "hipaa", "soc 2", "soc2", "compliant",
                            "compliance", "security")):
        out.append("compliance")
    return out


def _location(text: str) -> str:
    t = " " + (text or "").lower() + " "
    for loc in _LOCATIONS:
        if loc in t:
            return loc
    return ""


def _budget(text: str) -> str:
    m = re.search(r"\$\s?(\d[\d,.]*)", text or "")
    if m:
        return "$" + m.group(1).replace(",", "")
    t = (text or "").lower()
    if any(k in t for k in ("cheapest", "cheap", "affordable", "free",
                            "low-cost", "low cost")):
        return "low"
    if any(k in t for k in ("premium", "expensive", "high-end", "high end",
                            "luxury")):
        return "high"
    return "unspecified"


def _decision_stage(intent: str, text: str) -> str:
    t = (text or "").lower()
    if (" vs " in t or " versus " in t or "compare" in t or "alternative" in t
            or "pricing" in t or "price" in t or "worth it" in t):
        return "decision"
    if any(k in t for k in ("best", "top", "review", "reviews", "rated",
                            "recommend", "features", "for startups",
                            "for small business", "for enterprise", "tool",
                            "tools", "software", "platform")):
        return "consideration"
    return "awareness"


def _comparison_axis(text: str, intent: str) -> str:
    if intent != "comparative":
        return ""
    m = re.search(r"\b([A-Za-z0-9&.'\- ]+?)\s+(?:vs\.?|versus)\s+([A-Za-z0-9&.'\- ]+)",
                  text or "", re.IGNORECASE)
    if m:
        left = m.group(1).strip()
        right = m.group(2).strip().split(" for ")[0].strip()
        return f"{left} vs {right}"
    return ""


def _use_case(text: str) -> str:
    t = " " + (text or "").lower() + " "
    for key, label in _USE_CASES:
        if key in t:
            return label
    return ""


def _question_type(text: str) -> str:
    t = (text or "").lower().strip()
    if re.match(r"^(what is|what are|what's|what is the)\b", t):
        return "what"
    if re.match(r"^(how to|how do|how can|how does|how)\b", t):
        return "how"
    if re.match(r"^why\b", t):
        return "why"
    if re.match(r"^which\b", t):
        return "which"
    if re.match(r"^who\b", t):
        return "who"
    if re.match(r"^when\b", t):
        return "when"
    if " vs " in t or " versus " in t:
        return "comparison"
    if any(k in t for k in ("pricing", "price", "cost", "how much")):
        return "pricing"
    if re.match(r"^(best|top|cheapest|most)\b", t):
        return "best"
    if "worth it" in t:
        return "evaluation"
    return "other"


def genome(prompt_text: str) -> dict:
    """Decompose a prompt into structured dimensions (deterministic)."""
    text = (prompt_text or "").strip()
    intent = classify_intent(text)
    return {
        "intent": intent,
        "entities": _entities(text),
        "audience": _audience(text),
        "constraints": _constraints(text),
        "location": _location(text),
        "budget": _budget(text),
        "decision_stage": _decision_stage(intent, text),
        "comparison_axis": _comparison_axis(text, intent),
        "use_case": _use_case(text),
        "question_type": _question_type(text),
    }


def cmd_genome(args) -> int:
    g = genome(args.prompt)
    if getattr(args, "json", False):
        print(json.dumps(g, indent=2, ensure_ascii=False))
        return 0
    print(f"intent:         {g['intent']}")
    print(f"entities:       {', '.join(g['entities']) or '-'}")
    print(f"audience:       {g['audience']}")
    print(f"constraints:    {', '.join(g['constraints']) or '-'}")
    print(f"location:       {g['location'] or '-'}")
    print(f"budget:         {g['budget']}")
    print(f"decision_stage: {g['decision_stage']}")
    print(f"comparison:     {g['comparison_axis'] or '-'}")
    print(f"use_case:       {g['use_case'] or '-'}")
    print(f"question_type:  {g['question_type']}")
    return 0


def register(sub) -> None:
    p = sub.add_parser("genome", help="decompose a prompt into structured dimensions")
    p.add_argument("prompt", help="the prompt text to decompose")
    p.add_argument("--json", action="store_true", help="emit JSON")
    p.set_defaults(func=cmd_genome)
