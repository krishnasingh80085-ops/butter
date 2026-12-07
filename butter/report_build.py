"""Client report generator: one self-contained HTML file, optional PDF.

Public API used by the orchestrator:

    build(data: ReportData, out_dir, use_pdf=True, chrome_path=None)
        -> {"html": "<path>", "pdf": "<path>" | None}
    load_json(path) -> dict
    main(args=None) -> int

Every printed value comes from the ReportData passed in. A missing value prints
"not measured". Nothing is invented. stdlib only; weasyprint or a local Chrome
are used only when present, otherwise there is no PDF.
"""
from __future__ import annotations

import argparse
import html as _html
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from .contracts import ReportData

NOT_MEASURED = "not measured"
_HERE = Path(__file__).resolve().parent
_CSS_FILE = _HERE / "report_templates" / "report.css"

_TEMPLATE_ORDER = ("llms_txt", "website_schema", "person_schema", "cost_page", "hub")


# --------------------------------------------------------------------------- #
# small value helpers. every one of these refuses None, nan and empty strings.
# --------------------------------------------------------------------------- #

def _raw(value: Any) -> str:
    """Turn any value into display text without ever yielding None or nan."""
    if value is None:
        return NOT_MEASURED
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return NOT_MEASURED
        if value.is_integer():
            return str(int(value))
        return f"{value:.1f}".rstrip("0").rstrip(".")
    text = str(value).strip()
    if not text or text.lower() in {"none", "nan", "null", "n/a"}:
        return NOT_MEASURED
    return text


def _e(value: Any) -> str:
    return _html.escape(_raw(value), quote=True)


def _num(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(out) or math.isinf(out):
        return None
    return out


def _int(value: Any) -> int | None:
    out = _num(value)
    return None if out is None else int(round(out))


def _pct(part: Any, total: Any) -> str:
    p = _num(part)
    t = _num(total)
    if p is None or t is None or t <= 0:
        return NOT_MEASURED
    return f"{round(100.0 * p / t)}%"


def _first(mapping: dict, keys: list[str]) -> Any:
    if not isinstance(mapping, dict):
        return None
    for key in keys:
        if key in mapping and mapping[key] is not None:
            return mapping[key]
    return None


def _domain_key(value: Any) -> str:
    text = _raw(value).lower().strip()
    text = re.sub(r"^https?://", "", text)
    text = text.split("/")[0]
    if text.startswith("www."):
        text = text[4:]
    return text


def _as_dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _as_list(value: Any) -> list:
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    if isinstance(value, dict):
        return [value]
    return []


def _bullets(items: Any, limit: int | None = None) -> str:
    rows = [x for x in _as_list(items)]
    if limit is not None:
        rows = rows[:limit]
    if not rows:
        return f'<p class="note">{NOT_MEASURED}.</p>'
    body = "".join(f"<li>{_e(item)}</li>" for item in rows)
    return f"<ul>{body}</ul>"


def _stat(label: str, value: Any) -> str:
    return (
        '<div class="stat">'
        f'<div class="k">{_e(label)}</div>'
        f'<div class="v">{_e(value)}</div>'
        "</div>"
    )


def _table(headers: list[tuple[str, str]], rows: list[list[str]]) -> str:
    head = "".join(f'<th class="{cls}">{_e(name)}</th>' for name, cls in headers)
    body = []
    for row in rows:
        cells = []
        for index, cell in enumerate(row):
            cls = headers[index][1] if index < len(headers) else ""
            cells.append(f'<td class="{cls}">{cell}</td>')
        body.append("<tr>" + "".join(cells) + "</tr>")
    return (
        '<div class="table-wrap"><table><thead><tr>'
        + head
        + "</tr></thead><tbody>"
        + "".join(body)
        + "</tbody></table></div>"
    )


# --------------------------------------------------------------------------- #
# normalization of the contract shapes
# --------------------------------------------------------------------------- #

def _pages(site_audit: dict) -> list[dict]:
    return [p for p in _as_list(site_audit.get("pages")) if isinstance(p, dict)]


def _per_intent(proxy: dict) -> list[dict]:
    aggregate = _as_dict(proxy.get("aggregate"))
    per = aggregate.get("per_intent")
    rows: list[dict] = []
    if isinstance(per, dict):
        for key, value in per.items():
            if isinstance(value, dict):
                row = dict(value)
                row.setdefault("intent", key)
            else:
                row = {"intent": key, "questions": value}
            rows.append(row)
    elif isinstance(per, list):
        rows = [dict(x) for x in per if isinstance(x, dict)]
    return rows


def _per_engine(ai: dict) -> list[dict]:
    aggregate = _as_dict(ai.get("aggregate"))
    per = aggregate.get("per_engine")
    rows: list[dict] = []
    if isinstance(per, dict):
        for key, value in per.items():
            if isinstance(value, dict):
                row = dict(value)
                row.setdefault("engine", key)
            else:
                row = {"engine": key, "rate": value}
            rows.append(row)
    elif isinstance(per, list):
        rows = [dict(x) for x in per if isinstance(x, dict)]
    return rows


def _sov_rows(proxy: dict) -> list[dict]:
    aggregate = _as_dict(proxy.get("aggregate"))
    rows = [dict(x) for x in _as_list(aggregate.get("share_of_voice")) if isinstance(x, dict)]
    for row in rows:
        row["_points"] = _num(_first(row, ["visibility_points", "points", "count", "mentions"])) or 0.0
    return sorted(rows, key=lambda r: r["_points"], reverse=True)


def _count_from(value: Any, total: Any) -> int | None:
    """Accept either a count or a 0 to 1 rate and return a count."""
    v = _num(value)
    if v is None:
        return None
    t = _num(total)
    if isinstance(value, float) and 0.0 <= v <= 1.0 and t:
        return int(round(v * t))
    return int(round(v))


def _prio_class(value: Any) -> str:
    text = _raw(value).strip().lower()
    return text if text in {"critical", "high", "medium", "low"} else "low"


def _tpl_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, (dict, list, tuple)):
        try:
            return json.dumps(value, indent=2, ensure_ascii=False, default=str)
        except (TypeError, ValueError):
            return _raw(value)
    return _raw(value)


# --------------------------------------------------------------------------- #
# sections
# --------------------------------------------------------------------------- #

def _cover(data: dict) -> str:
    brand = _e(data.get("brand"))
    return (
        '<header class="cover">'
        '<div class="mark" aria-hidden="true"></div>'
        '<div class="bar"></div>'
        '<div class="kicker">AEO audit</div>'
        f"<h1>{brand}</h1>"
        f'<p class="domain">{_e(data.get("domain"))}</p>'
        '<div class="meta">'
        f"<span>Report date <strong>{_e(data.get('date'))}</strong></span>"
        "<span>Prepared by <strong>Butter</strong></span>"
        "<span>Method <strong>search proxy and sampled AI answers</strong></span>"
        "</div>"
        "</header>"
    )


def _summary(data: dict) -> str:
    site_audit = _as_dict(data.get("site_audit"))
    site = _as_dict(site_audit.get("site"))
    proxy = _as_dict(data.get("proxy"))
    aggregate = _as_dict(proxy.get("aggregate"))
    ai = _as_dict(data.get("ai"))

    pages = _pages(site_audit)
    page_count = _int(_first(site, ["page_count", "pages"]))
    if page_count is None:
        page_count = len(pages) if pages else None
    with_schema = sum(1 for p in pages if _as_list(p.get("schema_types")))

    presence_n = _int(_first(aggregate, ["presence_n", "questions_n"])) or len(_per_intent(proxy))
    present = _count_from(aggregate.get("presence"), presence_n)

    answers = _as_list(ai.get("answers"))
    if answers:
        cited = sum(1 for a in answers if isinstance(a, dict) and a.get("cited"))
        answer_count = len(answers)
    else:
        cited = None
        answer_count = 0
        for row in _per_engine(ai):
            c = _int(row.get("cited"))
            q = _int(row.get("questions"))
            if c is not None:
                cited = (cited or 0) + c
            if q is not None:
                answer_count += q

    sov = _sov_rows(proxy)
    brand_key = _domain_key(data.get("domain"))
    rank = None
    for index, row in enumerate(sov, start=1):
        if _domain_key(_first(row, ["domain", "brand", "name"])) == brand_key:
            rank = index
            break

    tiles = [
        (
            f"{with_schema} of {page_count}" if page_count else _raw(with_schema if pages else None),
            "Pages with schema",
            "structured data found on crawled pages",
        ),
        (
            f"{present} of {presence_n}" if present is not None and presence_n else _raw(present),
            "Brand in search proxy",
            "questions where the brand appears in results",
        ),
        (
            f"{cited} of {answer_count}" if cited is not None and answer_count else _raw(cited),
            "AI citations",
            "sampled AI answers that cited the brand",
        ),
        (
            f"#{rank}" if rank else "not ranked",
            "Share of voice rank",
            "position against tracked competitors",
        ),
    ]
    body = "".join(
        '<div class="kpi">'
        f'<div class="value">{_e(value)}</div>'
        f'<div class="label">{_e(label)}</div>'
        f'<div class="hint">{_e(hint)}</div>'
        "</div>"
        for value, label, hint in tiles
    )
    readiness = _num(site.get("ready_score"))
    lead = (
        f"Site readiness score: {_raw(readiness)} out of 100. "
        if readiness is not None
        else ""
    )
    return (
        '<section class="card" id="summary">'
        "<h2>Summary</h2>"
        f'<p class="sub">Four numbers to read first. {lead}Search results are a proxy and AI answers vary per run.</p>'
        f'<div class="kpi-grid">{body}</div>'
        "</section>"
    )


def _search_presence(data: dict) -> str:
    proxy = _as_dict(data.get("proxy"))
    aggregate = _as_dict(proxy.get("aggregate"))
    rows = _per_intent(proxy)

    table_rows = []
    for row in sorted(rows, key=lambda r: _raw(r.get("intent")).lower()):
        questions = _int(row.get("questions")) or _int(row.get("n"))
        present = _count_from(first_of(row, ["present", "client_present", "presence"]), questions)
        if present is None:
            present = _int(row.get("present_n"))
        top3 = _count_from(first_of(row, ["top3", "in_top3"]), questions)
        best = _int(first_of(row, ["best_rank", "client_rank", "rank"]))
        table_rows.append([
            _e(row.get("intent")),
            _e(questions),
            _e(present),
            _e(top3),
            _e(best),
            _e(_pct(present, questions)),
        ])

    headers = [
        ("Intent", ""),
        ("Questions", "num"),
        ("Brand present", "num"),
        ("In top 3", "num"),
        ("Best rank", "num"),
        ("Presence", "num"),
    ]
    if table_rows:
        table = _table(headers, table_rows)
    else:
        table = f'<p class="note">Per intent results {NOT_MEASURED}.</p>'

    total_n = _int(first_of(aggregate, ["presence_n", "questions_n"]))
    total_present = _count_from(aggregate.get("presence"), total_n)
    top3_n = _int(aggregate.get("top3_n"))
    top3 = _count_from(aggregate.get("top3"), top3_n)
    stats = "".join([
        _stat("Questions checked", total_n),
        _stat("Brand present", f"{total_present} of {total_n}" if total_present is not None and total_n else total_present),
        _stat("In top 3", f"{top3} of {top3_n}" if top3 is not None and top3_n else top3),
    ])
    backend = _raw(proxy.get("backend"))
    return (
        '<section class="card" id="search">'
        "<h2>Where the brand shows up in search</h2>"
        f'<p class="sub">Backend: {_e(backend)}. This is a search proxy, not Google itself.</p>'
        f'<div class="stats">{stats}</div>'
        f"{table}"
        "</section>"
    )


def first_of(mapping: dict, keys: list[str]) -> Any:
    return _first(mapping, keys)


def _ai_section(data: dict) -> str:
    ai = _as_dict(data.get("ai"))
    aggregate = _as_dict(ai.get("aggregate"))
    engines = [e for e in _as_list(ai.get("engines")) if e]
    rows = _per_engine(ai)

    table_rows = []
    for row in rows:
        engine = _first(row, ["engine", "name"])
        questions = _int(first_of(row, ["questions", "n", "answers"]))
        mentioned = _int(first_of(row, ["mentioned", "mention"]))
        recommended = _int(first_of(row, ["recommended", "recommend"]))
        cited = _int(row.get("cited"))
        rate = _num(first_of(row, ["rate", "mention_rate"]))
        ci = row.get("ci")
        ci_text = ""
        if isinstance(ci, (list, tuple)) and len(ci) == 2:
            low, high = _num(ci[0]), _num(ci[1])
            if low is not None and high is not None:
                ci_text = f" ({round(low * 100)}% to {round(high * 100)}%)"
        rate_text = f"{round(rate * 100)}%{ci_text}" if rate is not None else NOT_MEASURED
        table_rows.append([
            _e(engine),
            _e(questions),
            _e(mentioned),
            _e(recommended),
            _e(cited),
            _e(rate_text),
        ])

    headers = [
        ("Engine", ""),
        ("Answers", "num"),
        ("Mentioned", "num"),
        ("Recommended", "num"),
        ("Cited", "num"),
        ("Mention rate", "num"),
    ]
    table = _table(headers, table_rows) if table_rows else f'<p class="note">Per engine results {NOT_MEASURED}.</p>'

    competitor_counts = _as_dict(aggregate.get("competitor_counts"))
    chips = ""
    if competitor_counts:
        ordered = sorted(competitor_counts.items(), key=lambda kv: _num(kv[1]) or 0, reverse=True)[:10]
        items = "".join(f'<li class="chip">{_e(k)}: {_e(v)}</li>' for k, v in ordered)
        chips = f'<h3>Rivals the engines mention</h3><ul class="chips">{items}</ul>'

    runs = _int(ai.get("runs"))
    answers = [a for a in _as_list(ai.get("answers")) if isinstance(a, dict)]
    mode = aggregate.get("mode") or (answers[0].get("mode") if answers else None)
    sub = (
        f"{_raw(len(engines))} engines, {_raw(runs)} runs per question, mode {_raw(mode)}. "
        "AI answers vary per run, so treat these as rates, not fixed facts."
    )
    return (
        '<section class="card" id="ai-engines">'
        "<h2>What AI engines say</h2>"
        f'<p class="sub">{_e(sub)}</p>'
        f"{table}"
        f"{chips}"
        "</section>"
    )


def _competitors(data: dict) -> str:
    profile_list = [c for c in _as_list(data.get("competitors")) if isinstance(c, dict)]
    sov = _sov_rows(_as_dict(data.get("proxy")))
    total_points = sum(row["_points"] for row in sov) or None

    profile_by_domain = {_domain_key(p.get("domain")): p for p in profile_list}
    ordered = list(sov)
    sov_keys = {_domain_key(_first(r, ["domain", "brand", "name"])) for r in ordered}
    for profile in profile_list:
        if _domain_key(profile.get("domain")) not in sov_keys:
            ordered.append({"domain": profile.get("domain"), "_points": 0.0, "profile_only": True})

    share_rows = []
    for row in ordered:
        domain = _first(row, ["domain", "brand", "name"])
        profile = profile_by_domain.get(_domain_key(domain), {})
        points = _num(row.get("_points")) or 0.0
        share = _first(row, ["share", "share_of_voice"])
        share_text = f"{round(_num(share) * 100)}%" if _num(share) is not None and _num(share) <= 1 else _raw(share)
        if share_text == NOT_MEASURED and total_points:
            share_text = f"{round(100.0 * points / total_points)}%"
        appeared = first_of(row, ["questions_appeared", "appeared", "appearances"])
        if appeared is None:
            appeared = profile.get("questions_appeared")
        top3 = first_of(row, ["top3", "in_top3"])
        if top3 is None:
            top3 = profile.get("top3")
        row_type = "this brand" if _domain_key(domain) == _domain_key(data.get("domain")) else profile.get("type")
        share_rows.append([
            _e(domain),
            _e(row_type),
            _e(appeared),
            _e(top3),
            _e(points),
            _e(share_text),
        ])

    share_headers = [
        ("Domain", ""),
        ("Type", ""),
        ("Questions appeared", "num"),
        ("Top 3", "num"),
        ("Visibility points", "num"),
        ("Share", "num"),
    ]
    share_table = (
        _table(share_headers, share_rows)
        if share_rows
        else f'<p class="note">Share of voice {NOT_MEASURED}.</p>'
    )

    site_audit = _as_dict(data.get("site_audit"))
    site = _as_dict(site_audit.get("site"))
    brand_row = [
        _e(f"{_raw(data.get('brand'))} (this report)"),
        _e("client"),
        _e(_first(site, ["llms_txt_ok", "llms_txt", "has_llms_txt"])),
        _e(_first(site, ["sitemap_size", "sitemap_pages", "pages_in_sitemap"])),
        _e(_first(site, ["robots_ai_allowed", "ai_crawlers_allowed", "crawlers_allowed"])),
        _e(len(_as_list(site.get("schema_inventory"))) if isinstance(site.get("schema_inventory"), dict) else None),
        _e(_first(site, ["pricing_visible"])),
        _e(_first(site, ["review_visible", "reviews_visible"])),
        _e(_num(site.get("ready_score"))),
    ]
    matrix_rows = []
    for profile in profile_list:
        matrix_rows.append([
            _e(profile.get("domain")),
            _e(profile.get("type")),
            _e(profile.get("llms_txt_ok")),
            _e(profile.get("sitemap_size")),
            _e(profile.get("robots_ai_allowed")),
            _e(len(_as_list(profile.get("schema_types"))) if profile.get("schema_types") is not None else None),
            _e(profile.get("pricing_visible")),
            _e(profile.get("review_visible")),
            _e(_num(profile.get("ready_score"))),
        ])
    matrix_headers = [
        ("Entity", ""),
        ("Type", ""),
        ("LLMs.txt", ""),
        ("Sitemap", "num"),
        ("AI bots", "num"),
        ("Schema", "num"),
        ("Pricing", ""),
        ("Reviews", ""),
        ("Ready", "num"),
    ]
    matrix = '<div class="gap-matrix">' + _table(matrix_headers, [brand_row] + matrix_rows) + "</div>"

    notes = [p.get("note") for p in profile_list if p.get("note")]
    note_html = ""
    if notes:
        items = "".join(f"<li>{_e(n)}</li>" for n in notes)
        note_html = f'<h3>Competitor notes</h3><ul>{items}</ul>'

    return (
        '<section class="card" id="competitors">'
        "<h2>Competitor share of voice</h2>"
        '<p class="sub">Share is derived from measured visibility points in the search proxy. Zero means the domain was tracked but did not appear.</p>'
        f"{share_table}"
        "<h3>Signal gap matrix</h3>"
        '<p class="sub">Where the brand stands against each competitor on the signals AI engines lean on.</p>'
        f"{matrix}"
        f"{note_html}"
        "</section>"
    )


def _technical(data: dict) -> str:
    site_audit = _as_dict(data.get("site_audit"))
    site = _as_dict(site_audit.get("site"))
    pages = _pages(site_audit)

    refused = [p for p in pages if (_int(p.get("status")) or 0) >= 400]
    robots = _first(site, ["robots_txt", "robots", "robots_present", "robots_txt_found"])
    allowed = _first(site, ["robots_ai_allowed", "ai_crawlers_allowed", "crawlers_allowed"])
    total_bots = _first(site, ["crawlers_total", "ai_crawlers_total", "robots_crawlers_total"])
    sitemap = _first(site, ["sitemap_size", "sitemap_pages", "pages_in_sitemap"])

    stats = "".join([
        _stat("Robots.txt", robots),
        _stat("AI crawlers allowed", f"{allowed} of {total_bots}" if allowed is not None and total_bots else allowed),
        _stat("Pages crawled", len(pages) if pages else _first(site, ["page_count", "pages"])),
        _stat("Refused to our script", len(refused) if pages else None),
        _stat("Sitemap pages", sitemap),
        _stat("Site readiness", _num(site.get("ready_score"))),
    ])

    refused_html = ""
    if refused:
        rows = [
            [_e(p.get("url")), _e(p.get("status")), _e(p.get("title"))]
            for p in refused[:30]
        ]
        refused_html = "<h3>Pages that refused our script</h3>" + _table(
            [("URL", "url"), ("Status", "num"), ("Title", "")], rows
        )

    return (
        '<section class="card" id="technical">'
        "<h2>Technical access</h2>"
        '<p class="sub">Crawler and robots numbers from the site audit.</p>'
        f'<div class="stats">{stats}</div>'
        f"{refused_html}"
        '<p class="note">A page that refused our script is refused to our script. It is not proof that AI bots are blocked unless robots.txt says so.</p>'
        "</section>"
    )


def _schema_section(data: dict) -> str:
    site_audit = _as_dict(data.get("site_audit"))
    site = _as_dict(site_audit.get("site"))
    pages = _pages(site_audit)
    inventory = site.get("schema_inventory")

    inv_rows = []
    if isinstance(inventory, dict):
        for name, count in sorted(inventory.items(), key=lambda kv: _num(kv[1]) or 0, reverse=True):
            inv_rows.append([_e(name), _e(count)])
    elif isinstance(inventory, list):
        for entry in inventory:
            if isinstance(entry, dict):
                inv_rows.append([_e(_first(entry, ["type", "name"])), _e(_first(entry, ["count", "pages"]))])
            else:
                inv_rows.append([_e(entry), ""])
    inv_html = (
        "<h3>Schema inventory</h3>" + _table([("Schema type", ""), ("Count", "num")], inv_rows)
        if inv_rows
        else f'<h3>Schema inventory</h3><p class="note">{NOT_MEASURED}.</p>'
    )

    sameas = _as_list(site.get("sameas")) or _as_list(site.get("same_as"))
    if sameas:
        chips = "".join(f'<li class="chip">{_e(x)}</li>' for x in sameas)
        sameas_html = f'<h3>Entity links (sameAs)</h3><ul class="chips">{chips}</ul>'
    else:
        sameas_html = f'<h3>Entity links (sameAs)</h3><p class="note">{NOT_MEASURED}.</p>'

    with_author = sum(1 for p in pages if p.get("has_author"))
    with_date = sum(1 for p in pages if p.get("has_date"))
    with_schema = sum(1 for p in pages if _as_list(p.get("schema_types")))
    missing_alt = _int(site.get("images_missing_alt"))
    images = _int(site.get("images"))
    if missing_alt is None and pages:
        missing_alt = sum(_int(p.get("images_missing_alt")) or 0 for p in pages)
    if images is None and pages:
        images = sum(_int(p.get("images")) or 0 for p in pages)

    stats = "".join([
        _stat("Pages with schema", f"{with_schema} of {len(pages)}" if pages else with_schema),
        _stat("Pages with author", f"{with_author} of {len(pages)}" if pages else with_author),
        _stat("Pages with a date", f"{with_date} of {len(pages)}" if pages else with_date),
        _stat("Images", images),
        _stat("Images missing alt", missing_alt),
        _stat("Entity sameAs links", len(sameas) if sameas else None),
    ])

    return (
        '<section class="card" id="schema">'
        "<h2>Schema, entity and trust signals</h2>"
        '<p class="sub">Structured data, authorship, dates and entity links found on the site.</p>'
        f'<div class="stats">{stats}</div>'
        f"{inv_html}"
        f"{sameas_html}"
        "</section>"
    )


def _content_gap(data: dict) -> str:
    site_audit = _as_dict(data.get("site_audit"))
    site = _as_dict(site_audit.get("site"))
    pages = _pages(site_audit)

    thin = [p for p in pages if "thin" in _as_list(p.get("issues"))]
    multi_h1 = [p for p in pages if "multi_h1" in _as_list(p.get("issues"))]
    thin_count = _int(site.get("thin_pages"))
    multi_count = _int(site.get("multi_h1_pages"))
    if thin_count is None and pages:
        thin_count = len(thin)
    if multi_count is None and pages:
        multi_count = len(multi_h1)

    stats = "".join([
        _stat("Thin pages", thin_count),
        _stat("Pages with several H1", multi_count),
        _stat("Pages checked", len(pages) if pages else _int(_first(site, ["page_count", "pages"]))),
    ])

    thin_html = ""
    if thin:
        rows = [
            [_e(p.get("url")), _e(p.get("words")), _e(", ".join(_raw(i) for i in _as_list(p.get("issues"))))]
            for p in thin[:40]
        ]
        thin_html = "<h3>Thin pages</h3>" + _table(
            [("URL", "url"), ("Words", "num"), ("Issues", "")], rows
        )

    multi_html = ""
    if multi_h1:
        rows = [
            [_e(p.get("url")), _e(p.get("h1_count")), _e(p.get("h1"))]
            for p in multi_h1[:40]
        ]
        multi_html = "<h3>Pages competing with themselves</h3>" + _table(
            [("URL", "url"), ("H1 count", "num"), ("H1", "")], rows
        )

    if not thin_html and not multi_html:
        thin_html = f'<p class="note">No page level content gap rows were recorded. Values are {NOT_MEASURED}.</p>'

    return (
        '<section class="card" id="content-gap">'
        "<h2>Content gap</h2>"
        '<p class="sub">Pages too thin to answer a question, and pages with more than one H1.</p>'
        f'<div class="stats">{stats}</div>'
        f"{thin_html}"
        f"{multi_html}"
        "</section>"
    )


def _fixes(data: dict) -> str:
    fixes = [f for f in _as_list(data.get("fixes")) if isinstance(f, dict)]
    fix_rows = []
    for index, fix in enumerate(fixes, start=1):
        n = fix.get("n")
        prio = _raw(fix.get("priority"))
        fix_rows.append([
            _e(n if n is not None else index),
            _e(fix.get("finding")),
            _e(fix.get("action")),
            _e(fix.get("impact")),
            f'<span class="badge {_prio_class(prio)}">{_e(prio)}</span>',
            _e(fix.get("owner")),
            _e(fix.get("effort")),
            _e(fix.get("kpi")),
            _e(fix.get("done_when")),
        ])
    headers = [
        ("#", "num"),
        ("Finding", ""),
        ("Action", ""),
        ("Impact", ""),
        ("Priority", ""),
        ("Owner", ""),
        ("Effort", ""),
        ("KPI", ""),
        ("Done when", ""),
    ]
    table = _table(headers, fix_rows) if fix_rows else f'<p class="note">No fixes recorded. Values are {NOT_MEASURED}.</p>'
    counts = {}
    for fix in fixes:
        key = _prio_class(fix.get("priority"))
        counts[key] = counts.get(key, 0) + 1
    summary = ", ".join(f"{counts[k]} {k}" for k in ("critical", "high", "medium", "low") if counts.get(k))
    fix_word = "fix" if len(fixes) == 1 else "fixes"
    sub = f"{len(fixes)} {fix_word}, {summary}." if fixes else "Fix list is empty."
    return (
        '<section class="card" id="fixes">'
        "<h2>Fix list</h2>"
        f'<p class="sub">{_e(sub)} Work the critical rows first.</p>'
        f"{table}"
        "</section>"
    )


def _pages_to_write(data: dict) -> str:
    pages = [p for p in _as_list(data.get("pages_to_write")) if isinstance(p, dict)]
    if not pages:
        return (
            '<section class="card" id="pages-to-write"><h2>Pages to write</h2>'
            f'<p class="note">No pages were specified. Values are {NOT_MEASURED}.</p></section>'
        )
    cards = []
    for page in pages:
        who = _as_list(page.get("who_ranks_top3"))
        who_text = ", ".join(_raw(x) for x in who) if who else _raw(page.get("who_ranks_top3"))
        outline = [x for x in _as_list(page.get("outline")) if x]
        outline_html = (
            "<ol>" + "".join(f"<li>{_e(x)}</li>" for x in outline) + "</ol>"
            if outline
            else f'<p class="note">Outline {NOT_MEASURED}.</p>'
        )
        cards.append(
            '<article class="pagecard">'
            f"<h3>{_e(page.get('title'))}</h3>"
            f'<p class="q">{_e(page.get("question"))}</p>'
            f'<p class="who">Who ranks top 3: {_e(who_text)}</p>'
            f"{outline_html}"
            "</article>"
        )
    return (
        '<section class="card" id="pages-to-write">'
        "<h2>Pages to write</h2>"
        '<p class="sub">Each page is aimed at one question the brand does not own yet.</p>'
        + "".join(cards)
        + "</section>"
    )


def _templates(data: dict) -> str:
    templates = _as_dict(data.get("templates"))
    if not templates:
        return (
            '<section class="card" id="templates"><h2>Templates</h2>'
            f'<p class="note">No templates supplied. Values are {NOT_MEASURED}.</p></section>'
        )
    keys = [k for k in _TEMPLATE_ORDER if k in templates]
    keys += sorted(k for k in templates if k not in keys)
    blocks = []
    for key in keys:
        label = _raw(key).replace("_", " ")
        blocks.append(
            f'<div class="tpl-label">{_e(label)}</div>'
            f"<pre>{_html.escape(_tpl_text(templates[key]), quote=False)}</pre>"
        )
    return (
        '<section class="card" id="templates">'
        "<h2>Templates</h2>"
        '<p class="sub">Ready to adapt. Replace the placeholders with real facts before publishing.</p>'
        + "".join(blocks)
        + "</section>"
    )


def _roadmap(data: dict) -> str:
    roadmap = _as_dict(data.get("roadmap"))
    phases = [("30", "First 30 days"), ("60", "Days 31 to 60"), ("90", "Days 61 to 90")]
    columns = []
    for key, title in phases:
        items = roadmap.get(key)
        if items is None:
            items = roadmap.get(int(key)) if key.isdigit() else None
        rows = [x for x in _as_list(items) if x]
        body = "".join(f"<li>{_e(x)}</li>" for x in rows) if rows else f"<li>{NOT_MEASURED}</li>"
        columns.append(
            '<div class="phase">'
            f"<h3>{_e(title)}</h3>"
            f"<ul>{body}</ul>"
            "</div>"
        )
    return (
        '<section class="card" id="roadmap">'
        "<h2>30/60/90 roadmap</h2>"
        '<p class="sub">Ordered by effort and expected effect. Re-measure at each checkpoint.</p>'
        f'<div class="roadmap">{"".join(columns)}</div>'
        "</section>"
    )


def _scorecard(data: dict) -> str:
    rows = [r for r in _as_list(data.get("scorecard")) if isinstance(r, dict)]
    table_rows = []
    for row in rows:
        table_rows.append([
            _e(_first(row, ["metric", "name"])),
            _e(_first(row, ["baseline", "today", "start"])),
            _e(_first(row, ["target_day90", "target", "goal"])),
        ])
    table = (
        _table([("Metric", ""), ("Baseline", ""), ("Target day 90", "")], table_rows)
        if table_rows
        else f'<p class="note">Scorecard values are {NOT_MEASURED}.</p>'
    )
    return (
        '<section class="card" id="scorecard">'
        "<h2>Measurement scorecard</h2>"
        '<p class="sub">Baseline is today. Target is day 90 and is checked with the same method.</p>'
        f"{table}"
        "</section>"
    )


def _why_not(data: dict) -> str:
    reasons = [r for r in _as_list(data.get("why_not_recommended")) if r]
    return (
        '<section class="card" id="why-not">'
        "<h2>Why AI is not recommending you</h2>"
        '<p class="sub">Reasons drawn from the measured signals above.</p>'
        f"{_bullets(reasons)}"
        "</section>"
    )


def _limits(data: dict) -> str:
    limits = [x for x in _as_list(data.get("limits")) if x]
    if not limits:
        limits = ["No limits were recorded with this data set."]
    items = "".join(f"<li>{_e(x)}</li>" for x in limits)
    return (
        '<section class="card limits" id="limits">'
        "<h2>Honest limits</h2>"
        '<p class="sub">What this report can and cannot prove.</p>'
        f"<ul>{items}</ul>"
        "</section>"
    )


# --------------------------------------------------------------------------- #
# document
# --------------------------------------------------------------------------- #

def _load_css() -> str:
    try:
        text = _CSS_FILE.read_text(encoding="utf-8")
        if text.strip():
            return text
    except OSError:
        pass
    return (
        "body{font-family:system-ui,sans-serif;color:#655A48;background:#FFFDF5;"
        "margin:0;padding:24px}section{max-width:1000px;margin:0 auto 24px}"
        "h1,h2{font-family:Georgia,serif;color:#59450A}table{border-collapse:collapse;width:100%}"
        "td,th{border-bottom:1px solid #E4D8B8;padding:8px;text-align:left}"
    )


def _document(data: dict, css: str, mock: bool) -> str:
    parts = [
        _cover(data),
        _summary(data),
        _search_presence(data),
        _ai_section(data),
        _competitors(data),
        _technical(data),
        _schema_section(data),
        _content_gap(data),
        _fixes(data),
        _pages_to_write(data),
        _templates(data),
        _roadmap(data),
        _scorecard(data),
        _why_not(data),
        _limits(data),
    ]
    banner = (
        '<div class="mock-banner">MOCK data. Do not send this report to a client until real collection is run.</div>'
        if mock
        else ""
    )
    footer = (
        "<footer>"
        f"<span>{_e(data.get('brand'))} AEO audit, {_e(data.get('date'))}</span>"
        f"<span>Butter{' MOCK' if mock else ''}</span>"
        "</footer>"
    )
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{_e(data.get('brand'))} AEO audit</title>\n"
        f"<style>\n{css}\n</style>\n</head>\n"
        f'<body class="{"mock" if mock else "live"}">\n'
        f"{banner}\n"
        '<div class="page">\n'
        + "\n".join(parts)
        + "\n"
        + footer
        + "\n</div>\n</body>\n</html>\n"
    )


# --------------------------------------------------------------------------- #
# PDF
# --------------------------------------------------------------------------- #

def _chrome_candidates() -> list[Path]:
    roots = [
        os.environ.get("PROGRAMFILES"),
        os.environ.get("PROGRAMFILES(X86)"),
        os.environ.get("LOCALAPPDATA"),
    ]
    found = []
    for root in roots:
        if not root:
            continue
        found.append(Path(root) / "Google" / "Chrome" / "Application" / "chrome.exe")
    return found


def _find_chrome(chrome_path: str | None) -> str | None:
    if chrome_path:
        candidate = Path(chrome_path)
        if candidate.is_file():
            return str(candidate)
    for candidate in _chrome_candidates():
        if candidate.is_file():
            return str(candidate)
    return None


def _valid_pdf(path: Path) -> bool:
    try:
        if not path.is_file() or path.stat().st_size < 1000:
            return False
        with path.open("rb") as handle:
            return handle.read(4) == b"%PDF"
    except OSError:
        return False


def _pdf_weasyprint(document: str, out_dir: Path, pdf_path: Path) -> bool:
    try:
        import weasyprint  # type: ignore
    except Exception:
        return False
    try:
        weasyprint.HTML(string=document, base_url=str(out_dir)).write_pdf(str(pdf_path))
    except Exception:
        return False
    return _valid_pdf(pdf_path)


def _pdf_chrome(browser: str, html_path: Path, pdf_path: Path) -> bool:
    target = str(pdf_path.resolve())
    uri = html_path.resolve().as_uri()
    args = [
        browser,
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        "--disable-extensions",
        "--no-pdf-header-footer",
        f"--print-to-pdf={target}",
        uri,
    ]
    try:
        subprocess.run(args, capture_output=True, timeout=180, check=False)
    except (OSError, subprocess.SubprocessError):
        return False
    return _valid_pdf(pdf_path)


# --------------------------------------------------------------------------- #
# public API
# --------------------------------------------------------------------------- #

def build(data: ReportData, out_dir, use_pdf: bool = True, chrome_path: str | None = None) -> dict:
    """Render the report to out_dir. Returns {"html": path, "pdf": path or None}."""
    if not isinstance(data, dict):
        raise TypeError("ReportData must be a dict")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    ai = _as_dict(data.get("ai"))
    mock = bool(data.get("mock"))
    document = _document(data, _load_css(), mock)

    html_path = out / "report.html"
    html_path.write_text(document, encoding="utf-8")

    pdf_path: Path | None = None
    if use_pdf:
        candidate = out / "report.pdf"
        if _pdf_weasyprint(document, out, candidate):
            pdf_path = candidate
        else:
            browser = _find_chrome(chrome_path)
            if browser and _pdf_chrome(browser, html_path, candidate):
                pdf_path = candidate
            elif candidate.exists():
                try:
                    candidate.unlink()
                except OSError:
                    pass

    return {"html": str(html_path), "pdf": str(pdf_path) if pdf_path else None}


def load_json(path) -> dict:
    """Read a ReportData JSON file. Raises ValueError when it is not an object."""
    text = Path(path).read_text(encoding="utf-8-sig")
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError(f"report data must be a JSON object, got {type(data).__name__}")
    return data


def main(args=None) -> int:
    parser = argparse.ArgumentParser(description="Build the Butter client report from ReportData JSON.")
    parser.add_argument("data", help="path to ReportData JSON")
    parser.add_argument("--out-dir", default=".", help="directory for report.html and report.pdf")
    parser.add_argument("--no-pdf", action="store_true", help="write HTML only")
    parser.add_argument("--chrome", default=None, help="path to a Chrome executable for PDF printing")
    parsed = parser.parse_args(args)
    result = build(
        load_json(parsed.data),
        parsed.out_dir,
        use_pdf=not parsed.no_pdf,
        chrome_path=parsed.chrome,
    )
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
