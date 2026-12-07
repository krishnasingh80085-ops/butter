"""Offline tests for butter.site_audit. No network: fetch is always injected."""
from __future__ import annotations

import json

import pytest

from butter.contracts import PageRecord
from butter.site_audit import audit_site, main, parse_page

BASE = "https://example.com/"


def _html(
    title: str = "A useful page title for the test",
    desc: str = "A meta description that is long enough for an answer engine to quote.",
    h1s=("Heading",),
    words: int = 400,
    imgs=(),
    jsonld: dict | None = None,
    date: bool = False,
    author: bool = False,
) -> str:
    h1 = "".join(f"<h1>{h}</h1>" for h in h1s)
    img = ""
    for alt in imgs:
        img += "<img src=\"/i.png\">" if alt is None else f'<img src="/i.png" alt="{alt}">'
    meta_author = '<meta name="author" content="Jane Doe">' if author else ""
    date_html = '<time datetime="2026-05-01">May 2026</time>' if date else ""
    ld = ""
    if jsonld is not None:
        ld = f'<script type="application/ld+json">{json.dumps(jsonld)}</script>'
    return (
        "<!doctype html><html><head>"
        f"<title>{title}</title>"
        f'<meta name="description" content="{desc}">'
        f"{meta_author}{ld}</head><body>"
        f"{h1}{img}<p>{'word ' * words}</p>{date_html}"
        "</body></html>"
    )


ARTICLE_LD = {
    "@context": "https://schema.org",
    "@type": "Article",
    "headline": "How the process works",
    "datePublished": "2026-04-01",
    "author": {"@type": "Person", "name": "Jane Doe"},
}

PERSON_LD = {
    "@context": "https://schema.org",
    "@type": "Person",
    "name": "Jane Doe",
    "sameAs": ["https://x.com/janedoe", "https://linkedin.com/in/janedoe"],
}


def build_site() -> dict[str, tuple[int, str]]:
    pages = {
        BASE: (200, _html(
            title="Example Home Page For Testing",
            imgs=("A described image", "Another described image"),
            date=True,
            author=True,
            jsonld=PERSON_LD,
        )),
        BASE + "thin": (200, _html(title="Thin Page With Too Little Content", words=50)),
        BASE + "multi": (200, _html(title="Page With Two Headings", h1s=("One", "Two"), date=True, author=True)),
        BASE + "images": (200, _html(
            title="Page With Images Missing Alt Text",
            imgs=("A real description", None, ""),
            date=True,
            author=True,
        )),
        BASE + "blog/post": (200, _html(
            title="How The Process Works Explained",
            words=500,
            jsonld=ARTICLE_LD,
        )),
    }
    sitemap = (
        "<?xml version=\"1.0\"?>"
        "<urlset>"
        f"<url><loc>{BASE}</loc></url>"
        f"<url><loc>{BASE}thin</loc></url>"
        f"<url><loc>{BASE}multi</loc></url>"
        f"<url><loc>{BASE}images</loc></url>"
        f"<url><loc>{BASE}blog/post</loc></url>"
        "</urlset>"
    )
    pages["https://example.com/robots.txt"] = (
        200,
        "User-agent: *\nAllow: /\nSitemap: https://example.com/sitemap.xml\n",
    )
    pages["https://example.com/sitemap.xml"] = (200, sitemap)
    return pages


def fake_fetch(pages: dict[str, tuple[int, str]]):
    def fetch(url: str):
        return pages.get(url, (404, ""))
    return fetch


def test_audit_flags_and_aggregates():
    audit = audit_site("example.com", fetch=fake_fetch(build_site()))

    assert audit["domain"] == "example.com"
    assert audit["site"]["page_count"] == 5
    records = {p["url"]: p for p in audit["pages"]}

    thin = records[BASE + "thin"]
    assert "thin" in thin["issues"]
    assert "missing_date" in thin["issues"]
    assert "missing_author" in thin["issues"]

    multi = records[BASE + "multi"]
    assert multi["h1_count"] == 2
    assert multi["h1"] == "One"
    assert "multi_h1" in multi["issues"]
    assert "thin" not in multi["issues"]

    images = records[BASE + "images"]
    assert images["images"] == 3
    assert images["images_missing_alt"] == 2
    assert "no_alt" in images["issues"]

    blog = records[BASE + "blog/post"]
    assert "Article" in blog["schema_types"]
    assert blog["has_date"] is True
    assert blog["has_author"] is True
    assert blog["issues"] == []

    site = audit["site"]
    assert site["thin_pages"] == [BASE + "thin"]
    assert site["multi_h1_pages"] == [BASE + "multi"]
    assert site["images"] == 5
    assert site["images_missing_alt"] == 2
    assert site["schema_inventory"]["Article"] == 1
    assert site["schema_inventory"]["Person"] == 2  # homepage Person + Article author
    assert "https://x.com/janedoe" in site["sameas"]
    assert "https://linkedin.com/in/janedoe" in site["sameas"]


def test_ready_score_and_components():
    audit = audit_site("example.com", fetch=fake_fetch(build_site()))
    site = audit["site"]

    assert isinstance(site["ready_score"], float)
    assert 0.0 <= site["ready_score"] <= 100.0
    assert site["ready_score"] not in (0.0, 100.0)  # fixture is deliberately mixed
    assert site["ready_components"]
    for name, value in site["ready_components"].items():
        assert isinstance(name, str)
        assert 0.0 <= value <= 1.0
    assert "article_schema" in site["ready_components"]  # a blog page exists


def test_page_records_match_contract():
    audit = audit_site("example.com", fetch=fake_fetch(build_site()))
    expected = set(PageRecord.__annotations__)
    for page in audit["pages"]:
        assert set(page) == expected
        assert isinstance(page["status"], int)
        assert isinstance(page["schema_types"], list)
        assert isinstance(page["issues"], list)


def test_blog_page_without_article_schema_is_flagged():
    pages = {
        "https://example.com/robots.txt": (404, ""),
        "https://example.com/sitemap.xml": (
            200,
            "<urlset><url><loc>https://example.com/</loc></url>"
            "<url><loc>https://example.com/blog/plain</loc></url></urlset>",
        ),
        "https://example.com/": (200, _html()),
        "https://example.com/blog/plain": (200, _html(title="A Blog Post Without Any Schema", date=True, author=True)),
    }
    audit = audit_site("example.com", max_pages=5, fetch=fake_fetch(pages))
    record = {p["url"]: p for p in audit["pages"]}["https://example.com/blog/plain"]
    assert "no_article_schema" in record["issues"]


def test_bfs_fallback_when_no_sitemap():
    home = _html(title="Home Page With An Internal Link", date=True, author=True)
    home = home.replace("<body>", '<body><a href="/a">A</a>')
    a_page = _html(title="Page A With An Internal Link", date=True, author=True)
    a_page = a_page.replace("<body>", '<body><a href="/b">B</a><a href="https://elif.com/x">out</a>')
    pages = {
        "https://example.com/robots.txt": (404, ""),
        "https://example.com/": (200, home),
        "https://example.com/a": (200, a_page),
        "https://example.com/b": (200, _html(title="Page B With No Further Links", date=True, author=True)),
    }
    audit = audit_site("example.com", max_pages=10, fetch=fake_fetch(pages))
    urls = [p["url"] for p in audit["pages"]]
    assert urls == [BASE, BASE + "a", BASE + "b"]
    assert audit["site"]["page_count"] == 3


def test_sitemap_index_is_followed():
    pages = {
        "https://example.com/robots.txt": (404, ""),
        "https://example.com/sitemap.xml": (
            200,
            "<sitemapindex><sitemap><loc>https://example.com/sm1.xml</loc></sitemap></sitemapindex>",
        ),
        "https://example.com/sm1.xml": (
            200,
            "<urlset><url><loc>https://example.com/</loc></url>"
            "<url><loc>https://example.com/one</loc></url></urlset>",
        ),
        BASE: (200, _html(date=True, author=True)),
        "https://example.com/one": (200, _html(title="One Page From A Sitemap Index", date=True, author=True)),
    }
    audit = audit_site("example.com", max_pages=5, fetch=fake_fetch(pages))
    urls = [p["url"] for p in audit["pages"]]
    assert BASE in urls
    assert "https://example.com/one" in urls


def test_http_error_page_is_flagged_and_not_counted_as_thin():
    record, _ = parse_page("https://example.com/gone", 404, "")
    assert record["issues"] == ["http_error"]
    assert "thin" not in record["issues"]


def test_main_handles_help():
    with pytest.raises(SystemExit):
        main(["--help"])
