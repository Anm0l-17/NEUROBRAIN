# Citation selector v5

**Status (2 December 2026): the pass rule and the new sealed test are frozen and v2 and v4 are scored on it. The v5
training data is built (below). Nothing is trained yet: the Kaggle run is the user's next step.**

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

These 102 Haiku-written rows were not written, labelled or reviewed by an Opus model. The other 48 test rows were
written by Opus (next section). The builder takes 17 of each kind from the 163 (seeded), 102 in all. IDs of dropped and disputed rows, with reasons, are in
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

## v5 training data

Teacher Claude Opus 5.5 wrote 800 scenarios in eight runs, one domain each (work, shopping and hobbies, school, sport,
housing, software, community, personal admin). A scenario is a question plus five note lines and the lines to cite. One of
the eight runs, household and family life, was stopped by a safety check before it wrote anything; I did not retry that
topic and replaced that run with shopping and hobbies. The teacher never saw the sealed test and the briefs contained none of its rows.

| Step | Model | Result |
|---|---|---|
| Written, per brief: 18 current, 14 change, 8 original, 18 several, 16 direct, 16 no answer, 6 sibling, 4 two-attribute | Claude Opus 5.5 | 800 |
| Builder checks (format, fixture words, overlap with the test) | script | 799 left (1 repeated a test row) |
| Second pass, blind (lines shuffled and lettered, kinds hidden); keep only exact agreement | Claude Opus 5.5 | 778 agree, 21 differ |
| Independent review of every agreed row | Claude Sonnet 5.5 | 14 dropped (10 change rows whose old and new lines are not recognisable, 4 no-answer rows a line arguably answers) |
| **Kept** | | **764** |

Kept by kind: several 138, current 133, direct 127, no answer 122, change 101, original 63, sibling 48, two-attribute 32.
Ids and reasons: [`teacher_review.json`](../../data/selector_v5/teacher_review.json).

`scripts/build_selector_v5.py` merges them with **v4's** train and dev files (byte for byte, checked against v4's
manifest) and shuffles; two runs give identical files. It refuses any teacher row that repeats a question or line of the
sealed files, the new test or its pools, or that uses a fixture name (`grep -ic` of the main fixture phrases on
`teacher_rows.jsonl` gives 0; no train or dev row shares a question or line with the new test).

| Split | Rows | Teacher rows | Empty targets |
|---|---|---|---|
| Train | 5,145 (v4 4,449 + 696) | 696 | 1,003 (19.5%; v4 20.1%) |
| Dev | 521 (v4 453 + 68) | 68 | 174 |

Hashes: `data/selector_v5/manifest.json`. v5 is scored on the three files in `PASS_RULE.md`, and nothing else.

Reading limits, to state with any result:

- The briefs were written after v4's per-kind scores on the new test were known (change 16 of 25, several lines 21 of
  25), and give those kinds a larger share. The teacher saw no test row, but v5 is aimed at v4's known weak spots.
- Opus wrote the teacher rows and 48 of the 150 test questions, so v5 may do better on those than v4 does.
- The blind second pass found only 21 disagreements in 799, so the scenarios are probably clean but also easy to label.
- Inherited from v4: 326 v4 rows (319 LongMemEval, 4 HotpotQA and a few others) share a question or line with the retired
  v1 and v2 sealed files, which were already used for decisions. None shares one with the v3 sealed files, the new test or
  its pools. A check for near matches (same text with another number or name) found a handful of template-like pairs and
  one teacher question (`g4-020`) that repeats a v4 train question; none was removed.
- A pass needs 131 of 150 on the new test and 92 of 92 current values; one miss on either keeps v4 as the demo model.

## Your Kaggle steps (you run these)

Train has 5,145 rows, about **644 optimizer steps**. At v4's speed (11,158 s for 556 steps) expect about **3.6 hours**
on one T4. First check that your weekly Kaggle GPU quota has at least 5 hours left (profile, Settings, or the quota bar in
the notebook editor).

1. Open Kaggle and create a new notebook.
2. Download `selector_train_v5.ipynb` from
   https://github.com/Anm0l-17/NEUROBRAIN/blob/claude/exciting-hofstadter-e8344a/kaggle/selector_train_v5.ipynb
   (the download button at the top right of the file view). In Kaggle choose **File, Import Notebook** and pick it.
3. In the right-hand panel set **Accelerator: GPU T4 x1** and **Internet: On**.
4. In the second code cell, check that the line reads exactly `COMMIT = "7426cd962023fb827a606a34959f28f604199548"`.
5. Leave `SMOKE = True`. Click **Save Version, Save & Run All**. Wait a few minutes until the log ends with
   `SELECTOR_DONE`. This is a short test run.
6. Change `SMOKE = True` to `SMOKE = False`. Click **Save Version, Save & Run All** again. You can close the tab; it runs
   in the background for about 3.6 hours.
7. When it finishes, open that version's **Output** tab and download `selector_v5/adapter.zip`. Rename it to
   `adapter-v5.zip` and tell Claude where it is (for example `~/Downloads/adapter-v5.zip`). The dev numbers at the end of
   the Kaggle log decide nothing; only the gate and the new test do.
8. Claude deploys it as `neurobrain-selector-v5`, scores the three files and runs
   `reports/selector_v3/verdict_v5.py` (the commands are under "What happens next").

## What happens next

`$B` is `uv run --no-project --with pyarrow python scripts/build_sealed_v5.py`.

1. **Done (2 December):** the test was frozen (`$B build`) and v2 and v4 were scored on it, v4's output hash was recorded
   in `data/selector_v5/eval_new_sealed.sha256`, and the teacher data was built.
2. **You:** the Kaggle run above.
3. **Deploy and score.** Deploy as `neurobrain-selector-v5` (`scripts/deploy_selector.sh adapter-dir neurobrain-selector-v5`;
   the verdict script refuses a new-test decision for any other name), score all three files, then run the verdict:

   ```
   for p in v3/eval_sealed:adapter_eval v3/eval_update_sealed:adapter_update_eval v5/eval_new_sealed:adapter_new_eval
   do PYTHONPATH=src python3 scripts/eval_selector.py data/selector_${p%:*}.jsonl \
     --model neurobrain-selector-v5 --out reports/selector_v5/${p#*:}.json; done
   python3 reports/selector_v3/verdict_v5.py reports/selector_v5/adapter_eval.json \
     reports/selector_v5/adapter_update_eval.json reports/selector_v5/adapter_new_eval.json
   ```

   Report both scores and the verdict. If v5 does not replace v4, v4 stays in the demo and there is no v6.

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
