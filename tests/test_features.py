from butter.features import analyze_features, structural_score

RICH_HTML = """
<html><head><title>What is widget marketing?</title></head>
<body>
<h1>Widget marketing is the practice of promoting widgets</h1>
<p>Widget marketing is the practice of promoting widgets through content that AI systems cite. It focuses on structure and evidence.</p>
<h2>Key statistics</h2>
<p><strong>45%</strong> of buyers choose widgets after reading a comparison.</p>
<p><strong>2 million</strong> widgets sold in 2024.</p>
<ul><li>Durable</li><li>Fast</li></ul>
<table><tr><td>Plan</td><td>Price</td></tr><tr><td>Basic</td><td>$10</td></tr></table>
<h3>Nested detail</h3>
<p>More detail here.</p>
</body></html>
"""

BARE_HTML = "<html><head><title>Thing</title></head><body><h1>Thing</h1><p>Some text.</p></body></html>"

SKIP_HTML = "<html><body><h1>Title</h1><h3>Jumped straight to h3</h3><p>Body.</p></body></html>"

FAQ_HTML = """<html><head>
<script type="application/ld+json">
{"@context":"https://schema.org","@type":"FAQPage","mainEntity":[{"@type":"Question","name":"What is it?","acceptedAnswer":{"@type":"Answer","text":"It is a thing."}}]}
</script>
</head><body><h1>FAQ</h1><p>Questions and answers below.</p></body></html>"""

FAQ_HEADINGS_HTML = """<html><body>
<h1>Pricing</h1><p>Details.</p>
<h2>Billing</h2><h3>How do I pay?</h3><p>Answer one.</p>
<h2>Refunds</h2><h3>Can I get a refund?</h3><p>Answer two.</p>
</body></html>"""


def test_analyze_features_counts_rich_page():
    f = analyze_features(RICH_HTML)
    assert f["tables"] == 1
    assert f["lists"] == 1
    assert f["answer_first"] is True
    assert f["stat_blocks"] == 2
    assert f["heading_hierarchy"] is True


def test_answer_first_false_for_bare_page():
    f = analyze_features(BARE_HTML)
    assert f["answer_first"] is False
    assert f["tables"] == 0
    assert f["lists"] == 0


def test_heading_skip_detected():
    assert analyze_features(SKIP_HTML)["heading_hierarchy"] is False
    # and a proper h1->h2->h3 sequence is not a skip
    assert analyze_features(RICH_HTML)["heading_hierarchy"] is True


def test_faq_and_schema_detected():
    f = analyze_features(FAQ_HTML)
    assert f["faq"] is True
    assert f["schema"] is True


def test_faq_from_repeated_h2_h3_headings():
    f = analyze_features(FAQ_HEADINGS_HTML)
    assert f["faq"] is True
    assert f["schema"] is False


def test_structural_score_rich_beats_bare():
    rich = structural_score("example.com", [{"url": "https://example.com/", "html": RICH_HTML}])
    bare = structural_score("example.com", [{"url": "https://example.com/", "html": BARE_HTML}])
    assert rich["score"] > bare["score"]
    assert 0.0 <= rich["score"] <= 100.0
    assert 0.0 <= bare["score"] <= 100.0


def test_structural_score_heading_skip_reported():
    r = structural_score("example.com", [{"url": "https://example.com/", "html": SKIP_HTML}])
    assert r["features"]["heading_hierarchy"] is False


def test_structural_score_empty_pages():
    r = structural_score("example.com", [])
    assert r["score"] == 0.0
    assert r["pages_analyzed"] == 0
    assert r["features"]["tables"] == 0
    assert r["features"]["schema"] is False


def test_structural_score_fetches_when_no_html(monkeypatch):
    monkeypatch.setattr("butter.features._fetch", lambda url, timeout=5: (200, RICH_HTML))
    r = structural_score("example.com", [{"url": "https://example.com/"}])
    assert r["pages_analyzed"] == 1
    assert r["features"]["tables"] == 1


def test_structural_score_normalizes_domain():
    r = structural_score("https://www.Example.com/path", [{"url": "https://example.com/", "html": RICH_HTML}])
    assert r["domain"] == "example.com"
