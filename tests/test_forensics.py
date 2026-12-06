from pathlib import Path

from butter.db import Store
from butter.forensics import divergence, forensics


def _mention(entity: str, is_brand: bool, position: int,
             sentiment: str = "positive") -> dict:
    return {"entity": entity, "is_brand": is_brand, "position": position,
            "count": 1, "sentiment": sentiment, "snippet": ""}


def _seed_batches(store: Store) -> None:
    store.create_batch("A", "acme", ["openai"], 1)
    a1 = store.add_answer("A", "p1", "prompt", "openai", "gpt-4o", "Acme leads",
                          [], {}, 100, None)
    store.add_mentions(a1, [_mention("Acme", True, 1, "positive"),
                            _mention("Globex", False, 2, "neutral")])
    store.add_citations(a1, [{"url": "https://acme.com", "domain": "acme.com",
                              "category": "own", "is_brand": True}])
    a2 = store.add_answer("A", "p2", "prompt", "openai", "gpt-4o", "Acme strong",
                          [], {}, 100, None)
    store.add_mentions(a2, [_mention("Acme", True, 1, "positive")])

    store.create_batch("B", "acme", ["openai"], 1)
    b1 = store.add_answer("B", "p1", "prompt", "openai", "gpt-4o", "Globex only",
                          [], {}, 100, None)
    store.add_mentions(b1, [_mention("Globex", False, 1, "positive")])
    b2 = store.add_answer("B", "p2", "prompt", "openai", "gpt-4o", "Initech only",
                          [], {}, 100, None)
    store.add_mentions(b2, [_mention("Initech", False, 1, "positive")])


def test_forensics_attributes_delta(tmp_path: Path):
    with Store(tmp_path / "f.db") as store:
        _seed_batches(store)
        result = forensics(store, "A", "B")

    assert result["batch_a"]["mention_rate"] == 1.0
    assert result["batch_b"]["mention_rate"] == 0.0
    assert result["visibility_delta"] == -1.0
    assert "Initech" in result["competitors"]["appeared"]
    assert "Globex" in result["competitors"]["in_both"]
    assert "Acme" in result["entities"]["disappeared"]
    assert result["citations"]["delta"] == -0.5
    assert result["affected_providers"][0]["provider"] == "openai"


def test_divergence_matrix(tmp_path: Path):
    with Store(tmp_path / "g.db") as store:
        store.create_batch("A", "acme", ["openai", "anthropic"], 1)
        a1 = store.add_answer("A", "p1", "prompt", "openai", "gpt-4o", "Acme best",
                              [], {}, 100, None)
        store.add_mentions(a1, [_mention("Acme", True, 1, "positive")])
        store.add_citations(a1, [{"url": "https://acme.com", "domain": "acme.com",
                                  "category": "own", "is_brand": True}])
        a2 = store.add_answer("A", "p2", "prompt", "openai", "gpt-4o", "Acme good",
                              [], {}, 100, None)
        store.add_mentions(a2, [_mention("Acme", True, 2, "positive")])
        store.add_answer("A", "p1", "prompt", "anthropic", "claude", "no brand",
                         [], {}, 100, None)
        matrix = divergence(store)["matrix"]

    assert "openai:gpt-4o" in matrix
    assert "anthropic:claude" in matrix
    o = matrix["openai:gpt-4o"]
    assert o["mention"] == 1.0
    assert o["recommendation"] == 1.0
    assert o["citation"] == 0.5
    assert o["position"] == 1.5
    assert o["n"] == 2
    an = matrix["anthropic:claude"]
    assert an["mention"] == 0.0
    assert an["n"] == 1
    assert an["position"] is None
