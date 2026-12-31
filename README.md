# Indonesian OpenCLI & Browser-MCP Site Adapters (`v2.0.0`)

[![CI](https://github.com/nazaa-arch/indonesian-opencli-site-adapters/actions/workflows/ci.yml/badge.svg)](https://github.com/nazaa-arch/indonesian-opencli-site-adapters/actions/workflows/ci.yml) ![Version](https://img.shields.io/badge/version-2.0.0-2ea44f) ![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)

A collection of **safe, policy-gated OpenCLI and Browser-MCP site adapters**, a **zero-dependency stdio MCP server**, and **live read-only public portal fetchers** for Indonesian business portals and local dashboards — built with zero-PII plan bindings, strict Indonesian identifier validation, persistent SQLite rate limiting, and SHA-256 hash-chained audit logging.

---

## What Changed in `v2.0.0`

- **Zero-PII-leakage execution plans:** Sensitive parameters (`npwp`, `nik`, `nib`, `billing_code`) are never rendered raw into `ExecutionPlan.commands` (Python or TypeScript); commands emit `${SENSITIVE:<param_name>}` runtime bindings with `"sensitive_binding": true`.
- **Single source of truth catalog:** Both Python and Next.js/TypeScript now load all **8 adapters & 14 actions** directly from [`indonesian_opencli_adapters/catalog.json`](indonesian_opencli_adapters/catalog.json), validated against [`schemas/site-adapter-v1.json`](schemas/site-adapter-v1.json).
- **Real stdio MCP server (`id-opencli mcp-serve`):** JSON-RPC 2.0 server exposing `tools/list` and `tools/call` across all registered adapters plus `id_opencli__redact_pii`.
- **Live public read-only portal fetchers (`id-opencli fetch`):** Zero-dependency HTML parsers for Bank Indonesia Kurs Transaksi (`bi-kurs`) and LPSE/SPSE public tenders (`lpse-spse`), strictly blocking authenticated or mutating adapters.
- **Persistent SQLite rate limiter & tamper-evident JSONL audit log:** Cross-process `--rate-limit-db` and SHA-256 hash-chained `--audit-log` (`AuditLogger.verify_chain()`).
- **Hardened validators & PII redactor (full Python ↔ TypeScript parity):** Rejects negative/decimal/corrupt IDR amounts, invalid calendar dates (`2026-02-31`), repeated-digit or invalid-DOB NIKs; redacts formatted phone numbers (`+62 812-3456-7890`), grouped 16-digit NIK/NPWPs, cookies/tokens/emails while avoiding false-positive redaction of Unix millisecond timestamps.
- **Expanded step tools & realistic per-field form staging:** Supports `browser_navigate`, `browser_checkpoint`, `browser_fill`, `browser_click`, `browser_select`, `browser_wait`, and `browser_extract`. No `<form>` pipe-joined fill templates remain.
- **CI covers both Python (3.11–3.13) & Next.js/TypeScript (`npm run typecheck` + `npm run build`).**

---

## Built-In Adapter Catalog (8 Portals, 14 Actions)

| Adapter ID | Portal | Auth Mode | Actions |
| --- | --- | --- | --- |
| `djp-coretax` | DJP Coretax / Pajak Online | `manual_login_handoff` | `check_ebilling_status`, `list_spt_status`, `prepare_ebilling_draft`, `submit_spt_esign` (`blocked_human_only`) |
| `bpjs-sipp` | BPJS Ketenagakerjaan SIPP Online | `manual_login_handoff` | `fetch_iuran_summary`, `check_tk_eligibility`, `prepare_mutasi_draft` |
| `oss-rba` | OSS RBA (`oss.go.id`) | `manual_login_handoff` | `lookup_nib_summary`, `check_kbli_requirements` |
| `lpse-spse` | LPSE / SPSE LKPP | `public_portal` (live fetch) | `search_tenders`, `inspect_tender_jadwal` |
| `bi-kurs` | Bank Indonesia Kurs Transaksi | `public_portal` (live fetch) | `get_exchange_rate` |
| `shopee-seller-id` | Shopee Seller Centre ID | `session_cookie` | `list_pending_orders`, `export_settlement_report` |
| `tokopedia-seller` | Tokopedia Seller Dashboard | `session_cookie` | `list_store_metrics` |
| `accurate-online` | Accurate Online / Local ERP | `oauth_pkce` | `fetch_trial_balance`, `stage_journal_voucher` |

Plus custom declarative JSON adapter example in [`adapters/local-koperasi-dashboard.json`](adapters/local-koperasi-dashboard.json).

> **Note on authenticated portals:** DOM selectors for login-gated portals (`djp-coretax`, `bpjs-sipp`, `oss-rba`, `shopee-seller-id`, `tokopedia-seller`, `accurate-online`) are starter templates and may require updates when upstream portals change their UI.

---

## Installation

### Python CLI & MCP Server (Zero External Dependencies)

```bash
pip install -e .
id-opencli --help
```

### TypeScript / Next.js Dashboard UI

```bash
npm install
npm run typecheck
npm run dev
```

---

## Usage Examples

### 1. Validate All Adapters (Internal Schema, Allowlists, Placeholders & Tool Names)

```bash
id-opencli validate --json
```

### 2. Compile a Zero-PII Plan (OpenCLI or Browser-MCP)

```bash
id-opencli plan djp-coretax check_ebilling_status \
  --param npwp=01.234.567.8-901.000 \
  --param billing_code=021948571234567 \
  --target browser-mcp
```

All sensitive values appear masked in `redacted_params` and bound as `${SENSITIVE:billing_code}` inside `commands`.

### 3. Persistent Rate Limiting & Tamper-Evident Audit Logging

```bash
id-opencli --rate-limit-db state/rate_limits.db --audit-log state/audit.jsonl \
  simulate bpjs-sipp check_tk_eligibility --param nik=3174011508950002 --target browser-mcp
```

### 4. Live Read-Only Fetch on Public Portals

```bash
id-opencli fetch bi-kurs get_exchange_rate --param currency=USD --param date=2026-12-16
id-opencli fetch lpse-spse search_tenders --param keyword=aplikasi
```

### 5. Run the Stdio MCP Server

```bash
# Safe dry-run planning + PII redaction only
id-opencli mcp-serve

# Also allow live=true calls on public read-only portals (bi-kurs, lpse-spse)
id-opencli mcp-serve --live-public
```

### 6. Export Manifest or MCP Tool Schemas

```bash
id-opencli export bpjs-sipp --format opencli
id-opencli export bpjs-sipp --format mcp
```

### 7. Redact Indonesian PII from Free Text

```bash
id-opencli redact "NIK 3174 0115 0895 0002 HP +62 812-3456-7890 Bearer tok_abc12345"
```

---

## Testing & Verification

```bash
python -m unittest discover -s tests -v
npm run typecheck && npm run build
```

---

## License

MIT License — Copyright (c) 2026 Muhammad Naza Firmansyah. See [LICENSE](LICENSE).
