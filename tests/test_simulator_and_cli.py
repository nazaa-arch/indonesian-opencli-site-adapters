import contextlib
import io
import json
import unittest
from pathlib import Path

from indonesian_opencli_adapters.cli import main
from indonesian_opencli_adapters.registry import get_default_registry
from indonesian_opencli_adapters.simulator import AdapterSimulator


class SimulatorAndCLITests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parent.parent

    def test_simulator_records_redacted_audit_entry(self) -> None:
        registry = get_default_registry()
        bpjs = registry.get("bpjs-sipp")
        sim = AdapterSimulator()
        plan, output, audit = sim.simulate(
            bpjs,
            "check_tk_eligibility",
            {"nik": "3174011508950002"},
            target="browser-mcp",
        )
        self.assertTrue(plan.policy.allowed)
        self.assertEqual(output["data"]["membership_status"], "AKTIF")
        self.assertNotIn("3174011508950002", json.dumps(audit.to_dict()))
        self.assertEqual(len(sim.audit_log), 1)

    def _run_cli(self, *args: str) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(list(args))
        return code, stdout.getvalue(), stderr.getvalue()

    def test_cli_validate_and_list_and_plan_and_export(self) -> None:
        code, out, _ = self._run_cli("validate", "--json")
        self.assertEqual(code, 0)
        report = json.loads(out)
        self.assertTrue(report["valid"])
        self.assertGreaterEqual(report["adapter_count"], 8)

        code, out, _ = self._run_cli("list", "--category", "procurement", "--json")
        self.assertEqual(code, 0)
        items = json.loads(out)
        self.assertEqual([i["adapter_id"] for i in items], ["lpse-spse"])

        code, out, _ = self._run_cli(
            "plan",
            "bi-kurs",
            "get_exchange_rate",
            "--param",
            "currency=usd",
            "--param",
            "date=2026-12-16",
            "--target",
            "browser-mcp",
        )
        self.assertEqual(code, 0)
        plan = json.loads(out)
        self.assertEqual(plan["redacted_params"]["currency"], "USD")

        code, out, _ = self._run_cli("plan", "djp-coretax", "submit_spt_esign", "--param", "npwp=0123456789012345")
        self.assertEqual(code, 2)
        blocked_plan = json.loads(out)
        self.assertEqual(blocked_plan["policy"]["status"], "BLOCKED_HUMAN_ONLY")

    def test_cli_custom_adapter_file_and_simulate_and_redact(self) -> None:
        custom_file = str(self.root / "adapters" / "local-koperasi-dashboard.json")
        code, out, _ = self._run_cli(
            "--adapter-file",
            custom_file,
            "simulate",
            "local-koperasi-dashboard",
            "fetch_daily_cashbook",
            "--param",
            "date=2026-12-16",
        )
        self.assertEqual(code, 0)
        sim_out = json.loads(out)
        self.assertTrue(sim_out["simulated_output"]["executed"])

        code, out, _ = self._run_cli("redact", "NIK 3174011508950002 Bearer secret123456")
        self.assertEqual(code, 0)
        self.assertNotIn("3174011508950002", out)
        self.assertIn("[REDACTED_TOKEN]", out)


if __name__ == "__main__":
    unittest.main()
