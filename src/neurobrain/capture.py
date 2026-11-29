"""Change-triggered capture: debounce, skip unchanged text, bounded queue.

The reader and the store are injected, so the loop runs on fixture records in
tests and on the real window probe later. Nothing here touches the database.
Allowed text is redacted here, before it is hashed, queued or stored.
"""

import threading
from collections import deque
from dataclasses import dataclass, replace

from .core import digest
from .redact import redact

ATTEMPTS = 3


@dataclass(frozen=True)
class Capture:
    bundle_id: str
    window_id: int
    title: str
    text: str


class CaptureLoop:
    def __init__(self, read, store, *, consent, interval=5.0, limit=50, clock):
        """consent() returns the Consent to apply now, or None to capture and save nothing."""
        if limit < 1:
            raise ValueError("limit must be at least 1")
        self.consent = consent
        self.read = read
        self.store = store
        self.interval = interval
        self.clock = clock
        self.limit = limit
        self.queue = deque()
        self.dropped = 0
        self.failed = 0
        self.attempts = 0  # failed saves of the item at the head of the queue
        self.last_read = None
        self.last_hash = {}
        # tick() and drain() may run on different threads. Never held while reading
        # or storing, which are slow.
        self.lock = threading.Lock()

    def tick(self):
        """Read once if the debounce interval has passed; queue only changed, allowed text."""
        now = self.clock()
        gap = None if self.last_read is None else now - self.last_read
        # A negative gap means the clock went back; treat it as an elapsed interval.
        if gap is not None and 0 <= gap < self.interval:
            return False
        self.last_read = now
        if self.consent() is None:
            return False
        capture = self.read()
        if capture is None:
            return False
        # Loaded again, because pause or revoke may arrive while the read runs.
        # Refused text is dropped here, before it is hashed or queued.
        consent = self.consent()
        if consent is None or not consent.allows(capture.bundle_id, capture.title):
            return False
        capture = replace(
            capture, title=redact(capture.title), text=redact(capture.text)
        )
        key = (capture.bundle_id, capture.window_id)
        text_hash = digest(capture.text)
        with self.lock:
            if self.last_hash.get(key) == text_hash:
                return False
            if len(self.queue) >= self.limit:
                # shortcut: drops the oldest capture and counts it; the queue is not persisted, upgrade if captures must survive a crash
                self._forget(self.queue.popleft())
                self.attempts = 0
                self.dropped += 1
            self.last_hash[key] = text_hash
            self.queue.append(capture)
        return True

    def _forget(self, capture):
        """Unmark text that was never saved, so it is queued again when next read."""
        key = (capture.bundle_id, capture.window_id)
        if self.last_hash.get(key) == digest(capture.text):
            del self.last_hash[key]

    def drain(self):
        """Save queued captures in arrival order; returns how many the store took.

        Never raises. Consent is checked before each save. A paused loop keeps its queue;
        an app that is no longer allowed has its queued items discarded. A store that
        returns False keeps the item for a later call. A store that raises is tried
        ATTEMPTS times over successive calls, then the item is dropped and counted.
        """
        saved = 0
        while True:
            consent = self.consent()
            with self.lock:
                if consent is None or not self.queue:
                    return saved
                capture = self.queue[0]
                if not consent.allows(capture.bundle_id, capture.title):
                    self._forget(self.queue.popleft())
                    self.attempts = 0
                    continue
            try:
                took, error = self.store(capture) is not False, False
            except Exception:  # a failing item must not stop the host
                took, error = False, True
            if not (took or error):
                return saved
            saved += took
            with self.lock:
                if not self.queue or self.queue[0] is not capture:
                    # Pushed out of the full queue while it was being stored.
                    if took:
                        self.dropped -= 1
                        key = (capture.bundle_id, capture.window_id)
                        self.last_hash.setdefault(key, digest(capture.text))
                    continue
                if error:
                    self.attempts += 1
                    if self.attempts < ATTEMPTS:
                        return saved
                    self.failed += 1
                self.queue.popleft()
                self.attempts = 0
