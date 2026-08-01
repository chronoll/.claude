---
name: x-bookmark-sync
description: |
  X（旧Twitter）のブックマーク上位20件を `playwright-cli` で走査し、外部リンクを Notion の state DB へ同期する専用スキル。
  NotebookLM は触らず、X bookmarks を source of truth から Notion キューへ積む段階だけを切り出す。
  「x-bookmark-sync」と明示された時、または「X ブックマークを Notion に同期して」
  「bookmark の未処理分だけ Notion に積んで」のように、
  X -> Notion の前段だけ回したい依頼で使う。
---

# X bookmarks -> Notion state DB

この skill は X の bookmark 上位20件を取得して、Notion DB `X Bookmark NotebookLM Sync` に
`sync_status=discovered` の行として追加する。

NotebookLM 作成は行わない。後段は `x-bookmark-notebooklm-sync` に任せる。
統合版の `x-bookmark-links` から呼ぶ時は、通常ここに `--remove-bookmarks` を付けて
「Notion に積めたら X から外す」を標準動作にする。

## 前提

- `playwright-cli` がインストール済み
- X にログインできる `x-bookmarks` named session を開けること
- Notion API token: `~/.config/youtube-sync/notion-token`
- ベースディレクトリ: `~/.agents/skills/x-bookmark-links/`
- 使用 script:
  - `scripts/scan_bookmarks.py`
  - `scripts/sync_bookmarks_to_notion.py`
- ローカル cursor state: `state/bookmark_state.json`
- Notion state DB:
  - database_id: `bcd120dacc8d41c082282aa263c5cdcb`

## 重要な設計

### 1. named session は sandbox 外で触る

`playwright-cli -s=x-bookmarks ...` の named session は escalated permissions で実行する。
guard を無視して sandbox 内から直接叩かないこと。

### 2. 既定の走査は `top 20 + Notion dedupe`

この skill では **Notion DB がキューの source of truth**。
毎回上位20件を取り直し、既存 URL は Notion 側でスキップする。

### 3. 必要なら Notion 同期後に X の bookmark を外せる

`--remove-bookmarks` を付けると、Notion 同期が成功した run に限って、
今回走査した投稿を X の bookmark から外す。

- 対象は `input.posts` に入っている投稿 URL 一覧
- Notion 書き込みで `errors>0` の時は removal を実行しない
- X 側 removal に失敗しても、Notion 同期と cursor 更新は巻き戻さない

## 実行手順

### Step 1: X bookmarks を開く

```bash
playwright-cli -s=x-bookmarks open --persistent --headed https://x.com/i/bookmarks
playwright-cli -s=x-bookmarks --raw eval "location.href"
```

未ログインなら、ユーザーにログイン完了を依頼してから続ける。

### Step 2: 差分走査する

```bash
python3 ~/.agents/skills/x-bookmark-links/scripts/scan_bookmarks.py \
  --ignore-state-cursor \
  --limit-posts 20 \
  --output /tmp/x_bookmark_links.json \
  --json
```

### Step 3: Notion へ同期する

```bash
python3 ~/.agents/skills/x-bookmark-links/scripts/sync_bookmarks_to_notion.py \
  /tmp/x_bookmark_links.json \
  --execute \
  --migrate-local-state \
  --json > /tmp/x_bookmark_notion_sync.json
```

- 新規 URL は `sync_status=discovered`
- 既存 URL は `skipped_recorded`

standalone で bookmark も外したい時:

```bash
python3 ~/.agents/skills/x-bookmark-links/scripts/sync_bookmarks_to_notion.py \
  /tmp/x_bookmark_links.json \
  --execute \
  --migrate-local-state \
  --remove-bookmarks \
  --json > /tmp/x_bookmark_notion_sync.json
```

- `playwright-cli -s=x-bookmarks ...` を使うので escalated permissions で実行する
- 投稿ページへ直接移動して bookmark ボタンを解除する
- 既に外れている投稿は `already-removed`

### Step 4: 結果を報告する

報告では最低限これを含める。

- 走査投稿数
- 新規 Notion 同期件数
- 既存 URL スキップ件数
- `bookmark_removal.removed / alreadyRemoved / errors`
