"""PII and credential redaction utilities for Indonesian portal automation."""

from __future__ import annotations

import re
from typing import Any

# Ordered from most specific to more general patterns to avoid partial corruption.
_BEARER_RE = re.compile(r"(?i)\b(Bearer|Token)\s+[A-Za-z0-9._~+/=-]{8,}")
_COOKIE_KV_RE = re.compile(
    r"(?i)\b(cookie|set-cookie|authorization|x-csrf-token|sessionid|phpsessid|jsessionid)"
    r"(\s*[:=]\s*)([^\s;,\"']{4,})"
)
_NPWP_FORMATTED_RE = re.compile(r"\b\d{2}\.\d{3}\.\d{3}\.\d-\d{3}\.\d{3}\b")
_GROUPED_16_RE = re.compile(r"(?<!\d)\d{4}(?:[ -]\d{4}){3}(?!\d)")
_EMAIL_RE = re.compile(r"\b([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
_ID_PHONE_RE = re.compile(r"(?<!\d)(?:\+62|62|0)[ -]?8\d{2,3}(?:[ -]?\d{3,4}){2}(?!\d)")
_LABELED_NIB_RE = re.compile(r"(?i)(\b(?:nib|nomor\s+induk\s+berusaha)\s*[:=#-]?\s*)(\d{13})\b")
_SIXTEEN_DIGIT_RE = re.compile(r"(?<!\d)\d{16}(?!\d)")
_FIFTEEN_DIGIT_RE = re.compile(r"(?<!\d)\d{15}(?!\d)")
_THIRTEEN_DIGIT_RE = re.compile(r"(?<!\d)\d{13}(?!\d)")

# Typical Unix millisecond epoch range (roughly 2017-07 to 2033-05)
_UNIX_MS_MIN = 1_500_000_000_000
_UNIX_MS_MAX = 1_999_999_999_999

_SENSITIVE_KEY_HINTS = (
    "nik",
    "npwp",
    "nib",
    "kpj",
    "token",
    "cookie",
    "password",
    "passphrase",
    "secret",
    "session",
    "auth",
    "phone",
    "hp",
    "email",
    "billing_code",
)


def mask_digits(value: str, keep_prefix: int = 4, keep_suffix: int = 3) -> str:
    """Mask middle digits of an identifier while retaining prefix/suffix for debugging."""
    if len(value) <= keep_prefix + keep_suffix:
        return "*" * len(value)
    return f"{value[:keep_prefix]}{'*' * (len(value) - keep_prefix - keep_suffix)}{value[-keep_suffix:]}"


def _mask_unlabeled_13(match: re.Match[str]) -> str:
    raw = match.group(0)
    num = int(raw)
    if _UNIX_MS_MIN <= num <= _UNIX_MS_MAX:
        return raw
    return mask_digits(raw, 3, 2)


class PIIRedactor:
    """Redacts Indonesian PII (NIK, NPWP, NIB, phone numbers) and auth secrets."""

    def redact_text(self, text: str) -> str:
        """Mask sensitive Indonesian identifiers, tokens, and contact info in free text."""
        out = _BEARER_RE.sub(lambda m: f"{m.group(1)} [REDACTED_TOKEN]", text)
        out = _COOKIE_KV_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}[REDACTED_SECRET]", out)
        out = _NPWP_FORMATTED_RE.sub(lambda m: mask_digits(m.group(0), 2, 3), out)
        out = _GROUPED_16_RE.sub(lambda m: mask_digits(m.group(0), 4, 3), out)
        out = _EMAIL_RE.sub(lambda m: f"{m.group(1)}***@{m.group(2)}", out)
        out = _ID_PHONE_RE.sub(lambda m: mask_digits(m.group(0), 4, 2), out)
        out = _LABELED_NIB_RE.sub(lambda m: f"{m.group(1)}{mask_digits(m.group(2), 3, 2)}", out)
        out = _SIXTEEN_DIGIT_RE.sub(lambda m: mask_digits(m.group(0), 4, 3), out)
        out = _FIFTEEN_DIGIT_RE.sub(lambda m: mask_digits(m.group(0), 3, 3), out)
        out = _THIRTEEN_DIGIT_RE.sub(_mask_unlabeled_13, out)
        return out

    def redact_value(self, key: str, value: Any) -> Any:
        """Redact a structured field value if its key or content contains PII/secrets."""
        if isinstance(value, dict):
            return self.redact_dict(value)
        if isinstance(value, list):
            return [self.redact_value(key, item) for item in value]
        if not isinstance(value, str):
            return value

        lower_key = key.lower()
        if any(hint in lower_key for hint in _SENSITIVE_KEY_HINTS):
            if len(value) >= 8 and value.replace(".", "").replace("-", "").replace(" ", "").isdigit():
                return mask_digits(value, 4, 2)
            if "@" in value:
                return self.redact_text(value)
            if any(
                secret_word in lower_key
                for secret_word in ("token", "cookie", "password", "passphrase", "secret", "session", "auth")
            ):
                return "[REDACTED_SECRET]"
            return mask_digits(value, 2, 2)

        return self.redact_text(value)

    def redact_dict(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Return a deep-redacted copy of a dictionary."""
        return {k: self.redact_value(k, v) for k, v in payload.items()}
