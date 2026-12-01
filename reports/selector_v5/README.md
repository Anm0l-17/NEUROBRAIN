# Citation selector v5

**Status (2 December 2026): the pass rule and the new sealed test are frozen. v2 and v4 are scored on the test (see
below). No teacher row exists and nothing has been trained.**

Rule: [`PASS_RULE.md`](PASS_RULE.md). Verdict: [`../selector_v3/verdict_v5.py`](../selector_v3/verdict_v5.py).

## Terms of use

On 2 December 2026 the user said they had read Anthropic's terms, and, asked again after being shown the consumer
terms' clause on training models, answered "Yes, allowed". This is the user's own conclusion, not a legal opinion from
this project's tools. It covers v4 and v5.

## The new sealed test: model part

| Step | Model | Rows |
|---|---|---|
| Wrote scenarios, five fresh runs, no repository access asked for | Claude Haiku 5.5 | 184 |
| Labelled them blind (lines shuffled and lettered), five fresh runs; kept only exact agreement | Claude Sonnet 5.5 | 178 |
| Read every agreed row and dropped arguable ones | Claude Sonnet 5.5 | 163 |

No Opus model wrote, labelled or reviewed a test row. The builder takes 17 of each kind from the 163 (seeded), 102 in
all. IDs of dropped and disputed rows, with reasons, are in
[`model_rows_review.json`](../../data/selector_v5/model_rows_review.json).

Limits to state with any score:

- The two models agreed on 178 of 184 rows, so many questions are probably easy.
- 13 of the 26 usable `change` rows come from a second run, where no word marks which line is the old one.
- The rows are fictional and come from two Claude models, not from real notes.

## Departure from the rule: who wrote the test (2 December, before any scoring)

`PASS_RULE.md` section 3 says four team members write 48 questions. The files could not be found, and the user chose to
have **Claude Opus 5.5 write that share** (recommended against: Opus is also the v5 teacher, so v5 may do better on
questions in its teacher's style, while v4 learned from Sonnet). The test is therefore:

| Share | Written by | Rows | Checked by |
|---|---|---|---|
| 102 | Claude Haiku 5.5 | 17 of each kind | blind Claude Sonnet 5.5 pass; Sonnet read every row |
| 48 | Claude Opus 5.5, two fresh runs with their own briefs | 8 of each kind | the same |
| 0 | the four team members | none arrived | - |

**No person wrote any question in the test.** Every score must say so. The rule's text and thresholds are unchanged. The
Opus runs wrote only the test; they never saw the training data, and the training teacher must not see the test.
Details: [`opus_rows_review.json`](../../data/selector_v5/opus_rows_review.json). The builder still accepts team files
for any future test, but this one is frozen.

## Scores on the frozen test (2 December 2026, Ollama, temperature 0, no errors)

Test sha256 `371a5a00014dcece52c0d4eec884f1aa9d63b88c1c9210de8ad07387f3ac842a`. Exactly right, of 25 per kind:

| Model | Total of 150 | one line | several lines | current value | original value | the change | no answer | Opus-written (of 48) | Haiku-written (of 102) |
|---|---|---|---|---|---|---|---|---|---|
| v4 | **131** | 25 | 21 | 23 | 21 | 16 | 25 | 39 | 92 |
| v2 | 116 | 25 | 20 | 16 | 22 | 10 | 23 | 32 | 84 |

v5 replaces v4 only with at least 131 here (`PASS_RULE.md` section 2). v4's output hash is recorded in
`data/selector_v5/eval_new_sealed.sha256`. v4 is weakest on the change questions (16 of 25) and several-line answers.

## What happens next

`$B` is `uv run --no-project --with pyarrow python scripts/build_sealed_v5.py`.

1. **Done (2 December):** the test was frozen (`$B build` wrote `data/selector_v5/eval_new_sealed.jsonl` and its sha256)
   and v2 and v4 were scored on it (`reports/selector_v5/v2_new_eval.json`, `v4_new_eval.json`). Command used:

   ```
   for v in v2 v4; do PYTHONPATH=src python3 scripts/eval_selector.py data/selector_v5/eval_new_sealed.jsonl \
     --model neurobrain-selector-$v --out reports/selector_v5/${v}_new_eval.json; done
   ```

2. **Check that v4's output has no unexplained errors** (the verdict refuses it above 15 of 150, a tool guard that is
   not part of the rule). **Record v4's output** next to the test's hash, then **commit** the test, the hash file and both outputs. Only
   then write teacher rows.

   ```
   shasum -a 256 reports/selector_v5/v4_new_eval.json >> data/selector_v5/eval_new_sealed.sha256
   ```
3. Teacher rows (Claude Opus 5.5, about 800, second blind Opus pass, independent review), builder, Kaggle notebook and
   user steps. The teacher must never be shown the new test, and the v5 builder must reject any row that repeats one of
   its questions or lines.
4. Deploy as `neurobrain-selector-v5` (the verdict script refuses a new-test decision for any other name), score all
   three files, then run the command in `PASS_RULE.md` section 5:

   ```
   for p in v3/eval_sealed:adapter_eval v3/eval_update_sealed:adapter_update_eval v5/eval_new_sealed:adapter_new_eval
   do PYTHONPATH=src python3 scripts/eval_selector.py data/selector_${p%:*}.jsonl \
     --model neurobrain-selector-v5 --out reports/selector_v5/${p#*:}.json; done
   ```

## Changes after the rule was committed (`1ee6a70`)

An independent check, run before any scoring, found faults in the tools. The rule did not change. The verdict script
now refuses outputs from the wrong model or file, a metrics block that does not match its predictions, an unrecorded
v4 output and a mostly failed v4 run. The builder now reads more spreadsheet exports, rejects damaged cells, treats
differences in closing punctuation as repeats and refuses to overwrite a frozen test.

Known gaps, left as they are: the builder does not force the blind check of team rows in step 2; deleting both the test
and its hash file, rebuilding changed rows and recording an old v4 output again is caught only by git history, so commit
the frozen test at once; a date or time of several words can still pass the spreadsheet check.

`PASS_RULE.md` speaks of "the two hashes marked 'later commit'", but its one marked cell holds a count. The commit that
freezes the test fills that cell with v4's count and records both hashes in `eval_new_sealed.sha256`. Nothing else in
`PASS_RULE.md` changes.
