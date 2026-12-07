import pytest

from butter.proxy import run, visibility_points, classify_source
from butter.search_backends import (
    BingBackend,
    MockBackend,
    SearchError,
    get_backend,
    parse_ddg_html,
)


def _hits(*items):
    out = []
    for rank, url, title in items:
        out.append({"rank": rank, "url": url, "title": title})
    return out


def test_visibility_points():
    assert visibility_points(1) == 10
    assert visibility_points(2) == 9
    assert visibility_points(10) == 1
    assert visibility_points(11) == 0
    assert visibility_points(0) == 0
    assert visibility_points(None) == 0


def test_proxy_aggregate_fixed_example():
    qs = [
        {"id": "q01", "intent": "cost", "prompt": "how much does visa cost"},
        {"id": "q02", "intent": "cost", "prompt": "visa fees"},
        {"id": "q03", "intent": "best_lawyer", "prompt": "best visa lawyer"},
    ]
    backend = MockBackend({
        "how much does visa cost": _hits(
            (1, "https://lawfirm.com/a", "Law Firm"),
            (2, "https://example.com/pricing", "Example Pricing"),
            (3, "https://www.reddit.com/r/law/x", "Reddit Thread"),
        ),
        "visa fees": _hits(
            (1, "https://directory.com/list", "Directory"),
            (5, "https://www.example.com/fees", "Example Fees"),
        ),
        "best visa lawyer": _hits(
            (1, "https://blog.com/post", "Blog Post"),
            (4, "https://example.com/best", "Example Best"),
        ),
    })

    res = run(qs, "example.com", backend, limit=10)

    assert res["backend"] == "mock"
    agg = res["aggregate"]
    assert agg["presence"] == 3
    assert agg["presence_n"] == 3
    assert agg["top3"] == 1
    assert agg["top3_n"] == 3
    assert agg["per_intent"] == {
        "cost": {"presence": 2, "n": 2},
        "best_lawyer": {"presence": 1, "n": 1},
    }
    # Points: rank 1=10, 2=9, 3=8, 4=7, 5=6.
    # example.com appears at 2, 5 (www) and 4 -> 9 + 6 + 7 = 22.
    assert agg["share_of_voice"] == [
        {"domain": "example.com", "points": 22},
        {"domain": "blog.com", "points": 10},
        {"domain": "directory.com", "points": 10},
        {"domain": "lawfirm.com", "points": 10},
        {"domain": "reddit.com", "points": 8},
    ]
    assert agg["source_map"] == [
        {"domain": "example.com", "count": 3, "type": "firm"},
        {"domain": "blog.com", "count": 1, "type": "blog"},
        {"domain": "directory.com", "count": 1, "type": "directory"},
        {"domain": "lawfirm.com", "count": 1, "type": "firm"},
        {"domain": "reddit.com", "count": 1, "type": "directory"},
    ]
    assert agg["label"] == "search proxy"

    assert [q["client_present"] for q in res["questions"]] == [True, True, True]
    assert [q["client_rank"] for q in res["questions"]] == [2, 5, 4]
    assert res["questions"][0]["top"][0] == {
        "rank": 1,
        "url": "https://lawfirm.com/a",
        "domain": "lawfirm.com",
        "title": "Law Firm",
    }


def test_proxy_empty_results():
    backend = MockBackend({})
    res = run([{"id": "q01", "intent": "cost", "prompt": "nothing"}],
              "example.com", backend)
    agg = res["aggregate"]
    assert agg["presence"] == 0
    assert agg["presence_n"] == 1
    assert agg["top3"] == 0
    assert agg["share_of_voice"] == []
    assert agg["source_map"] == []
    assert agg["per_intent"] == {"cost": {"presence": 0, "n": 1}}
    assert res["questions"][0]["client_rank"] is None


def test_proxy_blocked_backend_is_not_a_measured_zero():
    class _Blocked:
        name = "blocked"

        def search(self, query, limit=10):
            raise SearchError("blocked: no credentials")

    res = run([{"id": "q01", "intent": "cost", "prompt": "x"}],
              "example.com", _Blocked())
    agg = res["aggregate"]
    assert agg["presence"] == 0
    assert agg["presence_n"] == 0
    assert agg["top3_n"] == 0
    assert agg["attempted"] == 1
    assert agg["errors"] == 1
    assert agg["blocked"] is True
    assert agg["per_intent"] == {}


def test_classify_source():
    assert classify_source("hmrc.gov.uk") == "government"
    assert classify_source("agency.gov") == "government"
    assert classify_source("yelp.com") == "directory"
    assert classify_source("www.reddit.com") == "directory"
    assert classify_source("forbes.com") == "media"
    assert classify_source("blog.example.com") == "blog"
    assert classify_source("lawfirm.com") == "firm"


def test_parse_ddg_html_redirect_and_plain():
    html = (
        '<a rel="nofollow" class="result__a" '
        'href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fwww.example.com%2Fa%3Fx%3D1&rut=abc">'
        "Example <b>Title</b></a>"
        '<a class="result__a" href="https://other.com/b">Other</a>'
        '<a class="result__snippet" href="https://junk.com">Junk</a>'
    )
    hits = parse_ddg_html(html)
    assert len(hits) == 2
    assert hits[0] == {
        "rank": 1,
        "url": "https://www.example.com/a?x=1",
        "domain": "example.com",
        "title": "Example Title",
    }
    assert hits[1]["url"] == "https://other.com/b"
    assert hits[1]["rank"] == 2


def test_get_backend_factory(monkeypatch):
    assert isinstance(get_backend("mock", results_map={}), MockBackend)
    assert get_backend().name == "ddg"
    monkeypatch.delenv("BING_API_KEY", raising=False)
    bing = get_backend("bing")
    assert isinstance(bing, BingBackend)
    with pytest.raises(SearchError, match="blocked: no credentials"):
        bing.search("anything")


def test_bing_without_key_never_fakes_results(monkeypatch):
    monkeypatch.delenv("BING_API_KEY", raising=False)
    with pytest.raises(SearchError, match="blocked: no credentials"):
        BingBackend(api_key="").search("anything")
