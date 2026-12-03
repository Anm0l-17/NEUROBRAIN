import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

from neurobrain.browser import read_page
from neurobrain.core import MemoryError, MemoryStore
from neurobrain.observe import main
from neurobrain.screen import EditorReader, editor_text


def line(text, x, y, w, h=0.018):
    return {"text": text, "x": x, "y": y, "w": w, "h": h}


# A VS Code window as the recognizer reports it: side bar, tabs, gutter, wrapped text, panel, status bar.
WINDOW = [
    line("EXPLORER", 0.06, 0.07, 0.06),
    line("reef-notes.md", 0.07, 0.12, 0.09),
    line("a very old draft file name here", 0.07, 0.15, 0.15),
    line("reef-notes.md", 0.30, 0.06, 0.09),
    line("notes > reef-notes.md", 0.30, 0.09, 0.14),
    line("1", 0.27, 0.13, 0.008),
    line("# Coral reefs", 0.30, 0.13, 0.12),
    line("3", 0.27, 0.19, 0.008),
    line("Coral reefs cover less than one percent of the ocean floor, yet they", 0.30, 0.19, 0.60),
    line("shelter about a quarter of all known marine species.", 0.30, 0.215, 0.45),
    line("Warming water can make corals expel their algae, a process known as", 0.30, 0.265, 0.60),
    line("bleaching.", 0.30, 0.29, 0.08),
    line("- Overfishing makes recovery harder.", 0.30, 0.315, 0.32),
    line("minimap words that sit far right", 0.93, 0.20, 0.05),
    line("PROBLEMS  OUTPUT  TERMINAL", 0.30, 0.70, 0.25),
    line("anmol typed a long shell command in this terminal", 0.30, 0.74, 0.50),
    line("Ln 7, Col 12  Spaces: 4  UTF-8  Markdown", 0.60, 0.97, 0.35),
]
EXPECTED = (
    "# Coral reefs\n"
    "Coral reefs cover less than one percent of the ocean floor, yet they "
    "shelter about a quarter of all known marine species.\n"
    "Warming water can make corals expel their algae, a process known as bleaching.\n"
    "- Overfishing makes recovery harder."
)


def probe(lines=WINDOW, title="reef-notes.md — notes", code=0, err=""):
    out = json.dumps({"window_id": 4, "title": title, "lines": lines}).encode()
    return CompletedProcess([], code, out, err.encode())


def brave(stdout="", code=0, stderr=""):
    return lambda *_, **__: CompletedProcess([], code, stdout, stderr)


def picked(address, text):
    return brave(address + "\n" + json.dumps({"selection": text}))


def page(address, *blocks):
    return brave(address + "\n" + json.dumps({"blocks": [dict(linked=0, main=False) | b for b in blocks]}))


class EditorTextTests(unittest.TestCase):
    def test_only_the_editor_paragraphs_are_kept_and_rejoined(self):
        self.assertEqual(editor_text(WINDOW), EXPECTED)

    def test_line_numbers_read_into_the_lines_are_removed(self):
        rows = [
            line("1 The first sentence of the notes file is here.", 0.30, 0.2, 0.4),
            line("2 The second sentence of the notes file is here.", 0.30, 0.23, 0.41),
        ]
        self.assertEqual(
            editor_text(rows),
            "The first sentence of the notes file is here.\nThe second sentence of the notes file is here.",
        )

    def test_tabs_and_file_path_never_reach_the_note(self):
        body = "The reef notes say the water has been warm for many weeks."
        for tabs, crumb in (
            ("reef-notes.md   Welcome   settings.json", "notes > reef-notes.md"),
            ("coral-reef-bleaching-notes.md", "notes > coral-reef-bleaching-notes.md > # Coral reefs > ## Why they are in danger now"),
        ):
            rows = [line(tabs, 0.30, 0.06, 0.4), line(crumb, 0.30, 0.09, 0.5), line(body, 0.30, 0.19, 0.55)]
            self.assertEqual(editor_text(rows), body)

    def test_two_readings_of_one_line_keep_the_better_one(self):
        good = "The reef notes say the water has been warm for many weeks."
        rows = [
            dict(line("The reef notes say the water", 0.30, 0.2, 0.27), c=1.0),
            dict(line(good, 0.30, 0.201, 0.55), c=1.0),
            dict(line("Tho reet netes sav thc wator has been warn tor manv weeks", 0.30, 0.199, 0.55), c=0.3),
        ]
        self.assertEqual(editor_text(rows), good)

    def test_file_names_in_the_side_bar_do_not_cut_the_first_lines(self):
        body = "The reef notes say the water has been warm for many weeks."
        rows = [
            line("reef-notes.md", 0.22, 0.05, 0.08),
            line(body, 0.26, 0.11, 0.55),
            line("meeting notes from last week.md", 0.05, 0.13, 0.15),
            line("README.md", 0.05, 0.18, 0.05),
        ]
        self.assertEqual(editor_text(rows), body)

    def test_pieces_of_one_screen_line_are_joined_but_not_the_side_bar(self):
        rows = [
            line("todo list for the whole team.txt", 0.05, 0.20, 0.17),
            line("The reef notes say the", 0.30, 0.20, 0.17),
            line("water has been warm for many weeks.", 0.475, 0.20, 0.27),
        ]
        self.assertEqual(editor_text(rows), "The reef notes say the water has been warm for many weeks.")

    def test_a_chat_panel_on_the_right_does_not_replace_the_editor(self):
        editor = [line("The reef notes say the water has been warm for many weeks.", 0.20, 0.2, 0.4)]
        chat = [line(f"This assistant reply number {n} is long and talks about other things.", 0.68, 0.2 + n / 40, 0.3) for n in range(2)]
        self.assertEqual(editor_text(editor + chat), editor[0]["text"])

    def test_numbers_merged_into_first_lines_keep_those_lines(self):
        rows = [
            line("3 Coral reefs cover less than one percent of the ocean floor, yet they", 0.27, 0.19, 0.63),
            line("shelter about a quarter of all known marine species.", 0.30, 0.215, 0.45),
        ]
        self.assertEqual(
            editor_text(rows),
            "Coral reefs cover less than one percent of the ocean floor, yet they "
            "shelter about a quarter of all known marine species.",
        )

    def test_a_sentence_that_starts_with_a_year_is_kept_whole(self):
        rows = [line("2026 was the warmest year that this reef has seen.", 0.30, 0.2, 0.5)]
        self.assertEqual(editor_text(rows), rows[0]["text"])

    def test_an_unnamed_window_takes_the_file_name_from_the_tab(self):
        rows = [
            line("Search", 0.36, 0.02, 0.05),
            line("amber-lighthouse.md", 0.076, 0.07, 0.13),
            line("1", 0.082, 0.108, 0.006),
            line("The amber lighthouse audit for project Wren is on 9 December 2026.", 0.113, 0.108, 0.45),
            line("2", 0.082, 0.136, 0.006),
            line("today the second line has five words", 0.113, 0.136, 0.19),
            line("i hate something", 0.113, 0.163, 0.11),
            line("Restricted Mode", 0.05, 0.97, 0.09),
            line("Ln 3, Col 17", 0.62, 0.97, 0.07),
        ]
        with patch("neurobrain.screen.subprocess.run", return_value=probe(lines=rows, title="")):
            title, text = EditorReader().read()
        self.assertEqual(title, "amber-lighthouse.md")
        self.assertEqual(
            text,
            "The amber lighthouse audit for project Wren is on 9 December 2026.\n"
            "today the second line has five words\ni hate something",
        )

    def test_status_bar_scraps_are_not_saved(self):
        rows = [
            line("The amber lighthouse audit for project Wren is on 9 December 2026.", 0.113, 0.108, 0.45),
            line("today the second line has five words", 0.113, 0.136, 0.19),
            line("0A0", 0.17, 0.9755, 0.02),
            line("Ln 5, Col 1", 0.62, 0.9765, 0.07),
        ]
        self.assertEqual(
            editor_text(rows),
            "The amber lighthouse audit for project Wren is on 9 December 2026.\ntoday the second line has five words",
        )

    def test_welcome_tab_is_refused(self):
        with patch("neurobrain.screen.subprocess.run", return_value=probe(title="Welcome — notes")):
            with self.assertRaisesRegex(MemoryError, "Welcome"):
                EditorReader().read()

    def test_no_sentences_gives_nothing(self):
        self.assertEqual(editor_text([line("EXPLORER", 0.1, 0.1, 0.1), {"text": 3}]), "")

    def test_reader_returns_title_and_text_and_explains_failures(self):
        with patch("neurobrain.screen.subprocess.run", return_value=probe()):
            self.assertEqual(EditorReader().read(), ("reef-notes.md — notes", EXPECTED))
        for result, message in (
            (probe(code=1, err="Capture check failed: denied"), "Screen Recording"),
            (probe(code=1, err="Capture check failed: wrongApp"), "did not come to the front"),
            (probe(code=1, err="Capture error: image too small\nProbe stopped."), "image too small"),
            (probe(lines=[]), "Zen Mode"),
        ):
            with patch("neurobrain.screen.subprocess.run", return_value=result):
                with self.assertRaisesRegex(MemoryError, message):
                    EditorReader().read()


class BrowserTests(unittest.TestCase):
    def test_returns_address_and_highlighted_text(self):
        warning = io.StringIO()
        with redirect_stderr(warning):
            got = read_page(picked("https://example.test/reefs", " First line.\nSecond line.\n"))
        self.assertEqual(got, ("https://example.test/reefs", "First line.\nSecond line."))
        self.assertIn("only your highlighted text", warning.getvalue())

    def test_footnote_marks_are_removed_only_on_wikipedia(self):
        got = read_page(picked("https://en.wikipedia.org/wiki/M", "The monsoon is tracked,[3] and studied.[4][note 1] It rains [citation needed] in June [a]."))
        self.assertEqual(got[1], "The monsoon is tracked, and studied. It rains  in June .")
        code = "print(arr[1]) then choose [a] or [b] for the next value."
        self.assertEqual(read_page(picked("https://example.test/code", code))[1], code)

    def test_a_whole_page_keeps_article_paragraphs_and_drops_junk(self):
        first = "Coral reefs cover less than one percent of the ocean floor."
        second = "Warming water can make corals expel their algae, which is called bleaching."
        junk = [
            {"text": "Skip navigation"},
            {"text": "858k subscribers"},
            {"text": "7"},
            {"text": "Read the story about the reef and then other stories here.", "linked": 55},
            {"text": "Sign up to our newsletter today and never miss a thing from us", "main": True},
            {"text": "A reply that sits outside the article should not be saved at all."},
        ]
        article = [{"text": first, "main": True}, {"text": second, "main": True}, {"text": first, "main": True}]
        got = read_page(page("https://example.test/reefs", *junk, *article))
        self.assertEqual(got[1], first + "\n" + second)
        # Without a marked article, every real paragraph counts.
        got = read_page(page("https://example.test/reefs", {"text": first}, {"text": "Menu"}))
        self.assertEqual(got[1], first)

    def test_a_long_page_keeps_whole_paragraphs_up_to_the_limit_and_says_so(self):
        blocks = [{"text": f"Paragraph {n} " + "says a few words about the reef. " * 20} for n in range(20)]
        warning = io.StringIO()
        with redirect_stderr(warning):
            _, text = read_page(page("https://example.test/long", *blocks))
        self.assertLessEqual(len(text), 6000)
        self.assertIn("20 passages", warning.getvalue())
        self.assertIn("Long page: saving the first", warning.getvalue())
        self.assertTrue(text.endswith("reef."))

    def test_hindi_sentences_count_and_a_giant_paragraph_says_so(self):
        hindi = "प्रवाल भित्तियाँ समुद्र के तल का एक प्रतिशत से भी कम भाग ढकती हैं।"
        self.assertEqual(read_page(page("https://example.test/h", {"text": hindi}))[1], hindi)
        with self.assertRaisesRegex(MemoryError, "first paragraph is longer"):
            read_page(page("https://example.test/big", {"text": "The reef is large. " * 400}))

    def test_a_page_without_paragraphs_keeps_its_real_lines_once(self):
        description = "Tickets for the show are on sale now.\nThanks to everyone who came on the show this week\nmore\n858k subscribers"
        other = [
            {"text": description, "linked": 0},
            {"text": "Thanks to everyone who came on the show this week", "linked": 0},
            {"text": "Watch the other very long video from this same channel today", "linked": 58},
            {"text": "1,631 Comments", "linked": 0},
        ]
        run = brave("https://example.test/v\n" + json.dumps({"blocks": [], "other": other}))
        warning = io.StringIO()
        with redirect_stderr(warning):
            got = read_page(run)[1]
        self.assertEqual(got, "Tickets for the show are on sale now.\nThanks to everyone who came on the show this week")
        self.assertIn("whole page", warning.getvalue())

    def test_a_google_sheet_becomes_one_line_per_row(self):
        rows = '"S.No","Name","1st Dec","2nd Dec","Ranking"\n"1","Adarsh","5.32","","-"\n"6","Goutham","","","-"\n"","","","",""\n'
        address = "https://docs.google.com/spreadsheets/d/abc/edit?gid=0"
        warning = io.StringIO()
        with redirect_stderr(warning):
            got = read_page(brave(address + "\n" + json.dumps({"sheet": rows})))[1]
        self.assertEqual(got, "S.No: 1, Name: Adarsh, 1st Dec: 5.32.\nS.No: 6, Name: Goutham.")
        self.assertIn("2 rows", warning.getvalue())
        for bad in ("", "<html>Sign in</html>"):
            with self.assertRaisesRegex(MemoryError, "could not be read"):
                read_page(brave(address + "\n" + json.dumps({"sheet": bad})))

    def test_feed_counters_and_help_lines_are_junk_and_google_docs_is_explained(self):
        other = [{"text": line, "linked": 0} for line in (
            "To enable screen reader support, press Ctrl+Option+Z To learn about keyboard shortcuts",
            "3 hours ago · Sports · 1,388 posts and more",
            "Liverpool striker suffers a setback in rehabilitation from a ruptured tendon",
        )]
        run = brave("https://example.test/feed\n" + json.dumps({"blocks": [], "other": other}))
        with redirect_stderr(io.StringIO()):
            self.assertEqual(read_page(run)[1], other[2]["text"])
        with self.assertRaisesRegex(MemoryError, "Google Docs"):
            read_page(page("https://docs.google.com/document/d/abc/edit", {"text": "x"}))

    def test_refusals_are_plain(self):
        cases = [
            (brave(code=1, stderr="execution error: NB_PRIVATE (-2700)"), "private"),
            (brave(code=1, stderr="Executing JavaScript through AppleScript is turned off."), "Allow JavaScript"),
            (brave(code=1, stderr="Not authorized to send Apple events (-1743)"), "Automation"),
            (brave(code=1, stderr="something else"), "Could not read"),
            (picked("brave://settings", "text"), "Only web pages"),
            (brave("https://example.test/\nnot json"), "unreadable page"),
            (page("https://example.test/", {"text": "Menu"}), "No readable text"),
            (picked("https://example.test/", ""), "Nothing was read"),
            (picked("https://example.test/", "word " * 1300), "Highlight a shorter"),
            (picked("https://example.test/", "password: hunter2"), "credential"),
        ]
        for run, message in cases:
            with self.assertRaisesRegex(MemoryError, message):
                read_page(run)


class SaveTests(unittest.TestCase):
    def save(self, flag, text):
        """Run the command the shortcuts run, keeping every sentence, with a stand-in model."""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            db = root / "memory.sqlite3"
            out = io.StringIO()
            with (
                patch.dict(os.environ, {"NEUROBRAIN_KEEP_ALL": "1"}),
                patch("neurobrain.extract.generate_window", return_value={"notes": []}),
                redirect_stdout(out),
                redirect_stderr(io.StringIO()),
            ):
                code = main([flag, "--save-extracted", "--db", str(db), "--notes-root", str(root)])
            with MemoryStore(db, root) as store:
                return code, store.search(text), json.loads(out.getvalue())

    def test_vscode_window_is_written_up_by_the_reader_then_saved(self):
        written = "The function fib iterative prints the first seven Fibonacci numbers.\nIts output is 0 1 1 2 3 5 8."
        with (
            patch("neurobrain.screen.subprocess.run", return_value=probe()) as run,
            patch("neurobrain.understand.write_notes", return_value=written) as write,
        ):
            code, found, printed = self.save("--vscode", "Fibonacci")
        self.assertEqual((code, run.call_count), (0, 1))  # one read, no second screen check
        self.assertEqual(write.call_args.args[0], "code")
        self.assertEqual(found[0]["observation"]["route"], "screen-ocr")
        self.assertEqual([n["text"] for n in printed["extraction"]["notes"]], written.splitlines())

    def test_browser_page_is_saved_with_its_address(self):
        page = ("https://example.test/reefs", "Corals expel algae in warm water. This is bleaching.")
        with patch("neurobrain.browser.read_page", return_value=page):
            code, found, printed = self.save("--browser", "bleaching")
        self.assertEqual(code, 0)
        self.assertEqual(found[0]["observation"]["source"], page[0])
        self.assertEqual(found[0]["observation"]["route"], "browser-page")
        self.assertEqual(len(printed["extraction"]["notes"]), 2)


class UnderstandTests(unittest.TestCase):
    def test_reader_notes_are_plain_unique_sentences(self):
        from neurobrain.understand import clean, write_notes

        self.assertEqual(clean("Liverpool beat Sunderland 2-1 \U0001F600 at Anfield"), "Liverpool beat Sunderland 2 1 at Anfield.")
        self.assertEqual(clean("Est\u00eav\u00e3o saves it"), "Estevao saves it.")
        self.assertEqual(clean("ok"), "")
        got = write_notes("page", "raw", request=lambda payload: {"notes": ["Barcola scored in stoppage time.", "barcola scored in stoppage time.", "x", "{}"]})
        self.assertEqual(got, "Barcola scored in stoppage time.")
        for bad in ({"notes": []}, {"notes": "no"}, []):
            with self.assertRaises(MemoryError):
                write_notes("code", "raw", request=lambda payload, bad=bad: bad)

    def test_whole_page_and_window_text_keep_everything_once(self):
        from neurobrain.browser import whole_page
        from neurobrain.screen import window_text

        found = {"blocks": [{"text": "Liverpool 2-1 Sunderland"}], "other": [{"text": "Liverpool 2-1 Sunderland\nWirtz 9'"}]}
        self.assertEqual(whole_page(found), "Liverpool 2-1 Sunderland\nWirtz 9'")
        lines = [{"text": "1 def f(n):", "x": 0.1, "y": 0.1, "w": 0.2, "h": 0.03}, {"text": "2 print(n)", "x": 0.1, "y": 0.14, "w": 0.2, "h": 0.03}]
        self.assertEqual(window_text(lines), "def f(n):\nprint(n)")

    def test_whole_page_goes_to_the_writer_but_a_highlight_does_not(self):
        calls = []
        wrapped = lambda text, address: calls.append(text) or "Written note."
        page = lambda payload: (lambda *a, **k: CompletedProcess([], 0, "https://example.test/x\n" + json.dumps(payload), ""))
        got = read_page(page({"blocks": [{"text": "Menu"}], "other": [{"text": "Wirtz 9'"}]}), write=wrapped)
        self.assertEqual((got[1], calls), ("Written note.", ["Menu\nWirtz 9'"]))
        calls.clear()
        got = read_page(page({"selection": "Exactly this."}), write=wrapped)
        self.assertEqual((got[1], calls), ("Exactly this.", []))

    def test_neurobrains_own_tab_is_never_read_and_the_user_gets_time_to_switch(self):
        own = CompletedProcess([], 0, "http://127.0.0.1:8765/\n{}", "")
        real = CompletedProcess([], 0, 'https://example.test/x\n{"selection": "Exactly this."}', "")
        answers, waited = iter([own, own, real]), []
        self.assertEqual(read_page(lambda *a, **k: next(answers), sleep=waited.append)[1], "Exactly this.")
        self.assertEqual(len(waited), 2)
        with self.assertRaisesRegex(MemoryError, "NeuroBrain itself"):
            read_page(lambda *a, **k: own, sleep=lambda n: None)


if __name__ == "__main__":
    unittest.main()