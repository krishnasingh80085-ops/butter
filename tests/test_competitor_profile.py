"""Offline tests for butter.competitor_profile. No network: fetch is injected."""
from butter import competitor_profile, crawlers

HTML = """<!doctype html>
<html><head>
<title>Acme Immigration Law | Startup Visas</title>
<script type="application/ld+json">
{"@context": "https://schema.org", "@graph": [
  {"@type": "Organization", "name": "Acme", "url": "https://acme.example/"},
  {"@type": "Review", "reviewRating": {"@type": "Rating", "ratingValue": "5"}}
]}
</script>
</head><body>
<h1>Startup visa lawyers</h1>
<p>Our flat fee is $2,500 for the initial filing.</p>
<p>Read our client reviews and ratings.</p>
<p>We are a law firm working with founders.</p>
</body></html>"""

LLMS_TXT = """# acme.example

## Guides

- [Startup visas](https://acme.example/startup-visas)
"""

SITEMAP = """<?xml version="1.0" encoding="UTF-8"?>
<urlset><url><loc>https://acme.example/</loc></url>
<url><loc>https://acme.example/startup-visas</loc></url></urlset>"""

ROBOTS = "User-agent: *\nAllow: /\n"

PAGES = {
    "https://acme.example/": (200, HTML),
    "https://acme.example/llms.txt": (200, LLMS_TXT),
    "https://acme.example/sitemap.xml": (200, SITEMAP),
    "https://acme.example/robots.txt": (200, ROBOTS),
}


def make_fetch(pages=PAGES, calls=None):
    def _fetch(url):
        if calls is not None:
            calls.append(url)
        return pages.get(url, (404, ""))

    return _fetch


def test_profile_reads_schema_pricing_reviews(tmp_path):
    calls = []
    result = competitor_profile.profile(["acme.example"], fetch=make_fetch(calls=calls))

    assert len(result) == 1
    row = result[0]
    assert row["domain"] == "acme.example"
    assert row["note"] == ""
    assert row["pricing_visible"] is True
    assert row["review_visible"] is True
    assert "Organization" in row["schema_types"]
    assert "Review" in row["schema_types"]
    assert row["type"] == "firm"
    # llms.txt must be real text and pass butter.llmstxt, not be an HTML page.
    assert row["llms_txt_ok"] is True
    assert row["sitemap_size"] == 2
    assert row["robots_ai_allowed"] == len(crawlers.token_statuses(ROBOTS))
    assert row["robots_ai_allowed"] > 0
    # No live crawl with an injected fetcher, so the score is not measured.
    assert row["ready_score"] is None
    assert row["questions_appeared"] == 0
    assert row["top3"] == 0
    assert row["visibility_points"] == 0
    assert "https://acme.example/" in calls


def test_html_page_at_llms_txt_is_not_ok():
    pages = dict(PAGES)
    pages["https://acme.example/llms.txt"] = (200, HTML)
    row = competitor_profile.profile(["acme.example"], fetch=make_fetch(pages))[0]
    assert row["llms_txt_ok"] is False


def test_blocked_site_says_blocked_to_our_script():
    calls = []

    def _fetch(url):
        calls.append(url)
        return 403, "forbidden"

    row = competitor_profile.profile(["blocked.example"], fetch=_fetch)[0]

    assert row["domain"] == "blocked.example"
    assert row["note"] == "blocked to our script"
    assert "blocks AI bots" not in row["note"]
    assert row["schema_types"] == []
    assert row["pricing_visible"] is False
    assert row["review_visible"] is False
    assert row["llms_txt_ok"] is False
    assert row["sitemap_size"] == 0
    assert row["robots_ai_allowed"] == 0
    assert row["ready_score"] is None
    # A blocked site is not hammered with four more requests.
    assert calls == ["https://blocked.example/"]


def test_unreachable_site_is_not_called_a_bot_block():
    row = competitor_profile.profile(["down.example"],
                                     fetch=lambda url: (0, "dns failure"))[0]
    assert row["note"] == "unreachable to our script"
    assert "blocks AI bots" not in row["note"]
    assert row["ready_score"] is None


def test_proxy_aggregate_fills_visibility_numbers():
    aggregate = {
        "presence": 0.4,
        "share_of_voice": [
            {"domain": "other.example", "questions_appeared": 9, "top3": 4,
             "visibility_points": 12},
            {"domain": "acme.example", "questions_appeared": 5, "top3": 2,
             "visibility_points": 9},
        ],
    }
    row = competitor_profile.profile(["acme.example"], fetch=make_fetch(),
                                     proxy_aggregate=aggregate)[0]
    assert row["questions_appeared"] == 5
    assert row["top3"] == 2
    assert row["visibility_points"] == 9


def test_proxy_aggregate_accepts_per_domain_mapping_and_ignores_unknown():
    aggregate = {"acme.example": {"questions": 3, "top_3": 1, "points": 4}}
    rows = competitor_profile.profile(["acme.example", "new.example"],
                                      fetch=make_fetch(), proxy_aggregate=aggregate)
    assert rows[0]["questions_appeared"] == 3
    assert rows[0]["top3"] == 1
    assert rows[0]["visibility_points"] == 4
    assert rows[1]["questions_appeared"] == 0
    assert rows[1]["top3"] == 0
    assert rows[1]["visibility_points"] == 0


def test_profile_accepts_bare_string_and_dedupes():
    rows = competitor_profile.profile("acme.example", fetch=make_fetch())
    assert [r["domain"] for r in rows] == ["acme.example"]
    rows = competitor_profile.profile(["https://www.acme.example/x", "acme.example"],
                                      fetch=make_fetch())
    assert [r["domain"] for r in rows] == ["acme.example"]
