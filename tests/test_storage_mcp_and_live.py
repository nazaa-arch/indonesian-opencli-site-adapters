import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from indonesian_opencli_adapters.cli import main
from indonesian_opencli_adapters.live_fetcher import LivePublicPortalFetcher
from indonesian_opencli_adapters.mcp_server import AdapterMCPServer
from indonesian_opencli_adapters.models import AuditEntry
from indonesian_opencli_adapters.registry import get_default_registry
from indonesian_opencli_adapters.storage import AuditLogger, PersistentRateLimiter


BI_SAMPLE_HTML = """
<table class="kurs-transaksi">
  <tr><th>Mata Uang</th><th>Nilai</th><th>Kurs Jual</th><th>Kurs Beli</th></tr>
  <tr><td>USD</td><td>1</td><td>16.080,00</td><td>15.920,00</td></tr>
  <tr><td>SGD</td><td>1</td><td>11.950,50</td><td>11.830,50</td></tr>
</table>
"""

LPSE_SAMPLE_HTML = """
<table id="tbllelang">
  <tr><th>Kode Paket</th><th>Nama Paket</th><th>Instansi</th><th>HPS</th><th>Tahap</th></tr>
  <tr><td>4821903</td><td>Pengembangan Aplikasi Sistem Informasi</td><td>Komdigi</td><td>Rp 450.000.000</td><td>Pengumuman</td></tr>
  <tr><td>4821999</td><td>Pengadaan Alat Tulis Kantor</td><td>BPK</td><td>Rp 50.000.000</td><td>Selesai</td></tr>
</table>
"""


class StorageMcpAndLiveTests(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = get_default_registry()

    def test_persistent_rate_limiter_across_instances(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "rl.db"
            l1 = PersistentRateLimiter(db_path, window_seconds=60.0)
            l2 = PersistentRateLimiter(db_path, window_seconds=60.0)
            self.assertEqual(l1.check_and_record("bi-kurs", 2, now=1000.0), (True, 1))
            self.assertEqual(l2.check_and_record("bi-kurs", 2, now=1010.0), (True, 0))
            self.assertEqual(l1.check_and_record("bi-kurs", 2, now=1020.0), (False, 0))
            # At t=1061.0, t=1000.0 expired while t=1010.0 is still in window -> 1 slot left (rem=0 after record)
            self.assertEqual(l2.check_and_record("bi-kurs", 2, now=1061.0), (True, 0))
            # At t=1071.0, t=1010.0 expired while t=1061.0 remains -> 1 slot left (rem=0 after record)
            self.assertEqual(l1.check_and_record("bi-kurs", 2, now=1071.0), (True, 0))
            # At t=1200.0, all previous hits expired -> full quota minus 1 (rem=1)
            self.assertEqual(l2.check_and_record("bi-kurs", 2, now=1200.0), (True, 1))

    def test_audit_logger_hash_chain_and_tamper_detection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "audit.jsonl"
            logger = AuditLogger(log_path)
            logger.append(
                AuditEntry("2026-12-31T00:00:00+00:00", "bi-kurs", "get_exchange_rate", "cli", "ALLOWED", "ok")
            )
            logger.append(
                AuditEntry("2026-12-31T00:01:00+00:00", "lpse-spse", "search_tenders", "cli", "ALLOWED", "ok")
            )
            self.assertTrue(logger.verify_chain()[0])

            # Tamper with line 1
            lines = log_path.read_text(encoding="utf-8").splitlines()
            first = json.loads(lines[0])
            first["decision_status"] = "FORGED"
            lines[0] = json.dumps(first)
            log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            ok, msg = logger.verify_chain()
            self.assertFalse(ok)
            self.assertIn("mismatch", msg.lower())

    def test_live_public_fetcher_parses_bi_and_lpse_and_blocks_private(self) -> None:
        def mock_get(url: str) -> str:
            if "bi.go.id" in url:
                return BI_SAMPLE_HTML
            return LPSE_SAMPLE_HTML

        fetcher = LivePublicPortalFetcher(http_getter=mock_get)
        bi_res, _ = fetcher.fetch(
            self.registry.get("bi-kurs"),
            "get_exchange_rate",
            {"currency": "USD", "date": "2026-12-16"},
        )
        self.assertTrue(bi_res["fetched"])
        self.assertTrue(bi_res["data"]["found"])
        self.assertEqual(bi_res["data"]["kurs_jual_idr"], 16080.0)
        self.assertEqual(bi_res["data"]["kurs_beli_idr"], 15920.0)
        self.assertEqual(bi_res["data"]["kurs_tengah_idr"], 16000.0)

        lpse_res, _ = fetcher.fetch(
            self.registry.get("lpse-spse"),
            "search_tenders",
            {"keyword": "aplikasi"},
        )
        self.assertTrue(lpse_res["fetched"])
        self.assertEqual(lpse_res["data"]["count"], 1)
        self.assertEqual(lpse_res["data"]["tenders"][0]["tender_id"], "4821903")

        with self.assertRaises(PermissionError):
            fetcher.fetch(
                self.registry.get("djp-coretax"),
                "check_ebilling_status",
                {"npwp": "0123456789012345", "billing_code": "021948571234567"},
            )

    def test_mcp_server_protocol_and_zero_pii_leak(self) -> None:
        server = AdapterMCPServer(
            self.registry,
            allow_live_public=True,
            http_getter=lambda _url: BI_SAMPLE_HTML,
        )
        init_resp = server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        self.assertEqual(init_resp["result"]["serverInfo"]["version"], "2.0.0")
        self.assertIsNone(server.handle_request({"jsonrpc": "2.0", "method": "notifications/initialized"}))

        list_resp = server.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = [t["name"] for t in list_resp["result"]["tools"]]
        self.assertIn("id_opencli__redact_pii", names)
        self.assertIn("bpjs_sipp__check_tk_eligibility", names)
        self.assertIn("djp_coretax__submit_spt_esign", names)

        # Redact tool
        red_resp = server.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "id_opencli__redact_pii", "arguments": {"text": "NIK 3174011508950002"}},
            }
        )
        self.assertNotIn("3174011508950002", red_resp["result"]["content"][0]["text"])

        # Sensitive NIK check must never leak raw NIK in MCP response
        bpjs_resp = server.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "bpjs_sipp__check_tk_eligibility",
                    "arguments": {"nik": "3174011508950002"},
                },
            }
        )
        self.assertFalse(bpjs_resp["result"]["isError"])
        self.assertNotIn("3174011508950002", bpjs_resp["result"]["content"][0]["text"])

        # Blocked action returns isError=True
        blk_resp = server.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {
                    "name": "djp_coretax__submit_spt_esign",
                    "arguments": {"npwp": "0123456789012345", "confirm": True, "execute": True},
                },
            }
        )
        self.assertTrue(blk_resp["result"]["isError"])

    def test_cli_persistent_rate_limit_and_audit_log(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = str(Path(tmp) / "rl.db")
            log_path = str(Path(tmp) / "audit.jsonl")

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = main(
                    [
                        "--rate-limit-db",
                        db_path,
                        "--audit-log",
                        log_path,
                        "simulate",
                        "bpjs-sipp",
                        "check_tk_eligibility",
                        "--param",
                        "nik=3174011508950002",
                    ]
                )
            self.assertEqual(code, 0)
            self.assertNotIn("3174011508950002", buf.getvalue())
            ok, msg = AuditLogger(log_path).verify_chain()
            self.assertTrue(ok, msg)


if __name__ == "__main__":
    unittest.main()
