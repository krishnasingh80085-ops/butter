"""Offline tests for butter.collect_ai. No network: the fetcher is injected."""
import json
from pathlib import Path

import pytest

from butter import collect_ai

QUESTIONS = [{"id": "q01", "intent": "best_lawyer",
              "prompt": "best immigration law firm for startup founders"}]

ANSWER = (
    "Acme is the best immigration law firm for startup founders. "
    "Globex Legal is another option, though slower."
)


def gemini_body(text=ANSWER, uris=("https://acme.com/guides/startup-visas",
                                  "https://example.org/roundup")):
    return {
        "candidates": [{
            "content": {"parts": [{"text": text}]},
            "groundingMetadata": {
                "groundingChunks": [{"web": {"uri": u}} for u in uris],
                "webSearchQueries": ["best immigration law firm"],
            },
            "finishReason": "STOP",
        }]
    }


def make_fetch(*bodies):
    """fetch(url) -> (200, body json); cycles through the supplied bodies."""
    state = {"i": 0}

    def _fetch(url):
        body = bodies[min(state["i"], len(bodies) - 1)]
        state["i"] += 1
        if isinstance(body, tuple):
            return body
        return 200, json.dumps(body)

    return _fetch


def test_collect_parses_grounded_answer_and_writes_file(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.delenv("BUTTER_JUDGE", raising=False)
    urls = []

    def _fetch(url):
        urls.append(url)
        return 200, json.dumps(gemini_body())

    result = collect_ai.collect(
        QUESTIONS, engines=("gemini",), runs=2,
        brand_names=["Acme", "acme.com"],
        competitor_names=["Globex Legal", "Northwind"],
        fetch=_fetch, out_dir=tmp_path,
    )

    assert result["mock"] is False
    assert result["engines"] == ["gemini"]
    assert result["runs"] == 2
    assert len(result["answers"]) == 2

    first = result["answers"][0]
    assert first["id"] == "q01"
    assert first["engine"] == "gemini"
    assert first["mode"] == "grounded"
    assert first["run"] == 1
    assert first["mentioned"] is True
    assert first["recommended"] is True
    assert first["cited"] is True
    assert first["competitors"] == ["Globex Legal"]
    assert first["sources"] == ["https://acme.com/guides/startup-visas",
                                "https://example.org/roundup"]
    assert first["timestamp"].endswith("Z")

    saved = Path(first["answer_path"])
    assert saved.parent == tmp_path
    assert saved.name == "gemini-q01-1.txt"
    assert saved.read_text(encoding="utf-8") == ANSWER
    assert Path(result["answers"][1]["answer_path"]).name == "gemini-q01-2.txt"

    assert "generativelanguage.googleapis.com" in urls[0]
    assert "gemini-2.0-flash" in urls[0]
    assert "key=test-key" in urls[0]

    per_engine = result["aggregate"]["per_engine"]["gemini"]
    assert per_engine["questions"] == 1
    assert per_engine["n"] == 2
    assert per_engine["mentioned"] == 2
    assert per_engine["recommended"] == 2
    assert per_engine["cited"] == 2
    assert per_engine["rate"] == 1.0
    lo, hi = per_engine["ci"]
    assert 0.0 < lo <= per_engine["rate"] <= hi <= 1.0
    assert per_engine["repeat_rate"] == 1.0

    assert result["aggregate"]["competitor_counts"] == {"Globex Legal": 2}
    assert "errors" not in result["aggregate"]


def test_mixed_runs_give_a_rate_with_a_range(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.delenv("BUTTER_JUDGE", raising=False)
    miss = gemini_body(text="Globex Legal is the top choice for startups.",
                       uris=("https://example.org/roundup",))
    result = collect_ai.collect(
        QUESTIONS, runs=4, brand_names=["Acme", "acme.com"],
        competitor_names=["Globex Legal"],
        fetch=make_fetch(gemini_body(), miss, gemini_body(), miss),
        out_dir=tmp_path,
    )

    per_engine = result["aggregate"]["per_engine"]["gemini"]
    assert per_engine["n"] == 4
    assert per_engine["mentioned"] == 2
    assert per_engine["rate"] == 0.5
    lo, hi = per_engine["ci"]
    assert 0.0 < lo < per_engine["rate"] < hi < 1.0
    assert per_engine["repeat_rate"] == 0.0
    assert result["aggregate"]["competitor_counts"] == {"Globex Legal": 4}

    missed = [a for a in result["answers"] if not a["mentioned"]]
    assert missed and all(a["recommended"] is False for a in missed)
    assert all(a["cited"] is False for a in missed)


def test_missing_key_is_blocked_and_invents_nothing(monkeypatch, tmp_path):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    def _fetch(url):
        raise AssertionError("must not make a request without credentials")

    result = collect_ai.collect(QUESTIONS, runs=3, fetch=_fetch, out_dir=tmp_path)

    assert result["mock"] is True
    assert result["engines"] == ["gemini"]
    assert result["answers"] == []
    assert result["aggregate"]["per_engine"] == {}
    assert result["aggregate"]["competitor_counts"] == {}
    assert result["aggregate"]["blocked"] == "blocked: no credentials"
    assert "blocked: no credentials" in result["aggregate"]["message"]
    assert "GEMINI_API_KEY" in result["aggregate"]["message"]
    # Nothing numeric was produced, and no raw file was written.
    assert list(tmp_path.iterdir()) == []


def test_http_failure_is_recorded_not_turned_into_a_zero(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    result = collect_ai.collect(
        QUESTIONS, runs=1, brand_names=["Acme"],
        fetch=make_fetch((403, '{"error": {"message": "quota"}}')),
        out_dir=tmp_path,
    )

    assert result["answers"] == []
    assert result["mock"] is False
    errors = result["aggregate"]["errors"]
    assert errors and errors[0]["error"].startswith("http 403")
    entry = result["aggregate"]["per_engine"]["gemini"]
    assert entry["n"] == 0
    assert entry["rate"] is None
    assert "no answers collected" in result["aggregate"]["message"]
    assert list(tmp_path.iterdir()) == []


def test_unparseable_response_is_recorded(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    result = collect_ai.collect(QUESTIONS, runs=1,
                                fetch=make_fetch((200, "not json")),
                                out_dir=tmp_path)
    assert result["answers"] == []
    assert "unparseable response" in result["aggregate"]["errors"][0]["error"]
    assert result["aggregate"]["per_engine"]["gemini"]["rate"] is None


def test_collect_browser_is_off_by_default():
    with pytest.raises(RuntimeError) as excinfo:
        collect_ai.collect_browser(QUESTIONS)
    assert "browser plugin disabled by default" in str(excinfo.value)
    assert "throwaway account" in str(excinfo.value)
