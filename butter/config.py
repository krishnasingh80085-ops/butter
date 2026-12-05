"""Load and validate a Butter brand/project configuration file."""
from __future__ import annotations

import json
import re
from pathlib import Path

from .models import BrandProject, Competitor, Prompt


class ConfigError(ValueError):
    pass


def slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.strip().lower()).strip("-")
    return s or "project"


def project_from_dict(data: dict) -> BrandProject:
    if not data.get("name"):
        raise ConfigError("project config requires a 'name'")
    comps = [
        Competitor(
            name=c["name"],
            aliases=list(c.get("aliases", [])),
            domains=list(c.get("domains", [])),
        )
        for c in data.get("competitors", [])
    ]
    prompts = [
        Prompt(
            id=p.get("id") or slugify(p["text"])[:40],
            text=p["text"],
            tags=list(p.get("tags", [])),
            intent=p.get("intent", "commercial"),
        )
        for p in data.get("prompts", [])
    ]
    pid = data.get("id") or slugify(data["name"])
    return BrandProject(
        id=pid,
        name=data["name"],
        website=data.get("website", ""),
        description=data.get("description", ""),
        industry=data.get("industry", ""),
        aliases=list(data.get("aliases", [])),
        domains=list(data.get("domains", [])),
        competitors=comps,
        prompts=prompts,
        providers=dict(data.get("providers", {})),
    )


def load_project(path: str | Path) -> BrandProject:
    p = Path(path)
    if not p.exists():
        raise ConfigError(f"config not found: {p}")
    return project_from_dict(json.loads(p.read_text(encoding="utf-8")))


def project_to_dict(project: BrandProject) -> dict:
    return {
        "id": project.id,
        "name": project.name,
        "website": project.website,
        "description": project.description,
        "industry": project.industry,
        "aliases": project.aliases,
        "domains": project.domains,
        "competitors": [
            {"name": c.name, "aliases": c.aliases, "domains": c.domains}
            for c in project.competitors
        ],
        "prompts": [
            {"id": p.id, "text": p.text, "tags": p.tags, "intent": p.intent}
            for p in project.prompts
        ],
        "providers": project.providers,
    }
