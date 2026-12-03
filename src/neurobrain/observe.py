"""Supervised local preview of one approved page or Markdown file."""

import argparse
import json
import re
import select
import sqlite3
import sys
import time
from pathlib import Path
from urllib.parse import urlencode
from uuid import UUID

from .cloud import request, setting
from .core import MemoryError, MemoryStore, NotePolicy, digest, now


def page_id(link):
    """The page ID from a Notion link, a bare 32-character ID or a dashed UUID."""
    if link is None or not link.strip():
        raise MemoryError("Paste the Notion page link first.")
    link = link.strip()
    # A page opened as a peek from a database names the page in "p=", after the database.
    peek = re.search(r"[?&]p=([0-9a-fA-F-]{32,36})", link)
    path = (peek.group(1) if peek else re.split(r"[?#]", link)[0]).lower()
    found = re.findall(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", path
    ) or re.findall(r"(?<![0-9a-f])[0-9a-f]{32}(?![0-9a-f])", path)
    if not found:
        raise MemoryError(
            "That link has no Notion page ID. In Notion use ••• then Copy link."
        )
    return str(UUID(found[-1]))


def notion_text(page):
    url = f"https://api.notion.com/v1/blocks/{UUID(page)}/children?"
    token = setting("NEUROBRAIN_NOTION_TOKEN")
    params = {"page_size": 100}
    lines = []
    size = 0
    cursors = set()
    while True:
        try:
            result = request(
                url + urlencode(params), token, headers={"Notion-Version": "2022-06-28"}
            )
        except MemoryError as exc:
            if "HTTP 401" not in str(exc):
                raise
            # The shared message names the hosted-storage token, not this one.
            raise MemoryError("Notion refused the token (HTTP 401). Run nbsetup again.") from exc
        for block in result["results"]:
            kind = block["type"]
            # These carry no passage text; web pastes often bring them along.
            if not block["has_children"] and kind in {
                "divider",
                "image",
                "video",
                "file",
                "pdf",
                "bookmark",
                "embed",
                "table_of_contents",
                "breadcrumb",
            }:
                continue
            if block["has_children"] or kind not in {
                "paragraph",
                "heading_1",
                "heading_2",
                "heading_3",
                "to_do",
                "bulleted_list_item",
                "numbered_list_item",
                "quote",
                "callout",
                "toggle",
                "code",
            }:
                found = f"{'nested content under' if block['has_children'] else 'block type'} '{kind}'"
                raise MemoryError(
                    "Use a flat demo page containing only supported text blocks"
                    f" (found {found}: remove it, then save again)"
                )
            line = "".join(span["plain_text"] for span in block[kind]["rich_text"])
            size += len(line.encode()) + 1
            if size > NotePolicy.max_bytes:
                raise MemoryError("Page exceeds 1 MiB")
            lines.append(line)
        if not result["has_more"]:
            return NotePolicy.decode("\n".join(lines).encode())
        cursor = result["next_cursor"]
        if not cursor or cursor in cursors or len(cursors) >= 20:
            raise MemoryError("Incomplete page listing")
        cursors.add(cursor)
        params["start_cursor"] = cursor


def load_preview_scorer(path):
    import torch
    from sentence_transformers import SentenceTransformer

    from scripts.train_admission import (
        ENCODER,
        FEATURE_VERSION,
        FROZEN_SHA,
        REVISION,
        AdmissionMLP,
        build_features,
    )

    state = torch.load(path, map_location="cpu", weights_only=True)
    if (state["data_sha256"], state["feature_version"], state["encoder_revision"]) != (
        FROZEN_SHA,
        FEATURE_VERSION,
        REVISION,
    ):
        raise MemoryError("Checkpoint does not match the frozen admission experiment")
    model = AdmissionMLP().eval()
    model.load_state_dict(state["state_dict"])
    encoder = SentenceTransformer(
        ENCODER, revision=REVISION, device="cpu", local_files_only=True
    )

    def score(lines):
        if len(lines) > 128:
            raise MemoryError(
                "Select a short demo document of at most 128 nonblank lines"
            )
        rows = [dict(candidate_text=line, prior_context="") for line in lines]
        features, _, _ = build_features(rows, encoder)
        with torch.inference_mode():
            return model(torch.from_numpy(features)).sigmoid().flatten().tolist()

    return score


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--file", type=Path, help="Exact demo Markdown file edited in VS Code"
    )
    source.add_argument("--notion-page", help="Exact ID of the shared fictional page")
    source.add_argument(
        "--screen-title", help="Exact approved VS Code foreground window title"
    )
    source.add_argument(
        "--vscode",
        action="store_true",
        help="Read the editor text of the VS Code window in front after five seconds, once",
    )
    source.add_argument(
        "--browser",
        action="store_true",
        help="Save the text highlighted in the front Brave window, once",
    )
    parser.add_argument(
        "--watch", action="store_true", help="Interactive five-minute session"
    )
    parser.add_argument(
        "--checkpoint", type=Path, help="Trusted local MLP for score previews"
    )
    parser.add_argument(
        "--extract",
        action="store_true",
        help="Preview Qwen structured notes from permitted text",
    )
    saving = parser.add_mutually_exclusive_group()
    saving.add_argument(
        "--save-extracted",
        action="store_true",
        help="Save Qwen-selected quotes to the local observation database",
    )
    saving.add_argument(
        "--save-hosted",
        action="store_true",
        help="Explicitly send permitted extracted notes to signed-in Supabase storage",
    )
    parser.add_argument(
        "--db", type=Path, default=Path(".neurobrain/observations.sqlite3")
    )
    parser.add_argument("--notes-root", type=Path, default=Path("examples/notes"))
    args = parser.parse_args(argv)
    try:
        screen = None
        # "is not None": an empty --notion-page "" must not fall through to screen capture.
        if args.file is not None:
            path = args.file.expanduser().absolute()
            if path.suffix.lower() != ".md" or any(
                p.startswith(".") for p in path.parts
            ):
                raise MemoryError("Select a non-hidden demo Markdown file")
            policy = NotePolicy(path.parent)
            app, route, ref = "VS Code", "selected-file", str(path)

            def read():
                return policy.read(path)[1]
        elif args.notion_page is not None:
            ref = page_id(args.notion_page)
            app, route = "Notion", "page-api"

            def read():
                return notion_text(ref)
        elif args.vscode or args.browser:
            if args.watch:
                raise MemoryError("This source is read once; remove --watch")
            if args.vscode:
                from .screen import EditorReader
                from .understand import write_notes

                ref, captured = EditorReader().read(whole=True)
                app, route = "VS Code", "screen-ocr"
                captured = write_notes("code", captured, ref)
            else:
                from .browser import read_page

                from .understand import write_notes

                # A highlight is the user's own words and is saved as it is; a whole page is written up.
                ref, captured = read_page(write=lambda raw, address: write_notes("page", raw, address))
                app, route = "Brave", "browser-page"

            def read():
                return captured
        else:
            from .screen import ScreenReader

            screen = ScreenReader(args.screen_title)
            app, route, ref = "VS Code", "screen-ocr", args.screen_title
            read = screen.read
            print(
                "Approved window capture: switch to the selected VS Code window within five seconds after start.",
                file=sys.stderr,
            )

        scorer = load_preview_scorer(args.checkpoint) if args.checkpoint else None
        active = not args.watch
        previous = None
        expires = time.monotonic() + 300
        if args.watch:
            if not sys.stdin.isatty():
                raise MemoryError("Watch requires an interactive terminal")
            print(
                f"Stopped | approved {app}: {ref} | local preview | start / pause / resume / stop"
            )
        while time.monotonic() < expires:
            if active:
                text = read()
                fingerprint = digest(text)
                if previous != fingerprint and time.monotonic() < expires:
                    lines = [line for line in text.splitlines() if line.strip()]
                    scores = {"keep_scores": scorer(lines)} if scorer else {}
                    if args.extract or args.save_extracted or args.save_hosted:
                        from .extract import extract_notes

                        scores["extraction"] = extract_notes(text, ref, route)
                    if time.monotonic() >= expires:
                        break
                    if screen:
                        screen.check()
                    if args.save_extracted or args.save_hosted:
                        if args.watch and select.select([sys.stdin], [], [], 0)[0]:
                            # Pending pause/stop takes precedence over persistence.
                            active = False
                            continue
                        if args.save_hosted:
                            from .cloud import save_observation

                            scores["storage"] = save_observation(
                                text, scores["extraction"]
                            )
                        else:
                            with MemoryStore(args.db, args.notes_root) as store:
                                scores["storage"] = store.import_observation(
                                    text, scores["extraction"]
                                )
                    print(
                        json.dumps(
                            dict(
                                app=app,
                                route=route,
                                source=ref,
                                observed_at=now(),
                                event="preview",
                                candidate_count=len(lines),
                                **scores,
                            )
                        ),
                        flush=True,
                    )
                    previous = fingerprint
            if not args.watch:
                break
            if select.select([sys.stdin], [], [], 2)[0]:
                command = sys.stdin.readline().strip().lower()
                if command in {"", "stop"}:
                    break
                if command in {"start", "resume", "pause"}:
                    active = command != "pause"
                    print("Preview active" if active else "Paused", flush=True)
        return 0
    except (
        MemoryError,
        ValueError,
        OSError,
        KeyError,
        TypeError,
        sqlite3.Error,
    ) as exc:
        print(
            str(exc)
            if isinstance(exc, MemoryError)
            else "Invalid source or unavailable input",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
