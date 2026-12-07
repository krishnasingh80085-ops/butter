"""Grounded AI-answer collection. Owner: agent C.

Asks a real engine a question and records the answer verbatim, then classifies it
offline. One engine is supported on the default path: Gemini with the
``google_search`` grounding tool. Every answer is saved to disk so a report number
can always be traced back to the raw text that produced it.

Honesty rules (docs/DECISIONS.md):
  - No key means no data. `collect` returns an empty AIResult marked blocked and
    mock=True, with the reason in the message. It never fabricates an answer.
  - A failed request is recorded in ``aggregate["errors"]``, not turned into a 0.
  - AI answers vary per run. ``aggregate["per_engine"][engine]`` carries a Wilson
    interval for the mention rate, plus a repeat rate when runs > 1.
  - Browser collection is off by default and never drives a real account here.

stdlib only.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from . import judge
from .measure import wilson_interval

GEMINI_ENDPOINT = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)
DEFAULT_GEMINI_MODEL = "gemini-2.0-flash"
SUPPORTED_ENGINES = ("gemini",)
USER_AGENT = "ButterAEO/0.1 (+https://butter.local/bot)"
DEFAULT_TIMEOUT = 60

BLOCKED_NO_KEY = "blocked: no credentials"
BLOCKED_MESSAGE = (
    "blocked: no credentials. Set GEMINI_API_KEY to collect grounded answers. "
    "No answer counts, rates or intervals were produced."
)
BROWSER_DISABLED_MESSAGE = (
    "browser plugin disabled by default (set enable=True, throwaway account only)"
)


# --------------------------------------------------------------------------- #
# small helpers
# --------------------------------------------------------------------------- #

def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _names(value) -> list[str]:
    """Coerce a name argument (str, iterable, None) to a clean list of strings."""
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    out: list[str] = []
    for item in value:
        text = str(item or "").strip()
        if text:
            out.append(text)
    return out


def _engine_list(engines) -> list[str]:
    values = [str(e).strip().lower() for e in _names(engines)]
    return values or ["gemini"]


def _question_items(questions) -> list[tuple[str, str]]:
    """Normalise questions to [(id, prompt)], accepting dicts or bare strings."""
    items: list[tuple[str, str]] = []
    for i, q in enumerate(questions or [], start=1):
        if isinstance(q, dict):
            qid = str(q.get("id") or f"q{i:02d}").strip()
            prompt = str(q.get("prompt") or "").strip()
        else:
            qid = f"q{i:02d}"
            prompt = str(q or "").strip()
        if prompt:
            items.append((qid, prompt))
    return items


def _first_line(text: str, limit: int = 200) -> str:
    line = " ".join(str(text or "").split())
    return line[:limit]


def _save_answer(out_dir, engine: str, qid: str, run: int, text: str) -> str:
    """Write the raw answer to out_dir/<engine>-<id>-<run>.txt, return the path."""
    if not out_dir:
        return ""
    folder = Path(out_dir)
    folder.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[^A-Za-z0-9_.-]", "_", f"{engine}-{qid}-{run}")
    path = folder / f"{stem}.txt"
    path.write_text(text, encoding="utf-8")
    return str(path)


# --------------------------------------------------------------------------- #
# HTTP
# --------------------------------------------------------------------------- #

def _default_post(url: str, body: bytes) -> tuple[int, str]:
    """POST JSON and return (status, body text). Never raises."""
    req = urllib.request.Request(
        url, data=body, method="POST",
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
    )
    try:
        with urllib.request.urlopen(req, timeout=DEFAULT_TIMEOUT) as resp:
            status = int(getattr(resp, "status", getattr(resp, "code", 200)) or 200)
            data = resp.read()
            return status, data.decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", errors="replace")
        except Exception:
            pass
        return int(getattr(e, "code", 0) or 0), detail or str(e)
    except Exception as e:  # noqa: BLE001 - surfaced as an error row, never raised
        return 0, str(e)


def _post(fetch, url: str, body: bytes) -> tuple[int, str]:
    """Call the injected fetch(url) or fetch(url, body); normalise its result."""
    if fetch is None:
        return _default_post(url, body)
    try:
        try:
            result = fetch(url, body)
        except TypeError:
            result = fetch(url)
    except Exception as e:  # noqa: BLE001
        return 0, str(e)

    if isinstance(result, tuple):
        status = result[0] if result else 0
        payload = result[1] if len(result) > 1 else ""
    else:
        status, payload = 200, result
    if isinstance(payload, (bytes, bytearray)):
        payload = payload.decode("utf-8", errors="replace")
    try:
        status = int(status or 0)
    except (TypeError, ValueError):
        status = 0
    return status, str(payload or "")


# --------------------------------------------------------------------------- #
# Gemini
# --------------------------------------------------------------------------- #

def _gemini_body(prompt: str) -> bytes:
    return json.dumps({
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "tools": [{"google_search": {}}],
    }).encode("utf-8")


def _extract_gemini(payload: str) -> tuple[str, list[str], str | None]:
    """Return (answer_text, grounding_source_uris, error)."""
    if not (payload or "").strip():
        return "", [], "empty response body"
    try:
        data = json.loads(payload)
    except Exception as e:  # noqa: BLE001
        return "", [], f"unparseable response: {e}"
    if not isinstance(data, dict):
        return "", [], "unexpected response shape"

    if data.get("error"):
        err = data["error"]
        msg = err.get("message") if isinstance(err, dict) else str(err)
        return "", [], f"api error: {msg}"

    candidates = data.get("candidates") or []
    if not candidates:
        return "", [], "no candidates in response"
    cand = candidates[0] if isinstance(candidates[0], dict) else {}

    parts = ((cand.get("content") or {}).get("parts")) or []
    text = "".join(
        str(p.get("text") or "") for p in parts if isinstance(p, dict)
    ).strip()

    sources: list[str] = []
    metadata = cand.get("groundingMetadata") or {}
    for chunk in metadata.get("groundingChunks") or []:
        uri = str(((chunk or {}).get("web") or {}).get("uri") or "").strip()
        if uri and uri not in sources:
            sources.append(uri)

    if not text:
        finish = cand.get("finishReason") or "unknown"
        return "", sources, f"no answer text in response (finishReason={finish})"
    return text, sources, None


def _gemini_url(key: str) -> str:
    model = (os.environ.get("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL).strip()
    url = GEMINI_ENDPOINT.format(model=urllib.parse.quote(model, safe=""))
    return url + "?key=" + urllib.parse.quote(key, safe="")


# --------------------------------------------------------------------------- #
# aggregate
# --------------------------------------------------------------------------- #

def _wilson(mentioned: int, n: int) -> list[float]:
    lo, hi = wilson_interval(mentioned, n)
    return [round(lo, 4), round(hi, 4)]


def _aggregate(engines: list[str], answers: list[dict], runs: int,
               errors: list[dict]) -> dict:
    """Per-engine counts with a Wilson interval, plus competitor tallies."""
    per_engine: dict[str, dict] = {}
    for engine in engines:
        rows = [a for a in answers if a["engine"] == engine]
        qids = sorted({a["id"] for a in rows})
        n = len(rows)
        mentioned = sum(1 for a in rows if a["mentioned"])
        recommended = sum(1 for a in rows if a["recommended"])
        cited = sum(1 for a in rows if a["cited"])

        entry: dict = {
            "questions": len(qids),
            "n": n,
            "runs_per_question": runs,
            "mentioned": mentioned,
            "recommended": recommended,
            "cited": cited,
            "rate": round(mentioned / n, 4) if n else None,
            "ci": _wilson(mentioned, n) if n else [0.0, 1.0],
        }

        if runs > 1 and qids:
            seen_counts = {q: [0, 0] for q in qids}  # [mentioned runs, total runs]
            for a in rows:
                seen_counts[a["id"]][1] += 1
                if a["mentioned"]:
                    seen_counts[a["id"]][0] += 1
            stable = sum(1 for q in qids
                         if seen_counts[q][1] == runs and seen_counts[q][0] == runs)
            entry["repeat_rate"] = round(stable / len(qids), 4)
            entry["repeat_rate_ci"] = _wilson(stable, len(qids))

        per_engine[engine] = entry

    tallies: dict[str, int] = {}
    for a in answers:
        for name in a["competitors"]:
            key = name.strip()
            if key:
                tallies[key] = tallies.get(key, 0) + 1
    competitor_counts = {
        k: v for k, v in sorted(tallies.items(), key=lambda kv: (-kv[1], kv[0].lower()))
    }

    aggregate: dict = {
        "per_engine": per_engine,
        "competitor_counts": competitor_counts,
    }
    if errors:
        aggregate["errors"] = errors
    if not answers:
        aggregate["message"] = (
            "no answers collected. Errors are listed above; nothing was estimated."
        )
    return aggregate


# --------------------------------------------------------------------------- #
# public API
# --------------------------------------------------------------------------- #

def collect(questions, engines=("gemini",), runs=3, brand_names=(),
            competitor_names=(), fetch=None, out_dir=None) -> dict:
    """Collect grounded AI answers and classify each one.

    ``questions``  list of Question dicts (``id``, ``prompt``) or plain strings.
    ``engines``    engine names; only ``gemini`` is implemented on this path.
    ``runs``       draws per question; >1 gives a repeat rate alongside the range.
    ``fetch``      optional ``fetch(url) -> (status, body)`` for offline tests.
    ``out_dir``    folder for raw answers; each becomes
                   ``<engine>-<id>-<run>.txt`` and its path lands in the answer.

    Returns an AIResult dict (see butter.contracts). Missing credentials give an
    empty, blocked result marked ``mock=True``; no numbers are invented.
    """
    engine_names = _engine_list(engines)
    runs = max(1, int(runs or 1))
    items = _question_items(questions)
    brands = _names(brand_names)
    competitors = _names(competitor_names)
    key = (os.environ.get("GEMINI_API_KEY") or "").strip()

    if not items:
        return {
            "engines": engine_names,
            "runs": runs,
            "answers": [],
            "aggregate": {
                "per_engine": {},
                "competitor_counts": {},
                "message": "no questions supplied, nothing collected",
            },
            "mock": False,
        }

    unsupported = [e for e in engine_names if e not in SUPPORTED_ENGINES]
    runnable = [e for e in engine_names if e in SUPPORTED_ENGINES]

    if not key and not runnable:
        # Only unsupported engines were asked for. Say so, do not fake a block.
        return {
            "engines": engine_names,
            "runs": runs,
            "answers": [],
            "aggregate": {
                "per_engine": {},
                "competitor_counts": {},
                "message": (
                    "no supported engine requested. Supported: "
                    + ", ".join(SUPPORTED_ENGINES)
                ),
                "errors": [{"engine": e, "error": f"unsupported engine: {e}"}
                           for e in unsupported],
            },
            "mock": False,
        }

    if not key:
        # Every runnable engine needs the key, so the whole collection is blocked.
        return {
            "engines": engine_names,
            "runs": runs,
            "answers": [],
            "aggregate": {
                "per_engine": {},
                "competitor_counts": {},
                "blocked": BLOCKED_NO_KEY,
                "message": BLOCKED_MESSAGE,
                "errors": [{"engine": e, "error": BLOCKED_NO_KEY} for e in runnable],
            },
            "mock": True,
        }

    answers: list[dict] = []
    errors: list[dict] = []

    for engine in engine_names:
        if engine not in SUPPORTED_ENGINES:
            errors.append({"engine": engine, "error": f"unsupported engine: {engine}"})
            continue
        url = _gemini_url(key)
        for qid, prompt in items:
            body = _gemini_body(prompt)
            for run in range(1, runs + 1):
                status, payload = _post(fetch, url, body)
                if status != 200:
                    errors.append({
                        "engine": engine, "id": qid, "run": run,
                        "error": f"http {status}: {_first_line(payload) or 'no body'}",
                    })
                    continue

                text, sources, err = _extract_gemini(payload)
                if err:
                    errors.append({"engine": engine, "id": qid, "run": run,
                                   "error": err})
                    continue

                verdict = judge.classify(text, brands, competitors, sources=sources)
                answers.append({
                    "id": qid,
                    "engine": engine,
                    "mode": "grounded",
                    "run": run,
                    "mentioned": bool(verdict["mentioned"]),
                    "recommended": bool(verdict["recommended"]),
                    "cited": bool(verdict["cited"]),
                    "competitors": list(verdict["competitors"]),
                    "sources": sources,
                    "answer_path": _save_answer(out_dir, engine, qid, run, text),
                    "timestamp": _now(),
                })

    return {
        "engines": engine_names,
        "runs": runs,
        "answers": answers,
        "aggregate": _aggregate(engine_names, answers, runs, errors),
        "mock": False,
    }


def collect_browser(questions, engines=("ai_mode",), runs=1, brand_names=(),
                    competitor_names=(), out_dir=None, enable=False) -> dict:
    """Browser-based AI answer collection. OFF by default, on purpose.

    Driving a logged-in consumer chatbot needs a throwaway account and a human in
    the loop, so this function refuses to run. Pass enable=True to acknowledge
    that, and a separate runner does the work; this module never drives a real
    account.
    """
    if not enable:
        raise RuntimeError(BROWSER_DISABLED_MESSAGE)
    raise NotImplementedError(
        "browser collection is not implemented here. Use a separate throwaway "
        "account runner; never the main account."
    )
