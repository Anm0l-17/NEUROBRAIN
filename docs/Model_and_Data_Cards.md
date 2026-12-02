# Model and data cards (29 November 2026)

Short cards for every trained or training-ready part of NeuroBrain. Numbers come from
`reports/Final_Evaluation_2026-11.md` (row numbers in brackets) and the raw files it cites.

---

## Model card: citation selector v2 (`neurobrain-selector-v2`), deployed

| | |
|---|---|
| Task | Given a question and up to five stored note lines with IDs, return the IDs of the lines that answer it, or an empty list. It never writes text: the app shows the stored lines. |
| Base | Qwen 3.5 4B (`Qwen/Qwen3.5-4B`, revision `851bf6e8…`), 4-bit NF4 during training |
| Method | QLoRA: rank 16, alpha 32, dropout 0.05, attention and feed-forward projections (~30.5 M trainable parameters); lr 2e-4, accumulation 8, one epoch, seed 17; one Kaggle T4, 351 steps, 7,944 s (`kaggle/selector_train.py`, `reports/selector_v2/README.md`) |
| Serving | Merged, converted to GGUF, Q4_K_M, loaded into Ollama (`scripts/deploy_selector.sh`) |
| Data | Selector data v2 (below) |
| Evaluation | v2 sealed set, 291 rows: answerable exact 140/181 against 96/181 for the converted base; abstain recall 0.791, precision 0.870; 0 errors; 9/9 answerable and 6/6 near-miss fixtures. **Passed its gate** [rows 4–6]. Live check 15/20 on stored notes [row 17] |
| Known faults | Often cites an **outdated** line when a page records a change (current value 46/92, outdated line cited 61/115 on the v3 update set [row 11]); misses on the real page: dues amount, who collects dues, which Thursday |
| Intended use | Choosing evidence for NeuroBrain's own answer path, on the user's Mac, fictional or personal notes |
| Not for | Writing answers; judging truth; any decision about a person |

## Model card: citation selector v3 (`neurobrain-selector-v3`), not promoted

| | |
|---|---|
| Change from v2 | Data only: adds old-and-new value rows where only the current line is correct, plus counter-examples (unchanged attribute, question about the original value, absent attribute). Same settings; 459 steps, 13,445 s |
| Data | Selector data v3 (below) |
| Evaluation | v3 sealed set (261 rows): answerable exact 114/142 (v2 112/142), abstain recall 0.908, precision 0.923, 0 errors [row 9]. Update set: current value **92/92**, outdated line cited **6/115**, book club **5/8 (dues 1/2)** [row 12] |
| Gate | 8 of 9 items pass; **fails item 8** (needed 6/8 and both dues fixtures). By the rule fixed before training it is **not** the app default |
| Live check | 17/20 on stored notes (v2 15/20) [row 18]; 17/20 on re-extracted notes, where it newly cites the old "chapter 18" line [row 19] |
| Open issue | The Kaggle notebook's own dev score showed 141/386 unreadable replies; 20 replayed rows were readable on the served model and both sealed runs had 0 errors. Cause not established |
| Status | Installed in Ollama; selectable with `NEUROBRAIN_SELECTOR_MODEL=neurobrain-selector-v3`, but that overrides the gate rule |

## Model card: citation selector v4, not trained

| | |
|---|---|
| Change from v3 | Data only: knowledge distillation. Claude Sonnet 5.5 (teacher) wrote and labelled 880 conversation-style scenarios; a blind second Sonnet pass agreed exactly on 850; a third review dropped 10 more, leaving 840. Settings unchanged from v2/v3 |
| Data | Selector data v4 (below); about 556 steps, ~4.5 h on one T4 (estimate) |
| Evaluation | **None yet.** It will be scored on v3's unchanged sealed files with the same 9-item gate (`reports/selector_v3/gate.py`) and becomes the default only if all 9 pass [row 13] |
| Caveat | The teacher rows were shaped after seeing v3's book-club misses, so passing item 8 would be weaker evidence than it was for v3; items 6, 7 and 9 stay the cleaner test (`reports/selector_v4/README.md`) |

## Model card: citation selector v5 (`neurobrain-selector-v5`), project default by the user's decision

| | |
|---|---|
| Change from v4 | Data only: knowledge distillation from Claude Opus 5.5 (teacher): 800 scenarios written, 764 kept after a blind second Opus pass and an independent Sonnet review, aimed at v4's weak spots (change questions, several-line answers, direct facts with same-topic distractors). Merged with v4's data; settings unchanged (seed 17, lr 2e-4, rank 16, accumulation 8, one epoch); 5,145 rows, 643 steps, 12,678 s on one T4 |
| Evaluation | Gate **9 of 9** (v4 8, v2 6); new sealed test (150 questions) **144** exact (v4 131, v2 116); 0 errors. Outdated line cited 4/115 (v4 2/115), abstain precision 0.877 (v4 0.917) (`reports/selector_v5/README.md`) |
| Rule | Under the rule frozen before training v5 **does not replace v4** (one worse count: outdated lines). The user decided on 2 December 2026 to use v5 in the demo and as the project default anyway |
| Caveat | The new test was written by Claude Haiku 5.5 (102) and Claude Opus 5.5 (48), the same teacher family as v5's training data, with no human-written questions; the briefs were written after v4's per-kind scores on it were known |

---

## Data card: selector data v2 (`data/selector_v2/`)

| | |
|---|---|
| Rows | train 2,808 (563 empty targets, 20%); dev 323; sealed 291 (110 empty) |
| Sources | SQuAD 2.0 (CC BY-SA 4.0), HotpotQA distractor (CC BY-SA 4.0), LongMemEval oracle (MIT), plus 15 fictional demo fixtures in the sealed set only |
| Format | Exactly the request the app sends: question + up to five evidence lines with citation IDs; target = list of IDs |
| Splits | Built so sealed rows share no question or evidence line with training rows (fixtures excepted) |
| Licence | Distributed as CC BY-SA 4.0 because of share-alike sources (`data/selector_v2/NOTICE.md`) |
| Provenance | Raw-file and output sha256 in `data/selector_v2/manifest.json` |
| Personal data | None; the user's notes are never training data |

## Data card: selector data v3 (`data/selector_v3/`)

| | |
|---|---|
| Rows | train 3,676 (730 empty, 19.9%); dev 386; sealed 261; **update sealed 267** |
| Added | Fictional update templates (`update_current`, `update_sibling`, `update_lone_*`, `update_original`, `update_absent`) and LongMemEval knowledge-update questions. Gold is the current-value line only; outdated lines are listed in each row's `stale` field |
| Held out | The update sealed set uses attribute families and names that never appear in training; 8 book-club fixtures are evaluation only |
| Licence | CC BY-SA 4.0 (`data/selector_v3/NOTICE.md`); LoCoMo (CC BY-NC) not used |
| Provenance | `data/selector_v3/manifest.json` (seed 17, update seed 23) |

## Data card: selector data v4 (`data/selector_v4/`)

| | |
|---|---|
| Rows | train 4,449 (v3's 3,676 kept byte for byte + 773 teacher rows; 895 empty, 20.1%); dev 453 (386 + 67). No sealed file of its own |
| Teacher rows | 840 kept scenarios in `teacher_rows.jsonl`, eight kinds (`current`, `two_attr`, `split`, `change`, `sibling`, `original`, `lone`, `near_miss`); fictional, written by Claude Sonnet 5.5 and confirmed by a blind second pass; dropped IDs in `reports/selector_v4/dropped_rows.json` |
| Leak checks | The builder refuses any row naming a fixture fact (book, dues, Daniel, Aisha, Harbor Lights, …); no teacher question or line equals one in the v1–v3 sealed files; sealed-file hashes unchanged and recorded in the manifest |
| Licence | CC BY-SA 4.0 (`data/selector_v4/NOTICE.md`) |

## Data card: memory-admission data (`data/admission_reviewed_v0_2.jsonl`), research only

| | |
|---|---|
| Purpose | Train a small model that *suggests* whether a line is worth remembering. It never decides what is saved |
| Rows | 1,584 fictional records written for this project and reviewed by the user in batches: 960 keep, 528 skip, 96 uncertain (null labels) (`data/README.md`) |
| Splits used in the v2 experiment | own data: train 1,422 / validation 18 / test 48; plus LoCoMo turns: train 4,004 / validation 680 / test 1,198 (`reports/admission_v2/report.json`) |
| Label caveats | Own-data splits come from only three template families; LoCoMo labels are derived from model-generated observations, and LoCoMo has only 10 conversations |
| Result | A frozen-MiniLM + MLP (388 → 128 → 32 → 1, 53,953 parameters) lost to logistic regression on the same embeddings in every comparison (e.g. own test AP 0.730 vs 0.806). **Negative result**; model card: `models/admission-pilot-v0-seed17/MODEL_CARD.md` |
| Licence note | LoCoMo is CC BY-NC: used for research only and not committed to this repository (only its sha256 is recorded) |
