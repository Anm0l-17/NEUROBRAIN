import json
import tempfile
import unittest
from pathlib import Path

from neurobrain.capture import Capture, CaptureLoop
from neurobrain.consent import BUILTIN_DENY, Consent
from neurobrain.core import MemoryError

NOTES = "com.example.fixture.notes"
VAULT = "com.example.fixture.vault"
BROWSER = "com.example.fixture.browser"


class ConsentTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "consent.json"

    def load(self, content):
        self.path.write_text(content, encoding="utf-8")
        return Consent.load(self.path)

    def test_only_listed_apps_are_allowed(self):
        consent = self.load(json.dumps({"allow": [NOTES]}))
        self.assertTrue(consent.allows(NOTES, "Lab Kettle Schedule"))
        self.assertFalse(consent.allows(BROWSER, "Harbor rates"))

    def test_deny_beats_allow(self):
        consent = self.load(json.dumps({"allow": [VAULT], "deny": [VAULT]}))
        self.assertFalse(consent.allows(VAULT, "Vault Fixture"))

    def test_builtin_deny_beats_allow_in_any_case(self):
        consent = Consent(allow=[b.upper() for b in BUILTIN_DENY])
        for bundle in BUILTIN_DENY:
            with self.subTest(bundle=bundle):
                self.assertFalse(consent.allows(bundle, "Window"))
        consent = Consent(allow=[" Com.Example.Fixture.Vault "], deny=[VAULT])
        self.assertFalse(consent.allows(VAULT, "Vault Fixture"))

    def test_private_and_banking_titles_are_refused(self):
        consent = Consent(allow=[BROWSER])
        for title in (
            "Rates - Private",
            "New Tab (Incognito)",
            "PRIVATE BROWSING",
            "Fixture NetBanking",
            "Fixture Bank - Accounts",
            "\uff42\uff41\uff4e\uff4b statement",
            "Fixture ba\u200bnk",
            "PR\u0130VATE browsing",
        ):
            with self.subTest(title=title):
                self.assertFalse(consent.allows(BROWSER, title))

    def test_unidentified_window_is_refused(self):
        consent = Consent(allow=[NOTES, "", "  "])
        self.assertFalse(consent.allows("", "Lab Kettle Schedule"))
        self.assertFalse(consent.allows(NOTES, "  "))
        self.assertFalse(consent.allows(NOTES, "\u200b"))
        self.assertFalse(consent.allows(NOTES, None))
        self.assertFalse(consent.allows(None, "Lab Kettle Schedule"))

    def test_missing_file_allows_nothing(self):
        consent = Consent.load(self.path)
        self.assertFalse(consent.allows(NOTES, "Lab Kettle Schedule"))
        self.assertFalse(self.path.exists())

    def test_malformed_file_raises(self):
        for content in (
            "",
            "not json",
            "[]",
            '{"allow": "com.apple.Notes"}',
            '{"allow": [1]}',
            '{"allow": [], "denny": []}',
            '{"allow": ["a"], "deny": ["a"], "deny": []}',
        ):
            with self.subTest(content=content), self.assertRaises(MemoryError):
                self.load(content)
        self.path.write_bytes(b"\xff")
        with self.assertRaises(MemoryError):
            Consent.load(self.path)
        with self.assertRaises(MemoryError):
            Consent.load(self.path.parent)

    def test_refused_capture_leaves_nothing_in_the_loop(self):
        saved = []
        loop = CaptureLoop(
            lambda: Capture(VAULT, 1, "Vault Fixture", "PIN 4821"),
            saved.append,
            consent=lambda: Consent(allow=[VAULT], deny=[VAULT]),
            clock=lambda: 0.0,
        )
        self.assertFalse(loop.tick())
        self.assertEqual(loop.drain(), 0)
        self.assertEqual((list(loop.queue), loop.last_hash, saved), ([], {}, []))


if __name__ == "__main__":
    unittest.main()
