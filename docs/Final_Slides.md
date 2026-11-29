---
marp: true
paginate: true
title: NeuroBrain — a local memory assistant that shows its evidence
---

<!-- Export later (E3): npx @marp-team/marp-cli docs/Final_Slides.md --pptx   (or --pdf). Numbers: reports/Final_Evaluation_2026-11.md (C2 rows). -->

# NeuroBrain

### A local memory assistant that answers only with exact, cited quotes from your own notes, and forgets on command

Minor project, November 2026

*[Name, roll number, guide, department, college]*

---

## 1. The problem

- Personal facts are spread across notes, pages and screens.
- A chatbot asked about them answers **fluently and wrongly**, and cannot say where an answer came from.
- Three questions a memory assistant must answer:
  1. **Where did this come from?**
  2. **Is it supported by my notes?**
  3. **Can I remove it?**

---

## 2. Objectives

1. Take in only sources the user **explicitly selects**, on the user's own Mac.
2. Store **evidence**: exact text, source, position, time, version.
3. Answer with **cited evidence, or say "no evidence"**.
4. **Delete** a source and everything derived from it, with a receipt.
5. **Train** one component and judge it against a baseline, with a pass rule fixed **before** training.

---

## 3. Related work: what we took

- 22-paper literature review (agent memory, continual adaptation, unlearning, on-device models).
- Memory needs **provenance and versions**, not just a bigger vector store.
- "Newest wins" is not enough: correction vs replacement vs coexistence.
- Failing to recall is **not** proof of deletion → we claim **deletion**, not unlearning.
- **Decision:** keep memory **outside the model weights**.

---

## 4. Architecture (as built)

```
File / Notion page / approved VS Code window (local OCR)
  → input policy → Qwen 3.5 4B picks exact quotes → every quote checked against the source
  → SQLite (versions, notes, FTS5 search)            [optional: Supabase, hosted]

Question (Open WebUI, model "neurobrain-memory")
  → search top 5 notes → citation selector v2 picks note IDs → re-check notes still exist
  → exact stored quotes with citations, or "no stored evidence"

Forget: preview → confirm token → delete all versions, tombstone, receipt
```

Diagram source: `docs/NeuroBrain_Architecture.mmd`

---

## 5. Evidence guarantees

- **Exact quotes only:** a note is stored only if its text occurs in the source; reworded quotes are dropped.
- **Checked twice:** saving repeats the check with the source hash and offsets.
- **The selector cannot write:** it returns note IDs only; the app shows the stored text.
- **Re-check before reply:** a note deleted in between is never shown.
- **Limit:** this guarantees *where* text came from, not that it is the *right or current* note.

---

## 6. What we trained: the citation selector

- Task: question + up to 5 note lines → IDs of the lines that answer, or none.
- QLoRA on Qwen 3.5 4B (rank 16, ~30.5 M trainable parameters), one Kaggle T4.
- Data: SQuAD 2.0, HotpotQA, LongMemEval + fictional fixtures. **Never the user's notes.**
- Served through Ollama after GGUF conversion; always compared with the **converted base**.

| Version | Change | Gate |
|---|---|---|
| v1 | first data | **Fail** (refused too often) |
| v2 | fixed data mix | **Pass → deployed** |
| v3 | + old-vs-new value rows | **Fail** 1 of 9 items |
| v4 | + Sonnet-written rows (distillation) | **Pending** (not trained) |

---

## 7. Results: sealed gates

| Set | Converted base | Adapter |
|---|---|---|
| v2 sealed, answerable exact | 96/181 | **v2: 140/181** (C2 row 4, 6) |
| v2 sealed, abstain precision | 1.000 | v2: 0.870 (needed 0.85) |
| v3 update set, current value chosen | 26/92 | v2: 46/92 · **v3: 92/92** (C2 rows 10–12) |
| v3 update set, outdated line cited | 82/115 | v2: 61/115 · **v3: 6/115** |
| Real book-club page fixtures | 1/8 | v2: 2/8 · v3: 5/8 (**needed 6/8**) |

v3 is better on almost everything, but the rule was fixed in advance → **v2 stays**.

---

## 8. Results: end to end and system

| Check | Result |
|---|---|
| Live check, 20 questions on stored notes | base 12/20 · **v2 15/20** · v3 17/20 (C2 rows 16–18) |
| Retrieval fixture, answer in top 5 | 14/16 → **16/16** (C2 row 14) |
| Extraction, locked pages | 39/46 → **45/46** facts (C2 row 24) |
| 24 Nov live gates: hosted, OCR, Notion, Open WebUI | all **PASS** (single runs) (C2 rows 20–23) |
| Automated tests | **108 run, 0 failures**, 13 skipped (C2 row 27) |

The 20 questions were written after seeing the notes: a regression check, not an accuracy score.

---

## 9. Negative results (reported honestly)

- **Admission model** (what is worth remembering): an MLP lost to plain logistic regression in **every** comparison
  (e.g. 0.730 vs 0.806 average precision) → it only shows a preview score, never decides (C2 row 28).
- **Generator fine-tune** (writing answers): failed attribution tests (e.g. 8/9 where 9/9 was required) →
  the product quotes stored notes instead of generating text (C2 row 29).
- **Encoder hybrid search:** no gain, +~500 MB memory → available but **off** (C2 rows 15, 30).

---

## 10. Limitations

- Small evaluation sets; some written by us and used to shape fixes.
- **Choosing the current fact over an older one** is the main open fault of the live selector.
- A question that shares no word with its note can be missed.
- Flat Notion pages and one editor window only; deletion is application-level, not forensic.
- Single user, one Mac.

---

## 11. Future work

- **Train and score v4** against the same 9-item gate; promote only if all pass.
- Temporal facts: validity intervals and explicit replacement.
- Stronger retrieval with a relevance cut-off; per-passage forgetting.
- Larger, independently written evaluation set.
- **Weight-space programming** (Takehi et al., MIT blog post, Nov 2026, *not peer reviewed*): LLMs editing a small
  network's weights directly. A possible alternative to retraining the selector, and a reason to keep facts
  **outside** the weights where users can see and delete them.

---

## 12. Conclusion and demo

- A useful, inspectable memory can be built around **frozen weights**: the model chooses, the database holds the facts,
  the user sees the original words and can remove them.
- One fine-tune passed a rule set in advance and is live; two others fell short and decide nothing.

**Live demo:** save from a screen → ask → cited answer → "no evidence" → forget.

Questions?
