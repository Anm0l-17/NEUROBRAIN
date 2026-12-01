"""The v5 verdict (reports/selector_v5/PASS_RULE.md): gate.py's nine items, then the comparison with v4.

python3 reports/selector_v3/verdict_v5.py V5_sealed.json V5_update.json [V5_new.json]
"""

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gate import exact, gate, load  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PASS_MARK, REQUIRED = 7, {2, 5, 7}
V4_SEALED = ROOT / "reports/selector_v4/adapter_eval.json"
V4_UPDATE = ROOT / "reports/selector_v4/adapter_update_eval.json"
V4_NEW = ROOT / "reports/selector_v5/v4_new_eval.json"
NEW = ROOT / "data/selector_v5/eval_new_sealed.jsonl"
NEW_SHA = NEW.with_suffix(".sha256")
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


def new_exact(out):
    if not NEW_SHA.exists() or sha(NEW) != NEW_SHA.read_text().split()[0]:
        sys.exit("The new sealed test is not frozen, or no longer matches its recorded sha256")
    rows = [json.loads(line) for line in NEW.read_text().splitlines()]
    result = json.loads(Path(out).read_text())
    if Path(result["rows"]).name != NEW.name or len(result["predictions"]) != len(rows):
        sys.exit(f"{out} is not a scoring of {NEW.name}")
    return exact([(r, None if p is None else set(p)) for r, p in zip(rows, result["predictions"])])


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
    rows, reported = gate(sealed_out, update_out)
    v5, v4 = counts(update_out), counts(V4_UPDATE)
    if new_out:
        v5["new"], v4["new"] = new_exact(new_out), new_exact(V4_NEW)
    return (rows, reported) + decide({number for number, _, ok in rows if ok}, v5, v4)


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    rows, reported, meets, checks, outcome = verdict(*sys.argv[1:])
    for number, text, ok in rows:
        print(number, "PASS" if ok else "FAIL", text)
    print("reported, not gated:", reported)
    print(f"passed {sum(ok for *_, ok in rows)} of 9 (need {PASS_MARK}, including {sorted(REQUIRED)}):",
          "meets the mark" if meets else "does not meet the mark")
    for name, mine, theirs, ok in checks:
        print(f"against v4, {name}: {mine} vs {theirs}", "ok" if ok else "WORSE")
    print("VERDICT:", outcome)
