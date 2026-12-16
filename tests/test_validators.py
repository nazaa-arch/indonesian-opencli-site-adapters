import unittest

from indonesian_opencli_adapters.validators import (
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

        bad_len, _ = validate_npwp("12345")
        self.assertFalse(bad_len)

        bad_rep, _ = validate_npwp("000000000000000")
        self.assertFalse(bad_rep)

    def test_nik_and_nib_and_kbli(self) -> None:
        self.assertTrue(validate_nik("3174011508950002")[0])
        self.assertFalse(validate_nik("0074011508950002")[0])
        self.assertFalse(validate_nik("1234")[0])

        self.assertTrue(validate_nib("1234567890123")[0])
        self.assertFalse(validate_nib("123456789012")[0])

        self.assertTrue(validate_kbli("62019")[0])
        self.assertFalse(validate_kbli("6201")[0])

    def test_period_date_billing_idr_currency(self) -> None:
        self.assertTrue(validate_period("2026-11")[0])
        self.assertFalse(validate_period("2026-13")[0])
        self.assertTrue(validate_iso_date("2026-12-16")[0])
        self.assertFalse(validate_iso_date("2026-00-10")[0])

        self.assertTrue(validate_billing_code("021948571234567")[0])
        self.assertFalse(validate_billing_code("123")[0])

        ok_idr, amt = validate_positive_idr("Rp 2.500.000")
        self.assertTrue(ok_idr)
        self.assertEqual(amt, "2500000")
        self.assertFalse(validate_positive_idr("0")[0])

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

    def test_text_control_characters_blocked(self) -> None:
        self.assertFalse(validate_param_value("text", "hello\nworld")[0])
        self.assertFalse(validate_param_value("text", "x" * 201)[0])
        self.assertTrue(validate_param_value("text", "pengembangan aplikasi")[0])


if __name__ == "__main__":
    unittest.main()
