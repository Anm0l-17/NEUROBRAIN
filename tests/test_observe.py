import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from neurobrain import observe


class ObservationTests(unittest.TestCase):
    def test_selected_saved_file_preview_excludes_content(self):
        with tempfile.TemporaryDirectory() as temp:
            # resolve(): macOS temp dirs sit behind the /var symlink, which the policy rejects.
            file = Path(temp).resolve() / "fiction.md"
            file.write_text("violet-marker\nsecond line")
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                self.assertEqual(observe.main(["--file", str(file)]), 0)
            self.assertEqual(json.loads(stdout.getvalue())["candidate_count"], 2)
            self.assertNotIn("violet-marker", stdout.getvalue())
            file.write_text("neurobrain: do-not-store\nviolet-marker")
            with (
                redirect_stdout(io.StringIO()) as stdout,
                redirect_stderr(io.StringIO()),
            ):
                self.assertEqual(observe.main(["--file", str(file)]), 1)
            self.assertFalse(stdout.getvalue())

    def test_notion_skips_textless_blocks_and_names_the_refused_one(self):
        page = "00000000-1111-2222-3333-444444444444"

        def block(kind, text=None, children=False):
            body = {} if text is None else {"rich_text": [{"plain_text": text}]}
            return {"type": kind, "has_children": children, kind: body}

        def read(*blocks):
            listing = dict(results=list(blocks), has_more=False, next_cursor=None)
            with (
                patch.object(observe, "setting", return_value="fixture"),
                patch.object(observe, "request", return_value=listing),
            ):
                return observe.notion_text(page)

        self.assertEqual(
            read(
                block("paragraph", "violet"),
                block("divider"),
                block("image"),
                block("bookmark"),
                block("callout", "amber"),
                block("code", "teal"),
                block("toggle", "coral"),
            ),
            "violet\namber\nteal\ncoral",
        )
        for refused, named in [
            (block("table", children=True), "nested content under 'table'"),
            (block("bulleted_list_item", "x", children=True), "under 'bulleted_list_item'"),
            (block("child_page", children=True), "child_page"),
            (block("equation"), "block type 'equation'"),
        ]:
            with self.assertRaisesRegex(observe.MemoryError, named):
                read(block("paragraph", "violet"), refused)
        with (
            patch.object(observe, "setting", return_value="fixture"),
            patch.object(
                observe,
                "request",
                side_effect=observe.MemoryError("Cloud request failed (HTTP 401): renew X"),
            ),
            self.assertRaisesRegex(observe.MemoryError, "Run nbsetup again"),
        ):
            observe.notion_text(page)

    def test_notion_scopes_pages_and_checks_whole_snapshot(self):
        page = "00000000-1111-2222-3333-444444444444"

        def response(text, more):
            return dict(
                results=[
                    dict(
                        type="paragraph",
                        has_children=False,
                        paragraph={"rich_text": [{"plain_text": text}]},
                    )
                ],
                has_more=more,
                next_cursor="cursor",
            )

        with (
            patch.object(observe, "setting", return_value="fixture"),
            patch.object(
                observe,
                "request",
                side_effect=[response("violet", True), response("amber", False)],
            ) as http,
        ):
            self.assertEqual(observe.notion_text(page), "violet\namber")
            self.assertTrue(
                all(
                    f"/blocks/{page}/children?" in c.args[0]
                    for c in http.call_args_list
                )
            )
            self.assertIn("start_cursor=cursor", http.call_args.args[0])
        with (
            patch.object(observe, "setting", return_value="fixture"),
            patch.object(
                observe,
                "request",
                side_effect=[
                    response("violet", True),
                    response("neurobrain: do-not-store", False),
                ],
            ),
            self.assertRaises(observe.MemoryError),
        ):
            observe.notion_text(page)
