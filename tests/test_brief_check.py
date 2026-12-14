"""Brief check: deterministic layer (unsupported numbers and names, banned words, placeholder, length)."""
import json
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

    def test_stoplist_words_do_not_fire(self):
        p = self.check(
            reasoning="Acme Security serves German OEM and Tier 1 suppliers across Europe and Germany.",
            talking_points=["As an Account Executive I see DACH and Nordics fintech in March", "Hiring a CISO", "NIS2 may apply"])
        self.assertEqual([x for x in p if x.startswith("name not")], [])

    def test_invented_person_name_still_fails(self):
        p = self.check(reasoning="We spoke with Laura Meyer about the German market.")
        self.assertIn("name not in source: Laura Meyer", p)

    def test_unsupported_claim_threshold(self):
        from unittest import mock
        claims = ["unsupported claim: a"]
        with mock.patch.object(brief_check, "llm_check", return_value=claims), \
                mock.patch("gtm_kit.core.llm.is_mock", return_value=False), \
                mock.patch.object(brief_check, "load_brief", return_value=make()):
            self.assertEqual(brief_check.check_one(self.cfg, ACCT)["status"], "pass")
        with mock.patch.object(brief_check, "llm_check", return_value=claims * 2), \
                mock.patch("gtm_kit.core.llm.is_mock", return_value=False), \
                mock.patch.object(brief_check, "load_brief", return_value=make()):
            self.assertEqual(brief_check.check_one(self.cfg, ACCT)["status"], "fail")


class PromptAndCareersTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load_client("demo")

    def test_brief_prompt_has_placeholders_banned_words_and_no_contact(self):
        from gtm_kit.research import brief
        a = dict(ACCT, contact_name="Laura Meyer (mock)", contact_email="x.mock@y.invalid")
        prompt = brief.build_prompt(self.cfg, a)
        self.assertIn("Hi {first name},", prompt)
        self.assertIn(self.cfg["seller"]["signoff"], prompt)
        self.assertIn("unlock", prompt)
        self.assertNotIn("Laura", prompt)
        self.assertNotIn("mock", prompt)

    def test_careers_exclude_and_phrases(self):
        from gtm_kit.sources import careers
        legal = "<html><body><li>Labor Law & Compliance Counsel</li></body></html>"
        self.assertIsNone(careers._match(self.cfg, legal))
        good = "<html><body><li>Security Compliance Specialist</li></body></html>"
        self.assertIn("security compliance", careers._match(self.cfg, good).lower())


if __name__ == "__main__":
    unittest.main()


def _demo_cfg():
    return load_client("demo")


class StyleRetryTest(unittest.TestCase):
    """A brief with a banned word or no signoff is regenerated once; a clean retry is kept."""

    def test_regenerates_once_on_banned_word(self):
        from unittest import mock
        from gtm_kit.research import brief
        cfg = _demo_cfg()
        signoff = cfg["seller"]["signoff"]
        good = {"likely_items": cfg["brief"]["offer_items"][:1], "reasoning": "r", "talking_points": ["a", "b", "c"],
                "proposal_draft": f"Hi {{first name}},\nShort note.\n{signoff}"}
        bad = dict(good, proposal_draft=f"Hi {{first name}},\nLet us unlock growth.\n{signoff}")
        replies = iter([json.dumps(bad), json.dumps(good)])
        with mock.patch("gtm_kit.core.llm.ask", side_effect=lambda *a, **k: next(replies)):
            out = brief.get_brief(cfg, {"domain": "x.com", "name": "X"})
        self.assertEqual(out["proposal_draft"], good["proposal_draft"])

    def test_keeps_answer_when_retry_still_breaks_rule(self):
        from unittest import mock
        from gtm_kit.research import brief
        cfg = _demo_cfg()
        signoff = cfg["seller"]["signoff"]
        bad = {"likely_items": cfg["brief"]["offer_items"][:1], "reasoning": "r", "talking_points": ["a", "b", "c"],
               "proposal_draft": f"Hi {{first name}},\nunlock it.\n{signoff}"}
        with mock.patch("gtm_kit.core.llm.ask", return_value=json.dumps(bad)):
            out = brief.get_brief(cfg, {"domain": "x.com", "name": "X"})
        self.assertIsNotNone(out)
