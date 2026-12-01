"""The v5 verdict script against the real v2, v3 and v4 sealed outputs, and each decision branch."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "reports/selector_v3"))
from verdict_v5 import decide, verdict  # noqa: E402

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


if __name__ == "__main__":
    unittest.main()
