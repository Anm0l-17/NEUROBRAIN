# Citation selector v5

**Status (2 December 2026): the pass rule is frozen. The new sealed test waits for the four team files. Nothing has
been scored, no teacher row exists and nothing has been trained.**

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

## Late team files (decided by the user, 2 December, before any scoring)

A team file that has not arrived by the end of **4 December** is replaced: its 12 questions (2 of each kind) come from
the Haiku-written pool. This departs from section 3 of `PASS_RULE.md`, so every score must state how many questions
people wrote. The builder still requires all four files; add the fill step only if it is needed.

## What happens next

1. **Team.** Each of four members fills [`TEMPLATE.csv`](../../data/selector_v5/team/TEMPLATE.csv) following
   [`INSTRUCTIONS.md`](../../data/selector_v5/team/INSTRUCTIONS.md); save as
   `data/selector_v5/team/member1.csv` … `member4.csv`.
2. **Check each file**, then have a blind Sonnet run label it and let the user settle any disagreement:

   ```
   B="uv run --no-project --with pyarrow python scripts/build_sealed_v5.py"
   $B check data/selector_v5/team/member1.csv
   $B blind data/selector_v5/team/member1.csv /tmp/blind-member1.jsonl     # a new name each time
   $B compare data/selector_v5/team/member1.csv /tmp/labels-member1.jsonl
   ```

3. **Freeze:** `$B build` writes `data/selector_v5/eval_new_sealed.jsonl` and its sha256.
4. **Score v2 and v4** (local Ollama; ask the user first):

   ```
   for v in v2 v4; do PYTHONPATH=src python3 scripts/eval_selector.py data/selector_v5/eval_new_sealed.jsonl \
     --model neurobrain-selector-$v --out reports/selector_v5/${v}_new_eval.json; done
   ```

5. **Check that v4's output has no unexplained errors** (the verdict refuses it above 15 of 150, a tool guard that is
   not part of the rule). **Record v4's output** next to the test's hash, then **commit** the test, the hash file and both outputs. Only
   then write teacher rows.

   ```
   shasum -a 256 reports/selector_v5/v4_new_eval.json >> data/selector_v5/eval_new_sealed.sha256
   ```
6. Teacher rows (Claude Opus 5.5, about 800, second blind Opus pass, independent review), builder, Kaggle notebook and
   user steps. The teacher must never be shown the new test, and the v5 builder must reject any row that repeats one of
   its questions or lines.
7. Deploy as `neurobrain-selector-v5` (the verdict script refuses a new-test decision for any other name), score all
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
