"""Zero-dependency live read-only fetcher for public Indonesian portals (BI Kurs, LPSE)."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from html.parser import HTMLParser
from typing import Any, Callable
from urllib.error import URLError
from urllib.request import Request, urlopen

from .models import AdapterSpec, AuditEntry, AuthMode, RiskLevel
from .planner import ExecutionPlanner
from .policy import SafetyPolicyEngine
from .redactor import PIIRedactor
from .storage import AuditLogger


class _HTMLTableParser(HTMLParser):
    """Minimal HTML table row extractor returning lists of stripped cell texts."""

    def __init__(self) -> None:
        super().__init__()
        self._in_cell = False
        self._current_cell: list[str] = []
        self._current_row: list[str] = []
        self.rows: list[list[str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("td", "th"):
            self._in_cell = True
            self._current_cell = []
        elif tag == "tr":
            self._current_row = []

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._current_cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th") and self._in_cell:
            self._in_cell = False
            text = re.sub(r"\s+", " ", "".join(self._current_cell)).strip()
            self._current_row.append(text)
        elif tag == "tr" and self._current_row:
            self.rows.append(self._current_row)
            self._current_row = []


def _parse_id_decimal(raw: str) -> float | None:
    """Parse Indonesian or international decimal strings ('16.080,50' or '16,080.50')."""
    cleaned = re.sub(r"[^\d.,]", "", raw.strip())
    if not cleaned:
        return None
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            normalized = cleaned.replace(".", "").replace(",", ".")
        else:
            normalized = cleaned.replace(",", "")
    elif "," in cleaned:
        parts = cleaned.split(",")
        if len(parts[-1]) == 2:
            normalized = cleaned.replace(",", ".")
        else:
            normalized = cleaned.replace(",", "")
    else:
        normalized = cleaned
    try:
        return float(normalized)
    except ValueError:
        return None


def parse_bi_kurs_html(html: str, currency: str, date: str) -> dict[str, Any]:
    """Extract kurs jual, kurs beli, and kurs tengah from Bank Indonesia HTML table."""
    parser = _HTMLTableParser()
    parser.feed(html)
    target = currency.upper().strip()

    for row in parser.rows:
        if not row:
            continue
        code_cell = row[0].upper().strip()
        if code_cell == target or code_cell.startswith(target + " "):
            nums = [_parse_id_decimal(cell) for cell in row[1:]]
            valid = [n for n in nums if n is not None and n > 0]
            if len(valid) >= 2:
                # BI table commonly orders: Mata Uang | Nilai | Kurs Jual | Kurs Beli
                if len(valid) >= 3:
                    unit = valid[0] if valid[0] in (1.0, 100.0) else 1.0
                    kurs_jual = round(valid[1] / unit, 2)
                    kurs_beli = round(valid[2] / unit, 2)
                else:
                    kurs_jual = round(valid[0], 2)
                    kurs_beli = round(valid[1], 2)
                kurs_tengah = round((kurs_jual + kurs_beli) / 2.0, 2)
                return {
                    "found": True,
                    "currency": target,
                    "date": date,
                    "kurs_jual_idr": kurs_jual,
                    "kurs_beli_idr": kurs_beli,
                    "kurs_tengah_idr": kurs_tengah,
                }

    return {"found": False, "currency": target, "date": date, "rows_scanned": len(parser.rows)}


def parse_lpse_tenders_html(html: str, keyword: str) -> dict[str, Any]:
    """Extract matching public tender rows from LPSE/SPSE HTML table."""
    parser = _HTMLTableParser()
    parser.feed(html)
    kw = keyword.lower().strip()
    matches: list[dict[str, Any]] = []

    for row in parser.rows:
        if len(row) < 3:
            continue
        joined = " ".join(row).lower()
        if "kode paket" in joined or "nama paket" in joined:
            continue
        if kw and kw not in joined:
            continue
        tender_id = row[0]
        title = row[1]
        agency = row[2] if len(row) > 2 else ""
        hps_raw = row[3] if len(row) > 3 else ""
        stage = row[4] if len(row) > 4 else ""
        hps_val = _parse_id_decimal(hps_raw)
        matches.append(
            {
                "tender_id": tender_id,
                "title": title,
                "agency": agency,
                "hps_idr": int(hps_val) if hps_val is not None else hps_raw,
                "stage": stage,
            }
        )

    return {"keyword": keyword, "count": len(matches), "tenders": matches[:25]}


def _default_http_get(url: str, timeout: int = 15) -> str:
    req = Request(
        url,
        headers={
            "User-Agent": "indonesian-opencli-site-adapters/2.0 (public read-only fetcher)",
            "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
        },
    )
    with urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


class LivePublicPortalFetcher:
    """Fetches and parses public read-only Indonesian portal pages safely.

    Strictly rejects authenticated portals and mutating actions.
    """

    def __init__(
        self,
        policy_engine: SafetyPolicyEngine | None = None,
        planner: ExecutionPlanner | None = None,
        redactor: PIIRedactor | None = None,
        audit_logger: AuditLogger | None = None,
        http_getter: Callable[[str], str] | None = None,
    ) -> None:
        self.policy_engine = policy_engine or SafetyPolicyEngine()
        self.planner = planner or ExecutionPlanner(policy_engine=self.policy_engine)
        self.redactor = redactor or PIIRedactor()
        self.audit_logger = audit_logger
        self.http_getter = http_getter or _default_http_get

    def fetch(
        self,
        adapter: AdapterSpec,
        action_name: str,
        raw_params: dict[str, str],
    ) -> tuple[dict[str, Any], AuditEntry]:
        """Execute a live read-only HTTP fetch for a public portal action."""
        action = adapter.get_action(action_name)
        if action is None:
            raise KeyError(f"Action '{action_name}' not found on adapter '{adapter.adapter_id}'.")
        if adapter.auth_mode != AuthMode.PUBLIC_PORTAL or action.risk_level != RiskLevel.READ_ONLY:
            raise PermissionError(
                f"Live fetch is restricted strictly to PUBLIC_PORTAL + READ_ONLY actions; "
                f"'{adapter.adapter_id}.{action_name}' has auth={adapter.auth_mode.value}, "
                f"risk={action.risk_level.value}."
            )

        plan = self.planner.build_plan(
            adapter,
            action_name,
            raw_params,
            target="opencli",
            confirm=False,
            dry_run=False,
        )
        if not plan.policy.allowed:
            result: dict[str, Any] = {
                "fetched": False,
                "status": plan.policy.status,
                "reasons": list(plan.policy.reasons),
            }
        else:
            try:
                html = self.http_getter(plan.target_url)
                if adapter.adapter_id == "bi-kurs" and action_name == "get_exchange_rate":
                    parsed = parse_bi_kurs_html(
                        html,
                        currency=raw_params.get("currency", ""),
                        date=raw_params.get("date", ""),
                    )
                elif adapter.adapter_id == "lpse-spse" and action_name == "search_tenders":
                    parsed = parse_lpse_tenders_html(html, keyword=raw_params.get("keyword", ""))
                else:
                    parsed = {
                        "url": plan.target_url,
                        "bytes_received": len(html.encode("utf-8")),
                        "note": "No specialized HTML parser registered for this public action.",
                    }
                result = {
                    "fetched": True,
                    "source_url": plan.target_url,
                    "data": self.redactor.redact_dict(parsed),
                }
            except (URLError, TimeoutError, OSError) as exc:
                result = {
                    "fetched": False,
                    "status": "NETWORK_ERROR",
                    "source_url": plan.target_url,
                    "error": self.redactor.redact_text(str(exc)),
                }

        audit = AuditEntry(
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
            adapter_id=adapter.adapter_id,
            action_name=action_name,
            target="live-public-http",
            decision_status=result.get("status", "FETCHED" if result.get("fetched") else "ERROR"),
            redacted_summary=self.redactor.redact_text(
                f"live_fetch {adapter.adapter_id}.{action_name} fetched={result.get('fetched')}"
            ),
            output_preview=result,
        )
        if self.audit_logger is not None:
            self.audit_logger.append(audit)
        return result, audit
