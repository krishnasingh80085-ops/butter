"""Engine 03 — Entity & knowledge intelligence.

Entity resolution, disambiguation, aliases, relationships, and a knowledge
graph. Generate and validate Schema.org JSON-LD as a connected @graph (not
isolated snippets). stdlib only, deterministic.

Reuse: seo-graph's connected @graph pattern (MIT), the Schema.org vocabulary
(Apache-2.0), schema-dts typed-generation idea (Apache-2.0). Port methodology,
do not vendor their code.

CLI (register under `sub`):
    butter entity audit|resolve|graph|inspect|schema|validate|generate
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from .config import slugify
from .models import BrandProject, Entity

# --------------------------------------------------------------------------- #
# kind heuristics (deterministic guesses, not authoritative typing)
# --------------------------------------------------------------------------- #

_PERSON_TITLES = {"dr", "mr", "mrs", "ms", "prof", "professor", "sir", "madam",
                  "phd", "md", "jr", "sr"}

_ORG_SUFFIXES = {
    "inc", "llc", "ltd", "corp", "co", "labs", "group", "gmbh", "plc",
    "solutions", "technologies", "technology", "software", "systems", "studio",
    "ventures", "capital", "partners", "holdings", "agency", "consulting",
    "consultants", "foundation", "institute", "university", "bank", "media",
    "network", "networks", "services", "digital", "tech", "associates",
    "enterprise", "enterprises", "international",
}

_PRODUCT_WORDS = {
    "app", "suite", "pro", "plus", "lite", "os", "studio", "desktop", "mobile",
    "web", "api", "sdk", "cli", "cloud", "edition", "express", "premium",
    "kit", "plugin", "tool", "platform", "ai", "crm", "erp", "hq",
}


def _guess_kind(name: str) -> str:
    """Guess person / organization / product from a bare name (heuristic)."""
    n = (name or "").strip()
    if not n:
        return "organization"
    words = re.findall(r"[A-Za-z][A-Za-z0-9]*", n)
    low = [w.lower() for w in words]
    if not words:
        return "organization"
    if any(w in _PERSON_TITLES for w in low):
        return "person"
    if low[-1] in _ORG_SUFFIXES:
        return "organization"
    if any(w in _PRODUCT_WORDS for w in low):
        return "product"
    # two/three capitalized, mixed-case words with no markers -> a person name
    if 2 <= len(words) <= 3 and all(
        w[0].isupper() and w.isalpha() and not w.isupper() for w in words
    ):
        return "person"
    return "organization"


def _base_url(project: BrandProject) -> str:
    if project.website and project.website.strip():
        return project.website.strip().rstrip("/")
    if project.domains:
        return "https://" + project.domains[0].removeprefix("www.")
    return f"https://{slugify(project.name)}.com"


def _same_as_urls(project: BrandProject) -> list[str]:
    out: list[str] = []
    if project.website and project.website.strip():
        out.append(project.website.strip().rstrip("/"))
    for d in project.domains:
        u = f"https://{d.removeprefix('www.')}"
        if u not in out:
            out.append(u)
    return out


# --------------------------------------------------------------------------- #
# entity resolution
# --------------------------------------------------------------------------- #

def resolve_entity(name: str, project: BrandProject | None = None) -> Entity:
    """Resolve a name to a canonical Entity with a guessed kind."""
    n = (name or "").strip()
    if project is not None:
        for bn in project.all_brand_names():
            if bn.lower() == n.lower():
                return Entity(id=slugify(project.name), name=project.name,
                              kind="organization", same_as=_same_as_urls(project))
        for c in project.competitors:
            if any(a.lower() == n.lower() for a in c.all_names()):
                return Entity(
                    id=slugify(c.name), name=c.name, kind="organization",
                    same_as=[f"https://{d.removeprefix('www.')}" for d in c.domains if d],
                )
    return Entity(id=slugify(n), name=n, kind=_guess_kind(n), same_as=[])


# --------------------------------------------------------------------------- #
# knowledge graph
# --------------------------------------------------------------------------- #

def build_graph(project: BrandProject, store=None) -> dict:
    """Build {nodes, edges} for the brand + competitors; persist if store given."""
    nodes: list[dict] = []
    edges: list[dict] = []
    brand_id = slugify(project.name)
    nodes.append({
        "id": brand_id, "name": project.name, "kind": "organization",
        "same_as": _same_as_urls(project),
    })
    for alias in project.aliases:
        edges.append({"subject": brand_id, "predicate": "sameAs", "object": alias})
    for c in project.competitors:
        cid = slugify(c.name)
        nodes.append({
            "id": cid, "name": c.name, "kind": "organization",
            "same_as": [f"https://{d.removeprefix('www.')}" for d in c.domains if d],
        })
        edges.append({"subject": brand_id, "predicate": "competitor", "object": cid})
        for alias in c.aliases:
            edges.append({"subject": cid, "predicate": "sameAs", "object": alias})

    if store is not None:
        for n in nodes:
            store.execute(
                "INSERT INTO entities(id, project_id, name, kind, same_as_json) "
                "VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name, "
                "kind=excluded.kind, same_as_json=excluded.same_as_json",
                (f"{project.id}:{n['id']}", project.id, n["name"], n["kind"],
                 json.dumps(n["same_as"])),
            )
        store.execute("DELETE FROM entity_relationships WHERE project_id=?",
                      (project.id,))
        for e in edges:
            store.execute(
                "INSERT INTO entity_relationships(project_id, subject, predicate, object) "
                "VALUES(?,?,?,?)",
                (project.id, f"{project.id}:{e['subject']}",
                 e["predicate"], f"{project.id}:{e['object']}"),
            )
    return {"nodes": nodes, "edges": edges}


# --------------------------------------------------------------------------- #
# Schema.org connected @graph
# --------------------------------------------------------------------------- #

def schema_graph(project: BrandProject) -> dict:
    """A connected Schema.org @graph (Organization + WebSite + competitors)."""
    base = _base_url(project)
    org_id = f"{base}/#organization"
    site_id = f"{base}/#website"
    graph: list[dict] = [
        {
            "@type": "Organization",
            "@id": org_id,
            "name": project.name,
            "url": base,
            "sameAs": _same_as_urls(project),
        },
        {
            "@type": "WebSite",
            "@id": site_id,
            "name": project.name,
            "url": base,
            "publisher": {"@id": org_id},
        },
    ]
    for c in project.competitors:
        graph.append({
            "@type": "Organization",
            "@id": f"{org_id}/competitor/{slugify(c.name)}",
            "name": c.name,
            "sameAs": [f"https://{d.removeprefix('www.')}" for d in c.domains if d],
        })
    return {"@context": "https://schema.org", "@graph": graph}


def validate_jsonld(graph) -> list[str]:
    """Return a list of issues (empty list == valid)."""
    issues: list[str] = []
    if not isinstance(graph, dict):
        return ["graph must be a JSON object"]
    if not graph.get("@context"):
        issues.append("missing @context")
    nodes = graph.get("@graph")
    if not isinstance(nodes, list) or not nodes:
        issues.append("missing or empty @graph")
        return issues

    ids: set[str] = set()
    for i, node in enumerate(nodes):
        label = f"@graph[{i}]"
        if not isinstance(node, dict):
            issues.append(f"{label}: node is not an object")
            continue
        if not node.get("@type"):
            issues.append(f"{label}: missing @type")
        nid = node.get("@id")
        if nid:
            ids.add(nid)
        else:
            issues.append(f"{label}: missing @id")
        t = node.get("@type")
        if t == "Organization" and not node.get("name"):
            issues.append(f"{label}: Organization missing name")
        if t == "WebSite":
            if not node.get("name"):
                issues.append(f"{label}: WebSite missing name")
            if not node.get("url"):
                issues.append(f"{label}: WebSite missing url")
        if "sameAs" in node:
            sa = node["sameAs"]
            if not sa:
                issues.append(f"{label}: empty sameAs")
            elif not isinstance(sa, list):
                issues.append(f"{label}: sameAs must be a list")
            else:
                for u in sa:
                    if not isinstance(u, str) or not u:
                        issues.append(f"{label}: invalid sameAs entry")

    def walk(obj, path: str) -> None:
        if isinstance(obj, dict):
            ref = obj.get("@id")
            if ref and ref not in ids:
                issues.append(f"{path}: dangling reference to {ref}")
            for k, v in obj.items():
                walk(v, f"{path}.{k}")
        elif isinstance(obj, list):
            for j, v in enumerate(obj):
                walk(v, f"{path}[{j}]")

    for i, node in enumerate(nodes):
        if isinstance(node, dict):
            for k, v in node.items():
                if k != "@id":
                    walk(v, f"@graph[{i}].{k}")
    return issues


def generate_schema(project: BrandProject, path: str | None = None) -> str:
    """Return the @graph JSON string; write to `path` when given."""
    text = json.dumps(schema_graph(project), indent=2, ensure_ascii=False)
    if path:
        Path(path).write_text(text + "\n", encoding="utf-8")
    return text


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def _load_project():
    from .config import load_project
    return load_project(Path(os.environ.get("BUTTER_CONFIG", "butter.json")))


def _open_store():
    from .db import Store
    return Store(Path(os.environ.get("BUTTER_DB", "butter.db")))


def _emit(args, obj, human_lines: list[str]) -> int:
    if getattr(args, "json", False):
        print(json.dumps(obj, indent=2, ensure_ascii=False, default=str))
    else:
        for line in human_lines:
            print(line)
    return 0


def cmd_audit(args) -> int:
    project = _load_project()
    entities = [resolve_entity(n, project) for n in project.all_brand_names()]
    for c in project.competitors:
        entities.append(resolve_entity(c.name, project))
    obj = [{"id": e.id, "name": e.name, "kind": e.kind, "same_as": e.same_as}
           for e in entities]
    lines = [f"{e.kind:<13} {e.name:<24} {', '.join(e.same_as)}" for e in entities]
    return _emit(args, obj, lines)


def cmd_resolve(args) -> int:
    project = _load_project()
    e = resolve_entity(args.name, project)
    obj = {"id": e.id, "name": e.name, "kind": e.kind, "same_as": e.same_as}
    lines = [f"name:    {e.name}", f"kind:    {e.kind}", f"id:      {e.id}",
             f"same_as: {', '.join(e.same_as) or '-'}"]
    return _emit(args, obj, lines)


def cmd_graph(args) -> int:
    project = _load_project()
    with _open_store() as store:
        graph = build_graph(project, store)
    lines = [f"nodes: {len(graph['nodes'])}", f"edges: {len(graph['edges'])}"]
    for n in graph["nodes"]:
        lines.append(f"  - {n['name']} ({n['kind']})")
    for e in graph["edges"]:
        lines.append(f"  {e['subject']} --{e['predicate']}--> {e['object']}")
    return _emit(args, graph, lines)


def cmd_inspect(args) -> int:
    project = _load_project()
    with _open_store() as store:
        ents = [dict(r) for r in store.query(
            "SELECT name, kind, same_as_json FROM entities WHERE project_id=? "
            "ORDER BY name", (project.id,))]
        rels = [dict(r) for r in store.query(
            "SELECT subject, predicate, object FROM entity_relationships "
            "WHERE project_id=? ORDER BY subject", (project.id,))]
    for e in ents:
        e["same_as"] = json.loads(e.pop("same_as_json") or "[]")
    obj = {"entities": ents, "relationships": rels}
    lines = [f"{e['name']:<24} {e['kind']}" for e in ents]
    for r in rels:
        lines.append(f"  {r['subject']} --{r['predicate']}--> {r['object']}")
    if not ents:
        lines = ["no entities persisted yet (run `butter entity graph`)"]
    return _emit(args, obj, lines)


def cmd_schema(args) -> int:
    project = _load_project()
    graph = schema_graph(project)
    if getattr(args, "json", False):
        print(json.dumps(graph, indent=2, ensure_ascii=False))
    else:
        print(json.dumps(graph, indent=2, ensure_ascii=False))
    return 0


def cmd_validate(args) -> int:
    project = _load_project()
    graph = schema_graph(project)
    issues = validate_jsonld(graph)
    obj = {"valid": not issues, "issues": issues}
    if getattr(args, "json", False):
        print(json.dumps(obj, indent=2, ensure_ascii=False))
    else:
        if issues:
            for i in issues:
                print(f"- {i}")
        else:
            print("ok: no issues")
    return 0 if not issues else 1


def cmd_generate(args) -> int:
    project = _load_project()
    text = generate_schema(project, path=args.out)
    if not args.out:
        print(text)
    else:
        print(f"wrote {args.out}")
    return 0


def register(sub) -> None:
    p = sub.add_parser("entity", help="entity & knowledge intelligence (Engine 03)")
    esub = p.add_subparsers(dest="entity_cmd", metavar="COMMAND")

    a = esub.add_parser("audit", help="resolve brand + competitors to entities")
    a.add_argument("--json", action="store_true")
    a.set_defaults(func=cmd_audit)

    r = esub.add_parser("resolve", help="resolve a single name to an entity")
    r.add_argument("name")
    r.add_argument("--json", action="store_true")
    r.set_defaults(func=cmd_resolve)

    g = esub.add_parser("graph", help="build & persist the knowledge graph")
    g.add_argument("--json", action="store_true")
    g.set_defaults(func=cmd_graph)

    i = esub.add_parser("inspect", help="inspect the persisted graph")
    i.add_argument("--json", action="store_true")
    i.set_defaults(func=cmd_inspect)

    s = esub.add_parser("schema", help="print the Schema.org @graph")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_schema)

    v = esub.add_parser("validate", help="validate the generated @graph")
    v.add_argument("--json", action="store_true")
    v.set_defaults(func=cmd_validate)

    gen = esub.add_parser("generate", help="write the @graph to stdout or a file")
    gen.add_argument("--out", help="output file path")
    gen.add_argument("--json", action="store_true")
    gen.set_defaults(func=cmd_generate)
