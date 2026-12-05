from butter.ax import (
    AI_CRAWLERS,
    coverage,
    extract_jsonld,
    fetch_llms_txt,
    identify_crawler,
    parse_crawler_log,
    parse_robots,
)


def test_identify_crawler():
    c = identify_crawler(
        "Mozilla/5.0 (compatible; GPTBot/1.0; +https://openai.com/gptbot)")
    assert c is not None
    assert "search" in c["purpose"] or "training" in c["purpose"]
    assert c["name"] == "GPTBot"
    # never claim identity from UA alone
    assert c["identity"] == "inferred"


def test_identify_crawler_case_insensitive_and_unknown():
    assert identify_crawler("gptbot/2.1")["name"] == "GPTBot"
    assert identify_crawler("curl/8.0.1") is None
    assert identify_crawler("") is None
    assert identify_crawler(None) is None


def test_ai_crawlers_table_vendored():
    for key in ("GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot",
                "PerplexityBot", "Google-Extended", "GoogleOther", "Applebot"):
        assert key in AI_CRAWLERS


def test_parse_robots():
    p = parse_robots(
        "User-agent: *\n"
        "Disallow: /admin\n"
        "Allow: /admin/public\n"
        "Sitemap: https://example.com/sitemap.xml\n"
    )
    assert any(r["path"] == "/admin" and r["type"] == "disallow"
               for r in p["rules"])
    assert any(r["path"] == "/admin/public" and r["type"] == "allow"
               for r in p["rules"])
    assert p["sitemaps"] == ["https://example.com/sitemap.xml"]


def test_fetch_llms_txt_present(monkeypatch):
    content = b"# Example\n\n## Docs\n\n- [API](/api.md): reference\n"
    monkeypatch.setattr(
        "butter.ax.fetch_page",
        lambda url, timeout=10: (200, content, "text/plain"),
    )
    r = fetch_llms_txt("example.com")
    assert r["present"] is True
    titles = [s["title"] for s in r["sections"]]
    assert "Example" in titles
    assert "Docs" in titles


def test_fetch_llms_txt_absent(monkeypatch):
    monkeypatch.setattr(
        "butter.ax.fetch_page",
        lambda url, timeout=10: (404, b"", "text/html"),
    )
    r = fetch_llms_txt("example.com")
    assert r["present"] is False
    assert r["status"] == 404


def test_parse_crawler_log():
    line = (
        '203.0.113.5 - - [10/Oct/2026:13:55:36 +0000] '
        '"GET /pricing HTTP/1.1" 200 2326 "-" '
        '"Mozilla/5.0 (compatible; GPTBot/1.0)"'
    )
    recs = parse_crawler_log([line])
    assert recs[0]["ip"] == "203.0.113.5"
    assert recs[0]["url"] == "/pricing"
    assert recs[0]["status"] == 200
    assert "search" in recs[0]["purpose"] or "training" in recs[0]["purpose"]


def test_parse_crawler_log_ignores_blank_and_non_crawler():
    line = '127.0.0.1 - - [10/Oct/2026:13:55:36 +0000] "GET / HTTP/1.1" 200 1 "-" "curl/8.0"'
    recs = parse_crawler_log(["", line])
    assert len(recs) == 1
    assert recs[0]["purpose"] is None


def test_coverage():
    c = coverage(["a", "b", "c"], ["a", "c", "d"])
    assert c["covered"] == ["a", "c"]
    assert c["missing"] == ["b"]
    assert c["total"] == 3


def test_extract_jsonld():
    html = (
        '<html><head><script type="application/ld+json">'
        '{"@context": "https://schema.org", "@type": "Organization", "name": "Acme"}'
        "</script></head><body></body></html>"
    )
    blocks = extract_jsonld(html)
    assert len(blocks) == 1
    assert blocks[0]["json"]["@type"] == "Organization"
    assert blocks[0]["error"] is None


def test_extract_jsonld_broken_block():
    html = '<script type="application/ld+json">{not json</script>'
    blocks = extract_jsonld(html)
    assert len(blocks) == 1
    assert blocks[0]["json"] is None
    assert blocks[0]["error"]
