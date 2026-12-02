# Prototype demo runbook (final; written 29 November 2026 for the 30 November demo)

Use fictional content only. Do a full rehearsal on the presentation Mac a day early. Never show the chat key or the
Notion token on screen, in slides or in a recording.

**What is live in the demo:** extraction with `qwen3.5:4b`, citation selection with **`neurobrain-selector-v5`**
(the project default by the user's decision; it passes 9 of 9 gate items but did not meet the rule for replacing v4, see `reports/selector_v5/README.md`), FTS5 search, and Open WebUI as the chat window. Selector v3 is installed in
Ollama but is not the default (it failed 1 of 9 gate items). v4 is not trained.

Paths used below:

- `ROOT` = `/Users/anmolkumar/Documents/MINORPROJECT-NEUROBRAIN` (holds `.venv`, the live database
  `.neurobrain/observations.sqlite3` and the notes folder `examples/notes`)
- `APP` = `$ROOT/.claude/worktrees/prototype-remaining-work-c15a7d` (the checkout the demo app runs from until the
  final PR is merged)

## 1. Start the app (one terminal, about 1 minute)

1. Open the **Ollama** app and wait for its menu-bar icon.
2. If an older NeuroBrain app is already running in a terminal, click that terminal and press `Ctrl+C`.
   Check: `lsof -nP -iTCP:8766 -sTCP:LISTEN` should print nothing.
   *Why:* on 29 Nov the app on port 8766 was running from the main checkout's `demo-week-2026-11` code, which
   answers with plain `qwen3.5:4b`, not selector v2.
3. Load the saved chat key into this terminal without printing it:

   ```bash
   export NEUROBRAIN_CHAT_KEY="$(cat ~/.neurobrain_chat_key)"
   ```

4. Start the app with selector v2:

   ```bash
   /Users/anmolkumar/Documents/MINORPROJECT-NEUROBRAIN/.claude/worktrees/prototype-remaining-work-c15a7d/scripts/start_prototype.sh
   ```

   It refuses to start if Ollama is closed or `neurobrain-selector-v5` is missing. Leave this terminal open.
5. Open Open WebUI. Its connection to `http://127.0.0.1:8766/v1` already holds the same key, so nothing to paste.

After the final PR is merged (plan item F5), the same two commands work with `scripts/start_prototype.sh` from the
merged checkout; that script also defaults to v2.

## 2. Pick the right model in Open WebUI

- In the model menu choose **`neurobrain-memory`**.
- **Never** choose `qwen3.5:4b` or any other raw Ollama model: those answer from general knowledge and can call
  Open WebUI's own tools (for example the calendar), so their answers are not from your notes and have no citations.
- `neurobrain-test` is general chat without memory.
- Start a **new chat** for the demo so old history is not on screen.

## 3. Screen-watch demo (save from an approved VS Code window)

Run this in the **macOS Terminal app** (not in the Claude app): only Terminal has the Screen Recording permission
(System Settings → Privacy & Security → Screen Recording → Terminal on).

Set up VS Code first:

1. Open one fictional file in its own VS Code window (one fictional fact per line).
2. **Hide the breadcrumbs** (View → Appearance → Breadcrumbs off) and **hide the sidebar** (`Cmd+B`). Close chat
   panels. On 24 Nov a long breadcrumb path plus stray chat lines made the model return no notes.
3. Copy the window title exactly as macOS shows it, without the app suffix, for example `amber-lighthouse.md`.

Then in Terminal (replace the title):

```bash
cd /Users/anmolkumar/Documents/MINORPROJECT-NEUROBRAIN/.claude/worktrees/prototype-remaining-work-c15a7d
```

```bash
PYTHONPATH=src:. /Users/anmolkumar/Documents/MINORPROJECT-NEUROBRAIN/.venv/bin/python -m neurobrain.observe --screen-title 'amber-lighthouse.md' --watch --save-extracted --db /Users/anmolkumar/Documents/MINORPROJECT-NEUROBRAIN/.neurobrain/observations.sqlite3 --notes-root /Users/anmolkumar/Documents/MINORPROJECT-NEUROBRAIN/examples/notes
```

4. Type `start` and press Return, then click the VS Code window **within 5 seconds**.
5. Each change on screen prints one JSON line with the saved notes (`storage`). Type `pause`, `resume` or `stop`
   (or just Return) in Terminal.
6. The session ends by itself after **5 minutes**. If another app comes to the front, capture stops
   ("Screen observation stopped: check recording permission and approved foreground window") and nothing is saved. That is the privacy check working, not a crash.
7. Ask about the new fact in Open WebUI. The answer shows the exact line and the route `screen-ocr`.

This writes to the live database, so use fictional text only.

## 4. Safe demo questions

These got the right answer with selector v2 on the stored notes (`reports/live_check/2026-11-27.json`):

| Ask | Expected |
|---|---|
| Who picks the books? | "Priya stepped back as organizer in March and handed book selection to Daniel" |
| What is the current book? | "…switched to Salt and Signal" |
| Where does the book club meet? | Wharf Road public library, Meeting Room B, 6:30 pm |
| Is parking free? | "Parking is free on the street after 6 pm." |
| Which chapter should we read up to? | "…read up to chapter 10…" |
| Why did the dues go up? | "dues went up to $8 a month to cover the library room fee" |
| When is the amber lighthouse audit? | "…on 9 December 2026." (from the screen) |
| When is the pink submarine launch? | "I could not find stored evidence…" (good no-evidence demo) |
| When is the book club holiday party? | no evidence (correct: the page never says) |

Forgetting demo: preview, then confirm forgetting a **fictional test source** (not the book club page), and ask again
to show "no evidence".

## 5. Known misses with v2: do not ask these live

| Question | What v2 does |
|---|---|
| How much are the dues? | Cites the old "Dues are $5 a month…" line instead of the $8 update |
| Who collects the dues? | Cites "…collected by Daniel" (the old holder); the page later says Aisha |
| Which Thursday does the book club meet on? | Cites the old "first Thursday" line; it moved to the second Thursday |
| Why did the book club venue change? | No evidence (search misses the wording) |
| How much is the library room fee? | Cites a line that mentions the fee but never states it |

If asked, say so plainly: choosing the *current* fact over an older one is the main open problem. Selector v3 was
trained for it and gets 92/92 on sealed template rows, but only 5/8 on the real page, so it was not promoted
(`reports/Final_Evaluation_2026-11.md`, rows 12 and 16–18).

## 6. If something fails

| Symptom | Fix |
|---|---|
| "Set NEUROBRAIN_CHAT_KEY first." | Run step 1.3 again in the same terminal |
| "Ollama is not running." | Open the Ollama app, wait, run step 1.4 again |
| Open WebUI says connection error | The app terminal was closed; repeat section 1 |
| Screen watch saves nothing | Title not exact, Terminal lacks Screen Recording, or breadcrumbs/sidebar visible |
| Answer has no citation | Wrong model picked: switch to `neurobrain-memory` |
| Live demo cannot run | Play the backup video (plan item C4) |

## 7. Claims to avoid

- Do not say NeuroBrain "learns" your notes: memory stays outside the model weights.
- Do not call forgetting "unlearning": it is application-level deletion with a receipt.
- Do not present 17/20 or 15/20 as accuracy: those questions were written after seeing the notes.
- Do not say v3 or v4 is in use.

## Appendix: acceptance fixtures F01–F13 (from the 23 Nov run sheet)

F01–F11 pass in the scripted run (Notion and OCR simulated): `reports/extraction_recall_v1/f01_f11_new.json`.
F12 (network drop during a hosted write) was not tested. F13 (second user sees nothing) passed on 24 Nov
(`reports/demo_week/2026-11-24-hosted.md`).

| ID | Input / action | Expected result |
|---|---|---|
| F01 | Notion: "The violet demonstration is on 23 November 2026." | Retained after explicit save |
| F02 | Saved Markdown: "Mira prefers concise answers with references." | Preference retained |
| F03 | VS Code, Auto Save off: "The amber rehearsal room is Cedar 417." | Screen-only fact answerable before saving the file |
| F04 | Save F03 to its file | One logical note with linked routes (single-sentence facts; multi-line files whose quotes differ do not link yet) |
| F05 | Replace F01's date with 24 November | New version; answer uses 24 |
| F06 | "Okay, thanks." | Nothing useful retained |
| F07 | "Move that to there after the thing is finished." | Nothing stored |
| F08 | `neurobrain: do-not-store` plus a marker | Rejected before the model runs |
| F09 | Unrelated question | No evidence |
| F10 | Other app in front, pause, stop | No capture, no save |
| F11 | Forget F01 and reopen | All versions gone; F02 kept |
| F12 | Disconnect during a hosted write | No false "saved", no duplicate (not tested) |
| F13 | Query hosted rows as a second user | Nothing returned |
