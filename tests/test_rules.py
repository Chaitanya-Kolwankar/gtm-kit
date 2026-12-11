import unittest

from gtm_kit.core.config import ConfigError, load_client
from gtm_kit.score import routing, rules


class RulesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load_client("demo")

    def test_regulated_dach_no_page_hiring(self):
        a = {"domain": "x.de", "industry_guess": "fintech", "country_guess": "DE", "has_page": 0,
             "hiring_signal": 1, "signal_text": "CISO"}
        score, reasons = rules.score_account(self.cfg, a)
        self.assertEqual(score, 3 + 3 + 2 + 5)
        self.assertIn("(+5)", reasons[0])  # strongest reason first
        self.assertTrue(all("(" in r for r in reasons))  # every point has a reason

    def test_default_industry_page_present_other_market_fetch_error(self):
        a = {"domain": "x.se", "industry_guess": "saas", "country_guess": "SE", "has_page": 1,
             "hiring_signal": 0, "fetch_error": "HTTP 403"}
        score, reasons = rules.score_account(self.cfg, a)
        self.assertEqual(score, 2 + 1 - 1)
        self.assertEqual(len(reasons), 3)

    def test_routing_country_map(self):
        self.assertEqual(routing.assign(self.cfg, {"domain": "a.de", "country_guess": "DE"}), "Rep A (DACH)")
        self.assertEqual(routing.assign(self.cfg, {"domain": "a.nl", "country_guess": "NL"}), "Rep B (Rest of Europe)")
        self.assertEqual(routing.assign(self.cfg, {"domain": "a.com", "country_guess": None}), "Unassigned")

    def test_routing_round_robin_is_stable(self):
        self.cfg.data["routing"] = {"mode": "round_robin", "owners": ["R1", "R2"]}
        try:
            a = {"domain": "stable.example"}
            self.assertEqual(routing.assign(self.cfg, a), routing.assign(self.cfg, a))
            self.assertIn(routing.assign(self.cfg, a), ["R1", "R2"])
        finally:
            self.cfg.data["routing"] = load_client("demo").data["routing"]

    def test_unknown_client_is_a_clear_error(self):
        with self.assertRaises(ConfigError) as cm:
            load_client("does-not-exist")
        self.assertIn("not found", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
