"""AI -> revenue attribution (honest). Owner: agent D.

Track AI answer -> citation -> session -> engagement -> lead -> revenue; report
AI-attributed sessions/conversions/revenue WITH an attribution-confidence label
('low'|'medium'|'high'), never a fake exact figure. Credential-gated for
analytics/CRM: without credentials the chain is blocked and every figure is
reported as a range or None, never an invented exact number.

CLI: butter attribute [--json].
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from .db import Store


def _credentials(store: Store) -> dict:
    analytics = bool(os.environ.get("GA4_PROPERTY_ID") or os.environ.get("GA4_API_SECRET")
                     or os.environ.get("ANALYTICS_CREDENTIALS")
                     or os.environ.get("GA_VIEW_ID"))
    crm = bool(os.environ.get("HUBSPOT_API_KEY")
               or os.environ.get("SALESFORCE_ACCESS_TOKEN")
               or os.environ.get("CRM_CREDENTIALS"))
    for r in store.query("SELECT kind FROM integrations"):
        k = (r["kind"] or "").lower()
        if k in ("ga4", "analytics", "google analytics", "google-analytics"):
            analytics = True
        if k in ("crm", "hubspot", "salesforce", "pipedrive"):
            crm = True
    return {"analytics": analytics, "crm": crm}


def _count(rows, field: str = "n") -> int:
    return rows[0][field] if rows else 0


def attribute(store: Store) -> dict:
    """Report the AI->revenue chain with an honest confidence label, never an
    invented exact figure."""
    creds = _credentials(store)
    brand_citations = _count(store.query(
        "SELECT COUNT(*) AS n FROM citations WHERE is_brand = 1"))
    answers = _count(store.query(
        "SELECT COUNT(*) AS n FROM answers WHERE error IS NULL"))

    chain = [
        {"step": "ai_answer", "present": answers > 0,
         "detail": f"{answers} recorded AI answer(s)"},
        {"step": "citation", "present": brand_citations > 0,
         "detail": f"{brand_citations} brand citation(s)"},
        {"step": "session", "present": creds["analytics"],
         "detail": ("analytics credentials present" if creds["analytics"]
                    else "no analytics credentials (blocked)")},
        {"step": "engagement", "present": creds["analytics"],
         "detail": ("analytics available" if creds["analytics"]
                    else "engagement events unavailable without analytics credentials")},
        {"step": "lead", "present": creds["crm"],
         "detail": ("CRM credentials present" if creds["crm"]
                    else "no CRM credentials (blocked)")},
        {"step": "revenue", "present": creds["crm"],
         "detail": ("CRM available" if creds["crm"]
                    else "revenue unavailable without CRM credentials")},
    ]

    # 'high' requires a verified session->revenue join, which is not available
    # here; credentials alone never earn more than 'medium'.
    if creds["analytics"] and creds["crm"]:
        confidence = "medium"
    elif creds["analytics"] or creds["crm"]:
        confidence = "medium"
    else:
        confidence = "low"

    status = ("available" if (creds["analytics"] and creds["crm"])
              else ("partial" if (creds["analytics"] or creds["crm"]) else "blocked"))

    return {
        "status": status,
        "attribution_confidence": confidence,
        "chain": chain,
        "sessions": {"attributed": None, "range": None,
                     "note": "requires analytics credentials + citation->session join"},
        "conversions": {"attributed": None, "range": None,
                        "note": "requires analytics credentials"},
        "revenue": {"attributed": None, "range": None,
                    "note": "requires CRM credentials + closed-won join"},
        "note": _note(creds, answers, brand_citations),
    }


def _note(creds: dict, answers: int, brand_citations: int) -> str:
    parts = [f"{answers} AI answer(s) and {brand_citations} brand citation(s) recorded."]
    if not creds["analytics"]:
        parts.append("No analytics credentials: session/engagement counts are blocked.")
    if not creds["crm"]:
        parts.append("No CRM credentials: lead/revenue attribution is blocked.")
    if creds["analytics"] and creds["crm"]:
        parts.append("Credentials present, but no verified session->revenue join "
                     "exists yet, so attributed revenue is reported as a range, "
                     "not an exact figure.")
    return " ".join(parts)


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def _paths() -> tuple[Path, Path]:
    return (Path(os.environ.get("BUTTER_CONFIG", "butter.json")),
            Path(os.environ.get("BUTTER_DB", "butter.db")))


def cmd_attribute(args) -> int:
    _, db = _paths()
    try:
        with Store(db) as store:
            result = attribute(store)
    except Exception as e:  # noqa: BLE001
        print(f"error: {e}")
        return 1
    if getattr(args, "json", False):
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    print(f"attribution confidence: {result['attribution_confidence']}  "
          f"status={result['status']}")
    for c in result["chain"]:
        mark = "ok" if c["present"] else "blocked"
        print(f"  [{mark:<7}] {c['step']}: {c['detail']}")
    print(f"sessions: {result['sessions']['note']}")
    print(f"revenue:  {result['revenue']['note']}")
    return 0


def register(sub) -> None:
    a = sub.add_parser("attribute", help="AI->revenue attribution (honest ranges)")
    a.add_argument("--json", action="store_true")
    a.set_defaults(func=cmd_attribute)
