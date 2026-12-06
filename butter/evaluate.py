"""Golden answer evaluation set + parser accuracy. Owner: agent B (AI Observation).
A labeled corpus (brand mentioned/recommended, competitor recommended, position,
citation presence/relevance, factual claim, sentiment, satisfies) + a scorer that
runs the parser against it and reports precision/recall per label. Seed with
fixtures; support adding hand-labeled cases. CLI: butter evaluate run [--json].
"""
from __future__ import annotations

import json

from .analyze import analyze_answer
from .models import BrandProject, Competitor

# Golden fixture set: answers the deterministic parser (butter.analyze) must label
# correctly. Ground truth is hand-written; the parser is the instrument under test.
# Labels: brand_mentioned, brand_recommended, competitor_recommended, position
# (1-based rank or None), citation_present, sentiment.
FIXTURES = [
    {
        "answer_text": "Acme is the best and most reliable CRM for startups.",
        "citations": [],
        "labels": {"brand_mentioned": True, "brand_recommended": True,
                   "competitor_recommended": False, "position": 1,
                   "citation_present": False, "sentiment": "positive"},
    },
    {
        "answer_text": "Acme is the best CRM. Globex is also a strong choice.",
        "citations": [],
        "labels": {"brand_mentioned": True, "brand_recommended": True,
                   "competitor_recommended": True, "position": 1,
                   "citation_present": False, "sentiment": "positive"},
    },
    {
        "answer_text": "Globex is the leading vendor and is frequently recommended.",
        "citations": [],
        "labels": {"brand_mentioned": False, "brand_recommended": False,
                   "competitor_recommended": True, "position": None,
                   "citation_present": False, "sentiment": "neutral"},
    },
    {
        "answer_text": "Acme has slow support and is unreliable. Globex is the top pick.",
        "citations": [],
        "labels": {"brand_mentioned": True, "brand_recommended": False,
                   "competitor_recommended": True, "position": 1,
                   "citation_present": False, "sentiment": "negative"},
    },
    {
        "answer_text": "Consider Acme and Globex for your team.",
        "citations": [],
        "labels": {"brand_mentioned": True, "brand_recommended": False,
                   "competitor_recommended": False, "position": 1,
                   "citation_present": False, "sentiment": "neutral"},
    },
    {
        "answer_text": "Acme is a strong and reliable option for scaling support teams. "
                      "Sources: https://acme.com/guide",
        "citations": [],
        "labels": {"brand_mentioned": True, "brand_recommended": True,
                   "competitor_recommended": False, "position": 1,
                   "citation_present": True, "sentiment": "positive"},
    },
    {
        "answer_text": "Initech offers a solid platform.",
        "citations": [],
        "labels": {"brand_mentioned": False, "brand_recommended": False,
                   "competitor_recommended": True, "position": None,
                   "citation_present": False, "sentiment": "neutral"},
    },
    {
        "answer_text": "Acme is a leading option, but Globex is also worth checking. "
                      "See https://globex.com for details.",
        "citations": [],
        "labels": {"brand_mentioned": True, "brand_recommended": True,
                   "competitor_recommended": False, "position": 1,
                   "citation_present": True, "sentiment": "positive"},
    },
]

BINARY_LABELS = ("brand_mentioned", "brand_recommended",
                 "competitor_recommended", "citation_present")
SENTIMENT_CLASSES = ("positive", "neutral", "negative")


def default_project() -> BrandProject:
    """The brand/competitor names the golden fixtures are written against."""
    return BrandProject(
        id="acme", name="Acme", aliases=["Acme Inc"], domains=["acme.com"],
        website="https://acme.com", industry="B2B SaaS",
        competitors=[Competitor(name="Globex", domains=["globex.com"]),
                     Competitor(name="Initech", domains=["initech.com"])],
    )


def _prf(tp: int, fp: int, fn: int) -> dict:
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    return {"precision": round(precision, 4), "recall": round(recall, 4),
            "f1": round(f1, 4), "tp": tp, "fp": fp, "fn": fn}


def _predict(analysis) -> dict:
    brand_recommended = analysis.brand_mentioned and analysis.brand_sentiment == "positive"
    competitor_recommended = any(
        (not m["is_brand"]) and m["sentiment"] == "positive"
        for m in analysis.mentions
    )
    return {
        "brand_mentioned": analysis.brand_mentioned,
        "brand_recommended": brand_recommended,
        "competitor_recommended": competitor_recommended,
        "position": analysis.brand_position,
        "citation_present": len(analysis.citations) > 0,
        "sentiment": analysis.brand_sentiment,
    }


def evaluate_parser(project: BrandProject | None = None,
                    fixtures: list[dict] | None = None) -> dict:
    """Score butter.analyze against the golden fixtures (precision/recall/F1 per label)."""
    project = project or default_project()
    fixtures = list(fixtures if fixtures is not None else FIXTURES)

    binary = {k: {"tp": 0, "fp": 0, "fn": 0} for k in BINARY_LABELS}
    sentiment = {c: {"tp": 0, "fp": 0, "fn": 0} for c in SENTIMENT_CLASSES}
    position_correct = 0
    details = []

    for fx in fixtures:
        analysis = analyze_answer(fx["answer_text"], list(fx.get("citations") or []), project)
        pred = _predict(analysis)
        truth = fx["labels"]
        details.append({"answer_text": fx["answer_text"], "predicted": pred, "labels": truth})

        for k in BINARY_LABELS:
            p, t = bool(pred[k]), bool(truth.get(k))
            if p and t:
                binary[k]["tp"] += 1
            elif p and not t:
                binary[k]["fp"] += 1
            elif not p and t:
                binary[k]["fn"] += 1

        pc, tc = pred["sentiment"], truth.get("sentiment")
        for c in SENTIMENT_CLASSES:
            if pc == c and tc == c:
                sentiment[c]["tp"] += 1
            elif pc == c and tc != c:
                sentiment[c]["fp"] += 1
            elif tc == c and pc != c:
                sentiment[c]["fn"] += 1

        if pred["position"] == truth.get("position"):
            position_correct += 1

    n = len(fixtures)
    per_label = {k: _prf(v["tp"], v["fp"], v["fn"]) for k, v in binary.items()}
    sentiment_per_class = {
        c: _prf(sentiment[c]["tp"], sentiment[c]["fp"], sentiment[c]["fn"])
        for c in SENTIMENT_CLASSES
    }
    sentiment_accuracy = (sum(sentiment[c]["tp"] for c in SENTIMENT_CLASSES) / n) if n else 0.0
    present_classes = [c for c in SENTIMENT_CLASSES if sentiment[c]["tp"] + sentiment[c]["fn"] > 0]
    sentiment_macro = (
        sum(sentiment_per_class[c]["f1"] for c in present_classes) / len(present_classes)
        if present_classes else 0.0
    )
    macro_f1 = (
        sum(per_label[k]["f1"] for k in BINARY_LABELS) / len(BINARY_LABELS)
        if BINARY_LABELS else 0.0
    )

    return {
        "n": n,
        "per_label": per_label,
        "sentiment": {"accuracy": round(sentiment_accuracy, 4),
                      "per_class": sentiment_per_class,
                      "macro_f1": round(sentiment_macro, 4)},
        "position": {"accuracy": round((position_correct / n), 4) if n else 0.0,
                     "correct": position_correct, "n": n},
        "macro_f1": round(macro_f1, 4),
        "details": details,
    }


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def _emit(payload: dict, args) -> None:
    if getattr(args, "json", False):
        print(json.dumps({k: v for k, v in payload.items() if k != "_lines"}, indent=2))
    else:
        for line in payload.get("_lines", []):
            print(line)


def cmd_evaluate_run(args) -> int:
    report = evaluate_parser()
    lines = ["PARSER EVALUATION", "=" * 40, f"fixtures: {report['n']}"]
    for label, m in report["per_label"].items():
        lines.append(f"  {label:<22} P={m['precision']:.3f} R={m['recall']:.3f} F1={m['f1']:.3f}")
    lines.append(f"  sentiment accuracy: {report['sentiment']['accuracy']:.3f}")
    lines.append(f"  position accuracy:  {report['position']['accuracy']:.3f}")
    lines.append(f"  macro F1: {report['macro_f1']:.3f}")
    payload = {k: v for k, v in report.items() if k != "details"}
    payload["_lines"] = lines
    _emit(payload, args)
    return 0


def register(sub) -> None:
    p = sub.add_parser("evaluate", help="golden eval set + parser accuracy")
    esub = p.add_subparsers(dest="sub", metavar="SUB")
    r = esub.add_parser("run", help="score the parser against the golden fixtures")
    r.add_argument("--json", action="store_true")
    r.set_defaults(func=cmd_evaluate_run)
