"""GSC / Bing / GA4 integration.

Real adapters for Google Search Console, Bing Webmaster, and GA4 (search
performance, indexing, AI-referral traffic). Fixture-tested (recorded responses);
report 'blocked: no credentials' until OAuth/keys are present. Never fabricate live
data. Non-interactive.

Stdlib-only. Each adapter exposes:

    available() -> bool                       False when its credentials are absent
    query_search_performance(site, days) -> list[dict]
                                              builds the provider request (method /
                                              path / headers / payload), performs it
                                              via urllib, and parses the response
    parse(payload) -> list[dict]              parse a canned (recorded) response

Credentials:
    SearchConsoleAdapter   GSC_CREDENTIALS   path to a service-account JSON (or a
                                             JSON/string carrying an access_token).
                                             A live OAuth2 token exchange needs RSA
                                             signing, which stdlib cannot do, so a
                                             pre-fetched ``access_token`` is required.
    BingWebmasterAdapter   BING_WEBMASTER_KEY  api-key header on api.bing.com.
    GA4Adapter             GA4_PROPERTY_ID + GA4_CREDENTIALS  runReport.

CLI: butter gsc report --domain d --source gsc|bing|ga4 [--days 28] [--json]
"""
from __future__ import annotations

import json
import os
import urllib.request
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote

GSC_ENDPOINT = "https://www.googleapis.com/webmasters/v3/sites/{site}/searchAnalytics/query"
BING_ENDPOINT = "https://api.bing.com/webmaster/v3/{site}/QueryStats"
GA4_ENDPOINT = "https://analyticsdata.googleapis.com/v1beta/properties/{property}:runReport"


class AdapterError(RuntimeError):
    """Raised when an adapter cannot satisfy a request honestly."""


def _date_range(days: int) -> tuple[str, str]:
    n = max(1, int(days))
    end = date.today()
    start = end - timedelta(days=n - 1)
    return start.isoformat(), end.isoformat()


def _load_credentials(env_name: str):
    """Return the credential dict/string for an env var, or None if absent.

    A value that names an existing file is read as JSON (service-account style);
    otherwise the raw string is returned wrapped as ``{"value": raw}``.
    """
    raw = os.environ.get(env_name)
    if not raw:
        return None
    p = Path(raw)
    if p.is_file():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {"value": raw}
    return {"value": raw}


def _token_from_credentials(creds, env_name: str) -> str:
    """Resolve a bearer token from loaded credentials, or fail honestly."""
    if creds is None:
        raise AdapterError(f"no credentials ({env_name})")
    if isinstance(creds, dict):
        tok = creds.get("access_token") or creds.get("token")
        if tok:
            return str(tok)
        raise AdapterError(
            f"{env_name} present but no access_token: a live OAuth2 token "
            "exchange needs RSA signing, which this stdlib-only build cannot do. "
            "Set 'access_token' in the credentials JSON."
        )
    return str(creds)


class SearchConsoleAdapter:
    """Google Search Console searchAnalytics/query adapter (OAuth2 bearer)."""

    def __init__(self, timeout: int = 15) -> None:
        self._timeout = timeout

    def available(self) -> bool:
        return bool(os.environ.get("GSC_CREDENTIALS"))

    def _token(self) -> str:
        return _token_from_credentials(_load_credentials("GSC_CREDENTIALS"),
                                       "GSC_CREDENTIALS")

    def _build_request(self, site: str, days: int, token: str) -> urllib.request.Request:
        start, end = _date_range(days)
        url = GSC_ENDPOINT.format(site=quote(site or ""))
        body = {
            "startDate": start,
            "endDate": end,
            "dimensions": ["query"],
            "rowLimit": 100,
        }
        return urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            method="POST",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )

    def parse(self, payload: dict) -> list[dict]:
        rows = payload.get("rows") or []
        out: list[dict] = []
        for r in rows:
            keys = r.get("keys") or []
            out.append({
                "query": (keys[0] if keys else ""),
                "clicks": r.get("clicks", 0),
                "impressions": r.get("impressions", 0),
                "ctr": r.get("ctr", 0.0),
                "position": r.get("position", 0.0),
            })
        return out

    def query_search_performance(self, site: str, days: int = 28) -> list[dict]:
        if not self.available():
            raise AdapterError("no credentials (GSC_CREDENTIALS)")
        token = self._token()
        req = self._build_request(site, days, token)
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8", "replace"))
        except AdapterError:
            raise
        except Exception as e:  # noqa: BLE001 - surface any network failure
            raise AdapterError(f"GSC request failed: {e}") from e
        return self.parse(payload)


class BingWebmasterAdapter:
    """Bing Webmaster API adapter (api-key header on api.bing.com/webmaster/v3)."""

    def __init__(self, timeout: int = 15) -> None:
        self._timeout = timeout

    def available(self) -> bool:
        return bool(os.environ.get("BING_WEBMASTER_KEY"))

    def _build_request(self, site: str, days: int, key: str) -> urllib.request.Request:
        start, end = _date_range(days)
        url = BING_ENDPOINT.format(site=quote(site or ""))
        url += f"?startDate={start}&endDate={end}"
        return urllib.request.Request(
            url,
            method="GET",
            headers={"api-key": key, "Accept": "application/json"},
        )

    def parse(self, payload: dict) -> list[dict]:
        # Accept both the QueryStatsData list and a plain "data" list.
        data = payload.get("QueryStatsData") or payload.get("data") or []
        if isinstance(data, dict):
            data = data.get("QueryStatsData") or data.get("data") or []
        out: list[dict] = []
        for r in data or []:
            out.append({
                "query": r.get("Query") or r.get("query") or "",
                "clicks": r.get("Clicks", r.get("clicks", 0)),
                "impressions": r.get("Impressions", r.get("impressions", 0)),
                "ctr": r.get("CTR", r.get("ctr", 0.0)),
                "position": r.get("Position", r.get("position", 0.0)),
            })
        return out

    def query_search_performance(self, site: str, days: int = 28) -> list[dict]:
        if not self.available():
            raise AdapterError("no credentials (BING_WEBMASTER_KEY)")
        req = self._build_request(site, days, os.environ["BING_WEBMASTER_KEY"])
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8", "replace"))
        except AdapterError:
            raise
        except Exception as e:  # noqa: BLE001
            raise AdapterError(f"Bing request failed: {e}") from e
        return self.parse(payload)


class GA4Adapter:
    """Google Analytics Data API (runReport) adapter for referral/source traffic."""

    def __init__(self, timeout: int = 15) -> None:
        self._timeout = timeout

    def available(self) -> bool:
        return bool(os.environ.get("GA4_PROPERTY_ID")
                    and os.environ.get("GA4_CREDENTIALS"))

    def _token(self) -> str:
        return _token_from_credentials(_load_credentials("GA4_CREDENTIALS"),
                                       "GA4_CREDENTIALS")

    def _build_request(self, site: str, days: int, token: str) -> urllib.request.Request:
        # GA4 runReport is property-scoped, so `site` is informational here.
        start, end = _date_range(days)
        prop = os.environ.get("GA4_PROPERTY_ID", "")
        url = GA4_ENDPOINT.format(property=quote(prop))
        body = {
            "dateRanges": [{"startDate": start, "endDate": end}],
            "dimensions": [{"name": "sessionSource"}],
            "metrics": [
                {"name": "sessions"},
                {"name": "engagedSessions"},
                {"name": "conversions"},
            ],
        }
        return urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            method="POST",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
        )

    def parse(self, payload: dict) -> list[dict]:
        rows = payload.get("rows") or []
        out: list[dict] = []
        for r in rows:
            dims = [d.get("value", "") for d in (r.get("dimensionValues") or [])]
            metrics = [m.get("value", "0") for m in (r.get("metricValues") or [])]

            def _num(vals, i):
                try:
                    return float(vals[i])
                except (IndexError, ValueError, TypeError):
                    return 0.0

            out.append({
                "source": dims[0] if dims else "",
                "sessions": _num(metrics, 0),
                "engaged_sessions": _num(metrics, 1),
                "conversions": _num(metrics, 2),
            })
        return out

    def query_search_performance(self, site: str, days: int = 28) -> list[dict]:
        if not self.available():
            raise AdapterError("no credentials (GA4_PROPERTY_ID + GA4_CREDENTIALS)")
        token = self._token()
        req = self._build_request(site, days, token)
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8", "replace"))
        except AdapterError:
            raise
        except Exception as e:  # noqa: BLE001
            raise AdapterError(f"GA4 request failed: {e}") from e
        return self.parse(payload)


ADAPTERS: dict[str, SearchConsoleAdapter | BingWebmasterAdapter | GA4Adapter] = {
    "gsc": SearchConsoleAdapter(),
    "bing": BingWebmasterAdapter(),
    "ga4": GA4Adapter(),
}


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def _row_label(row: dict) -> str:
    return row.get("query") or row.get("source") or ""


def cmd_report(args) -> int:
    source = getattr(args, "source", "gsc")
    domain = getattr(args, "domain", "")
    days = getattr(args, "days", 28)
    adapter = ADAPTERS[source]

    if not adapter.available():
        if getattr(args, "json", False):
            print(json.dumps(
                {"source": source, "domain": domain, "blocked": "no credentials"},
                indent=2, ensure_ascii=False))
        else:
            print("blocked: no credentials")
        return 0

    try:
        rows = adapter.query_search_performance(domain, days=days)
    except AdapterError as e:
        if getattr(args, "json", False):
            print(json.dumps({"source": source, "domain": domain, "error": str(e)},
                             indent=2, ensure_ascii=False))
        else:
            print(f"error: {e}")
        return 1

    if getattr(args, "json", False):
        print(json.dumps(rows, indent=2, ensure_ascii=False))
        return 0

    print(f"gsc report — {source} {domain} (last {days} days)")
    if not rows:
        print("  no rows returned")
        return 0
    for row in rows:
        label = _row_label(row)
        metrics = "  ".join(f"{k}={v}" for k, v in row.items() if k != "query" and k != "source")
        print(f"  {label:<40} {metrics}")
    return 0


def register(sub) -> None:
    p = sub.add_parser("gsc", help="GSC / Bing / GA4 search-performance adapters")
    sp = p.add_subparsers(dest="gsc_cmd", metavar="COMMAND")

    r = sp.add_parser("report", help="query search performance for a domain")
    r.add_argument("--domain", required=True, help="domain, e.g. example.com")
    r.add_argument("--source", choices=sorted(ADAPTERS), default="gsc",
                   help="data source (default gsc)")
    r.add_argument("--days", type=int, default=28, help="lookback window (default 28)")
    r.add_argument("--json", action="store_true", help="emit JSON")
    r.set_defaults(func=cmd_report)
