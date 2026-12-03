# Citation selector v5

**Status (2 December 2026): v5 is trained and scored. By the frozen rule it passes but does NOT replace v4: it cites 4
outdated lines where v4 cites 2. v4 stays the demo model and there is no v6.**

Rule: [`PASS_RULE.md`](PASS_RULE.md). Verdict: [`../selector_v3/verdict_v5.py`](../selector_v3/verdict_v5.py).

## Result (2 December 2026): passes 9 of 9, does not replace v4

Kaggle T4 run: data commit `7426cd9`, 5,145 rows, 643 optimizer steps, seed 17, 12,678 s, peak 7.58 GiB; loss 0.053
(first tenth) to 0.012 (last tenth). Adapter zip sha256 `d983ff0890b8eb7de658421580f33b10ce72cefcacd7c2980886f21b71518d3d`.
Deployed with `scripts/deploy_selector.sh` as `neurobrain-selector-v5`. Verdict from `reports/selector_v3/verdict_v5.py`:
**"PASSES, does NOT replace v4; v4 stays in the demo".**

| Gate item | Needed | v2 | v4 | v5 |
|---|---|---|---|---|
| 1. Abstain recall | at least 0.50 | 0.849 | 0.924 | 0.958 |
| 2. Abstain precision (must pass) | at least 0.85 | 0.927 | 0.917 | 0.877 |
| 3. Answerable exact | at least 107 of 142 | 112 | 108 | 110 |
| 4. Fixtures | 9/9, near misses 5/6 | 9/9, 6/6 | 8/9, 6/6 | 9/9, 6/6 |
| 5. Errors (must pass) | 0 | 0 | 0 | 0 |
| 6. Current value exact | at least 69 of 92 | 46 | 92 | 92 |
| 7. Outdated line cited (must pass) | at most 28 of 115 | 61 | 2 | **4** |
| 8. Book club, dues | at least 6 of 8, both dues | 2, 0 of 2 | 6, 2 of 2 | 6, 2 of 2 |
| 9. Sibling + lone, precision | at least 79 of 83, 0.85 | 83, 0.926 | 83, 1.000 | 83, 1.000 |
| **Checks passed** | 7 of 9 | 6 | 8 | **9** |

Against v4 (`PASS_RULE.md` section 2): current values 92 vs 92 (ok), book club 6 vs 6 (ok), dues 2 vs 2 (ok), new test
144 vs 131 (ok), **outdated lines 4 vs 2 (worse)**. One worse count keeps v4. Reported, not gated: original value
15/16 (v4 13/16), absent 49/49, LongMemEval update 15/19 (v4 16/19).

New sealed test, exactly right of 25 per kind (no errors for any model):

| Model | Total of 150 | one line | several | current | original | the change | no answer | Opus-written (of 48) | Haiku-written (of 102) |
|---|---|---|---|---|---|---|---|---|---|
| **v5** | **144** | 24 | 23 | 24 | 24 | 24 | 25 | 45 | 99 |
| v4 | 131 | 25 | 21 | 23 | 21 | 16 | 25 | 39 | 92 |
| v2 | 116 | 25 | 20 | 16 | 22 | 10 | 23 | 32 | 84 |

How to read it:

- The gain is largest where the teacher aimed (the change questions, 16 to 24) and the rule's own comparison is met.
- v5 also beats v4 on the 102 Haiku-written rows (99 vs 92), so the gain is not only the Opus-written share.
- The only thing keeping v4 in the demo is 2 more outdated-line citations out of 115, far under the pass limit of 28.
  The rule was frozen before training and says one worse count keeps v4; it was not changed after seeing the result.
- Item 2 fell from 0.917 to 0.877 (needs 0.85): v5 abstains slightly more often when it should answer.
- The rule decides the demo model only. The project default was moved from `neurobrain-selector-v2` to v5 by the user's
  decision (below).
- Raw outputs: `adapter_eval.json`, `adapter_update_eval.json`, `adapter_new_eval.json` in this folder.

### Override: v5 is used in the demo anyway (the user's decision, 2 December 2026)

The verdict above stands: by the frozen rule v5 does **not** replace v4. After being shown it, the user decided to
break the rule and use v5 as the demo model. Any report must say both: v5 passes 9 of 9 and scores 144/150 on the new
test, but did not meet the rule's replacement condition (4 outdated lines cited against v4's 2), and was used in the demo
by the user's choice. `PASS_RULE.md` was not edited. On 2 December the user also set the project default to
`neurobrain-selector-v5` (`scripts/start_prototype.sh`, `README.md`, the demo runbook, the architecture diagram and the
model cards); v2 stays installed in Ollama.

To run the demo on v5, set `NEUROBRAIN_SELECTOR_MODEL=neurobrain-selector-v5` before starting `nbchat` or
`scripts/start_prototype.sh` (the setting is read at start; no code change).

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
3. **Deploy and score.** Unzip `adapter-v5.zip`, then deploy as `neurobrain-selector-v5` from this folder (the model
   and `llama.cpp` are linked into `.neurobrain` from the demo folder; `.neurobrain/merge-venv` holds the pinned
   libraries): `PY=$PWD/.neurobrain/merge-venv/bin/python scripts/deploy_selector.sh <adapter dir> neurobrain-selector-v5`.
   The verdict script refuses a new-test decision for any other model name. Score all three files, then run the verdict:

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
