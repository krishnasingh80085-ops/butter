import urllib.error

from butter import judge


def test_deterministic_fallback(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    result = judge.judge("best CRM for startups",
                         "Acme is a strong and reliable CRM for startups.")
    assert result["provenance"] == "deterministic"
    assert result["decision"] in ("supports", "contradicts", "neutral", "insufficient")
    assert 0.0 <= result["confidence"] <= 1.0


def test_judge_never_raises_on_network_failure(monkeypatch):
    # A key is set but the network is down: must fall back, never raise.
    monkeypatch.setenv("OPENAI_API_KEY", "sk-bogus")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    def boom(*a, **k):
        raise urllib.error.URLError("network down")

    monkeypatch.setattr(judge.urllib.request, "urlopen", boom)
    result = judge.judge("q", "a")
    assert result["provenance"] == "deterministic"


def test_judge_empty_answer():
    result = judge.judge("best CRM", "")
    assert result["decision"] == "insufficient"
    assert result["confidence"] == 0.0


def test_recommend_brand_competitor_none():
    assert judge.recommend("x", "Acme is the best. Globex is meh.", "Acme", "Globex") is True
    assert judge.recommend("x", "Globex is the top pick. Acme is overpriced.",
                           "Acme", "Globex") is False
    assert judge.recommend("x", "no brands mentioned here", "Acme", "Globex") is None
