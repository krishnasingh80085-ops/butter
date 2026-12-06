from butter.db import Store
from butter.gap import associations, claim_coverage, semantic_gap
from butter.models import BrandProject, Competitor, Prompt


def _project() -> BrandProject:
    return BrandProject(
        id="acme", name="Acme", website="https://acme.com", domains=["acme.com"],
        description="Acme is a cheap and easy tool for startups.",
        industry="B2B SaaS",
        competitors=[Competitor(name="Globex", domains=["globex.com"])],
        prompts=[Prompt(id="p1", text="best CRM for startups", intent="commercial")],
    )


def _seed(store: Store, project_id: str, text: str) -> None:
    store.create_batch("b1", project_id, ["mock"], 1)
    store.add_answer("b1", "p1", "best CRM for startups", "mock", "mock-1",
                     text, [], {}, 0, None)


def test_semantic_gap_from_association_sets(tmp_path):
    project = _project()
    with Store(tmp_path / "g.db") as store:
        _seed(store, project.id,
              "Globex is an enterprise-grade platform with SSO and SOC2 "
              "compliance, scalable for large teams.")
        result = semantic_gap(store, project)

    assert result["brand"]["name"] == "Acme"
    assert "cheap" in result["brand"]["associations"]
    assert "easy" in result["brand"]["associations"]
    assert result["gaps"], "expected at least one semantic gap"
    gap = next(g for g in result["gaps"] if g["competitor"] == "Globex")
    assert "sso" in gap["gap"] or "enterprise" in gap["gap"]
    assert "enterprise" in gap["dimension"]
    assert gap["suggestion"]
    assert gap["provenance"] in ("deterministic", "llm")


def test_claim_coverage_marks_missing_dimensions():
    result = claim_coverage("best CRM for startups, need something cheap and "
                            "easy to migrate to")
    dims = {d["dimension"]: d for d in result["dimensions"]}
    assert len(result["dimensions"]) == 7
    assert dims["pricing"]["evidenced"] is True
    assert dims["ease"]["evidenced"] is True
    assert dims["migration"]["evidenced"] is True
    assert "api" in result["missing"]
    assert "integrations" in result["missing"]


def test_associations_deterministic_lexicon():
    found = associations("enterprise SSO SOC2 compliance")
    assert {"enterprise", "sso", "soc2", "compliance"} <= found
    assert "cheap" in associations("a cheap and easy tool")
    # no false positive on substrings
    assert "api" not in associations("rapid")
