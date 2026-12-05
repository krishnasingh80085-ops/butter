import re

from butter.referral import AI_REFERRERS, classify_log, ga4_regex

LOG_FMT = ('1.2.3.4 - - [06/Dec/2026:10:00:00 +0000] '
           '"GET /blog/post HTTP/1.1" 200 1234 "{ref}" "{ua}"')


def test_classify_chatgpt_ua():
    line = LOG_FMT.format(
        ref="https://www.google.com",
        ua="Mozilla/5.0 (compatible; ChatGPT-User/1.0; +https://openai.com/bot)",
    )
    recs = classify_log([line])
    assert len(recs) == 1
    r = recs[0]
    assert r["source"] == "chatgpt"
    assert r["purpose"] == "user"
    assert "ChatGPT-User" in r["ua"]


def test_classify_perplexity_referrer():
    line = LOG_FMT.format(
        ref="https://www.perplexity.ai/search?q=best+crm",
        ua="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
           "(KHTML, like Gecko) Chrome/120.0 Safari/537.36",
    )
    recs = classify_log([line])
    assert len(recs) == 1
    r = recs[0]
    assert r["source"] == "perplexity"
    assert "perplexity.ai" in r["url"]
    assert r["purpose"] == "referral"


def test_classify_claudebot_group():
    line = LOG_FMT.format(
        ref="-",
        ua="Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; "
           "compatible; ClaudeBot/1.0; +claudebot@anthropic.com)",
    )
    r = classify_log([line])[0]
    assert r["source"] == "claude"
    assert r["purpose"] == "training"
    assert r["url"] == ""


def test_classify_non_ai_unknown():
    line = LOG_FMT.format(
        ref="https://example.com/blog",
        ua="Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
    )
    r = classify_log([line])[0]
    assert r["source"] == "unknown"
    assert r["purpose"] == "unknown"


def test_ga4_regex_matches_expected_domains():
    rx = ga4_regex()
    compiled = re.compile(rx)  # raises if not a valid regex
    for url in [
        "https://chatgpt.com/share/abc",
        "https://www.perplexity.ai/search?q=x",
        "https://www.bing.com/copilot",
        "https://gemini.google.com/app",
        "https://claude.ai/chat",
        "https://grok.com/chat",
    ]:
        assert compiled.search(url) is not None, url
    assert compiled.search("https://example.com/blog") is None


def test_ga4_regex_shape():
    rx = ga4_regex()
    assert rx.startswith("(") and rx.endswith(")")
    for dom in ["chatgpt\\.com", "perplexity\\.ai", "bing\\.com/copilot",
                "gemini\\.google\\.com", "claude\\.ai", "grok\\.com"]:
        assert dom in rx


def test_referral_cli_regex(capsys):
    import argparse

    from butter.referral import register

    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command")
    register(sub)
    args = parser.parse_args(["referral", "regex"])
    assert args.func(args) == 0
    out = capsys.readouterr().out
    assert "chatgpt" in out
    assert out.startswith("(")


def test_referral_cli_classify(tmp_path, capsys):
    import argparse

    from butter.referral import register

    log = tmp_path / "access.log"
    log.write_text(LOG_FMT.format(
        ref="https://perplexity.ai/x", ua="Mozilla/5.0") + "\n")

    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command")
    register(sub)
    args = parser.parse_args(["referral", "classify", "--log", str(log)])
    assert args.func(args) == 0
    assert "perplexity" in capsys.readouterr().out
