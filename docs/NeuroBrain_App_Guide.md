# NeuroBrain: how to use it (no Terminal)

NeuroBrain keeps the sentences you save from a Notion page and answers questions about them, right in its own window. Everything stays on this Mac.

**Before you start:** close any NeuroBrain you started in Terminal (Ctrl+C in that tab). The app and the Terminal chat cannot both use the Open WebUI connection (port 8766); your questions in the app still work either way.

## Open it

Click **NeuroBrain** in the Dock. It opens Ollama and the NeuroBrain page in your browser. The line at the bottom of the left side bar says **Ready** when the models are in place. If it names a problem (for example Ollama is not open), open **Settings** and press **Check again**.

On a phone-sized window the side bar hides behind the **☰** button.

## Ask a question

Type in the box at the bottom and press Return. Pick how to answer:

- **Exact quotes** shows the sentences you saved, word for word, with where each one came from.
- **Short answer** has the model on this Mac write a few sentences. It is clearly marked as model-written, and the notes it used are listed under it. Check it against those notes.

Ask a full question that names the subject ("When is the teal kite workshop?"). Each question is read on its own, so "it" or "that" does not work. If nothing was saved about it, NeuroBrain says so.

## Save from Notion

The first time, click **Save from Notion**, paste your Notion token (it stays hidden and is never shown again) and the page link (in Notion: **•••** then **Copy link**), then press **Connect and save**. After that, **Save from Notion** saves straight away. It takes 10 to 30 seconds, then lists what it kept. **Edited the page? Save it again.** If the page was saved before, NeuroBrain asks first, because the new save replaces the old notes.

Every sentence of the page is kept. Dividers, images and bookmarks are skipped; indents, tables and @ mentions are not readable, so use plain lines.

## Save from VS Code and the browser

**Save from VS Code:** open your note in VS Code, press the button, then click the VS Code window within 20 seconds and stay on it until you hear a sound. NeuroBrain reads the text in the editor once (not the side bar, tabs or terminal). The first time, macOS asks whether NeuroBrain may record the screen: allow it under System Settings, then quit and reopen NeuroBrain.

**Save from browser:** open the page in a normal (not private) Brave window and press the button. If you highlighted text, only that is saved; otherwise NeuroBrain keeps the page's article paragraphs. The first time, macOS asks whether NeuroBrain may control Brave: click OK, and in Brave turn on View, Developer, Allow JavaScript from Apple Events. Google Docs and Slides can't be read; paste them into Notion instead.

## Forget

Under **Saved notes**, press **Forget** next to a source. NeuroBrain lists exactly which sentences will be deleted and asks **Yes, forget** or **No, keep it**. It then clears the chat, so the deleted sentences are not left on screen. Your Notion page and files are not changed. The same exact text cannot be saved again until you change a word.

## Practice

**Settings** has **Turn practice on**: rehearse on a copy of your memory. A **Practice mode** bar shows while it is on, and nothing you save or forget touches the real memory. Turn it off before the real presentation; the copy is then deleted.

## Open WebUI

The same notes are also available in Open WebUI (**Settings** has a link): start a new chat and pick **neurobrain-memory** (exact quotes) or **neurobrain-explain** (short answer).

## If something goes wrong

| What you see | What to do |
|---|---|
| "Ollama isn't open" at the bottom of the side bar | Open the Ollama app, then **Settings**, **Check again**. |
| "The model on this Mac didn't answer" | Make sure Ollama is open, then ask again. |
| "Notion did not accept the token" | Connect Notion again with the right token (**Settings**, **Change token or page**). |
| "Notion can't find that page" | Check the link, and in Notion add your connection to the page (••• then Connections). |
| "You forgot this exact text earlier" | Change a word on the page, then save again. |
| "I couldn't read the VS Code window" | Keep VS Code in front while it reads, and check NeuroBrain is allowed under Screen Recording. |
| "NeuroBrain stopped" message | Quit and open NeuroBrain again. Details are in `.neurobrain/app.log`. |

To stop NeuroBrain, press Cmd+Q (or right-click its Dock icon, then Quit). Clicking the Dock icon again brings the page back.

## For the developer (once)

Build the app from a checkout that will stay, then drag `.neurobrain/NeuroBrain.app` to the Dock:

```bash
scripts/build_app.sh
```

It uses the memory and Python of the main checkout (`NEUROBRAIN_DATA_ROOT` changes that) and the chat key in `~/.neurobrain_chat_key`. It answers with selector v5 and the same switches as the demo's `nb` and `nbchat`: whole-page saving, the broad-question retry and the short-answer mode (set `NEUROBRAIN_SELECTOR_MODEL` and friends to change them). The Notion token is kept in `~/.neurobrain_notion_token` (readable only by you). The page is served from the checkout, so a new page needs only a restart of the app; only Swift changes need a rebuild, and a rebuild makes macOS ask for Screen Recording again.
