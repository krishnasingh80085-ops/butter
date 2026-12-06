from butter.entail import entail


def test_entail_strong_for_matching_url(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    r = entail("supports SSO", "https://acme.com/security/sso")
    assert r["verdict"] == "strong"
    assert r["provenance"] == "deterministic"


def test_entail_weak_for_mismatched_url(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    r = entail("supports SSO", "https://acme.com/pricing")
    assert r["verdict"] == "weak"
    assert r["provenance"] == "deterministic"
