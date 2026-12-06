from datetime import datetime, timezone

from butter.db import Store
from butter.facts import add_fact
from butter.freshness import freshness_report


def test_flags_expired_cert_and_stale_stat(tmp_path):
    with Store(tmp_path / "fr.db") as store:
        add_fact(store, "certifications", "soc2", "SOC 2 Type II",
                 source="https://acme.com/compliance", date="2000-01-15",
                 confidence=0.9)
        add_fact(store, "statistics", "uptime", "99.99%",
                 source="https://acme.com/status", date="2001-06-01",
                 confidence=0.8)
        flags = freshness_report(store)

    kinds = {f["kind"] for f in flags}
    assert "certification_expired" in kinds
    assert "statistic_outdated" in kinds


def test_fresh_facts_not_flagged(tmp_path):
    today = datetime.now(timezone.utc).date().isoformat()
    with Store(tmp_path / "fr2.db") as store:
        add_fact(store, "pricing", "starting_price", "$29/mo",
                 source="https://acme.com/pricing", date=today, confidence=1.0)
        flags = freshness_report(store)

    assert flags == []
