# Changelog

## Unreleased

### Fixed
- Fresh `pip install -e .` failed with `package directory 'butter/audit' does not exist` because `pyproject.toml` listed a `butter.audit` package that was never committed (the audit engine lives under `butter/engines/`, imported as `butter.<engine>` modules). Removed the stale entry so only `butter` and `butter.providers` are packaged.
