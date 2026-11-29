import io
import json
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from functools import partial
from pathlib import Path
from unittest.mock import patch

from neurobrain import consent as consent_module
from neurobrain.capture import Capture, CaptureLoop
from neurobrain.cli import main
from neurobrain.consent import Consent, active_consent, pause, resume, revoke
from neurobrain.core import MemoryError

NOTES = "com.example.fixture.notes"
EDITOR = "com.example.fixture.editor"


def note(text, window=1, bundle=NOTES):
    return Capture(bundle, window, "Lab Kettle Schedule", text)


class PauseRevokeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "consent.json"
        self.allow(NOTES, EDITOR)
        self.now = 0.0
        self.reads = 0
        self.feed = []
        self.saved = []

    def allow(self, *bundles):
        self.path.write_text(json.dumps({"allow": list(bundles)}), encoding="utf-8")

    def read(self):
        self.reads += 1
        return self.feed.pop(0)

    def loop(self, read=None, store=None):
        return CaptureLoop(
            read or self.read,
            store or self.saved.append,
            consent=partial(active_consent, self.path),
            interval=0,
            clock=lambda: self.now,
        )

    def tick(self, loop):
        self.now += 2
        return loop.tick()

    def test_pause_stops_reads_and_holds_the_queue_until_resume(self):
        loop = self.loop()
        self.feed = [note("before pause")]
        self.tick(loop)
        pause(self.path)
        self.assertFalse(self.tick(loop))
        self.assertEqual(self.reads, 1)
        self.assertEqual(loop.drain(), 0)
        self.assertEqual((self.saved, len(loop.queue)), ([], 1))
        resume(self.path)
        self.assertEqual(loop.drain(), 1)
        self.assertEqual(self.saved, [note("before pause")])

    def test_revoke_stops_capture_at_the_next_tick(self):
        loop = self.loop()
        self.feed = [note("one"), note("two")]
        self.assertTrue(self.tick(loop))
        loop.drain()
        revoke(NOTES, self.path)
        self.assertFalse(self.tick(loop))
        self.assertEqual(loop.drain(), 0)
        self.assertEqual(self.saved, [note("one")])

    def test_revoke_discards_queued_text_and_reallowing_captures_it_again(self):
        loop = self.loop()
        other = note("kept", window=2, bundle=EDITOR)
        self.feed = [note("secret plan"), other, note("secret plan")]
        self.tick(loop)
        self.tick(loop)
        revoke(NOTES, self.path)
        self.assertEqual(loop.drain(), 1)
        self.assertEqual(self.saved, [other])
        self.allow(NOTES, EDITOR)
        self.assertTrue(self.tick(loop))
        self.assertEqual(loop.drain(), 1)

    def test_command_during_a_read_discards_that_capture(self):
        for command in (partial(revoke, NOTES), pause):
            with self.subTest(command=command):
                self.allow(NOTES)
                resume(self.path)

                def read(command=command):
                    command(self.path)
                    return note("read in flight")

                loop = self.loop(read=read)
                self.assertFalse(self.tick(loop))
                self.assertEqual((list(loop.queue), loop.last_hash), ([], {}))

    def test_command_during_a_save_stops_the_next_item(self):
        for command, left in ((partial(revoke, NOTES), 0), (pause, 1)):
            with self.subTest(command=command):
                self.allow(NOTES)
                resume(self.path)
                saved = []

                def store(capture, command=command, saved=saved):
                    saved.append(capture)
                    command(self.path)

                loop = self.loop(store=store)
                self.feed = [note("first"), note("second")]
                self.tick(loop)
                self.tick(loop)
                self.assertEqual(loop.drain(), 1)
                self.assertEqual((saved, len(loop.queue)), ([note("first")], left))

    def test_unreadable_file_captures_and_saves_nothing_but_holds_the_queue(self):
        loop = self.loop()
        self.feed = [note("held")]
        self.tick(loop)
        self.path.write_text("{half an edit", encoding="utf-8")
        self.assertFalse(self.tick(loop))
        self.assertEqual(loop.drain(), 0)
        self.assertEqual((self.reads, len(loop.queue), self.saved), (1, 1, []))
        self.allow(NOTES)
        self.assertEqual(loop.drain(), 1)

    def test_evicting_an_older_copy_does_not_unmark_the_newest_text(self):
        loop = self.loop()
        loop.limit = 2
        self.feed = [note("A"), note("B"), note("A"), note("A")]
        self.assertEqual([self.tick(loop) for _ in range(4)], [True, True, True, False])

    def test_revoke_keeps_deny_entries_and_ignores_case(self):
        self.path.write_text(
            json.dumps({"allow": [NOTES.upper(), EDITOR, f" {NOTES} "], "deny": ["x"]}),
            encoding="utf-8",
        )
        revoke(NOTES, self.path)
        self.assertEqual(
            json.loads(self.path.read_text(encoding="utf-8")),
            {"allow": [EDITOR], "deny": ["x"]},
        )
        self.assertEqual(list(self.root.iterdir()), [self.path])

    def test_revoke_never_rewrites_a_file_it_cannot_apply(self):
        for content in (b"{broken", b'{"allow": [], "denny": []}', b'{"allow": []}'):
            with self.subTest(content=content):
                self.path.write_bytes(content)
                with self.assertRaises(MemoryError):
                    revoke(NOTES, self.path)
                self.assertEqual(self.path.read_bytes(), content)
        self.path.unlink()
        with self.assertRaises(MemoryError):
            revoke(NOTES, self.path)
        self.assertFalse(self.path.exists())

    def test_revokes_at_the_same_time_all_take_effect(self):
        apps = ["a.b", "c.d", "e.f"]
        self.allow(*apps)
        read = consent_module._read

        def slow_read(path):
            data = read(path)
            time.sleep(0.05)
            return data

        with patch.object(consent_module, "_read", slow_read):
            threads = [
                threading.Thread(target=revoke, args=(app, self.path)) for app in apps
            ]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8"))["allow"], [])

    def test_commands_on_a_link_reach_the_real_file(self):
        (self.root / "linked").mkdir()
        link = self.root / "linked/consent.json"
        link.symlink_to(self.path)
        pause(link)
        self.assertIsNone(active_consent(self.path))
        resume(self.path)
        self.assertIsNotNone(active_consent(link))
        revoke(NOTES, link)
        self.assertTrue(link.is_symlink())
        self.assertFalse(Consent.load(self.path).allows(NOTES, "Window"))

    def test_commands_work_without_opening_the_database(self):
        database = self.root / "never.sqlite3"
        base = ["--db", str(database), "consent", "--file", str(self.path)]

        def run(*action):
            with redirect_stdout(io.StringIO()) as output:
                code = main([*base, *action])
            return code, json.loads(output.getvalue())

        self.path.write_text("{broken", encoding="utf-8")
        self.assertEqual(run("pause")[0], 0)
        self.assertIsNone(active_consent(self.path))
        self.assertEqual(run("revoke", NOTES)[0], 1)
        self.allow(NOTES)
        self.assertEqual(run("resume")[0], 0)
        self.assertIsInstance(active_consent(self.path), Consent)
        self.assertEqual(run("revoke", NOTES)[1]["done"], "revoke")
        self.assertFalse(active_consent(self.path).allows(NOTES, "Window"))
        self.assertFalse(database.exists())


if __name__ == "__main__":
    unittest.main()
