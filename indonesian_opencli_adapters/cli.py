"""Command-line interface for indonesian-opencli-site-adapters."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from .exporter import export_mcp_tools, export_opencli_manifest
from .planner import ExecutionPlanner, ParameterValidationError
from .redactor import PIIRedactor
from .registry import AdapterRegistry, get_default_registry
from .simulator import AdapterSimulator
from .validators import validate_safe_url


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
            planner = ExecutionPlanner()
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
            simulator = AdapterSimulator()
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
                ok, msg = validate_safe_url(adapter.base_url, adapter.allowed_domains)
                if not ok:
                    issues.append(f"{adapter.adapter_id}: {msg}")
                if adapter.rate_limit_rpm <= 0:
                    issues.append(f"{adapter.adapter_id}: rate_limit_rpm must be > 0")
                if not adapter.actions:
                    issues.append(f"{adapter.adapter_id}: adapter defines zero actions")
                for action in adapter.actions:
                    if action.risk_level.value in ("draft_write", "sensitive_mutation") and not action.requires_confirmation:
                        issues.append(
                            f"{adapter.adapter_id}.{action.name}: mutating action must set requires_confirmation=True"
                        )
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

    except (KeyError, ValueError, ParameterValidationError, FileNotFoundError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
