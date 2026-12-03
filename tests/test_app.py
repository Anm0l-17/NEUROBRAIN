import hashlib
import http.client
import io
import json
import re
import stat
import subprocess
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from neurobrain import observe
from neurobrain.app import Control
from neurobrain.core import MemoryError, MemoryStore
from neurobrain.extract import extract_notes
from neurobrain.web import create_server

PAGE = "1f2e3d4c-5b6a-4978-8695-a4b3c2d1e0f9"
TOKEN = "ntn_fixture_secret_token_1234567890"


class PageIdTests(unittest.TestCase):
    def test_links_and_ids(self):
        bare = PAGE.replace("-", "")
        for link in (
            f"https://www.notion.so/cafe-Live-notes-{bare}?source=copy_link",
            f"https://www.notion.so/{bare}#heading",
            f"https://www.notion.so/ws/{'a' * 32}?v={'b' * 32}&p={bare}&pm=s",
            bare,
            PAGE,
            PAGE.upper(),
        ):
            self.assertEqual(observe.page_id(link), PAGE, link)
        for link, message in (
            ("", "Paste the Notion page link first."),
            ("   ", "Paste the Notion page link first."),
            (None, "Paste the Notion page link first."),
            ("https://www.notion.so/no-id-here", "no Notion page ID"),
        ):
            with self.assertRaisesRegex(MemoryError, message):
                observe.page_id(link)

    def test_empty_notion_page_gives_a_clear_message(self):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
            self.assertEqual(observe.main(["--notion-page", ""]), 1)
        self.assertIn("Paste the Notion page link first.", err.getvalue())
        self.assertNotIn("NoneType", err.getvalue())


class ControlTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        base = Path(self.directory.name).resolve()
        self.home = base / "home"
        self.home.mkdir()
        self.root = base / "notes"
        self.root.mkdir()
        self.db = base / "memory.sqlite3"
        self.control = Control(self.db, self.root, home=self.home)

    def tearDown(self):
        self.directory.cleanup()

    def save_fixture(self, db, text="The teal kite workshop is on 4 December 2026."):
        extraction = extract_notes(
            text, PAGE, "page-api", lambda _: {"notes": [{"kind": "fact", "quote": text}]}
        )
        with MemoryStore(db, self.root) as store:
            return store.import_observation(text, extraction)

    def observed(self, stdout="", stderr="", code=0):
        return subprocess.CompletedProcess([], code, stdout, stderr)

    def test_token_is_private_and_never_returned(self):
        self.control.connect(TOKEN, f"https://www.notion.so/Live-{PAGE.replace('-', '')}")
        mode = stat.S_IMODE(self.control.token_file.stat().st_mode)
        self.assertEqual(mode, 0o600)
        self.assertEqual(self.control.token_file.read_text(), TOKEN)
        server = create_server(self.db, self.root, 0, control=self.control)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def call(method, path, payload=None, token=None):
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            headers = {"Content-Type": "application/json"}
            if token:
                headers["X-NeuroBrain-Token"] = token
            connection.request(method, path, json.dumps(payload) if payload else None, headers)
            response = connection.getresponse()
            result = response.status, response.read().decode()
            connection.close()
            return result

        try:
            page = call("GET", "/")[1]
            app_token = re.search(r"const token='([^']+)'", page).group(1)
            self.assertEqual(call("GET", "/api/status")[0], 403)
            code, body = call("GET", "/api/status", token=app_token)
            self.assertEqual(code, 200)
            self.assertNotIn(TOKEN, body)
            status = json.loads(body)
            self.assertTrue(status["notion"])
            self.assertEqual(status["page"], PAGE)
            code, body = call(
                "POST", "/api/notion/connect", {"token": "", "link": PAGE}, app_token
            )
            self.assertEqual(code, 200)
            self.assertNotIn(TOKEN, body)
            self.assertEqual(
                call("POST", "/api/notion/connect", {"token": "", "link": ""}, app_token),
                (400, json.dumps({"error": "Paste the Notion page link first."})),
            )
            self.assertNotIn(TOKEN, page)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_connect_refuses_missing_or_odd_tokens(self):
        with self.assertRaisesRegex(MemoryError, "Paste the Notion token"):
            self.control.connect("", PAGE)
        with self.assertRaisesRegex(MemoryError, "does not look like"):
            self.control.connect("short", PAGE)
        self.assertFalse(self.control.token_file.exists())

    def test_save_page_warns_then_passes_token_privately(self):
        self.control.connect(TOKEN, PAGE)
        self.save_fixture(self.db)
        result = self.control.save_page("")
        self.assertTrue(result["needs_confirm"])
        self.assertIn("1 saved notes", result["message"])
        line = json.dumps({"extraction": {"notes": [{"text": "Kept sentence."}]}})
        with patch("neurobrain.app.subprocess.run", return_value=self.observed(line + "\n")) as run:
            self.assertEqual(self.control.save_page("yes"), {"notes": ["Kept sentence."]})
        argv, kwargs = run.call_args.args[0], run.call_args.kwargs
        self.assertNotIn(TOKEN, " ".join(argv))
        self.assertEqual(kwargs["env"]["NEUROBRAIN_NOTION_TOKEN"], TOKEN)
        self.assertIn(PAGE, argv)
        self.assertIn(str(self.db), argv)

    def test_errors_are_plain_english(self):
        self.control.connect(TOKEN, PAGE)
        for stderr, expected in (
            ("This exact content was forgotten and is blocked from re-import.", "You forgot this exact text earlier"),
            ("Cloud request failed (HTTP 401): sign-in expired or invalid, renew NEUROBRAIN_USER_TOKEN", "did not accept the token"),
            ("Use a flat demo page containing only supported text blocks", "plain lines only"),
        ):
            with (
                patch("neurobrain.app.subprocess.run", return_value=self.observed(stderr=stderr, code=1)),
                self.assertRaisesRegex(MemoryError, expected),
            ):
                self.control.save_page("yes")
        with self.assertRaisesRegex(MemoryError, "VS Code or the browser"):
            self.control.save_front("notes")
        for stderr, expected in (
            ("Screen reading stopped (Capture error)", "Keep it in front"),
            ("VS Code did not come to the front within 20 seconds", "click your VS Code window"),
        ):
            with (
                patch("neurobrain.app.subprocess.run", return_value=self.observed(stderr=stderr, code=1)),
                self.assertRaisesRegex(MemoryError, expected),
            ):
                self.control.save_front("vscode")
        line = json.dumps({"extraction": {"notes": [{"text": "Kept sentence."}]}})
        with patch("neurobrain.app.subprocess.run", return_value=self.observed(line + "\n")) as run:
            self.assertEqual(self.control.save_front("browser"), {"notes": ["Kept sentence."]})
        self.assertIn("--browser", run.call_args.args[0])

    def test_failed_practice_switch_keeps_the_chat(self):
        self.db.write_bytes(b"not a database")
        with (
            patch.object(self.control, "start_chat") as start,
            patch.object(self.control, "stop_chat"),
        ):
            self.control.chat = object()
            with self.assertRaises(Exception):
                self.control.set_practice(True)
        start.assert_called_once()
        self.assertFalse(self.control.practice)

    def test_practice_uses_a_copy_and_leaves_the_real_memory_alone(self):
        self.save_fixture(self.db)
        before = hashlib.sha256(self.db.read_bytes()).hexdigest()
        self.control.set_practice(True)
        self.assertEqual(self.control.db, self.control.practice_db)
        self.assertEqual(self.control.saved_notes(PAGE), 1)
        self.save_fixture(self.control.db, "The amber drone test is on 9 December 2026.")
        with MemoryStore(self.control.db, self.root) as store:
            # Every version of the page goes; the real memory must keep its copy.
            source = store.sources()[0]["id"]
            store.forget(source, store.preview_forget(source)["preview_token"])
            self.assertEqual(store.sources(), [])
        self.assertEqual(hashlib.sha256(self.db.read_bytes()).hexdigest(), before)
        # The choice survives a restart of the app.
        self.assertTrue(Control(self.db, self.root, home=self.home).practice)
        self.control.set_practice(False)
        self.assertEqual(self.control.db, self.db)
        self.assertFalse(self.control.practice_db.exists())
        self.assertEqual(self.control.saved_notes(PAGE), 1)


def row(citation, text, first=1, last=1, route="page-api", source=PAGE):
    return dict(
        citation=citation, text=text, line_start=first, line_end=last, source=source,
        observation={"route": route, "source": source},
    )


class AskTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        base = Path(self.directory.name).resolve()
        (base / "home").mkdir()
        (base / "notes").mkdir()
        self.calls = []
        a, b = row("n:1", "The teal kite workshop is on 4 December 2026."), row("n:2", "It is in Room 214.", 2, 3)

        def quotes(store, question):
            self.calls.append(("quotes", question))
            return {"status": "supported_excerpts", "answers": [a]}

        def written(store, question):
            self.calls.append(("written", question))
            return {"status": "explained", "text": "It is on 4 December.", "answers": [a, b], "cited": ["n:1"]}

        self.control = Control(base / "m.sqlite3", base / "notes", home=base / "home",
                               answerers={"quotes": quotes, "written": written})

    def tearDown(self):
        self.directory.cleanup()

    def test_quotes_and_written_answers_carry_their_sources(self):
        quoted = self.control.ask("When is the teal kite workshop?", "quotes")
        self.assertEqual(quoted["status"], "quotes")
        self.assertEqual(quoted["sources"], [{"text": "The teal kite workshop is on 4 December 2026.", "from": "Notion page", "lines": "line 1"}])
        written = self.control.ask("Tell me about the teal kite workshop.", "written")
        self.assertEqual((written["status"], written["text"]), ("written", "It is on 4 December."))
        # Only the notes the writer named are shown, so the list matches what it relied on.
        self.assertEqual([s["text"] for s in written["sources"]], ["The teal kite workshop is on 4 December 2026."])

    def test_no_evidence_and_unclear_questions_never_reach_the_model(self):
        self.control.answerers["quotes"] = lambda store, question: {"status": "no_evidence", "answers": []}
        self.assertEqual(self.control.ask("Who runs the choir?", "quotes"), {"status": "none", "sources": []})
        self.calls.clear()
        reply = self.control.ask("When is it?", "written")
        self.assertEqual((reply["status"], self.calls), ("unclear", []))
        self.assertIn("by name", reply["text"])

    def test_bad_requests_and_model_trouble_are_plain(self):
        for question, mode, expected in (("  ", "quotes", "Type a question"), ("x" * 2001, "quotes", "Type a question"), ("Hi there?", "guess", "Choose")):
            with self.assertRaisesRegex(MemoryError, expected):
                self.control.ask(question, mode)

        def down(store, question):
            raise MemoryError("Local extraction failed or returned incomplete output")

        self.control.answerers["quotes"] = down
        with self.assertRaisesRegex(MemoryError, "Ollama is open"):
            self.control.ask("When is the workshop?", "quotes")

    def test_route_needs_the_page_token_and_text_fields(self):
        server = create_server(self.control.db, self.control.notes_root, 0, control=self.control)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def post(payload, token=None):
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            headers = {"Content-Type": "application/json", **({"X-NeuroBrain-Token": token} if token else {})}
            connection.request("POST", "/api/ask", json.dumps(payload), headers)
            response = connection.getresponse()
            result = response.status, json.loads(response.read())
            connection.close()
            return result

        try:
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            connection.request("GET", "/")
            page = connection.getresponse().read().decode()
            connection.close()
            app_token = re.search(r"const token='([^']+)'", page).group(1)
            self.assertEqual(post({"question": "When is the workshop?"})[0], 403)
            self.assertEqual(post({"question": 5}, app_token)[0], 400)
            code, body = post({"question": "When is the workshop?", "mode": "written"}, app_token)
            self.assertEqual((code, body["status"]), (200, "written"))
            self.assertEqual(self.calls, [("written", "When is the workshop?")])
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
