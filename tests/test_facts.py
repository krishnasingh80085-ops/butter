from butter.db import Store
from butter.facts import add_fact, claim_to_evidence, list_facts


def test_add_list_roundtrip(tmp_path):
    with Store(tmp_path / "f.db") as store:
        fid = add_fact(store, "pricing", "starting_price", "$29/mo",
                       source="https://acme.com/pricing", date="2026-01-01",
                       confidence=1.0)
        facts = list_facts(store)

    assert any(f["id"] == fid and f["value"] == "$29/mo"
               and f["category"] == "pricing" and f["key"] == "starting_price"
               for f in facts)


def test_list_facts_filters_by_category(tmp_path):
    with Store(tmp_path / "f2.db") as store:
        add_fact(store, "pricing", "starting_price", "$29/mo")
        add_fact(store, "locations", "hq", "San Francisco")
        pricing = list_facts(store, category="pricing")

    assert len(pricing) == 1
    assert pricing[0]["category"] == "pricing"


def test_claim_to_evidence(tmp_path):
    with Store(tmp_path / "e.db") as store:
        add_fact(store, "pricing", "starting_price", "$29/mo",
                 source="https://acme.com/pricing", date="2026-01-01",
                 confidence=1.0)
        ev = claim_to_evidence("Acme starting price is $29 per month", store)

    assert ev["source_page"] == "https://acme.com/pricing"
    assert ev["confidence"] == 1.0
    assert "pricing" in ev["evidence"]


def test_claim_to_evidence_no_match(tmp_path):
    with Store(tmp_path / "e2.db") as store:
        add_fact(store, "pricing", "starting_price", "$29/mo")
        ev = claim_to_evidence("does butterfly migrate from space", store)

    assert ev["source_page"] is None
    assert ev["confidence"] == 0.0
