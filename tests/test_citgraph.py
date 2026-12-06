from butter.citgraph import (
    build_citation_graph,
    citation_opportunities,
    losing_pages,
    source_replacement,
)
from butter.db import Store


def _seed(store):
    store.create_batch("b1", "acme", ["mock"], 1)

    # Competitor wins this answer and is cited on globex.com.
    aid1 = store.add_answer("b1", "p1", "Acme vs Globex", "mock", "m",
                            "Globex is the leading CRM for startups.",
                            [], {}, 10, None)
    store.add_mentions(aid1, [{"entity": "Globex", "is_brand": False, "position": 1,
                               "count": 1, "sentiment": "positive",
                               "snippet": "Globex is the leading CRM"}])
    store.add_citations(aid1, [{"url": "https://globex.com/pricing",
                                "domain": "globex.com", "category": "competitor",
                                "is_brand": False}])

    # Brand wins this answer and is cited on acme.com.
    aid2 = store.add_answer("b1", "p2", "best CRM for startups", "mock", "m",
                            "Acme is the best CRM. Acme supports SSO.",
                            [], {}, 10, None)
    store.add_mentions(aid2, [{"entity": "Acme", "is_brand": True, "position": 1,
                               "count": 2, "sentiment": "positive",
                               "snippet": "Acme is the best CRM"}])
    store.add_citations(aid2, [{"url": "https://acme.com/security/sso",
                                "domain": "acme.com", "category": "own",
                                "is_brand": True}])


def test_build_citation_graph_edges(tmp_path):
    with Store(tmp_path / "g.db") as store:
        _seed(store)
        graph = build_citation_graph(store)

    assert graph["nodes"]
    kinds = {e["relation"] for e in graph["edges"]}
    assert "prompt->answer" in kinds
    assert "answer->claim" in kinds
    assert "claim->citation" in kinds
    assert "citation->page" in kinds
    assert "page->entity" in kinds


def test_losing_pages_finds_competitor_win(tmp_path):
    with Store(tmp_path / "l.db") as store:
        _seed(store)
        pages = losing_pages(store)

    urls = {p["url"] for p in pages}
    assert "https://globex.com/pricing" in urls
    assert "https://acme.com/security/sso" not in urls


def test_citation_opportunities_and_source_replacement(tmp_path):
    with Store(tmp_path / "o.db") as store:
        _seed(store)
        opps = citation_opportunities(store)
        repl = source_replacement(store)

    globex = next(o for o in opps if o["source"] == "globex.com")
    assert globex["competitor_cited"] == 1
    assert globex["brand_cited"] == 0
    assert globex["opportunity"] is True

    r = next(r for r in repl if r["competitor"] == "globex.com")
    assert r["cited_count"] == 1
    assert r["asset_type_needed"] == "comparison page"
