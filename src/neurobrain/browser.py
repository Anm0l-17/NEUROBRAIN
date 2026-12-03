"""The page in front in Brave, read through AppleScript only when the user asks."""

import csv
import io
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

from .core import MemoryError, NotePolicy


def _applescript_string(source):
    """The page script as one AppleScript string literal: comments dropped, quotes escaped."""
    lines = [line.strip() for line in source.splitlines() if not line.strip().startswith("//")]
    return " ".join(lines).replace("\\", "\\\\").replace('"', '\\"')


_JS = _applescript_string((Path(__file__).parent / "page_blocks.js").read_text(encoding="utf-8"))
SCRIPT = f"""if application "Brave Browser" is not running then error "NB_NOT_RUNNING"
tell application "Brave Browser"
    if (count of windows) is 0 then error "NB_NO_WINDOW"
    if mode of front window is not "normal" then error "NB_PRIVATE"
    set theTab to active tab of front window
    set theURL to URL of theTab
    set pageText to execute theTab javascript "{_JS}"
    return theURL & linefeed & pageText
end tell
"""
_PROBLEMS = {
    "NB_NOT_RUNNING": "Brave is not running",
    "NB_NO_WINDOW": "Brave has no open window",
    "NB_PRIVATE": "The front Brave window is private; private pages are never saved",
    "turned off": "Turn on View > Developer > Allow JavaScript from Apple Events in Brave",
    "-1743": "Allow Terminal to control Brave: System Settings > Privacy & Security > Automation",
}
LIMIT = 6000
# Wikipedia footnote marks ("tracked,[3]") are not the sentence, and "sea.[1] Next" would hide a
# sentence end. Only there: on other pages "arr[1]" is text.
_FOOTNOTE = re.compile(r"\[(?:\d{1,3}|[a-z]|note \d{1,3}|citation needed)\]")
_SENTENCE = re.compile(r"[.!?।][\"'”’)\]]*(?:\s|$)")


def paragraphs(blocks):
    """The page's real paragraphs: sentences of some length that are not mostly links.
    Menus, counters, buttons and link lists fail this; the main article wins over the rest.

    shortcut: layout-free rules, so pages that do not use paragraphs (video sites, apps)
    give nothing and the user highlights instead.
    """
    kept, seen = [], set()
    for block in blocks:
        text = " ".join(str(block.get("text", "")).split())
        if (
            text in seen
            or len(text.split()) < 8
            or not _SENTENCE.search(text)
            or block.get("linked", 0) > 0.4 * len(text)
        ):
            continue
        seen.add(text)
        kept.append((text, bool(block.get("main"))))
    inside = [text for text, main in kept if main]
    return inside or [text for text, _ in kept]


def loose_lines(blocks):
    """For pages that do not use paragraphs: every line of eight words or more, once.
    Counters, buttons, names and menu entries are shorter; link lists are dropped."""
    kept = {}
    for block in blocks:
        raw = str(block.get("text", ""))
        if block.get("linked", 0) > 0.4 * len(" ".join(raw.split())):
            continue
        for line in raw.splitlines():
            line = " ".join(line.split())
            if len(line.split()) >= 8 and not _JUNK_LINE.search(line):
                kept.setdefault(line, None)
    return list(kept)


# Interface lines that are long enough to look like text.
_JUNK_LINE = re.compile(
    r"screen reader support|keyboard shortcuts|\bago\s*·|·\s*[\d,.]+[KkMm]?\s+posts\b", re.I
)


def sheet_lines(text):
    """One sentence per spreadsheet row, each value named by its column: "Name: Adarsh, 1st Dec: 5.32." """
    if not text.strip() or text.lstrip().startswith("<"):
        raise MemoryError("This sheet could not be read. Check you can open it, reload it and try again")
    rows = list(csv.reader(io.StringIO(text)))
    header = [" ".join(h.split()) for h in rows[0]]
    lines = []
    for row in rows[1:]:
        cells = [
            f"{name}: {' '.join(value.split())}" if name else " ".join(value.split())
            for name, value in zip(header, row)
            if value.strip() not in ("", "-")
        ]
        # A row holding only its number or name carries nothing to remember.
        if len(cells) >= 2:
            lines.append(", ".join(cells) + ".")
    return lines


def _page_text(found, address):
    """(text, note) from what the page script returned."""
    footnotes = (urlsplit(address).hostname or "").endswith("wikipedia.org")
    clean = (lambda t: _FOOTNOTE.sub("", t)) if footnotes else (lambda t: t)
    if "selection" in found:
        text = clean(str(found["selection"])).strip()
        if len(text) > LIMIT:
            raise MemoryError(
                f"That is {len(text):,} characters. Highlight a shorter passage (up to {LIMIT:,}) and try again"
            )
        return text, "Saving only your highlighted text. For the whole page, click an empty spot first."
    def cleaned(name):
        return [dict(b, text=clean(str(b.get("text", "")))) for b in found.get(name, []) if isinstance(b, dict)]

    if "sheet" in found:
        all_of_them, kind = sheet_lines(str(found["sheet"])), "rows"
    else:
        all_of_them, kind = paragraphs(cleaned("blocks")) or loose_lines(cleaned("other")), "passages"
    taken, size = [], 0
    for text in all_of_them:
        if size + len(text) + 1 > LIMIT:
            break
        taken.append(text)
        size += len(text) + 1
    if not taken and all_of_them:
        raise MemoryError(
            f"The first paragraph is longer than {LIMIT:,} characters. Highlight part of it and run nbweb again"
        )
    if not taken:
        raise MemoryError(
            "No readable text found (menus, counters and comments are skipped). Open any hidden "
            "text (for example more under a video), or highlight what you want, and run nbweb again"
        )
    note = f"Nothing highlighted: reading the whole page, {len(all_of_them)} {kind} after removing junk."
    if len(taken) < len(all_of_them):
        note += f" Long page: saving the first {len(taken)}. Highlight a passage to choose."
    return "\n".join(taken), note


def whole_page(found):
    """Every line of text the page shows, once each, for the reader model to make sense of."""
    seen, lines = set(), []
    for name in ("blocks", "other"):
        for block in found.get(name, []):
            if not isinstance(block, dict):
                continue
            for line in str(block.get("text", "")).splitlines():
                line = " ".join(line.split())
                if line and line not in seen:
                    seen.add(line)
                    lines.append(line)
    return "\n".join(lines)


def _front_tab(run):
    """(address, page answer) from the front Brave tab, once."""
    try:
        done = run(["/usr/bin/osascript", "-"], input=SCRIPT, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise MemoryError("Brave did not answer. Bring its window to the front and try again") from exc
    if done.returncode:
        for sign, message in _PROBLEMS.items():
            if sign in done.stderr:
                raise MemoryError(message)
        raise MemoryError("Could not read the Brave page")
    address, _, answer = done.stdout.partition("\n")
    return address.strip(), answer


def _own_page(address):
    parts = urlsplit(address)
    return parts.hostname in ("127.0.0.1", "localhost") and parts.port in (8765, 8766)


def read_page(run=subprocess.run, write=None, sleep=time.sleep):
    """(address, text) from the front Brave tab: the highlight, or else the article paragraphs.
    With write and nothing highlighted, write(all the page's text, address) is returned instead.
    NeuroBrain's own page is never read: the user is asked to switch, for up to 20 seconds."""
    for _ in range(10):
        address, answer = _front_tab(run)
        if not _own_page(address):
            break
        sleep(2)
    else:
        raise MemoryError("The front Brave tab is NeuroBrain itself. Press the button, then click the page you want to save")
    if not address.lower().startswith(("http://", "https://")):
        raise MemoryError("Only web pages (http or https) can be saved")
    try:
        found = json.loads(answer)
        if not isinstance(found, dict):
            raise ValueError
    except ValueError as exc:
        raise MemoryError("Brave returned an unreadable page. Reload it and try again") from exc
    parts = urlsplit(address)
    if parts.hostname == "docs.google.com" and parts.path.startswith(("/document/", "/presentation/")):
        if "selection" not in found:
            raise MemoryError(
                "Google Docs and Slides draw their text as a picture and cannot be read. Paste it into Notion and run nb"
            )
    if write and "selection" not in found and "sheet" not in found:
        text, note = whole_page(found), "Nothing highlighted: the reader model is reading the whole page."
        text = write(text, address) if text.strip() else text
    else:
        text, note = _page_text(found, address)
    if not text:
        raise MemoryError("Nothing was read. Highlight the text in Brave and run nbweb again")
    if note:
        print(note, file=sys.stderr)
    return address, NotePolicy.decode(text.encode())
