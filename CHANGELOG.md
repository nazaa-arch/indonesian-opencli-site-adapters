# Changelog

All notable changes to **indonesian-opencli-site-adapters** are documented in this file.

## [2.0.0] - 2026-12-31

### Security & Breaking Changes
- **Zero-PII-leakage `ExecutionPlan.commands`:** Raw sensitive values (`npwp`, `nik`, `nib`, `billing_code`) are no longer interpolated into compiled command arguments (Python & TypeScript). They are now emitted as `${SENSITIVE:<param_name>}` runtime bindings with `"sensitive_binding": true`.
- **Canonical `cli_command`:** Generated commands now use `id-opencli plan ...` (matching `pyproject.toml`) instead of `opencli run ...`.
- **Strict IDR & calendar date validation:** `validate_positive_idr` now rejects negative numbers, decimals, and non-numeric strings; `validate_iso_date` verifies real calendar dates; `validate_nik` validates embedded birth date (`DDMMYY`, including female `+40` encoding) and rejects repeated digits.

### Added
- **Single-source catalog & schema:** `indonesian_opencli_adapters/catalog.json` (8 adapters, 14 actions) consumed by both Python and Next.js/TypeScript, plus Draft 2020-12 JSON Schema at `schemas/site-adapter-v1.json`.
- **Stdio MCP Server (`indonesian_opencli_adapters/mcp_server.py`):** Zero-dependency JSON-RPC 2.0 server (`id-opencli mcp-serve [--live-public]`).
- **Live public portal fetcher (`indonesian_opencli_adapters/live_fetcher.py`):** Read-only HTML parsers for `bi-kurs` and `lpse-spse` (`id-opencli fetch`), strictly blocking authenticated or mutating actions.
- **Persistent storage (`indonesian_opencli_adapters/storage.py`):** SQLite `PersistentRateLimiter` (`--rate-limit-db`) and SHA-256 hash-chained JSONL `AuditLogger` (`--audit-log`) with `verify_chain()`.
- **`validate_adapter_spec()`** checking target path allowlists, parameter types, step ordering, tool names, and undeclared `{placeholder}` references.
- **Expanded step tools:** `browser_click`, `browser_select`, `browser_wait` mapped across both OpenCLI and Browser-MCP plans; removed all `<form>` pipe-joined fill templates.
- **Next.js / TypeScript parity & CI job:** Full redactor/validator parity in `src/lib/safety.ts`, interactive Dry-Run vs Execute mode toggle & category filter state reset in `src/app/page.tsx`, and Node 22 `typecheck` + `build` job in `.github/workflows/ci.yml`.

### Fixed
- `PIIRedactor` now redacts hyphen/space-formatted Indonesian phone numbers and grouped 16-digit NIK/NPWPs while avoiding false-positive redaction of Unix millisecond timestamps (`1500000000000–1999999999999`).

## [1.0.0] - 2026-12-27 (`update`)

### Stable Release
- Promoted to stable `v1.0.0` release.

## [0.1.1] - 2026-12-19 (`update`)

### Added
- GitHub Actions CI workflow (`.github/workflows/ci.yml`) running `unittest` on Python 3.11 and 3.13.
- CI status, update (`2026-12-19`), and MIT license badges in `README.md`.

## [0.1.0] - Rabu, 9 Desember 2026 (19.38 WIB)

### Added
- Initial MVP implementation for **Indonesian Site Adapters untuk OpenCLI / Browser-MCP**.
