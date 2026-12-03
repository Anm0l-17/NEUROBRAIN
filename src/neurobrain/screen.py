"""Pipe OCR from the locally built approved-window helper into policy checks."""

import json
import re
import subprocess
from pathlib import Path

from .core import MemoryError, NotePolicy


# The panel under the editor (its row of tab names) and the bar at the bottom end the file.
_PANEL = re.compile(r"\b(PROBLEMS|OUTPUT|DEBUG CONSOLE|TERMINAL|PORTS)\b.*\b(OUTPUT|DEBUG CONSOLE|TERMINAL|PORTS)\b")
_STATUS = re.compile(r"\bLn \d+, ?Col \d+")
_FILE = re.compile(r"\.(md|txt|py|js|jsx|ts|tsx|json|swift|java|c|h|cpp|html|css|sh|yml|toml)\b", re.I)
_FILE_NAME = re.compile(r"[\w-]+(?:\.[\w-]+)*" + _FILE.pattern)
_CRUMB = re.compile(r"›| > ")
_MARKER = re.compile(r"^(#{1,6}\s|[-*•]\s|\d{1,3}[.)]\s)")
_GUTTER = re.compile(r"^(\d{1,5})\s+(?=\S)")


def _without_line_numbers(rows, left_of_text):
    """Line numbers read into the same box as their line: cut them and move the box right."""
    numbered = [r for r in rows if _GUTTER.match(r["text"])]
    values = [int(_GUTTER.match(r["text"]).group(1)) for r in numbered]
    rising = len(values) >= 2 and values == sorted(set(values))
    # One numbered line counts only when it starts left of the text below it.
    alone = len(values) == 1 and left_of_text is not None and 0.008 < left_of_text - numbered[0]["x"] < 0.07
    if not (rising or alone):
        return rows
    out = []
    for r in rows:
        match = _GUTTER.match(r["text"])
        if match:
            cut = r["w"] * len(match.group()) / len(r["text"])
            r = dict(r, text=r["text"][match.end() :], x=r["x"] + cut, w=r["w"] - cut)
            if left_of_text is not None and abs(r["x"] - left_of_text) <= 0.025:
                r["x"] = left_of_text
        out.append(r)
    return out


def _best_reading(rows):
    """The window is read twice, in different strips, because one reading skips or garbles
    lines: where readings cover the same spot, keep the longer, more trusted one."""
    kept = []
    for r in sorted(rows, key=lambda r: r.get("c", 1) * len(r["text"]), reverse=True):
        if not any(
            abs((r["y"] + r["h"] / 2) - (k["y"] + k["h"] / 2)) <= 0.5 * min(r["h"], k["h"])
            and min(r["x"] + r["w"], k["x"] + k["w"]) - max(r["x"], k["x"]) > 0.3 * min(r["w"], k["w"])
            for k in kept
        ):
            kept.append(r)
    return kept


def _join_pieces(rows):
    """The recognizer often returns one screen line as several boxes: join neighbours on a
    row. The wider gap after the side bar or the line numbers keeps those apart."""
    widths = sorted(r["w"] / len(r["text"]) for r in rows if len(r["text"]) >= 5)
    if not widths:
        return rows
    reach = 2.5 * widths[len(widths) // 2]  # two and a half character widths
    lines = []
    for r in sorted(rows, key=lambda r: r["y"] + r["h"] / 2):
        middle = r["y"] + r["h"] / 2
        if lines and middle - lines[-1][0] <= 0.5 * r["h"]:
            lines[-1][1].append(r)
        else:
            lines.append((middle, [r]))
    out = []
    for _, pieces in lines:
        joined = None
        for r in sorted(pieces, key=lambda r: r["x"]):
            if joined and r["x"] - (joined["x"] + joined["w"]) <= reach:
                joined["text"] += " " + r["text"]
                joined["w"] = max(joined["w"], r["x"] + r["w"] - joined["x"])
            else:
                joined = dict(r)
                out.append(joined)
    return sorted(out, key=lambda r: (r["y"], r["x"]))


def _sentence_rows(rows):
    return [r for r in rows if len(re.findall(r"[^\W\d_]{2,}", r["text"])) >= 4]


def _editor_left(prose):
    """The leftmost edge carrying a good share of the sentence text, so a chat panel on the
    right never replaces the editor and a stray side-bar entry is ignored."""
    if not prose:
        return None

    def weight(x):
        return sum(len(p["text"]) for p in prose if abs(p["x"] - x) <= 0.012)

    most = max(weight(p["x"]) for p in prose)
    return min(p["x"] for p in prose if weight(p["x"]) >= min(0.35 * most, 100))


def editor_text(lines):
    """The paragraph text of the editor from recognized window lines, without menus,
    the file list, tabs, line numbers, the terminal panel or the status bar.

    shortcut: layout heuristic (the leftmost edge carrying much of the sentence text is the
    editor); VS Code Zen Mode removes the clutter entirely if a layout defeats it.
    """
    usable = [
        dict(r, text=r["text"].strip())
        for r in lines
        if isinstance(r, dict)
        and isinstance(r.get("text"), str)
        and r["text"].strip()
        and all(isinstance(r.get(k), (int, float)) for k in "xywh")
    ]
    rows = _join_pieces(_best_reading(usable))
    # Roughly where the editor starts: the left edge of the sentences that name no file.
    edge = _editor_left([r for r in _sentence_rows(rows) if r["x"] < 0.75 and not _FILE.search(r["text"])])
    # Tabs and the file path sit at the top of the editor; the file starts below the lowest
    # of them. File names in the side bar are left of the editor and do not count.
    header = max(
        (
            r["y"]
            for r in rows
            if r["y"] < 0.2
            and (edge is None or r["x"] >= edge - 0.06)
            and _FILE.search(r["text"])
            and not r["text"].endswith((".", "!", "?"))
            and (_CRUMB.search(r["text"]) or len(r["text"].split()) <= 8 or len(_FILE.findall(r["text"])) > 1)
        ),
        default=-1.0,
    )
    rows = [r for r in rows if r["y"] > header + 0.008]
    plain = [r["x"] for r in _sentence_rows(rows) if not _GUTTER.match(r["text"])]
    rows = _without_line_numbers(rows, max(set(plain), key=plain.count) if plain else None)
    prose = [r for r in _sentence_rows(rows) if r["x"] < 0.75]
    left = _editor_left([r for r in prose if not _FILE.search(r["text"])] or prose)
    if left is None:
        return ""
    first = min(p["y"] for p in prose if abs(p["x"] - left) <= 0.012)
    cut = min(
        (r["y"] for r in rows if r["y"] > first and (_PANEL.search(r["text"]) or _STATUS.search(r["text"]))),
        default=2.0,
    )
    column = [
        r
        for r in rows
        # The bar at the bottom reads as scraps ("0A0" for its error and warning counts).
        if r["y"] < min(cut - 0.012, 0.955)
        and left - 0.015 <= r["x"] <= left + 0.12
        and not r["text"].isdigit()
        and (len(r["text"]) >= 6 or re.search(r"[^\W\d_]{2,}", r["text"]))
    ]
    if not column:
        return ""
    right = max(r["x"] + r["w"] for r in column)
    out = ""
    previous = None
    for r in column:
        if previous is None:
            out = r["text"]
        else:
            # A soft-wrapped line reaches the right edge and stops mid-sentence.
            wrapped = (
                previous["x"] + previous["w"] >= left + 0.72 * (right - left)
                and not re.search(r"[.!?:;{}]$", previous["text"])
                and not previous["text"].startswith("#")
                and not _MARKER.match(r["text"])
                and r["y"] - previous["y"] <= 2.2 * previous["h"]
            )
            if wrapped and out.endswith("-"):
                out += r["text"]
            else:
                out += (" " if wrapped else "\n") + r["text"]
        previous = r
    return out


def window_text(lines):
    """Everything read from the window in reading order, line numbers cut: for the reader model."""
    usable = [
        dict(r, text=r["text"].strip())
        for r in lines
        if isinstance(r, dict)
        and isinstance(r.get("text"), str)
        and r["text"].strip()
        and all(isinstance(r.get(k), (int, float)) for k in "xywh")
    ]
    rows = _join_pieces(_best_reading(usable))
    # The status bar at the bottom (cursor position, encoding) says nothing about the file.
    rows = [r for r in rows if r["y"] < 0.94 and not _STATUS.search(r["text"]) and r["text"] != "Restricted Mode"]
    return "\n".join(_GUTTER.sub("", r["text"]) for r in rows)


class EditorReader:
    """One read of the VS Code window in front, editor text only."""

    def __init__(self, helper=None):
        self.helper = helper or Path(__file__).resolve().parents[2] / ".neurobrain/window-probe"

    def read(self, whole=False):
        try:
            done = subprocess.run(
                [str(self.helper), "--read-front"], capture_output=True, timeout=90, check=False
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise MemoryError("Screen helper unavailable; build it with swiftc") from exc
        if done.returncode:
            reason = done.stderr.decode(errors="replace")
            if "denied" in reason:
                raise MemoryError(
                    "Allow Terminal in System Settings > Privacy & Security > Screen Recording, "
                    "then quit and reopen Terminal"
                )
            if "wrongApp" in reason:
                raise MemoryError("VS Code did not come to the front within 20 seconds. Run it again and click VS Code")
            detail = next((l for l in reason.splitlines() if l.startswith("Capture")), "no reason given")
            raise MemoryError(f"Screen reading stopped ({detail}). Keep the VS Code window in front and run it again")
        try:
            result = json.loads(done.stdout[:1_000_000])
            title = result["title"]
            text = window_text(result["lines"]) if whole else editor_text(result["lines"])
        except (ValueError, TypeError, KeyError) as exc:
            raise MemoryError("Invalid screen helper response") from exc
        if not isinstance(title, str):
            raise MemoryError("Invalid screen helper response")
        if not title.strip():
            # VS Code's own title bar can leave the window unnamed: use the file name on screen.
            title = next(
                (m.group() for l in result["lines"] if (m := _FILE_NAME.search(str(l.get("text", ""))))),
                "VS Code window",
            )
        if title.startswith(("Welcome", "Settings")):
            raise MemoryError("Open the text file in VS Code first, not the Welcome or Settings tab")
        if not text:
            raise MemoryError("No sentences found in the editor. Zoom in (Cmd +) or use Zen Mode (Cmd+K Z)")
        return title, NotePolicy.decode(text.encode())


class ScreenReader:
    def __init__(self, title):
        if not title.strip():
            raise MemoryError("An exact approved window title is required")
        self.title = title
        self.helper = Path(__file__).resolve().parents[2] / ".neurobrain/window-probe"
        self.window_id = None

    def run(self, *args):
        try:
            result = subprocess.run(
                [str(self.helper), *args], capture_output=True, timeout=25, check=False
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise MemoryError(
                "Screen helper unavailable; build it using Observation Quickstart"
            ) from exc
        if result.returncode or len(result.stdout) > 100000:
            raise MemoryError(
                "Screen observation stopped: check recording permission and approved foreground window"
            )
        try:
            return json.loads(result.stdout)
        except (ValueError, TypeError) as exc:
            raise MemoryError("Invalid screen helper response") from exc

    def read(self):
        result = self.run("--read", self.title)
        if (
            not isinstance(result, dict)
            or type(result.get("window_id")) is not int
            or not isinstance(result.get("text"), str)
        ):
            raise MemoryError("Missing screen observation")
        current = result["window_id"]
        if self.window_id is not None and self.window_id != current:
            raise MemoryError("Approved window changed; start a new session")
        self.window_id = current
        return NotePolicy.decode(result["text"].encode())

    def check(self):
        if self.window_id is None:
            raise MemoryError("No approved observation")
        self.run("--check", self.title, str(self.window_id))
