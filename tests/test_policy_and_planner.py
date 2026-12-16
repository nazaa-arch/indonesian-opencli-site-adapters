import unittest

from indonesian_opencli_adapters.models import AdapterCategory, AdapterSpec, AuthMode, ActionSpec, RiskLevel
from indonesian_opencli_adapters.planner import ExecutionPlanner, ParameterValidationError
from indonesian_opencli_adapters.policy import RateLimiter, SafetyPolicyEngine
from indonesian_opencli_adapters.registry import get_default_registry


class PolicyAndPlannerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = get_default_registry()
        self.limiter = RateLimiter(window_seconds=60.0)
        self.policy = SafetyPolicyEngine(rate_limiter=self.limiter)
        self.planner = ExecutionPlanner(policy_engine=self.policy)

    def test_read_only_browser_mcp_plan_redacts_sensitive_params(self) -> None:
        djp = self.registry.get("djp-coretax")
        plan = self.planner.build_plan(
            djp,
            "check_ebilling_status",
            {"npwp": "01.234.567.8-901.000", "billing_code": "021948571234567"},
            target="browser-mcp",
        )
        self.assertTrue(plan.policy.allowed)
        self.assertEqual(plan.policy.status, "ALLOWED")
        self.assertTrue(plan.policy.human_checkpoint_required)
        self.assertNotIn("012345678901000", plan.redacted_params["npwp"])
        self.assertEqual(plan.commands[0]["mcp_tool"], "browser_navigate")
        self.assertEqual(plan.commands[1]["mcp_tool"], "PAUSE_FOR_HUMAN")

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
        # bi-kurs has rate_limit_rpm=30; test sliding window directly
        limiter = RateLimiter(window_seconds=60.0)
        for i in range(2):
            allowed, rem = limiter.check_and_record("custom", 2, now=100.0 + i)
            self.assertTrue(allowed)
            self.assertEqual(rem, 1 - i)
        allowed_3rd, _ = limiter.check_and_record("custom", 2, now=102.0)
        self.assertFalse(allowed_3rd)
        # After window expires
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


if __name__ == "__main__":
    unittest.main()
