"""Tests for butter.presence — deterministic directory-presence audit."""
import json
from argparse import Namespace

from butter import presence as presence_mod
from butter.presence import presence_audit


def _platform(name, url, category, authority, sample_profile=""):
    return {
        "name": name,
        "url": url,
        "category": category,
        "authority": authority,
        "link_type": "dofollow",
        "effort": "low",
        "indexable": True,
        "sample_profile": sample_profile,
    }


def _page(url, title="", links=None):
    return {
        "url": url,
        "status": 200,
        "title": title,
        "meta_description": "",
        "canonical": "",
        "internal_links": links or [],
    }


def test_referenced_platform_listed_and_gaps_sorted_by_authority():
    platforms = [
        _platform("Zorpedia", "https://zorpedia.example", "directories", 90),
        _platform("AlphaDir", "https://alpha.example", "directories", 60),
        _platform("BetaHub", "https://beta.example", "communities", 30),
    ]
    pages = [
        _page("https://acme.com/", "Acme home",
              links=["https://zorpedia.example/profile/acme",
                     "https://acme.com/about"]),
    ]
    result = presence_audit("acme.com", platforms=platforms, pages=pages)

    listed_names = [e["name"] for e in result["listed"]]
    assert "Zorpedia" in listed_names
    assert "AlphaDir" not in listed_names

    # gaps sorted by authority desc
    gap_auth = [e["authority"] for e in result["gaps"]]
    assert gap_auth == sorted(gap_auth, reverse=True)
    assert gap_auth == [60, 30]


def test_sample_profile_detection_labelled_heuristic():
    platforms = [
        _platform("LinkNet", "https://linknet.example", "social", 80,
                  sample_profile="https://www.linknet.example/company/acme"),
        _platform("OtherDir", "https://other.example", "directories", 50),
    ]
    pages = [_page("https://acme.com/", "Acme")]
    result = presence_audit("acme.com", platforms=platforms, pages=pages)

    linknet = next(e for e in result["listed"] if e["name"] == "LinkNet")
    assert linknet["detection"] == "heuristic"
    assert linknet["matched_via"] == "sample_profile"
    # platform without a sample_profile and no crawl reference is a gap
    assert "OtherDir" in [e["name"] for e in result["gaps"]]


def test_crawl_detection_labelled_heuristic():
    platforms = [_platform("Zorpedia", "https://zorpedia.example", "directories", 90)]
    pages = [_page("https://acme.com/", "Acme",
                   links=["https://zorpedia.example/profile/acme"])]
    result = presence_audit("acme.com", platforms=platforms, pages=pages)
    assert result["listed"][0]["detection"] == "heuristic"
    assert result["listed"][0]["matched_via"] == "crawl"


def test_category_and_top_filter():
    platforms = [
        _platform("DirA", "https://dira.example", "directories", 70),
        _platform("DirB", "https://dirb.example", "directories", 40),
        _platform("ComA", "https://coma.example", "communities", 99),
    ]
    pages = [_page("https://acme.com/", "Acme")]
    result = presence_audit("acme.com", category="directories", top=1,
                            platforms=platforms, pages=pages)
    assert result["summary"]["total_platforms"] == 2
    assert [e["name"] for e in result["gaps"]] == ["DirA"]
    assert result["summary"]["gap_count"] == 2  # top truncates display, not the tally


def test_presence_audit_crawls_when_pages_omitted(monkeypatch):
    platforms = [_platform("DirX", "https://dirx.example", "directories", 88)]
    captured = {}

    def fake_crawl(domain, start_url, **kwargs):
        captured["domain"] = domain
        captured["start_url"] = start_url
        return [_page("https://acme.com/", "Acme")]

    monkeypatch.setattr("butter.crawl.crawl", fake_crawl)
    monkeypatch.setattr("butter.presence.load_platforms", lambda: platforms)
    result = presence_audit("acme.com")
    assert captured["domain"] == "acme.com"
    assert captured["start_url"] == "https://acme.com"
    assert result["summary"]["total_platforms"] == 1
    assert result["gaps"][0]["name"] == "DirX"


def test_cmd_audit_json_cli(monkeypatch, capsys):
    platforms = [_platform("DirX", "https://dirx.example", "directories", 88)]
    monkeypatch.setattr("butter.presence.load_platforms", lambda: platforms)
    monkeypatch.setattr(
        "butter.crawl.crawl",
        lambda domain, start_url, **kw: [_page("https://acme.com/", "Acme")],
    )
    args = Namespace(domain="acme.com", category=None, top=None, json=True)
    assert presence_mod.cmd_audit(args) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["summary"]["total_platforms"] == 1
    assert data["gaps"][0]["name"] == "DirX"
