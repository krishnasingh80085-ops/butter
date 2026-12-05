"""Tests for butter.experiments — Engine 05 pre-registered experiments."""
import json
import random
import uuid
from pathlib import Path

from butter.db import Store
from butter.experiments import (
    create_experiment,
    difference_in_differences,
    evaluate,
    get_experiment,
    interrupted_time_series,
    placebo_test,
    run_experiment,
    verdict_from_effect,
)
from butter.models import BrandProject, Competitor, Experiment, Prompt


def _project() -> BrandProject:
    return BrandProject(
        id="acme", name="Acme", aliases=["Acme Inc"], domains=["acme.com"],
        website="https://acme.com", industry="B2B SaaS",
        competitors=[Competitor(name="Globex", domains=["globex.com"]),
                     Competitor(name="Initech", domains=["initech.com"])],
        prompts=[
            Prompt(id="p1", text="best CRM for startups", intent="commercial"),
            Prompt(id="p2", text="Acme vs Globex", intent="comparative"),
            Prompt(id="p3", text="how to reduce churn", intent="informational"),
        ],
        providers={"mock": {"type": "mock", "seed": 0, "mention_rate": 0.6}},
    )


def _groups(effect: float = 0.10, sd: float = 0.02, n: int = 100, seed: int = 0):
    rng = random.Random(seed)
    pre_treat = [0.5 + rng.gauss(0, sd) for _ in range(n)]
    pre_ctrl = [0.5 + rng.gauss(0, sd) for _ in range(n)]
    post_treat = [0.5 + effect + rng.gauss(0, sd) for _ in range(n)]
    post_ctrl = [0.5 + rng.gauss(0, sd) for _ in range(n)]
    return pre_treat, pre_ctrl, post_treat, post_ctrl


def _noise(seed: int = 1, n: int = 100, sd: float = 0.05):
    rng = random.Random(seed)
    return [0.5 + rng.gauss(0, sd) for _ in range(n)]


# ---- DiD / verdict ------------------------------------------------------- #

def test_did_recovers_plus10pp_supported():
    pt, pc, qt, qc = _groups(effect=0.10)
    did = difference_in_differences(pt, pc, qt, qc, n_resamples=2000, seed=0)
    assert abs(did["effect"] - 0.10) < 0.02
    lo, hi = did["ci"]
    assert lo > 0  # CI entirely above zero
    assert verdict_from_effect(did["effect"], did["ci"], n=400) == "supported"


def test_did_pure_noise_no_effect():
    pt, pc, qt, qc = (_noise(1), _noise(2), _noise(3), _noise(4))
    did = difference_in_differences(pt, pc, qt, qc, n_resamples=2000, seed=0)
    assert abs(did["effect"]) < 0.05
    assert verdict_from_effect(did["effect"], did["ci"], n=400) == "no_effect"


def test_placebo_on_noise_passes():
    # both groups share the same pre->post drift; no differential treatment, so
    # the DiD effect is exactly zero and the bootstrap CI covers 0.
    pre = _noise(7, 80)
    post = _noise(8, 80)
    result = placebo_test(pre, pre, post, post, seed=0)
    assert result["passes"] is True
    assert abs(result["effect"]) < 1e-9


def test_verdict_harmful_and_inconclusive():
    # negative effect -> harmful
    assert verdict_from_effect(-0.10, (-0.20, -0.05), n=100) == "harmful"
    # insufficient n -> inconclusive regardless of CI
    assert verdict_from_effect(0.10, (0.05, 0.15), n=10) == "inconclusive"


def test_interrupted_time_series_detects_break():
    values = [0.3] * 10 + [0.6] * 10
    its = interrupted_time_series(values, breakpoint=10)
    assert abs(its["level_change"] - 0.3) < 1e-9
    assert abs(its["pre_slope"]) < 1e-9
    assert abs(its["post_slope"]) < 1e-9


def test_interrupted_time_series_trend_change():
    # pre: rising; post: falling -> trend_change is negative
    values = [0.1 * i for i in range(10)] + [1.0 - 0.1 * i for i in range(10)]
    its = interrupted_time_series(values, breakpoint=10)
    assert its["pre_slope"] > 0
    assert its["post_slope"] < 0
    assert its["trend_change"] < 0


# ---- persistence + evaluate over seeded observations ---------------------- #

def _seed(store, project_id, experiment_id, query_id, occasion, n, rate):
    rng = random.Random(0)
    for _ in range(n):
        run_id = uuid.uuid4().hex
        rendered = 1 if rng.random() < rate else 0
        store.execute(
            "INSERT INTO runs(id, project_id, query_id, occasion, draw, status, raw_json) "
            "VALUES(?,?,?,?,?,?,?)",
            (run_id, project_id, query_id, occasion, 0, "ok",
             json.dumps({"experiment_id": experiment_id})))
        store.execute(
            "INSERT INTO observations(run_id, rendered, answer_text, sentiment, recommended) "
            "VALUES(?,?,?,?,?)",
            (run_id, rendered, "mock answer", "neutral", 0))


def test_evaluate_supported_from_seeded_db(tmp_path: Path):
    project = _project()
    db = tmp_path / "e.db"
    exp_id = "exp-1"
    with Store(db) as store:
        exp = Experiment(
            id=exp_id, title="content refresh lifts visibility",
            hypothesis="publishing a guide lifts brand visibility in AI answers",
            metric="visibility",
            control={"project_id": project.id,
                     "treat_queries": ["p1"], "ctrl_queries": ["p3"]},
        )
        create_experiment(store, exp)
        # treat query jumps 0.3 -> 0.8; control query stays at 0.3.
        _seed(store, project.id, exp_id, "p1", "baseline", 60, 0.3)
        _seed(store, project.id, exp_id, "p1", "treatment", 60, 0.8)
        _seed(store, project.id, exp_id, "p3", "baseline", 60, 0.3)
        _seed(store, project.id, exp_id, "p3", "treatment", 60, 0.3)
        result = evaluate(store, exp_id)

    assert result["verdict"] == "supported"
    assert result["effect"] > 0.3
    assert result["ci"][0] > 0
    assert result["n"] == 240


def test_create_and_get_experiment_roundtrip(tmp_path: Path):
    project = _project()
    db = tmp_path / "rt.db"
    with Store(db) as store:
        exp = Experiment(
            id="exp-rt", title="t", hypothesis="h", metric="recommendation",
            control={"project_id": project.id, "treat_queries": ["p1"],
                     "ctrl_queries": ["p2"]},
        )
        create_experiment(store, exp)
        got = get_experiment(store, "exp-rt")
    assert got is not None
    assert got["metric"] == "recommendation"
    assert got["control"]["treat_queries"] == ["p1"]


def test_experiment_run_with_mock_provider_end_to_end(tmp_path: Path):
    project = _project()
    db = tmp_path / "run.db"
    exp_id = "exp-run"
    with Store(db) as store:
        exp = Experiment(
            id=exp_id, title="mention-rate lift", hypothesis="higher mention rate",
            metric="visibility",
            control={"project_id": project.id,
                     "treat_queries": ["best CRM for startups"],
                     "ctrl_queries": ["how to reduce churn"],
                     "mention_rate": 0.3, "treat_mention_rate": 0.8, "draws": 60},
        )
        create_experiment(store, exp)
        summary = run_experiment(store, project, exp_id, base_seed=0)
        result = evaluate(store, exp_id)

    assert summary["observations"] == 240  # 2 queries * 2 occasions * 60 draws
    assert result["verdict"] == "supported"
    assert result["effect"] > 0.2
    assert result["ci"][0] > 0
