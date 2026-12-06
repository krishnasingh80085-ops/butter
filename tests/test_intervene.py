from butter.db import Store
from butter.experiments import get_experiment
from butter.intervene import intervention_plan, preregister_interventions
from butter.models import BrandProject


def _project() -> BrandProject:
    return BrandProject(id="acme", name="Acme", website="https://acme.com",
                        domains=["acme.com"])


def test_intervene_ranks_by_evidence_effort_reversibility():
    candidates = [
        {"title": "cheap", "evidence": 0.2, "effort": "low",
         "reversibility": 1.0, "testability": 0.5},
        {"title": "strong", "evidence": 0.9, "effort": "low",
         "reversibility": 1.0, "testability": 0.9},
        {"title": "risky", "evidence": 0.9, "effort": "high",
         "reversibility": 0.2, "testability": 0.5},
    ]
    plan = intervention_plan("low AI visibility", candidates)
    assert plan[0]["title"] == "strong"
    assert plan[-1]["title"] == "risky"
    assert all("rank" in item and "score" in item and "hypothesis" in item
               for item in plan)
    # scores are strictly ordered
    assert plan[0]["score"] > plan[1]["score"] > plan[2]["score"]


def test_preregister_creates_experiments(tmp_path):
    project = _project()
    candidates = [{"title": "publish evidence page", "evidence": 0.8, "effort": "low",
                   "reversibility": 1.0, "testability": 0.9}]
    with Store(tmp_path / "i.db") as store:
        result = preregister_interventions(store, project, "low visibility", candidates)
        assert result["preregistered"]
        exp = get_experiment(store, result["preregistered"][0])

    assert exp is not None
    assert exp["status"] == "preregistered"
    assert exp["control"]["project_id"] == "acme"
    assert exp["metric"] == "visibility"
