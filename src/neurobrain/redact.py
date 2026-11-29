"""Remove token-, key- and email-shaped strings before extraction and storage.

Shape matching only: a secret in another shape, or one that OCR splits or misreads,
is not removed.
"""

import re

from .core import CREDENTIAL

MARK = "[redacted]"

_PATTERNS = [
    re.compile(pattern, flags)
    for pattern, flags in (
        # A whole key block, or everything after the header if the end is off screen.
        (
            r"-----BEGIN [A-Z ]{0,30}PRIVATE KEY(?: BLOCK)?-----.*?"
            r"(?:-----END [A-Z ]{0,30}PRIVATE KEY(?: BLOCK)?-----|\Z)",
            re.DOTALL,
        ),
        # Password and key assignments: the rest of the line, as passphrases hold spaces.
        (
            r"(?:password|passwd|pwd|secret|token|authorization|api[_ -]?key|access[_ -]?key|secret[_ -]?key)"
            # A suffix is digits (PASSWORD1) or starts "_" or "-", so "Secretary:" stays.
            r"(?:\d{1,4})?(?:[_-][\w-]{0,32})?[\"']?\s*[:=]\s*[^\n]+",
            re.IGNORECASE,
        ),
        (r"\bBearer\s+[\w.~+/=-]{8,}", re.IGNORECASE),
        (r"(?<![A-Za-z0-9])[spr]k[-_][\w-]{16,}", 0),
        (r"(?<![A-Za-z0-9])(?:gh[pousr]_|github_pat_)\w{20,}", 0),
        (r"(?<![A-Za-z0-9])(?:AKIA|ASIA)[0-9A-Z]{16}", 0),
        (r"(?<![A-Za-z0-9])AIza[\w-]{30,}", 0),
        (r"(?<![A-Za-z0-9])xox[abposr]-[\w-]{10,}", 0),
        (r"(?<![A-Za-z0-9])eyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]{5,}", 0),
        # user:password@ inside a URL
        (r"(?<=://)[^/\s:@]{1,64}:[^/\s@]{1,128}@", 0),
        (r"[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63})+", 0),
    )
] + [CREDENTIAL]  # last, so redacted text can never be refused as a credential


def redact(text):
    for pattern in _PATTERNS:
        text = pattern.sub(MARK, text)
    return text
