"""The v5 sealed-test builder. Needs pyarrow: uv run --no-project --with pyarrow python -m unittest ..."""

import csv
import importlib.util
import json
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
AVAILABLE = bool(importlib.util.find_spec("pyarrow"))
if AVAILABLE:
    sys.path.insert(0, str(ROOT / "scripts"))
    import build_sealed_v5 as b


def scenario(kind, tag):
    low, _, stale = b.KINDS[kind] if AVAILABLE else (0, 0, False)
    return {"id": tag, "kind": kind, "question": f"Zorvex question {tag}?",
            "lines": [f"zorvex note {tag} number {n}" for n in range(5)],
            "gold": list(range(low)), "stale": [4] if stale else []}


@unittest.skipUnless(AVAILABLE, "pyarrow not installed")
class SealedTestV5(unittest.TestCase):
    def test_answer_cells(self):
        for cell, want in (("2", [1]), ("1, 3", [0, 2]), ("3 and 1", [0, 2]), ("None", []), ("", [])):
            self.assertEqual(b.numbers(cell), want, cell)
        for cell in ("13", "6", "0", "1.3", "x", "2 2"):
            self.assertIsNone(b.numbers(cell), cell)

    def test_problems(self):
        seen = ({"old question"}, {"old line"})
        good = scenario("update", "a")
        self.assertEqual(b.problems(good, seen), [])
        for change in ({"stale": []}, {"gold": [4]}, {"gold": None}, {"question": "Old  Question?"},
                       {"lines": [*good["lines"][:4], "OLD line"]}, {"lines": [*good["lines"][:4], "Daniel left"]},
                       {"lines": good["lines"][:4]}, {"kind": "other"}):
            self.assertTrue(b.problems(good | change, seen), change)

    def test_spreadsheet_exports(self):
        header = "Kind;Question;Line 1;line2;line3;line4;line5;Answer ;outdated"
        row = "direct;what time now?;note one;note two;note three;note four;note five;2;"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "member1.CSV"
            path.write_text(f"{header}\n{row}\n;;;;;;;;\n", encoding="utf-8-sig")
            rows = b.load(path)
            self.assertEqual([(r["id"], r["gold"], r["lines"][0]) for r in rows], [("member1-02", [1], "note one")])
            for text, why in ((b"title\n", "missing"), ("kind\u2019".encode("utf-16"), "UTF-8")):
                path.write_bytes(text)
                with self.assertRaisesRegex(SystemExit, why):
                    b.load(path)
            with self.assertRaisesRegex(SystemExit, "already exists"):
                b.save(path, [])
        good = scenario("direct", "s")
        for cell in ("#NAME?", "45721", "05-Mar", "TRUE"):
            self.assertTrue(b.problems(good | {"lines": [*good["lines"][:4], cell]}, (set(), set())), cell)
        self.assertTrue(b.problems(good | {"question": "Old question"}, ({b.norm("old  question ?")}, set())))
        money = good | {"lines": ["it costs $5", "it costs ₹5", "change is -2", "change is +2", "other note"]}
        self.assertEqual(b.problems(money, (set(), set())), [])

    def test_blind_labels_map_back_to_the_authors_lines(self):
        rows = [scenario("several", "x"), scenario("none", "y"), scenario("direct", "z")]
        shown = {x["id"]: x["lines"] for x in b.blind(rows)}
        cite = [k for k, text in shown["x"].items() if text in rows[0]["lines"][:2]]
        agreed, differ = b.compare(rows, [{"id": "x", "cite": cite}, {"id": "y", "cite": []}])
        self.assertEqual([r["id"] for r in agreed], ["x", "y"])
        self.assertEqual([(r["id"], got) for r, got in differ], [("z", None)])
        self.assertNotIn("gold", b.blind(rows)[0])

    def test_build_makes_150_rows_and_never_rewrites_a_frozen_file(self):
        with tempfile.TemporaryDirectory() as directory:
            d = Path(directory)
            team = [d / f"member{n}.csv" for n in range(1, 5)]
            for n, path in enumerate(team[:2]):  # two members' files arrived; Opus covers the other two
                with path.open("w", newline="") as f:
                    w = csv.writer(f)
                    w.writerow("kind,question,line1,line2,line3,line4,line5,answer,outdated".split(","))
                    for kind in b.KINDS:
                        for i in range(b.PER_MEMBER):
                            r = scenario(kind, f"t{n}-{kind}-{i}")
                            w.writerow([kind, r["question"], *r["lines"],
                                        " ".join(str(g + 1) for g in r["gold"]) or "none",
                                        " ".join(str(s + 1) for s in r["stale"])])

            def pool(name, per):
                path = d / name
                rows = [scenario(k, f"{name}-{k}-{i}") for k in b.KINDS for i in range(per)]
                path.write_text("".join(json.dumps(r | {"verifier_gold": r["gold"]}) + "\n" for r in rows))
                return path, rows

            haiku, haiku_rows = pool("haiku", b.PER_MODEL + 3)
            opus, _ = pool("opus", 6)
            out = d / "eval_new_sealed.jsonl"
            with mock.patch.multiple(b, TEAM=team, MODEL=haiku, OPUS=opus, OUT=out):
                b.build()
                first = out.read_bytes()
                b.build()
                self.assertEqual(out.read_bytes(), first)
                built = [json.loads(line) for line in first.decode().splitlines()]
                self.assertEqual(len(built), 150)
                who = Counter(r["source"].split("_")[1] for r in built)
                self.assertEqual(who, {"team": 24, "opus": 24, "haiku": 102})
                for r in built:
                    self.assertEqual(len(r["evidence"]), 5)
                    self.assertEqual(len(r["target"]), b.KINDS[r["source"].rsplit("_", 1)[1]][0])
                haiku.write_text("".join(json.dumps(r | {"verifier_gold": r["gold"]}) + "\n"
                                         for r in haiku_rows[1:]))
                team[0].write_text(team[0].read_text().replace("t0-direct-0 number 1", "t0 changed"))
                with self.assertRaisesRegex(SystemExit, "frozen"):
                    b.build()
                out.with_suffix(".sha256").unlink()  # deleting the hash alone must not unfreeze it
                with self.assertRaisesRegex(SystemExit, "frozen"):
                    b.build()
                self.assertEqual(out.read_bytes(), first)
                opus.write_text("")  # and too few rows is refused, not padded
                out.unlink()
                with self.assertRaisesRegex(SystemExit, "Not enough"):
                    b.build()

if __name__ == "__main__":
    unittest.main()
