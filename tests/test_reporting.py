import json

from butter.models import Recommendation
from butter.reporting import render

_METRICS = {
    "batch": {"id": "run_abc"},
    "totals": {"answers": 10, "answers_ok": 10, "errors": 0, "prompts": 2},
    "visibility": 0.5,
    "share_of_voice": 0.4,
    "avg_position": 1.5,
    "sentiment": {"positive": 3, "neutral": 2},
    "entity_mentions": {"Acme": 5, "Globex": 3},
    "citations": {"by_domain": [{"domain": "acme.com", "category": "own", "count": 4}],
                  "by_category": {"own": 4}, "total": 4},
    "per_prompt": [], "per_provider": [],
}


def test_render_all_formats_nonempty():
    for fmt in ("markdown", "json", "csv", "html"):
        out = render(_METRICS, fmt)
        assert isinstance(out, str) and out.strip()


def test_render_json_parses():
    data = json.loads(render(_METRICS, "json"))
    assert data["visibility"] == 0.5
    assert data["entity_mentions"]["Acme"] == 5


def test_render_html_self_contained():
    out = render(_METRICS, "html")
    assert "<!DOCTYPE html>" in out
    assert "visibility" in out.lower()


def test_render_recommendations():
    recs = [Recommendation(id="r1", kind="content", title="Add content", problem="absent",
                           evidence=[{"x": 1}], proposed_change="write more",
                           expected_outcome="be seen", confidence=0.8, difficulty="low")]
    md = render(recs, "markdown")
    assert "Add content" in md
    j = json.loads(render(recs, "json"))
    assert j[0]["kind"] == "content"
    csv_out = render(recs, "csv")
    assert "kind" in csv_out
    html_out = render(recs, "html")
    assert "<table" in html_out


def test_render_citations_csv():
    rows = [{"domain": "acme.com", "count": 4, "category": "own"}]
    out = render(rows, "csv")
    assert "acme.com" in out
