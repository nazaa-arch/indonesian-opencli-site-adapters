"""Zero-dependency JSON-RPC 2.0 stdio MCP server for Indonesian site adapters."""

from __future__ import annotations

import json
import sys
from typing import Any, Callable, TextIO

from .exporter import export_mcp_tools
from .live_fetcher import LivePublicPortalFetcher
from .models import AuthMode, RiskLevel
from .planner import ExecutionPlanner, ParameterValidationError
from .policy import SafetyPolicyEngine
from .redactor import PIIRedactor
from .registry import AdapterRegistry
from .simulator import AdapterSimulator
from .storage import AuditLogger


class AdapterMCPServer:
    """Exposes registered Indonesian site adapters as policy-gated MCP tools over stdio."""

    def __init__(
        self,
        registry: AdapterRegistry,
        *,
        policy_engine: SafetyPolicyEngine | None = None,
        audit_logger: AuditLogger | None = None,
        allow_live_public: bool = False,
        http_getter: Callable[[str], str] | None = None,
    ) -> None:
        self.registry = registry
        self.policy_engine = policy_engine or SafetyPolicyEngine()
        self.redactor = PIIRedactor()
        self.audit_logger = audit_logger
        self.planner = ExecutionPlanner(policy_engine=self.policy_engine, redactor=self.redactor)
        self.simulator = AdapterSimulator(
            planner=self.planner,
            redactor=self.redactor,
            audit_logger=self.audit_logger,
        )
        self.live_fetcher = LivePublicPortalFetcher(
            policy_engine=self.policy_engine,
            planner=self.planner,
            redactor=self.redactor,
            audit_logger=self.audit_logger,
            http_getter=http_getter,
        )
        self.allow_live_public = allow_live_public
        self._tool_map: dict[str, tuple[str, str]] = {}
        self._rebuild_tool_map()

    def _rebuild_tool_map(self) -> None:
        self._tool_map.clear()
        for adapter in self.registry.list_adapters():
            for action in adapter.actions:
                tool_name = f"{adapter.adapter_id.replace('-', '_')}__{action.name}"
                self._tool_map[tool_name] = (adapter.adapter_id, action.name)

    def list_tools(self) -> list[dict[str, Any]]:
        tools: list[dict[str, Any]] = [
            {
                "name": "id_opencli__redact_pii",
                "description": "Redact Indonesian PII (NIK, NPWP, NIB, phone numbers, emails) and auth secrets from text.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "text": {"type": "string", "description": "Free text to redact."}
                    },
                    "required": ["text"],
                    "additionalProperties": False,
                },
                "annotations": {"readOnlyHint": True, "destructiveHint": False},
            }
        ]
        for adapter in self.registry.list_adapters():
            mcp_doc = export_mcp_tools(adapter)
            for tool in mcp_doc["tools"]:
                # Allow optional control flags on each MCP tool call
                props = tool["inputSchema"]["properties"]
                props["confirm"] = {
                    "type": "boolean",
                    "description": "Explicitly confirm state-changing actions.",
                }
                props["execute"] = {
                    "type": "boolean",
                    "description": "When true, disables dry-run preview and enforces confirmation strictly.",
                }
                props["live"] = {
                    "type": "boolean",
                    "description": "Attempt live HTTP fetch (permitted only on public read-only portals with --live-public).",
                }
                tools.append(tool)
        return tools

    def _call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if name == "id_opencli__redact_pii":
            text = str(arguments.get("text", ""))
            return {
                "content": [{"type": "text", "text": self.redactor.redact_text(text)}],
                "isError": False,
            }

        if name not in self._tool_map:
            return {
                "content": [{"type": "text", "text": f"Unknown tool '{name}'."}],
                "isError": True,
            }

        adapter_id, action_name = self._tool_map[name]
        adapter = self.registry.get(adapter_id)
        action = adapter.get_action(action_name)
        assert action is not None

        confirm = bool(arguments.get("confirm", False))
        execute = bool(arguments.get("execute", False))
        live = bool(arguments.get("live", False))
        raw_params = {
            k: str(v)
            for k, v in arguments.items()
            if k not in ("confirm", "execute", "live")
        }

        try:
            if (
                live
                and self.allow_live_public
                and adapter.auth_mode == AuthMode.PUBLIC_PORTAL
                and action.risk_level == RiskLevel.READ_ONLY
            ):
                fetched, audit = self.live_fetcher.fetch(adapter, action_name, raw_params)
                payload = {"mode": "live_public", "result": fetched, "audit": audit.to_dict()}
                return {
                    "content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
                    "isError": not bool(fetched.get("fetched")),
                }

            plan, output, audit = self.simulator.simulate(
                adapter,
                action_name,
                raw_params,
                target="browser-mcp",
                confirm=confirm,
                dry_run=not execute,
            )
            payload = {
                "mode": "dry_run_simulation" if not execute else "policy_checked_plan",
                "plan": plan.to_dict(),
                "simulated_output": output,
                "audit": audit.to_dict(),
            }
            return {
                "content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
                "isError": not plan.policy.allowed,
            }
        except (ParameterValidationError, ValueError, KeyError, PermissionError) as exc:
            return {
                "content": [{"type": "text", "text": self.redactor.redact_text(str(exc))}],
                "isError": True,
            }

    def handle_request(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        """Handle a single JSON-RPC 2.0 MCP message."""
        method = msg.get("method", "")
        req_id = msg.get("id")
        params = msg.get("params") or {}

        if method == "notifications/initialized":
            return None

        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {
                        "name": "indonesian-opencli-site-adapters",
                        "version": "2.0.0",
                    },
                },
            }

        if method == "ping":
            return {"jsonrpc": "2.0", "id": req_id, "result": {}}

        if method == "tools/list":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"tools": self.list_tools()},
            }

        if method == "tools/call":
            name = str(params.get("name", ""))
            arguments = params.get("arguments") or {}
            if not isinstance(arguments, dict):
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32602, "message": "Tool arguments must be an object."},
                }
            result = self._call_tool(name, arguments)
            return {"jsonrpc": "2.0", "id": req_id, "result": result}

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }

    def serve_stdio(
        self,
        in_stream: TextIO | None = None,
        out_stream: TextIO | None = None,
    ) -> None:
        """Run line-delimited JSON-RPC loop over stdio."""
        src = in_stream or sys.stdin
        dst = out_stream or sys.stdout
        for line in src:
            stripped = line.strip()
            if not stripped:
                continue
            try:
                msg = json.loads(stripped)
            except json.JSONDecodeError as exc:
                err_resp = {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": f"Parse error: {exc}"},
                }
                dst.write(json.dumps(err_resp) + "\n")
                dst.flush()
                continue

            if not isinstance(msg, dict):
                continue
            response = self.handle_request(msg)
            if response is not None:
                dst.write(json.dumps(response) + "\n")
                dst.flush()
