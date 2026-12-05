import argparse
import json

import pytest

from butter.aipolicy import content_signal, generate_robots, rsl_headers
from butter.crawlers import parse_groups, resolve_status, token_statuses
from butter.data import load_crawlers


def test_search_only_disallows_gptbot_allows_oaisearchbot():
    statuses = token_statuses(generate_robots("search-only"))
    assert statuses["GPTBot"] == "blocked"
    assert statuses["OAI-SearchBot"] == "allowed"
    assert statuses["MistralAI-User"] == "allowed"
    assert statuses["ClaudeBot"] == "blocked"
    assert statuses["Applebot-Extended"] == "blocked"


def test_no_training_adds_usage_ai_training_group():
    robots = generate_robots("no-training")
    groups = parse_groups(robots)
    assert "__usage_ai-training" in robots
    assert "User-agent: *" in robots
    assert resolve_status("__usage_ai-training", groups) == "blocked"
    assert resolve_status("GPTBot", groups) == "allowed"


def test_all_stance_is_empty():
    assert generate_robots("all") == ""


def test_none_disallows_all_25_crawlers():
    robots = generate_robots("none")
    crawlers = load_crawlers()
    assert len(crawlers) == 25
    for c in crawlers:
        assert c["ua"] in robots
    statuses = token_statuses(robots)
    assert all(s == "blocked" for s in statuses.values())


def test_each_stance_contains_right_tokens():
    crawlers = load_crawlers()

    search_only = token_statuses(generate_robots("search-only"))
    for c in crawlers:
        if c["group"] == "search":
            assert search_only[c["ua"]] == "allowed", c["ua"]
        elif c["group"] == "training":
            assert search_only[c["ua"]] == "blocked", c["ua"]

    no_training = token_statuses(generate_robots("no-training"))
    assert all(s == "allowed" for s in no_training.values())

    none = token_statuses(generate_robots("none"))
    assert all(s == "blocked" for s in none.values())


def test_content_signal_and_rsl_headers():
    assert content_signal("search-only") == "Content-Signal: crawlable=search"
    assert content_signal("no-training") == "Content-Signal: no-training"
    assert content_signal("all") == "Content-Signal: crawlable=*"
    assert content_signal("none") == "Content-Signal: disallow"

    assert rsl_headers("no-training")["Content-Usage-Policy"] == "no-training"
    assert rsl_headers("none")["Content-Usage-Policy"] == "disallow-all"
    assert "Content-Usage-Policy" in rsl_headers("search-only")


def test_unknown_stance_raises():
    with pytest.raises(ValueError):
        generate_robots("bogus")


def test_cli_generate_json(capsys):
    from butter.aipolicy import register

    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command")
    register(sub)
    args = parser.parse_args(["aipolicy", "generate", "--stance", "search-only", "--json"])
    assert args.func(args) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["stance"] == "search-only"
    assert "GPTBot" in out["robots"]
    assert "OAI-SearchBot" in out["robots"]
    assert "Content-Usage-Policy" in out["rsl_headers"]
