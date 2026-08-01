#!/usr/bin/env python3
"""Create NotebookLM notebooks from pending Notion bookmark records."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from create_notebooks_from_bookmarks import (
    DEFAULT_NOTION_DATABASE_ID,
    Candidate,
    DISCOVERED_SYNC_STATUS,
    NotionRecord,
    PROCESSED_SYNC_STATUSES,
    candidate_from_notion_record,
    candidate_to_output,
    create_notebook,
    default_notion_token_file,
    existing_notebook_titles,
    load_notion_records,
    load_notion_token,
    lookup_notion_record,
    notion_record_keys,
    notion_record_to_output,
    upsert_notion_record,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create NotebookLM notebooks from pending Notion bookmark records")
    parser.add_argument("--limit", type=int, default=0, help="Maximum number of pending Notion rows to process (0 means all)")
    parser.add_argument("--execute", action="store_true", help="Actually create notebooks and add sources")
    parser.add_argument("--retry-errors", action="store_true", help="Retry Notion rows currently marked as error")
    parser.add_argument("--skip-context-source", action="store_true", help="Do not add X post context as a text source")
    parser.add_argument("--generate-audio", action="store_true", help="Generate NotebookLM podcast (deep-dive audio) after source registration")
    parser.add_argument("--audio-format", choices=["deep-dive", "brief", "critique", "debate"], default="deep-dive")
    parser.add_argument("--audio-length", choices=["short", "default", "long"], default="default")
    parser.add_argument("--audio-language", default="ja")
    parser.add_argument("--audio-prompt", help="Override prompt for NotebookLM audio generation")
    parser.add_argument("--audio-timeout", type=int, default=240, help="Timeout seconds for notebooklm generate audio --wait")
    parser.add_argument("--audio-no-wait", action="store_true", help="Submit audio generation without waiting for completion")
    parser.add_argument("--source-timeout", type=int, default=300, help="Timeout seconds for notebooklm source wait")
    parser.add_argument("--skip-existing-title", action="store_true", help="Skip candidates when a notebook with the same title already exists")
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
        help="Do not write created/skipped/error results back to the Notion state DB",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    return parser.parse_args()


def should_process_status(sync_status: str | None, retry_errors: bool) -> bool:
    if sync_status == DISCOVERED_SYNC_STATUS or sync_status is None:
        return True
    if retry_errors and sync_status == "error":
        return True
    return False


def main() -> int:
    args = parse_args()
    notion_token_path = Path(args.notion_token_file).expanduser()
    notion_token = load_notion_token(notion_token_path)
    notion_records, notion_processed_index, notion_all_index = load_notion_records(notion_token, args.notion_database_id)

    pending_records = [
        record
        for record in notion_records
        if record.sync_status not in PROCESSED_SYNC_STATUSES and should_process_status(record.sync_status, args.retry_errors)
    ]
    if args.limit > 0:
        pending_records = pending_records[: args.limit]

    pending_candidates = []
    skipped_invalid = []
    for record in pending_records:
        candidate = candidate_from_notion_record(record)
        if candidate is None:
            skipped_invalid.append(notion_record_to_output(record))
            continue
        pending_candidates.append((candidate, record))

    skipped_existing = []
    filtered_candidates: list[tuple[Candidate, NotionRecord]] = []
    if args.skip_existing_title:
        existing_titles = existing_notebook_titles()
        for candidate, record in pending_candidates:
            if candidate.title in existing_titles:
                skipped_existing.append(
                    {
                        **candidate_to_output(candidate),
                        "notion_record": notion_record_to_output(record),
                    }
                )
            else:
                filtered_candidates.append((candidate, record))
    else:
        filtered_candidates = pending_candidates

    output: dict[str, object] = {
        "mode": "execute" if args.execute else "dry-run",
        "stats": {
            "records_loaded": len(notion_records),
            "pending_records": len(pending_records),
            "candidates": len(filtered_candidates),
            "skipped_existing": len(skipped_existing),
            "skipped_invalid": len(skipped_invalid),
        },
        "notion_state": {
            "database_id": args.notion_database_id,
            "token_file": str(notion_token_path),
            "write_enabled": not args.skip_notion_write,
            "retry_errors": args.retry_errors,
        },
        "candidates": [
            {
                **candidate_to_output(candidate),
                "notion_record": notion_record_to_output(record),
            }
            for candidate, record in filtered_candidates
        ],
        "skipped_existing": skipped_existing,
        "skipped_invalid": skipped_invalid,
    }

    if args.execute:
        created = []
        errors = []

        for candidate, _record in filtered_candidates:
            try:
                created_result = create_notebook(
                    candidate,
                    include_context=not args.skip_context_source,
                    generate_audio_artifact=args.generate_audio,
                    source_timeout=args.source_timeout,
                    audio_format=args.audio_format,
                    audio_length=args.audio_length,
                    audio_language=args.audio_language,
                    audio_prompt=args.audio_prompt,
                    audio_timeout=args.audio_timeout,
                    audio_wait=not args.audio_no_wait,
                )
                created.append(created_result)
                if not args.skip_notion_write:
                    existing_record = lookup_notion_record(notion_all_index, candidate)
                    record = upsert_notion_record(
                        notion_token,
                        args.notion_database_id,
                        candidate,
                        sync_status="created",
                        notebook_id=created_result.get("notebook_id"),
                        notebook_title=created_result.get("title"),
                        audio_task_id=created_result.get("audio_task_id"),
                        existing_record=existing_record,
                    )
                    for key in notion_record_keys(record):
                        notion_all_index[key] = record
                        if record.sync_status in PROCESSED_SYNC_STATUSES:
                            notion_processed_index[key] = record
            except Exception as exc:  # noqa: BLE001
                errors.append(
                    {
                        "title": candidate.title,
                        "external_url": candidate.external_url,
                        "error": str(exc),
                    }
                )
                if not args.skip_notion_write:
                    existing_record = lookup_notion_record(notion_all_index, candidate)
                    record = upsert_notion_record(
                        notion_token,
                        args.notion_database_id,
                        candidate,
                        sync_status="error",
                        notebook_id=None,
                        notebook_title=None,
                        audio_task_id=None,
                        existing_record=existing_record,
                    )
                    for key in notion_record_keys(record):
                        notion_all_index[key] = record
                        notion_processed_index.pop(key, None)

        if not args.skip_notion_write:
            skipped_existing_titles = {item["title"] for item in skipped_existing}
            for candidate, record in pending_candidates:
                if candidate.title not in skipped_existing_titles:
                    continue
                updated_record = upsert_notion_record(
                    notion_token,
                    args.notion_database_id,
                    candidate,
                    sync_status="existing_title",
                    notebook_id=None,
                    notebook_title=candidate.title,
                    audio_task_id=None,
                    existing_record=record,
                )
                for key in notion_record_keys(updated_record):
                    notion_all_index[key] = updated_record
                    if updated_record.sync_status in PROCESSED_SYNC_STATUSES:
                        notion_processed_index[key] = updated_record

        output["created"] = created
        output["errors"] = errors
        output["notion_write"] = {
            "written": not args.skip_notion_write,
            "database_id": args.notion_database_id,
        }

    if args.json:
        print(json.dumps(output, ensure_ascii=False, indent=2))
    else:
        print(f"mode: {output['mode']}")
        print(f"candidates: {output['stats']['candidates']}")
        print(f"skipped_existing: {output['stats']['skipped_existing']}")
        print(f"skipped_invalid: {output['stats']['skipped_invalid']}")
        for candidate in output["candidates"]:
            print(f"- {candidate['title']} -> {candidate['external_url']}")
        if args.execute:
            print(f"created: {len(output['created'])}")
            print(f"errors: {len(output['errors'])}")

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # noqa: BLE001
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)
