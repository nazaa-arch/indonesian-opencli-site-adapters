import unittest

from indonesian_opencli_adapters.redactor import PIIRedactor


class RedactorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.redactor = PIIRedactor()

    def test_redacts_indonesian_identifiers_and_contacts(self) -> None:
        sample = (
            "NIK 3174011508950002 NPWP 01.234.567.8-901.000 "
            "HP +6281234567890 email budi.santoso@example.co.id"
        )
        redacted = self.redactor.redact_text(sample)
        self.assertNotIn("3174011508950002", redacted)
        self.assertNotIn("01.234.567.8-901.000", redacted)
        self.assertNotIn("6281234567890", redacted)
        self.assertNotIn("budi.santoso@example.co.id", redacted)
        self.assertIn("b***@example.co.id", redacted)

    def test_redacts_tokens_and_cookies(self) -> None:
        sample = "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9abc; Cookie=session_abc12345"
        redacted = self.redactor.redact_text(sample)
        self.assertNotIn("eyJhbGciOiJIUzI1NiJ9abc", redacted)
        self.assertNotIn("session_abc12345", redacted)
        self.assertIn("[REDACTED_TOKEN]", redacted)
        self.assertIn("[REDACTED_SECRET]", redacted)

    def test_redacts_nested_dict_structures(self) -> None:
        payload = {
            "npwp": "0123456789012345",
            "session_token": "super-secret-value",
            "items": [{"nik": "3174011508950002", "amount": 100000}],
        }
        redacted = self.redactor.redact_dict(payload)
        self.assertNotEqual(redacted["npwp"], "0123456789012345")
        self.assertEqual(redacted["session_token"], "[REDACTED_SECRET]")
        self.assertNotEqual(redacted["items"][0]["nik"], "3174011508950002")
        self.assertEqual(redacted["items"][0]["amount"], 100000)


if __name__ == "__main__":
    unittest.main()
