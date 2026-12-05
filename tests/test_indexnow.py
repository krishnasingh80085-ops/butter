import json

import pytest

import butter.indexnow as inx
from butter.indexnow import submit_indexnow


class _FakeResp:
    def __init__(self, body=b"", status=200):
        self._body = body
        self.status = status

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_dry_run_builds_payload_and_skips_network(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("network call attempted during dry-run")

    monkeypatch.setattr(inx, "urlopen", boom)
    r = submit_indexnow(
        "example.com",
        ["https://example.com/a", "https://example.com/b"],
        "abc123",
    )
    assert r["dry_run"] is True
    assert r["target_url"] == "https://api.indexnow.org/indexnow"
    p = r["payload"]
    assert p["host"] == "example.com"
    assert p["key"] == "abc123"
    assert p["keyLocation"] == "https://example.com/abc123.txt"
    assert p["urlList"] == ["https://example.com/a", "https://example.com/b"]
    assert r["url_count"] == 2
    assert r["truncated"] is False


def test_non_dry_run_posts_and_parses_success(monkeypatch):
    captured = {}

    def fake_urlopen(req, timeout=30):
        captured["url"] = req.full_url
        captured["method"] = req.get_method()
        captured["ctype"] = req.get_header("Content-type")
        captured["data"] = json.loads(req.data.decode("utf-8"))
        return _FakeResp(b"", status=200)

    monkeypatch.setattr(inx, "urlopen", fake_urlopen)
    r = submit_indexnow("example.com", ["https://example.com/a"], "key123",
                        dry_run=False)
    assert r["dry_run"] is False
    assert r["ok"] is True
    assert r["status"] == 200
    assert captured["url"] == "https://api.indexnow.org/indexnow"
    assert captured["method"] == "POST"
    assert captured["ctype"] == "application/json"
    assert captured["data"]["key"] == "key123"
    assert captured["data"]["urlList"] == ["https://example.com/a"]


def test_non_dry_run_parses_json_response(monkeypatch):
    monkeypatch.setattr(
        inx, "urlopen",
        lambda req, timeout=30: _FakeResp(b'{"status":"ok"}', status=200),
    )
    r = submit_indexnow("example.com", ["https://example.com/a"], "k",
                        dry_run=False)
    assert r["ok"] is True
    assert r["response"] == {"status": "ok"}


def test_truncates_over_10000_urls_with_warning(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("no network call expected in dry-run")

    monkeypatch.setattr(inx, "urlopen", boom)
    urls = [f"https://example.com/{i}" for i in range(10_001)]
    with pytest.warns(UserWarning):
        r = submit_indexnow("example.com", urls, "k")
    assert r["truncated"] is True
    assert r["url_count"] == 10_000
    assert len(r["payload"]["urlList"]) == 10_000


def test_key_required():
    with pytest.raises(ValueError):
        submit_indexnow("example.com", ["https://example.com/a"], "")


def test_urls_required():
    with pytest.raises(ValueError):
        submit_indexnow("example.com", [], "k")


def test_domain_normalized():
    r = submit_indexnow("https://www.example.com/", ["https://example.com/a"], "k")
    assert r["payload"]["host"] == "www.example.com"
    assert r["payload"]["keyLocation"] == "https://www.example.com/k.txt"


def test_cli_submit_dry_run(tmp_path, capsys):
    import argparse

    f = tmp_path / "urls.txt"
    f.write_text("https://example.com/a\nhttps://example.com/b\n")

    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command")
    inx.register(sub)
    args = parser.parse_args([
        "indexnow", "submit", "--domain", "example.com",
        "--urls", str(f), "--key", "abc", "--json",
    ])
    assert args.func(args) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["dry_run"] is True
    assert data["payload"]["key"] == "abc"
    assert len(data["payload"]["urlList"]) == 2
