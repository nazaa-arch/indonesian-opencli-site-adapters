"""Offline dry-run simulator with Indonesian portal fixtures and redacted audit log."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .models import AdapterSpec, AuditEntry, ExecutionPlan
from .planner import ExecutionPlanner
from .redactor import PIIRedactor
from .storage import AuditLogger


class AdapterSimulator:
    """Simulates adapter plans offline using deterministic fixtures and PII redaction."""

    def __init__(
        self,
        planner: ExecutionPlanner | None = None,
        redactor: PIIRedactor | None = None,
        audit_logger: AuditLogger | None = None,
    ) -> None:
        self.planner = planner or ExecutionPlanner()
        self.redactor = redactor or PIIRedactor()
        self.audit_logger = audit_logger
        self.audit_log: list[AuditEntry] = []

    def _build_fixture_output(
        self, adapter_id: str, action_name: str, params: dict[str, str]
    ) -> dict[str, Any]:
        if adapter_id == "djp-coretax" and action_name == "check_ebilling_status":
            return {
                "billing_code": params.get("billing_code", ""),
                "status": "SUDAH_DIBAYAR",
                "ntpn": "A98172B654C32109",
                "amount_idr": 2500000,
                "expired_at": "2026-12-31T23:59:59+07:00",
            }
        if adapter_id == "djp-coretax" and action_name == "list_spt_status":
            return {
                "period": params.get("period", "2026-11"),
                "spt_type": "SPT Masa PPh 21/26",
                "filing_status": "Nihil - Dilaporkan",
                "bpe_number": "2100049182736451",
            }
        if adapter_id == "bpjs-sipp" and action_name == "fetch_iuran_summary":
            return {
                "npp": params.get("npp", "18004521"),
                "period": params.get("period", "2026-11"),
                "active_workers": 42,
                "total_iuran_idr": 38450000,
                "paid": True,
            }
        if adapter_id == "bpjs-sipp" and action_name == "check_tk_eligibility":
            return {
                "nik": params.get("nik", ""),
                "membership_status": "AKTIF",
                "programs": ["JKK", "JKM", "JHT", "JP"],
            }
        if adapter_id == "oss-rba" and action_name == "check_kbli_requirements":
            return {
                "kbli": params.get("kbli", "62019"),
                "title": "Aktivitas Pemrograman Komputer Lainnya",
                "risk_tier": "Rendah",
                "required_permits": ["NIB"],
            }
        if adapter_id == "lpse-spse" and action_name == "search_tenders":
            return {
                "tenders": [
                    {
                        "tender_id": "4821903",
                        "title": f"Belanja Jasa {params.get('keyword', 'Aplikasi')}",
                        "agency": "Kementerian Komunikasi dan Digital",
                        "hps_idr": 450000000,
                        "stage": "Pengumuman Pascakualifikasi",
                    }
                ]
            }
        if adapter_id == "bi-kurs" and action_name == "get_exchange_rate":
            return {
                "currency": params.get("currency", "USD"),
                "date": params.get("date", "2026-12-16"),
                "kurs_beli_idr": 15920.00,
                "kurs_jual_idr": 16080.00,
                "kurs_tengah_idr": 16000.00,
            }
        if adapter_id == "shopee-seller-id" and action_name == "list_pending_orders":
            return {
                "shop_id": params.get("shop_id", "id-store-9912"),
                "pending_count": 14,
                "urgent_sla_count": 3,
                "orders": [
                    {"order_sn": "261216ABCD1234", "sku_count": 2, "ship_by": "2026-12-17T17:00+07:00"}
                ],
            }
        if adapter_id == "accurate-online" and action_name == "fetch_trial_balance":
            return {
                "period": params.get("period", "2026-11"),
                "total_debit_idr": 1245000000,
                "total_credit_idr": 1245000000,
                "balanced": True,
            }
        return {"simulated": True, "adapter_id": adapter_id, "action": action_name, **params}

    def simulate(
        self,
        adapter: AdapterSpec,
        action_name: str,
        raw_params: dict[str, str],
        *,
        target: str = "opencli",
        confirm: bool = False,
        dry_run: bool = True,
    ) -> tuple[ExecutionPlan, dict[str, Any], AuditEntry]:
        """Compile a plan, execute offline fixture if allowed, and record a redacted audit entry."""
        plan = self.planner.build_plan(
            adapter,
            action_name,
            raw_params,
            target=target,
            confirm=confirm,
            dry_run=dry_run,
        )

        if not plan.policy.allowed:
            raw_output: dict[str, Any] = {
                "executed": False,
                "status": plan.policy.status,
                "reasons": list(plan.policy.reasons),
            }
        else:
            raw_output = {
                "executed": True,
                "dry_run": dry_run,
                "data": self._build_fixture_output(
                    adapter.adapter_id, action_name, plan.redacted_params
                ),
            }

        redacted_output = self.redactor.redact_dict(raw_output)
        timestamp = datetime.now(timezone.utc).isoformat()
        summary = self.redactor.redact_text(
            f"{adapter.adapter_id}.{action_name} target={target} status={plan.policy.status}"
        )
        audit = AuditEntry(
            timestamp_utc=timestamp,
            adapter_id=adapter.adapter_id,
            action_name=action_name,
            target=target,
            decision_status=plan.policy.status,
            redacted_summary=summary,
            output_preview=redacted_output,
        )
        self.audit_log.append(audit)
        if self.audit_logger is not None:
            self.audit_logger.append(audit)
        return plan, redacted_output, audit
