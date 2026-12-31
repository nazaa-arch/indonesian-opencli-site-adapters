import json
import unittest

from indonesian_opencli_adapters.models import (
    ActionSpec,
    AdapterCategory,
    AdapterSpec,
    AuthMode,
    RiskLevel,
    StepSpec,
)
from indonesian_opencli_adapters.planner import ExecutionPlanner, ParameterValidationError
from indonesian_opencli_adapters.policy import RateLimiter, SafetyPolicyEngine
from indonesian_opencli_adapters.registry import get_default_registry


class PolicyAndPlannerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = get_default_registry()
        self.limiter = RateLimiter(window_seconds=60.0)
        self.policy = SafetyPolicyEngine(rate_limiter=self.limiter)
        self.planner = ExecutionPlanner(policy_engine=self.policy)

    def test_read_only_browser_mcp_plan_has_zero_pii_leakage(self) -> None:
        djp = self.registry.get("djp-coretax")
        raw_npwp = "01.234.567.8-901.000"
        raw_billing = "021948571234567"
        plan = self.planner.build_plan(
            djp,
            "check_ebilling_status",
            {"npwp": raw_npwp, "billing_code": raw_billing},
            target="browser-mcp",
        )
        self.assertTrue(plan.policy.allowed)
        self.assertEqual(plan.policy.status, "ALLOWED")
        self.assertTrue(plan.policy.human_checkpoint_required)
        serialized = json.dumps(plan.to_dict())
        self.assertNotIn("012345678901000", serialized)
        self.assertNotIn(raw_billing, serialized)
        self.assertIn("${SENSITIVE:billing_code}", serialized)
        self.assertTrue(plan.cli_command.startswith("id-opencli plan djp-coretax"))
        self.assertEqual(plan.commands[0]["mcp_tool"], "browser_navigate")
        self.assertEqual(plan.commands[1]["mcp_tool"], "PAUSE_FOR_HUMAN")
        self.assertEqual(plan.commands[2]["mcp_tool"], "browser_type")
        self.assertTrue(plan.commands[2]["sensitive_binding"])
        self.assertEqual(plan.commands[3]["mcp_tool"], "browser_click")
        self.assertEqual(plan.commands[4]["mcp_tool"], "browser_wait_for")
        self.assertEqual(plan.commands[5]["mcp_tool"], "browser_snapshot_extract")

    def test_select_tool_compiles_cleanly_for_browser_mcp(self) -> None:
        bpjs = self.registry.get("bpjs-sipp")
        plan = self.planner.build_plan(
            bpjs,
            "fetch_iuran_summary",
            {"npp": "18004521", "period": "2026-11"},
            target="browser-mcp",
        )
        self.assertEqual(plan.commands[2]["mcp_tool"], "browser_select_option")
        self.assertEqual(plan.commands[2]["args"]["values"], ["2026-11"])

    def test_blocked_human_only_action_is_denied(self) -> None:
        djp = self.registry.get("djp-coretax")
        plan = self.planner.build_plan(
            djp,
            "submit_spt_esign",
            {"npwp": "0123456789012345"},
            confirm=True,
            dry_run=False,
        )
        self.assertFalse(plan.policy.allowed)
        self.assertEqual(plan.policy.status, "BLOCKED_HUMAN_ONLY")
        self.assertEqual(plan.commands, ())

    def test_sensitive_mutation_requires_confirm_when_executing(self) -> None:
        acc = self.registry.get("accurate-online")
        dry_plan = self.planner.build_plan(
            acc,
            "stage_journal_voucher",
            {"date": "2026-12-16", "amount_idr": "1500000", "memo": "Akrual BPJS"},
            confirm=False,
            dry_run=True,
        )
        self.assertTrue(dry_plan.policy.allowed)
        self.assertEqual(dry_plan.policy.status, "DRY_RUN_CONFIRMATION_PENDING")

        exec_unconfirmed = self.planner.build_plan(
            acc,
            "stage_journal_voucher",
            {"date": "2026-12-16", "amount_idr": "1500000", "memo": "Akrual BPJS"},
            confirm=False,
            dry_run=False,
        )
        self.assertFalse(exec_unconfirmed.policy.allowed)
        self.assertEqual(exec_unconfirmed.policy.status, "REQUIRES_CONFIRMATION")

        exec_confirmed = self.planner.build_plan(
            acc,
            "stage_journal_voucher",
            {"date": "2026-12-16", "amount_idr": "1500000", "memo": "Akrual BPJS"},
            confirm=True,
            dry_run=False,
        )
        self.assertTrue(exec_confirmed.policy.allowed)
        self.assertEqual(exec_confirmed.policy.status, "ALLOWED")

    def test_rate_limiter_blocks_after_rpm_exhausted(self) -> None:
        bi = self.registry.get("bi-kurs")
        limiter = RateLimiter(window_seconds=60.0)
        for i in range(2):
            allowed, rem = limiter.check_and_record("custom", 2, now=100.0 + i)
            self.assertTrue(allowed)
            self.assertEqual(rem, 1 - i)
        allowed_3rd, _ = limiter.check_and_record("custom", 2, now=102.0)
        self.assertFalse(allowed_3rd)
        allowed_after, _ = limiter.check_and_record("custom", 2, now=161.0)
        self.assertTrue(allowed_after)
        self.assertEqual(bi.rate_limit_rpm, 30)

    def test_unsafe_adapter_url_is_rejected(self) -> None:
        bad_adapter = AdapterSpec(
            adapter_id="bad",
            name="Bad",
            portal_name="Bad",
            category=AdapterCategory.TAX,
            base_url="https://evil.example.com",
            allowed_domains=("*.pajak.go.id",),
            auth_mode=AuthMode.PUBLIC_PORTAL,
            rate_limit_rpm=5,
            description="Invalid domain adapter",
            actions=(
                ActionSpec(
                    name="ping",
                    summary="Ping",
                    target_path="/",
                    risk_level=RiskLevel.READ_ONLY,
                ),
            ),
        )
        with self.assertRaises(ValueError):
            self.planner.build_plan(bad_adapter, "ping", {})

    def test_unknown_or_missing_param_raises_validation_error(self) -> None:
        oss = self.registry.get("oss-rba")
        with self.assertRaises(ParameterValidationError):
            self.planner.build_plan(oss, "check_kbli_requirements", {})
        with self.assertRaises(ParameterValidationError):
            self.planner.build_plan(oss, "check_kbli_requirements", {"kbli": "62019", "extra": "x"})

    def test_opencli_target_retains_wait_for_and_masks_sensitive(self) -> None:
        djp = self.registry.get("djp-coretax")
        plan = self.planner.build_plan(
            djp,
            "check_ebilling_status",
            {"npwp": "0123456789012345", "billing_code": "021948571234567"},
            target="opencli",
        )
        self.assertEqual(plan.commands[2]["value"], "${SENSITIVE:billing_code}")
        self.assertEqual(plan.commands[4]["wait_for"], "[data-testid='billing-result-table']")
        self.assertNotIn("021948571234567", json.dumps(plan.to_dict()))
        # Confirm no form-level pipe-joined templates exist across entire catalog
        for ad in self.registry.list_adapters():
            for act in ad.actions:
                for step in act.steps:
                    if isinstance(step, StepSpec):
                        self.assertNotIn("|", step.value_template)


if __name__ == "__main__":
    unittest.main()
