import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import Request, urlopen

from neurobrain.capture import Capture
from neurobrain.capture_store import CaptureStore
from neurobrain.chat_api import MODEL, create_server
from neurobrain.consent import Consent
from neurobrain.core import MemoryError, MemoryStore
from neurobrain.extract import answer, extract_notes

FACT = "Spare fuse rating is 13 A."
KEY = "test-only-" * 4


# Opens each database path it is sent, and says whether that worked.
OPENER = """
import sys
from pathlib import Path
from neurobrain.core import MemoryStore
for line in sys.stdin:
    try:
        MemoryStore(Path(line.strip()), Path(sys.argv[1])).close()
        print("ok", flush=True)
    except Exception as exc:
        print(repr(exc), flush=True)
"""


def extractor(text, source, route):
    return extract_notes(
        text, source, route, lambda _: {"notes": [{"kind": "fact", "quote": FACT}]}
    )


def choose_first(payload):
    evidence = json.loads(payload["messages"][-1]["content"])
    return {"citations": [evidence["evidence"][0]["citation"]]}


class WalTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.db = self.root / "live.sqlite3"

    def memory(self):
        return MemoryStore(self.db, self.root)

    def save(self):
        consent = Consent(allow=["com.apple.Notes"])
        store = CaptureStore(
            self.db, self.root, consent=lambda: consent, extractor=extractor
        )
        return store(Capture("com.apple.Notes", 1, "Lab Kettle Schedule", FACT))

    def writer(self):
        """Another program in the middle of a write."""
        other = sqlite3.connect(self.db)
        self.addCleanup(other.close)
        other.execute("BEGIN IMMEDIATE")
        other.execute("INSERT INTO tombstones VALUES('x','now')")
        return other

    def old_database(self):
        old = sqlite3.connect(self.db)
        old.execute("PRAGMA journal_mode=DELETE")
        old.execute("CREATE TABLE unrelated(x)")
        old.commit()
        old.close()

    def test_new_database_is_wal(self):
        with self.memory() as memory:
            self.assertEqual(
                memory.db.execute("PRAGMA journal_mode").fetchone()[0], "wal"
            )

    def test_existing_database_is_refused_unchanged_until_converted(self):
        self.old_database()
        before = self.db.read_bytes()
        with self.assertRaisesRegex(MemoryError, "not in WAL mode"):
            self.memory()
        self.assertEqual(self.db.read_bytes(), before)
        self.assertEqual(list(self.root.iterdir()), [self.db])
        converted = sqlite3.connect(self.db)
        converted.execute("PRAGMA journal_mode=WAL")
        converted.close()
        with self.memory() as memory:
            self.assertEqual(memory.sources(), [])

    def test_programs_opening_a_new_database_together_all_succeed(self):
        # Separate processes: threads in one process rarely collide here.
        environment = dict(os.environ, PYTHONPATH=os.pathsep.join(sys.path))
        workers = [
            subprocess.Popen(
                [sys.executable, "-c", OPENER, str(self.root)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
                env=environment,
            )
            for _ in range(8)
        ]
        try:
            for number in range(30):
                for worker in workers:
                    worker.stdin.write(f"{self.root}/race{number}.sqlite3\n")
                    worker.stdin.flush()
                replies = [worker.stdout.readline().strip() for worker in workers]
                self.assertEqual(replies, ["ok"] * len(workers))
        finally:
            for worker in workers:
                worker.stdin.close()
                worker.wait(timeout=30)
                worker.stdout.close()

    def test_open_and_search_work_while_another_program_writes(self):
        self.save()
        self.writer()
        with self.memory() as memory:
            self.assertTrue(memory.search("fuse rating"))

    def test_capture_waits_while_the_database_is_locked(self):
        self.memory().close()
        other = self.writer()
        real = sqlite3.connect

        def impatient(*args, **kwargs):
            return real(*args, timeout=0.05)

        sqlite3.connect = impatient
        try:
            self.assertFalse(self.save())
        finally:
            sqlite3.connect = real
        other.rollback()
        self.assertTrue(self.save())

    def test_receipt_is_not_verified_while_a_reader_pins_the_log(self):
        self.save()
        reader = sqlite3.connect(self.db)
        self.addCleanup(reader.close)
        reader.execute("BEGIN")
        reader.execute("SELECT count(*) FROM sources").fetchone()
        with self.memory() as memory:
            memory.db.execute("PRAGMA busy_timeout=50")
            preview = memory.preview_forget_app("com.apple.Notes")
            receipt = memory.forget_app("com.apple.Notes", preview["preview_token"])
            self.assertEqual(
                (receipt["verified"], receipt["log_cleared"]), (False, False)
            )
            self.assertEqual(memory.sources(), [])

    def test_unsupported_database_is_left_unchanged(self):
        other = sqlite3.connect(self.db)
        other.execute("PRAGMA user_version=9")
        other.commit()
        other.close()
        before = self.db.read_bytes()
        with self.assertRaises(MemoryError):
            self.memory()
        self.assertEqual(self.db.read_bytes(), before)

    def test_chat_server_follows_imports_and_forgets_without_a_restart(self):
        server = create_server(
            self.db,
            self.root,
            KEY,
            0,
            lambda store, question: answer(store, question, choose_first),
        )
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)

        def ask():
            body = {
                "model": MODEL,
                "messages": [
                    {"role": "user", "content": "What is the spare fuse rating?"}
                ],
            }
            request = Request(
                f"http://127.0.0.1:{server.server_port}/v1/chat/completions",
                json.dumps(body).encode(),
                {"Authorization": "Bearer " + KEY, "Content-Type": "application/json"},
            )
            with urlopen(request, timeout=10) as response:
                return json.loads(response.read())["choices"][0]["message"]["content"]

        self.assertIn("could not find", ask())
        self.assertTrue(self.save())
        reply = ask()
        self.assertIn("13 A", reply)
        self.assertRegex(reply, r"\[[0-9a-f]{32}:\d+\]")
        with self.memory() as memory:
            preview = memory.preview_forget_app("com.apple.Notes")
            memory.forget_app("com.apple.Notes", preview["preview_token"])
        self.assertIn("could not find", ask())


if __name__ == "__main__":
    unittest.main()
