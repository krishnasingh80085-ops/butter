from pathlib import Path

import pytest

from butter.config import (
    ConfigError,
    load_project,
    project_from_dict,
    project_to_dict,
    slugify,
)
from butter.models import BrandProject, Competitor, Prompt


def test_slugify():
    assert slugify("My Brand!") == "my-brand"
    assert slugify("  ") == "project"
    assert slugify("Best B2B SaaS Tool") == "best-b2b-saas-tool"


def test_roundtrip():
    p = BrandProject(
        id="acme", name="Acme", website="https://acme.com",
        domains=["acme.com"], aliases=["Acme Inc"],
        competitors=[Competitor(name="Globex", domains=["globex.com"])],
        prompts=[Prompt(id="p1", text="best crm", intent="commercial")],
    )
    d = project_to_dict(p)
    p2 = project_from_dict(d)
    assert p2.id == "acme"
    assert p2.name == "Acme"
    assert p2.brand_domains() == {"acme.com"}
    assert p2.competitors[0].name == "Globex"
    assert p2.prompts[0].text == "best crm"


def test_missing_file_raises(tmp_path: Path):
    with pytest.raises(ConfigError):
        load_project(tmp_path / "nope.json")


def test_requires_name():
    with pytest.raises(ConfigError):
        project_from_dict({"website": "x.com"})


def test_competitors_parsed():
    p = project_from_dict({
        "name": "Acme",
        "competitors": [
            {"name": "Globex", "aliases": ["Globex Corp"], "domains": ["globex.com"]},
        ],
        "prompts": [{"text": "best crm"}],
    })
    assert p.competitors[0].all_names() == ["Globex", "Globex Corp"]
    assert p.prompts[0].id.startswith("best-crm")
