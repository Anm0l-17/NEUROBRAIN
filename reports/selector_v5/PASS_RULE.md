# Citation selector v5: frozen pass rule

**Written 2 December 2026, before any v5 test or training data existed.** Once committed, this file does not change,
except to add the two hashes marked "later commit". Computed by
[`reports/selector_v3/verdict_v5.py`](../selector_v3/verdict_v5.py).

v5 is the final training run: teacher Claude Opus 5.5, student the same Qwen3.5 4B QLoRA as v4, same settings.
**One training run, one seed. There is no v6.**

## 1. Pass mark

The nine checks are those of `reports/selector_v3/gate.py`, on the same two sealed files, with unchanged thresholds.

- v5 **passes** if it passes **at least 7 of 9**. The aim is 8; the aim decides nothing.
- Checks **2** (abstain precision), **5** (no errors) and **7** (outdated lines cited) must always pass.

This lowers the 9-of-9 bar after v4 scored 8, because one missed demo fixture fails a whole model. v3 and v4 would
meet the new mark. Neither is judged again.

## 2. Replacing v4 in the demo

v5 replaces v4 as the demo model **only if it passes** and, against v4, **all** of these hold. A tie is enough.

| Comparison | v4 | v5 needs |
|---|---|---|
| Current values cited exactly (check 6) | 92 of 92 | at least 92 |
| Outdated lines cited (check 7) | 2 of 115 | at most 2 |
| Book club exactly right (check 8) | 6 of 8 | at least 6 |
| Dues exactly right (check 8) | 2 of 2 | at least 2 |
| New sealed test, questions exactly right | later commit | at least v4's count |

"Matches v4's book club and dues counts" means **at least** those counts (confirmed by the user, 2 December).

So replacing v4 is stricter than passing: one current value missed keeps v4, whatever else v5 does.

- "Exactly right" means the cited set equals the labelled set. An error counts as wrong, and for check 7 as citing an
  outdated line.
- If v5 fails, or passes without replacing it, **v4 stays in the demo**.
- This rule decides the demo model only. It does not change the project default, `neurobrain-selector-v2`.
- This rule applies to v5 only. v4 stays recorded as "8 of 9, not promoted under its own rule".
- If v5 is not scored by the presentation (7 to 14 December), the result is reported as pending.

## 3. The new sealed test

`data/selector_v5/eval_new_sealed.jsonl`, 150 questions, 25 of each of six kinds (one-line answer, several lines,
current value, original value, the change itself, no answer), written before any v5 training row. Four team members
write 12 each (48); Claude Haiku 5.5 writes the other 102, kept only where a blind Claude Sonnet 5.5 pass cites the
same lines. No Opus model writes or labels it. v2 and v4 are scored on it before v5 is trained. Built by
`scripts/build_sealed_v5.py`, which shows all five lines for every question.

Its sha256 goes in `data/selector_v5/eval_new_sealed.sha256`, and v4's output in
`reports/selector_v5/v4_new_eval.json`, **in a later commit made before any teacher row exists**.

## 4. Frozen files (sha256)

The verdict script stops if one of these differs.

| File | sha256 |
|---|---|
| `reports/selector_v3/gate.py` | `b7af2b303ed1a1e8848a05b85faaea0a4631c768e7ae200a4d0b20abc834d2e3` |
| `data/selector_v3/eval_sealed.jsonl` | `87e7f9fd081585ae477ed672fe7a6554640f23e47cf5b63adba0a3b0df79478d` |
| `data/selector_v3/eval_update_sealed.jsonl` | `898730f9f4882cb1e248eabfac9510717cae47eb5e935357dd68d7ecfc130664` |
| `reports/selector_v4/adapter_eval.json` | `94519e1fd9ef12b93c528a49b843a23b8178c7ade7821517ef906afa30979d81` |
| `reports/selector_v4/adapter_update_eval.json` | `7c3429dc3a2b44c7a8b4e75ea24d37e461362eda7eebb33288678e74b8888494` |

The two v4 outputs are byte copies from commit `302fa47` (branch `claude/demo-prep-passage-sonnet-d8c5bf`).

## 5. How to compute the verdict

```
python3 reports/selector_v3/verdict_v5.py \
  reports/selector_v5/adapter_eval.json reports/selector_v5/adapter_update_eval.json \
  reports/selector_v5/adapter_new_eval.json
```

Without the third file the script never says "replaces": it says v5 fails, does not replace, or is pending.

## 6. Terms question

Asked on 2 December 2026: has the user checked that Anthropic's terms allow using Claude outputs as training data
here (v4 included)? The user's answer: "yes i have read".
