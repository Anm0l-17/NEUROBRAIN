import io
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from functools import partial
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

from neurobrain.capture import Capture, CaptureLoop
from neurobrain.consent import Consent, active_consent, is_paused
from neurobrain.core import MemoryError
from neurobrain.host import STATUS_FIELDS, Host, ProbeReader, main

NOTES = "com.apple.Notes"
SECRET_TITLE = "Lab Kettle Schedule"
TEXT = "Descaling runs every 90 days."


def reply(value=None, code=0):
    return CompletedProcess([], code, json.dumps(value).encode(), b"")


def front(bundle=NOTES, title=SECRET_TITLE):
    return reply({"window_id": 7, "bundle_id": bundle, "title": title})


class Store:
    saved = 0

    def __call__(self, capture):
        self.saved += 1


class HostTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.consent_file = self.root / "consent.json"
        self.allow(NOTES)
        self.consent = partial(active_consent, self.consent_file)

    def allow(self, *apps):
        self.consent_file.write_text(json.dumps({"allow": list(apps)}))

    def host(self):
        self.now = 0.0
        store = Store()
        loop = CaptureLoop(
            ProbeReader("probe", self.consent),
            store,
            consent=self.consent,
            clock=lambda: self.now,
        )
        return Host(loop, store, self.consent_file)

    def step(self, host, *replies):
        self.now += 10
        with (
            patch("neurobrain.host.subprocess.run", side_effect=replies) as run,
            redirect_stdout(io.StringIO()) as output,
            redirect_stderr(io.StringIO()),
        ):
            host.step()
        lines = [json.loads(line) for line in output.getvalue().splitlines()]
        return [call.args[0][1] for call in run.call_args_list], lines

    def test_allowed_window_is_captured_after_the_consent_check(self):
        host = self.host()
        calls, lines = self.step(host, front(), reply({"text": TEXT}))
        self.assertEqual(calls, ["--frontmost", "--capture"])
        self.assertEqual(
            [c.text for c in host.loop.queue], [TEXT]
        )
        self.assertEqual(
            lines, [dict(zip(STATUS_FIELDS, ("recording", 0, 1, 0, 0, 0)))]
        )

    def test_denied_unlisted_and_private_windows_are_never_screenshotted(self):
        for window in (
            front("com.apple.Passwords", "Passwords"),
            front("com.example.fixture.other", "Other"),
            front(NOTES, "Private note"),
            front(NOTES, ""),
        ):
            with self.subTest(window=window.stdout):
                calls, _ = self.step(self.host(), window)
                self.assertEqual(calls, ["--frontmost"])

    def test_paused_host_does_not_run_the_probe(self):
        (self.root / "capture.paused").touch()
        calls, lines = self.step(self.host())
        self.assertEqual((calls, lines[0]["state"]), ([], "paused"))

    def test_nothing_allowed_and_broken_file_are_reported(self):
        for content, state in (
            ('{"allow": []}', "nothing-allowed"),
            ('{"allow": ["com.apple.Passwords"]}', "nothing-allowed"),
            ("{broken", "consent-error"),
        ):
            with self.subTest(content=content):
                self.consent_file.write_text(content)
                replies = [front("com.example.x", "x")] if "allow" in content else []
                _, lines = self.step(self.host(), *replies)
                self.assertEqual(lines[-1]["state"], state)

    def test_switching_windows_is_not_an_error_and_failures_are_counted(self):
        host = self.host()
        self.step(host, reply(code=3))
        self.step(host, front(), reply(code=3))
        self.step(host, front(), reply({"text": "  \n"}))
        self.assertEqual((host.read_errors, len(host.loop.queue)), (0, 0))
        for bad in (
            [reply(code=1)],
            [reply([1])],
            [reply({"window_id": "7", "bundle_id": NOTES, "title": "t"})],
            [front(), reply({"text": 4})],
            [subprocess.TimeoutExpired("probe", 25)],
            [OSError("missing")],
        ):
            self.step(host, *bad)
        self.assertEqual((host.read_errors, len(host.loop.queue)), (6, 0))

    def test_repeated_read_failures_change_the_state(self):
        host = self.host()
        states = []
        for _ in range(3):
            states += [self.step(host, reply(code=1))[1][-1]["state"]]
        self.assertEqual(states, ["recording", "recording", "cannot-read"])
        # A step inside the debounce reads nothing and must not clear the warning.
        self.now -= 9
        self.assertEqual(self.step(host)[0], [])
        self.assertEqual(host.state(), "cannot-read")
        self.assertEqual(
            self.step(host, reply(code=3))[1][-1]["state"], "recording"
        )

    def orphan(self, probe_body, seconds_before_parent_exits):
        """Start the host from a shell that then exits; True if the host exits too."""
        arguments = self.fake_probe("authorized")
        (self.root / "probe").write_text(probe_body)
        environment = dict(os.environ, PYTHONPATH=os.pathsep.join(sys.path))
        command = shlex.join(
            [sys.executable, "-m", "neurobrain.host", *arguments]
        )
        started = subprocess.run(
            [
                "/bin/sh",
                "-c",
                f"{command} >/dev/null 2>&1 & echo $!; "
                f"sleep {seconds_before_parent_exits}",
            ],
            capture_output=True,
            env=environment,
            timeout=30,
        )
        pid = int(started.stdout)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return True
            time.sleep(0.1)
        os.kill(pid, 9)
        return False

    def test_host_exits_when_its_parent_goes(self):
        probe = (
            "#!/bin/sh\n"
            '[ "$1" = --permission-status ] && {{ sleep {}; echo authorized; exit 0; }}\n'
            "sleep {}; exit 3\n"
        )
        for name, permission, read, parent in (
            ("during startup", 2, 0, 1),
            ("during a read", 0, 12, 2),
        ):
            with self.subTest(name=name):
                self.assertTrue(self.orphan(probe.format(permission, read), parent))

    def test_removed_permission_pauses_the_host(self):
        host = self.host()
        calls, lines = self.step(host, reply(code=2))
        self.assertIn("refused", lines[0])
        self.assertEqual(lines[-1]["state"], "paused")
        self.assertTrue(is_paused(self.consent_file))
        self.assertEqual(self.step(host)[0], [])

    def test_status_never_holds_titles_or_text(self):
        host = self.host()
        _, lines = self.step(host, front(), reply({"text": TEXT}))
        self.assertNotIn(SECRET_TITLE, json.dumps(lines))
        self.assertNotIn(TEXT, json.dumps(lines))

    def test_app_reads_the_same_status_fields(self):
        source = Path(__file__).resolve().parents[1] / "scripts/capture_app.swift"
        counts = re.search(r"counts\.title = \[([^\]]*)\]", source.read_text())
        self.assertEqual(re.findall(r'"(\w+)"', counts[1]), list(STATUS_FIELDS[1:]))

    def fake_probe(self, status):
        probe = self.root / "probe"
        probe.write_text(
            "#!/bin/sh\n"
            f'[ "$1" = --permission-status ] && {{ echo {status}; exit 0; }}\n'
            "exit 3\n"
        )
        probe.chmod(0o700)
        return [
            "--probe",
            str(probe),
            "--db",
            str(self.root / "host.sqlite3"),
            "--notes-root",
            str(self.root),
            "--consent-file",
            str(self.consent_file),
        ]

    def test_start_is_refused_without_permission_or_probe(self):
        for args in (
            self.fake_probe("permission-required"),
            ["--probe", str(self.root / "none")],
        ):
            with (
                redirect_stdout(io.StringIO()) as output,
                redirect_stderr(io.StringIO()) as log,
            ):
                self.assertEqual(main(args), 2)
            self.assertIn("refused", json.loads(output.getvalue()))
            self.assertIn("Capture refused", log.getvalue())
        self.assertFalse((self.root / "host.sqlite3").exists())

    def test_status_reaches_a_pipe_while_the_host_runs(self):
        environment = dict(os.environ, PYTHONPATH=os.pathsep.join(sys.path))
        environment.pop("PYTHONUNBUFFERED", None)
        process = subprocess.Popen(
            [sys.executable, "-m", "neurobrain.host", *self.fake_probe("authorized")],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=environment,
        )
        timer = threading.Timer(20, process.kill)
        timer.start()
        try:
            line = json.loads(process.stdout.readline())
            self.assertIsNone(process.poll())
        finally:
            timer.cancel()
            process.kill()
            process.wait()
            process.stdout.close()
        self.assertEqual(line["state"], "recording")


class ThreadedQueueTests(unittest.TestCase):
    def loop(self, store, limit):
        self.feed = []
        self.now = 0.0
        return CaptureLoop(
            lambda: self.feed.pop(0),
            store,
            consent=lambda: Consent(allow=[NOTES]),
            interval=0,
            limit=limit,
            clock=lambda: self.now,
        )

    def tick(self, loop, text, window):
        self.feed.append(Capture(NOTES, window, "Notes", text))
        self.now += 1
        loop.tick()

    def test_item_added_while_the_head_is_dropped_during_a_save_is_kept(self):
        for error in (False, True):
            with self.subTest(error=error):
                started, release, stored = threading.Event(), threading.Event(), []

                def store(capture, error=error, stored=stored):
                    if capture.text == "slow":
                        started.set()
                        release.wait(10)
                        if error:
                            raise MemoryError("failed")
                    stored.append(capture.text)

                loop = self.loop(store, limit=1)
                self.tick(loop, "slow", 1)
                worker = threading.Thread(target=loop.drain)
                worker.start()
                self.assertTrue(started.wait(10))
                self.tick(loop, "new", 2)  # drops "slow" from the full queue
                release.set()
                worker.join(10)
                self.assertEqual(stored[-1], "new")
                # Only a capture that was not saved counts as dropped.
                self.assertEqual(
                    (len(loop.queue), loop.attempts, loop.failed, loop.dropped),
                    (0, 0, 0, int(error)),
                )
                # The same text again: queued only if it was never saved.
                self.tick(loop, "slow", 1)
                self.assertEqual(len(loop.queue), int(error))


if __name__ == "__main__":
    unittest.main()
