"""Tests for butter.measure — Engine 05 measurement science."""
from pathlib import Path

from butter.db import Store
from butter.engine import run_batch
from butter.measure import (
    baseline_metrics,
    bootstrap_ci,
    citation_cover,
    is_significant,
    is_sufficient,
    mean_position,
    noise_floor,
    recommendation_share,
    share_of_voice,
    visibility,
    wilson_interval,
)
from butter.models import BrandProject, Competitor, Prompt
from butter.providers import build_providers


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


# ---- statistical primitives ---------------------------------------------- #

def test_wilson_recovers_known_proportion():
    lo, hi = wilson_interval(500, 1000)
    assert lo < 0.5 < hi
    assert hi - lo < 0.1  # tight at n=1000

    lo2, hi2 = wilson_interval(30, 100)
    assert 0.0 <= lo2 <= 0.3 <= hi2 <= 1.0


def test_wilson_edge_cases():
    assert wilson_interval(0, 0) == (0.0, 1.0)
    lo, hi = wilson_interval(0, 50)
    assert lo == 0.0 and hi > 0.0
    lo, hi = wilson_interval(50, 50)
    assert hi == 1.0


def test_bootstrap_cluster_wider_than_draw():
    # 10 queries; within a query every draw is identical (fully correlated),
    # but queries differ (half are 0, half are 1). Draw resampling sees almost
    # no variance; cluster resampling captures the between-query spread.
    values, clusters = [], []
    for q in range(10):
        v = 1.0 if q % 2 == 0 else 0.0
        for _ in range(5):
            values.append(v)
            clusters.append(q)
    draw_lo, draw_hi = bootstrap_ci(values, n_resamples=2000, seed=0)
    clust_lo, clust_hi = bootstrap_ci(values, n_resamples=2000, seed=0,
                                      cluster_ids=clusters)
    assert (clust_hi - clust_lo) > (draw_hi - draw_lo)


def test_noise_floor_identical_is_zero_width():
    band = noise_floor([0.4] * 10)
    assert band["sd"] == 0.0
    assert band["low"] == band["high"] == 0.4


def test_noise_floor_and_significance():
    band = noise_floor([0.45, 0.5, 0.55, 0.45, 0.5, 0.55, 0.45, 0.5, 0.5, 0.5])
    # 0.52 sits inside the +/-2sd band -> not significant
    assert not is_significant(0.52, band["mean"], band)
    # 0.9 is far outside -> significant
    assert is_significant(0.9, band["mean"], band)


def test_minimum_n_gating():
    assert is_sufficient(20)
    assert is_sufficient(100)
    assert not is_sufficient(19)
    assert not is_sufficient(0)


# ---- metric helpers ------------------------------------------------------ #

def test_metric_helpers():
    assert abs(visibility([True, False, True]) - 2 / 3) < 1e-9
    assert visibility([]) == 0.0
    assert abs(share_of_voice(3, 10) - 0.3) < 1e-9
    assert share_of_voice(0, 0) == 0.0
    assert mean_position([1, 2, 3]) == 2.0
    assert mean_position([]) is None
    assert recommendation_share([True, False, True, True]) == 0.75
    assert citation_cover([0, 1, 2, 0]) == 0.5
    assert citation_cover([]) == 0.0


# ---- baseline over a real mock-provider batch ---------------------------- #

def test_baseline_with_mock_provider(tmp_path: Path):
    db = tmp_path / "test.db"
    project = _project()
    providers = build_providers(project)
    with Store(db) as store:
        batch_id = run_batch(store, project, providers, repeats=4)
        m = baseline_metrics(store, batch_id)

    assert m["n"] == 12  # 3 prompts * 1 provider * 4 repeats
    assert 0.0 <= m["visibility"] <= 1.0
    lo, hi = m["visibility_ci"]
    assert lo <= m["visibility"] <= hi
    # 12 answers is below the minimum-n gate
    assert m["insufficient"] is True
    # share-of-voice cluster-bootstrap CI is a valid interval in [0, 1]
    assert 0.0 <= m["share_of_voice_ci"][0] <= m["share_of_voice_ci"][1] <= 1.0


def test_baseline_large_batch_is_sufficient(tmp_path: Path):
    db = tmp_path / "big.db"
    project = _project()
    providers = build_providers(project)
    with Store(db) as store:
        # 3 prompts * 7 repeats = 21 answers -> passes the n>=20 gate
        batch_id = run_batch(store, project, providers, repeats=7)
        m = baseline_metrics(store, batch_id)
    assert m["n"] == 21
    assert m["insufficient"] is False
