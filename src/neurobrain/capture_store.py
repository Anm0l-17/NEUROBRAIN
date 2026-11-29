"""Save one redacted capture: extract exact quotes, check consent again, then import."""

import sqlite3

from .core import MemoryError, MemoryStore
from .extract import extract_notes


class CaptureStore:
    """The store for CaptureLoop. Returns False to leave a capture queued."""

    def __init__(self, db, notes_root, *, consent, extractor=extract_notes):
        self.db = db
        self.notes_root = notes_root
        self.consent = consent
        self.extractor = extractor
        self.saved = 0

    def __call__(self, capture):
        try:
            return self._save(capture)
        except sqlite3.OperationalError as exc:
            # Another program holds the database: wait, without using up an attempt.
            name = getattr(exc, "sqlite_errorname", "")
            if name.startswith(("SQLITE_BUSY", "SQLITE_LOCKED")):
                return False
            raise

    def _save(self, capture):
        with MemoryStore(self.db, self.notes_root) as store:
            # Forgotten text still on screen is not extracted again.
            if store.is_forgotten(capture.text):
                return True
        try:
            extraction = self.extractor(capture.text, capture.title, "screen-ocr")
        except MemoryError as exc:
            # The model server refuses connections: wait, without using up an attempt.
            # A timeout or HTTP error can be caused by this text, so it counts.
            if isinstance(getattr(exc.__cause__, "reason", None), ConnectionError):
                return False
            raise
        if not extraction["notes"]:
            return True
        # Extraction is slow, so pause or revoke may have arrived since the last check.
        consent = self.consent()
        if consent is None or not consent.allows(capture.bundle_id, capture.title):
            return False
        with MemoryStore(self.db, self.notes_root) as store:
            result = store.import_observation(
                capture.text, extraction, app=capture.bundle_id
            )
        self.saved += not result["duplicate"]
        return True
