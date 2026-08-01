#!/usr/bin/env python3
"""共通 Notion REST API ヘルパー。

sync 系スキル（youtube-sync / podcasts-sync / note-sync / healthika-sync）が
Notion MCP を使わずに Notion を操作するための統一インターフェース。

なぜ MCP ではなく REST API か:
- MCP 接続はセッションによって切断され、サブエージェントから見て不安定だった
  （media-sync 実行中に何度も切れ、その都度フォールバックが必要になっていた）。
- REST API は integration token さえあれば常に同じ挙動で、フィルタもページネーションも
  厳密に効く。冪等な重複チェックを組みやすい。

トークンの解決順:
1. 環境変数 NOTION_TOKEN
2. ~/.config/youtube-sync/notion-token

前提: integration「データ自動登録用」を、操作対象の全 DB に共有しておくこと。
共有されていない DB は API から 404 になる（MCP では見えても API では見えない）。

依存は Python 標準ライブラリのみ（urllib）。requests 等は不要。

サブコマンド:
  query          DB をクエリ。媒体フィルタ・URL 抽出・ID 抽出に対応（重複チェック用）。
  query-by-date  created_time を JST に変換し、対象日に一致するページ ID を返す（healthika）。
  page-images    ページ内の画像ブロックから画像 URL を抽出（healthika の OCR 元画像取得）。
  create-pages   ページを一括作成。素のキー/値 + スキーマ指定でプロパティを組み立てる。
"""

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone

NOTION_VERSION = "2022-06-28"
API_BASE = "https://api.notion.com/v1"
# sync 系スキル共用トークン。integration「データ自動登録用」を保存する。
# この integration は摂取記録・ヘルシカ・食事管理・InBody・体組成の全 DB に共有済み。
# 別 integration「クイックメモ」を保存した ~/.config/youtube-sync/notion-token
# （x-bookmark 等が使用）とは別物なので、混同しないこと。
TOKEN_FILE = os.path.expanduser("~/.config/notion/sync-token")
JST = timezone(timedelta(hours=9))

# URL から各媒体の識別子を取り出す正規表現。重複チェックはこの ID 単位で行う。
# 同じ動画/エピソード/記事でも URL の表記ゆれ（youtu.be, ?si=, 末尾スラッシュ等）が
# あるため、正規化した ID で照合しないと重複登録や取りこぼしが起きる。
EXTRACTORS = {
    "youtube": [
        re.compile(r"[?&]v=([A-Za-z0-9_-]{11})"),
        re.compile(r"youtube\.com/(?:shorts|embed|live)/([A-Za-z0-9_-]{11})"),
        re.compile(r"youtu\.be/([A-Za-z0-9_-]{11})"),
    ],
    "episode": [re.compile(r"[?&]i=(\d+)")],
    "notekey": [re.compile(r"/n/(\w+)(?:[/?#]|$)")],
}


def die(msg, code=1):
    print(msg, file=sys.stderr)
    sys.exit(code)


def get_token():
    token = os.environ.get("NOTION_TOKEN")
    if token:
        return token.strip()
    if os.path.isfile(TOKEN_FILE):
        with open(TOKEN_FILE) as f:
            return f.read().strip()
    die(
        "Notion トークンが見つかりません。環境変数 NOTION_TOKEN か "
        f"{TOKEN_FILE} を用意してください。"
    )


def api(method, path, token, body=None):
    """Notion API を1回叩いて JSON を返す。失敗時は stderr に内容を出して終了。

    HTTP は curl 経由で行う。macOS の system Python は CA バンドルを持たず
    urllib が証明書検証に失敗する一方、curl は OS の証明書ストアを使えて確実なため
    （既存の sync スクリプトも全て curl ベースで動いている）。
    """
    url = f"{API_BASE}{path}"
    cmd = [
        "curl", "-sS", "-X", method, url,
        "-H", f"Authorization: Bearer {token}",
        "-H", f"Notion-Version: {NOTION_VERSION}",
        "-H", "Content-Type: application/json",
        "-w", "\n%{http_code}",
    ]
    if body is not None:
        cmd += ["-d", json.dumps(body)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        die(f"curl failed on {method} {path}: {proc.stderr.strip()}", 2)
    # -w で末尾に改行 + HTTP ステータスコードを付与しているので分離する。
    out = proc.stdout
    nl = out.rfind("\n")
    payload, status = out[:nl], out[nl + 1:].strip()
    try:
        data = json.loads(payload) if payload.strip() else {}
    except json.JSONDecodeError:
        die(f"Notion API non-JSON response ({status}) on {method} {path}:\n{payload[:500]}", 2)
    if status and not status.startswith("2"):
        die(f"Notion API error {status} on {method} {path}:\n{json.dumps(data, ensure_ascii=False)[:800]}", 2)
    return data


def query_all(database_id, token, filter_obj=None, sorts=None):
    """databases/{id}/query をページネーション込みで全件取得し results を返す。"""
    results = []
    cursor = None
    while True:
        body = {"page_size": 100}
        if filter_obj:
            body["filter"] = filter_obj
        if sorts:
            body["sorts"] = sorts
        if cursor:
            body["start_cursor"] = cursor
        resp = api("POST", f"/databases/{database_id}/query", token, body)
        results.extend(resp.get("results", []))
        if not resp.get("has_more"):
            break
        cursor = resp.get("next_cursor")
    return results


def prop_url(page):
    return (page.get("properties", {}).get("URL", {}) or {}).get("url")


def extract_ids(urls, kind):
    patterns = EXTRACTORS[kind]
    out = []
    for url in urls:
        if not url:
            continue
        for pat in patterns:
            m = pat.search(url)
            if m:
                out.append(m.group(1))
                break
    return out


# ---------------------------------------------------------------------------
# create-pages 用: 素の値 → Notion property オブジェクトへの変換
# ---------------------------------------------------------------------------
def build_property(ptype, value):
    """型名と素の値から Notion REST API の property オブジェクトを組み立てる。

    呼び出し側は {"総合カロリー": 946, ...} のような素の辞書を渡せばよく、
    Notion 固有の入れ子構造（{"number": ...} 等）を意識しなくて済む。
    """
    if ptype == "title":
        return {"title": [{"text": {"content": "" if value is None else str(value)}}]}
    if ptype == "rich_text":
        text = "" if value is None else str(value)
        return {"rich_text": [] if text == "" else [{"text": {"content": text}}]}
    if ptype == "url":
        return {"url": value}
    if ptype == "select":
        return {"select": None if value in (None, "") else {"name": str(value)}}
    if ptype == "number":
        return {"number": value}
    if ptype == "checkbox":
        return {"checkbox": bool(value)}
    if ptype in ("date", "datetime"):
        # date と datetime は API 上は同じ {"date": {"start": ...}}。
        # 値が "YYYY-MM-DD" なら日付、ISO8601 で時刻を含めば日時として扱われる。
        if value in (None, ""):
            return {"date": None}
        return {"date": {"start": value}}
    raise ValueError(f"未知のプロパティ型: {ptype}")


def build_properties(item, schema):
    """素の {名前: 値} 辞書を schema({名前: 型}) に従って properties に変換。"""
    props = {}
    for name, value in item.items():
        if name not in schema:
            raise ValueError(f"schema に無いプロパティ: {name}")
        props[name] = build_property(schema[name], value)
    return props


# ---------------------------------------------------------------------------
# サブコマンド実装
# ---------------------------------------------------------------------------
def cmd_query(args, token):
    filter_obj = None
    if args.media:
        filter_obj = {"property": "媒体", "select": {"equals": args.media}}
    elif args.filter_json:
        filter_obj = json.loads(args.filter_json)

    results = query_all(args.database, token, filter_obj=filter_obj)

    if args.extract:
        urls = [prop_url(p) for p in results]
        ids = extract_ids(urls, args.extract)
        for i in sorted(set(ids)):
            print(i)
    elif args.url_only:
        for p in results:
            u = prop_url(p)
            if u:
                print(u)
    else:
        json.dump({"count": len(results), "results": results}, sys.stdout, ensure_ascii=False)
        print()


def cmd_query_by_date(args, token):
    # Notion の日付フィルタは created_time のタイムゾーン処理が不安定なので、
    # 全件取得してスクリプト側で JST に変換して照合する（既存スクリプトの踏襲）。
    sorts = [{"timestamp": "created_time", "direction": "descending"}]
    results = query_all(args.database, token, sorts=sorts)
    for page in results:
        created = datetime.fromisoformat(page["created_time"].replace("Z", "+00:00"))
        if created.astimezone(JST).strftime("%Y-%m-%d") == args.date:
            print(page["id"])


def cmd_page_images(args, token):
    images = []
    cursor = None
    while True:
        path = f"/blocks/{args.page_id}/children?page_size=100"
        if cursor:
            path += f"&start_cursor={cursor}"
        resp = api("GET", path, token)
        for block in resp.get("results", []):
            if block.get("type") == "image":
                img = block["image"]
                url = (img.get("file") or {}).get("url") or (img.get("external") or {}).get("url")
                if url:
                    images.append(url)
        if not resp.get("has_more"):
            break
        cursor = resp.get("next_cursor")
    if args.limit:
        images = images[: args.limit]
    for u in images:
        print(u)


def cmd_create_pages(args, token):
    if args.parent_data_source:
        parent = {"type": "data_source_id", "data_source_id": args.parent_data_source}
    elif args.parent_database:
        parent = {"database_id": args.parent_database}
    else:
        die("--parent-data-source か --parent-database のいずれかが必要です。")

    schema = json.loads(args.schema) if args.schema else None
    raw = sys.stdin.read().strip()
    if not raw:
        die("stdin にページ配列(JSON)を渡してください。", 1)
    items = json.loads(raw)
    if isinstance(items, dict) and "items" in items:
        items = items["items"]
    if not isinstance(items, list):
        die("入力は配列、または {\"items\":[...]} 形式である必要があります。", 1)

    # title プロパティ名（報告用ラベルの取得に使う）
    title_key = None
    if schema:
        title_key = next((k for k, v in schema.items() if v == "title"), None)

    created, failed = [], []
    for item in items:
        if schema:
            properties = build_properties(item, schema)
            label = str(item.get(title_key, "")) if title_key else ""
        else:
            # スキーマなし: item をそのまま properties とみなす（上級者向け）。
            properties = item
            label = ""
        body = {"parent": parent, "properties": properties}

        if args.dry_run:
            created.append({"dry_run": True, "label": label, "body": body})
            continue

        resp = api("POST", "/pages", token, body)
        if resp.get("object") == "error":
            failed.append({"label": label, "error": resp})
            print(f"FAIL: {label}", file=sys.stderr)
        else:
            created.append({"label": label, "id": resp.get("id")})
            print(f"OK: {label}", file=sys.stderr)

    json.dump({"created": created, "failed": failed}, sys.stdout, ensure_ascii=False)
    print()
    print(f"--- created={len(created)} failed={len(failed)}", file=sys.stderr)
    if failed:
        sys.exit(3)


def main():
    parser = argparse.ArgumentParser(description="共通 Notion REST API ヘルパー")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("query", help="DB をクエリ（媒体フィルタ / URL・ID 抽出）")
    p.add_argument("--database", required=True)
    p.add_argument("--media", help="媒体プロパティの select 値で絞り込む（例: Youtube）")
    p.add_argument("--filter-json", help="生のフィルタ JSON（--media と排他）")
    p.add_argument("--extract", choices=list(EXTRACTORS), help="URL から ID を抽出して出力")
    p.add_argument("--url-only", action="store_true", help="URL プロパティのみ出力")

    p = sub.add_parser("query-by-date", help="created_time(JST) が対象日のページ ID を出力")
    p.add_argument("--database", required=True)
    p.add_argument("--date", required=True, help="YYYY-MM-DD（JST）")

    p = sub.add_parser("page-images", help="ページ内画像ブロックの画像 URL を抽出")
    p.add_argument("page_id")
    p.add_argument("--limit", type=int, default=0, help="先頭 N 件だけ（0=全部）")

    p = sub.add_parser("create-pages", help="ページを一括作成")
    p.add_argument("--parent-data-source", help="親 data_source_id")
    p.add_argument("--parent-database", help="親 database_id")
    p.add_argument("--schema", help='{"プロパティ名":"型"} の JSON。型: title,rich_text,url,select,number,checkbox,date,datetime')
    p.add_argument("--dry-run", action="store_true", help="POST せず組み立てた body を表示")

    args = parser.parse_args()
    token = get_token()

    if args.command == "query":
        cmd_query(args, token)
    elif args.command == "query-by-date":
        cmd_query_by_date(args, token)
    elif args.command == "page-images":
        cmd_page_images(args, token)
    elif args.command == "create-pages":
        cmd_create_pages(args, token)


if __name__ == "__main__":
    main()
