"""Built-in catalog and loader for Indonesian OpenCLI / Browser-MCP site adapters."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .models import (
    ActionSpec,
    AdapterCategory,
    AdapterSpec,
    AuthMode,
    ParamSpec,
    RiskLevel,
    StepSpec,
)


def _builtin_adapters() -> tuple[AdapterSpec, ...]:
    return (
        AdapterSpec(
            adapter_id="djp-coretax",
            name="DJP Coretax & Pajak Online",
            portal_name="Direktorat Jenderal Pajak (Coretax / DJP Online)",
            category=AdapterCategory.TAX,
            base_url="https://coretaxdjp.pajak.go.id",
            allowed_domains=("*.pajak.go.id",),
            auth_mode=AuthMode.MANUAL_LOGIN_HANDOFF,
            rate_limit_rpm=12,
            description=(
                "Safe read-only tax status checks and e-Billing draft staging for "
                "Indonesian DJP portals without bypassing OTP, CAPTCHA, or e-Sign."
            ),
            notes=(
                "Human completes NPWP/NIK + password + CAPTCHA login in the browser pane.",
                "Final tax payment and SPT e-Sign submission are intentionally blocked from auto-submit.",
            ),
            actions=(
                ActionSpec(
                    name="check_ebilling_status",
                    summary="Check 15-digit Kode Billing payment status in DJP portal.",
                    target_path="/ebilling/inquiry",
                    risk_level=RiskLevel.READ_ONLY,
                    params=(
                        ParamSpec(
                            name="npwp",
                            param_type="npwp",
                            description="15 or 16-digit taxpayer NPWP/NIK.",
                            sensitive=True,
                            example="0123456789012345",
                        ),
                        ParamSpec(
                            name="billing_code",
                            param_type="billing_code",
                            description="15-digit Kode Billing e-Billing ID.",
                            sensitive=True,
                            example="021948571234567",
                        ),
                    ),
                    steps=(
                        StepSpec(
                            order=1,
                            tool="browser_navigate",
                            description="Open DJP e-Billing inquiry page.",
                            wait_for="[data-testid='billing-inquiry-form']",
                        ),
                        StepSpec(
                            order=2,
                            tool="browser_checkpoint",
                            description="Pause if session is unauthenticated or CAPTCHA is shown.",
                            human_checkpoint=True,
                        ),
                        StepSpec(
                            order=3,
                            tool="browser_fill",
                            description="Fill Kode Billing field.",
                            selector="input[name='kodeBilling']",
                            value_template="{billing_code}",
                        ),
                        StepSpec(
                            order=4,
                            tool="browser_extract",
                            description="Read payment status, NTPN, and expiry timestamp.",
                            selector="[data-testid='billing-result-table']",
                        ),
                    ),
                    output_fields=("billing_code", "status", "ntpn", "amount_idr", "expired_at"),
                ),
                ActionSpec(
                    name="list_spt_status",
                    summary="List SPT Masa/Tahunan filing status for a reporting period.",
                    target_path="/spt/riwayat",
                    risk_level=RiskLevel.READ_ONLY,
                    params=(
                        ParamSpec(
                            name="npwp",
                            param_type="npwp",
                            description="15 or 16-digit taxpayer NPWP.",
                            sensitive=True,
                            example="0123456789012345",
                        ),
                        ParamSpec(
                            name="period",
                            param_type="period",
                            description="Reporting tax period (YYYY-MM).",
                            example="2026-11",
                        ),
                    ),
                    steps=(
                        StepSpec(
                            order=1,
                            tool="browser_navigate",
                            description="Open SPT filing history view.",
                            wait_for="[data-testid='spt-history-table']",
                        ),
                        StepSpec(
                            order=2,
                            tool="browser_fill",
                            description="Filter SPT history by reporting period.",
                            selector="input[name='masaPajak']",
                            value_template="{period}",
                        ),
                        StepSpec(
                            order=3,
                            tool="browser_extract",
                            description="Extract BPE receipt numbers and filing statuses.",
                            selector="[data-testid='spt-history-table'] tbody tr",
                        ),
                    ),
                    output_fields=("period", "spt_type", "filing_status", "bpe_number"),
                ),
                ActionSpec(
                    name="prepare_ebilling_draft",
                    summary="Fill e-Billing draft form for finance review (no payment execution).",
                    target_path="/ebilling/create",
                    risk_level=RiskLevel.DRAFT_WRITE,
                    requires_confirmation=True,
                    human_checkpoint_reason="Review KAP/KJS tax code and nominal IDR before creating Kode Billing.",
                    params=(
                        ParamSpec(
                            name="npwp",
                            param_type="npwp",
                            description="15 or 16-digit taxpayer NPWP.",
                            sensitive=True,
                            example="0123456789012345",
                        ),
                        ParamSpec(
                            name="period",
                            param_type="period",
                            description="Tax period (YYYY-MM).",
                            example="2026-11",
                        ),
                        ParamSpec(
                            name="amount_idr",
                            param_type="idr_amount",
                            description="Tax nominal in Rupiah.",
                            example="2500000",
                        ),
                    ),
                    steps=(
                        StepSpec(
                            order=1,
                            tool="browser_navigate",
                            description="Open e-Billing creation form.",
                            wait_for="form#ebilling-draft",
                        ),
                        StepSpec(
                            order=2,
                            tool="browser_fill",
                            description="Populate Masa Pajak and Jumlah Setor fields.",
                            selector="form#ebilling-draft",
                            value_template="{period}|{amount_idr}",
                        ),
                        StepSpec(
                            order=3,
                            tool="browser_checkpoint",
                            description="Stop for human verification before clicking Create Billing.",
                            human_checkpoint=True,
                        ),
                    ),
                    output_fields=("draft_ready", "period", "amount_idr"),
                ),
                ActionSpec(
                    name="submit_spt_esign",
                    summary="Final SPT submission with e-Sign passphrase (blocked for human execution).",
                    target_path="/spt/submit",
                    risk_level=RiskLevel.BLOCKED_HUMAN_ONLY,
                    requires_confirmation=True,
                    human_checkpoint_reason=(
                        "Final SPT submission requires human e-Sign passphrase, OTP, and CAPTCHA."
                    ),
                    params=(
                        ParamSpec(
                            name="npwp",
                            param_type="npwp",
                            description="Taxpayer NPWP.",
                            sensitive=True,
                            example="0123456789012345",
                        ),
                    ),
                    steps=(),
                    output_fields=(),
                ),
            ),
        ),
        AdapterSpec(
            adapter_id="bpjs-sipp",
            name="BPJS Ketenagakerjaan SIPP Online",
            portal_name="SIPP BPJS Ketenagakerjaan",
            category=AdapterCategory.SOCIAL_SECURITY,
            base_url="https://sipp.bpjsketenagakerjaan.go.id",
            allowed_domains=("*.bpjsketenagakerjaan.go.id",),
            auth_mode=AuthMode.MANUAL_LOGIN_HANDOFF,
            rate_limit_rpm=10,
            description=(
                "Safe HR compliance adapter for checking monthly BPJS TK iuran summaries, "
                "verifying participant NIK status, and staging worker mutation drafts."
            ),
            actions=(
                ActionSpec(
                    name="fetch_iuran_summary",
                    summary="Read monthly BPJS Ketenagakerjaan contribution (iuran) summary.",
                    target_path="/iuran/ringkasan",
                    risk_level=RiskLevel.READ_ONLY,
                    params=(
                        ParamSpec(
                            name="npp",
                            param_type="identifier",
                            description="Company NPP registration code.",
                            example="18004521",
                        ),
                        ParamSpec(
                            name="period",
                            param_type="period",
                            description="Payroll contribution period (YYYY-MM).",
                            example="2026-11",
                        ),
                    ),
                    steps=(
                        StepSpec(
                            order=1,
                            tool="browser_navigate",
                            description="Navigate to SIPP monthly iuran summary.",
                            wait_for="#table-iuran-ringkasan",
                        ),
                        StepSpec(
                            order=2,
                            tool="browser_checkpoint",
                            description="Require manual HR login if session expired.",
                            human_checkpoint=True,
                        ),
                        StepSpec(
                            order=3,
                            tool="browser_extract",
                            description="Extract total workers, total iuran IDR, and payment status.",
                            selector="#table-iuran-ringkasan",
                        ),
                    ),
                    output_fields=("npp", "period", "active_workers", "total_iuran_idr", "paid"),
                ),
                ActionSpec(
                    name="check_tk_eligibility",
                    summary="Verify active BPJS TK participant status by 16-digit NIK.",
                    target_path="/tenaga-kerja/cek",
                    risk_level=RiskLevel.READ_ONLY,
                    params=(
                        ParamSpec(
                            name="nik",
                            param_type="nik",
                            description="16-digit employee NIK.",
                            sensitive=True,
                            example="3174011508950002",
                        ),
                    ),
                    steps=(
                        StepSpec(
                            order=1,
                            tool="browser_navigate",
                            description="Open participant verification lookup.",
                            wait_for="input[name='nik']",
                        ),
                        StepSpec(
                            order=2,
                            tool="browser_fill",
                            description="Enter employee NIK into lookup input.",
                            selector="input[name='nik']",
                            value_template="{nik}",
                        ),
                        StepSpec(
                            order=3,
                            tool="browser_extract",
                            description="Extract participant program coverage (JKK, JKM, JHT, JP).",
                            selector=".tk-coverage-card",
                        ),
                    ),
                    output_fields=("nik", "membership_status", "programs"),
                ),
                ActionSpec(
                    name="prepare_mutasi_draft",
                    summary="Stage employee onboarding/mutation draft without finalization.",
                    target_path="/mutasi/tambah-tk",
                    risk_level=RiskLevel.DRAFT_WRITE,
                    requires_confirmation=True,
                    human_checkpoint_reason="HR officer must verify salary & start date before final upload.",
                    params=(
                        ParamSpec(
                            name="nik",
                            param_type="nik",
                            description="16-digit employee NIK.",
                            sensitive=True,
                            example="3174011508950002",
                        ),
                        ParamSpec(
                            name="salary_idr",
                            param_type="idr_amount",
                            description="Monthly reported wage in IDR.",
                            example="7500000",
                        ),
                    ),
                    steps=(
                        StepSpec(
                            order=1,
                            tool="browser_navigate",
                            description="Open TK mutation draft form.",
                            wait_for="form#mutasi-tk",
                        ),
                        StepSpec(
                            order=2,
                            tool="browser_fill",
                            description="Fill NIK and reported salary draft values.",
                            selector="form#mutasi-tk",
                            value_template="{nik}|{salary_idr}",
                        ),
                        StepSpec(
                            order=3,
                            tool="browser_checkpoint",
                            description="Pause for HR review before pressing Finalize.",
                            human_checkpoint=True,
                        ),
                    ),
                    output_fields=("draft_staged", "nik", "salary_idr"),
                ),
            ),
        ),
        AdapterSpec(
            adapter_id="oss-rba",
            name="OSS RBA Licensing Portal",
            portal_name="Online Single Submission Risk-Based Approach (oss.go.id)",
            category=AdapterCategory.LICENSING,
            base_url="https://oss.go.id",
            allowed_domains=("*.oss.go.id",),
            auth_mode=AuthMode.MANUAL_LOGIN_HANDOFF,
            rate_limit_rpm=10,
            description=(
                "Read-only licensing status lookup for 13-digit NIB and 5-digit KBLI "
                "risk classifications on Indonesia's OSS RBA portal."
            ),
            actions=(
                ActionSpec(
                    name="lookup_nib_summary",
                    summary="Inspect NIB registration status and associated KBLI list.",
                    target_path="/dashboard/nib",
                    risk_level=RiskLevel.READ_ONLY,
                    params=(
                        ParamSpec(
                            name="nib",
                            param_type="nib",
                            description="13-digit Nomor Induk Berusaha.",
                            sensitive=True,
                            example="1234567890123",
                        ),
                    ),
                    steps=(
                        StepSpec(
                            order=1,
                            tool="browser_navigate",
                            description="Navigate to OSS RBA NIB dashboard.",
                            wait_for="[data-testid='nib-summary']",
                        ),
                        StepSpec(
                            order=2,
                            tool="browser_checkpoint",
                            description="Handoff to human if OSS login/CAPTCHA is required.",
                            human_checkpoint=True,
                        ),
                        StepSpec(
                            order=3,
                            tool="browser_extract",
                            description="Read NIB status, risk tier, and KBLI entries.",
                            selector="[data-testid='nib-summary']",
                        ),
                    ),
                    output_fields=("nib", "company_status", "risk_level", "kbli_codes"),
                ),
                ActionSpec(
                    name="check_kbli_requirements",
                    summary="Read public KBLI 2020 risk tier and permit prerequisites.",
                    target_path="/informasi/kbli",
                    risk_level=RiskLevel.READ_ONLY,
                    params=(
                        ParamSpec(
                            name="kbli",
                            param_type="kbli",
                            description="5-digit KBLI code.",
                            example="62019",
                        ),
                    ),
                    steps=(
                        StepSpec(
                            order=1,
                            tool="browser_navigate",
                            description="Open OSS KBLI reference explorer.",
                            wait_for="input[name='kbliSearch']",
                        ),
                        StepSpec(
                            order=2,
                            tool="browser_fill",
                            description="Filter by 5-digit KBLI code.",
                            selector="input[name='kbliSearch']",
                            value_template="{kbli}",
                        ),
                        StepSpec(
                            order=3,
                            tool="browser_extract",
                            description="Extract risk level (Rendah/Menengah/Tinggi) and required permits.",
                            selector=".kbli-detail-panel",
                        ),
                    ),
                    output_fields=("kbli", "title", "risk_tier", "required_permits"),
                ),
            ),
        ),
        AdapterSpec(
            adapter_id="lpse-spse",
            name="LPSE / SPSE E-Procurement",
            portal_name="Sistem Pengadaan Secara Elektronik (LKPP)",
            category=AdapterCategory.PROCUREMENT,
            base_url="https://lpse.lkpp.go.id",
            allowed_domains=("*.lkpp.go.id", "*.lpse.go.id"),
            auth_mode=AuthMode.PUBLIC_PORTAL,
            rate_limit_rpm=20,
            description=(
                "Public procurement monitor for searching open government tenders and "
                "inspecting SPSE tender schedules and HPS ceilings."
            ),
            actions=(
                ActionSpec(
                    name="search_tenders",
                    summary="Search public LPSE tenders by keyword.",
                    target_path="/eproc4/lelang",
                    risk_level=RiskLevel.READ_ONLY,
                    params=(
                        ParamSpec(
                            name="keyword",
                            param_type="text",
                            description="Procurement search keyword.",
                            example="pengembangan aplikasi",
                        ),
                    ),
                    steps=(
                        StepSpec(
                            order=1,
                            tool="browser_navigate",
                            description="Open SPSE public tender listing.",
                            wait_for="table#tbllelang",
                        ),
                        StepSpec(
                            order=2,
                            tool="browser_fill",
                            description="Enter search keyword into DataTables filter.",
                            selector="input[type='search']",
                            value_template="{keyword}",
                        ),
                        StepSpec(
                            order=3,
                            tool="browser_extract",
                            description="Extract tender IDs, agency names, HPS, and stage.",
                            selector="table#tbllelang tbody tr",
                        ),
                    ),
                    output_fields=("tender_id", "title", "agency", "hps_idr", "stage"),
                ),
                ActionSpec(
                    name="inspect_tender_jadwal",
                    summary="Inspect schedule milestones for a specific tender ID.",
                    target_path="/eproc4/evaluasi/jadwal",
                    risk_level=RiskLevel.READ_ONLY,
                    params=(
                        ParamSpec(
                            name="tender_id",
                            param_type="identifier",
                            description="SPSE numeric or alphanumeric tender ID.",
                            example="4821903",
                        ),
                    ),
                    steps=(
                        StepSpec(
                            order=1,
                            tool="browser_navigate",
                            description="Navigate to tender schedule page.",
                            wait_for="table.jadwal-lelang",
                        ),
                        StepSpec(
                            order=2,
                            tool="browser_extract",
                            description="Read announcement, aanwijzing, and bid deadline timestamps.",
                            selector="table.jadwal-lelang tbody tr",
                        ),
                    ),
                    output_fields=("tender_id", "milestones"),
                ),
            ),
        ),
        AdapterSpec(
            adapter_id="bi-kurs",
            name="Bank Indonesia Kurs Transaksi",
            portal_name="Bank Indonesia (bi.go.id)",
            category=AdapterCategory.BANKING,
            base_url="https://www.bi.go.id",
            allowed_domains=("*.bi.go.id",),
            auth_mode=AuthMode.PUBLIC_PORTAL,
            rate_limit_rpm=30,
            description=(
                "Read-only adapter for official Bank Indonesia Kurs Transaksi (kurs jual/kurs beli) "
                "used in Indonesian tax invoicing and accounting reconciliation."
            ),
            actions=(
                ActionSpec(
                    name="get_exchange_rate",
                    summary="Retrieve Bank Indonesia kurs jual and kurs beli for a currency and date.",
                    target_path="/id/statistik/informasi-kurs/transaksi-bi/default.aspx",
                    risk_level=RiskLevel.READ_ONLY,
                    params=(
                        ParamSpec(
                            name="currency",
                            param_type="currency",
                            description="3-letter ISO currency code (e.g., USD, SGD, JPY).",
                            example="USD",
                        ),
                        ParamSpec(
                            name="date",
                            param_type="date",
                            description="Reference date in YYYY-MM-DD format.",
                            example="2026-12-16",
                        ),
                    ),
                    steps=(
                        StepSpec(
                            order=1,
                            tool="browser_navigate",
                            description="Open BI Kurs Transaksi reference table.",
                            wait_for="table.kurs-transaksi",
                        ),
                        StepSpec(
                            order=2,
                            tool="browser_extract",
                            description="Extract kurs jual, kurs beli, and kurs tengah IDR values.",
                            selector="table.kurs-transaksi tbody tr",
                        ),
                    ),
                    output_fields=("currency", "date", "kurs_beli_idr", "kurs_jual_idr", "kurs_tengah_idr"),
                ),
            ),
        ),
        AdapterSpec(
            adapter_id="shopee-seller-id",
            name="Shopee Seller Centre Indonesia",
            portal_name="Shopee Seller Centre (seller.shopee.co.id)",
            category=AdapterCategory.ECOMMERCE,
            base_url="https://seller.shopee.co.id",
            allowed_domains=("seller.shopee.co.id", "*.shopee.co.id"),
            auth_mode=AuthMode.SESSION_COOKIE,
            rate_limit_rpm=15,
            description=(
                "Read-only operations adapter for Indonesian Shopee stores: check pending "
                "shipment SLAs and export monthly payout reconciliation summaries."
            ),
            actions=(
                ActionSpec(
                    name="list_pending_orders",
                    summary="Read unshipped orders and shipment cutoff deadlines.",
                    target_path="/portal/sale/order?type=toship",
                    risk_level=RiskLevel.READ_ONLY,
                    params=(
                        ParamSpec(
                            name="shop_id",
                            param_type="identifier",
                            description="Shopee store identifier.",
                            example="id-store-9912",
                        ),
                    ),
                    steps=(
                        StepSpec(
                            order=1,
                            tool="browser_navigate",
                            description="Open Shopee 'Perlu Dikirim' orders tab.",
                            wait_for="[data-testid='order-list']",
                        ),
                        StepSpec(
                            order=2,
                            tool="browser_checkpoint",
                            description="Pause if seller OTP/QR login is requested.",
                            human_checkpoint=True,
                        ),
                        StepSpec(
                            order=3,
                            tool="browser_extract",
                            description="Extract order SN, SKU count, and ship-by SLA.",
                            selector="[data-testid='order-list'] .order-item",
                        ),
                    ),
                    output_fields=("shop_id", "pending_count", "urgent_sla_count", "orders"),
                ),
                ActionSpec(
                    name="export_settlement_report",
                    summary="Read monthly Penghasilan Saya settlement summary.",
                    target_path="/portal/finance/income/overview",
                    risk_level=RiskLevel.READ_ONLY,
                    params=(
                        ParamSpec(
                            name="period",
                            param_type="period",
                            description="Settlement month (YYYY-MM).",
                            example="2026-11",
                        ),
                    ),
                    steps=(
                        StepSpec(
                            order=1,
                            tool="browser_navigate",
                            description="Open Penghasilan Saya overview.",
                            wait_for=".income-summary-card",
                        ),
                        StepSpec(
                            order=2,
                            tool="browser_extract",
                            description="Read released payout total and admin fee deductions.",
                            selector=".income-summary-card",
                        ),
                    ),
                    output_fields=("period", "gross_sales_idr", "admin_fees_idr", "net_payout_idr"),
                ),
            ),
        ),
        AdapterSpec(
            adapter_id="tokopedia-seller",
            name="Tokopedia Seller Dashboard",
            portal_name="Tokopedia Seller (seller.tokopedia.com)",
            category=AdapterCategory.ECOMMERCE,
            base_url="https://seller.tokopedia.com",
            allowed_domains=("seller.tokopedia.com", "*.tokopedia.com"),
            auth_mode=AuthMode.SESSION_COOKIE,
            rate_limit_rpm=15,
            description=(
                "Read-only Tokopedia Seller dashboard adapter for monitoring store health score, "
                "new order queue, and chat response SLA."
            ),
            actions=(
                ActionSpec(
                    name="list_store_metrics",
                    summary="Extract Tokopedia Seller operational metrics and pending orders.",
                    target_path="/home",
                    risk_level=RiskLevel.READ_ONLY,
                    params=(
                        ParamSpec(
                            name="shop_slug",
                            param_type="identifier",
                            description="Tokopedia shop slug or ID.",
                            example="toko-nusantara-jaya",
                        ),
                    ),
                    steps=(
                        StepSpec(
                            order=1,
                            tool="browser_navigate",
                            description="Open Tokopedia Seller home dashboard.",
                            wait_for="[data-testid='seller-kpi-grid']",
                        ),
                        StepSpec(
                            order=2,
                            tool="browser_extract",
                            description="Extract new orders, shop score, and chat SLA percentage.",
                            selector="[data-testid='seller-kpi-grid']",
                        ),
                    ),
                    output_fields=("shop_slug", "new_orders", "shop_score", "chat_sla_pct"),
                ),
            ),
        ),
        AdapterSpec(
            adapter_id="accurate-online",
            name="Accurate Online & Local Finance Dashboard",
            portal_name="Accurate Online / Local ERP Proxy",
            category=AdapterCategory.ACCOUNTING,
            base_url="https://account.accurate.id",
            allowed_domains=("*.accurate.id", "localhost", "127.0.0.1"),
            auth_mode=AuthMode.OAUTH_PKCE,
            rate_limit_rpm=20,
            description=(
                "Accounting portal adapter supporting both Accurate Online and local finance "
                "dashboards (localhost) with strict confirmation gating on journal mutations."
            ),
            actions=(
                ActionSpec(
                    name="fetch_trial_balance",
                    summary="Read Neraca Saldo (trial balance) summary for a period.",
                    target_path="/reports/trial-balance",
                    risk_level=RiskLevel.READ_ONLY,
                    params=(
                        ParamSpec(
                            name="period",
                            param_type="period",
                            description="Accounting period (YYYY-MM).",
                            example="2026-11",
                        ),
                    ),
                    steps=(
                        StepSpec(
                            order=1,
                            tool="browser_navigate",
                            description="Open Neraca Saldo report view.",
                            wait_for="table#trial-balance",
                        ),
                        StepSpec(
                            order=2,
                            tool="browser_extract",
                            description="Extract debit/credit totals and balance status.",
                            selector="table#trial-balance",
                        ),
                    ),
                    output_fields=("period", "total_debit_idr", "total_credit_idr", "balanced"),
                ),
                ActionSpec(
                    name="stage_journal_voucher",
                    summary="Stage a journal voucher entry (requires explicit --confirm).",
                    target_path="/gl/journal-voucher/new",
                    risk_level=RiskLevel.SENSITIVE_MUTATION,
                    requires_confirmation=True,
                    human_checkpoint_reason="Finance controller must approve voucher posting.",
                    params=(
                        ParamSpec(
                            name="date",
                            param_type="date",
                            description="Posting date (YYYY-MM-DD).",
                            example="2026-12-16",
                        ),
                        ParamSpec(
                            name="amount_idr",
                            param_type="idr_amount",
                            description="Voucher amount in IDR.",
                            example="1500000",
                        ),
                        ParamSpec(
                            name="memo",
                            param_type="text",
                            description="Journal memo description.",
                            example="Akrual biaya BPJS Desember",
                        ),
                    ),
                    steps=(
                        StepSpec(
                            order=1,
                            tool="browser_navigate",
                            description="Open Journal Voucher creation page.",
                            wait_for="form#journal-voucher",
                        ),
                        StepSpec(
                            order=2,
                            tool="browser_fill",
                            description="Populate voucher date, amount, and memo.",
                            selector="form#journal-voucher",
                            value_template="{date}|{amount_idr}|{memo}",
                        ),
                        StepSpec(
                            order=3,
                            tool="browser_checkpoint",
                            description="Require finance controller approval before Save & Post.",
                            human_checkpoint=True,
                        ),
                    ),
                    output_fields=("voucher_staged", "date", "amount_idr"),
                ),
            ),
        ),
    )


def adapter_from_dict(raw: dict[str, Any]) -> AdapterSpec:
    """Parse an AdapterSpec from a JSON-compatible dictionary."""
    actions: list[ActionSpec] = []
    for raw_action in raw.get("actions", []):
        params = tuple(
            ParamSpec(
                name=p["name"],
                param_type=p["param_type"],
                description=p["description"],
                required=bool(p.get("required", True)),
                default=p.get("default"),
                sensitive=bool(p.get("sensitive", False)),
                example=p.get("example", ""),
            )
            for p in raw_action.get("params", [])
        )
        steps = tuple(
            StepSpec(
                order=int(s["order"]),
                tool=s["tool"],
                description=s["description"],
                selector=s.get("selector", ""),
                value_template=s.get("value_template", ""),
                wait_for=s.get("wait_for", ""),
                human_checkpoint=bool(s.get("human_checkpoint", False)),
            )
            for s in raw_action.get("steps", [])
        )
        actions.append(
            ActionSpec(
                name=raw_action["name"],
                summary=raw_action["summary"],
                target_path=raw_action["target_path"],
                risk_level=RiskLevel(raw_action["risk_level"]),
                requires_confirmation=bool(raw_action.get("requires_confirmation", False)),
                human_checkpoint_reason=raw_action.get("human_checkpoint_reason", ""),
                params=params,
                steps=steps,
                output_fields=tuple(raw_action.get("output_fields", ())),
            )
        )

    return AdapterSpec(
        adapter_id=raw["adapter_id"],
        name=raw["name"],
        portal_name=raw["portal_name"],
        category=AdapterCategory(raw["category"]),
        base_url=raw["base_url"],
        allowed_domains=tuple(raw["allowed_domains"]),
        auth_mode=AuthMode(raw["auth_mode"]),
        rate_limit_rpm=int(raw["rate_limit_rpm"]),
        description=raw["description"],
        actions=tuple(actions),
        notes=tuple(raw.get("notes", ())),
        version=raw.get("version", "1.0.0"),
    )


class AdapterRegistry:
    """In-memory registry of Indonesian OpenCLI/Browser-MCP adapters."""

    def __init__(self, adapters: tuple[AdapterSpec, ...] = ()) -> None:
        self._adapters: dict[str, AdapterSpec] = {a.adapter_id: a for a in adapters}

    def register(self, adapter: AdapterSpec) -> None:
        """Register or replace an adapter specification by adapter_id."""
        self._adapters[adapter.adapter_id] = adapter

    def load_json_file(self, path: str | Path) -> AdapterSpec:
        """Load and register a declarative adapter JSON file."""
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        spec = adapter_from_dict(payload)
        self.register(spec)
        return spec

    def get(self, adapter_id: str) -> AdapterSpec:
        """Return an adapter by ID or raise KeyError if not registered."""
        if adapter_id not in self._adapters:
            raise KeyError(f"Unknown adapter '{adapter_id}'.")
        return self._adapters[adapter_id]

    def list_adapters(
        self,
        category: AdapterCategory | str | None = None,
        risk_level: RiskLevel | str | None = None,
    ) -> list[AdapterSpec]:
        """Return adapters optionally filtered by category and/or action risk level."""
        items = list(self._adapters.values())
        if category is not None:
            cat = AdapterCategory(category)
            items = [a for a in items if a.category == cat]
        if risk_level is not None:
            rl = RiskLevel(risk_level)
            items = [a for a in items if any(act.risk_level == rl for act in a.actions)]
        return sorted(items, key=lambda a: a.adapter_id)


def get_default_registry() -> AdapterRegistry:
    """Return a fresh registry populated with all built-in Indonesian portal adapters."""
    return AdapterRegistry(_builtin_adapters())
