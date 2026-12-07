"""Tests for butter.report_build. Offline, no network, no real PDF needed."""
from __future__ import annotations

from pathlib import Path

from butter.report_build import build, load_json

HEADINGS = [
    "Summary",
    "Where the brand shows up in search",
    "What AI engines say",
    "Competitor share of voice",
    "Technical access",
    "Schema, entity and trust signals",
    "Content gap",
    "Fix list",
    "Pages to write",
    "Templates",
    "30/60/90 roadmap",
    "Measurement scorecard",
    "Why AI is not recommending you",
    "Honest limits",
]


def _page(url: str, schema: list[str], issues: list[str]) -> dict:
    return {
        "url": url,
        "status": 200,
        "title": "Page title",
        "desc": "Page description",
        "h1_count": 2 if "multi_h1" in issues else 1,
        "h1": "Page heading",
        "words": 120 if "thin" in issues else 900,
        "images": 4,
        "images_missing_alt": 1,
        "schema_types": schema,
        "has_date": True,
        "has_author": True,
        "tables": 1,
        "issues": issues,
    }


def _data(mock: bool = False) -> dict:
    return {
        "brand": "Acme Law",
        "domain": "acme.example",
        "date": "2026-12-07",
        "mock": mock,
        "site_audit": {
            "domain": "acme.example",
            "pages": [
                _page("https://acme.example/", ["LegalService"], []),
                _page("https://acme.example/cost", ["FAQPage"], ["thin", "multi_h1"]),
            ],
            "site": {
                "page_count": 2,
                "images": 8,
                "images_missing_alt": 2,
                "thin_pages": 1,
                "multi_h1_pages": 1,
                "schema_inventory": {"LegalService": 1, "FAQPage": 1},
                "sameas": ["https://www.linkedin.com/company/acme"],
                "ready_score": 61.0,
                "ready_components": {"schema": 70, "content": 52},
                "robots_txt": "found",
                "robots_ai_allowed": 18,
                "crawlers_total": 27,
                "sitemap_size": 42,
            },
        },
        "proxy": {
            "backend": "test-proxy",
            "questions": [
                {
                    "id": "q01",
                    "intent": "cost",
                    "prompt": "how much does a visa cost",
                    "top": [{"rank": 1, "url": "https://rival.example/a", "domain": "rival.example", "title": "Costs"}],
                    "client_present": True,
                    "client_rank": 2,
                }
            ],
            "aggregate": {
                "presence": 1,
                "presence_n": 2,
                "top3": 1,
                "top3_n": 2,
                "per_intent": {
                    "cost": {"questions": 1, "present": 1, "top3": 1, "best_rank": 2},
                    "eligibility": {"questions": 1, "present": 0, "top3": 0, "best_rank": None},
                },
                "share_of_voice": [
                    {"domain": "rival.example", "visibility_points": 6, "questions_appeared": 2, "top3": 2},
                    {"domain": "acme.example", "visibility_points": 3, "questions_appeared": 1, "top3": 1},
                ],
                "source_map": [],
            },
        },
        "ai": {
            "engines": ["gemini"],
            "runs": 2,
            "answers": [
                {
                    "id": "q01",
                    "engine": "gemini",
                    "mode": "mock" if mock else "grounded",
                    "run": 1,
                    "mentioned": True,
                    "recommended": True,
                    "cited": True,
                    "competitors": ["rival.example"],
                    "sources": ["https://acme.example/"],
                    "answer_path": "answers/q01.txt",
                    "timestamp": "2026-12-07T10:00:00",
                }
            ],
            "aggregate": {
                "per_engine": {
                    "gemini": {
                        "questions": 2,
                        "mentioned": 1,
                        "recommended": 1,
                        "cited": 1,
                        "rate": 0.5,
                        "ci": [0.1, 0.9],
                    }
                },
                "competitor_counts": {"rival.example": 2},
            },
            "mock": mock,
        },
        "competitors": [
            {
                "domain": "rival.example",
                "type": "firm",
                "llms_txt_ok": True,
                "sitemap_size": 120,
                "robots_ai_allowed": 27,
                "schema_types": ["LegalService", "FAQPage"],
                "pricing_visible": True,
                "review_visible": False,
                "ready_score": 74.0,
                "questions_appeared": 2,
                "top3": 2,
                "visibility_points": 6,
                "note": "",
            }
        ],
        "fixes": [
            {
                "n": 1,
                "finding": "The cost page is thin",
                "action": "Expand the cost page to 900 words",
                "impact": "Eligible for cost answers",
                "priority": "High",
                "owner": "Content",
                "effort": "2 days",
                "kpi": "Presence in cost questions",
                "done_when": "Page is indexed and appears in the search proxy",
            }
        ],
        "pages_to_write": [
            {
                "title": "What a visa costs in 2026",
                "question": "how much does a visa cost",
                "who_ranks_top3": ["rival.example"],
                "outline": ["Cost by visa type", "Fee table", "What changes the total"],
            }
        ],
        "templates": {
            "llms_txt": "# Acme Law\n\n> Immigration help.\n",
            "website_schema": '{"@type": "LegalService"}',
            "person_schema": '{"@type": "Person"}',
            "cost_page": "Cost page outline",
            "hub": "Hub structure",
        },
        "scorecard": [
            {"metric": "Search proxy presence", "baseline": "1 of 2", "target_day90": "2 of 2"},
            {"metric": "AI mention rate", "baseline": "50%", "target_day90": "70%"},
        ],
        "roadmap": {
            "30": ["Fix schema on the home page"],
            "60": ["Publish the cost page"],
            "90": ["Re-measure presence and citations"],
        },
        "why_not_recommended": [
            "The cost page is thin, so engines have no passage to cite",
            "The brand has no sameAs links to trusted profiles",
        ],
        "limits": [
            "Search results come from a proxy, not Google itself",
            "AI answers vary between runs, so rates carry a range",
        ],
    }


def _headings_in_order(document: str) -> list[int]:
    return [document.index(title) for title in HEADINGS]


def test_build_writes_complete_self_contained_report(tmp_path: Path):
    result = build(_data(), tmp_path, use_pdf=False)

    html_path = Path(result["html"])
    assert html_path.is_file()
    assert result["pdf"] is None

    document = html_path.read_text(encoding="utf-8")
    assert document.startswith("<!DOCTYPE html>")
    assert "<style>" in document
    assert '<link rel="stylesheet"' not in document
    assert 'src="http' not in document

    for title in HEADINGS:
        assert title in document, f"missing section: {title}"

    assert "Acme Law" in document
    assert "acme.example" in document
    assert "AEO audit" in document

    assert "None" not in document
    assert "nan" not in document

    positions = _headings_in_order(document)
    assert positions == sorted(positions)
    assert document.index("30/60/90 roadmap") < document.index("Honest limits")


def test_mock_data_is_marked(tmp_path: Path):
    result = build(_data(mock=True), tmp_path, use_pdf=False)
    document = Path(result["html"]).read_text(encoding="utf-8")

    assert "MOCK" in document
    assert "mock-banner" in document
    assert document.count("MOCK") >= 2


def test_sparse_data_prints_not_measured_never_none(tmp_path: Path):
    sparse = {
        "brand": "Acme Law",
        "domain": "acme.example",
        "date": "2026-12-07",
        "mock": False,
        "site_audit": {"domain": "acme.example", "pages": [], "site": {}},
        "proxy": {"backend": "test-proxy", "questions": [], "aggregate": {}},
        "ai": {"engines": [], "runs": 0, "answers": [], "aggregate": {}, "mock": False},
        "competitors": [],
        "fixes": [],
        "pages_to_write": [],
        "templates": {},
        "scorecard": [],
        "roadmap": {},
        "why_not_recommended": [],
        "limits": [],
    }
    result = build(sparse, tmp_path, use_pdf=False)
    document = Path(result["html"]).read_text(encoding="utf-8")

    assert "not measured" in document
    assert "None" not in document
    assert "nan" not in document


def test_load_json_round_trip(tmp_path: Path):
    import json

    path = tmp_path / "data.json"
    path.write_text(json.dumps(_data()), encoding="utf-8")
    loaded = load_json(path)
    assert loaded["brand"] == "Acme Law"
    assert loaded["mock"] is False
