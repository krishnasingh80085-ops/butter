from pathlib import Path

from butter.db import Store
from butter.models import BrandProject, Competitor, Recommendation
from butter.recommend import (
    gap_detection,
    load_recommendations,
    persist_recommendations,
    prioritize,
)


def _project() -> BrandProject:
    return BrandProject(
        id="acme", name="Acme", aliases=["Acme Inc"], domains=["acme.com"],
        website="https://acme.com",
        competitors=[Competitor(name="Globex", domains=["globex.com"])],
    )


def test_gap_detection_competitor_beats_brand():
    metrics = {
        "visibility": 0.3,
        "share_of_voice": 0.25,
        "avg_position": 2.0,
        "entity_mentions": {"Acme": 2, "Globex": 8},
        "citations": {"by_domain": [{"domain": "globex.com", "category": "competitor",
                                     "count": 5}],
                      "by_category": {"competitor": 5}, "total": 5},
        "totals": {"answers_ok": 10, "answers": 10, "errors": 0},
    }
    recs = gap_detection(_project(), metrics)
    kinds = {r.kind for r in recs}
    assert "entity" in kinds
    entity_rec = next(r for r in recs if r.kind == "entity")
    # every recommendation cites evidence (which competitor, which number)
    assert entity_rec.evidence
    assert entity_rec.evidence[0].get("competitor") == "Globex"
    assert entity_rec.evidence[0].get("competitor_mentions") == 8
    assert entity_rec.proposed_change and entity_rec.expected_outcome
    assert 0.0 < entity_rec.confidence <= 1.0


def test_gap_detection_content_and_schema():
    metrics = {
        "visibility": 0.0,
        "share_of_voice": 0.0,
        "avg_position": None,
        "entity_mentions": {},
        "citations": {"by_domain": [], "by_category": {}, "total": 0},
        "totals": {"answers_ok": 10, "answers": 10, "errors": 0},
    }
    recs = gap_detection(_project(), metrics)
    kinds = {r.kind for r in recs}
    assert "content" in kinds
    assert "schema" in kinds
    for r in recs:
        assert r.evidence  # every rec cites evidence
        assert r.proposed_change and r.expected_outcome
        assert r.difficulty in ("low", "medium", "high")


def test_prioritize_orders_by_score():
    recs = [
        Recommendation(id="low", kind="content", title="l", problem="p",
                       confidence=0.2, difficulty="high"),
        Recommendation(id="high", kind="schema", title="h", problem="p",
                       confidence=0.9, difficulty="low"),
        Recommendation(id="mid", kind="entity", title="m", problem="p",
                       confidence=0.5, difficulty="medium"),
    ]
    ordered = prioritize(recs)
    assert ordered[0].id == "high"
    assert ordered[-1].id == "low"


def test_persist_and_load(tmp_path: Path):
    recs = [Recommendation(id="rec_test", kind="content", title="t", problem="p",
                           evidence=[{"x": 1}], proposed_change="c",
                           expected_outcome="o", confidence=0.8, difficulty="low")]
    with Store(tmp_path / "t.db") as store:
        persist_recommendations(store, "acme", recs)
        loaded = load_recommendations(store, "acme")
    assert len(loaded) == 1
    assert loaded[0]["id"] == "rec_test"
    assert loaded[0]["evidence"] == [{"x": 1}]
