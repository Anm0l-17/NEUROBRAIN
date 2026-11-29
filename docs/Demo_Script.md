# Demo script (about 7 minutes)

Goes with `docs/Final_Slides.md`. Setup, commands and fixes are in `docs/Prototype_Demo_Runbook.md`. Do the setup
**before** you present: the app is running with selector v2, Open WebUI is open on a new chat with `neurobrain-memory`,
and a **new** fictional VS Code file is ready with breadcrumbs and sidebar hidden, for example `teal-kite.md` containing
only: *The teal kite workshop is on 4 December 2026.* Do not reuse `amber-lighthouse.md`: forgetting a screen capture
also removes earlier captures of the same window.

Two terminals:

- **Terminal A** (macOS Terminal app): screen watch.
- **Terminal B** (any terminal): forgetting. Before the demo, `cd /Users/anmolkumar/Documents/MINORPROJECT-NEUROBRAIN`.

| Time | Do | Say |
|---|---|---|
| 0:00 | Slides 1–3 | "Chatbots answer about your notes fluently but can't show where an answer came from. NeuroBrain only answers with exact quotes it stored, with a citation, or says it has no evidence." |
| 1:00 | Slides 4–6 | "The model picks which stored note answers. It returns note IDs, never its own text, so it cannot invent a fact." |
| 2:00 | **Demo 1: save from the screen.** In Terminal A start the screen watch (runbook §3), type `start`, click the VS Code window within 5 seconds. Point at the JSON line with `storage`. Type `stop`. | "Only this one approved window is read, with local OCR on the Mac. If another app comes to the front, it stops and saves nothing." |
| 3:00 | **Demo 2: ask.** In Open WebUI ask: *When is the teal kite workshop?* | "The answer is the exact line, with its source and the route `screen-ocr`." |
| 3:30 | Ask: *Who picks the books?* then *Why did the dues go up?* | "These come from a Notion page saved earlier. Each answer cites the line it came from." |
| 4:00 | **Demo 3: no evidence.** Ask: *When is the pink submarine launch?* | "Nothing in my notes says this, so it says so instead of guessing." |
| 4:30 | **Demo 4: forget** (only the source saved in Demo 1: in the first command's output it is the entry with the newest `imported_at`; screen captures show a path like `observation-….md`). In Terminal B run the three commands below. Then ask *When is the teal kite workshop?* again. | "Forgetting is previewed, then confirmed with a token. All versions are deleted and a receipt is stored. Now it has no evidence." |
| 5:30 | Slides 7–9 | "v2 passed a rule written before training. v3 was better on most measures but missed one item, so by our own rule it is not used. Two other models failed and we report that." |
| 6:30 | Slides 10–12 | "The main open problem is choosing the current fact over an older one. Next: score v4 with the same gate." |

Forget commands for Terminal B. Replace `SOURCE_ID` with the source's `id` from the first command, and `TOKEN` with the `preview_token` printed by the second. The third prints a receipt with `"verified": true` (tested on a copy of the database, 29 Nov):

```bash
PYTHONPATH=src .venv/bin/python -m neurobrain --db .neurobrain/observations.sqlite3 --notes-root examples/notes sources
```

```bash
PYTHONPATH=src .venv/bin/python -m neurobrain --db .neurobrain/observations.sqlite3 --notes-root examples/notes forget SOURCE_ID --preview
```

```bash
PYTHONPATH=src .venv/bin/python -m neurobrain --db .neurobrain/observations.sqlite3 --notes-root examples/notes forget SOURCE_ID --confirm TOKEN
```

**Rehearse this step on a copy first.** Never forget the book club page: the safe questions depend on it.

## Do not ask live

How much are the dues? · Who collects the dues? · Which Thursday does the book club meet on? · Why did the book club
venue change? · How much is the library room fee? (v2 gets these wrong; see runbook §5.)

## If asked

- *Is it fine-tuned?* Yes, only the citation selector (QLoRA on Qwen 3.5 4B). Extraction uses the stock model.
- *Does it learn my notes?* No. Notes stay in a database outside the model and are never training data.
- *Is forgetting unlearning?* No. It is deletion inside the app, with a receipt. It does not touch backups, the
  original file or chat history.
- *Why not v3?* It failed one of nine gate items fixed before training (real book-club page 5/8, needed 6/8).
- *How accurate is it?* On a sealed set the selector gets 140/181 answerable questions exactly right. Our 20-question
  live check was written after seeing the notes, so it is a regression check, not an accuracy score.
- *If the live demo fails:* switch to the backup video.
