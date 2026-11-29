"""Which windows may be captured: an opt-in allowlist, deny rules that always win,
and the pause and revoke controls."""

import fcntl
import json
import os
import tempfile
import unicodedata
from pathlib import Path

from .core import MemoryError

# Anchored to the checkout, so a command run from another directory reaches the same file.
DEFAULT_PATH = Path(__file__).resolve().parents[2] / ".neurobrain/consent.json"

# Read from each app's Info.plist on macOS. The config file can add entries, never remove these.
BUILTIN_DENY = (
    "com.apple.Passwords",
    "com.apple.keychainaccess",
    "com.apple.MobileSMS",
    "com.apple.systempreferences",
    "com.apple.SecurityAgent",
    "com.apple.LocalAuthentication.UIAgent",
    "com.apple.loginwindow",
    "com.apple.coreservices.uiagent",
    "com.apple.UserNotificationCenter",
)
# shortcut: private and banking windows are matched by title words only; add browser-specific detection before allowing a real browser
DENIED_TITLE_WORDS = ("private", "incognito", "bank")


def _normalise(value):
    return value.strip().casefold()


def _plain_title(title):
    """Fold fullwidth letters, accents and invisible characters before matching words."""
    folded = unicodedata.normalize("NFKD", title).casefold()
    return "".join(
        c for c in folded if unicodedata.category(c) not in {"Mn", "Cf"}
    ).strip()


def _unique_keys(pairs):
    # json keeps only the last copy of a repeated key, which could drop deny entries.
    if len(pairs) != len(dict(pairs)):
        raise ValueError("repeated key")
    return dict(pairs)


def _read(path):
    try:
        data = json.loads(
            Path(path).read_text(encoding="utf-8"), object_pairs_hook=_unique_keys
        )
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, RecursionError) as exc:
        raise MemoryError(f"Cannot read the consent file: {path}") from exc
    # Unknown keys are rejected so that a misspelt "deny" is never silently ignored.
    if not (
        isinstance(data, dict)
        and set(data) <= {"allow", "deny"}
        and all(
            isinstance(ids, list) and all(isinstance(i, str) for i in ids)
            for ids in data.values()
        )
    ):
        raise MemoryError(
            'Consent file must hold only "allow" and "deny" lists of bundle IDs'
        )
    return data


class Consent:
    def __init__(self, allow=(), deny=()):
        self.allow = frozenset(map(_normalise, allow))
        self.deny = frozenset(map(_normalise, (*BUILTIN_DENY, *deny)))

    @classmethod
    def load(cls, path=DEFAULT_PATH):
        """Read {"allow": [...], "deny": [...]}. No file means nothing is allowed."""
        return cls(**_read(path))

    def allows(self, bundle_id, title):
        # A window that cannot be identified cannot be checked, so it is refused.
        if not (isinstance(bundle_id, str) and isinstance(title, str)):
            return False
        bundle, title = _normalise(bundle_id), _plain_title(title)
        if not bundle or not title or bundle in self.deny:
            return False
        if any(word in title for word in DENIED_TITLE_WORDS):
            return False
        return bundle in self.allow


def _pause_marker(path):
    # A separate file, so pausing works even when the consent file cannot be read.
    # Resolved, so a link and its target share one marker.
    return Path(path).resolve().with_name("capture.paused")


def is_paused(path=DEFAULT_PATH):
    try:
        _pause_marker(path).lstat()
    except FileNotFoundError:
        return False
    except (OSError, RuntimeError):
        return True
    return True


def active_consent(path=DEFAULT_PATH):
    """The consent to apply now, or None while nothing may be captured or saved."""
    if is_paused(path):
        return None
    try:
        return Consent.load(path)
    except MemoryError:
        return None


def pause(path=DEFAULT_PATH):
    marker = _pause_marker(path)
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.touch()


def resume(path=DEFAULT_PATH):
    _pause_marker(path).unlink(missing_ok=True)


def revoke(bundle_id, path=DEFAULT_PATH):
    """Take an app off the allowlist. Rows already saved stay; use forget for those."""
    path = Path(path)
    # Locked on the folder, so commands run at the same time cannot undo each other.
    folder = os.open(path.resolve().parent, os.O_RDONLY)
    try:
        fcntl.flock(folder, fcntl.LOCK_EX)
        _remove_allowed(bundle_id, path.resolve())
    finally:
        os.close(folder)


def _remove_allowed(bundle_id, path):
    data = _read(path)
    allowed = data.get("allow", [])
    kept = [b for b in allowed if _normalise(b) != _normalise(bundle_id)]
    if len(kept) == len(allowed):
        raise MemoryError(f"Not on the allowlist: {bundle_id}")
    data["allow"] = kept
    # Written beside the file and renamed, so a reader never sees half a file.
    handle, temp = tempfile.mkstemp(dir=path.parent, prefix=".consent-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(data, stream, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)
