from butter import questions

SERVICES = ["immigration lawyer", "work visa"]


def _by_intent(qs):
    out = {}
    for q in qs:
        out.setdefault(q["intent"], []).append(q)
    return out


def test_generate_counts_ids_and_intents():
    qs = questions.generate("example.com", services=SERVICES)
    assert len(qs) == 80
    assert [q["id"] for q in qs] == [f"q{i:02d}" for i in range(1, 81)]
    assert len({q["id"] for q in qs}) == 80
    by = _by_intent(qs)
    assert set(by) == set(questions.INTENTS)
    assert len(by) == 8
    assert all(len(v) == 10 for v in by.values())


def test_prompts_use_service_terms_and_real_styles():
    qs = questions.generate("example.com", services=SERVICES)
    for q in qs:
        assert any(term in q["prompt"].lower() for term in SERVICES), q
    joined = "\n".join(q["prompt"].lower() for q in qs)
    assert " vs " in joined
    assert "reddit" in joined


def test_generate_n_per_intent():
    qs = questions.generate("example.com", services=SERVICES, n_per_intent=3)
    assert len(qs) == 24
    assert [q["id"] for q in qs] == [f"q{i:02d}" for i in range(1, 25)]
    assert all(len(v) == 3 for v in _by_intent(qs).values())


def test_generate_derives_services_from_audit():
    audit = {
        "domain": "compassvisas.com",
        "pages": [
            {
                "url": "https://compassvisas.com/canada-work-permit",
                "status": 200,
                "title": "Canada Work Permit | Compass Visas",
                "desc": "",
                "h1_count": 1,
                "h1": "Canada Work Permit",
                "words": 800,
                "images": 0,
                "images_missing_alt": 0,
                "schema_types": [],
                "has_date": False,
                "has_author": False,
                "tables": 0,
                "issues": [],
            },
            {
                "url": "https://compassvisas.com/services/h-1b-visa",
                "status": 200,
                "title": "H-1B Visa Support",
                "desc": "",
                "h1_count": 1,
                "h1": "H-1B Visa Support",
                "words": 600,
                "images": 0,
                "images_missing_alt": 0,
                "schema_types": [],
                "has_date": False,
                "has_author": False,
                "tables": 0,
                "issues": [],
            },
        ],
        "site": {},
    }
    qs = questions.generate("compassvisas.com", audit=audit)
    assert len(qs) == 80
    prompts = "\n".join(q["prompt"].lower() for q in qs)
    assert "work permit" in prompts
    assert "h-1b" in prompts


def test_save_load_roundtrip(tmp_path):
    qs = questions.generate("example.com", services=SERVICES)
    path = tmp_path / "nested" / "questions.json"
    questions.save(qs, path)
    loaded = questions.load(path)
    assert loaded == qs
    assert loaded[0]["id"] == "q01"
    assert set(loaded[0]) == {"id", "intent", "prompt"}
