# Hosted demo, 3 December: Supabase PostgreSQL

The demo saves to and answers from **Supabase PostgreSQL** instead of the local memory, with selector v5. It is switched
on by one file in your home folder, `~/neurobrain-hosted.zsh`, loaded after the usual demo shortcuts. Nothing in the
local demo changes: a Terminal tab that does not load the file is in local mode.

## What is different

| | Local demo | Hosted demo |
|---|---|---|
| Where notes live | `~/neurobrain-rehearsal.sqlite3` | Supabase project "Neurobrain" (`fwntgbubdycxgtsdpdzd`) |
| Sign-in | none | demo account email and password, typed in each tab with `nbsignin` |
| Network | not needed | **Wi-Fi needed** |
| Answer model | v4 | v5 (`neurobrain-selector-v5`) |

**The hosted memory is empty.** Notes in the local practice or real memory are not in Supabase. Save everything the
demo asks about again, in hosted mode, before presenting.

## Run it (rehearse tonight with your real demo questions)

Keep the NeuroBrain Dock app **closed**. Use the macOS Terminal app, new tabs.

**Tab A (chat):**

```bash
source ~/neurobrain-demo.zsh && source ~/neurobrain-hosted.zsh
```
```bash
nbsignin
```
```bash
nbchat
```

You should see `Chat memory: HOSTED Supabase`, `Answer model: neurobrain-selector-v5` and a sign-in time left.

**Tab C (saves):**

```bash
source ~/neurobrain-demo.zsh && source ~/neurobrain-hosted.zsh
```
```bash
nbsignin
```
```bash
nbsetup
```

Then `nb` (Notion page), `nbweb` (front Brave page) and `nbcode` (VS Code window) as in the local demo. Each prints
`Saved N notes to Supabase (version V)`. Open WebUI is unchanged: model `neurobrain-memory`.

**Forget:** `nbforget` (the Notion page) or `nbforgetlast` (the last save in that tab). It asks before deleting.

## The one thing that can go wrong live: the sign-in expires

A sign-in token lasts about an hour unless you raised the project's JWT expiry in the Supabase dashboard (your choice;
it is an account setting). `nbstatus` shows the minutes left and tests the connection ("reachable"; 0 notes found is normal
for an empty memory). If it has expired: `nbsignin` in that tab, and **restart `nbchat`** in the chat tab (it reads the
sign-in once at start). Sign in within the hour before you present and run `nbstatus` just before.

## Falling back to local

Open a **new** tab and load only `source ~/neurobrain-demo.zsh`, then use `nbchat`, `nb`, `nbweb` and `nbcode` as before
(your local memory is untouched). Stop the hosted chat first (Ctrl+C in its tab): both use port 8766.

## What was changed to make this work (2 December)

- **Supabase database:** migration `c3_browser_route_and_note_cap` (`supabase/c3_browser_route_and_note_cap.sql`) rewrote
  the live function `c2_memory`: it now accepts the `browser-page` route (nbweb) and up to 200 notes per page instead of 12
  (`nb` saves every sentence). Nothing else changed; only signed-in users can run it. To undo, run the same rewrite
  in reverse (`'browser-page'` out of the route list, `200` back to `12`).
- **Code:** `src/neurobrain/cloud.py` allows the `browser-page` route, here and in the demo worktree
  (`demo-prep-passage-sonnet-d8c5bf`, **uncommitted there**; its owner should commit it). One test added.
- **Not changed:** the Dock app and the redesigned app (they keep their own settings), the local memory, `PASS_RULE.md`.

## Known limits

- Search is Postgres full-text (OR of the question's words), not the local SQLite search: rehearse the exact questions.
- A page over 200 sentences cannot be saved hosted.
- `nbforgetlast` only knows saves made in the same tab.
- The hosted path was checked here with stubs and a wiring test; the live save and answer were not run (no password).
