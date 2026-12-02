"""Build data/selector_v5: v4's train/dev plus teacher rows written and labelled by Claude Opus 5.5 (distillation).

Input: data/selector_v5/teacher_rows.jsonl, scenarios an Opus teacher wrote and a second, blind Opus pass labelled the
same way (disagreements and reviewer-flagged rows were removed before this file was written; see teacher_review.json).
v4's train.jsonl and dev.jsonl are read as they are, checked against data/selector_v4/manifest.json. The new sealed
test (eval_new_sealed.jsonl) and its model-written pools are read only to refuse any teacher row that repeats them.

Run: uv run --no-project --with pyarrow python scripts/build_selector_v5.py
"""

import hashlib
import json
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_sealed_v5 import norm  # noqa: E402
from build_selector_data import MAX_LINE, row  # noqa: E402  (same row format and citation IDs as v3 and v4)
from build_selector_v4 import BANNED  # noqa: E402  (fixture facts and the update file's held-out names)

V3, V4, OUT = ROOT / "data/selector_v3", ROOT / "data/selector_v4", ROOT / "data/selector_v5"
SEALED = [ROOT / "data/selector_v1/eval_sealed.jsonl", ROOT / "data/selector_v2/eval_sealed.jsonl",
          V3 / "eval_sealed.jsonl", V3 / "eval_update_sealed.jsonl", OUT / "eval_new_sealed.jsonl"]
POOLS = [OUT / "model_rows.jsonl", OUT / "opus_rows.jsonl"]  # test candidates that were not all selected
# kind: (fewest, most lines cited, outdated lines needed, kept-but-uncited lines needed)
KINDS = {"current": (1, 2, True, False), "change": (2, 3, False, False), "original": (1, 2, False, False),
         "several": (2, 3, False, False), "direct": (1, 1, False, False), "near_miss": (0, 0, False, False),
         "sibling": (1, 1, False, True), "two_attr": (1, 1, True, True)}
SEED, DEV_SHARE = 41, 0.1


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(path):
    with Path(path).open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def texts(r):
    return [r["question"], *([e["text"] for e in r["evidence"]] if "evidence" in r else r["lines"])]


def main():
    manifest4 = json.loads((V4 / "manifest.json").read_text())
    raw = {n: (V4 / n).read_bytes() for n in ("train.jsonl", "dev.jsonl")}
    assert all(sha(b) == manifest4["files"][n] for n, b in raw.items()), "v4 train/dev differ from its manifest"
    seen = {norm(t) for p in SEALED + POOLS for r in load(p) for t in texts(r)}

    scen = load(OUT / "teacher_rows.jsonl")
    kept, dropped = [], Counter()
    for s in scen:
        g, k, st = set(s["gold"]), set(s["keep"]), set(s["stale"])
        low, high, needs_stale, needs_keep = KINDS[s["kind"]]
        assert len(s["lines"]) == 5 and len(set(s["lines"])) == 5, s["id"]
        assert g | k | st <= set(range(5)) and not (g & k or g & st or k & st), s["id"]
        assert s["verifier_gold"] == sorted(g), s["id"]  # second pass agreed
        assert low <= len(g) <= high and bool(st) == needs_stale and bool(k) == needs_keep, (s["id"], s["kind"])
        if BANNED.search(" ".join(texts(s))):
            dropped["banned"] += 1
        elif any(norm(t) in seen for t in texts(s)):
            dropped["overlap_with_a_sealed_or_test_row"] += 1
        elif any(len(t) > MAX_LINE for t in s["lines"]):
            dropped["too_long"] += 1
        else:
            kept.append(s)
    assert len({norm(s["question"]) for s in kept}) == len(kept), "duplicate teacher question"

    rng = random.Random(SEED)
    new = {"train": [], "dev": []}
    for s in kept:
        split = "dev" if rng.random() < DEV_SHARE else "train"
        new[split].append(row(rng, f"teacher5_{s['kind']}", s["question"], s["lines"], set(s["gold"]),
                              keep=s["keep"], stale=s["stale"]))
    for r in new["train"] + new["dev"]:
        assert not BANNED.search(" ".join(texts(r))) and not any(norm(t) in seen for t in texts(r))

    files, counts = {}, {}
    for split in ("train", "dev"):
        # v4 lines are kept byte for byte; one epoch, so shuffle: teacher rows must not all come last
        lines = raw[f"{split}.jsonl"].decode().splitlines() + [json.dumps(r) for r in new[split]]
        rng.shuffle(lines)
        rows = [json.loads(line) for line in lines]
        data = "".join(line + "\n" for line in lines).encode()
        (OUT / f"{split}.jsonl").write_bytes(data)
        files[f"{split}.jsonl"] = sha(data)
        counts[split] = {"rows": len(rows), "empty_targets": sum(not r["target"] for r in rows),
                         "teacher5_rows": len(new[split]), "by_source": dict(sorted(Counter(r["source"] for r in rows).items()))}

    manifest = {
        "seed": SEED, "dev_share": DEV_SHARE,
        "inputs_sha256": {"selector_v4/" + n: sha(b) for n, b in raw.items()}
        | {"selector_v5/teacher_rows.jsonl": sha((OUT / "teacher_rows.jsonl").read_bytes())},
        "sealed_and_test_sha256_unchanged": {str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in SEALED + POOLS},
        "teacher": {"scenarios": len(scen), "kept": len(kept), "dropped": dict(dropped),
                    "kept_by_kind": dict(sorted(Counter(s["kind"] for s in kept).items()))},
        "files": files, "counts": counts,
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest["teacher"], indent=2), json.dumps(counts, indent=2))


if __name__ == "__main__":
    main()
