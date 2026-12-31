"""Exporters for OpenCLI adapter manifests and Browser-MCP tool schemas."""

from __future__ import annotations

from typing import Any

from .models import AdapterSpec

_JSON_SCHEMA_TYPE = {
    "npwp": "string",
    "nik": "string",
    "nib": "string",
    "kbli": "string",
    "period": "string",
    "date": "string",
    "billing_code": "string",
    "idr_amount": "string",
    "currency": "string",
    "text": "string",
    "identifier": "string",
}


def export_opencli_manifest(adapter: AdapterSpec) -> dict[str, Any]:
    """Export an AdapterSpec into an OpenCLI-compatible declarative manifest."""
    return {
        "$schema": "https://github.com/nazaa-arch/indonesian-opencli-site-adapters/blob/main/schemas/site-adapter-v1.json",
        "id": adapter.adapter_id,
        "name": adapter.name,
        "portal": adapter.portal_name,
        "category": adapter.category.value,
        "version": adapter.version,
        "baseUrl": adapter.base_url,
        "allowedDomains": list(adapter.allowed_domains),
        "authMode": adapter.auth_mode.value,
        "rateLimitRpm": adapter.rate_limit_rpm,
        "description": adapter.description,
        "notes": list(adapter.notes),
        "commands": [
            {
                "name": action.name,
                "summary": action.summary,
                "path": action.target_path,
                "riskLevel": action.risk_level.value,
                "requiresConfirmation": action.requires_confirmation,
                "humanCheckpointReason": action.human_checkpoint_reason,
                "params": [p.to_dict() for p in action.params],
                "steps": [s.to_dict() for s in action.steps],
                "outputFields": list(action.output_fields),
            }
            for action in adapter.actions
        ],
    }


def export_mcp_tools(adapter: AdapterSpec) -> dict[str, Any]:
    """Export an AdapterSpec into Browser-MCP tool definitions with JSON Schemas."""
    tools: list[dict[str, Any]] = []
    for action in adapter.actions:
        properties: dict[str, Any] = {}
        required: list[str] = []
        for param in action.params:
            properties[param.name] = {
                "type": _JSON_SCHEMA_TYPE.get(param.param_type, "string"),
                "description": param.description,
                "x-id-param-type": param.param_type,
                "x-sensitive": param.sensitive,
            }
            if param.example:
                properties[param.name]["examples"] = [param.example]
            if param.required:
                required.append(param.name)

        tools.append(
            {
                "name": f"{adapter.adapter_id.replace('-', '_')}__{action.name}",
                "description": f"[{adapter.portal_name}] {action.summary}",
                "inputSchema": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                    "additionalProperties": False,
                },
                "annotations": {
                    "readOnlyHint": action.risk_level.value == "read_only",
                    "destructiveHint": action.risk_level.value in (
                        "sensitive_mutation",
                        "blocked_human_only",
                    ),
                    "riskLevel": action.risk_level.value,
                    "requiresConfirmation": action.requires_confirmation,
                    "allowedDomains": list(adapter.allowed_domains),
                },
            }
        )

    return {
        "server": f"opencli-{adapter.adapter_id}",
        "adapterVersion": adapter.version,
        "tools": tools,
    }
