# Changelog

## Unreleased

### Fixed
- Fresh `pip install -e .` failed with `package directory 'butter/audit' does not exist`: `pyproject.toml` listed a `butter.audit` package that was never committed (there is no `butter/audit/` or `butter/engines/` directory; site auditing lives in `butter/site_audit.py`, alongside `butter/engine.py` and `butter/analyze.py`). `packages` is now `["butter", "butter.providers", "butter.data"]`.
- Regular (non-editable) installs were still missing runtime resources, so `butter.data.load_platforms()/load_crawlers()` (which read `butter/data/*.json` via `Path(__file__).parent`) and the report stylesheet (resolved by `butter/report_build.py` as `report_templates/report.css`) are now shipped via `[tool.setuptools.package-data]`: `butter = ["report_templates/*"]`, `"butter.data" = ["*.json"]`.
