"""Validators for Indonesian business identifiers, dates, amounts, URLs, and adapter specs."""

from __future__ import annotations

import datetime
import re
from urllib.parse import urljoin, urlparse

from .models import AdapterSpec, RiskLevel

_DIGITS_ONLY = re.compile(r"\D+")
_PERIOD_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_KBLI_RE = re.compile(r"^\d{5}$")
_BILLING_CODE_RE = re.compile(r"^\d{15}$")
_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
_IDR_PREFIX_RE = re.compile(r"^(?:rp\.?|idr)\s*", re.IGNORECASE)
_IDR_PLAIN_RE = re.compile(r"^\d+$")
_IDR_GROUPED_DOT_RE = re.compile(r"^\d{1,3}(?:\.\d{3})+$")
_IDR_GROUPED_COMMA_RE = re.compile(r"^\d{1,3}(?:,\d{3})+$")
_PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}")

SUPPORTED_PARAM_TYPES: tuple[str, ...] = (
    "npwp",
    "nik",
    "nib",
    "kbli",
    "period",
    "date",
    "billing_code",
    "idr_amount",
    "currency",
    "text",
    "identifier",
)

SUPPORTED_STEP_TOOLS: tuple[str, ...] = (
    "browser_navigate",
    "browser_checkpoint",
    "browser_fill",
    "browser_click",
    "browser_select",
    "browser_wait",
    "browser_extract",
)


def normalize_digits(value: str) -> str:
    """Strip separators such as dots, hyphens, and spaces from numeric IDs."""
    return _DIGITS_ONLY.sub("", value.strip())


def validate_npwp(value: str) -> tuple[bool, str]:
    """Validate an Indonesian NPWP (15-digit legacy or 16-digit Coretax/NIK format)."""
    digits = normalize_digits(value)
    if len(digits) not in (15, 16):
        return False, "NPWP must contain 15 (legacy) or 16 (Coretax/NIK) digits."
    if len(set(digits)) == 1:
        return False, "NPWP cannot consist of a single repeated digit."
    return True, digits


def validate_nik(value: str) -> tuple[bool, str]:
    """Validate a 16-digit Indonesian NIK including province prefix and birth date DDMMYY."""
    digits = normalize_digits(value)
    if len(digits) != 16:
        return False, "NIK must contain exactly 16 digits."
    if len(set(digits)) == 1:
        return False, "NIK cannot consist of a single repeated digit."
    if digits[:2] == "00":
        return False, "NIK province prefix cannot be 00."

    day = int(digits[6:8])
    month = int(digits[8:10])
    # Female NIK encodes birth day as DD + 40 (41..71)
    if 41 <= day <= 71:
        day -= 40
    if not (1 <= month <= 12):
        return False, "NIK embedded birth month (digits 9-10) must be 01..12."
    try:
        # Use leap year 2000 so Feb 29 birth dates remain valid
        datetime.date(2000, month, day)
    except ValueError:
        return False, "NIK embedded birth day (digits 7-8) is invalid for the encoded month."

    return True, digits


def validate_nib(value: str) -> tuple[bool, str]:
    """Validate a 13-digit Indonesian OSS RBA NIB (Nomor Induk Berusaha)."""
    digits = normalize_digits(value)
    if len(digits) != 13:
        return False, "NIB must contain exactly 13 digits."
    if len(set(digits)) == 1:
        return False, "NIB cannot consist of a single repeated digit."
    return True, digits


def validate_kbli(value: str) -> tuple[bool, str]:
    """Validate a 5-digit Indonesian KBLI business classification code."""
    cleaned = value.strip()
    if not _KBLI_RE.match(cleaned):
        return False, "KBLI code must be a 5-digit code (e.g., 62019)."
    return True, cleaned


def validate_period(value: str) -> tuple[bool, str]:
    """Validate a tax/payroll reporting period in YYYY-MM format."""
    cleaned = value.strip()
    if not _PERIOD_RE.match(cleaned):
        return False, "Period must use YYYY-MM format (e.g., 2026-11)."
    return True, cleaned


def validate_iso_date(value: str) -> tuple[bool, str]:
    """Validate a real calendar date in YYYY-MM-DD format."""
    cleaned = value.strip()
    if not _DATE_RE.match(cleaned):
        return False, "Date must use YYYY-MM-DD format (e.g., 2026-12-01)."
    try:
        datetime.date.fromisoformat(cleaned)
    except ValueError:
        return False, f"Date '{cleaned}' is not a valid calendar date."
    return True, cleaned


def validate_billing_code(value: str) -> tuple[bool, str]:
    """Validate a 15-digit Indonesian DJP/MPN e-Billing code."""
    digits = normalize_digits(value)
    if not _BILLING_CODE_RE.match(digits):
        return False, "Billing code (Kode Billing) must contain 15 digits."
    return True, digits


def validate_positive_idr(value: str) -> tuple[bool, str]:
    """Validate a positive whole-number Indonesian Rupiah amount.

    Accepts plain integers ('2500000') or properly grouped thousands
    ('Rp 2.500.000', 'IDR 2,500,000'). Rejects negative values, decimals,
    and arbitrary non-numeric characters.
    """
    cleaned = _IDR_PREFIX_RE.sub("", value.strip()).strip()
    if not cleaned:
        return False, "Amount must be a positive integer in IDR."
    if "-" in cleaned or cleaned.startswith("+"):
        return False, "Amount must be a positive integer without sign."

    if _IDR_PLAIN_RE.match(cleaned):
        digits = cleaned
    elif _IDR_GROUPED_DOT_RE.match(cleaned):
        digits = cleaned.replace(".", "")
    elif _IDR_GROUPED_COMMA_RE.match(cleaned):
        digits = cleaned.replace(",", "")
    else:
        return False, "Amount must be a positive whole-number IDR integer (no decimals or extra text)."

    amount = int(digits)
    if amount <= 0:
        return False, "Amount must be greater than zero."
    return True, str(amount)


def validate_currency_code(value: str) -> tuple[bool, str]:
    """Validate an ISO-4217 3-letter currency code (e.g., USD, SGD, JPY)."""
    cleaned = value.strip().upper()
    if not _CURRENCY_RE.match(cleaned):
        return False, "Currency code must be 3 uppercase letters (e.g., USD)."
    return True, cleaned


def validate_safe_url(url: str, allowed_domains: tuple[str, ...]) -> tuple[bool, str]:
    """Ensure URL uses HTTPS (or localhost HTTP for local dashboards) and matches allowed_domains."""
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    if not host:
        return False, "URL does not contain a valid hostname."

    is_localhost = host in ("localhost", "127.0.0.1")
    if parsed.scheme != "https" and not (parsed.scheme == "http" and is_localhost):
        return False, f"Disallowed URL scheme '{parsed.scheme}'; HTTPS is required."

    if parsed.username or parsed.password:
        return False, "Credentials embedded in URL are prohibited."

    for pattern in allowed_domains:
        pat = pattern.lower().strip()
        if pat.startswith("*."):
            suffix = pat[1:]  # ".domain.tld"
            bare = pat[2:]
            if host == bare or host.endswith(suffix):
                return True, url.strip()
        elif host == pat:
            return True, url.strip()

    return False, f"Host '{host}' is outside adapter allowlist {list(allowed_domains)}."


def validate_param_value(param_type: str, value: str) -> tuple[bool, str]:
    """Dispatch parameter validation according to declared param_type."""
    cleaned = value.strip()
    if not cleaned:
        return False, "Parameter value cannot be empty."

    if param_type == "npwp":
        return validate_npwp(cleaned)
    if param_type == "nik":
        return validate_nik(cleaned)
    if param_type == "nib":
        return validate_nib(cleaned)
    if param_type == "kbli":
        return validate_kbli(cleaned)
    if param_type == "period":
        return validate_period(cleaned)
    if param_type == "date":
        return validate_iso_date(cleaned)
    if param_type == "billing_code":
        return validate_billing_code(cleaned)
    if param_type == "idr_amount":
        return validate_positive_idr(cleaned)
    if param_type == "currency":
        return validate_currency_code(cleaned)
    if param_type == "text":
        if len(cleaned) > 200:
            return False, "Text parameter exceeds 200-character safety limit."
        if any(ch in cleaned for ch in ("\r", "\n", "\x00")):
            return False, "Control characters are not allowed in text parameters."
        return True, cleaned
    if param_type == "identifier":
        if not re.match(r"^[A-Za-z0-9._:/-]{1,80}$", cleaned):
            return False, "Identifier contains disallowed characters or exceeds 80 chars."
        return True, cleaned

    return False, f"Unsupported parameter type '{param_type}'."


def validate_adapter_spec(adapter: AdapterSpec) -> list[str]:
    """Validate internal safety and structural consistency of an AdapterSpec."""
    issues: list[str] = []
    ok, msg = validate_safe_url(adapter.base_url, adapter.allowed_domains)
    if not ok:
        issues.append(f"{adapter.adapter_id}: base_url invalid — {msg}")
    if adapter.rate_limit_rpm <= 0:
        issues.append(f"{adapter.adapter_id}: rate_limit_rpm must be > 0")
    if not adapter.actions:
        issues.append(f"{adapter.adapter_id}: adapter defines zero actions")

    base = adapter.base_url.rstrip("/") + "/"
    seen_actions: set[str] = set()
    for action in adapter.actions:
        prefix = f"{adapter.adapter_id}.{action.name}"
        if action.name in seen_actions:
            issues.append(f"{prefix}: duplicate action name")
        seen_actions.add(action.name)

        resolved_url = urljoin(base, action.target_path.lstrip("/"))
        url_ok, url_msg = validate_safe_url(resolved_url, adapter.allowed_domains)
        if not url_ok:
            issues.append(f"{prefix}: target_path resolves outside allowlist — {url_msg}")

        if action.risk_level in (RiskLevel.DRAFT_WRITE, RiskLevel.SENSITIVE_MUTATION):
            if not action.requires_confirmation:
                issues.append(f"{prefix}: mutating action must set requires_confirmation=True")

        if action.risk_level == RiskLevel.BLOCKED_HUMAN_ONLY and action.steps:
            issues.append(f"{prefix}: blocked_human_only action must not define executable steps")

        declared_params: set[str] = set()
        for param in action.params:
            if param.name in declared_params:
                issues.append(f"{prefix}: duplicate parameter '{param.name}'")
            declared_params.add(param.name)
            if param.param_type not in SUPPORTED_PARAM_TYPES:
                issues.append(f"{prefix}: unsupported param_type '{param.param_type}' on '{param.name}'")

        prev_order = 0
        for step in action.steps:
            if step.order <= prev_order:
                issues.append(
                    f"{prefix}: step order {step.order} must be strictly greater than {prev_order}"
                )
            prev_order = step.order
            if step.tool not in SUPPORTED_STEP_TOOLS:
                issues.append(f"{prefix}: unsupported step tool '{step.tool}' at order {step.order}")
            if step.value_template:
                for placeholder in _PLACEHOLDER_RE.findall(step.value_template):
                    if placeholder not in declared_params:
                        issues.append(
                            f"{prefix}: step {step.order} references undeclared param '{{{placeholder}}}'"
                        )

    return issues
