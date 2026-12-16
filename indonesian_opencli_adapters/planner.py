"""Compile validated OpenCLI and Browser-MCP execution plans."""

from __future__ import annotations

import shlex
from typing import Any

from .models import ActionSpec, AdapterSpec, ExecutionPlan
from .policy import SafetyPolicyEngine
from .redactor import PIIRedactor
from .validators import validate_param_value, validate_safe_url

_VALID_TARGETS = ("opencli", "browser-mcp")


class ParameterValidationError(ValueError):
    """Raised when required parameters are missing or fail Indonesian format validation."""


class ExecutionPlanner:
    """Validates parameters, enforces policy guardrails, and emits target execution plans."""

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
        params: dict[str, str],
        target: str,
    ) -> tuple[dict[str, Any], ...]:
        commands: list[dict[str, Any]] = []
        for step in action.steps:
            rendered_value = step.value_template.format(**params) if step.value_template else ""
            if target == "browser-mcp":
                if step.tool == "browser_navigate":
                    commands.append(
                        {
                            "step": step.order,
                            "mcp_tool": "browser_navigate",
                            "args": {"url": target_url, "waitFor": step.wait_for},
                            "description": step.description,
                        }
                    )
                elif step.tool == "browser_checkpoint":
                    commands.append(
                        {
                            "step": step.order,
                            "mcp_tool": "PAUSE_FOR_HUMAN",
                            "args": {"reason": step.description},
                            "description": step.description,
                        }
                    )
                elif step.tool == "browser_fill":
                    commands.append(
                        {
                            "step": step.order,
                            "mcp_tool": "browser_type",
                            "args": {"selector": step.selector, "text": rendered_value},
                            "description": step.description,
                        }
                    )
                else:
                    commands.append(
                        {
                            "step": step.order,
                            "mcp_tool": "browser_snapshot_extract",
                            "args": {
                                "selector": step.selector,
                                "fields": list(action.output_fields),
                            },
                            "description": step.description,
                        }
                    )
            else:
                commands.append(
                    {
                        "step": step.order,
                        "opencli_op": step.tool,
                        "url": target_url if step.tool == "browser_navigate" else None,
                        "selector": step.selector or None,
                        "value": rendered_value or None,
                        "human_checkpoint": step.human_checkpoint,
                        "description": step.description,
                    }
                )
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
        """Compile an OpenCLI or Browser-MCP execution plan with safety enforcement."""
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

        redacted_params = {
            k: self.redactor.redact_value(k, v) for k, v in normalized.items()
        }

        commands: tuple[dict[str, Any], ...] = ()
        if decision.allowed:
            commands = self._compile_steps(adapter, action, target_url, normalized, target)

        param_flags = " ".join(
            f"--param {shlex.quote(f'{k}={v}')}" for k, v in redacted_params.items()
        )
        confirm_flag = " --confirm" if confirm else ""
        cli_command = (
            f"opencli run {adapter.adapter_id} {action.name}"
            f"{' ' + param_flags if param_flags else ''}{confirm_flag}"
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
