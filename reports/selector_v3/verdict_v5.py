"""The v5 verdict (reports/selector_v5/PASS_RULE.md): gate.py's nine items, then the comparison with v4.

python3 reports/selector_v3/verdict_v5.py V5_sealed.json V5_update.json [V5_new.json]
"""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts"), str(Path(__file__).resolve().parent)]
from eval_selector import score  # noqa: E402
from gate import exact, gate, load  # noqa: E402

PASS_MARK, REQUIRED = 7, {2, 5, 7}
V4_SEALED = ROOT / "reports/selector_v4/adapter_eval.json"
V4_UPDATE = ROOT / "reports/selector_v4/adapter_update_eval.json"
V4_NEW = ROOT / "reports/selector_v5/v4_new_eval.json"
NEW = ROOT / "data/selector_v5/eval_new_sealed.jsonl"
NEW_SHA = NEW.with_suffix(".sha256")  # shasum lines: the new test, then v4's output on it
V4_MODEL, V5_MODEL = "neurobrain-selector-v4", "neurobrain-selector-v5"
FROZEN = {
    "reports/selector_v3/gate.py": "b7af2b303ed1a1e8848a05b85faaea0a4631c768e7ae200a4d0b20abc834d2e3",
    "data/selector_v3/eval_sealed.jsonl": "87e7f9fd081585ae477ed672fe7a6554640f23e47cf5b63adba0a3b0df79478d",
    "data/selector_v3/eval_update_sealed.jsonl": "898730f9f4882cb1e248eabfac9510717cae47eb5e935357dd68d7ecfc130664",
    "reports/selector_v4/adapter_eval.json": "94519e1fd9ef12b93c528a49b843a23b8178c7ade7821517ef906afa30979d81",
    "reports/selector_v4/adapter_update_eval.json": "7c3429dc3a2b44c7a8b4e75ea24d37e461362eda7eebb33288678e74b8888494",
}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def counts(update_out):
    """The four old-file numbers v5 is compared on, defined as in gate.py items 6 to 8."""
    update, _ = load("eval_update_sealed.jsonl", update_out)
    club = [(r, p) for r, p in update if r["source"] == "fixture_update"]
    return {
        "current": exact([(r, p) for r, p in update if r["source"] == "update_current"]),
        "stale": sum(p is None or bool(p & set(r["stale"])) for r, p in update if r.get("stale")),
        "club": exact(club),
        "dues": exact([(r, p) for r, p in club if "dues" in r["question"]]),
    }


def read(out, data):
    """An eval_selector output, refused unless it really scores `data`: (rows, predictions, model)."""
    with data.open(encoding="utf-8") as f:
        rows = [json.loads(line) for line in f]
    result = json.loads(Path(out).read_text())
    preds = result["predictions"]
    if Path(result["rows"]).name != data.name or len(preds) != len(rows) or any(
            p is not None and not set(p) <= {e["citation"] for e in r["evidence"]} for r, p in zip(rows, preds, strict=False)):
        sys.exit(f"{out} is not a scoring of {data.name}")
    preds = [None if p is None else set(p) for p in preds]
    stated, real = result["metrics"].get("all", {}), score(rows, preds)["all"]
    # gate.py reads items 1, 2 and 9 from these two stored numbers, so they must follow from the predictions
    if any(stated.get(k) != real[k] for k in ("abstain_recall", "abstain_precision")):
        sys.exit(f"{out}: its metrics do not match its predictions")
    return rows, preds, result["model"].removesuffix(":latest")  # Ollama's default tag


def check_recorded(path):
    lines = NEW_SHA.read_text().splitlines() if NEW_SHA.exists() else []
    recorded = {Path(name).name: digest for digest, name in (line.split() for line in lines if line.strip())}
    if not path.exists() or recorded.get(path.name) != sha(path):
        sys.exit(f"{path.name} is missing, or does not match a sha256 recorded in {NEW_SHA.name}")


def new_exact(out, model):
    rows, preds, got = read(out, NEW)
    if got != model:
        sys.exit(f"{out} scores {got}, not {model}")
    if model == V4_MODEL and preds.count(None) > len(rows) // 10:  # a dead baseline would hand v5 the win
        sys.exit(f"{out}: {preds.count(None)} errors, so this looks like a failed run; score v4 again")
    return exact(list(zip(rows, preds, strict=False)))


def decide(passed, v5, v4):
    """passed: gate item numbers that passed; v5, v4: counts, with "new" only if both were scored."""
    meets = len(passed) >= PASS_MARK and REQUIRED <= passed
    names = ["current", "stale", "club", "dues"] + (["new"] if "new" in v5 else [])
    # Fewer outdated citations is better; every other count is higher-is-better. A tie holds.
    checks = [(n, v5[n], v4[n], v5[n] <= v4[n] if n == "stale" else v5[n] >= v4[n]) for n in names]
    if not meets:
        outcome = "FAILS the v5 mark; v4 stays in the demo"
    elif not all(ok for *_, ok in checks):
        outcome = "PASSES, does NOT replace v4; v4 stays in the demo"
    elif "new" not in v5:
        outcome = "PASSES; replace decision PENDING new-test scores"
    else:
        outcome = "PASSES and REPLACES v4 as the demo model"
    return meets, checks, outcome


def verdict(sealed_out, update_out, new_out=None):
    for name, digest in FROZEN.items():
        if sha(ROOT / name) != digest:
            sys.exit(f"{name} changed since the rule was frozen")
    models = {read(out, ROOT / "data/selector_v3" / name)[2]
              for out, name in ((sealed_out, "eval_sealed.jsonl"), (update_out, "eval_update_sealed.jsonl"))}
    if len(models) != 1:
        sys.exit(f"The two old-file outputs score different models: {sorted(models)}")
    rows, reported = gate(sealed_out, update_out)
    v5, v4 = counts(update_out), counts(V4_UPDATE)
    if new_out:
        if models != {V5_MODEL}:
            sys.exit(f"The old-file outputs score {sorted(models)}, not {V5_MODEL}")
        check_recorded(NEW)
        check_recorded(V4_NEW)
        v5["new"], v4["new"] = new_exact(new_out, V5_MODEL), new_exact(V4_NEW, V4_MODEL)
    return (rows, reported, *decide({number for number, _, ok in rows if ok}, v5, v4))


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    rows, reported, meets, checks, outcome = verdict(*sys.argv[1:])
    print("model scored:", json.loads(Path(sys.argv[2]).read_text())["model"])
    for number, text, ok in rows:
        print(number, "PASS" if ok else "FAIL", text)
    print("reported, not gated:", reported)
    print(f"passed {sum(ok for *_, ok in rows)} of 9 (need {PASS_MARK}, including {sorted(REQUIRED)}):",
          "meets the mark" if meets else "does not meet the mark")
    for name, mine, theirs, ok in checks:
        print(f"against v4, {name}: {mine} vs {theirs}", "ok" if ok else "WORSE")
    print("VERDICT:", outcome)
