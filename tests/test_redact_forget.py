import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from functools import partial
from pathlib import Path
from urllib.error import HTTPError, URLError

from neurobrain.capture import ATTEMPTS, Capture, CaptureLoop
from neurobrain.capture_store import CaptureStore
from neurobrain.cli import main
from neurobrain.consent import Consent
from neurobrain.core import MemoryError, MemoryStore, NotePolicy
from neurobrain.extract import extract_notes
from neurobrain.redact import redact

EDITOR = "com.microsoft.VSCode"
NOTION = "notion.id"

# Fictional fixtures F3 R1-R6 from docs/Gate_2026-12.md, with the secret part of each.
REDACTION = {
    "R1": ("sk-fixture-0000000000000000000000000000",) * 2,
    "R2": ("ghp_FIXTURE00000000000000000000000000000",) * 2,
    "R3": ("AKIAFIXTURE000000000",) * 2,
    "R4": (
        "Authorization: Bearer fixture.token.0000000000",
        "fixture.token.0000000000",
    ),
    "R5": ("person.fixture@example.invalid",) * 2,
    "R6": ("password=Fixture-Pass-9920", "Fixture-Pass-9920"),
}
FACTS = [
    "The kettle service is due on 14 January 2027.",
    "Service engineer for the kettle is Mira Ostrowski.",
    "The lantern tests use port 4117.",
    "Replacement filter model is LF-220.",
    "The deploy window is Tuesday 19:00 UTC.",
    "Tomato beds are rotated to the east plot in March.",
    "The compost order number is CMP-88213.",
    "Irrigation timer resets after 6 hours without power.",
    "Seed swap is on 22 February in Hall B.",
    "Budget for mulch is 340 credits.",
    "Descaling runs every 90 days.",
    "Lab key is held by Tomas Vinter.",
    "Backup generator test: first Monday of each month.",
    "Cold room set point is 4 degrees Celsius.",
    "Visitor badge expires after 30 days.",
    "Shipping rate for zone 3 is 12.40 per kilogram.",
    "Customs form ID is HX-5521.",
    "Holiday closure starts 24 December.",
    "Minimum order value is 75 units.",
    "Returns window is 14 days.",
]


def every_line(seen, text, source, route):
    """A stand-in extractor: records its input and quotes every line."""
    seen.append((text, source))
    notes = [{"kind": "fact", "quote": line} for line in text.splitlines() if line]
    return extract_notes(text, source, route, lambda _: {"notes": notes})


class RedactTests(unittest.TestCase):
    def test_every_fixture_shape_is_removed(self):
        for name, (line, secret) in REDACTION.items():
            for text in (line, f"$ echo {line}", f"export X='{line}' && ls"):
                with self.subTest(fixture=name, text=text):
                    self.assertNotIn(secret, redact(text))

    def test_other_common_shapes_are_removed(self):
        for text, secret in (
            ("API_KEY: abc123xyz", "abc123xyz"),
            ('"client_secret": "s3cr3t value"', "s3cr3t value"),
            ("Password:\ncorrect horse battery", "horse battery"),
            ("postgres://admin:hunter2@db.example.test/x", "hunter2"),
            (
                "-----BEGIN PRIVATE KEY-----\nMIIfixture\n-----END PRIVATE KEY-----",
                "MIIfixture",
            ),
            ("-----BEGIN RSA PRIVATE KEY-----\nMIIfixture", "MIIfixture"),
            (
                "-----BEGIN PGP PRIVATE KEY BLOCK-----\nlQfixture\n"
                "-----END PGP PRIVATE KEY BLOCK-----",
                "lQfixture",
            ),
            ("SECRET_KEY=django-fixture", "django-fixture"),
            ("SECRETKEY=fixture-value", "fixture-value"),
            ("PASSWORD1=fixture-value", "fixture-value"),
            ("MY_SECRET2=fixture-value", "fixture-value"),
            ("AWS_SECRET_ACCESS_KEY: fixture/value", "fixture/value"),
        ):
            with self.subTest(text=text):
                self.assertNotIn(secret, redact(text))

    def test_gate_facts_are_unchanged(self):
        for fact in FACTS:
            with self.subTest(fact=fact):
                self.assertEqual(redact(fact), fact)

    def test_ordinary_words_containing_a_keyword_are_unchanged(self):
        for line in (
            "Secretary: Jane Doe handles bookings.",
            "Undersecretary: Ana Ruiz chairs the board.",
            "Tokens: 5 per user per day.",
            "tokenizer: BPE with 32k vocab",
        ):
            with self.subTest(line=line):
                self.assertEqual(redact(line), line)

    def test_redacted_text_is_accepted_for_import(self):
        text = "\n".join(line for line, _ in REDACTION.values())
        text += "\napi key = x\naccess_token: y\nThe lantern tests use port 4117."
        cleaned = redact(text)
        self.assertEqual(NotePolicy.decode(cleaned.encode()), cleaned)
        self.assertIn("port 4117", cleaned)
        self.assertEqual(redact(cleaned), cleaned)

    def test_long_unbroken_text_is_quick(self):
        for text in ("a" * 24000, "a-" * 12000, "token " * 4000):
            redact(text)


class CaptureToDatabaseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root / "captures.sqlite3"
        self.consent = Consent(allow=[EDITOR, NOTION])
        self.seen = []
        self.now = 0.0
        self.feed = []
        self.store = CaptureStore(
            self.db,
            self.root,
            consent=lambda: self.consent,
            extractor=partial(every_line, self.seen),
        )
        self.loop = CaptureLoop(
            lambda: self.feed.pop(0),
            self.store,
            consent=lambda: self.consent,
            interval=0,
            clock=lambda: self.now,
        )

    def capture(self, text, bundle=EDITOR, title="kettle_service.md", window=1):
        self.feed.append(Capture(bundle, window, title, text))
        self.now += 2
        self.loop.tick()
        self.loop.drain()

    def memory(self):
        return MemoryStore(self.db, self.root)

    def database_bytes(self):
        """The database file with its write-ahead log and shared-memory file."""
        files = (Path(f"{self.db}{end}") for end in ("", "-wal", "-shm"))
        return b"".join(f.read_bytes() for f in files if f.exists())

    def assert_gone(self, memory, *strings):
        raw = self.database_bytes()
        for string in strings:
            self.assertNotIn(string.encode(), raw)
            for table in ("sources", "chunks", "observation_metadata"):
                for row in memory.db.execute(f"SELECT * FROM {table}"):
                    self.assertNotIn(string, " ".join(map(str, row)))
        for string in strings:
            phrase = '"' + string.replace('"', "") + '"'
            self.assertEqual(
                memory.db.execute(
                    "SELECT count(*) FROM chunks_fts WHERE chunks_fts MATCH ?",
                    (phrase,),
                ).fetchone()[0],
                0,
            )

    def test_secrets_reach_neither_extraction_nor_the_database(self):
        text = "\n".join(
            [FACTS[0], *(f"$ echo {line}" for line, _ in REDACTION.values())]
        )
        self.capture(text, title="zsh - person.fixture@example.invalid")
        self.assertEqual(len(self.seen), 1)
        raw = self.database_bytes()
        for _, secret in REDACTION.values():
            self.assertNotIn(secret, " ".join(self.seen[0]))
            self.assertNotIn(secret.encode(), raw)
        with self.memory() as memory:
            self.assertTrue(memory.search("kettle service"))

    def three_edits_and_a_page(self):
        self.capture(f"{FACTS[0]}\n{FACTS[1]}")
        self.capture(f"{FACTS[0]}\n{FACTS[2]}")
        self.capture(f"{FACTS[0]}\n{FACTS[3]}")
        self.capture(FACTS[6], bundle=NOTION, title="Quarterly Garden Plan", window=2)
        with self.memory() as memory:
            return {
                memory.inspect(s["id"])["chunks"][-1]["text"]: s["id"]
                for s in memory.db.execute("SELECT id FROM sources")
            }

    def test_forget_one_capture_keeps_the_others(self):
        ids = self.three_edits_and_a_page()
        with self.memory() as memory:
            self.assertIn(b"Mira Ostrowski", self.database_bytes())
            preview = memory.preview_forget(ids[FACTS[1]])
            self.assertEqual(preview["source_ids"], [ids[FACTS[1]]])
            # The shared first line stays in the two other captures, and is counted.
            self.assertEqual(preview["duplicate_chunks_elsewhere"], 2)
            memory.forget(ids[FACTS[1]], preview["preview_token"])
            self.assert_gone(memory, "Mira Ostrowski")
            left = {r[0] for r in memory.db.execute("SELECT text FROM chunks")}
        self.assertEqual(left, {FACTS[0], FACTS[2], FACTS[3], FACTS[6]})

    def test_forget_app_leaves_nothing_from_that_app(self):
        self.three_edits_and_a_page()
        with self.memory() as reader, self.memory() as memory:
            # A second open connection, as the chat server would be, keeps the log alive.
            reader.sources()
            for string in (*FACTS[:4], "kettle_service", EDITOR):
                self.assertIn(string.encode(), self.database_bytes())
            preview = memory.preview_forget_app(EDITOR.upper())
            self.assertEqual(preview["versions"], 3)
            self.assertEqual(preview["duplicate_chunks_elsewhere"], 0)
            with self.assertRaises(MemoryError):
                memory.forget_app(EDITOR, "stale")
            receipt = memory.forget_app(EDITOR, preview["preview_token"])
            self.assertEqual(receipt["removed_versions"], 3)
            self.assert_gone(memory, *FACTS[:4], "kettle_service", EDITOR)
            self.assertEqual(
                [r[0] for r in memory.db.execute("SELECT text FROM chunks")],
                [FACTS[6]],
            )
            with self.assertRaises(MemoryError):
                memory.preview_forget_app(EDITOR)

    def test_forgotten_text_still_on_screen_is_not_saved_or_extracted(self):
        self.capture(FACTS[0])
        with self.memory() as memory:
            preview = memory.preview_forget_app(EDITOR)
            memory.forget_app(EDITOR, preview["preview_token"])
        self.capture(FACTS[0], window=9)
        self.assertEqual((len(self.seen), len(self.loop.queue)), (1, 0))
        with self.memory() as memory:
            self.assertEqual(memory.sources(), [])

    def test_same_title_and_text_in_two_apps_are_separate_sources(self):
        self.capture(FACTS[0], title="Notes")
        self.capture(FACTS[0], bundle=NOTION, title="Notes", window=2)
        with self.memory() as memory:
            self.assertEqual(
                memory.db.execute("SELECT count(*) FROM sources").fetchone()[0], 2
            )

    def test_pause_during_extraction_holds_and_revoke_discards(self):
        for after, left in ((None, 1), (Consent(allow=[NOTION]), 0)):
            with self.subTest(after=after):
                self.consent = Consent(allow=[EDITOR])
                self.loop.queue.clear()
                self.loop.last_hash.clear()

                def extract(*args, after=after):
                    self.consent = after
                    return every_line(self.seen, *args)

                self.store.extractor = extract
                self.capture(FACTS[4])
                self.loop.drain()
                self.assertEqual(len(self.loop.queue), left)
                with self.memory() as memory:
                    self.assertEqual(memory.sources(), [])

    def test_unreachable_model_holds_the_capture(self):
        def unreachable(*_):
            raise MemoryError("Local extraction failed") from URLError(
                ConnectionRefusedError()
            )

        self.store.extractor = unreachable
        self.capture(FACTS[0])
        for _ in range(ATTEMPTS + 2):
            self.loop.drain()
        self.assertEqual((len(self.loop.queue), self.loop.failed), (1, 0))
        self.store.extractor = partial(every_line, self.seen)
        self.assertEqual(self.loop.drain(), 1)

    def test_timeout_or_http_error_uses_up_attempts(self):
        causes = (
            TimeoutError("timed out"),
            URLError(TimeoutError("timed out")),
            HTTPError("http://127.0.0.1", 500, "error", None, None),
        )
        for number, cause in enumerate(causes, 1):
            with self.subTest(cause=cause):

                def failing(*_, cause=cause):
                    raise MemoryError("Local extraction failed") from cause

                self.store.extractor = failing
                self.capture(f"{FACTS[0]} {number}", window=number)
                for _ in range(ATTEMPTS):
                    self.loop.drain()
                self.assertEqual(
                    (len(self.loop.queue), self.loop.failed), (0, number)
                )

    def test_capture_that_can_never_save_does_not_block_the_queue(self):
        self.capture("neurobrain: do-not-store\nprivate line")
        self.assertEqual(len(self.loop.queue), 1)
        self.capture(FACTS[0], window=2)
        for _ in range(ATTEMPTS):
            self.loop.drain()
        self.assertEqual((len(self.loop.queue), self.loop.failed), (0, 1))
        with self.memory() as memory:
            self.assertTrue(memory.search("kettle"))
            self.assertEqual(memory.search("private line"), [])

    def test_forget_app_command(self):
        self.capture(FACTS[0])
        base = ["--db", str(self.db), "--notes-root", str(self.root), "forget-app"]

        def run(*args):
            with redirect_stdout(io.StringIO()) as output:
                code = main([*base, EDITOR, *args])
            return code, json.loads(output.getvalue())

        code, preview = run("--preview")
        self.assertEqual(code, 0)
        code, receipt = run("--confirm", preview["preview_token"])
        self.assertEqual((code, receipt["removed_versions"]), (0, 1))
        self.assertEqual(run("--preview")[0], 1)


if __name__ == "__main__":
    unittest.main()
