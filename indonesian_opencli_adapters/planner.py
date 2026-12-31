"""Compile validated, zero-PII-leakage OpenCLI and Browser-MCP execution plans."""

from __future__ import annotations

import re
import shlex
from typing import Any

from .models import ActionSpec, AdapterSpec, ExecutionPlan
from .policy import SafetyPolicyEngine
from .redactor import PIIRedactor
from .validators import validate_param_value, validate_safe_url

_VALID_TARGETS = ("opencli", "browser-mcp")
_PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}")


class ParameterValidationError(ValueError):
    """Raised when required parameters are missing or fail Indonesian format validation."""


class ExecutionPlanner:
    """Validates parameters, enforces policy guardrails, and emits redacted execution plans.

    Sensitive parameter values are NEVER rendered into `ExecutionPlan.commands`;
    they are replaced with `${SENSITIVE:<param_name>}` runtime bindings so plans
    remain safe for logs, UI previews, and LLM context windows.
    """

    def __init__(
        self,
        policy_engine: SafetyPolicyEngine | None = None,
        redactor: PIIRedactor | None = None,
    ) -> None:
        self.policy_engine = policy_engine or SafetyPolicyEngine()
        self.redactor = redactor or PIIRedactor()

    def validate_and_normalize_params(
        self, action: ActionSpec, raw_params: dict[str, str]
    ) -> dict[str, str]:
        """Validate every declared parameter and return normalized values."""
        normalized: dict[str, str] = {}
        errors: list[str] = []

        declared_names = {p.name for p in action.params}
        unknown = sorted(set(raw_params) - declared_names)
        if unknown:
            errors.append(f"Unknown parameter(s): {', '.join(unknown)}")

        for spec in action.params:
            if spec.name in raw_params and raw_params[spec.name] != "":
                val = raw_params[spec.name]
            elif spec.default is not None:
                val = spec.default
            elif not spec.required:
                continue
            else:
                errors.append(f"Missing required parameter '{spec.name}' ({spec.param_type}).")
                continue

            ok, result = validate_param_value(spec.param_type, val)
            if not ok:
                errors.append(f"Invalid '{spec.name}': {result}")
            else:
                normalized[spec.name] = result

        if errors:
            raise ParameterValidationError("; ".join(errors))
        return normalized

    def _compile_steps(
        self,
        adapter: AdapterSpec,
        action: ActionSpec,
        target_url: str,
        normalized_params: dict[str, str],
        target: str,
    ) -> tuple[dict[str, Any], ...]:
        sensitive_names = {p.name for p in action.params if p.sensitive}
        safe_render_values: dict[str, str] = {}
        for k, v in normalized_params.items():
            if k in sensitive_names:
                safe_render_values[k] = f"${{SENSITIVE:{k}}}"
            else:
                safe_render_values[k] = self.redactor.redact_text(v)

        commands: list[dict[str, Any]] = []
        for step in action.steps:
            placeholders = _PLACEHOLDER_RE.findall(step.value_template) if step.value_template else []
            uses_sensitive = any(name in sensitive_names for name in placeholders)
            rendered_value = (
                step.value_template.format(**safe_render_values) if step.value_template else ""
            )

            if target == "browser-mcp":
                if step.tool == "browser_navigate":
                    cmd: dict[str, Any] = {
                        "step": step.order,
                        "mcp_tool": "browser_navigate",
                        "args": {"url": target_url, "waitFor": step.wait_for},
                        "description": step.description,
                    }
                elif step.tool == "browser_checkpoint":
                    cmd = {
                        "step": step.order,
                        "mcp_tool": "PAUSE_FOR_HUMAN",
                        "args": {"reason": step.description},
                        "description": step.description,
                    }
                elif step.tool == "browser_fill":
                    cmd = {
                        "step": step.order,
                        "mcp_tool": "browser_type",
                        "args": {"selector": step.selector, "text": rendered_value},
                        "description": step.description,
                    }
                elif step.tool == "browser_click":
                    cmd = {
                        "step": step.order,
                        "mcp_tool": "browser_click",
                        "args": {"selector": step.selector},
                        "description": step.description,
                    }
                elif step.tool == "browser_select":
                    cmd = {
                        "step": step.order,
                        "mcp_tool": "browser_select_option",
                        "args": {"selector": step.selector, "values": [rendered_value] if rendered_value else []},
                        "description": step.description,
                    }
                elif step.tool == "browser_wait":
                    cmd = {
                        "step": step.order,
                        "mcp_tool": "browser_wait_for",
                        "args": {"selector": step.wait_for or step.selector},
                        "description": step.description,
                    }
                else:
                    cmd = {
                        "step": step.order,
                        "mcp_tool": "browser_snapshot_extract",
                        "args": {
                            "selector": step.selector,
                            "fields": list(action.output_fields),
                        },
                        "description": step.description,
                    }
                if uses_sensitive:
                    cmd["sensitive_binding"] = True
                commands.append(cmd)
            else:
                cmd = {
                    "step": step.order,
                    "opencli_op": step.tool,
                    "url": target_url if step.tool == "browser_navigate" else None,
                    "selector": step.selector or None,
                    "wait_for": step.wait_for or None,
                    "value": rendered_value or None,
                    "human_checkpoint": step.human_checkpoint,
                    "description": step.description,
                }
                if uses_sensitive:
                    cmd["sensitive_binding"] = True
                commands.append(cmd)
        return tuple(commands)

    def build_plan(
        self,
        adapter: AdapterSpec,
        action_name: str,
        raw_params: dict[str, str],
        *,
        target: str = "opencli",
        confirm: bool = False,
        dry_run: bool = True,
        now: float | None = None,
        enforce_rate_limit: bool = True,
    ) -> ExecutionPlan:
        """Compile an OpenCLI or Browser-MCP execution plan with strict zero-PII bindings."""
        if target not in _VALID_TARGETS:
            raise ValueError(f"Unsupported target '{target}'; expected one of {_VALID_TARGETS}.")

        action = adapter.get_action(action_name)
        if action is None:
            raise KeyError(f"Action '{action_name}' not found on adapter '{adapter.adapter_id}'.")

        base_ok, base_msg = validate_safe_url(adapter.base_url, adapter.allowed_domains)
        if not base_ok:
            raise ValueError(f"Adapter base_url failed allowlist check: {base_msg}")

        normalized = self.validate_and_normalize_params(action, raw_params)
        target_url = self.policy_engine.build_target_url(adapter, action)
        decision = self.policy_engine.evaluate(
            adapter,
            action,
            confirm=confirm,
            dry_run=dry_run,
            now=now,
            enforce_rate_limit=enforce_rate_limit,
        )

        sensitive_names = {p.name for p in action.params if p.sensitive}
        redacted_params: dict[str, str] = {}
        for k, v in normalized.items():
            redacted_params[k] = (
                self.redactor.redact_value(k, v)
                if k in sensitive_names
                else self.redactor.redact_text(v)
            )

        commands: tuple[dict[str, Any], ...] = ()
        if decision.allowed:
            commands = self._compile_steps(adapter, action, target_url, normalized, target)

        param_flags = " ".join(
            f"--param {shlex.quote(f'{k}={v}')}" for k, v in redacted_params.items()
        )
        confirm_flag = " --confirm" if confirm else ""
        exec_flag = "" if dry_run else " --execute"
        cli_command = (
            f"id-opencli plan {adapter.adapter_id} {action.name}"
            f"{' ' + param_flags if param_flags else ''} --target {target}{exec_flag}{confirm_flag}"
        )

        return ExecutionPlan(
            adapter_id=adapter.adapter_id,
            action_name=action.name,
            target=target,
            target_url=target_url,
            risk_level=action.risk_level,
            dry_run=dry_run,
            policy=decision,
            redacted_params=redacted_params,
            commands=commands,
            cli_command=cli_command,
        )
