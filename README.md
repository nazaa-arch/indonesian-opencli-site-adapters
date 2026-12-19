# Indonesian OpenCLI & Browser-MCP Site Adapters

[![CI](https://github.com/nazaa-arch/indonesian-opencli-site-adapters/actions/workflows/ci.yml/badge.svg)](https://github.com/nazaa-arch/indonesian-opencli-site-adapters/actions/workflows/ci.yml) ![Update](https://img.shields.io/badge/label-update%20%7C%202026--12--19-2ea44f) ![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)

A collection of **safe, policy-gated OpenCLI and Browser-MCP site adapters** for automating Indonesian business portals and local dashboards — inspired by [`jackwener/OpenCLI`](https://github.com/trending) and designed with strict human-in-the-loop checkpoints, Indonesian PII redaction, domain allowlisting, and rate limiting.

---

## Purpose

Indonesian businesses routinely interact with fragmented web portals for tax, payroll/social security, licensing, procurement, e-commerce operations, and accounting. Automating these portals blindly with raw browser scripts creates serious risks: accidental tax/financial submissions, leaked NIK/NPWP numbers in logs, or attempts to bypass OTP/CAPTCHA/e-Sign gates.

`indonesian-opencli-site-adapters` solves this by providing:
- **Declarative, read-first site adapters** for core Indonesian business portals and local ERP dashboards.
- **Explicit risk classification** (`read_only`, `draft_write`, `sensitive_mutation`, `blocked_human_only`).
- **Automatic Indonesian PII & credential redaction** (`NIK`, `NPWP`, `NIB`, `Kode Billing`, `+62/08` phone numbers, emails, `Bearer` tokens, and `Cookie` headers).
- **Dual-runtime output** supporting both **OpenCLI** command plans/manifests and **Browser-MCP** tool-call sequences, plus a **TypeScript / Next.js** interactive catalog & planner UI.

---

## Key Features

- **8 Built-In Indonesian Portal Adapters (+ Custom JSON Loader):**
  - `djp-coretax` — DJP Coretax / Pajak Online (e-Billing inquiry, SPT status, e-Billing draft staging; e-Sign submission explicitly `blocked_human_only`)
  - `bpjs-sipp` — BPJS Ketenagakerjaan SIPP Online (monthly iuran summary, NIK eligibility check, TK mutation draft)
  - `oss-rba` — OSS RBA Licensing Portal (`oss.go.id` NIB lookup & 5-digit KBLI risk tier inspection)
  - `lpse-spse` — LPSE / SPSE LKPP E-Procurement (public tender search & schedule inspection)
  - `bi-kurs` — Bank Indonesia Kurs Transaksi (official `kurs jual` / `kurs beli` lookup)
  - `shopee-seller-id` — Shopee Seller Centre Indonesia (pending orders SLA & settlement summary)
  - `tokopedia-seller` — Tokopedia Seller Dashboard (store KPIs & order queue)
  - `accurate-online` — Accurate Online & Local Finance Dashboard (trial balance & confirmation-gated journal voucher staging)
  - Plus sample declarative JSON adapter in [`adapters/local-koperasi-dashboard.json`](adapters/local-koperasi-dashboard.json)
- **Zero-Dependency Python Standard Library Core:** Runs out of the box on Python 3.10+ with zero `pip install` requirements.
- **Indonesian Format Validators:** Validates 15/16-digit NPWP, 16-digit NIK, 13-digit NIB, 5-digit KBLI, 15-digit Kode Billing, `YYYY-MM` reporting periods, `YYYY-MM-DD` dates, and positive IDR amounts.
- **Safety Policy Engine:** Enforces HTTPS (allowing HTTP strictly for `localhost` / `127.0.0.1` dashboards), domain allowlists (`*.pajak.go.id`, `*.bpjsketenagakerjaan.go.id`, etc.), per-adapter sliding-window RPM rate limits, `--confirm` gates, and `PAUSE_FOR_HUMAN` checkpoints for login/OTP/CAPTCHA.
- **Offline Dry-Run Simulator & Redacted Audit Trail:** Test workflows deterministically without hitting live government or marketplace portals.
- **TypeScript / Next.js Starter UI:** Mirrors the core types, validators, PII redactor, and plan compiler in `src/lib/` and renders an accessible catalog & safe plan preview dashboard in `src/app/page.tsx`.

---

## Architecture

```
indonesian-opencli-site-adapters/
├── indonesian_opencli_adapters/   # Zero-dependency Python stdlib core
│   ├── models.py                  # AdapterSpec, ActionSpec, RiskLevel, ExecutionPlan, PolicyDecision
│   ├── validators.py              # NPWP, NIK, NIB, KBLI, Kode Billing, IDR, URL allowlist validators
│   ├── redactor.py                # Indonesian PII & auth token/cookie redactor
│   ├── policy.py                  # Sliding-window rate limiter & safety policy gatekeeper
│   ├── registry.py                # Built-in Indonesian portal catalog & JSON adapter loader
│   ├── planner.py                 # Compiles safe OpenCLI & Browser-MCP execution plans
│   ├── exporter.py                # Exports OpenCLI manifests & MCP tool JSON Schemas
│   ├── simulator.py               # Offline dry-run simulator & redacted AuditEntry logger
│   └── cli.py                     # CLI entrypoint (`python -m indonesian_opencli_adapters`)
├── adapters/                      # Custom declarative JSON adapter specs
│   └── local-koperasi-dashboard.json
├── src/                           # TypeScript / Next.js starter dashboard UI
│   ├── lib/
│   │   ├── types.ts
│   │   ├── adapters.ts
│   │   └── safety.ts
│   └── app/
│       ├── globals.css
│       ├── layout.tsx
│       └── page.tsx
└── tests/                         # Python unittest suite
```

---

## Installation

### Python CLI & Library (Zero External Dependencies)

Requires Python 3.10+. Clone the repository and run directly:

```bash
python -m indonesian_opencli_adapters --help
```

Optional editable install to expose the `id-opencli` console script:

```bash
pip install -e .
```

### TypeScript / Next.js Dashboard UI (Optional)

```bash
npm install
npm run dev
```

---

## Usage Examples

### 1. List and Inspect Registered Adapters

```bash
python -m indonesian_opencli_adapters list
python -m indonesian_opencli_adapters list --category tax --json
python -m indonesian_opencli_adapters inspect djp-coretax
```

### 2. Validate All Adapter Policies

```bash
python -m indonesian_opencli_adapters validate
```

### 3. Compile a Safe Browser-MCP or OpenCLI Execution Plan

```bash
# Read-only DJP e-Billing inquiry with automatic NPWP & Kode Billing redaction
python -m indonesian_opencli_adapters plan djp-coretax check_ebilling_status \
  --param npwp=01.234.567.8-901.000 \
  --param billing_code=021948571234567 \
  --target browser-mcp
```

Attempted final SPT submission (`blocked_human_only`) is automatically denied with exit code `2`:

```bash
python -m indonesian_opencli_adapters plan djp-coretax submit_spt_esign \
  --param npwp=0123456789012345 --execute --confirm
```

### 4. Run an Offline Dry-Run Simulation

```bash
python -m indonesian_opencli_adapters simulate bpjs-sipp check_tk_eligibility \
  --param nik=3174011508950002 \
  --target browser-mcp
```

### 5. Load a Custom Local Dashboard JSON Adapter

```bash
python -m indonesian_opencli_adapters \
  --adapter-file adapters/local-koperasi-dashboard.json \
  simulate local-koperasi-dashboard fetch_daily_cashbook \
  --param date=2026-12-16
```

### 6. Export OpenCLI Manifest or Browser-MCP Tool Schema

```bash
python -m indonesian_opencli_adapters export bpjs-sipp --format opencli
python -m indonesian_opencli_adapters export bpjs-sipp --format mcp
```

### 7. Redact Indonesian PII from Logs

```bash
python -m indonesian_opencli_adapters redact "NIK 3174011508950002 HP +6281234567890 Bearer tok_abc12345"
```

---

## Running Tests

```bash
python -m unittest discover -s tests -v
```

---

## License

MIT License — Copyright (c) 2026 Muhammad Naza Firmansyah. See [LICENSE](LICENSE).
