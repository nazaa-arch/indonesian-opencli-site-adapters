"""Safety policy engine: domain allowlisting, rate limiting, and risk gating."""

from __future__ import annotations

import time
from collections import deque
from urllib.parse import urljoin

from .models import ActionSpec, AdapterSpec, PolicyDecision, RiskLevel
from .validators import validate_safe_url


class RateLimiter:
    """Sliding-window per-adapter rate limiter (requests per minute)."""

    def __init__(self, window_seconds: float = 60.0) -> None:
        self._window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = {}

    def check_and_record(
        self, adapter_id: str, limit_rpm: int, now: float | None = None
    ) -> tuple[bool, int]:
        """Record an attempt and return (allowed, remaining_quota)."""
        current = time.monotonic() if now is None else now
        bucket = self._hits.setdefault(adapter_id, deque())
        cutoff = current - self._window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        if len(bucket) >= limit_rpm:
            return False, 0

        bucket.append(current)
        return True, max(0, limit_rpm - len(bucket))

    def reset(self, adapter_id: str | None = None) -> None:
        """Clear recorded timestamps for one or all adapters."""
        if adapter_id is None:
            self._hits.clear()
        else:
            self._hits.pop(adapter_id, None)


class SafetyPolicyEngine:
    """Evaluates whether an adapter action is safe to compile or execute."""

    def __init__(self, rate_limiter: RateLimiter | None = None) -> None:
        self.rate_limiter = rate_limiter or RateLimiter()

    def build_target_url(self, adapter: AdapterSpec, action: ActionSpec) -> str:
        """Combine adapter base_url and action target_path safely."""
        base = adapter.base_url.rstrip("/") + "/"
        rel = action.target_path.lstrip("/")
        return urljoin(base, rel)

    def evaluate(
        self,
        adapter: AdapterSpec,
        action: ActionSpec,
        *,
        confirm: bool = False,
        dry_run: bool = True,
        now: float | None = None,
        enforce_rate_limit: bool = True,
    ) -> PolicyDecision:
        """Evaluate URL allowlist, human-only blocks, confirmation gates, and rate limits."""
        reasons: list[str] = []
        target_url = self.build_target_url(adapter, action)

        url_ok, url_msg = validate_safe_url(target_url, adapter.allowed_domains)
        if not url_ok:
            return PolicyDecision(
                allowed=False,
                status="DENIED_UNSAFE_URL",
                reasons=(url_msg,),
                requires_confirmation=action.requires_confirmation,
                human_checkpoint_required=True,
            )

        if action.risk_level == RiskLevel.BLOCKED_HUMAN_ONLY:
            reason = action.human_checkpoint_reason or (
                "Action involves OTP, CAPTCHA, payment, or e-Sign and must be completed by a human."
            )
            return PolicyDecision(
                allowed=False,
                status="BLOCKED_HUMAN_ONLY",
                reasons=(reason,),
                requires_confirmation=True,
                human_checkpoint_required=True,
            )

        if enforce_rate_limit:
            within_limit, _ = self.rate_limiter.check_and_record(
                adapter.adapter_id, adapter.rate_limit_rpm, now=now
            )
            if not within_limit:
                return PolicyDecision(
                    allowed=False,
                    status="DENIED_RATE_LIMIT",
                    reasons=(
                        f"Rate limit exceeded for '{adapter.adapter_id}' "
                        f"({adapter.rate_limit_rpm} req/min).",
                    ),
                    requires_confirmation=action.requires_confirmation,
                    human_checkpoint_required=False,
                )

        has_human_step = any(step.human_checkpoint for step in action.steps)
        needs_confirm = action.requires_confirmation or action.risk_level in (
            RiskLevel.DRAFT_WRITE,
            RiskLevel.SENSITIVE_MUTATION,
        )

        if needs_confirm and not confirm and not dry_run:
            reasons.append(
                f"Action '{action.name}' has risk '{action.risk_level.value}' and requires --confirm."
            )
            return PolicyDecision(
                allowed=False,
                status="REQUIRES_CONFIRMATION",
                reasons=tuple(reasons),
                requires_confirmation=True,
                human_checkpoint_required=has_human_step,
            )

        if needs_confirm and not confirm and dry_run:
            reasons.append(
                "Dry-run preview generated; pass --confirm before executing state-changing steps."
            )
            return PolicyDecision(
                allowed=True,
                status="DRY_RUN_CONFIRMATION_PENDING",
                reasons=tuple(reasons),
                requires_confirmation=True,
                human_checkpoint_required=has_human_step,
            )

        if has_human_step:
            reasons.append(
                action.human_checkpoint_reason
                or "Plan contains a human-in-the-loop checkpoint for login/OTP/CAPTCHA."
            )

        return PolicyDecision(
            allowed=True,
            status="ALLOWED",
            reasons=tuple(reasons),
            requires_confirmation=needs_confirm,
            human_checkpoint_required=has_human_step,
        )
