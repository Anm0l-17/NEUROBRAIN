"""Recompute the selector counts in reports/Final_Evaluation_2026-11.md from the raw eval files.

Run from the repo root: python3 reports/final_evaluation/counts.py > reports/final_evaluation/counts.json
Reads only committed files; calls no model.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, "reports/selector_v3")
from gate import gate  # noqa: E402

SETS = {
    "v1 sealed (359)": ("data/selector_v1/eval_sealed.jsonl", "reports/selector_v1",
                        ["base_eval", "converted_base_eval", "adapter_eval"]),
    "v2 sealed (291)": ("data/selector_v2/eval_sealed.jsonl", "reports/selector_v2",
                        ["converted_base_eval", "adapter_v1_eval", "adapter_eval"]),
    "v3 sealed (261)": ("data/selector_v3/eval_sealed.jsonl", "reports/selector_v3",
                        ["converted_base_eval", "adapter_v2_eval", "adapter_eval"]),
}


def answerable(rows_file, eval_file):
    rows = [json.loads(line) for line in open(rows_file)]
    result = json.load(open(eval_file))
    preds = result["predictions"]
    assert len(rows) == len(preds), eval_file
    pairs = [(r, p) for r, p in zip(rows, preds) if r["target"]]
    hit = sum(p is not None and set(p) == set(r["target"]) for r, p in pairs)
    m = result["metrics"]["all"]
    return {"model": result["model"], "answerable_exact": f"{hit}/{len(pairs)}", "exact": m["exact_match"],
            "abstain_recall": m["abstain_recall"], "abstain_precision": m["abstain_precision"],
            "errors": m["errors"]}


out = {name: {f"{d}/{e}.json": answerable(rows, f"{d}/{e}.json") for e in evals}
       for name, (rows, d, evals) in SETS.items()}
out["v3 gate (items 1-9)"] = {}
for label, sealed, update in [("converted base", "converted_base_eval", "converted_base_update_eval"),
                              ("v2", "adapter_v2_eval", "adapter_v2_update_eval"),
                              ("v3", "adapter_eval", "adapter_update_eval")]:
    rows, reported = gate(f"reports/selector_v3/{sealed}.json", f"reports/selector_v3/{update}.json")
    out["v3 gate (items 1-9)"][label] = {
        "items": [f"{n} {'PASS' if ok else 'FAIL'} {text}" for n, text, ok in rows],
        "reported": reported, "gate": "PASS" if all(ok for *_, ok in rows) else "FAIL"}
json.dump(out, sys.stdout, indent=1)
print()
