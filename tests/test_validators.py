import unittest

from indonesian_opencli_adapters.models import (
    ActionSpec,
    AdapterCategory,
    AdapterSpec,
    AuthMode,
    ParamSpec,
    RiskLevel,
    StepSpec,
)
from indonesian_opencli_adapters.validators import (
    validate_adapter_spec,
    validate_billing_code,
    validate_currency_code,
    validate_iso_date,
    validate_kbli,
    validate_nib,
    validate_nik,
    validate_npwp,
    validate_param_value,
    validate_period,
    validate_positive_idr,
    validate_safe_url,
)


class ValidatorTests(unittest.TestCase):
    def test_npwp_15_and_16_digits(self) -> None:
        ok15, val15 = validate_npwp("01.234.567.8-901.000")
        self.assertTrue(ok15)
        self.assertEqual(val15, "012345678901000")

        ok16, val16 = validate_npwp("3174011508950002")
        self.assertTrue(ok16)
        self.assertEqual(val16, "3174011508950002")

        self.assertFalse(validate_npwp("12345")[0])
        self.assertFalse(validate_npwp("000000000000000")[0])
        self.assertFalse(validate_npwp("1111111111111111")[0])

    def test_nik_and_nib_and_kbli(self) -> None:
        # Male DOB 15-08-95
        self.assertTrue(validate_nik("3174011508950002")[0])
        # Female DOB 15-08-95 (day 15 + 40 = 55)
        self.assertTrue(validate_nik("3174015508950002")[0])
        # Leap day Feb 29 valid
        self.assertTrue(validate_nik("3174012902000001")[0])
        # Invalid province, repeated digits, invalid month/day
        self.assertFalse(validate_nik("0074011508950002")[0])
        self.assertFalse(validate_nik("1111111111111111")[0])
        self.assertFalse(validate_nik("3174011513950002")[0])
        self.assertFalse(validate_nik("3174013201950002")[0])
        self.assertFalse(validate_nik("1234")[0])

        self.assertTrue(validate_nib("1234567890123")[0])
        self.assertFalse(validate_nib("1111111111111")[0])
        self.assertFalse(validate_nib("123456789012")[0])

        self.assertTrue(validate_kbli("62019")[0])
        self.assertFalse(validate_kbli("6201")[0])

    def test_period_date_billing_idr_currency(self) -> None:
        self.assertTrue(validate_period("2026-11")[0])
        self.assertFalse(validate_period("2026-13")[0])

        self.assertTrue(validate_iso_date("2026-12-16")[0])
        self.assertTrue(validate_iso_date("2024-02-29")[0])
        self.assertFalse(validate_iso_date("2026-02-31")[0])
        self.assertFalse(validate_iso_date("2025-02-29")[0])
        self.assertFalse(validate_iso_date("2026-00-10")[0])

        self.assertTrue(validate_billing_code("021948571234567")[0])
        self.assertFalse(validate_billing_code("123")[0])

        ok_idr, amt = validate_positive_idr("Rp 2.500.000")
        self.assertTrue(ok_idr)
        self.assertEqual(amt, "2500000")
        self.assertEqual(validate_positive_idr("IDR 1,500,000"), (True, "1500000"))
        self.assertEqual(validate_positive_idr("2500000"), (True, "2500000"))
        # Strict rejections for negative, decimal, zero, and garbage
        self.assertFalse(validate_positive_idr("0")[0])
        self.assertFalse(validate_positive_idr("-500000")[0])
        self.assertFalse(validate_positive_idr("1500.50")[0])
        self.assertFalse(validate_positive_idr("1500,50")[0])
        self.assertFalse(validate_positive_idr("abc123")[0])

        ok_ccy, ccy = validate_currency_code("usd")
        self.assertTrue(ok_ccy)
        self.assertEqual(ccy, "USD")

    def test_safe_url_allowlist_and_schemes(self) -> None:
        self.assertTrue(
            validate_safe_url("https://coretaxdjp.pajak.go.id/ebilling", ("*.pajak.go.id",))[0]
        )
        self.assertTrue(
            validate_safe_url("https://pajak.go.id/login", ("*.pajak.go.id",))[0]
        )
        self.assertFalse(
            validate_safe_url("http://coretaxdjp.pajak.go.id/ebilling", ("*.pajak.go.id",))[0]
        )
        self.assertFalse(
            validate_safe_url("https://evil-pajak.go.id.attacker.test/", ("*.pajak.go.id",))[0]
        )
        self.assertFalse(
            validate_safe_url("https://user:pass@coretaxdjp.pajak.go.id/", ("*.pajak.go.id",))[0]
        )
        self.assertTrue(
            validate_safe_url("http://localhost:3005/kas/harian", ("localhost", "127.0.0.1"))[0]
        )

    def test_validate_adapter_spec_catches_internal_bugs(self) -> None:
        bad = AdapterSpec(
            adapter_id="bad-spec",
            name="Bad Spec",
            portal_name="Test",
            category=AdapterCategory.TAX,
            base_url="https://demo.pajak.go.id",
            allowed_domains=("*.pajak.go.id",),
            auth_mode=AuthMode.PUBLIC_PORTAL,
            rate_limit_rpm=10,
            description="Test",
            actions=(
                ActionSpec(
                    name="broken",
                    summary="Broken action",
                    target_path="/test",
                    risk_level=RiskLevel.DRAFT_WRITE,
                    requires_confirmation=False,
                    params=(ParamSpec(name="period", param_type="period", description="Period"),),
                    steps=(
                        StepSpec(order=2, tool="browser_fill", description="Missing placeholder", value_template="{ghost}"),
                        StepSpec(order=1, tool="browser_bogus", description="Out of order & invalid tool"),
                    ),
                ),
            ),
        )
        issues = validate_adapter_spec(bad)
        joined = " | ".join(issues)
        self.assertIn("requires_confirmation=True", joined)
        self.assertIn("{ghost}", joined)
        self.assertIn("strictly greater", joined)
        self.assertIn("browser_bogus", joined)

    def test_text_control_characters_blocked(self) -> None:
        self.assertFalse(validate_param_value("text", "hello\nworld")[0])
        self.assertFalse(validate_param_value("text", "x" * 201)[0])
        self.assertTrue(validate_param_value("text", "pengembangan aplikasi")[0])


if __name__ == "__main__":
    unittest.main()
