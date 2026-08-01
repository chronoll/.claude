#!/usr/bin/env python3
"""Scan X bookmarks with a persisted cursor."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from named_session_guard import guard_named_session


def default_state_path() -> Path:
    return Path(__file__).resolve().parent.parent / "state" / "bookmark_state.json"


def default_extract_script_path() -> Path:
    return Path(__file__).resolve().with_name("extract_bookmarks.js")


def empty_state() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "cursor_status_id": None,
        "cursor_updated_at": None,
        "last_successful_run_at": None,
        "processed_posts": {},
        "processed_links": {},
        "last_scan": None,
    }


def load_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return empty_state()

    try:
        payload = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return empty_state()

    if not isinstance(payload, dict):
        return empty_state()

    state = empty_state()
    state.update(payload)
    if not isinstance(state.get("processed_posts"), dict):
        state["processed_posts"] = {}
    if not isinstance(state.get("processed_links"), dict):
        state["processed_links"] = {}
    return state


def build_eval_script(
    extract_script: str,
    limit_posts: int,
    cursor_status_id: str | None,
    post_date_since: str | None,
    max_scroll_rounds: int,
    idle_rounds: int,
) -> str:
    preamble = [
        f"globalThis.__X_BOOKMARK_MAX_SCROLL_ROUNDS__ = {max_scroll_rounds};",
        f"globalThis.__X_BOOKMARK_IDLE_ROUNDS__ = {idle_rounds};",
    ]
    if limit_posts > 0:
        preamble.append(f"globalThis.__X_BOOKMARK_LIMIT__ = {limit_posts};")
    if cursor_status_id:
        preamble.append(f"globalThis.__X_BOOKMARK_UNTIL_STATUS_ID__ = {json.dumps(cursor_status_id)};")
    if post_date_since:
        preamble.append(f"globalThis.__X_BOOKMARK_POST_DATE_SINCE__ = {json.dumps(post_date_since)};")
    return (
        "(async () => {\n"
        + "\n".join(preamble)
        + "\nreturn await (\n"
        + extract_script
        + "\n);\n})()"
    )


def run_extract(session: str, eval_script: str) -> dict[str, Any]:
    completed = subprocess.run(
        ["playwright-cli", f"-s={session}", "--raw", "eval", eval_script],
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        message = completed.stderr.strip() or completed.stdout.strip() or "playwright-cli failed"
        if "Browser '" in message and "' is not open. Run" in message:
            raise RuntimeError(f"Browser session '{session}' is not open. Run: playwright-cli -s={session} open")
        raise RuntimeError(message)

    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError("extract_bookmarks.js returned invalid JSON") from exc

    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise RuntimeError("extract_bookmarks.js returned a JSON string that could not be decoded") from exc

    if not isinstance(payload, dict):
        raise RuntimeError("extract_bookmarks.js must return a JSON object")
    return payload


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Scan X bookmarks with persisted cursor support")
    parser.add_argument("--session", default="x-bookmarks", help="playwright-cli session name")
    parser.add_argument(
        "--state-file",
        default=str(default_state_path()),
        help="Path to local cursor / processed state JSON",
    )
    parser.add_argument(
        "--extract-script",
        default=str(default_extract_script_path()),
        help="Path to extract_bookmarks.js",
    )
    parser.add_argument("--output", help="Write extraction JSON to this path")
    parser.add_argument(
        "--workspace-dir",
        default=os.getcwd(),
        help="Workspace root used by playwright-cli named-session hashing",
    )
    parser.add_argument("--limit-posts", type=int, default=0, help="Optional cap for returned posts (0 means unlimited)")
    parser.add_argument(
        "--cursor-status-id",
        help="Stop scanning when this status ID becomes visible; posts above it are returned",
    )
    parser.add_argument(
        "--ignore-state-cursor",
        action="store_true",
        help="Ignore cursor_status_id saved in local state",
    )
    parser.add_argument(
        "--post-date-since",
        help="Optional lower bound using tweet postedAt ISO timestamp/date (not bookmark-added time)",
    )
    parser.add_argument("--max-scroll-rounds", type=int, default=120, help="Safety cap for scroll iterations")
    parser.add_argument("--idle-rounds", type=int, default=3, help="Stop after this many stagnant rounds")
    parser.add_argument("--json", action="store_true", help="Print JSON to stdout")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    state_path = Path(args.state_file).expanduser()
    extract_script_path = Path(args.extract_script).expanduser()
    workspace_dir = Path(args.workspace_dir).expanduser().resolve()

    state = load_state(state_path)
    cursor_source = "none"
    cursor_status_id = args.cursor_status_id

    if cursor_status_id:
        cursor_source = "argument"
    elif not args.ignore_state_cursor:
        state_cursor = state.get("cursor_status_id")
        if isinstance(state_cursor, str) and state_cursor:
            cursor_status_id = state_cursor
            cursor_source = "state"

    eval_script = build_eval_script(
        extract_script=extract_script_path.read_text(),
        limit_posts=args.limit_posts,
        cursor_status_id=cursor_status_id,
        post_date_since=args.post_date_since,
        max_scroll_rounds=args.max_scroll_rounds,
        idle_rounds=args.idle_rounds,
    )

    guard = guard_named_session(args.session, workspace_dir)
    if guard.status == "sandbox-blocked":
        raise RuntimeError(guard.message)

    payload = run_extract(args.session, eval_script)

    scan = payload.setdefault("scan", {})
    if isinstance(scan, dict):
        scan["cursor_source"] = cursor_source
        scan["state_cursor_status_id"] = state.get("cursor_status_id")
        scan["effective_cursor_status_id"] = cursor_status_id
        scan["state_file"] = str(state_path)
        scan["workspace_dir"] = str(workspace_dir)
        scan["session_guard_status"] = guard.status

    serialized = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.output:
        output_path = Path(args.output).expanduser()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(serialized + "\n")

    if args.json or not args.output:
        print(serialized)

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # noqa: BLE001
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)
