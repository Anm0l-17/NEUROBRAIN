# NeuroBrain final evaluation (29 November 2026)

Every number below cites the raw file it comes from. The selector counts are recomputed from the raw prediction
files by [`final_evaluation/counts.py`](final_evaluation/counts.py) (output: [`final_evaluation/counts.json`](final_evaluation/counts.json)).
All data is fictional or public. The sets are small; the numbers describe a prototype, not general accuracy.

**Read across rows with care.** The selector rows use three different sealed sets (359, 291 and 261 rows). Compare
models only within the same set. "Converted base" is the unmodified Qwen 3.5 4B taken through the same
merge → GGUF → Q4_K_M route as the adapters.

| # | Area | Set | Model / condition | Result | Raw file |
|---|---|---|---|---|---|
| 1 | Selector sealed gate v1 | v1 sealed, 359 rows (237 answerable) | Base `qwen3.5:4b` | answerable exact 135/237; abstain precision 0.955 | `reports/selector_v1/base_eval.json` |
| 2 | | | Converted base | answerable exact 127/237; abstain precision 0.889 | `reports/selector_v1/converted_base_eval.json` |
| 3 | | | Adapter v1 | answerable exact 122/237; abstain precision 0.571 (needed 0.85). **Gate failed** | `reports/selector_v1/adapter_eval.json` |
| 4 | Selector sealed gate v2 | v2 sealed, 291 rows (181 answerable) | Converted base | answerable exact 96/181; abstain recall 0.273, precision 1.000 | `reports/selector_v2/converted_base_eval.json` |
| 5 | | | Adapter v1 (reference) | answerable exact 107/181; abstain recall 0.982, precision 0.671 | `reports/selector_v2/adapter_v1_eval.json` |
| 6 | | | **Adapter v2** | answerable exact **140/181**; abstain recall 0.791, precision 0.870; 0 errors. **Gate passed, deployed** | `reports/selector_v2/adapter_eval.json` |
| 7 | Selector sealed gate v3 (items 1–5) | v3 sealed, 261 rows (142 answerable) | Converted base | answerable exact 85/142; abstain recall 0.403 | `reports/selector_v3/converted_base_eval.json` |
| 8 | | | Adapter v2 | answerable exact 112/142; abstain recall 0.849, precision 0.927 | `reports/selector_v3/adapter_v2_eval.json` |
| 9 | | | Adapter v3 | answerable exact 114/142; abstain recall 0.908, precision 0.923; 0 errors | `reports/selector_v3/adapter_eval.json` |
| 10 | Selector update gate v3 (items 6–9) | v3 update set, 267 rows | Converted base | current value 26/92; outdated line cited 82/115; book club 1/8 (dues 0/2) | `reports/selector_v3/converted_base_update_eval.json` |
| 11 | | | Adapter v2 | current value 46/92; outdated line cited 61/115; book club 2/8 (dues 0/2) | `reports/selector_v3/adapter_v2_update_eval.json` |
| 12 | | | Adapter v3 | current value **92/92**; outdated line cited **6/115**; book club **5/8 (dues 1/2)**, needed 6/8 and 2/2. **8 of 9 items pass; not promoted** | `reports/selector_v3/adapter_update_eval.json`, items via `reports/selector_v3/gate.py` |
| 13 | Selector v4 (distillation) | v3 sealed + update sets | Adapter v4 | **Pending: data built (4,449 training rows), not trained.** No result exists | `reports/selector_v4/README.md` |
| 14 | Retrieval fixture | 16 answerable + 6 near misses | Before / after stemming, stopwords, next-note slot | answering note in top five 14/16 → **16/16**; near misses refused 6/6 → 6/6 | `reports/retrieval_v1/before.json`, `reports/retrieval_v1/after.json` |
| 15 | Retrieval, encoder hybrid | same fixture | hybrid on | 16/16 (no gain); kept **off** | `reports/hybrid_v1/retrieval_on.json` |
| 16 | Live check, stored notes (book club page v5) | 20 questions: 13 answerable, 7 unanswerable | Unmodified `qwen3.5:4b` | **12/20** (7/13 answerable, 5/7 refused) | `reports/live_check/2026-11-27.json` |
| 17 | | | Selector v2 | **15/20** (9/13, 6/7) | `reports/live_check/2026-11-27.json` |
| 18 | | | Selector v3 | **17/20** (11/13, 6/7) | `reports/live_check/2026-11-27.json`; repeat identical in `2026-11-27-repeat.json` |
| 19 | Live check, page re-extracted with final code | same 20 questions | base / v2 / v3 | 14/20 / 17/20 / 17/20 | `reports/live_check/2026-11-27-reextracted.json` (repeat identical) |
| 20 | Hosted gate, 24 Nov | Supabase, signed in | save, retry, fresh search, second user, preview, forget | 8/8 steps PASS (single run) | `reports/demo_week/2026-11-24-hosted.md` |
| 21 | Screen OCR gate, 24 Nov | approved VS Code window | capture, preview, save, answer, other app in front | 5/5 PASS (single run) | `reports/demo_week/2026-11-24-hosted.md` |
| 22 | Notion gate, 24 Nov | one fictional page | preview, save, answer, edit → v2, change → v3 | 5/5 PASS (single run) | `reports/demo_week/2026-11-24-hosted.md` |
| 23 | Open WebUI gate, 24 Nov | 3 questions | Notion answer, OCR answer, no-evidence answer | 3/3 PASS | `reports/demo_week/2026-11-24-hosted.md` |
| 24 | Extraction fact recall, locked pages | 4 pages, 46 facts, written before any fix ran | old code → final code | 39/46 → **45/46**; time 26.8 s → 34.8 s (+30%) | `reports/extraction_recall_v1/test_old.json`, `test_prompt_retry.json` |
| 25 | Extraction fact recall, development pages | 7 pages, 79 facts (shaped the fix) | old code → final code | 70/79 → 79/79; time 53.6 s → 56.6 s | `reports/extraction_recall_v1/before.json`, `after.json` |
| 26 | Lifecycle fixtures F01–F11 | scripted; Notion and OCR simulated | final code | all pass | `reports/extraction_recall_v1/f01_f11_new.json` |
| 27 | Automated tests | `python3 -m unittest discover -s tests` | commit `4237dc5` | **108 run, 0 failures, 13 skipped** (optional numpy, training libraries or pinned encoder missing) | `reports/final_evaluation/test_run_2026-11-29.txt` |
| 28 | Admission model (negative) | own test 48 / LoCoMo test 1,198 | MLP vs logistic regression, average precision | trained on own data: own 0.730 vs **0.806**, LoCoMo 0.453 vs **0.531**; on LoCoMo + own: own 0.797 vs **0.851**, LoCoMo 0.584 vs **0.638**. Logistic regression wins every comparison | `reports/admission_v2/report.json` (`ours_only`, `combined`) |
| 29 | Generator adapters (negative) | 9 hand-written cases; 6 new probes | base vs adapter, all criteria | local pilot 4/9 vs 7/9 (failed); Kaggle compact, original instruction, 6/9 vs 8/9 (failed, needed 9/9); new probes with the expanded instruction 4/6 vs 4/6 (5/6 vs 5/6 with the original instruction; not promoted) | `reports/generator_pilot_v1/RESULTS.md`, `reports/attribution_followup/RESULTS.md` |
| 30 | Encoder hybrid cost | first question; process memory | hybrid on | +2.6 to 4.0 s on the first question; memory about 26 MB → 480–512 MB | `reports/hybrid_v1/README.md` |

## Notes

- **Which selector is live.** v2. v3 failed gate item 8 by the rule fixed before training, so it is not the default
  even though it beats v2 on the live check (row 18). v4 has no result yet (row 13).
- **Live check caveat.** The 20 questions were written after seeing the stored notes, so rows 16–19 are a regression
  check, not an unbiased score. v2 misses on stored notes: dues amount, who collects the dues, which Thursday, why the
  venue changed, and the library room fee (`reports/live_check/2026-11-27.json`).
- **Live database at the time of writing.** A read-only backup on 29 Nov shows the book club page still at version 5,
  the same page the live check used, plus one new source saved on 29 Nov that the live check did not include.
- **Single runs.** Rows 20–23 are single runs. A real network drop during a hosted write was not tested.
- **Negative results** (rows 28–29) are discussed in `docs/Final_Report.md` §4.2–4.3. Training settings, row counts and
  times for each selector are in the per-version READMEs and in `docs/Model_and_Data_Cards.md`.
