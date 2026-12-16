import unittest
from pathlib import Path

from indonesian_opencli_adapters.exporter import export_mcp_tools, export_opencli_manifest
from indonesian_opencli_adapters.models import AdapterCategory, RiskLevel
from indonesian_opencli_adapters.registry import get_default_registry


class RegistryAndExporterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = get_default_registry()
        self.root = Path(__file__).resolve().parent.parent

    def test_builtin_catalog_and_filters(self) -> None:
        all_adapters = self.registry.list_adapters()
        self.assertGreaterEqual(len(all_adapters), 8)

        tax_adapters = self.registry.list_adapters(category=AdapterCategory.TAX)
        self.assertEqual([a.adapter_id for a in tax_adapters], ["djp-coretax"])

        blocked_adapters = self.registry.list_adapters(risk_level=RiskLevel.BLOCKED_HUMAN_ONLY)
        self.assertEqual([a.adapter_id for a in blocked_adapters], ["djp-coretax"])

    def test_load_custom_json_adapter_from_repo(self) -> None:
        json_path = self.root / "adapters" / "local-koperasi-dashboard.json"
        spec = self.registry.load_json_file(json_path)
        self.assertEqual(spec.adapter_id, "local-koperasi-dashboard")
        self.assertIn("localhost", spec.allowed_domains)
        fetched = self.registry.get("local-koperasi-dashboard")
        self.assertEqual(fetched.actions[0].name, "fetch_daily_cashbook")

    def test_export_opencli_and_mcp_schemas(self) -> None:
        bpjs = self.registry.get("bpjs-sipp")
        manifest = export_opencli_manifest(bpjs)
        self.assertEqual(manifest["id"], "bpjs-sipp")
        self.assertEqual(manifest["allowedDomains"], ["*.bpjsketenagakerjaan.go.id"])
        self.assertEqual(len(manifest["commands"]), 3)

        mcp_doc = export_mcp_tools(bpjs)
        self.assertEqual(mcp_doc["server"], "opencli-bpjs-sipp")
        tool_names = [t["name"] for t in mcp_doc["tools"]]
        self.assertIn("bpjs_sipp__fetch_iuran_summary", tool_names)
        self.assertTrue(mcp_doc["tools"][0]["annotations"]["readOnlyHint"])

    def test_typescript_starter_files_present_and_consistent(self) -> None:
        required_ts = [
            self.root / "package.json",
            self.root / "tsconfig.json",
            self.root / "src" / "lib" / "types.ts",
            self.root / "src" / "lib" / "adapters.ts",
            self.root / "src" / "lib" / "safety.ts",
            self.root / "src" / "app" / "page.tsx",
        ]
        for path in required_ts:
            self.assertTrue(path.exists(), f"Missing TS/Next.js file: {path}")

        ts_adapters = (self.root / "src" / "lib" / "adapters.ts").read_text(encoding="utf-8")
        for expected_id in ("djp-coretax", "bpjs-sipp", "oss-rba", "lpse-spse", "bi-kurs"):
            self.assertIn(expected_id, ts_adapters)


if __name__ == "__main__":
    unittest.main()
