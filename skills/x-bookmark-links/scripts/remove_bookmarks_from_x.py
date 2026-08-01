#!/usr/bin/env python3
"""Remove bookmarked X posts from the active bookmarks session."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from create_notebooks_from_bookmarks import coerce_input_payload
from named_session_guard import guard_named_session


def default_script_path() -> Path:
    return Path(__file__).resolve().with_name("remove_bookmarks.js")


def load_input(path: str) -> dict[str, Any]:
    if path == "-":
        return coerce_input_payload(json.load(sys.stdin))
    return coerce_input_payload(json.loads(Path(path).read_text()))


def collect_targets(data: dict[str, Any], limit_posts: int) -> list[dict[str, str]]:
    posts = data.get("posts") or []
    selected_posts = posts if limit_posts <= 0 else posts[:limit_posts]
    targets: list[dict[str, str]] = []
    seen_urls: set[str] = set()

    for post in selected_posts:
        post_url = post.get("postUrl")
        if not isinstance(post_url, str) or not post_url.strip():
            continue
        post_url = post_url.strip()
        if post_url in seen_urls:
            continue
        seen_urls.add(post_url)
        targets.append(
            {
                "postUrl": post_url,
                "statusId": str(post.get("statusId") or ""),
                "authorHandle": str(post.get("authorHandle") or ""),
            }
        )
    return targets


def build_eval_script(
    remove_script: str,
    target: dict[str, str],
    wait_ms: int,
) -> str:
    preamble = [
        f"globalThis.__X_BOOKMARK_REMOVE_TARGET__ = {json.dumps(target, ensure_ascii=False)};",
        f"globalThis.__X_BOOKMARK_REMOVE_WAIT_MS__ = {wait_ms};",
    ]
    return "(async () => {\n" + "\n".join(preamble) + "\nreturn await (\n" + remove_script + "\n);\n})()"


def goto_post(session: str, post_url: str) -> None:
    completed = subprocess.run(
        ["playwright-cli", f"-s={session}", "goto", post_url],
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        message = completed.stderr.strip() or completed.stdout.strip() or "playwright-cli goto failed"
        if "Browser '" in message and "' is not open. Run" in message:
            raise RuntimeError(f"Browser session '{session}' is not open. Run: playwright-cli -s={session} open")
        raise RuntimeError(message)


def run_remove_once(session: str, eval_script: str) -> dict[str, Any]:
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
        raise RuntimeError("remove_bookmarks.js returned invalid JSON") from exc

    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise RuntimeError("remove_bookmarks.js returned a JSON string that could not be decoded") from exc

    if not isinstance(payload, dict):
        raise RuntimeError("remove_bookmarks.js must return a JSON object")
    return payload


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Remove bookmarked X posts from the active bookmarks session")
    parser.add_argument("input", help="Path to extraction JSON, or - for stdin")
    parser.add_argument("--session", default="x-bookmarks", help="playwright-cli session name")
    parser.add_argument(
        "--workspace-dir",
        default=str(Path.cwd()),
        help="Workspace root used by playwright-cli named-session hashing",
    )
    parser.add_argument("--limit-posts", type=int, default=0, help="Optional cap for bookmark removals (0 means all posts in input)")
    parser.add_argument("--wait-ms", type=int, default=700, help="Wait between click state checks in milliseconds")
    parser.add_argument(
        "--script-path",
        default=str(default_script_path()),
        help="Path to remove_bookmarks.js",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    workspace_dir = Path(args.workspace_dir).expanduser().resolve()
    guard = guard_named_session(args.session, workspace_dir)
    if guard.status == "sandbox-blocked":
        raise RuntimeError(guard.message)

    data = load_input(args.input)
    targets = collect_targets(data, args.limit_posts)
    remove_script = Path(args.script_path).expanduser().read_text()
    results = []
    for target in targets:
        try:
            goto_post(args.session, target["postUrl"])
            eval_script = build_eval_script(
                remove_script=remove_script,
                target=target,
                wait_ms=args.wait_ms,
            )
            result = run_remove_once(args.session, eval_script)
        except Exception as exc:  # noqa: BLE001
            result = {
                "postUrl": target["postUrl"],
                "statusId": target.get("statusId"),
                "status": "error",
                "detail": str(exc),
            }
        results.append(result)

    payload = {
        "page": results[-1].get("page") if results else None,
        "stats": {
            "requested": len(results),
            "removed": sum(1 for item in results if item.get("status") == "removed"),
            "alreadyRemoved": sum(1 for item in results if item.get("status") == "already-removed"),
            "skipped": sum(1 for item in results if item.get("status") == "skipped"),
            "errors": sum(1 for item in results if item.get("status") == "error"),
        },
        "results": results,
    }
    payload["session_guard_status"] = guard.status
    payload["targets"] = targets

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        stats = payload.get("stats") or {}
        print(f"requested: {stats.get('requested', 0)}")
        print(f"removed: {stats.get('removed', 0)}")
        print(f"already_removed: {stats.get('alreadyRemoved', 0)}")
        print(f"errors: {stats.get('errors', 0)}")

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # noqa: BLE001
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)
