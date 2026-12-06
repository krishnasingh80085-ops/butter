from butter.contradiction import detect_contradictions
from butter.db import Store
from butter.facts import add_fact


def test_flags_price_mismatch(tmp_path):
    with Store(tmp_path / "c.db") as store:
        add_fact(store, "pricing", "starting_price", "$29/mo",
                 source="https://acme.com/pricing", date="2026-01-01",
                 confidence=1.0)
        store.create_batch("b1", "acme", ["mock"], 1)
        aid = store.add_answer("b1", "p1", "Acme pricing", "mock", "m",
                               "Acme now charges $99 per month.",
                               [], {}, 10, None)
        store.add_citations(aid, [{"url": "https://g2.com/products/acme",
                                   "domain": "g2.com", "category": "review",
                                   "is_brand": False}])
        flags = detect_contradictions(store)

    assert any(f["field"] == "pricing/starting_price"
               and "99" in f["thirdparty_value"]
               and f["source"] == "g2.com" for f in flags)


def test_no_contradiction_when_values_match(tmp_path):
    with Store(tmp_path / "c2.db") as store:
        add_fact(store, "pricing", "starting_price", "$29/mo",
                 source="https://acme.com/pricing", confidence=1.0)
        store.create_batch("b1", "acme", ["mock"], 1)
        aid = store.add_answer("b1", "p1", "Acme pricing", "mock", "m",
                               "Acme costs $29 per month.",
                               [], {}, 10, None)
        store.add_citations(aid, [{"url": "https://g2.com/products/acme",
                                   "domain": "g2.com", "category": "review",
                                   "is_brand": False}])
        flags = detect_contradictions(store)

    assert flags == []
