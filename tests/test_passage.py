from butter.db import Store
from butter.models import BrandProject, Competitor
from butter.passage import citation_briefs, passage_optimizations


def _project() -> BrandProject:
    return BrandProject(
        id="acme", name="Acme", website="https://acme.com", domains=["acme.com"],
        description="cheap easy startup tool",
        competitors=[Competitor(name="Globex", domains=["globex.com"])],
    )


def _seed_citation(store: Store, project_id: str,
                   domain: str = "globex.com", category: str = "competitor") -> None:
    store.create_batch("b1", project_id, ["mock"], 1)
    aid = store.add_answer("b1", "p1", "best CRM for startups", "mock", "m",
                           "Globex is enterprise grade and recommended.", [],
                           {}, 0, None)
    store.add_citations(aid, [{"url": f"https://{domain}/", "domain": domain,
                               "category": category, "is_brand": False}])


def test_passage_emits_page_section_with_evidence(tmp_path):
    project = _project()
    with Store(tmp_path / "p.db") as store:
        _seed_citation(store, project.id)
        out = passage_optimizations(store, project)

    assert out
    item = out[0]
    for key in ("page", "section", "problem", "prompt_cluster",
                "suggested_change", "evidence"):
        assert key in item, f"missing {key}"
    assert item["page"]
    assert item["section"]
    assert item["evidence"]


def test_brief_has_all_fields(tmp_path):
    project = _project()
    with Store(tmp_path / "b.db") as store:
        _seed_citation(store, project.id)
        briefs = citation_briefs(store)

    assert briefs
    b = briefs[0]
    for key in ("page", "intent", "questions", "claims", "evidence",
                "structure", "citations", "success_criteria"):
        assert key in b, f"missing {key}"
    assert b["success_criteria"]
    assert b["structure"]
