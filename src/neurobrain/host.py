"""The capture host: tick every two seconds, save on a second thread. The loop's
five-second debounce means the front window is read every six seconds.

Prints one JSON status line whenever the status changes, for the menu-bar app. Status
lines and logs never hold window titles or captured text.
"""

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import threading
import time
from functools import partial
from pathlib import Path

from .capture import Capture, CaptureLoop
from .capture_store import CaptureStore
from .consent import DEFAULT_PATH, active_consent, is_paused, pause
from .core import NOTES_ROOT, OBSERVATIONS_DB, ROOT, MemoryError, MemoryStore

PROBE = ROOT / ".neurobrain/window-probe"
TICK = 2.0
# scripts/capture_app.swift reads these names.
STATUS_FIELDS = ("state", "saved", "queued", "failed", "dropped", "read_errors")
# Exit codes of scripts/window_probe.swift
DENIED, NOT_NOW = 2, 3
FAILING = 3  # reads that fail in a row before the state stops saying "recording"


class PermissionLost(Exception):
    """Screen Recording permission is no longer granted."""


class ProbeReader:
    """The CaptureLoop reader. Consent is checked before any screenshot is taken."""

    def __init__(self, helper, consent):
        self.helper = helper
        self.consent = consent

    def run(self, *args):
        try:
            result = subprocess.run(
                [str(self.helper), *args], capture_output=True, timeout=25, check=False
            )
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            raise MemoryError("Screen helper unavailable") from exc
        if result.returncode == DENIED:
            raise PermissionLost
        if result.returncode == NOT_NOW:
            return None
        if result.returncode or len(result.stdout) > 100000:
            raise MemoryError("Screen helper failed")
        try:
            value = json.loads(result.stdout)
        except ValueError as exc:
            raise MemoryError("Invalid screen helper response") from exc
        if not isinstance(value, dict):
            raise MemoryError("Invalid screen helper response")
        return value

    def __call__(self):
        front = self.run("--frontmost")
        if front is None:
            return None
        window = front.get("window_id")
        bundle, title = front.get("bundle_id"), front.get("title")
        if type(window) is not int or not (
            isinstance(bundle, str) and isinstance(title, str)
        ):
            raise MemoryError("Invalid screen helper response")
        consent = self.consent()
        if consent is None or not consent.allows(bundle, title):
            return None
        result = self.run("--capture", str(window), bundle, title)
        if result is None:
            return None
        text = result.get("text")
        if not isinstance(text, str):
            raise MemoryError("Invalid screen helper response")
        return Capture(bundle, window, title, text) if text.strip() else None


def emit(line):
    # Flushed, because the app reads this through a pipe.
    print(json.dumps(line), flush=True)


def refuse(reason):
    emit({"refused": reason})
    print(f"Capture refused: {reason}", file=sys.stderr, flush=True)


class Host:
    def __init__(self, loop, store, consent_path):
        self.loop = loop
        self.store = store
        self.consent_path = consent_path
        self.read_errors = 0
        self.failing = 0
        self.last = None

    def state(self):
        if is_paused(self.consent_path):
            return "paused"
        consent = active_consent(self.consent_path)
        if consent is None:
            return "consent-error"
        if not consent.allow - consent.deny:
            return "nothing-allowed"
        return "cannot-read" if self.failing >= FAILING else "recording"

    def step(self):
        before = self.loop.last_read
        try:
            self.loop.tick()
            if self.loop.last_read != before:
                self.failing = 0
        except PermissionLost:
            pause(self.consent_path)
            refuse("Screen Recording permission was removed; capture is paused")
        except MemoryError:
            self.read_errors += 1
            self.failing += 1
        self.report()

    def report(self):
        values = (
            self.state(),
            self.store.saved,
            len(self.loop.queue),
            self.loop.failed,
            self.loop.dropped,
            self.read_errors,
        )
        if values != self.last:
            self.last = values
            emit(dict(zip(STATUS_FIELDS, values, strict=True)))


def permitted(helper):
    try:
        result = subprocess.run(
            [str(helper), "--permission-status"],
            capture_output=True,
            timeout=25,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0 and result.stdout.strip() == b"authorized"


def exit_with(parent):
    """End at once when the starting program goes, even in the middle of a read:
    nothing may record without the indicator. SQLite rolls back an unfinished save."""
    while os.getppid() == parent:
        time.sleep(0.5)
    os._exit(0)


def save_forever(loop, stop):
    while not stop.wait(1):
        loop.drain()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=OBSERVATIONS_DB)
    parser.add_argument("--notes-root", type=Path, default=NOTES_ROOT)
    parser.add_argument("--consent-file", type=Path, default=DEFAULT_PATH)
    parser.add_argument("--probe", type=Path, default=PROBE)
    args = parser.parse_args(argv)
    # Read before anything slow. Process 1 means the starting program has already gone.
    parent = os.getppid()
    if parent == 1:
        refuse("The program that started the capture host is gone")
        return 2
    if not args.probe.is_file():
        refuse("The window probe is not built; run scripts/build_host.sh")
        return 2
    if not permitted(args.probe):
        refuse("Screen Recording permission is not granted to the capture app")
        return 2
    db, notes = args.db.resolve(), args.notes_root.resolve()
    try:
        MemoryStore(db, notes).close()
    except (MemoryError, OSError, sqlite3.Error):
        refuse("Cannot open the database or notes folder")
        return 2
    print(
        f"Database {db}\nNotes root {notes}\nForget an app: python -m neurobrain "
        f"--db '{db}' --notes-root '{notes}' forget-app BUNDLE_ID --preview",
        file=sys.stderr,
        flush=True,
    )
    consent = partial(active_consent, args.consent_file)
    store = CaptureStore(db, notes, consent=consent)
    loop = CaptureLoop(
        ProbeReader(args.probe, consent), store, consent=consent, clock=time.monotonic
    )
    host = Host(loop, store, args.consent_file)
    stop = threading.Event()
    worker = threading.Thread(target=save_forever, args=(loop, stop), daemon=True)
    worker.start()
    threading.Thread(target=exit_with, args=(parent,), daemon=True).start()
    try:
        while worker.is_alive():
            started = time.monotonic()
            host.step()
            time.sleep(max(0.0, TICK - (time.monotonic() - started)))
    except KeyboardInterrupt:
        return 0
    finally:
        stop.set()
    return 0 if worker.is_alive() else 1


if __name__ == "__main__":
    raise SystemExit(main())
