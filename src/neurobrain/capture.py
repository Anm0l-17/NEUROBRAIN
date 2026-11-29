"""Change-triggered capture: debounce, skip unchanged text, bounded queue.

The reader and the store are injected, so the loop runs on fixture records in
tests and on the real window probe later. Nothing here touches the database.
"""

from collections import deque
from dataclasses import dataclass

from .core import digest


@dataclass(frozen=True)
class Capture:
    bundle_id: str
    window_id: int
    title: str
    text: str


class CaptureLoop:
    def __init__(self, read, store, *, consent, interval=5.0, limit=50, clock):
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
        self.last_read = None
        self.last_hash = {}

    def tick(self):
        """Read once if the debounce interval has passed; queue only changed, allowed text."""
        now = self.clock()
        gap = None if self.last_read is None else now - self.last_read
        # A negative gap means the clock went back; treat it as an elapsed interval.
        if gap is not None and 0 <= gap < self.interval:
            return False
        self.last_read = now
        capture = self.read()
        # Refused text is dropped here, before it is hashed or queued.
        if capture is None or not self.consent.allows(capture.bundle_id, capture.title):
            return False
        key = (capture.bundle_id, capture.window_id)
        text_hash = digest(capture.text)
        if self.last_hash.get(key) == text_hash:
            return False
        self.last_hash[key] = text_hash
        if len(self.queue) >= self.limit:
            # shortcut: drops the oldest capture and counts it; the queue is not persisted, upgrade if captures must survive a crash
            dropped = self.queue.popleft()
            self.dropped += 1
            dropped_key = (dropped.bundle_id, dropped.window_id)
            # Forget the dropped text as "seen" so it is saved again when read next.
            if self.last_hash.get(dropped_key) == digest(dropped.text):
                del self.last_hash[dropped_key]
        self.queue.append(capture)
        return True

    def drain(self):
        """Save queued captures in arrival order; returns how many were saved.

        An item leaves the queue only after its save succeeds, so a failed save is retried.
        """
        saved = 0
        while self.queue:
            self.store(self.queue[0])
            self.queue.popleft()
            saved += 1
        return saved
