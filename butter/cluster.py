"""Semantic prompt clustering. Owner: agent A.
Cluster prompts into intent groups (e.g. 'startup CRM selection') via normalized
token overlap + shared entities (stdlib, no embeddings). Output cluster_id per
prompt so visibility can be measured by cluster. CLI: butter cluster [--json].
"""
from __future__ import annotations
import json
import os
import re
from collections import defaultdict
from pathlib import Path

from .config import load_project

# Tuned stopword set: removes question words, qualifiers and generic product
# nouns so clustering keys on the actual subject (mirrors butter.research).
_STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "for", "of", "in", "on", "at", "to",
    "with", "without", "by", "from", "as", "is", "are", "was", "were", "be",
    "been", "do", "does", "did", "have", "has", "had", "it", "its", "this",
    "that", "these", "those", "i", "you", "we", "they", "he", "she", "my",
    "your", "our", "their", "his", "her", "vs", "versus", "v", "how", "what",
    "why", "when", "where", "which", "who", "whom", "can", "could", "should",
    "would", "will", "shall", "may", "might", "must", "not", "no", "yes",
    "best", "top", "leading", "great", "good", "better", "new", "using", "use",
    "get", "make", "made", "choose", "find", "buy", "need", "want", "like",
    "software", "tool", "tools", "platform", "platforms", "solution",
    "solutions", "startups", "startup", "business", "businesses", "company",
    "companies", "service", "services", "product", "products", "app", "apps",
    "free", "online", "compare", "comparison", "alternative", "alternatives",
    "review", "reviews", "guide", "guides", "price", "pricing",
}


def _significant_terms(text: str) -> set[str]:
    terms = set(re.findall(r"[a-z0-9]+", (text or "").lower())) - _STOPWORDS
    # light stemming: add singular stem so startup ~ startups
    stems = {t[:-1] for t in terms
             if len(t) > 3 and t.endswith("s") and not t.endswith("ss")}
    return terms | stems


def _overlap(a: set, b: set) -> float:
    """Normalized token overlap: |A∩B| / min(|A|,|B|)."""
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


_last_prompts: list[str] | None = None
_last_labels: dict[int, str] | None = None


def _record(prompts: list[str], mapping: dict[str, list[int]]) -> None:
    global _last_prompts, _last_labels
    _last_prompts = list(prompts)
    idx_to_label: dict[int, str] = {}
    for label, idxs in mapping.items():
        for i in idxs:
            idx_to_label[i] = label
    _last_labels = idx_to_label


def _label(texts: list[str]) -> str:
    counts: dict[str, int] = defaultdict(int)
    for t in texts:
        for term in _significant_terms(t):
            counts[term] += 1
    if not counts:
        return "misc"
    return max(counts, key=lambda k: (counts[k], len(k)))


def cluster(prompts: list[str]) -> dict[str, list[int]]:
    """Cluster prompts via normalized token overlap + union-find.

    Returns ``{cluster_id: [prompt_indices]}`` where each cluster_id is a short
    label built from the cluster's shared significant terms. No embeddings.
    """
    prompts = list(prompts)
    if not prompts:
        _record([], {})
        return {}
    n = len(prompts)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    term_sets = [_significant_terms(p) for p in prompts]
    term_docs: dict[str, list[int]] = defaultdict(list)
    for i, ts in enumerate(term_sets):
        for term in ts:
            term_docs[term].append(i)

    for docs in term_docs.values():
        first = docs[0]
        for d in docs[1:]:
            union(first, d)

    groups: dict[int, list[int]] = defaultdict(list)
    order: list[int] = []
    for i in range(n):
        r = find(i)
        if r not in groups:
            order.append(r)
        groups[r].append(i)

    out: dict[str, list[int]] = {}
    for r in order:
        idxs = groups[r]
        base = _label([prompts[i] for i in idxs])
        label = base
        k = 2
        while label in out:
            label = f"{base}-{k}"
            k += 1
        out[label] = idxs
    _record(prompts, out)
    return out


def cluster_labels(prompts: list[str]) -> dict[int, str]:
    """Return ``{prompt_index: cluster_id}`` for a corpus."""
    out = cluster(prompts)
    idx_to_label: dict[int, str] = {}
    for label, idxs in out.items():
        for i in idxs:
            idx_to_label[i] = label
    return idx_to_label


def assign_cluster(prompt: str, prompts: list[str] | None = None) -> str:
    """Assign a prompt to the best-matching cluster of the last :func:`cluster` call.

    Pass ``prompts`` to (re)build the model first; otherwise the most recent
    clustering result is used. Returns the cluster id, or ``"misc"`` on no match.
    """
    if prompts is not None:
        cluster(prompts)
    if not _last_prompts or _last_labels is None:
        raise ValueError("call cluster() first to build the model")
    ts = _significant_terms(prompt)
    cluster_terms: dict[str, set] = defaultdict(set)
    for i, label in _last_labels.items():
        cluster_terms[label] |= _significant_terms(_last_prompts[i])
    best_label: str | None = None
    best_score = 0.0
    for label, cts in cluster_terms.items():
        score = _overlap(ts, cts)
        if score > best_score:
            best_label, best_score = label, score
    return best_label if (best_label is not None and best_score > 0.0) else "misc"


def _config_path() -> Path:
    return Path(os.environ.get("BUTTER_CONFIG", "butter.json"))


def _read_prompts(args) -> list[str]:
    if getattr(args, "file", None):
        data = json.loads(Path(args.file).read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [x if isinstance(x, str) else str(x.get("text", "")) for x in data]
        if isinstance(data, dict):
            return [str(p) if isinstance(p, str) else str(p.get("text", ""))
                    for p in data.get("prompts", [])]
        raise ValueError("--file must contain a JSON list or {prompts: [...]}")
    project = load_project(_config_path())
    return [p.text for p in project.prompts]


def cmd_cluster(args) -> int:
    try:
        texts = _read_prompts(args)
    except Exception as e:  # noqa: BLE001 - CLI boundary
        print(f"error: {e}")
        return 1
    result = cluster(texts)
    if getattr(args, "json", False):
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    if not result:
        print("no prompts to cluster")
        return 0
    for label, idxs in result.items():
        print(f"[{label}] {len(idxs)} prompt(s)")
        for i in idxs:
            print(f"    - {texts[i]}")
    return 0


def register(sub) -> None:
    p = sub.add_parser("cluster", help="cluster prompts by normalized token overlap")
    p.add_argument("--file", help="JSON file of prompts (list or {prompts: [...]})")
    p.add_argument("--json", action="store_true", help="emit JSON")
    p.set_defaults(func=cmd_cluster)
