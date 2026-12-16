"""Core data models for Indonesian OpenCLI and Browser-MCP site adapters."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class RiskLevel(str, Enum):
    """Operational risk classification for a portal adapter action."""

    READ_ONLY = "read_only"
    DRAFT_WRITE = "draft_write"
    SENSITIVE_MUTATION = "sensitive_mutation"
    BLOCKED_HUMAN_ONLY = "blocked_human_only"


class AuthMode(str, Enum):
    """Authentication handoff strategy supported by an adapter."""

    PUBLIC_PORTAL = "public_portal"
    MANUAL_LOGIN_HANDOFF = "manual_login_handoff"
    SESSION_COOKIE = "session_cookie"
    OAUTH_PKCE = "oauth_pkce"


class AdapterCategory(str, Enum):
    """Domain category of an Indonesian business portal or local dashboard."""

    TAX = "tax"
    SOCIAL_SECURITY = "social_security"
    LICENSING = "licensing"
    PROCUREMENT = "procurement"
    ECOMMERCE = "ecommerce"
    ACCOUNTING = "accounting"
    BANKING = "banking"


@dataclass(frozen=True)
class ParamSpec:
    """Typed parameter definition for an adapter action."""

    name: str
    param_type: str
    description: str
    required: bool = True
    default: str | None = None
    sensitive: bool = False
    example: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class StepSpec:
    """Single deterministic browser or CLI step inside an adapter action."""

    order: int
    tool: str
    description: str
    selector: str = ""
    value_template: str = ""
    wait_for: str = ""
    human_checkpoint: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ActionSpec:
    """Declarative action exposed by an Indonesian site adapter."""

    name: str
    summary: str
    target_path: str
    risk_level: RiskLevel
    requires_confirmation: bool = False
    human_checkpoint_reason: str = ""
    params: tuple[ParamSpec, ...] = ()
    steps: tuple[StepSpec, ...] = ()
    output_fields: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["risk_level"] = self.risk_level.value
        return data


@dataclass(frozen=True)
class AdapterSpec:
    """Full declarative specification for a safe OpenCLI/Browser-MCP adapter."""

    adapter_id: str
    name: str
    portal_name: str
    category: AdapterCategory
    base_url: str
    allowed_domains: tuple[str, ...]
    auth_mode: AuthMode
    rate_limit_rpm: int
    description: str
    actions: tuple[ActionSpec, ...]
    notes: tuple[str, ...] = ()
    version: str = "1.0.0"

    def get_action(self, action_name: str) -> ActionSpec | None:
        """Return an action by name if defined on this adapter."""
        for action in self.actions:
            if action.name == action_name:
                return action
        return None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["category"] = self.category.value
        data["auth_mode"] = self.auth_mode.value
        data["actions"] = [a.to_dict() for a in self.actions]
        return data


@dataclass(frozen=True)
class PolicyDecision:
    """Result of evaluating an action against safety guardrails."""

    allowed: bool
    status: str
    reasons: tuple[str, ...] = ()
    requires_confirmation: bool = False
    human_checkpoint_required: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ExecutionPlan:
    """Compiled, policy-checked plan for OpenCLI or Browser-MCP execution."""

    adapter_id: str
    action_name: str
    target: str
    target_url: str
    risk_level: RiskLevel
    dry_run: bool
    policy: PolicyDecision
    redacted_params: dict[str, str]
    commands: tuple[dict[str, Any], ...]
    cli_command: str

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["risk_level"] = self.risk_level.value
        return data


@dataclass(frozen=True)
class AuditEntry:
    """Redacted audit log entry emitted by dry-run or execution wrappers."""

    timestamp_utc: str
    adapter_id: str
    action_name: str
    target: str
    decision_status: str
    redacted_summary: str
    output_preview: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
