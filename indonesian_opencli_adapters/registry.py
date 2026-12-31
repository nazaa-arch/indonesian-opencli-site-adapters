"""Built-in catalog loader and registry for Indonesian OpenCLI / Browser-MCP site adapters."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .models import (
    ActionSpec,
    AdapterCategory,
    AdapterSpec,
    AuthMode,
    ParamSpec,
    RiskLevel,
    StepSpec,
)

_CATALOG_PATH = Path(__file__).with_name("catalog.json")


def adapter_from_dict(raw: dict[str, Any]) -> AdapterSpec:
    """Parse an AdapterSpec from a JSON-compatible dictionary."""
    actions: list[ActionSpec] = []
    for raw_action in raw.get("actions", []):
        params = tuple(
            ParamSpec(
                name=p["name"],
                param_type=p["param_type"],
                description=p["description"],
                required=bool(p.get("required", True)),
                default=p.get("default"),
                sensitive=bool(p.get("sensitive", False)),
                example=p.get("example", ""),
            )
            for p in raw_action.get("params", [])
        )
        steps = tuple(
            StepSpec(
                order=int(s["order"]),
                tool=s["tool"],
                description=s["description"],
                selector=s.get("selector", ""),
                value_template=s.get("value_template", ""),
                wait_for=s.get("wait_for", ""),
                human_checkpoint=bool(s.get("human_checkpoint", False)),
            )
            for s in raw_action.get("steps", [])
        )
        actions.append(
            ActionSpec(
                name=raw_action["name"],
                summary=raw_action["summary"],
                target_path=raw_action["target_path"],
                risk_level=RiskLevel(raw_action["risk_level"]),
                requires_confirmation=bool(raw_action.get("requires_confirmation", False)),
                human_checkpoint_reason=raw_action.get("human_checkpoint_reason", ""),
                params=params,
                steps=steps,
                output_fields=tuple(raw_action.get("output_fields", ())),
            )
        )

    return AdapterSpec(
        adapter_id=raw["adapter_id"],
        name=raw["name"],
        portal_name=raw["portal_name"],
        category=AdapterCategory(raw["category"]),
        base_url=raw["base_url"],
        allowed_domains=tuple(raw["allowed_domains"]),
        auth_mode=AuthMode(raw["auth_mode"]),
        rate_limit_rpm=int(raw["rate_limit_rpm"]),
        description=raw["description"],
        actions=tuple(actions),
        notes=tuple(raw.get("notes", ())),
        version=raw.get("version", "2.0.0"),
    )


def _builtin_adapters() -> tuple[AdapterSpec, ...]:
    """Load built-in adapters from the single-source JSON catalog."""
    raw_items = json.loads(_CATALOG_PATH.read_text(encoding="utf-8"))
    if not isinstance(raw_items, list):
        raise ValueError(f"Expected JSON array in {_CATALOG_PATH}")
    return tuple(adapter_from_dict(item) for item in raw_items)


class AdapterRegistry:
    """In-memory registry of Indonesian OpenCLI/Browser-MCP adapters."""

    def __init__(self, adapters: tuple[AdapterSpec, ...] = ()) -> None:
        self._adapters: dict[str, AdapterSpec] = {a.adapter_id: a for a in adapters}

    def register(self, adapter: AdapterSpec) -> None:
        """Register or replace an adapter specification by adapter_id."""
        self._adapters[adapter.adapter_id] = adapter

    def load_json_file(self, path: str | Path) -> AdapterSpec:
        """Load and register a declarative adapter JSON file."""
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        spec = adapter_from_dict(payload)
        self.register(spec)
        return spec

    def get(self, adapter_id: str) -> AdapterSpec:
        """Return an adapter by ID or raise KeyError if not registered."""
        if adapter_id not in self._adapters:
            raise KeyError(f"Unknown adapter '{adapter_id}'.")
        return self._adapters[adapter_id]

    def list_adapters(
        self,
        category: AdapterCategory | str | None = None,
        risk_level: RiskLevel | str | None = None,
    ) -> list[AdapterSpec]:
        """Return adapters optionally filtered by category and/or action risk level."""
        items = list(self._adapters.values())
        if category is not None:
            cat = AdapterCategory(category)
            items = [a for a in items if a.category == cat]
        if risk_level is not None:
            rl = RiskLevel(risk_level)
            items = [a for a in items if any(act.risk_level == rl for act in a.actions)]
        return sorted(items, key=lambda a: a.adapter_id)


def get_default_registry() -> AdapterRegistry:
    """Return a fresh registry populated with all built-in Indonesian portal adapters."""
    return AdapterRegistry(_builtin_adapters())
