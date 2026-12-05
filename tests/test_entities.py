import json

from butter.db import Store
from butter.entities import (
    build_graph,
    generate_schema,
    resolve_entity,
    schema_graph,
    validate_jsonld,
)
from butter.models import BrandProject, Competitor


def _project() -> BrandProject:
    return BrandProject(
        id="acme", name="Acme", aliases=["Acme Inc"], domains=["acme.com"],
        website="https://acme.com",
        competitors=[Competitor(name="Globex", domains=["globex.com"])],
    )


def test_resolve_kind_heuristics():
    assert resolve_entity("Rishul Chanana").kind == "person"
    assert resolve_entity("Acme Inc").kind == "organization"
    assert resolve_entity("Acme Suite").kind == "product"


def test_resolve_canonicalizes_brand_alias():
    e = resolve_entity("acme inc", _project())
    assert e.name == "Acme"
    assert e.id == "acme"
    assert e.kind == "organization"
    assert "https://acme.com" in e.same_as


def test_build_graph_nodes_and_edges():
    g = build_graph(_project())
    names = {n["name"] for n in g["nodes"]}
    assert names == {"Acme", "Globex"}
    assert any(e["predicate"] == "competitor" for e in g["edges"])
    assert any(e["predicate"] == "sameAs" and e["object"] == "Acme Inc"
               for e in g["edges"])


def test_build_graph_persists(tmp_path):
    with Store(tmp_path / "g.db") as store:
        build_graph(_project(), store)
        ents = store.query("SELECT * FROM entities")
        rels = store.query("SELECT * FROM entity_relationships")
    assert len(ents) == 2
    assert any(r["predicate"] == "competitor" for r in rels)
    assert all(r["same_as_json"] for r in ents if r["name"] == "Acme")


def test_schema_graph_is_connected_jsonld():
    g = schema_graph(_project())
    json.dumps(g)  # serializable
    assert g["@context"] == "https://schema.org"
    assert all(n.get("@type") and n.get("@id") for n in g["@graph"])
    # connected: WebSite.publisher references the Organization @id
    site = next(n for n in g["@graph"] if n["@type"] == "WebSite")
    org = next(n for n in g["@graph"] if n["@type"] == "Organization")
    assert site["publisher"]["@id"] == org["@id"]
    # competitors are included
    assert any(n["name"] == "Globex" for n in g["@graph"])


def test_validate_jsonld_clean_graph():
    assert validate_jsonld(schema_graph(_project())) == []


def test_validate_jsonld_catches_dangling_sameas():
    g = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "Organization", "@id": "#org", "name": "Acme",
             "url": "https://acme.com", "sameAs": ["https://acme.com"]},
            {"@type": "WebSite", "@id": "#site", "name": "Acme",
             "url": "https://acme.com", "publisher": {"@id": "#ghost"}},
        ],
    }
    issues = validate_jsonld(g)
    assert any("dangling" in i and "#ghost" in i for i in issues)


def test_validate_jsonld_missing_context_and_type():
    issues = validate_jsonld({"@graph": [{"@id": "#x", "name": "Acme"}]})
    assert any("context" in i for i in issues)
    assert any("@type" in i for i in issues)


def test_validate_jsonld_empty_required_fields():
    g = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "Organization", "@id": "#org"},
            {"@type": "WebSite", "@id": "#site", "name": "Acme"},
        ],
    }
    issues = validate_jsonld(g)
    assert any("Organization missing name" in i for i in issues)
    assert any("WebSite missing url" in i for i in issues)


def test_generate_schema_writes_file(tmp_path):
    out = tmp_path / "schema.json"
    text = generate_schema(_project(), path=str(out))
    data = json.loads(out.read_text())
    assert data["@context"] == "https://schema.org"
    assert "Acme" in text
