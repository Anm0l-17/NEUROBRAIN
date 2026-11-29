"""Which windows may be captured: an opt-in allowlist, and deny rules that always win."""

import json
import unicodedata
from pathlib import Path

from .core import MemoryError

DEFAULT_PATH = Path(".neurobrain/consent.json")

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


class Consent:
    def __init__(self, allow=(), deny=()):
        self.allow = frozenset(map(_normalise, allow))
        self.deny = frozenset(map(_normalise, (*BUILTIN_DENY, *deny)))

    @classmethod
    def load(cls, path=DEFAULT_PATH):
        """Read {"allow": [...], "deny": [...]}. No file means nothing is allowed."""
        try:
            data = json.loads(
                Path(path).read_text(encoding="utf-8"), object_pairs_hook=_unique_keys
            )
        except FileNotFoundError:
            return cls()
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
        return cls(**data)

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
