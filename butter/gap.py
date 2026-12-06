"""Semantic gap engine + claim coverage map. Owner: agent D (Gap->Learning).

Compare brand vs competitor vs category association sets to find semantic gaps
(e.g. competitor='enterprise/SSO/SOC2' vs brand='cheap/easy/startup' -> gap
'enterprise migration'). Claim coverage maps a prompt to the answer dimensions a
complete claim must evidence and flags which are missing.

LLM-or-deterministic: when OPENAI_API_KEY/ANTHROPIC_API_KEY is set, association
extraction POSTs to the model via urllib (provenance='llm'); otherwise a
deterministic descriptor lexicon is used (provenance='deterministic'). Never
raises without a key.

CLI: butter gap [--json] · butter coverage [--json].
"""
from __future__ import annotations

import argparse
import json
import os
import re
import urllib.request
from pathlib import Path

from .config import load_project
from .db import Store

# --------------------------------------------------------------------------- #
# association lexicon (deterministic fallback)
# --------------------------------------------------------------------------- #

# surface descriptor -> canonical association label
ASSOCIATIONS_LEXICON: dict[str, str] = {
    "enterprise": "enterprise", "enterprise-grade": "enterprise",
    "sso": "sso", "soc2": "soc2", "soc 2": "soc2", "compliance": "compliance",
    "gdpr": "compliance", "hipaa": "compliance", "secure": "secure",
    "security": "secure",
    "cheap": "cheap", "affordable": "affordable", "low-cost": "affordable",
    "cost-effective": "affordable", "budget": "affordable",
    "easy": "easy", "simple": "easy", "intuitive": "easy",
    "user-friendly": "easy",
    "startup": "startup", "small business": "startup", "smb": "startup",
    "scalable": "scalable", "scale": "scalable", "growth": "scalable",
    "expensive": "expensive", "premium": "expensive", "overpriced": "expensive",
    "api": "api", "sdk": "api", "developer": "developer",
    "open-source": "open-source", "open source": "open-source",
    "integrations": "integrations", "integration": "integrations",
    "migration": "migration", "migrate": "migration", "switch": "migration",
    "support": "support", "customer service": "support",
    "pricing": "pricing", "price": "pricing",
    "free": "free", "freemium": "free",
}

# association label -> strategic dimension
ASSOCIATION_DIMENSIONS: dict[str, str] = {
    "enterprise": "enterprise", "sso": "enterprise", "soc2": "enterprise",
    "compliance": "enterprise", "secure": "enterprise",
    "cheap": "pricing", "affordable": "pricing", "expensive": "pricing",
    "free": "pricing", "pricing": "pricing",
    "easy": "ease",
    "startup": "scalability", "scalable": "scalability",
    "api": "api", "developer": "api",
    "integrations": "integrations", "open-source": "integrations",
    "migration": "migration",
    "support": "support",
}


def associations(text: str) -> set[str]:
    """Deterministic descriptor extraction: canonical labels found in ``text``."""
    lower = (text or "").lower()
    found: set[str] = set()
    for surface, label in ASSOCIATIONS_LEXICON.items():
        if re.search(r"(?<![a-z0-9])" + re.escape(surface) + r"(?![a-z0-9])", lower):
            found.add(label)
    return found


# --------------------------------------------------------------------------- #
# LLM helper (used when a key is present; never raises)
# --------------------------------------------------------------------------- #

def _llm_key() -> str | None:
    for k in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        if os.environ.get(k):
            return k
    return None


def llm_complete(prompt: str, max_tokens: int = 256) -> str | None:
    """POST a chat completion via urllib. Returns text or None; never raises."""
    if "ANTHROPIC_API_KEY" in os.environ:
        url = "https://api.anthropic.com/v1/messages"
        payload = {"model": "claude-3-5-haiku-20241022", "max_tokens": max_tokens,
                   "messages": [{"role": "user", "content": prompt}]}
        headers = {"x-api-key": os.environ["ANTHROPIC_API_KEY"],
                   "anthropic-version": "2023-06-01",
                   "content-type": "application/json"}
        key = "anthropic"
    elif "OPENAI_API_KEY" in os.environ:
        url = "https://api.openai.com/v1/chat/completions"
        payload = {"model": "gpt-4o-mini",
                   "messages": [{"role": "user", "content": prompt}],
                   "max_tokens": max_tokens}
        headers = {"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"],
                   "Content-Type": "application/json"}
        key = "openai"
    else:
        return None
    try:
        req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                     headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None
    try:
        if key == "anthropic":
            return (data.get("content") or [{}])[0].get("text", "")
        return (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
    except Exception:
        return None


_ASSOC_PROMPT = (
    "List the positioning associations in this text as a JSON array of short "
    "lowercase phrases (e.g. [\"enterprise\", \"cheap\", \"easy\", \"sso\"]). "
    "Return ONLY the JSON array.\n\nText: {text}"
)


def _parse_assoc_labels(raw: str) -> list[str]:
    try:
        m = re.search(r"\[.*\]", raw, re.DOTALL)
        if not m:
            return []
        parsed = json.loads(m.group(0))
        if isinstance(parsed, list):
            return sorted({str(x).strip().lower() for x in parsed if str(x).strip()})
    except Exception:
        pass
    return []


def extract_associations(text: str) -> dict:
    """Return {'associations': [...], 'provenance': 'llm'|'deterministic'}."""
    if _llm_key():
        raw = llm_complete(_ASSOC_PROMPT.format(text=text or ""))
        if raw:
            labels = _parse_assoc_labels(raw)
            if labels:
                return {"associations": labels, "provenance": "llm"}
    return {"associations": sorted(associations(text)), "provenance": "deterministic"}


# --------------------------------------------------------------------------- #
# semantic gap
# --------------------------------------------------------------------------- #

def _project_answers(store: Store, project_id: str) -> list[dict]:
    rows = store.query(
        "SELECT a.text, a.prompt_text FROM answers a "
        "JOIN batches b ON b.id = a.batch_id "
        "WHERE b.project_id = ? AND a.error IS NULL", (project_id,))
    return [dict(r) for r in rows]


def _mentions_any(text: str, names: list[str]) -> bool:
    lower = (text or "").lower()
    return any(n and n.lower() in lower for n in names)


def _gap_suggestion(brand: str, comp: str, missing: list[str], dims: list[str]) -> str:
    dim_label = "/".join(dims) if dims else "positioning"
    terms = "/".join(missing)
    return (f"{comp} owns {terms} ({dim_label}) while {brand} does not. "
            f"Add content and evidence for {dim_label} so {brand} is cited for "
            f"those associations too.")


def semantic_gap(store: Store, project) -> dict:
    """Brand vs competitor vs category association sets -> semantic gaps."""
    brand_names = [n for n in project.all_brand_names() if n]
    comps = list(project.competitors)

    brand_texts = [project.description, project.industry, project.name]
    cat_texts = [project.industry] + [p.text for p in project.prompts]
    comp_texts: dict[str, list[str]] = {c.name: [c.name] for c in comps}

    for ans in _project_answers(store, project.id):
        text = ans.get("text") or ""
        if _mentions_any(text, brand_names):
            brand_texts.append(text)
        for c in comps:
            if _mentions_any(text, c.all_names()):
                comp_texts[c.name].append(text)

    brand = extract_associations(" ".join(brand_texts))
    category = extract_associations(" ".join(cat_texts))

    competitors_out: list[dict] = []
    gaps: list[dict] = []
    for c in comps:
        comp = extract_associations(" ".join(comp_texts[c.name]))
        competitors_out.append({"name": c.name, "associations": comp["associations"],
                                "provenance": comp["provenance"]})
        missing = sorted(set(comp["associations"]) - set(brand["associations"]))
        if missing:
            dims = sorted({ASSOCIATION_DIMENSIONS.get(m, "other") for m in missing})
            gaps.append({
                "competitor": c.name,
                "gap": missing,
                "dimension": dims,
                "brand_associations": brand["associations"],
                "competitor_associations": comp["associations"],
                "suggestion": _gap_suggestion(project.name, c.name, missing, dims),
                "provenance": brand["provenance"],
            })

    return {
        "brand": {"name": project.name, "associations": brand["associations"],
                  "provenance": brand["provenance"]},
        "competitors": competitors_out,
        "category": {"associations": category["associations"],
                     "provenance": category["provenance"]},
        "gaps": gaps,
    }


# --------------------------------------------------------------------------- #
# claim coverage
# --------------------------------------------------------------------------- #

COVERAGE_DIMENSIONS = ["pricing", "ease", "integrations", "scalability",
                       "support", "migration", "api"]

COVERAGE_KEYWORDS: dict[str, list[str]] = {
    "pricing": ["price", "pricing", "cost", "cheap", "affordable", "expensive",
                "budget", "free", "plan", "value"],
    "ease": ["easy", "simple", "intuitive", "user-friendly", "ease", "setup",
             "onboarding", "quick"],
    "integrations": ["integration", "integrations", "integrates", "connect",
                     "ecosystem", "plugins", "zapier"],
    "scalability": ["scale", "scalable", "scaling", "enterprise", "growth",
                    "growing", "teams", "team size"],
    "support": ["support", "service", "help", "sla", "customer service",
                "onboarding", "docs", "training"],
    "migration": ["migrate", "migration", "switch", "import", "export",
                  "move", "data transfer"],
    "api": ["api", "sdk", "developer", "endpoint", "webhook", "rest"],
}


def claim_coverage(prompt: str) -> dict:
    """Map a prompt to the 7 answer dimensions and flag which are missing."""
    lower = (prompt or "").lower()
    dimensions: list[dict] = []
    evidenced: list[str] = []
    for d in COVERAGE_DIMENSIONS:
        kws = [k for k in COVERAGE_KEYWORDS[d] if k in lower]
        ok = bool(kws)
        if ok:
            evidenced.append(d)
        dimensions.append({"dimension": d, "expected": True, "evidenced": ok,
                           "keywords": kws})
    missing = [d for d in COVERAGE_DIMENSIONS if d not in evidenced]
    return {"prompt": prompt, "dimensions": dimensions,
            "evidenced": evidenced, "missing": missing,
            "provenance": "deterministic"}


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def _paths() -> tuple[Path, Path]:
    return (Path(os.environ.get("BUTTER_CONFIG", "butter.json")),
            Path(os.environ.get("BUTTER_DB", "butter.db")))


def _emit(payload: dict, args) -> None:
    if getattr(args, "json", False):
        out = {k: v for k, v in payload.items() if k != "_lines"}
        print(json.dumps(out, indent=2, ensure_ascii=False))
    else:
        for line in payload.get("_lines", []):
            print(line)


def cmd_gap(args) -> int:
    cfg, db = _paths()
    try:
        project = load_project(cfg)
        with Store(db) as store:
            result = semantic_gap(store, project)
    except Exception as e:  # noqa: BLE001
        print(f"error: {e}")
        return 1
    lines = [f"brand '{result['brand']['name']}': "
             f"{', '.join(result['brand']['associations']) or '-'}"]
    for g in result["gaps"]:
        lines.append(f"gap vs {g['competitor']}: {'/'.join(g['gap'])} "
                     f"({'/'.join(g['dimension'])})")
    if not result["gaps"]:
        lines.append("no semantic gaps detected.")
    _emit({**result, "_lines": lines}, args)
    return 0


def cmd_coverage(args) -> int:
    cfg, _ = _paths()
    try:
        project = load_project(cfg)
    except Exception as e:  # noqa: BLE001
        print(f"error: {e}")
        return 1
    prompts = [args.prompt] if getattr(args, "prompt", None) else [p.text for p in project.prompts]
    results = [claim_coverage(t) for t in prompts]
    if getattr(args, "json", False):
        print(json.dumps(results, indent=2, ensure_ascii=False))
        return 0
    for r in results:
        missing = ", ".join(r["missing"]) or "-"
        print(f"{r['prompt'][:60]}: missing={missing}")
    return 0


def register(sub) -> None:
    g = sub.add_parser("gap", help="semantic gap analysis")
    g.add_argument("--json", action="store_true")
    g.set_defaults(func=cmd_gap)

    c = sub.add_parser("coverage", help="claim-coverage dimension map")
    c.add_argument("--prompt", help="single prompt to analyze (default: all project prompts)")
    c.add_argument("--json", action="store_true")
    c.set_defaults(func=cmd_coverage)
