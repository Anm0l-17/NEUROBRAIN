import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from neurobrain.core import MemoryError, MemoryStore
from neurobrain.extract import answer, explain, extract_notes


class ExtractionTests(unittest.TestCase):
    def test_empty_current_snapshot_hides_old_evidence_without_erasing_history(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with MemoryStore(root / "memory.sqlite3", root) as store:
                text = "The meeting is on Friday."
                old = store.import_observation(
                    text,
                    extract_notes(
                        text,
                        "fixture",
                        "page-api",
                        lambda _: {"notes": [{"kind": "fact", "quote": text}]},
                    ),
                )
                text = "Okay, thanks."
                new = store.import_observation(
                    text,
                    extract_notes(text, "fixture", "page-api", lambda _: {"notes": []}),
                )
                self.assertEqual(new["chunks"], 0)
                self.assertEqual(new["version"], 2)
                self.assertFalse(store.search("Friday"))
                self.assertEqual(len(store.inspect(old["source_id"])["chunks"]), 1)

    def test_changed_extraction_versions_unchanged_source_text(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            text = "The meeting is on Friday. The demo is on Saturday."
            with MemoryStore(root / "memory.sqlite3", root) as store:

                def extraction(quote):
                    return extract_notes(
                        text,
                        "fixture",
                        "page-api",
                        lambda _: {"notes": [{"kind": "fact", "quote": quote}]},
                    )

                first = extraction("The meeting is on Friday.")
                store.import_observation(text, first)
                second = extraction("The demo is on Saturday.")
                saved = store.import_observation(text, second)
                self.assertEqual(saved["version"], 2)
                listed = next(
                    r for r in store.sources() if r["id"] == saved["source_id"]
                )
                self.assertEqual(
                    listed["observation"], {"source": "fixture", "route": "page-api"}
                )
                self.assertNotIn("metadata", listed)
                self.assertFalse(store.search("Friday"))
                self.assertTrue(store.search("Saturday"))
                self.assertEqual(
                    store.search("Saturday")[0]["observation"], listed["observation"]
                )
                self.assertTrue(store.import_observation(text, second)["duplicate"])
                preview = store.preview_forget(saved["source_id"])
                receipt = store.forget(saved["source_id"], preview["preview_token"])
                self.assertEqual(receipt["removed_versions"], 2)

    def test_answer_constrains_citations_and_rechecks_concurrent_forgetting(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            note = root / "note.md"
            note.write_text("The fictional meeting is on Saturday.")
            with MemoryStore(root / "memory.sqlite3", root) as store:
                source = store.import_note(note)
                citation = store.search("Saturday")[0]["citation"]

                def requester(payload):
                    self.assertEqual(
                        payload["format"]["properties"]["citations"]["items"]["enum"],
                        [citation],
                    )
                    preview = store.preview_forget(source["source_id"])
                    store.forget(source["source_id"], preview["preview_token"])
                    return {"citations": [citation]}

                self.assertEqual(
                    answer(store, "Saturday", requester),
                    {"status": "no_evidence", "answers": []},
                )

    def test_answer_selector_model_comes_from_environment(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            note = root / "note.md"
            note.write_text("The fictional meeting is on Saturday.")
            with MemoryStore(root / "memory.sqlite3", root) as store:
                store.import_note(note)
                seen = []

                def requester(payload):
                    seen.append(payload["model"])
                    return {"citations": []}

                with patch.dict(os.environ, {"NEUROBRAIN_SELECTOR_MODEL": "neurobrain-selector-v2"}):
                    answer(store, "Saturday", requester)
                with patch.dict(os.environ, {"NEUROBRAIN_SELECTOR_MODEL": ""}):
                    answer(store, "Saturday", requester)
                self.assertEqual(seen, ["neurobrain-selector-v2", "qwen3.5:4b"])

    def test_forget_removes_plain_and_extracted_copies_of_same_note(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            note = root / "plan.md"
            text = "The fictional launch moved to Thursday."
            note.write_text(text)
            with MemoryStore(root / "memory.sqlite3", root) as store:
                plain = store.import_note(note)
                extraction = extract_notes(
                    text,
                    str(note),
                    "selected-file",
                    lambda _: {"notes": [{"kind": "decision", "quote": text}]},
                )
                store.import_observation(text, extraction)
                found = store.search("Thursday")
                self.assertEqual(len(found), 1)
                self.assertEqual(len(found[0]["linked"]), 1)
                preview = store.preview_forget(plain["source_id"])
                receipt = store.forget(plain["source_id"], preview["preview_token"])
                self.assertEqual(receipt["removed_versions"], 2)
                self.assertFalse(store.search("Thursday"))
                with self.assertRaises(MemoryError):
                    store.import_note(note)
                with self.assertRaises(MemoryError):
                    store.import_observation(text, extraction)

    def test_forget_keeps_linked_copy_versions_with_different_content(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            note = root / "plan.md"
            text = "The fictional launch moved to Thursday."
            note.write_text(text)
            with MemoryStore(root / "memory.sqlite3", root) as store:
                plain = store.import_note(note)

                def extraction(body):
                    return extract_notes(
                        body,
                        "screen-window",
                        "screen-ocr",
                        lambda _: {"notes": [{"kind": "fact", "quote": body}]},
                    )

                store.import_observation(text, extraction(text))
                later = "The fictional budget review is on Monday."
                store.import_observation(later, extraction(later))
                preview = store.preview_forget(plain["source_id"])
                receipt = store.forget(plain["source_id"], preview["preview_token"])
                self.assertEqual(receipt["removed_versions"], 2)
                self.assertFalse(store.search("Thursday"))
                self.assertTrue(store.search("Monday"))

    def test_forgetting_a_capture_also_takes_a_plain_copy_of_a_sibling_capture(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            note = root / "plan.md"
            b_text = "The amber rehearsal room is Cedar 417."
            note.write_text(b_text)

            def capture(body):
                return extract_notes(
                    body,
                    "window",
                    "screen-ocr",
                    lambda _: {"notes": [{"kind": "fact", "quote": body}]},
                )

            with MemoryStore(root / "memory.sqlite3", root) as store:
                a_text = "The violet demonstration is on 23 November."
                a = store.import_observation(a_text, capture(a_text))
                store.import_observation(b_text, capture(b_text))
                store.import_note(note)
                preview = store.preview_forget(a["source_id"])
                self.assertEqual(preview["versions"], 3)
                store.forget(a["source_id"], preview["preview_token"])
                self.assertFalse(store.search("Cedar"))

    def test_forget_keeps_note_sharing_only_one_short_quote(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()

            def save(store, name, quotes):
                body = "\n".join(quotes) + "\n"
                extraction = extract_notes(
                    body,
                    name,
                    "selected-file",
                    lambda _: {"notes": [{"kind": "fact", "quote": q} for q in quotes]},
                )
                return store.import_observation(body, extraction)

            with MemoryStore(root / "memory.sqlite3", root) as store:
                trip = save(store, "trip", ["Trip to Pune.", "Approved."])
                save(store, "budget", ["Budget for Q4 is 2 lakh.", "Approved."])
                preview = store.preview_forget(trip["source_id"])
                self.assertEqual(preview["versions"], 1)
                store.forget(trip["source_id"], preview["preview_token"])
                self.assertTrue(store.search("lakh"))

    def test_model_sees_non_ascii_text_unescaped(self):
        # Sent as "Caf\\u00e9", the real model quoted it back as "Cafè" and the note was dropped.
        text = "The caf\u00e9 owner, Rosa, gives members 10% off drinks."
        seen = []

        def request(payload):
            seen.append(payload["messages"][1]["content"])
            return {"notes": [{"kind": "fact", "quote": text}]}

        with patch("neurobrain.extract.structured_request", request):
            out = extract_notes(text, "page", "page-api")
        self.assertIn(text, seen[0])
        self.assertEqual([n["text"] for n in out["notes"]], [text])

    def test_skipped_sentences_get_one_more_call_with_only_those_sentences(self):
        text = "Mira likes tea. Rosa gives 10% off drinks. Parking is free."
        replies = [
            ["Mira likes tea."],
            ["Rosa gives 10% off drinks.", "Rosa invented this quote."],
        ]
        seen = []

        def request(payload):
            seen.append(json.loads(payload["messages"][1]["content"])["observation"])
            return {"notes": [{"kind": "fact", "quote": q} for q in replies[len(seen) - 1]]}

        with patch("neurobrain.extract.structured_request", request):
            out = extract_notes(text, "page", "page-api")
        self.assertEqual(
            seen, [text, "Rosa gives 10% off drinks.\nParking is free."]
        )
        # The reworded retry quote fails the exact match like any other.
        self.assertEqual(
            [n["text"] for n in out["notes"]],
            ["Mira likes tea.", "Rosa gives 10% off drinks."],
        )

    def test_no_second_call_when_every_sentence_is_quoted(self):
        text = "Mira likes tea. Parking is free."
        request = Mock(return_value={"notes": [{"kind": "fact", "quote": text}]})
        with patch("neurobrain.extract.structured_request", request):
            extract_notes(text, "page", "page-api")
        request.assert_called_once()

    def test_failed_second_call_fails_the_whole_extraction(self):
        # Saving only the first call's notes would hide a fuller earlier version.
        request = Mock(
            side_effect=[{"notes": []}, MemoryError("Local extraction failed")]
        )
        with (
            patch("neurobrain.extract.structured_request", request),
            self.assertRaises(MemoryError),
        ):
            extract_notes("Mira likes tea. Parking is free.", "page", "page-api")
        self.assertEqual(request.call_count, 2)

    def test_whole_passage_mode_survives_a_window_the_model_cannot_answer(self):
        text = "Mira likes tea. Parking is free."
        with (
            patch("neurobrain.extract.structured_request", Mock(side_effect=MemoryError("Local extraction failed"))),
            patch.dict("os.environ", {"NEUROBRAIN_KEEP_ALL": "1"}),
        ):
            saved = extract_notes(text, "page", "page-api")
        self.assertEqual([n["text"] for n in saved["notes"]], ["Mira likes tea.", "Parking is free."])
        with (
            patch("neurobrain.extract.structured_request", Mock(side_effect=MemoryError("Local extraction failed"))),
            self.assertRaises(MemoryError),
        ):
            extract_notes(text, "page", "page-api")

    def test_second_call_never_pushes_a_window_past_twelve_notes(self):
        text = "Mira likes tea. Parking is free."
        first = [{"kind": "fact", "quote": "Mira likes tea."}] * 11
        extra = [{"kind": "fact", "quote": "Parking is free."}] * 5
        request = Mock(side_effect=[{"notes": list(first)}, {"notes": extra}])
        with patch("neurobrain.extract.structured_request", request):
            out = extract_notes(text, "page", "page-api")
        self.assertEqual(len(out["notes"]), 2)
        request = Mock(return_value={"notes": first + first[:1]})
        with patch("neurobrain.extract.structured_request", request):
            extract_notes(text, "page", "page-api")
        request.assert_called_once()

    def test_unresolved_reference_quotes_are_dropped_not_stored(self):
        text = "Move that to there after the thing is finished.\nMira booked it for Friday."
        out = extract_notes(
            text,
            "f07",
            "selected-file",
            lambda _: {
                "notes": [
                    {
                        "kind": "decision",
                        "quote": "Move that to there after the thing is finished.",
                    },
                    {"kind": "fact", "quote": "Mira booked it for Friday."},
                ]
            },
        )
        self.assertEqual(
            [n["text"] for n in out["notes"]], ["Mira booked it for Friday."]
        )

    def test_lone_short_notes_do_not_link_distinct_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()

            def save(store, name, body):
                extraction = extract_notes(
                    body,
                    name,
                    "selected-file",
                    lambda _: {"notes": [{"kind": "fact", "quote": body}]},
                )
                return store.import_observation(body, extraction)

            with MemoryStore(root / "memory.sqlite3", root) as store:
                one = save(store, "trip", "Approved.")
                save(store, "budget", "Approved.!")
                self.assertEqual(store.preview_forget(one["source_id"])["versions"], 1)

    def test_forgotten_term_is_absent_from_database_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            db = root / "memory.sqlite3"
            for name, text in (
                ("keep.md", "Mira likes tea."),
                ("gone.md", "Zqxmarkerwvu is fictional."),
            ):
                (root / name).write_text(text)
            with MemoryStore(db, root) as store:
                store.import_note(root / "keep.md")
                gone = store.import_note(root / "gone.md")["source_id"]
                preview = store.preview_forget(gone)
                store.forget(gone, preview["preview_token"])
            raw = db.read_bytes().lower()
            self.assertNotIn(b"zqxmarkerwvu", raw)
            self.assertIn(b"mira", raw)

    def test_forgetting_current_text_does_not_bring_back_an_outdated_version(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            v1 = "The violet demonstration is on 23 November 2026."
            v2 = "The violet demonstration is on 24 November 2026."

            def page(text):
                return extract_notes(
                    text,
                    "demo-page",
                    "page-api",
                    lambda _: {"notes": [{"kind": "milestone", "quote": text}]},
                )

            copy = root / "copy.md"
            copy.write_text(v2)
            with MemoryStore(root / "memory.sqlite3", root) as store:
                store.import_observation(v1, page(v1))
                store.import_observation(v2, page(v2))
                plain = store.import_note(copy)
                self.assertIn(
                    "24 November", store.search("violet demonstration")[0]["text"]
                )
                preview = store.preview_forget(plain["source_id"])
                store.forget(plain["source_id"], preview["preview_token"])
                self.assertEqual(store.search("violet demonstration"), [])
                # The old text is not tombstoned: importing it again makes a new current version.
                again = store.import_observation(v1, page(v1))
                self.assertFalse(again["duplicate"])
                self.assertIn(
                    "23 November", store.search("violet demonstration")[0]["text"]
                )

    def test_screen_captures_are_separate_sources_and_forget_together(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()

            def capture(body):
                return extract_notes(
                    body,
                    "window",
                    "screen-ocr",
                    lambda _: {"notes": [{"kind": "fact", "quote": body}]},
                )

            first = "The amber rehearsal room is Cedar 417."
            second = "The violet demonstration is on 23 November."
            with MemoryStore(root / "memory.sqlite3", root) as store:
                a = store.import_observation(first, capture(first))
                b = store.import_observation(second, capture(second))
                self.assertNotEqual(a["source_id"], b["source_id"])
                self.assertTrue(
                    store.import_observation(first, capture(first))["duplicate"]
                )
                self.assertTrue(store.search("Cedar"))
                self.assertTrue(store.search("violet"))
                preview = store.preview_forget(a["source_id"])
                self.assertEqual(preview["versions"], 2)
                store.forget(a["source_id"], preview["preview_token"])
                self.assertFalse(store.search("Cedar"))
                self.assertFalse(store.search("violet"))

    def test_unsaved_screen_fact_then_saved_file_is_one_logical_note(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            ocr = "The amber rehearsal room is Cedar 417."
            saved = root / "rehearsal.md"
            saved.write_text(ocr + "\n")  # file bytes differ from OCR text
            with MemoryStore(root / "memory.sqlite3", root) as store:
                screen = extract_notes(
                    ocr,
                    "window",
                    "screen-ocr",
                    lambda _: {"notes": [{"kind": "fact", "quote": ocr}]},
                )
                a = store.import_observation(ocr, screen)
                body = saved.read_text()
                file = extract_notes(
                    body,
                    str(saved),
                    "selected-file",
                    lambda _: {"notes": [{"kind": "fact", "quote": ocr}]},
                )
                b = store.import_observation(body, file)
                self.assertNotEqual(a["source_id"], b["source_id"])
                found = store.search("Cedar")
                self.assertEqual(len(found), 1)
                self.assertEqual(len(found[0]["linked"]), 1)
                active = [s for s in store.sources() if s["active"]]
                self.assertEqual(len(active), 1)
                self.assertEqual(len(active[0]["linked"]), 1)
                preview = store.preview_forget(b["source_id"])
                self.assertEqual(preview["versions"], 2)
                store.forget(b["source_id"], preview["preview_token"])
                self.assertFalse(store.search("Cedar"))
                self.assertFalse(store.sources())

    def test_storage_updates_restart_forgetting_and_citations(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            db = root / "memory.sqlite3"

            def observation(text):
                return extract_notes(
                    text,
                    "demo-page",
                    "page-api",
                    lambda _: {"notes": [{"kind": "fact", "quote": text}]},
                )

            with MemoryStore(db, root) as store:
                text = "The meeting is on Friday."
                extraction = observation(text)
                first = store.import_observation(text, extraction)
                self.assertTrue(store.import_observation(text, extraction)["duplicate"])
                updated = "The meeting is on Saturday."
                second = store.import_observation(updated, observation(updated))
                self.assertEqual(second["version"], 2)
                self.assertFalse(store.search("Friday"))
            with MemoryStore(db, root) as store:
                citation = store.search("Saturday")[0]["citation"]
                result = answer(store, "Saturday", lambda _: {"citations": [citation]})
                self.assertEqual(result["answers"][0]["text"], updated)
                with self.assertRaises(MemoryError):
                    answer(store, "Saturday", lambda _: {"citations": ["invented"]})
                self.assertIsNotNone(store.inspect(second["source_id"])["observation"])
                preview = store.preview_forget(first["source_id"])
                store.forget(first["source_id"], preview["preview_token"])
                self.assertEqual(
                    store.db.execute(
                        "SELECT count(*) FROM observation_metadata"
                    ).fetchone()[0],
                    0,
                )
            with MemoryStore(db, root) as store:
                self.assertFalse(store.search("Saturday"))
                with self.assertRaises(MemoryError):
                    store.import_observation(text, extraction)

    def test_evidence_offsets_and_duplicate_suppression(self):
        quote = "The demo is on Friday."
        note = dict(kind="milestone", quote=quote)
        result = extract_notes(
            "Title\n" + quote, "fixture", "screen", lambda _: {"notes": [note, note]}
        )
        self.assertEqual(len(result["notes"]), 1)
        self.assertEqual(result["notes"][0]["char_start"], 6)
        self.assertEqual(result["notes"][0]["line_start"], 2)

    def test_privacy_precedes_inference(self):
        generator = Mock()
        with self.assertRaises(MemoryError):
            extract_notes("neurobrain: do-not-store", "fixture", "screen", generator)
        generator.assert_not_called()

    def test_invented_evidence_and_malformed_response_rejected(self):
        for result in (
            {},
            {"notes": None},
            {"notes": [{"kind": "fact", "quote": "invented"}]},
        ):
            with self.subTest(result=result), self.assertRaises(MemoryError):
                extract_notes("actual", "fixture", "screen", lambda _, r=result: r)

    def test_one_unverifiable_quote_does_not_discard_the_page(self):
        text = "Dues are $5. Later the group announced a move to Thursday. Members asked to read chapter 10."
        notes = [
            {"kind": "fact", "quote": "Dues are $5."},
            # Case-only change: stored as the source's own span.
            {"kind": "fact", "quote": "The group announced a move to Thursday."},
            # Reworded: not in the source, dropped.
            {"kind": "fact", "quote": "Members are asked to read chapter 10."},
        ]
        result = extract_notes(text, "page", "page-api", lambda _: {"notes": notes})
        self.assertEqual(
            [n["text"] for n in result["notes"]],
            ["Dues are $5.", "the group announced a move to Thursday."],
        )
        span = result["notes"][1]
        self.assertEqual(text[span["char_start"] : span["char_end"]], span["text"])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            with MemoryStore(root / "m.sqlite3", root) as store:
                store.import_observation(text, result)
                self.assertEqual(len(store.search("Thursday")), 1)
                forged = dict(result, notes=result["notes"] + [dict(span, text="Invented.")])
                with self.assertRaises(MemoryError):
                    store.import_observation(text, forged)

    def test_long_observation_is_extracted_window_by_window(self):
        from neurobrain import extract

        text = " ".join(f"Fact {i} is that item {i} costs {i} dollars." for i in range(60))
        seen = []

        def fake(part):
            seen.append(part)
            return {"notes": [{"kind": "fact", "quote": part.split(". ")[-1]}]}

        with (
            patch.object(extract, "generate_window", fake),
            # Window splitting only; the second pass has its own tests.
            patch.object(extract, "uncovered", lambda *_: []),
        ):
            notes = extract.generate(text)["notes"]
        self.assertGreater(len(seen), 1)
        self.assertTrue(all(len(p) <= extract.WINDOW + 60 for p in seen))
        self.assertEqual("".join(seen).replace(" ", ""), text.replace(" ", ""))
        self.assertIn("Fact 59 is that item 59 costs 59 dollars.", [n["quote"] for n in notes])
        with patch.object(extract, "generate_window", fake):
            self.assertEqual(len(extract.windows("Short note.")), 1)

    def test_note_cap_follows_window_count(self):
        from neurobrain import extract

        text = ("x" * 590 + ". Tiny sentence. ") * 9
        quote = {"kind": "fact", "quote": "Tiny sentence."}
        count = 12 * len(extract.windows(text))
        self.assertGreater(count, 120)
        result = extract_notes(text, "page", "page-api", lambda _: {"notes": [quote] * count})
        self.assertEqual(len(result["notes"]), 1)
        with self.assertRaises(MemoryError):
            extract_notes(text, "page", "page-api", lambda _: {"notes": [quote] * (count + 1)})


class QuoteMatchingTests(unittest.TestCase):
    """The model swaps quote marks and dashes, or stops a quote before a source quote mark."""

    def test_single_quotes_for_double_are_stored_as_the_source_span(self):
        text = 'The grove is called "Wood Wide Web." It is old.'
        quote = "The grove is called 'Wood Wide Web.'"
        result = extract_notes(text, "fixture", "page-api", lambda _: {"notes": [{"kind": "fact", "quote": quote}]})
        self.assertEqual(result["notes"][0]["text"], 'The grove is called "Wood Wide Web."')

    def test_quote_cut_before_source_quote_mark_runs_to_sentence_end(self):
        text = 'Often nicknamed the "Wood Wide Web." Next sentence.'
        quote = "Often nicknamed the "
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with MemoryStore(root / "memory.sqlite3", root) as store:
                extraction = extract_notes(text, "fixture", "page-api", lambda _: {"notes": [{"kind": "fact", "quote": quote}]})
                self.assertEqual(extraction["notes"][0]["text"], 'Often nicknamed the "Wood Wide Web."')
                store.import_observation(text, extraction)

    def test_extension_skips_abbreviation_inside_quotes_and_stops_at_line_end(self):
        text = 'He was called "Mr. Smith" forever.\nNext line here.'
        extraction = extract_notes(text, "fixture", "page-api", lambda _: {"notes": [{"kind": "fact", "quote": 'He was called '}]})
        self.assertEqual(extraction["notes"][0]["text"], 'He was called "Mr. Smith" forever.')
        text = 'Nicknamed the "Wood Wide Web"\nSecond line no stop\nfar away end.'
        extraction = extract_notes(text, "fixture", "page-api", lambda _: {"notes": [{"kind": "fact", "quote": "Nicknamed the "}]})
        self.assertNotIn("\n", extraction["notes"][0]["text"])

    def test_single_quoted_abbreviation_and_whole_sentence_are_not_overgrown(self):
        text = "He was called 'Mr. Smith' forever. End."
        extraction = extract_notes(text, "fixture", "page-api", lambda _: {"notes": [{"kind": "fact", "quote": "He was called "}]})
        self.assertEqual(extraction["notes"][0]["text"], "He was called 'Mr. Smith' forever.")
        text = 'It rained. "Hello," she said. End.'
        extraction = extract_notes(text, "fixture", "page-api", lambda _: {"notes": [{"kind": "fact", "quote": "It rained. "}]})
        self.assertEqual(extraction["notes"][0]["text"], "It rained. ")

    def test_contraction_apostrophe_does_not_block_extension(self):
        text = 'It\'s often nicknamed the "Wood Wide Web." Next.'
        extraction = extract_notes(text, "fixture", "page-api", lambda _: {"notes": [{"kind": "fact", "quote": "It's often nicknamed the "}]})
        self.assertEqual(extraction["notes"][0]["text"], 'It\'s often nicknamed the "Wood Wide Web."')


class KeepAllTests(unittest.TestCase):
    """NEUROBRAIN_KEEP_ALL=1: every sentence of a passage is saved, whatever the model picks."""

    TEXT = (
        "Dr. Lee tends a garden, e.g. figs and beans.\n"
        "I used to think this was boring. That makes it faster but unreliable.\n"
        + "\n".join(f"Bed {n} holds herbs." for n in range(14))
    )

    def test_every_sentence_is_saved_and_the_model_only_labels(self):
        from neurobrain import extract

        picked = {"notes": [{"kind": "preference", "quote": "I used to think this was boring."}]}
        with patch.dict(os.environ, {"NEUROBRAIN_KEEP_ALL": "1"}), patch.object(
            extract, "generate_window", return_value=picked
        ), tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            extraction = extract_notes(self.TEXT, "page", "page-api", extract.generate)
            with MemoryStore(root / "memory.sqlite3", root) as store:
                saved = store.import_observation(self.TEXT, extraction)
        texts = [n["text"] for n in extraction["notes"]]
        self.assertEqual(
            texts[:3],
            [
                "Dr. Lee tends a garden, e.g. figs and beans.",
                "I used to think this was boring.",
                "That makes it faster but unreliable.",
            ],
        )
        self.assertEqual(len(texts), 17)
        self.assertEqual(saved["chunks"], 17)
        self.assertEqual(
            [n["kind"] for n in extraction["notes"][:3]], ["fact", "preference", "fact"]
        )

    def test_repeats_and_earlier_words_keep_their_own_place(self):
        from neurobrain import extract

        text = (
            "I love New York. New York.\nTrees grow tall.\nTrees\n"
            "I like tea. No. 7 won. I like tea.\n1. See Fig. 3 now."
        )
        with patch.dict(os.environ, {"NEUROBRAIN_KEEP_ALL": "1"}), patch.object(
            extract, "generate_window", return_value={"notes": []}
        ), tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            extraction = extract_notes(text, "page", "page-api", extract.generate)
            with MemoryStore(root / "memory.sqlite3", root) as store:
                store.import_observation(text, extraction)
        notes = extraction["notes"]
        self.assertEqual([n["text"] for n in notes], extract.sentences(text))
        self.assertIn("No. 7 won.", [n["text"] for n in notes])
        self.assertIn("1. See Fig. 3 now.", [n["text"] for n in notes])
        starts = [n["char_start"] for n in notes]
        self.assertEqual(starts, sorted(set(starts)))
        self.assertEqual([n["line_start"] for n in notes], [1, 1, 2, 3, 4, 4, 4, 5])

    def test_default_mode_stays_selective(self):
        from neurobrain import extract

        with patch.dict(os.environ, {}, clear=True), patch.object(
            extract, "generate_window", return_value={"notes": []}
        ):
            self.assertEqual(extract.generate(self.TEXT)["notes"], [])


class BroadQuestionTests(unittest.TestCase):
    """NEUROBRAIN_BROAD_RETRY=1: a refused "What is X?" is asked again as "Tell me about X"."""

    def ask(self, question, enabled=True, retry_reply=None):
        asked = []

        def requester(payload):
            body = json.loads(payload["messages"][1]["content"])
            asked.append(body["question"])
            ids = [e["citation"] for e in body["evidence"]]
            if not body["question"].startswith("Tell me about"):
                return {"citations": []}
            if isinstance(retry_reply, Exception):
                raise retry_reply
            return {"citations": ids[:1]} if retry_reply is None else retry_reply

        text = "Coral reefs shelter many species. Tannins make leaves bitter."
        env = {"NEUROBRAIN_BROAD_RETRY": "1"} if enabled else {}
        with patch.dict(os.environ, env, clear=True), tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with MemoryStore(root / "memory.sqlite3", root) as store:
                notes = [{"kind": "fact", "quote": s} for s in text.split(". ")]
                store.import_observation(
                    text, extract_notes(text, "page", "page-api", lambda _: {"notes": notes})
                )
                return answer(store, question, requester), asked

    def test_a_refused_definition_question_is_retried_once(self):
        for question in ("what are coral reefs", "What is a coral reef?", "What is a coral reef."):
            result, asked = self.ask(question)
            self.assertEqual(result["status"], "supported_excerpts")
            self.assertEqual(len(asked), 2)
            self.assertTrue(asked[1].startswith("Tell me about coral reef"))

    def test_other_questions_and_unknown_topics_stay_refused(self):
        for question in (
            "What are tannins for?",
            "What is a black hole?",
            "What is a coral submarine?",
            "Who invented coral reefs?",
        ):
            result, asked = self.ask(question)
            # No retry; a question with no matching note never reaches the selector at all.
            self.assertEqual(result["status"], "no_evidence", question)
            self.assertLessEqual(len(asked), 1, question)

    def test_a_failed_retry_keeps_no_evidence(self):
        for reply in (MemoryError("timeout"), {}, {"citations": ["made-up"]}):
            result, asked = self.ask("What is a coral reef?", retry_reply=reply)
            self.assertEqual((result["status"], len(asked)), ("no_evidence", 2), reply)

    def test_off_by_default(self):
        result, asked = self.ask("What is a coral reef?", enabled=False)
        self.assertEqual((result["status"], len(asked)), ("no_evidence", 1))


class ExplainTests(unittest.TestCase):
    """neurobrain-explain: the local model writes, but only over notes that still exist."""

    def run_explain(self, reply, forget=False, pick=0):
        text = "Corals expel algae in warm water. A bleached coral starves."
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with MemoryStore(root / "memory.sqlite3", root) as store:
                notes = [{"kind": "fact", "quote": s} for s in text.split(". ")]
                saved = store.import_observation(
                    text, extract_notes(text, "page", "page-api", lambda _: {"notes": notes})
                )

                def requester(payload):
                    properties = payload["format"]["properties"]
                    ids = properties["citations"]["items"]["enum"]
                    if "answer" not in properties:  # the selector's turn
                        return {"citations": ids[:pick]}
                    if forget:
                        store.db.execute("DELETE FROM chunks WHERE source_id=?", (saved["source_id"],))
                        store.db.commit()
                    return reply(ids)

                return explain(store, "What happens to a warm coral?", requester)

    def test_a_cited_answer_is_returned_with_its_notes(self):
        result = self.run_explain(lambda ids: {"answer": " It starves. ", "citations": [ids[0], ids[0]]})
        self.assertEqual((result["status"], result["text"], len(result["cited"])), ("explained", "It starves.", 1))
        self.assertEqual(len(result["answers"]), 2)

    def test_odd_citation_shapes_do_not_break_the_order(self):
        from neurobrain.extract import _page_order

        rows = [{"citation": c} for c in ("s:12", "abc", "a:b", "s:3", 7)]
        self.assertEqual([r["citation"] for r in sorted(rows, key=_page_order)], ["abc", "a:b", "s:3", 7, "s:12"])

    def test_the_writer_sees_only_what_the_selector_picked(self):
        result = self.run_explain(lambda ids: {"answer": "ok", "citations": ids}, pick=1)
        self.assertEqual((len(result["answers"]), len(result["cited"])), (1, 1))

    def test_an_answer_without_a_note_is_not_shown(self):
        for reply in ({"answer": "Corals are blue.", "citations": []}, {"answer": " ", "citations": []}):
            self.assertEqual(self.run_explain(lambda _: reply)["status"], "no_evidence")

    def test_malformed_unknown_or_forgotten_evidence_raises(self):
        for reply in (lambda _: {"answer": "x", "citations": ["made-up"]}, lambda _: {"citations": []}):
            with self.assertRaises(MemoryError):
                self.run_explain(reply)
        with self.assertRaises(MemoryError):
            self.run_explain(lambda ids: {"answer": "It starves.", "citations": ids[:1]}, forget=True)
