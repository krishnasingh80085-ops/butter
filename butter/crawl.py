"""Engine 04 helper — same-origin site crawler (stdlib). Owner: agent C.

A lightweight, polite crawler used by `butter ax crawl`: discover pages from
internal links, extract title / meta description / canonical / structured data
markers, record HTTP status and latency. stdlib urllib + html.parser; optional
trafilatura upgrade behind the `audit` extra for full content extraction.

Kept separate from ax.py so the crawl machinery is independently testable.
"""
from __future__ import annotations


def register(sub) -> None:
    pass
