"""Brief check: deterministic layer (unsupported numbers and names, banned words, placeholder, length)."""
import unittest

from gtm_kit.core.config import load_client
from gtm_kit.research import brief_check

ACCT = {"domain": "acme-sec.example", "name": "Acme Security", "description": "Cloud security tooling from Berlin",
        "source_text": "Acme Security builds cloud security tooling in Berlin. We are hiring a CISO.",
        "industry_guess": "saas", "country_guess": "DE", "signal_text": "CISO", "score": 12,
        "score_reasons": "hiring for security/compliance roles: CISO (+5)", "why_now": "Hiring a CISO."}
EMAIL = "Hi {first name},\n\nI saw Acme Security is hiring a CISO in Berlin. ISO 27001 may help.\n\nBest,\n[AE name], [Client]"


def make(**over):
    b = {"reasoning": "Acme Security is hiring a CISO, so ISO 27001 may matter.",
         "talking_points": ["Cloud security tooling from Berlin", "Hiring a CISO", "NIS2 may apply"],
         "proposal_draft": EMAIL}
    b.update(over)
    return b


class BriefCheckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load_client("demo")

    def check(self, **over):
        return brief_check.deterministic(self.cfg, ACCT, make(**over))

    def test_clean_brief_passes(self):
        self.assertEqual(self.check(), [])

    def test_unsupported_number_fails(self):
        p = self.check(reasoning="Acme Security has 250 employees and is hiring a CISO.")
        self.assertIn("number not in source: 250", p)

    def test_number_in_source_or_framework_is_fine(self):
        self.assertEqual(self.check(reasoning="Score 12 and ISO 27001 and SOC 2 may matter."), [])

    def test_unsupported_name_fails(self):
        p = self.check(talking_points=["Their customer Globex signed last week", "Hiring a CISO", "NIS2 may apply"])
        self.assertIn("name not in source: Globex", p)

    def test_banned_word_caught(self):
        p = self.check(reasoning="A seamless, game-changing fit for Acme Security.")
        self.assertIn("banned word: seamless", p)
        self.assertIn("banned word: game-changing", p)

    def test_missing_placeholder_and_long_email(self):
        p = self.check(proposal_draft="Hi {first name},\n\n" + "word " * 200 + "\n\nBest, Sam")
        self.assertIn("missing placeholder: [AE name]", p)
        self.assertTrue(any(x.startswith("email too long") for x in p))

    def test_mock_brief_passes_check_one(self):
        from gtm_kit.core import llm
        brief = {"reasoning": "[mock LLM] placeholder for reasoning",
                 "talking_points": ["[mock LLM] placeholder for talking_points"] * 3,
                 "proposal_draft": llm._mock_value({"type": "string"}, "proposal_draft")}
        self.assertEqual(brief_check.deterministic(self.cfg, ACCT, brief), [])


if __name__ == "__main__":
    unittest.main()
