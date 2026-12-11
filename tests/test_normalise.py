import unittest

from gtm_kit.core.normalise import dedupe, domain_from_email, is_free_mail, normalise_domain, valid_email


class NormaliseTests(unittest.TestCase):
    def test_normalise_domain(self):
        cases = {"example.de": "example.de", "www.example.de": "example.de", "https://example.io": "example.io",
                 "example.com/en/about/": "example.com", "  Example.COM ": "example.com",
                 "http://www.Example.com:8080/x?y=1#z": "example.com", "": "", "   ": "", None: ""}
        for raw, want in cases.items():
            self.assertEqual(normalise_domain(raw), want, raw)

    def test_dedupe_keeps_first_and_counts_rows(self):
        out, rows_in = dedupe(["a.com", "", "www.a.com", "https://b.io/x", "b.io", "c.de"])
        self.assertEqual([d for d, _ in out], ["a.com", "b.io", "c.de"])
        self.assertEqual(rows_in, 5)  # blank rows are not counted

    def test_email_helpers(self):
        self.assertTrue(valid_email("jane@candis.io"))
        self.assertFalse(valid_email("not-an-email"))
        self.assertEqual(domain_from_email("Jane@WWW.Candis.io"), "candis.io")
        self.assertTrue(is_free_mail("gmail.com"))
        self.assertFalse(is_free_mail("candis.io"))


if __name__ == "__main__":
    unittest.main()
