from butter.attribution import attribute
from butter.db import Store


def test_attribute_reports_confidence_not_exact_figure(tmp_path):
    with Store(tmp_path / "a.db") as store:
        store.create_batch("b1", "acme", ["mock"], 1)
        aid = store.add_answer("b1", "p1", "best CRM", "mock", "m",
                               "Acme is recommended.", [], {}, 0, None)
        store.add_citations(aid, [{"url": "https://acme.com/", "domain": "acme.com",
                                   "category": "own", "is_brand": True}])
        result = attribute(store)

    assert result["attribution_confidence"] in ("low", "medium", "high")
    assert result["status"] in ("blocked", "partial", "available")
    # never a fake exact figure
    assert result["revenue"]["attributed"] is None
    assert result["sessions"]["attributed"] is None
    assert result["conversions"]["attributed"] is None
    steps = [c["step"] for c in result["chain"]]
    assert "ai_answer" in steps
    assert "citation" in steps
    assert "revenue" in steps
    # citation chain is present (we seeded one), revenue chain is blocked (no creds)
    chain = {c["step"]: c for c in result["chain"]}
    assert chain["citation"]["present"] is True
    assert chain["revenue"]["present"] is False
