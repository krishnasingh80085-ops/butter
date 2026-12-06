from pathlib import Path

from butter.db import Store
from butter.drift import detect_drift


def test_drift_detects_model_change(tmp_path: Path):
    with Store(tmp_path / "d.db") as store:
        store.create_batch("b1", "acme", ["mock"], 1)
        store.add_answer("b1", "p1", "prompt", "mock", "mock-sonar-1", "text",
                         [], {}, 100, None)
        store.create_batch("b2", "acme", ["mock"], 1)
        store.add_answer("b2", "p1", "prompt", "mock", "mock-sonar-2", "text",
                         [], {}, 100, None)
        result = detect_drift(store)

    assert len(result["regime_changes"]) == 1
    change = result["regime_changes"][0]
    assert change["from_batch"] == "b1" and change["to_batch"] == "b2"
    assert "model" in change["changed"]
    assert "provider" not in change["changed"]


def test_drift_no_change_when_stable(tmp_path: Path):
    with Store(tmp_path / "d2.db") as store:
        store.create_batch("b1", "acme", ["mock"], 1)
        store.add_answer("b1", "p1", "prompt", "mock", "mock-sonar-1", "text",
                         [], {}, 100, None)
        store.create_batch("b2", "acme", ["mock"], 1)
        store.add_answer("b2", "p1", "prompt", "mock", "mock-sonar-1", "text",
                         [], {}, 100, None)
        result = detect_drift(store)
    assert result["regime_changes"] == []
    assert [b["batch_id"] for b in result["batches"]] == ["b1", "b2"]
