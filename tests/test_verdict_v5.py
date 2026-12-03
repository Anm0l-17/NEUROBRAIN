"""The v5 verdict script against the real v2, v3 and v4 sealed outputs, and each decision branch."""

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "reports/selector_v3"))
import verdict_v5  # noqa: E402
from verdict_v5 import decide, score, verdict  # noqa: E402

V3 = ROOT / "reports/selector_v3"
V4 = ROOT / "reports/selector_v4"


def run(sealed, update):
    rows, _, meets, checks, outcome = verdict(sealed, update)
    return sum(ok for *_, ok in rows), meets, {name for name, *_, ok in checks if not ok}, outcome


class VerdictTests(unittest.TestCase):
    def test_v4_ties_itself_and_waits_for_the_new_test(self):
        passed, meets, worse, outcome = run(V4 / "adapter_eval.json", V4 / "adapter_update_eval.json")
        self.assertEqual((passed, meets, worse), (8, True, set()))
        self.assertIn("PENDING", outcome)

    def test_v3_meets_the_mark_but_would_not_replace_v4(self):
        passed, meets, worse, outcome = run(V3 / "adapter_eval.json", V3 / "adapter_update_eval.json")
        self.assertEqual((passed, meets), (8, True))
        self.assertEqual(worse, {"stale", "club", "dues"})
        self.assertIn("does NOT replace", outcome)

    def test_v2_fails(self):
        passed, meets, _, outcome = run(V3 / "adapter_v2_eval.json", V3 / "adapter_v2_update_eval.json")
        self.assertEqual((passed, meets), (6, False))
        self.assertIn("FAILS", outcome)

    def test_each_required_item_and_the_seven_of_nine_mark(self):
        same = {"current": 92, "stale": 2, "club": 6, "dues": 2, "new": 100}
        everything = set(range(1, 10))
        self.assertIn("REPLACES", decide(everything - {3, 4}, same, same)[2])
        self.assertIn("FAILS", decide(everything - {1, 3, 4}, same, same)[2])
        for item in (2, 5, 7):
            self.assertIn("FAILS", decide(everything - {item}, same, same)[2])

    def test_one_worse_count_keeps_v4(self):
        v4 = {"current": 92, "stale": 2, "club": 6, "dues": 2, "new": 100}
        for name, value in (("current", 91), ("stale", 3), ("club", 5), ("dues", 1), ("new", 99)):
            self.assertIn("does NOT replace", decide(set(range(1, 10)), v4 | {name: value}, v4)[2], name)

    def test_new_test_path_refuses_every_output_it_cannot_trust(self):
        with tempfile.TemporaryDirectory() as directory:
            d = Path(directory)
            new, record, v4_new = d / "eval_new_sealed.jsonl", d / "eval_new_sealed.sha256", d / "v4_new_eval.json"
            rows = [{"source": "new_team_direct", "evidence": [{"citation": f"c{i}"}], "target": [f"c{i}"]}
                    for i in range(20)]
            new.write_text("".join(json.dumps(r) + "\n" for r in rows))

            def write(path, model, preds, rows_name=new.name, metrics=None):
                sets = [None if p is None else set(p) for p in preds]
                path.write_text(json.dumps({"model": model, "rows": rows_name, "predictions": preds,
                                            "metrics": metrics or score(rows, sets)}))
                return path

            def freeze():
                record.write_text("".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n"
                                          for p in (new, v4_new)))

            old = []
            for name in ("adapter_eval.json", "adapter_update_eval.json"):
                old.append(d / name)
                old[-1].write_text((V4 / name).read_text().replace("neurobrain-selector-v4",
                                                                   "neurobrain-selector-v5"))
            right = [r["target"] for r in rows]
            v4, v5 = "neurobrain-selector-v4", "neurobrain-selector-v5"
            write(v4_new, v4, right[:10] + [[]] * 10)
            mine = write(d / "adapter_new_eval.json", v5, right)
            freeze()
            with mock.patch.multiple(verdict_v5, NEW=new, NEW_SHA=record, V4_NEW=v4_new):
                self.assertIn("REPLACES", verdict(*old, mine)[-1])
                refused = [
                    ([*old, write(d / "a.json", v4, right)], "not neurobrain-selector-v5"),
                    ([V4 / "adapter_eval.json", V4 / "adapter_update_eval.json", mine], "old-file outputs"),
                    ([V3 / "adapter_v2_eval.json", V4 / "adapter_update_eval.json"], "different models"),
                    ([*old, write(d / "b.json", v5, [["x"]] * 20)], "not a scoring"),
                    ([*old, write(d / "c.json", v5, right, metrics={"all": {"abstain_recall": 1.0}})], "do not match"),
                ]
                for args, why in refused:
                    with self.assertRaisesRegex(SystemExit, why):
                        verdict(*args)
                write(v4_new, v4, [None] * 20)
                with self.assertRaisesRegex(SystemExit, "recorded"):
                    verdict(*old, mine)
                freeze()
                with self.assertRaisesRegex(SystemExit, "failed run"):
                    verdict(*old, mine)


if __name__ == "__main__":
    unittest.main()
