# NeuroBrain: how to use it (no Terminal)

NeuroBrain remembers what you write in a Notion page or in a VS Code window, and answers questions about it in the chat. Everything stays on this Mac.

**Before you start:** close any NeuroBrain you started in Terminal before (press Ctrl+C in that Terminal tab), or the app cannot start its chat.

## Step 1 · Open NeuroBrain

Click **NeuroBrain** in the Dock. It opens Ollama and the chat window for you, then opens the NeuroBrain page in your browser.

The **Ready to go** box should show five green ticks. If one is red, the box says what to do (for example "Open the Ollama app, then press Check again").

The first time only, macOS asks whether NeuroBrain may record the screen. Click **Open System Settings**, switch **NeuroBrain** on, then quit NeuroBrain (Cmd+Q) and open it again.

## Step 2 · Save a Notion page

The first time only: open **Connect Notion**, paste your Notion token (it stays hidden and is never shown again) and the page link (in Notion: **•••** then **Copy link**), then click **Connect**.

Click **Save page**. After 10 to 30 seconds the page lists the sentences NeuroBrain kept. **Edited the page? Click Save page again.** If the page was saved before, NeuroBrain asks first, because the new save replaces the old notes.

Use a plain page: no indents, toggles, tables, dividers or @ mentions. Name the subject in each sentence (not "it" or "they").

## Step 3 · Save from the screen

Open your note in its own VS Code window, with the side bar hidden (Cmd+B). Type the window's name (for example `teal-kite.md`) in the box once; NeuroBrain remembers it.

Click **Save from screen**, then click your VS Code window within 5 seconds. **Stay on VS Code until you hear a sound.** Then come back to the page: it lists what it saved.

## Step 4 · Ask questions

Click **Open chat**. Start a new chat and pick **neurobrain-memory**. Ask a full question, such as "When is the teal kite workshop?". Every answer is an exact quote with its source. If nothing was saved about it, NeuroBrain says so.

## Step 5 · See what is saved, and forget

The box **What NeuroBrain remembers** lists everything saved. Click **Forget…** next to an item: NeuroBrain shows exactly which sentences will be deleted and asks **Yes, forget** or **No, keep it**. Your Notion page and files are not changed.

After forgetting, the same exact text cannot be saved again. Change one word to save it again.

## Practising first

Click **Turn practice on** to rehearse on a copy of your memory. A yellow **PRACTICE MODE** bar shows while it is on. Anything saved or forgotten in practice does not touch the real memory. Click **Turn practice off** before the real presentation; the copy is then deleted.

## If something goes wrong

| What you see | What to do |
|---|---|
| "Port 8766 is busy" | A Terminal NeuroBrain is still running. Close it, then click **Restart chat**. |
| "Notion did not accept the token" | Connect Notion again with the right token. |
| "Notion cannot find that page" | Check the link, and in Notion add your connection to the page (••• then Connections). |
| "Could not read the window" | Check the window name is exact, VS Code was in front, and NeuroBrain is allowed under Screen Recording. |
| "You forgot this exact text earlier" | Change a word on the page, then save again. |
| "NeuroBrain stopped" message | Quit and open NeuroBrain again. The details are in `.neurobrain/app.log`. |

To stop NeuroBrain, press Cmd+Q (or right-click its Dock icon, then Quit). Clicking the Dock icon again brings the page back.

## For the developer (once)

Build the app from a checkout that will stay, then drag `.neurobrain/NeuroBrain.app` to the Dock:

```bash
scripts/build_app.sh
```

It uses the memory and Python of the main checkout (`NEUROBRAIN_DATA_ROOT` changes that), the chat key in `~/.neurobrain_chat_key`, and selector v2. The Notion token is kept in `~/.neurobrain_notion_token` (readable only by you). Rebuilding the app makes macOS ask for Screen Recording again.
