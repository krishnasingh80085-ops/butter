from butter.bandit import Bandit, DEFAULT_STRATEGIES, simulate


def _arms():
    return [
        {"id": "a", "name": "Arm A", "description": ""},
        {"id": "b", "name": "Arm B", "description": ""},
        {"id": "c", "name": "Arm C", "description": ""},
    ]


def test_select_pulls_cold_arms_first():
    b = Bandit(_arms())
    pulled = []
    for _ in range(3):
        sid = b.select()
        assert b.counts[sid] == 0  # still cold at selection time
        b.update(sid, 0.5)
        pulled.append(sid)
    # every arm pulled exactly once before any repeats
    assert set(pulled) == {"a", "b", "c"}
    assert len(pulled) == 3


def test_ucb1_prefers_higher_mean_when_counts_balanced():
    b = Bandit(_arms())
    for sid, mean in (("a", 0.2), ("b", 0.5), ("c", 0.8)):
        for _ in range(20):
            b.update(sid, mean)
    # balanced counts: exploration terms are equal, so highest mean wins
    assert b.select() == "c"


def test_bandit_converges_to_best_arm():
    b = Bandit(_arms())
    rates = {"a": 0.3, "b": 0.5, "c": 0.8}
    simulate(b, rounds=600, seed=123, rates=rates)
    report = {r["id"]: r for r in b.report()}
    assert report["c"]["is_best"]
    assert report["c"]["pulls"] > report["a"]["pulls"]


def test_report_shape_and_cold_state():
    b = Bandit(DEFAULT_STRATEGIES)
    rows = b.report()
    assert len(rows) == len(DEFAULT_STRATEGIES)
    for r in rows:
        assert set(r) == {"id", "name", "pulls", "mean_reward", "ucb", "is_best"}
        assert r["ucb"] is None  # never pulled -> infinite bonus, reported as None
    assert not any(r["is_best"] for r in rows)


def test_report_marks_highest_mean_as_best():
    b = Bandit(_arms())
    b.update("a", 0.1)
    b.update("b", 0.9)
    b.update("c", 0.5)
    rows = {r["id"]: r for r in b.report()}
    assert rows["b"]["is_best"]
    assert rows["b"]["mean_reward"] == 0.9


def test_update_clamps_reward_to_unit_interval():
    b = Bandit([{"id": "a", "name": "A", "description": ""}])
    b.update("a", 2.0)   # clamps to 1.0
    b.update("a", -1.0)  # clamps to 0.0
    assert b.counts["a"] == 2
    assert b.rewards["a"] == 1.0


def test_update_unknown_strategy_raises():
    b = Bandit(_arms())
    try:
        b.update("nope", 0.5)
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError for unknown strategy id")


def test_select_empty_raises():
    b = Bandit([])
    try:
        b.select()
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError for empty bandit")
