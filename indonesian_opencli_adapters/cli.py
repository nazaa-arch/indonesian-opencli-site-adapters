"""Command-line interface for indonesian-opencli-site-adapters."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Sequence

from .exporter import export_mcp_tools, export_opencli_manifest
from .live_fetcher import LivePublicPortalFetcher
from .mcp_server import AdapterMCPServer
from .planner import ExecutionPlanner, ParameterValidationError
from .policy import RateLimiter, SafetyPolicyEngine
from .redactor import PIIRedactor
from .registry import AdapterRegistry, get_default_registry
from .simulator import AdapterSimulator
from .storage import AuditLogger, PersistentRateLimiter
from .validators import validate_adapter_spec


def _parse_kv_params(pairs: list[str]) -> dict[str, str]:
    parsed: dict[str, str] = {}
    for item in pairs:
        if "=" not in item:
            raise ValueError(f"Invalid --param '{item}'; expected KEY=VALUE.")
        key, val = item.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError(f"Empty parameter key in '{item}'.")
        parsed[key] = val
    return parsed


def _load_registry(extra_files: list[str] | None = None) -> AdapterRegistry:
    registry = get_default_registry()
    for path in extra_files or []:
        registry.load_json_file(path)
    return registry


def _build_runtime(
    rate_limit_db: str | None,
    audit_log_path: str | None,
) -> tuple[SafetyPolicyEngine, AuditLogger | None]:
    limiter = PersistentRateLimiter(rate_limit_db) if rate_limit_db else RateLimiter()
    policy = SafetyPolicyEngine(rate_limiter=limiter)  # type: ignore[arg-type]
    audit_logger = AuditLogger(audit_log_path) if audit_log_path else None
    return policy, audit_logger


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="id-opencli",
        description="Safe OpenCLI / Browser-MCP site adapters for Indonesian business portals.",
    )
    parser.add_argument(
        "--adapter-file",
        action="append",
        default=[],
        help="Optional path to custom declarative adapter JSON file.",
    )
    parser.add_argument(
        "--rate-limit-db",
        default=None,
        help="Optional SQLite path for persistent cross-process rate limiting.",
    )
    parser.add_argument(
        "--audit-log",
        default=None,
        help="Optional JSONL path for tamper-evident SHA-256 hash-chained audit logging.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="List available Indonesian portal adapters.")
    p_list.add_argument("--category", help="Filter by category (tax, social_security, etc.).")
    p_list.add_argument("--risk", help="Filter adapters containing actions of risk level.")
    p_list.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")

    p_inspect = sub.add_parser("inspect", help="Show adapter metadata, safety rules, and actions.")
    p_inspect.add_argument("adapter_id", help="Adapter ID (e.g., djp-coretax).")
    p_inspect.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")

    p_plan = sub.add_parser("plan", help="Compile a policy-checked OpenCLI or Browser-MCP plan.")
    p_plan.add_argument("adapter_id", help="Adapter ID.")
    p_plan.add_argument("action", help="Action name.")
    p_plan.add_argument("--param", action="append", default=[], help="Action parameter KEY=VALUE.")
    p_plan.add_argument(
        "--target",
        choices=("opencli", "browser-mcp"),
        default="opencli",
        help="Output execution target format.",
    )
    p_plan.add_argument("--confirm", action="store_true", help="Explicitly confirm write/mutation.")
    p_plan.add_argument(
        "--execute",
        action="store_true",
        help="Disable dry-run mode (enforces confirmation gate strictly).",
    )

    p_sim = sub.add_parser("simulate", help="Run offline dry-run simulation with redacted audit.")
    p_sim.add_argument("adapter_id", help="Adapter ID.")
    p_sim.add_argument("action", help="Action name.")
    p_sim.add_argument("--param", action="append", default=[], help="Action parameter KEY=VALUE.")
    p_sim.add_argument("--target", choices=("opencli", "browser-mcp"), default="opencli")
    p_sim.add_argument("--confirm", action="store_true", help="Explicitly confirm write/mutation.")

    p_fetch = sub.add_parser(
        "fetch",
        help="Fetch live read-only data from a public Indonesian portal (e.g., bi-kurs, lpse-spse).",
    )
    p_fetch.add_argument("adapter_id", help="Public adapter ID.")
    p_fetch.add_argument("action", help="Read-only action name.")
    p_fetch.add_argument("--param", action="append", default=[], help="Action parameter KEY=VALUE.")

    p_mcp = sub.add_parser("mcp-serve", help="Run JSON-RPC 2.0 stdio MCP server.")
    p_mcp.add_argument(
        "--live-public",
        action="store_true",
        help="Allow live=true calls on public read-only portal adapters.",
    )

    p_export = sub.add_parser("export", help="Export adapter as OpenCLI manifest or MCP tools JSON.")
    p_export.add_argument("adapter_id", help="Adapter ID.")
    p_export.add_argument(
        "--format",
        choices=("opencli", "mcp"),
        default="opencli",
        dest="export_format",
    )

    p_val = sub.add_parser("validate", help="Validate all registered adapters and safety policies.")
    p_val.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON report.")

    p_red = sub.add_parser("redact", help="Redact Indonesian PII and auth secrets from text.")
    p_red.add_argument("text", help="Input string to redact.")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        registry = _load_registry(args.adapter_file)
        policy, audit_logger = _build_runtime(args.rate_limit_db, args.audit_log)

        if args.command == "list":
            adapters = registry.list_adapters(category=args.category, risk_level=args.risk)
            if args.as_json:
                print(json.dumps([a.to_dict() for a in adapters], indent=2))
            else:
                for adapter in adapters:
                    actions_str = ", ".join(a.name for a in adapter.actions)
                    print(
                        f"{adapter.adapter_id:18s} [{adapter.category.value:15s}] "
                        f"{adapter.name} ({actions_str})"
                    )
            return 0

        if args.command == "inspect":
            adapter = registry.get(args.adapter_id)
            if args.as_json:
                print(json.dumps(adapter.to_dict(), indent=2))
            else:
                print(f"{adapter.name} ({adapter.adapter_id})")
                print(f"Portal   : {adapter.portal_name}")
                print(f"Category : {adapter.category.value}")
                print(f"Base URL : {adapter.base_url}")
                print(f"Domains  : {', '.join(adapter.allowed_domains)}")
                print(f"Auth     : {adapter.auth_mode.value} | Limit: {adapter.rate_limit_rpm} rpm")
                print("Actions  :")
                for act in adapter.actions:
                    print(f"  - {act.name} [{act.risk_level.value}]: {act.summary}")
            return 0

        if args.command == "plan":
            adapter = registry.get(args.adapter_id)
            params = _parse_kv_params(args.param)
            planner = ExecutionPlanner(policy_engine=policy)
            plan = planner.build_plan(
                adapter,
                args.action,
                params,
                target=args.target,
                confirm=args.confirm,
                dry_run=not args.execute,
            )
            print(json.dumps(plan.to_dict(), indent=2))
            return 0 if plan.policy.allowed else 2

        if args.command == "simulate":
            adapter = registry.get(args.adapter_id)
            params = _parse_kv_params(args.param)
            planner = ExecutionPlanner(policy_engine=policy)
            simulator = AdapterSimulator(planner=planner, audit_logger=audit_logger)
            plan, output, audit = simulator.simulate(
                adapter,
                args.action,
                params,
                target=args.target,
                confirm=args.confirm,
                dry_run=True,
            )
            payload = {
                "plan": plan.to_dict(),
                "simulated_output": output,
                "audit": audit.to_dict(),
            }
            print(json.dumps(payload, indent=2))
            return 0 if plan.policy.allowed else 2

        if args.command == "fetch":
            adapter = registry.get(args.adapter_id)
            params = _parse_kv_params(args.param)
            planner = ExecutionPlanner(policy_engine=policy)
            fetcher = LivePublicPortalFetcher(
                policy_engine=policy,
                planner=planner,
                audit_logger=audit_logger,
            )
            result, audit = fetcher.fetch(adapter, args.action, params)
            print(json.dumps({"result": result, "audit": audit.to_dict()}, indent=2))
            return 0 if result.get("fetched") else 2

        if args.command == "mcp-serve":
            server = AdapterMCPServer(
                registry,
                policy_engine=policy,
                audit_logger=audit_logger,
                allow_live_public=args.live_public,
            )
            server.serve_stdio()
            return 0

        if args.command == "export":
            adapter = registry.get(args.adapter_id)
            doc = (
                export_opencli_manifest(adapter)
                if args.export_format == "opencli"
                else export_mcp_tools(adapter)
            )
            print(json.dumps(doc, indent=2))
            return 0

        if args.command == "validate":
            issues: list[str] = []
            adapters = registry.list_adapters()
            for adapter in adapters:
                issues.extend(validate_adapter_spec(adapter))
            report = {"valid": len(issues) == 0, "adapter_count": len(adapters), "issues": issues}
            if args.as_json:
                print(json.dumps(report, indent=2))
            else:
                if issues:
                    for err in issues:
                        print(f"ERROR: {err}", file=sys.stderr)
                else:
                    print(f"OK: {len(adapters)} adapters validated with 0 policy issues.")
            return 0 if not issues else 1

        if args.command == "redact":
            print(PIIRedactor().redact_text(args.text))
            return 0

    except (KeyError, ValueError, ParameterValidationError, PermissionError, FileNotFoundError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
