from pathlib import Path

from butter.db import Store
from butter.reliability import provider_reliability


def _seed(store: Store) -> None:
    store.create_batch("b1", "acme", ["mock"], 1)
    for i in range(5):
        store.add_answer("b1", f"p{i}", "prompt", "solid", "m1", "Acme is great",
                         [], {}, 100, None)
    for i in range(5):
        err = None if i < 2 else "timeout: deadline exceeded"
        store.add_answer("b1", f"p{i}", "prompt", "flaky", "m1", "Acme is great",
                         [], {}, 200, err)


def test_reliability_flags_high_error_rate(tmp_path: Path):
    with Store(tmp_path / "r.db") as store:
        _seed(store)
        report = provider_reliability(store)

    by_provider = {p["provider"]: p for p in report["providers"]}
    assert by_provider["solid"]["error_rate"] == 0.0
    assert by_provider["flaky"]["error_rate"] == 0.6
    assert by_provider["flaky"]["timeout_rate"] == 0.6
    assert by_provider["solid"]["success_rate"] == 1.0

    flagged = {f["provider"] for f in report["flagged"]}
    assert "flaky" in flagged
    assert "solid" not in flagged

    # all rates stay in [0, 1]
    for p in report["providers"]:
        assert 0.0 <= p["success_rate"] <= 1.0
        assert 0.0 <= p["timeout_rate"] <= 1.0
        assert 0.0 <= p["error_rate"] <= 1.0
        assert 0.0 <= p["citation_completeness"] <= 1.0


def test_reliability_empty_store(tmp_path: Path):
    with Store(tmp_path / "e.db") as store:
        report = provider_reliability(store)
    assert report["providers"] == []
    assert report["flagged"] == []
