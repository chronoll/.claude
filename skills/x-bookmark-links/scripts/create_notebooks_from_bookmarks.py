#!/usr/bin/env python3
"""Create NotebookLM notebooks from extracted X bookmark links."""

from __future__ import annotations

import argparse
import certifi
import html
import json
import re
import ssl
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlparse, urlsplit, urlunsplit
from urllib.request import Request, urlopen

DEFAULT_NOTION_DATABASE_ID = "bcd120dacc8d41c082282aa263c5cdcb"
DEFAULT_NOTION_VERSION = "2022-06-28"
PROCESSED_SYNC_STATUSES = {"created", "existing_title", "skipped"}
DISCOVERED_SYNC_STATUS = "discovered"


def default_state_path() -> Path:
    return Path(__file__).resolve().parent.parent / "state" / "bookmark_state.json"


def default_notion_token_file() -> Path:
    return Path.home() / ".config" / "youtube-sync" / "notion-token"


def now_utc_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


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


def save_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n")


def canonicalize_url(url: str | None) -> str | None:
    if not url:
        return None
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return None
    if not parts.scheme or not parts.netloc:
        return None
    netloc = parts.netloc.lower()
    path = parts.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    return urlunsplit((parts.scheme.lower(), netloc, path, parts.query, ""))


def host_kind(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    if host == "t.co":
        return "tco"
    if host in {"x.com", "twitter.com"} or host.endswith(".x.com") or host.endswith(".twitter.com"):
        return "x"
    if host:
        return "external"
    return "unknown"


def compact_text(value: str | None, limit: int = 60) -> str:
    if not value:
        return "untitled"
    text = " ".join(value.split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def sanitize_token(value: str | None, fallback: str) -> str:
    if not value:
        return fallback
    cleaned = "".join(ch if ch.isalnum() or ch in {"-", "_", "."} else "-" for ch in value)
    cleaned = "-".join(part for part in cleaned.split("-") if part)
    return cleaned or fallback


def build_context_text(post: dict[str, Any], external_url: str) -> str:
    parts = [
        "Saved from X bookmarks",
        f"Author: @{post.get('authorHandle') or 'unknown'}",
        f"Post URL: {post.get('postUrl') or ''}",
        f"Posted at: {post.get('postedAt') or ''}",
        f"External URL: {external_url}",
        "",
        "Post text:",
        post.get("text") or "",
    ]
    return "\n".join(parts).strip()


@dataclass
class Candidate:
    title: str
    fallback_title: str
    original_url: str
    external_url: str
    host: str
    host_kind: str
    post_index: int
    link_index: int
    status_id: str | None
    author_handle: str | None
    post_url: str | None
    posted_at: str | None
    post_text: str | None
    post_text_preview: str
    page_title: str | None = None
    title_fetch_error: str | None = None
    context_title: str = "X bookmark context"


@dataclass
class NotionRecord:
    page_id: str
    title: str | None
    post_url: str | None
    original_url: str | None
    resolved_url: str | None
    posted_at: str | None
    sync_status: str | None
    notebook_id: str | None
    notebook_title: str | None
    audio_task_id: str | None
    author_handle: str | None
    status_id: str | None


def build_title(post: dict[str, Any], external_url: str, link_index: int) -> str:
    parsed = urlparse(external_url)
    host = parsed.hostname or "unknown-host"
    handle = sanitize_token(post.get("authorHandle"), "unknown")
    status_fragment = (post.get("statusId") or "no-status")[:8]
    base = f"XBM {handle} {host} {status_fragment}"
    if link_index > 1:
        base += f" {link_index}"
    return base[:120]


def clean_title(value: str | None, limit: int = 120) -> str | None:
    if not value:
        return None
    cleaned = " ".join(html.unescape(value).split())
    if not cleaned:
        return None
    return cleaned[:limit].rstrip()


def extract_html_title(document: str) -> str | None:
    match = re.search(r"<title[^>]*>(.*?)</title>", document, re.IGNORECASE | re.DOTALL)
    if match:
        return clean_title(match.group(1))

    og_match = re.search(
        r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\'](.*?)["\']',
        document,
        re.IGNORECASE | re.DOTALL,
    )
    if og_match:
        return clean_title(og_match.group(1))

    return None


def fetch_url_metadata(url: str, timeout: int) -> tuple[str, str | None, str | None]:
    request = Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) CodexSkill/1.0",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        },
    )
    try:
        context = ssl.create_default_context(cafile=certifi.where())
        with urlopen(request, timeout=timeout, context=context) as response:
            final_url = response.geturl()
            content_type = (response.headers.get_content_type() or "").lower()
            title = None
            if content_type in {"text/html", "application/xhtml+xml"} or content_type.startswith("text/"):
                raw = response.read(262144)
                charset = response.headers.get_content_charset() or "utf-8"
                try:
                    document = raw.decode(charset, errors="replace")
                except LookupError:
                    document = raw.decode("utf-8", errors="replace")
                title = extract_html_title(document)
            return final_url, title, None
    except Exception as exc:  # noqa: BLE001
        return url, None, f"{type(exc).__name__}: {exc}"


def enrich_candidate(candidate: Candidate, timeout: int, fetch_titles: bool) -> Candidate:
    if not fetch_titles:
        return candidate

    resolved_url, page_title, error = fetch_url_metadata(candidate.external_url, timeout=timeout)
    candidate.external_url = resolved_url
    candidate.page_title = page_title
    candidate.title_fetch_error = error
    candidate.host = urlparse(candidate.external_url).hostname or candidate.host
    candidate.host_kind = host_kind(candidate.external_url)
    candidate.title = page_title or candidate.fallback_title
    return candidate


def load_notion_token(path: Path) -> str:
    try:
        token = path.read_text().strip()
    except OSError as exc:
        raise RuntimeError(f"Notion token file could not be read: {path}") from exc
    if not token:
        raise RuntimeError(f"Notion token file is empty: {path}")
    return token


def notion_request(
    token: str,
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
    timeout: int = 30,
) -> dict[str, Any]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(
        f"https://api.notion.com{path}",
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Notion-Version": DEFAULT_NOTION_VERSION,
            "Content-Type": "application/json",
        },
    )
    context = ssl.create_default_context(cafile=certifi.where())
    try:
        with urlopen(request, timeout=timeout, context=context) as response:
            raw = response.read().decode("utf-8")
    except HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Notion API error ({exc.code}): {body}") from exc
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"Notion API request failed: {type(exc).__name__}: {exc}") from exc

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError("Notion API returned invalid JSON") from exc

    if parsed.get("object") == "error":
        raise RuntimeError(f"Notion API error: {parsed.get('code')} {parsed.get('message')}")

    return parsed


def notion_query_database(token: str, database_id: str, timeout: int = 30) -> list[dict[str, Any]]:
    cursor: str | None = None
    results: list[dict[str, Any]] = []

    while True:
        payload: dict[str, Any] = {"page_size": 100}
        if cursor:
            payload["start_cursor"] = cursor

        response = notion_request(token, "POST", f"/v1/databases/{database_id}/query", payload=payload, timeout=timeout)
        results.extend(response.get("results") or [])
        if not response.get("has_more"):
            return results
        cursor = response.get("next_cursor")


def notion_plain_text(prop: dict[str, Any] | None) -> str | None:
    if not isinstance(prop, dict):
        return None
    prop_type = prop.get("type")
    if prop_type == "title":
        chunks = prop.get("title") or []
    elif prop_type == "rich_text":
        chunks = prop.get("rich_text") or []
    else:
        return None
    text = "".join(chunk.get("plain_text", "") for chunk in chunks if isinstance(chunk, dict)).strip()
    return text or None


def notion_url(prop: dict[str, Any] | None) -> str | None:
    if not isinstance(prop, dict) or prop.get("type") != "url":
        return None
    value = prop.get("url")
    return value if isinstance(value, str) and value else None


def notion_select(prop: dict[str, Any] | None) -> str | None:
    if not isinstance(prop, dict) or prop.get("type") != "select":
        return None
    value = prop.get("select")
    if not isinstance(value, dict):
        return None
    name = value.get("name")
    return name if isinstance(name, str) and name else None


def notion_date_start(prop: dict[str, Any] | None) -> str | None:
    if not isinstance(prop, dict) or prop.get("type") != "date":
        return None
    value = prop.get("date")
    if not isinstance(value, dict):
        return None
    start = value.get("start")
    return start if isinstance(start, str) and start else None


def notion_page_to_record(page: dict[str, Any]) -> NotionRecord:
    props = page.get("properties") or {}
    return NotionRecord(
        page_id=page.get("id") or "",
        title=notion_plain_text(props.get("タイトル")),
        post_url=notion_url(props.get("post_url")),
        original_url=notion_url(props.get("original_url")),
        resolved_url=notion_url(props.get("resolved_url")),
        posted_at=notion_date_start(props.get("posted_at")),
        sync_status=notion_select(props.get("sync_status")),
        notebook_id=notion_plain_text(props.get("notebook_id")),
        notebook_title=notion_plain_text(props.get("notebook_title")),
        audio_task_id=notion_plain_text(props.get("audio_task_id")),
        author_handle=notion_plain_text(props.get("author_handle")),
        status_id=notion_plain_text(props.get("status_id")),
    )


def notion_record_keys(record: NotionRecord) -> list[str]:
    keys: set[str] = set()
    for value in (record.original_url, record.resolved_url):
        canonical = canonicalize_url(value)
        if canonical:
            keys.add(canonical)
    return sorted(keys)


def build_notion_indexes(records: list[NotionRecord]) -> tuple[dict[str, NotionRecord], dict[str, NotionRecord]]:
    all_records: dict[str, NotionRecord] = {}
    processed_records: dict[str, NotionRecord] = {}

    for record in records:
        for key in notion_record_keys(record):
            all_records[key] = record
            if record.sync_status in PROCESSED_SYNC_STATUSES:
                processed_records[key] = record

    return processed_records, all_records


def load_notion_records(
    token: str,
    database_id: str,
) -> tuple[list[NotionRecord], dict[str, NotionRecord], dict[str, NotionRecord]]:
    records = [notion_page_to_record(page) for page in notion_query_database(token, database_id)]
    processed_index, all_index = build_notion_indexes(records)
    return records, processed_index, all_index


def lookup_notion_record(index: dict[str, NotionRecord], candidate: Candidate) -> NotionRecord | None:
    for key in candidate_state_keys(candidate):
        record = index.get(key)
        if record:
            return record
    return None


def legacy_reason_to_sync_status(reason: str | None) -> str | None:
    mapping = {
        "created": "created",
        "existing-title": "existing_title",
        "state-dedupe": "skipped",
    }
    if not reason:
        return None
    return mapping.get(reason)


def legacy_candidate(record: dict[str, Any]) -> Candidate | None:
    original_url = record.get("original_url")
    external_url = record.get("external_url") or original_url
    title = record.get("page_title") or record.get("title")
    if not isinstance(original_url, str) or not original_url:
        return None
    if not isinstance(external_url, str) or not external_url:
        return None
    if not isinstance(title, str) or not title:
        title = build_title({"authorHandle": None, "statusId": record.get("status_id")}, external_url, 1)
    parsed = urlparse(external_url)
    return Candidate(
        title=title,
        fallback_title=title,
        original_url=original_url,
        external_url=external_url,
        host=parsed.hostname or "",
        host_kind=host_kind(external_url),
        post_index=0,
        link_index=0,
        status_id=record.get("status_id"),
        author_handle=record.get("author_handle"),
        post_url=record.get("post_url"),
        posted_at=record.get("posted_at"),
        post_text=None,
        post_text_preview="",
        page_title=record.get("page_title"),
    )


def migrate_legacy_state_to_notion(
    state: dict[str, Any],
    *,
    token: str,
    database_id: str,
    notion_processed_index: dict[str, NotionRecord],
    notion_all_index: dict[str, NotionRecord],
) -> int:
    processed_links = state.get("processed_links") or {}
    if not isinstance(processed_links, dict):
        return 0

    migrated = 0
    seen_records: set[tuple[str | None, str | None, str | None, str | None]] = set()

    for record in processed_links.values():
        if not isinstance(record, dict):
            continue
        identity = (
            record.get("original_url"),
            record.get("external_url"),
            record.get("status_id"),
            record.get("reason"),
        )
        if identity in seen_records:
            continue
        seen_records.add(identity)

        sync_status = legacy_reason_to_sync_status(record.get("reason"))
        if not sync_status:
            continue

        candidate = legacy_candidate(record)
        if not candidate:
            continue

        if lookup_notion_record(notion_processed_index, candidate):
            continue

        notion_record = upsert_notion_record(
            token,
            database_id,
            candidate,
            sync_status=sync_status,
            notebook_id=record.get("notebook_id"),
            notebook_title=record.get("title"),
            audio_task_id=None,
            existing_record=lookup_notion_record(notion_all_index, candidate),
        )
        for key in notion_record_keys(notion_record):
            notion_all_index[key] = notion_record
            if notion_record.sync_status in PROCESSED_SYNC_STATUSES:
                notion_processed_index[key] = notion_record
        migrated += 1

    return migrated


def notion_title_property(value: str) -> dict[str, Any]:
    return {
        "title": [
            {
                "text": {
                    "content": value[:2000],
                }
            }
        ]
    }


def notion_rich_text_property(value: str | None) -> dict[str, Any]:
    if not value:
        return {"rich_text": []}
    return {
        "rich_text": [
            {
                "text": {
                    "content": value[:2000],
                }
            }
        ]
    }


def notion_url_property(value: str | None) -> dict[str, Any]:
    return {"url": value or None}


def notion_select_property(value: str) -> dict[str, Any]:
    return {"select": {"name": value}}


def notion_date_property(value: str | None) -> dict[str, Any]:
    return {"date": None if not value else {"start": value}}


def build_notion_properties(
    candidate: Candidate,
    *,
    sync_status: str,
    notebook_id: str | None,
    notebook_title: str | None,
    audio_task_id: str | None,
    synced_at: str,
    audio_requested_at: str | None,
) -> dict[str, Any]:
    return {
        "タイトル": notion_title_property(candidate.title),
        "status_id": notion_rich_text_property(candidate.status_id),
        "post_url": notion_url_property(candidate.post_url),
        "original_url": notion_url_property(candidate.original_url),
        "resolved_url": notion_url_property(candidate.external_url),
        "author_handle": notion_rich_text_property(candidate.author_handle),
        "posted_at": notion_date_property(candidate.posted_at),
        "notebook_id": notion_rich_text_property(notebook_id),
        "notebook_title": notion_rich_text_property(notebook_title),
        "sync_status": notion_select_property(sync_status),
        "audio_task_id": notion_rich_text_property(audio_task_id),
        "audio_requested_at": notion_date_property(audio_requested_at),
        "synced_at": notion_date_property(synced_at),
    }


def upsert_notion_record(
    token: str,
    database_id: str,
    candidate: Candidate,
    *,
    sync_status: str,
    notebook_id: str | None,
    notebook_title: str | None,
    audio_task_id: str | None,
    existing_record: NotionRecord | None,
    timeout: int = 30,
) -> NotionRecord:
    synced_at = now_utc_iso()
    audio_requested_at = synced_at if audio_task_id else None
    properties = build_notion_properties(
        candidate,
        sync_status=sync_status,
        notebook_id=notebook_id,
        notebook_title=notebook_title,
        audio_task_id=audio_task_id,
        synced_at=synced_at,
        audio_requested_at=audio_requested_at,
    )

    if existing_record and existing_record.page_id:
        payload = {"properties": properties}
        page = notion_request(token, "PATCH", f"/v1/pages/{existing_record.page_id}", payload=payload, timeout=timeout)
        return notion_page_to_record(page)

    payload = {
        "parent": {"database_id": database_id},
        "properties": properties,
    }
    page = notion_request(token, "POST", "/v1/pages", payload=payload, timeout=timeout)
    return notion_page_to_record(page)


def wait_for_source(notebook_id: str, source_id: str, timeout: int) -> dict[str, Any]:
    return run_json_command(
        ["notebooklm", "source", "wait", source_id, "-n", notebook_id, "--timeout", str(timeout), "--json"]
    )


def generate_audio(
    notebook_id: str,
    prompt: str,
    audio_format: str,
    audio_length: str,
    audio_language: str,
    audio_timeout: int | None,
    wait_for_completion: bool,
) -> dict[str, Any]:
    args = [
        "notebooklm",
        "generate",
        "audio",
        prompt,
        "-n",
        notebook_id,
        "--format",
        audio_format,
        "--length",
        audio_length,
        "--language",
        audio_language,
        "--retry",
        "3",
        "--json",
    ]
    if wait_for_completion:
        args.append("--wait")
    return run_json_command(args, timeout=audio_timeout)


def latest_audio_artifact(notebook_id: str) -> dict[str, Any] | None:
    listing = run_json_command(["notebooklm", "artifact", "list", "-n", notebook_id, "--type", "audio", "--json"])
    artifacts = listing.get("artifacts") or []
    if not artifacts:
        return None
    return artifacts[0]


def extract_audio_task_id(audio_result: dict[str, Any]) -> str | None:
    for key in ("task", "artifact", "audio"):
        value = audio_result.get(key)
        if isinstance(value, dict):
            audio_id = value.get("id")
            if isinstance(audio_id, str) and audio_id:
                return audio_id
    audio_id = audio_result.get("id")
    return audio_id if isinstance(audio_id, str) and audio_id else None


def build_audio_prompt(candidate: Candidate, override_prompt: str | None) -> str:
    if override_prompt:
        return override_prompt
    notebook_subject = candidate.page_title or candidate.title
    return (
        f"日本語で、ページ『{notebook_subject}』の内容を2人のホストが掘り下げて語り合うpodcastにしてください。"
        "要点だけでなく、背景や意義、読む価値についても会話の中で自然に深掘りしてください。"
        "Xブックマークに保存した文脈があればそれにも触れてください。"
    )


def existing_notebook_titles() -> set[str]:
    listing = run_json_command(["notebooklm", "list", "--json"])
    return {notebook.get("title") for notebook in (listing.get("notebooks") or []) if notebook.get("title")}


def extract_candidates(data: dict[str, Any], limit_posts: int) -> list[Candidate]:
    posts = data.get("posts") or []
    selected_posts = posts if limit_posts <= 0 else posts[:limit_posts]
    results: list[Candidate] = []
    seen_urls: set[str] = set()

    for post_offset, post in enumerate(selected_posts, start=1):
        links = post.get("externalLinks") or []
        for link_index, raw_url in enumerate(links, start=1):
            if not isinstance(raw_url, str) or not raw_url.strip():
                continue
            external_url = raw_url.strip()
            kind = host_kind(external_url)
            if kind == "x" or kind == "unknown":
                continue
            canonical_url = canonicalize_url(external_url) or external_url
            if canonical_url in seen_urls:
                continue
            seen_urls.add(canonical_url)
            parsed = urlparse(external_url)
            fallback_title = build_title(post, external_url, link_index)
            results.append(
                Candidate(
                    title=fallback_title,
                    fallback_title=fallback_title,
                    original_url=external_url,
                    external_url=external_url,
                    host=parsed.hostname or "",
                    host_kind=kind,
                    post_index=post_offset,
                    link_index=link_index,
                    status_id=post.get("statusId"),
                    author_handle=post.get("authorHandle"),
                    post_url=post.get("postUrl"),
                    posted_at=post.get("postedAt"),
                    post_text=post.get("text"),
                    post_text_preview=compact_text(post.get("text")),
                )
            )

    return results


def run_json_command(args: list[str], timeout: int | None = None) -> dict[str, Any]:
    completed = subprocess.run(args, capture_output=True, text=True, check=False, timeout=timeout)
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr.strip() or completed.stdout.strip() or f"command failed: {' '.join(args)}")
    try:
        return json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"invalid JSON from command: {' '.join(args)}") from exc


def candidate_state_keys(candidate: Candidate) -> list[str]:
    keys: set[str] = set()
    for value in (candidate.original_url, candidate.external_url):
        canonical = canonicalize_url(value)
        if canonical:
            keys.add(canonical)
    return sorted(keys)

def candidate_to_output(candidate: Candidate) -> dict[str, Any]:
    return {
        "title": candidate.title,
        "fallback_title": candidate.fallback_title,
        "original_url": candidate.original_url,
        "external_url": candidate.external_url,
        "host": candidate.host,
        "host_kind": candidate.host_kind,
        "post_index": candidate.post_index,
        "link_index": candidate.link_index,
        "status_id": candidate.status_id,
        "author_handle": candidate.author_handle,
        "post_url": candidate.post_url,
        "posted_at": candidate.posted_at,
        "post_text_preview": candidate.post_text_preview,
        "page_title": candidate.page_title,
        "title_fetch_error": candidate.title_fetch_error,
        "context_title": candidate.context_title,
        "dedupe_keys": candidate_state_keys(candidate),
    }


def notion_record_to_output(record: NotionRecord) -> dict[str, Any]:
    return {
        "page_id": record.page_id,
        "title": record.title,
        "post_url": record.post_url,
        "original_url": record.original_url,
        "resolved_url": record.resolved_url,
        "posted_at": record.posted_at,
        "sync_status": record.sync_status,
        "notebook_id": record.notebook_id,
        "notebook_title": record.notebook_title,
        "audio_task_id": record.audio_task_id,
        "author_handle": record.author_handle,
        "status_id": record.status_id,
        "dedupe_keys": notion_record_keys(record),
    }


def candidate_from_notion_record(record: NotionRecord) -> Candidate | None:
    external_url = record.resolved_url or record.original_url
    original_url = record.original_url or record.resolved_url
    if not external_url or not original_url:
        return None

    parsed = urlparse(external_url)
    title = record.title or build_title(
        {"authorHandle": record.author_handle, "statusId": record.status_id},
        external_url,
        1,
    )

    return Candidate(
        title=title,
        fallback_title=title,
        original_url=original_url,
        external_url=external_url,
        host=parsed.hostname or "",
        host_kind=host_kind(external_url),
        post_index=0,
        link_index=1,
        status_id=record.status_id,
        author_handle=record.author_handle,
        post_url=record.post_url,
        posted_at=record.posted_at,
        post_text=None,
        post_text_preview="",
        page_title=record.title,
    )


def create_notebook(
    candidate: Candidate,
    include_context: bool,
    generate_audio_artifact: bool,
    source_timeout: int,
    audio_format: str,
    audio_length: str,
    audio_language: str,
    audio_prompt: str | None,
    audio_timeout: int | None,
    audio_wait: bool,
) -> dict[str, Any]:
    created = run_json_command(["notebooklm", "create", candidate.title, "--json"])
    notebook_id = created["notebook"]["id"]

    source = run_json_command(["notebooklm", "source", "add", candidate.external_url, "-n", notebook_id, "--json"])

    result: dict[str, Any] = {
        "title": candidate.title,
        "page_title": candidate.page_title,
        "original_url": candidate.original_url,
        "notebook_id": notebook_id,
        "external_url": candidate.external_url,
        "url_source_id": source["source"]["id"],
    }

    if include_context:
        context_text = build_context_text(
            {
                "authorHandle": candidate.author_handle,
                "postUrl": candidate.post_url,
                "postedAt": candidate.posted_at,
                "text": candidate.post_text or "",
            },
            candidate.external_url,
        )
        context_source = run_json_command(
            [
                "notebooklm",
                "source",
                "add",
                context_text,
                "-n",
                notebook_id,
                "--type",
                "text",
                "--title",
                candidate.context_title,
                "--json",
            ]
        )
        result["context_source_id"] = context_source["source"]["id"]
        result["context_source_wait"] = wait_for_source(notebook_id, context_source["source"]["id"], timeout=source_timeout)

    result["url_source_wait"] = wait_for_source(notebook_id, source["source"]["id"], timeout=source_timeout)

    if generate_audio_artifact:
        audio_result = generate_audio(
            notebook_id,
            build_audio_prompt(candidate, audio_prompt),
            audio_format=audio_format,
            audio_length=audio_length,
            audio_language=audio_language,
            audio_timeout=audio_timeout,
            wait_for_completion=audio_wait,
        )
        result["audio"] = audio_result
        result["audio_task_id"] = extract_audio_task_id(audio_result)
        if audio_wait:
            artifact = latest_audio_artifact(notebook_id)
            if artifact:
                result["audio_artifact"] = {
                    "id": artifact.get("id"),
                    "title": artifact.get("title"),
                    "status": artifact.get("status"),
                    "created_at": artifact.get("created_at"),
                }

    return result

def commit_successful_scan(state: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    now = now_utc_iso()
    posts = data.get("posts") or []
    processed_posts = state.setdefault("processed_posts", {})
    cursor_before = state.get("cursor_status_id")
    cursor_after = cursor_before

    for post in posts:
        status_id = post.get("statusId")
        if not status_id:
            continue
        processed_posts[status_id] = {
            "status_id": status_id,
            "post_url": post.get("postUrl"),
            "author_handle": post.get("authorHandle"),
            "posted_at": post.get("postedAt"),
            "recorded_at": now,
        }

    if posts:
        top_status_id = posts[0].get("statusId")
        if top_status_id:
            cursor_after = top_status_id
            state["cursor_status_id"] = top_status_id
            state["cursor_updated_at"] = now

    state["last_successful_run_at"] = now
    state["last_scan"] = {
        "ran_at": now,
        "stop_reason": (data.get("scan") or {}).get("stop_reason"),
        "returned_posts": len(posts),
        "newest_returned_status_id": (data.get("scan") or {}).get("newest_returned_status_id"),
        "oldest_returned_status_id": (data.get("scan") or {}).get("oldest_returned_status_id"),
    }

    return {
        "cursor_before": cursor_before,
        "cursor_after": cursor_after,
        "cursor_advanced": cursor_before != cursor_after,
        "posts_recorded": len(posts),
    }


def coerce_input_payload(payload: Any) -> dict[str, Any]:
    current = payload
    for _ in range(3):
        if isinstance(current, dict):
            return current
        if isinstance(current, str):
            current = json.loads(current)
            continue
        break
    raise ValueError("input must be a JSON object or a JSON-encoded string of that object")


def load_input(path: str) -> dict[str, Any]:
    if path == "-":
        return coerce_input_payload(json.load(sys.stdin))
    return coerce_input_payload(json.loads(Path(path).read_text()))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create NotebookLM notebooks from X bookmark extraction JSON")
    parser.add_argument("input", help="Path to extraction JSON, or - for stdin")
    parser.add_argument("--limit-posts", type=int, default=0, help="Number of posts from the extraction to inspect (0 means all)")
    parser.add_argument("--execute", action="store_true", help="Actually create notebooks and add sources")
    parser.add_argument("--skip-context-source", action="store_true", help="Do not add X post context as a text source")
    parser.add_argument("--skip-title-fetch", action="store_true", help="Do not resolve final URLs or fetch page titles")
    parser.add_argument("--title-timeout", type=int, default=20, help="Timeout seconds for page title fetch")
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
        help="Notion database id used as the processed-link source of truth",
    )
    parser.add_argument(
        "--skip-notion-dedupe",
        action="store_true",
        help="Do not skip URLs already recorded as processed in the Notion state DB",
    )
    parser.add_argument(
        "--skip-notion-write",
        action="store_true",
        help="Do not write created/skipped/error results to the Notion state DB",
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
        "--skip-state-dedupe",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    parser.add_argument(
        "--skip-state-write",
        action="store_true",
        help="Do not write successful cursor updates back to local state",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    return parser.parse_args()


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

    notion_processed_index: dict[str, NotionRecord] = {}
    notion_all_index: dict[str, NotionRecord] = {}
    notion_state_enabled = not (args.skip_notion_dedupe and args.skip_notion_write)
    notion_token: str | None = None
    notion_records_loaded = 0
    migrated_legacy_records = 0

    if notion_state_enabled:
        notion_token = load_notion_token(notion_token_path)
        notion_records = [notion_page_to_record(page) for page in notion_query_database(notion_token, args.notion_database_id)]
        notion_records_loaded = len(notion_records)
        notion_processed_index, notion_all_index = build_notion_indexes(notion_records)
        if args.migrate_local_state and not args.skip_notion_write:
            migrated_legacy_records = migrate_legacy_state_to_notion(
                state,
                token=notion_token,
                database_id=args.notion_database_id,
                notion_processed_index=notion_processed_index,
                notion_all_index=notion_all_index,
            )

    skipped_processed: list[dict[str, Any]] = []
    skipped_processed_candidates: list[tuple[Candidate, NotionRecord]] = []
    if not args.skip_notion_dedupe and not args.skip_state_dedupe:
        filtered_candidates = []
        for candidate in candidates:
            notion_record = lookup_notion_record(notion_processed_index, candidate)
            if notion_record:
                skipped_processed_candidates.append((candidate, notion_record))
                skipped_processed.append(
                    {
                        **candidate_to_output(candidate),
                        "notion_record": notion_record_to_output(notion_record),
                    }
                )
            else:
                filtered_candidates.append(candidate)
        candidates = filtered_candidates

    skipped_existing: list[dict[str, Any]] = []
    skipped_existing_candidates: list[Candidate] = []
    if args.skip_existing_title:
        existing_titles = existing_notebook_titles()
        filtered = []
        for candidate in candidates:
            if candidate.title in existing_titles:
                skipped_existing_candidates.append(candidate)
                skipped_existing.append(candidate_to_output(candidate))
            else:
                filtered.append(candidate)
        candidates = filtered

    output: dict[str, Any] = {
        "mode": "execute" if args.execute else "dry-run",
        "stats": {
            "posts_seen": len((data.get("posts") or []) if args.limit_posts <= 0 else (data.get("posts") or [])[: args.limit_posts]),
            "candidates": len(candidates),
            "skipped_processed": len(skipped_processed),
            "skipped_existing": len(skipped_existing),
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
            "records_loaded": notion_records_loaded,
            "migrated_legacy_records": migrated_legacy_records,
            "dedupe_enabled": not (args.skip_notion_dedupe or args.skip_state_dedupe),
            "write_enabled": not args.skip_notion_write,
        },
        "candidates": [candidate_to_output(candidate) for candidate in candidates],
        "skipped_processed": skipped_processed,
        "skipped_existing": skipped_existing,
    }

    if args.execute:
        created = []
        errors = []
        for candidate in candidates:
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
                        notion_token or load_notion_token(notion_token_path),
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
                        notion_token or load_notion_token(notion_token_path),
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

        state_update = {
            "state_written": False,
            "cursor_advanced": False,
            "cursor_before": state.get("cursor_status_id"),
            "cursor_after": state.get("cursor_status_id"),
            "posts_recorded": 0,
        }

        notion_write_summary = {
            "written": False,
            "database_id": args.notion_database_id,
        }

        if not args.skip_notion_write:
            for candidate in skipped_existing_candidates:
                existing_record = lookup_notion_record(notion_all_index, candidate)
                record = upsert_notion_record(
                    notion_token or load_notion_token(notion_token_path),
                    args.notion_database_id,
                    candidate,
                    sync_status="existing_title",
                    notebook_id=None,
                    notebook_title=candidate.title,
                    audio_task_id=None,
                    existing_record=existing_record,
                )
                for key in notion_record_keys(record):
                    notion_all_index[key] = record
                    if record.sync_status in PROCESSED_SYNC_STATUSES:
                        notion_processed_index[key] = record
            notion_write_summary["written"] = True

        if not args.skip_state_write:
            if errors:
                save_state(state_path, state)
                state_update["state_written"] = True
            else:
                state_update = {
                    "state_written": True,
                    **commit_successful_scan(state, data),
                }
                save_state(state_path, state)

        output["created"] = created
        output["errors"] = errors
        output["state_update"] = state_update
        output["notion_write"] = notion_write_summary

    if args.json:
        print(json.dumps(output, ensure_ascii=False, indent=2))
    else:
        print(f"mode: {output['mode']}")
        print(f"candidates: {output['stats']['candidates']}")
        print(f"skipped_processed: {output['stats']['skipped_processed']}")
        print(f"skipped_existing: {output['stats']['skipped_existing']}")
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
