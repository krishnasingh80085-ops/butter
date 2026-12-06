from butter.evaluate import FIXTURES, evaluate_parser


def test_fixtures_seeded():
    assert len(FIXTURES) == 8
    for fx in FIXTURES:
        assert {"brand_mentioned", "brand_recommended", "competitor_recommended",
                "position", "citation_present", "sentiment"} <= set(fx["labels"])


def test_evaluate_parser_precision_recall_in_unit_interval():
    report = evaluate_parser()
    assert report["n"] == 8
    for label, m in report["per_label"].items():
        assert 0.0 <= m["precision"] <= 1.0, label
        assert 0.0 <= m["recall"] <= 1.0, label
        assert 0.0 <= m["f1"] <= 1.0, label


def test_clearly_correct_parse_scores_high():
    report = evaluate_parser()
    # The deterministic parser nails the core signal on the seeded fixtures.
    assert report["per_label"]["brand_mentioned"]["f1"] == 1.0
    assert report["per_label"]["citation_present"]["f1"] == 1.0
    assert report["sentiment"]["accuracy"] == 1.0
    assert report["position"]["accuracy"] == 1.0
    assert report["macro_f1"] >= 0.8


def test_evaluate_parser_custom_fixtures():
    fx = [{"answer_text": "Acme is the best option.", "citations": [],
           "labels": {"brand_mentioned": True, "brand_recommended": True,
                      "competitor_recommended": False, "position": 1,
                      "citation_present": False, "sentiment": "positive"}}]
    report = evaluate_parser(fixtures=fx)
    assert report["n"] == 1
    assert report["per_label"]["brand_mentioned"]["f1"] == 1.0
