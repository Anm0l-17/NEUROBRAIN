"""The NeuroBrain app: one process behind the Dock app and its control page.

It opens Ollama and Open WebUI, serves the chat connection for Open WebUI (port 8766)
and the page (port 8765), where you also chat: /api/ask answers from the same memory. Notion and screen saves run the same
`neurobrain.observe` command as the Terminal, so every check stays the same.
The Notion token lives in a private file and is never sent back to the page.
"""

import argparse
import json
import os
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.request import urlopen

from . import chat_api
from .core import MemoryError, MemoryStore
from .extract import answer, explain
from .observe import page_id

ROOT = Path(__file__).resolve().parents[2]
READER, SELECTOR = "qwen3.5:4b", "neurobrain-selector-v5"
CHAT_PORT, PAGE_PORT, WEBUI_PORT, OLLAMA_PORT = 8766, 8765, 8080, 11434

# Technical messages from observe, in plain words.
PLAIN = [
    ("exact content was forgotten", "You forgot this exact text earlier, so I can't save it again as it is. Change a word, then save again."),
    ("HTTP 401", "Notion did not accept the token. Connect Notion again with the right token."),
    ("HTTP 404", "Notion can't find that page. Check the link, and in Notion add your connection to the page (••• then Connections)."),
    ("flat demo page", "Something on the page can't be read yet, such as an indent, a table or an @ mention. Use plain lines only, then save again."),
    ("Local extraction failed", "The model on this Mac didn't answer. Make sure Ollama is open and its models are installed (Settings shows which), then try again."),
    ("Cloud service unreachable", "I can't reach Notion. Check the internet connection and try again."),
    ("Screen helper unavailable", "The screen reader isn't built yet. Ask the developer to run the build step."),
    ("Screen reading stopped", "I couldn't read the VS Code window. Keep it in front while it reads, and check that NeuroBrain is allowed under Screen Recording."),
    ("Screen Recording", "NeuroBrain isn't allowed to read the screen yet. Turn it on in System Settings, Privacy & Security, Screen Recording, then reopen NeuroBrain."),
    ("did not come to the front", "VS Code didn't come to the front in time. Press the button, then click your VS Code window."),
    ("do-not-store", "That text is marked do-not-store, so I saved nothing."),
    ("unsupported citation", "I couldn't put a trustworthy answer together this time. Please ask again."),
    ("explanation was malformed", "I couldn't put a trustworthy answer together this time. Please ask again."),
    ("Evidence changed", "Your notes changed while I was reading them. Please ask again."),
]


def plain(message):
    for needle, text in PLAIN:
        if needle in message:
            return text
    return message or "Something went wrong. Please try again."


def port_open(port):
    with socket.socket() as probe:
        probe.settimeout(0.5)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def private_write(path, text):
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.fchmod(descriptor, 0o600)
    with os.fdopen(descriptor, "w") as handle:
        handle.write(text)


def source_line(row):
    """A quoted note with where it came from, in words."""
    seen = row.get("observation") or {}
    route, name = seen.get("route"), seen.get("source") or row.get("source") or row.get("path", "")
    where = {"page-api": "Notion page", "browser-page": "Web page"}.get(route) or (
        f"VS Code: {name}" if route == "screen-ocr" else Path(name).name
    )
    first, last = row["line_start"], row["line_end"]
    return {"text": row["text"], "from": where, "lines": f"line {first}" if first == last else f"lines {first}-{last}"}


class Control:
    def __init__(self, db, notes_root, home=Path.home(), answerers=None):
        self.live_db = Path(db)
        self.practice_db = self.live_db.with_name("practice-copy.sqlite3")
        self.notes_root = Path(notes_root)
        self.token_file = home / ".neurobrain_notion_token"
        self.key_file = home / ".neurobrain_chat_key"
        self.settings_file = home / ".neurobrain_app.json"
        self.answerers = answerers or {"quotes": answer, "written": explain}
        self.chat = None
        self.chat_error = ""
        self.lock = threading.Lock()
        try:
            self.settings = json.loads(self.settings_file.read_text())
        except (OSError, ValueError):
            self.settings = {}
        if self.practice and not self.practice_db.exists():
            self._copy_live()

    @property
    def practice(self):
        return bool(self.settings.get("practice"))

    @property
    def db(self):
        return self.practice_db if self.practice else self.live_db

    def _save_settings(self, **changes):
        self.settings.update(changes)
        private_write(self.settings_file, json.dumps(self.settings))

    # Chat connection for Open WebUI, in a thread of this process.
    def start_chat(self):
        with self.lock:
            self.stop_chat()
            try:
                key = self.key_file.read_text().strip()
            except OSError:
                self.chat_error = "No chat key found. Ask the developer to set up the chat key."
                return
            if port_open(CHAT_PORT):
                self.chat_error = "Port 8766 is busy: another NeuroBrain chat is already running (perhaps in Terminal). Close it, then press Restart chat."
                return
            try:
                server = chat_api.create_server(self.db, self.notes_root, key, CHAT_PORT)
            except (MemoryError, OSError, sqlite3.Error) as exc:
                self.chat_error = f"The chat could not start: {exc}"
                return
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.chat, self.chat_error = server, ""

    def stop_chat(self):
        if self.chat:
            self.chat.shutdown()
            self.chat.server_close()
            self.chat = None

    def _models(self):
        try:
            with urlopen(f"http://127.0.0.1:{OLLAMA_PORT}/api/tags", timeout=2) as reply:
                names = {m["name"] for m in json.load(reply)["models"]}
        except (OSError, ValueError, KeyError, TypeError):
            return None
        names |= {n.removesuffix(":latest") for n in names}
        return {m: m in names for m in self.models()}

    @staticmethod
    def models():
        return READER, os.environ.get("NEUROBRAIN_SELECTOR_MODEL") or SELECTOR

    def status(self):
        models = self._models()
        return {
            "ollama": models is not None,
            "models": models or {m: False for m in self.models()},
            "chat": self.chat is not None,
            "chat_error": self.chat_error,
            "openwebui": port_open(WEBUI_PORT),
            "notion": self.token_file.exists(),
            "page": self.settings.get("page", ""),
            "window": self.settings.get("window", ""),
            "practice": self.practice,
        }

    def ask(self, question, mode="quotes"):
        """One chat turn from the page, answered from the same memory as Open WebUI."""
        question = question.strip()
        if not question or len(question) > 2000:
            raise MemoryError("Type a question of up to 2,000 characters.")
        if mode not in self.answerers:
            raise MemoryError("Choose Exact quotes or Short answer.")
        if chat_api.unresolved_reference(question):
            return {
                "status": "unclear",
                "text": "Could you say what you mean by name? I read each question on its own, so words like \"it\" or \"that\" don't tell me what to look for.",
                "sources": [],
            }
        try:
            with MemoryStore(self.db, self.notes_root) as store:
                result = self.answerers[mode](store, question)
        except MemoryError as exc:
            raise MemoryError(plain(str(exc))) from None
        written = result.get("status") == "explained"
        rows = [r for r in result["answers"] if not written or r["citation"] in result["cited"]]
        if not rows:
            return {"status": "none", "sources": []}
        return {
            "status": "written" if written else "quotes",
            "text": result.get("text", ""),
            "sources": [source_line(r) for r in rows],
        }

    def connect(self, token, link):
        page = page_id(link)
        token = token.strip()
        if token:
            if len(token) < 20 or any(c.isspace() for c in token):
                raise MemoryError("That does not look like a Notion token. Copy it again from Notion.")
            private_write(self.token_file, token)
        elif not self.token_file.exists():
            raise MemoryError("Paste the Notion token.")
        self._save_settings(page=page)
        return {"connected": True, "page": page}

    def saved_notes(self, page):
        with MemoryStore(self.db, self.notes_root) as store:
            return sum(
                s["chunks"]
                for s in store.sources()
                if s["active"] and (s.get("observation") or {}).get("source") == page
            )

    def save_page(self, confirm=""):
        page = self.settings.get("page")
        if not page or not self.token_file.exists():
            raise MemoryError("Connect Notion first.")
        existing = self.saved_notes(page)
        if existing and confirm != "yes":
            return {
                "needs_confirm": True,
                "message": f"This page already has {existing} saved notes. Saving replaces them with what the page says now.",
            }
        token = self.token_file.read_text().strip()
        return self._observe(["--notion-page", page], NEUROBRAIN_NOTION_TOKEN=token)

    def save_front(self, kind):
        """Read the VS Code editor or the highlighted text in Brave once, then save it."""
        if kind not in ("vscode", "browser"):
            raise MemoryError("Choose VS Code or the browser.")
        try:
            result = self._observe([f"--{kind}"])
        except MemoryError:
            self._sound("Basso")
            raise
        self._sound("Glass")
        return result

    def _sound(self, name):
        subprocess.Popen(
            ["/usr/bin/afplay", f"/System/Library/Sounds/{name}.aiff"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def _observe(self, source, **secrets):
        environment = {**os.environ, "PYTHONPATH": str(ROOT / "src"), **secrets}
        try:
            done = subprocess.run(
                [sys.executable, "-m", "neurobrain.observe", *source, "--save-extracted",
                 "--db", str(self.db), "--notes-root", str(self.notes_root)],
                capture_output=True, text=True, timeout=240, env=environment, cwd=ROOT,
            )
        except subprocess.TimeoutExpired:
            raise MemoryError("This took too long. Press the button again.") from None
        if done.returncode:
            lines = done.stderr.strip().splitlines()
            raise MemoryError(plain(lines[-1] if lines else ""))
        result = json.loads(done.stdout.strip().splitlines()[-1])
        return {"notes": [n["text"] for n in result["extraction"]["notes"]]}

    # Practice mode: a fresh copy of the real memory; the real file is only read.
    def _copy_live(self):
        self._remove_practice()
        if not self.live_db.exists():
            return
        source = sqlite3.connect(f"file:{self.live_db}?mode=ro", uri=True)
        target = sqlite3.connect(self.practice_db)
        try:
            source.backup(target)
        finally:
            target.close()
            source.close()

    def _remove_practice(self):
        for suffix in ("", "-wal", "-shm"):
            Path(str(self.practice_db) + suffix).unlink(missing_ok=True)

    def set_practice(self, on):
        restart = self.chat is not None
        self.stop_chat()
        try:
            if on:
                self._copy_live()
            else:
                self._remove_practice()
            self._save_settings(practice=on)
        finally:
            # A failed switch must not leave Open WebUI without its chat.
            if restart:
                self.start_chat()
        return {"practice": on}


def open_app(name, port):
    if not port_open(port):
        subprocess.run(["/usr/bin/open", "-ga", name], check=False)


def exit_with(parent):
    # Ends at once when the Dock app goes, even if it is force-quit.
    while os.getppid() == parent:
        time.sleep(0.5)
    os._exit(0)


def main(argv=None):
    from .web import create_server

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--notes-root", type=Path, required=True)
    args = parser.parse_args(argv)
    threading.Thread(target=exit_with, args=(os.getppid(),), daemon=True).start()
    # The same switches the demo's nb and nbchat use; an explicit value in the environment wins.
    for name, value in (("NEUROBRAIN_SELECTOR_MODEL", SELECTOR), ("NEUROBRAIN_KEEP_ALL", "1"),
                        ("NEUROBRAIN_BROAD_RETRY", "1"), ("NEUROBRAIN_EXPLAIN", "1")):
        os.environ.setdefault(name, value)
    open_app("Ollama", OLLAMA_PORT)
    open_app("Open WebUI", WEBUI_PORT)
    control = Control(args.db, args.notes_root)
    control.start_chat()
    try:
        server = create_server(args.db, args.notes_root, PAGE_PORT, control=control)
    except OSError:
        print("Port 8765 is busy: NeuroBrain may already be running.", file=sys.stderr)
        return 1
    print(f"NeuroBrain page http://127.0.0.1:{PAGE_PORT}", flush=True)
    time.sleep(0.2)
    subprocess.run(["/usr/bin/open", f"http://127.0.0.1:{PAGE_PORT}"], check=False)
    try:
        server.serve_forever()
    finally:
        control.stop_chat()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
