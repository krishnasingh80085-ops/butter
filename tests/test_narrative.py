from butter.db import Store
from butter.models import BrandProject, Competitor, Prompt
from butter.narrative import narrative


def _project() -> BrandProject:
    return BrandProject(
        id="acme", name="Acme", website="https://acme.com", domains=["acme.com"],
        competitors=[Competitor(name="Globex", domains=["globex.com"])],
        prompts=[Prompt(id="p1", text="best CRM", intent="commercial")],
    )


def _seed_answer(store: Store, project_id: str, text: str, created_at: str) -> None:
    store.create_batch(f"b_{created_at}", project_id, ["mock"], 1)
    aid = store.add_answer(f"b_{created_at}", "p1", "best CRM", "mock", "m",
                           text, [], {}, 0, None)
    store.add_mentions(aid, [{"entity": "Acme", "is_brand": True, "position": 1,
                              "count": 1, "sentiment": "neutral"}])
    store.execute("UPDATE answers SET created_at = ? WHERE id = ?", (created_at, aid))


def test_narrative_shows_association_share_shift(tmp_path):
    project = _project()
    with Store(tmp_path / "n.db") as store:
        _seed_answer(store, project.id,
                     "Acme is cheap and affordable for small teams.",
                     "2026-01-01T00:00:00+00:00")
        _seed_answer(store, project.id,
                     "Acme is now enterprise-grade with SSO compliance.",
                     "2026-06-01T00:00:00+00:00")
        window = [("early", "2026-01-01T00:00:00+00:00", "2026-03-01T00:00:00+00:00"),
                  ("late", "2026-04-01T00:00:00+00:00", "2026-12-01T00:00:00+00:00")]
        result = narrative(store, project, window=window)

    assert result["brand"] == "Acme"
    assert result["series"][0]["label"] == "early"
    assert result["series"][1]["label"] == "late"
    early = result["series"][0]["shares"]
    late = result["series"][1]["shares"]
    assert early["affordable"] > 0.0
    assert late["affordable"] == 0.0
    assert early["enterprise"] == 0.0
    assert late["enterprise"] > 0.0
    assert set(result["associations"]) == {"affordable", "enterprise", "easy", "expensive"}
