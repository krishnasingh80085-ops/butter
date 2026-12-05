"""Tests for butter.gsc — GSC / Bing / GA4 adapters (fixture-tested, no live calls)."""
import json
from argparse import Namespace
from datetime import date, timedelta

from butter import gsc
from butter.gsc import (
    AdapterError,
    BingWebmasterAdapter,
    GA4Adapter,
    SearchConsoleAdapter,
)


class _FakeResp:
    def __init__(self, data, status=200):
        self._data = data
        self.status = status

    def read(self):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _write_creds(tmp_path, body):
    p = tmp_path / "creds.json"
    p.write_text(json.dumps(body), encoding="utf-8")
    return str(p)


def _headers(req):
    return {k.lower(): v for k, v in req.headers.items()}


def _capturing_urlopen(captured, canned):
    def fake_urlopen(req, timeout=None):
        captured["method"] = req.get_method()
        captured["url"] = req.full_url
        captured["headers"] = _headers(req)
        if req.data is not None:
            captured["payload"] = json.loads(req.data.decode("utf-8"))
        return _FakeResp(json.dumps(canned).encode())

    return fake_urlopen


# --- availability --------------------------------------------------------- #

def test_gsc_available_false_without_creds(monkeypatch):
    monkeypatch.delenv("GSC_CREDENTIALS", raising=False)
    assert SearchConsoleAdapter().available() is False


def test_gsc_available_true_with_creds(monkeypatch):
    monkeypatch.setenv("GSC_CREDENTIALS", "some/path.json")
    assert SearchConsoleAdapter().available() is True


def test_bing_available_false_without_key(monkeypatch):
    monkeypatch.delenv("BING_WEBMASTER_KEY", raising=False)
    assert BingWebmasterAdapter().available() is False


def test_ga4_available_requires_both_env_vars(monkeypatch):
    monkeypatch.delenv("GA4_PROPERTY_ID", raising=False)
    monkeypatch.delenv("GA4_CREDENTIALS", raising=False)
    assert GA4Adapter().available() is False
    monkeypatch.setenv("GA4_PROPERTY_ID", "123456")
    assert GA4Adapter().available() is False
    monkeypatch.setenv("GA4_CREDENTIALS", "tok")
    assert GA4Adapter().available() is True


# --- GSC request shape + parse ------------------------------------------- #

def test_gsc_query_builds_correct_request(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "GSC_CREDENTIALS",
        _write_creds(tmp_path, {"client_email": "x@y", "access_token": "tok-123"}),
    )
    captured = {}
    canned = {"rows": [
        {"keys": ["best crm"], "clicks": 5, "impressions": 120,
         "ctr": 0.0417, "position": 3.2},
    ]}
    monkeypatch.setattr(
        "urllib.request.urlopen", _capturing_urlopen(captured, canned))

    rows = SearchConsoleAdapter().query_search_performance("example.com", days=28)

    assert captured["method"] == "POST"
    assert captured["url"] == (
        "https://www.googleapis.com/webmasters/v3/sites/example.com/searchAnalytics/query"
    )
    assert captured["headers"]["authorization"] == "Bearer tok-123"
    assert captured["payload"]["dimensions"] == ["query"]
    assert captured["payload"]["rowLimit"] == 100
    end = date.today()
    assert captured["payload"]["startDate"] == (end - timedelta(days=27)).isoformat()
    assert captured["payload"]["endDate"] == end.isoformat()
    assert rows[0]["query"] == "best crm"


def test_gsc_parses_canned_response():
    payload = {"rows": [
        {"keys": ["how to grow"], "clicks": 2, "impressions": 50,
         "ctr": 0.04, "position": 8.0},
        {"keys": ["what is butter"], "clicks": 9, "impressions": 300,
         "ctr": 0.03, "position": 1.5},
    ]}
    rows = SearchConsoleAdapter().parse(payload)
    assert rows == [
        {"query": "how to grow", "clicks": 2, "impressions": 50,
         "ctr": 0.04, "position": 8.0},
        {"query": "what is butter", "clicks": 9, "impressions": 300,
         "ctr": 0.03, "position": 1.5},
    ]


def test_gsc_query_without_creds_raises(monkeypatch):
    monkeypatch.delenv("GSC_CREDENTIALS", raising=False)
    try:
        SearchConsoleAdapter().query_search_performance("example.com")
    except AdapterError as e:
        assert "no credentials" in str(e)
    else:
        raise AssertionError("expected AdapterError")


# --- Bing / GA4 request shapes -------------------------------------------- #

def test_bing_builds_correct_request(monkeypatch):
    monkeypatch.setenv("BING_WEBMASTER_KEY", "bing-key-1")
    captured = {}
    monkeypatch.setattr(
        "urllib.request.urlopen", _capturing_urlopen(captured, {"data": []}))

    BingWebmasterAdapter().query_search_performance("example.com", days=28)

    assert captured["method"] == "GET"
    assert captured["url"].startswith("https://api.bing.com/webmaster/v3/example.com/QueryStats")
    assert "startDate=" in captured["url"] and "endDate=" in captured["url"]
    assert captured["headers"]["api-key"] == "bing-key-1"


def test_ga4_builds_correct_request(monkeypatch, tmp_path):
    monkeypatch.setenv("GA4_PROPERTY_ID", "123456")
    monkeypatch.setenv("GA4_CREDENTIALS", _write_creds(tmp_path, {"access_token": "ga4-tok"}))
    captured = {}
    monkeypatch.setattr(
        "urllib.request.urlopen", _capturing_urlopen(captured, {"rows": []}))

    GA4Adapter().query_search_performance("example.com", days=28)

    assert captured["method"] == "POST"
    assert captured["url"] == (
        "https://analyticsdata.googleapis.com/v1beta/properties/123456:runReport"
    )
    assert captured["headers"]["authorization"] == "Bearer ga4-tok"
    assert captured["payload"]["dimensions"] == [{"name": "sessionSource"}]
    assert any(m["name"] == "sessions" for m in captured["payload"]["metrics"])


def test_ga4_parses_canned_response():
    payload = {"rows": [
        {"dimensionValues": [{"value": "google"}],
         "metricValues": [{"value": "1200"}, {"value": "800"}, {"value": "42"}]},
    ]}
    rows = GA4Adapter().parse(payload)
    assert rows == [{"source": "google", "sessions": 1200.0,
                     "engaged_sessions": 800.0, "conversions": 42.0}]


# --- CLI ------------------------------------------------------------------- #

def test_cli_report_blocked_without_creds(monkeypatch, capsys):
    monkeypatch.delenv("GSC_CREDENTIALS", raising=False)
    args = Namespace(domain="example.com", source="gsc", days=28, json=False)
    assert gsc.cmd_report(args) == 0
    assert "blocked: no credentials" in capsys.readouterr().out


def test_cli_report_blocked_json(monkeypatch, capsys):
    monkeypatch.delenv("GSC_CREDENTIALS", raising=False)
    args = Namespace(domain="example.com", source="gsc", days=28, json=True)
    assert gsc.cmd_report(args) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["blocked"] == "no credentials"
