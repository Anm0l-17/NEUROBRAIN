"""Build and freeze the v5 sealed test (reports/selector_v5/PASS_RULE.md, section 3).

Run each as: uv run --no-project --with pyarrow python scripts/build_sealed_v5.py ...
  check FILE.csv                  problems in one team member's file
  blind ROWS OUT.jsonl            unlabelled copy, lines shuffled and lettered, for the blind labeller
  compare ROWS LABELS [AGREED]    rows the labeller disagrees on; optionally save the agreed ones
  build                           team CSVs, opus_rows.jsonl, model_rows.jsonl -> eval_new_sealed.jsonl, sha256
ROWS is a team CSV or a jsonl of scenarios in data/selector_v4/teacher_rows.jsonl's schema.
"""

import csv
import hashlib
import io
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_selector_data import MAX_LINE, render  # noqa: E402  (same row format as v3)
from build_selector_v4 import BANNED  # noqa: E402  (fixture facts and the update file's held-out names)

DIR = ROOT / "data/selector_v5"
TEAM = [DIR / f"team/member{n}.csv" for n in range(1, 5)]
MODEL = DIR / "model_rows.jsonl"
OPUS = DIR / "opus_rows.jsonl"
OUT = DIR / "eval_new_sealed.jsonl"
# kind: (fewest, most lines to cite, needs an outdated line)
KINDS = {"direct": (1, 1, False), "several": (2, 3, False), "update": (1, 2, True),
         "original": (1, 2, False), "change": (2, 3, False), "none": (0, 0, False)}
PER_MEMBER, PER_OUTSIDE, PER_MODEL = 2, 8, 17  # per kind: 4 x 2 team (or Opus) + 17 Haiku = 25, 150 in all
SEED = 53
COLUMNS = ["kind", "question", "line1", "line2", "line3", "line4", "line5", "answer", "outdated"]


def norm(text):
    """Ignores case, spacing and closing punctuation, but keeps symbols: $5 and ₹5 differ."""
    return " ".join(text.casefold().split()).rstrip(" .?!")


def numbers(cell):
    """'2', '1 3', '1,3' or 'none' -> 0-based indexes; None if unreadable."""
    cell = cell.strip().lower()
    if cell in ("", "none"):
        return []
    parts = [p for p in re.split(r"[\s,;+&]+|and", cell) if p]
    if not parts or any(p not in "12345" or len(p) != 1 for p in parts) or len(set(parts)) != len(parts):
        return None
    return sorted(int(p) - 1 for p in parts)


def load(path):
    path = Path(path)
    if path.suffix.lower() != ".csv":
        with path.open(encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        sys.exit(f"{path.name}: not UTF-8 text; save it again as 'CSV UTF-8'")
    delimiter = max(",;\t", key=text.split("\n", 1)[0].count)  # some locales export ';'
    table = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    header = [h.lower().replace(" ", "") for h in table[0]] if table else []
    if missing := [c for c in COLUMNS if c not in header]:
        sys.exit(f"{path.name}: the first row must name the columns; missing {', '.join(missing)}")
    rows = []
    for number, cells in enumerate(table[1:], 2):  # number = the row the spreadsheet shows
        if not any(c.strip() for c in cells):
            continue
        r = dict(zip(header, (" ".join(c.split()) for c in cells), strict=False))
        rows.append({"id": f"{path.stem}-{number:02}", "kind": r.get("kind", "").lower(),
                     "question": r.get("question", ""), "lines": [r.get(f"line{n}", "") for n in range(1, 6)],
                     "gold": numbers(r.get("answer", "")), "stale": numbers(r.get("outdated", ""))})
    return rows


def seen_before():
    """Every question and evidence line any earlier split or teacher file used."""
    questions, lines = set(), set()
    v5 = [DIR / n for n in ("train.jsonl", "dev.jsonl", "teacher_rows.jsonl")]  # not model_rows: they are the test
    paths = [q for v in (1, 2, 3, 4) for q in sorted((ROOT / f"data/selector_v{v}").glob("*.jsonl"))]
    for path in paths + [q for q in v5 if q.exists()]:
        for r in load(path):
            questions.add(norm(r["question"]))
            lines.update(norm(t) for t in ([e["text"] for e in r["evidence"]] if "evidence" in r else r["lines"]))
    return questions, lines


def problems(r, seen):
    """Why this scenario cannot go into the test; empty if it can."""
    kind, lines, gold, stale = r.get("kind"), r.get("lines") or [], r.get("gold"), r.get("stale")
    if kind not in KINDS:
        return [f"kind must be one of {', '.join(KINDS)}"]
    if not r.get("question") or len(lines) != 5 or not all(lines) or len(set(map(norm, lines))) != 5:
        return ["needs a question and five different, non-empty lines"]
    if any(len(t.split()) < 2 for t in [r["question"], *lines]):
        return ["the question and each line need two or more words (did the spreadsheet turn one into a "
                "number, date or formula error?)"]
    if gold is None or stale is None or not set(gold) | set(stale) <= set(range(5)):
        return ["answer/outdated must be line numbers 1 to 5, or none"]
    low, high, needs_stale = KINDS[kind]
    found = []
    if not low <= len(gold) <= high:
        found.append(f"a '{kind}' row cites {low} to {high} lines, not {len(gold)}")
    if bool(stale) != needs_stale:
        found.append(f"a '{kind}' row {'needs an' if needs_stale else 'has no'} outdated line")
    if set(gold) & set(stale):
        found.append("a line cannot be both the answer and outdated")
    if any(len(t) > MAX_LINE for t in lines):
        found.append(f"a line is longer than {MAX_LINE} characters")
    if hit := BANNED.search(" ".join([r["question"], *lines])):
        found.append(f"uses a reserved word or name: {hit.group(0)!r}")
    if norm(r["question"]) in seen[0] or any(norm(t) in seen[1] for t in lines):
        found.append("repeats a question or line from earlier data")
    return found


def team_rows(path, seen):
    rows = load(path)
    found = [f"{r['id']}: {p}" for r in rows for p in problems(r, seen)]
    count = Counter(r["kind"] for r in rows)
    found += [f"{path.name}: {count[k]} '{k}' rows, needs {PER_MEMBER}" for k in KINDS if count[k] != PER_MEMBER]
    return rows, found


def order(rid):
    """The shuffled line order the blind labeller saw: letter i is line order(rid)[i]."""
    return random.Random(rid).sample(range(5), 5)


def blind(rows):
    return [{"id": r["id"], "question": r["question"],
             "lines": {chr(65 + i): r["lines"][j] for i, j in enumerate(order(r["id"]))}} for r in rows]


def compare(rows, labels):
    """(agreed rows, [(row, labeller's indexes or None)]); a missing or malformed label disagrees."""
    cited = {x.get("id"): x.get("cite") for x in labels}
    agreed, differ = [], []
    for r in rows:
        got = cited.get(r["id"])
        if isinstance(got, list) and all(c in list("ABCDE") for c in got):
            got = sorted({order(r["id"])[ord(c) - 65] for c in got})
        else:
            got = None
        if got is not None and got == r["gold"]:
            agreed.append(r | {"verifier_gold": got})
        else:
            differ.append((r, got))
    return agreed, differ


def build():
    """Per kind: 17 Haiku rows, plus 8 that come from the team files first and Claude Opus rows for the rest."""
    seen = seen_before()
    if not MODEL.exists():
        sys.exit(f"Missing: {MODEL.name}")
    chosen, found, asked = [], [], set()
    for path in (p for p in TEAM if p.exists()):  # any team file that arrived; Opus fills the gap
        rows, bad = team_rows(path, seen)
        found += bad
        for r in rows:
            if norm(r["question"]) in asked:
                found.append(f"{r['id']}: question already used by another team row")
            asked.add(norm(r["question"]))
            chosen.append(("team", r))
    if found:
        sys.exit("\n".join(found))

    def fill(path, who, count, quota):  # rows both model passes labelled the same way, in a seeded order
        pool = load(path) if path.exists() else []
        random.Random(SEED).shuffle(pool)
        for r in pool:
            if count[r.get("kind")] < quota and not problems(r, seen) and norm(r["question"]) not in asked \
                    and r.get("verifier_gold") == r["gold"]:
                count[r["kind"]] += 1
                asked.add(norm(r["question"]))
                chosen.append((who, r))

    outside, haiku = Counter(r["kind"] for _, r in chosen), Counter()
    fill(OPUS, "opus", outside, PER_OUTSIDE)
    fill(MODEL, "haiku", haiku, PER_MODEL)
    short = {k: (PER_OUTSIDE - outside[k], PER_MODEL - haiku[k]) for k in KINDS
             if outside[k] < PER_OUTSIDE or haiku[k] < PER_MODEL}
    if short:
        sys.exit(f"Not enough usable rows, short by (team or Opus, Haiku): {short}")
    rng = random.Random(SEED)
    out = [render(rng, f"new_{who}_{r['kind']}", r["question"], r["lines"], range(5), set(r["gold"]), r["stale"])
           for who, r in chosen]
    data = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out).encode()
    digest = hashlib.sha256(data).hexdigest()
    record = OUT.with_suffix(".sha256")
    if (OUT.exists() and OUT.read_bytes() != data) or (record.exists() and record.read_text().split()[:1] != [digest]):
        sys.exit(f"{OUT.name} is frozen; refusing to write different rows")
    OUT.write_bytes(data)
    if not record.exists():  # later lines (v4's score) must survive a rebuild
        record.write_text(f"{digest}  {OUT.name}\n")
    print(f"{len(out)} rows, sha256 {digest}")


def save(path, rows):
    if Path(path).exists():  # never overwrite a test, team file or model rows
        sys.exit(f"{path} already exists; choose a new name")
    with Path(path).open("x", encoding="utf-8") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


def main(command, *args):
    if command == "build":
        build()
    elif command == "check":
        rows, found = team_rows(Path(args[0]), seen_before())
        print("\n".join(found) or f"{len(rows)} rows, no problems")
        sys.exit(bool(found))
    elif command == "blind":
        save(args[1], blind(load(args[0])))
    elif command == "compare":
        agreed, differ = compare(load(args[0]), load(args[1]))
        for r, got in differ:
            say = "no answer" if got is None else [i + 1 for i in got] or "none"
            print(f"{r['id']} ({r['kind']}) {r['question']}\n   author: "
                  f"{[i + 1 for i in r['gold'] or []] or 'none'}  labeller: {say}")
        print(f"{len(agreed)} agree, {len(differ)} differ")
        if len(args) > 2:
            save(args[2], agreed)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(*sys.argv[1:] or ["help"])
