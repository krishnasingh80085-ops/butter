"""Vendored reference data (CC0, extracted from deeflect/awesome-geo).

platforms.json — 158 free platforms: name, url, category, authority (dr), link_type,
effort, indexable, and per-crawler ai_access (allowed/blocked) across 25 AI crawlers.
crawlers.json — 25 AI crawlers: ua (token), company, group (search/training/user/other),
purpose, docsUrl, robotsOnly.
"""
from __future__ import annotations

import json
from pathlib import Path

_DIR = Path(__file__).parent


def load_platforms() -> list[dict]:
    return json.loads((_DIR / "platforms.json").read_text(encoding="utf-8"))


def load_crawlers() -> list[dict]:
    return json.loads((_DIR / "crawlers.json").read_text(encoding="utf-8"))
