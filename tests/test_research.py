from butter.models import BrandProject, Competitor, Prompt
from butter.research import (
    classify_intent,
    discover_competitors,
    infer_industry,
    opportunities,
    prompt_candidates,
    topic_clusters,
)


def _project() -> BrandProject:
    return BrandProject(
        id="acme", name="Acme", domains=["acme.com"], website="https://acme.com",
        industry="CRM",
        competitors=[Competitor(name="Globex", domains=["globex.com"])],
        prompts=[Prompt(id="p1", text="Acme vs Globex", intent="comparative")],
    )


def test_classify_intent():
    assert classify_intent("best CRM for startups") == "commercial"
    assert classify_intent("how to reduce churn") == "informational"
    assert classify_intent("Acme vs Globex") == "comparative"
    assert classify_intent("Acme login") == "navigational"


def test_prompt_candidates():
    cands = prompt_candidates(_project())
    texts = [c["text"] for c in cands]
    assert any("vs Globex" in t for t in texts)
    assert any("best CRM" in t for t in texts)
    assert all(c["intent"] in ("informational", "commercial", "comparative",
                               "navigational") for c in cands)
    # deterministic and deduplicated
    assert len(cands) == len({c["text"] for c in cands})


def test_topic_clusters_groups_obvious():
    clusters = topic_clusters([
        "best crm for sales",
        "best crm for marketing",
        "how to file taxes",
        "how to file taxes in india",
    ])
    joined = [set(c) for c in clusters]
    assert {"best crm for sales", "best crm for marketing"} in joined
    assert {"how to file taxes", "how to file taxes in india"} in joined


def test_topic_clusters_empty():
    assert topic_clusters([]) == []


def test_discover_competitors():
    p = _project()
    sources = [
        {"domain": "acme.com", "url": "https://acme.com"},          # own -> skip
        {"domain": "globex.com", "url": "https://globex.com"},      # known -> skip
        {"domain": "reddit.com", "url": "https://reddit.com/x"},    # social -> skip
        {"domain": "initech.io", "url": "https://initech.io/pricing"},  # candidate
    ]
    found = discover_competitors(p, sources)
    assert [f["domain"] for f in found] == ["initech.io"]
    assert found[0]["name"] == "Initech"


def test_opportunities_gap():
    p = _project()
    p.prompts = [Prompt(id="p1", text="Globex review", intent="commercial")]
    opps = opportunities(p)
    assert opps[0]["competitor"] == "Globex"
    assert opps[0]["score"] > 0


def test_opportunities_no_gap_when_brand_present():
    p = _project()
    p.prompts = [Prompt(id="p1", text="Acme vs Globex", intent="comparative")]
    opps = opportunities(p)
    assert opps[0]["score"] == 0.0


def test_opportunities_from_sources():
    p = _project()
    p.prompts = []
    sources = [{"domain": "globex.com", "url": "https://globex.com/page"}]
    opps = opportunities(p, sources)
    # competitor cited, brand never cited -> positive gap
    assert opps[0]["competitor"] == "Globex"
    assert opps[0]["score"] > 0


def test_infer_industry():
    assert infer_industry(_project()) == "CRM"
    p = BrandProject(id="x", name="X", description="AI analytics platform")
    assert infer_industry(p) == "AI"
