"""IndexNow submission. Owner: agent D.

Notify participating search engines of added/updated/deleted URLs (up to 10,000 per
request) via the IndexNow API. Requires a key hosted at the domain root
(or the search engine's own key). Non-interactive; `--dry-run` is the default so no
live submission happens without an explicit `--no-dry-run`.

CLI: `butter indexnow submit --domain d --urls file.txt [--key k] [--no-dry-run] [--json]`
"""
from __future__ import annotations


def register(sub) -> None:
    pass
