"""Engine 03 — Entity & knowledge intelligence. Owner: agent C.

Entity resolution, disambiguation, aliases, relationships, and a knowledge
graph. Generate and validate Schema.org JSON-LD as a connected @graph (not
isolated snippets).

Reuse: seo-graph's connected @graph pattern (MIT), the Schema.org vocabulary
(Apache-2.0), schema-dts typed-generation idea (Apache-2.0). Port methodology,
do not vendor their code.

CLI (register under `sub`):
    butter entity audit|resolve|graph|inspect|schema|validate|generate
"""
from __future__ import annotations


def register(sub) -> None:
    pass
