#!/usr/bin/env python3
"""Sync extracted X bookmark links into the Notion state database."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from create_notebooks_from_bookmarks import (
    DEFAULT_NOTION_DATABASE_ID,
    DISCOVERED_SYNC_STATUS,
    candidate_to_output,
    commit_successful_scan,
    enrich_candidate,
    extract_candidates,
    load_input,
    load_notion_records,
    load_notion_token,
    load_state,
    lookup_notion_record,
    migrate_legacy_state_to_notion,
    notion_record_keys,
    notion_record_to_output,
    save_state,
    upsert_notion_record,
    default_notion_token_file,
    default_state_path,
)
from remove_bookmarks_from_x import (
    build_eval_script as build_remove_eval_script,
    collect_targets as collect_remove_targets,
    default_script_path as default_remove_script_path,
    goto_post,
    run_remove_once as run_remove_bookmarks,
)
from named_session_guard import guard_named_session


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Sync X bookmark extraction JSON into the Notion state database")
    parser.add_argument("input", help="Path to extraction JSON, or - for stdin")
    parser.add_argument("--limit-posts", type=int, default=0, help="Number of posts from the extraction to inspect (0 means all)")
    parser.add_argument("--execute", action="store_true", help="Actually write discovered bookmark links into Notion")
    parser.add_argument("--skip-title-fetch", action="store_true", help="Do not resolve final URLs or fetch page titles")
    parser.add_argument("--title-timeout", type=int, default=20, help="Timeout seconds for page title fetch")
    parser.add_argument(
        "--notion-token-file",
        default=str(default_notion_token_file()),
        help="Path to the Notion API token file used for dedupe state",
    )
    parser.add_argument(
        "--notion-database-id",
        default=DEFAULT_NOTION_DATABASE_ID,
        help="Notion database id used as the bookmark-link source of truth",
    )
    parser.add_argument(
        "--skip-notion-write",
        action="store_true",
        help="Do not write discovered links into the Notion state DB",
    )
    parser.add_argument(
        "--migrate-local-state",
        action="store_true",
        help="One-time import of legacy local processed_links records into the Notion state DB",
    )
    parser.add_argument(
        "--state-file",
        default=str(default_state_path()),
        help="Path to local cursor state JSON",
    )
    parser.add_argument(
        "--skip-state-write",
        action="store_true",
        help="Do not write successful cursor updates back to local state",
    )
    parser.add_argument(
        "--remove-bookmarks",
        action="store_true",
        help="After a successful Notion sync, remove the scanned posts from X bookmarks",
    )
    parser.add_argument("--remove-session", default="x-bookmarks", help="playwright-cli session name used for bookmark removal")
    parser.add_argument(
        "--workspace-dir",
        default=str(Path.cwd()),
        help="Workspace root used by playwright-cli named-session hashing",
    )
    parser.add_argument(
        "--remove-script",
        default=str(default_remove_script_path()),
        help="Path to remove_bookmarks.js",
    )
    parser.add_argument("--remove-wait-ms", type=int, default=700, help="Wait between click state checks in milliseconds")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    return parser.parse_args()


def should_update_cursor(scan: dict[str, object] | None) -> bool:
    if not isinstance(scan, dict):
        return True
    if scan.get("mode") == "limit":
        return False
    if scan.get("effective_cursor_status_id") is None and scan.get("state_cursor_status_id") is not None:
        return False
    return True


def main() -> int:
    args = parse_args()
    data = load_input(args.input)
    state_path = Path(args.state_file).expanduser()
    notion_token_path = Path(args.notion_token_file).expanduser()
    state = load_state(state_path)

    candidates = extract_candidates(data, args.limit_posts)
    candidates = [
        enrich_candidate(candidate, timeout=args.title_timeout, fetch_titles=not args.skip_title_fetch)
        for candidate in candidates
    ]

    notion_token = load_notion_token(notion_token_path)
    notion_records, _, notion_all_index = load_notion_records(notion_token, args.notion_database_id)
    migrated_legacy_records = 0
    if args.migrate_local_state and not args.skip_notion_write:
        _, notion_processed_index, notion_all_index = load_notion_records(notion_token, args.notion_database_id)
        migrated_legacy_records = migrate_legacy_state_to_notion(
            state,
            token=notion_token,
            database_id=args.notion_database_id,
            notion_processed_index=notion_processed_index,
            notion_all_index=notion_all_index,
        )
        notion_records, _, notion_all_index = load_notion_records(notion_token, args.notion_database_id)

    discovered_candidates = []
    skipped_recorded = []

    for candidate in candidates:
        notion_record = lookup_notion_record(notion_all_index, candidate)
        if notion_record:
            skipped_recorded.append(
                {
                    **candidate_to_output(candidate),
                    "notion_record": notion_record_to_output(notion_record),
                }
            )
            continue
        discovered_candidates.append(candidate)

    output: dict[str, object] = {
        "mode": "execute" if args.execute else "dry-run",
        "stats": {
            "posts_seen": len((data.get("posts") or []) if args.limit_posts <= 0 else (data.get("posts") or [])[: args.limit_posts]),
            "candidates": len(discovered_candidates),
            "skipped_recorded": len(skipped_recorded),
        },
        "scan": data.get("scan"),
        "state": {
            "state_file": str(state_path),
            "cursor_status_id": state.get("cursor_status_id"),
            "last_successful_run_at": state.get("last_successful_run_at"),
        },
        "notion_state": {
            "database_id": args.notion_database_id,
            "token_file": str(notion_token_path),
            "records_loaded": len(notion_records),
            "migrated_legacy_records": migrated_legacy_records,
            "write_enabled": not args.skip_notion_write,
        },
        "candidates": [candidate_to_output(candidate) for candidate in discovered_candidates],
        "skipped_recorded": skipped_recorded,
        "bookmark_removal": {
            "enabled": args.remove_bookmarks,
            "planned_posts": len(collect_remove_targets(data, args.limit_posts)),
        },
    }

    if args.execute:
        written = []
        errors = []
        notion_write_summary = {
            "written": False,
            "database_id": args.notion_database_id,
            "records_written": 0,
        }

        if not args.skip_notion_write:
            for candidate in discovered_candidates:
                try:
                    record = upsert_notion_record(
                        notion_token,
                        args.notion_database_id,
                        candidate,
                        sync_status=DISCOVERED_SYNC_STATUS,
                        notebook_id=None,
                        notebook_title=None,
                        audio_task_id=None,
                        existing_record=None,
                    )
                    for key in notion_record_keys(record):
                        notion_all_index[key] = record
                    written.append(
                        {
                            **candidate_to_output(candidate),
                            "notion_record": notion_record_to_output(record),
                        }
                    )
                except Exception as exc:  # noqa: BLE001
                    errors.append(
                        {
                            "title": candidate.title,
                            "external_url": candidate.external_url,
                            "error": str(exc),
                        }
                    )
            notion_write_summary["written"] = True
            notion_write_summary["records_written"] = len(written)

        state_update = {
            "state_written": False,
            "cursor_advanced": False,
            "cursor_before": state.get("cursor_status_id"),
            "cursor_after": state.get("cursor_status_id"),
            "posts_recorded": 0,
        }

        if not args.skip_state_write and not args.skip_notion_write and not errors and should_update_cursor(data.get("scan")):
            state_update = {
                "state_written": True,
                **commit_successful_scan(state, data),
            }
            save_state(state_path, state)
        elif not args.skip_state_write and not args.skip_notion_write and not errors:
            state_update["skipped_reason"] = "cursorless_limit_mode"

        bookmark_removal = output["bookmark_removal"]
        if args.remove_bookmarks:
            if args.skip_notion_write:
                bookmark_removal["skipped_reason"] = "notion_write_disabled"
            elif errors:
                bookmark_removal["skipped_reason"] = "notion_sync_errors"
            else:
                try:
                    workspace_dir = Path(args.workspace_dir).expanduser().resolve()
                    guard = guard_named_session(args.remove_session, workspace_dir)
                    if guard.status == "sandbox-blocked":
                        raise RuntimeError(guard.message)
                    remove_targets = collect_remove_targets(data, args.limit_posts)
                    remove_script = Path(args.remove_script).expanduser().read_text()
                    if remove_targets:
                        results = []
                        for target in remove_targets:
                            try:
                                goto_post(args.remove_session, target["postUrl"])
                                eval_script = build_remove_eval_script(
                                    remove_script=remove_script,
                                    target=target,
                                    wait_ms=args.remove_wait_ms,
                                )
                                result = run_remove_bookmarks(args.remove_session, eval_script)
                            except Exception as exc:  # noqa: BLE001
                                result = {
                                    "postUrl": target["postUrl"],
                                    "statusId": target.get("statusId"),
                                    "status": "error",
                                    "detail": str(exc),
                                }
                            results.append(result)

                        bookmark_removal.update(
                            {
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
                        )
                    else:
                        bookmark_removal["stats"] = {
                            "requested": 0,
                            "removed": 0,
                            "alreadyRemoved": 0,
                            "skipped": 0,
                            "errors": 0,
                        }
                    bookmark_removal["session_guard_status"] = guard.status
                except Exception as exc:  # noqa: BLE001
                    bookmark_removal["error"] = str(exc)

        output["written"] = written
        output["errors"] = errors
        output["notion_write"] = notion_write_summary
        output["state_update"] = state_update

    if args.json:
        print(json.dumps(output, ensure_ascii=False, indent=2))
    else:
        print(f"mode: {output['mode']}")
        print(f"candidates: {output['stats']['candidates']}")
        print(f"skipped_recorded: {output['stats']['skipped_recorded']}")
        for candidate in output["candidates"]:
            print(f"- {candidate['title']} -> {candidate['external_url']}")
        if args.execute:
            print(f"written: {len(output['written'])}")
            print(f"errors: {len(output['errors'])}")

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # noqa: BLE001
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)
