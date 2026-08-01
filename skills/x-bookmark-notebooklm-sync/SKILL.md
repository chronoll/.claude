---
name: x-bookmark-notebooklm-sync
description: |
  Notion の X bookmark state DB に積まれた未処理行を読み取り、`notebooklm-py` で NotebookLM ノートブック作成と podcast（deep-dive 音声）生成を行う専用スキル。
  X ブラウザは触らず、Notion をキューとして後段処理だけを回す。
  「x-bookmark-notebooklm-sync」と明示された時、または「Notion に積んだ bookmark を NotebookLM に流して」
  「未処理の discovered 行だけ notebook 化して」のように、
  Notion -> NotebookLM の後段だけ回したい依頼で使う。
---

# Notion state DB -> NotebookLM

この skill は Notion DB `X Bookmark NotebookLM Sync` の pending 行だけを見て、
NotebookLM ノートブック作成と、必要なら podcast 生成まで進める。

音声は NotebookLM の deep-dive フォーマット（2人のホストによる対話形式の podcast、長さ標準）で生成する。
script のデフォルトが `--audio-format deep-dive` / `--audio-length default` なので、
通常は追加フラグなしでよい。短い音声概要に切り替えたい時だけ `--audio-format brief --audio-length short` を明示する。

X bookmarks の取得は行わない。前段は `x-bookmark-sync` に任せる。

## 前提

- `notebooklm` CLI が利用可能であること
- NotebookLM 認証が有効であること
- Notion API token: `~/.config/youtube-sync/notion-token`
- ベースディレクトリ: `~/.agents/skills/x-bookmark-links/`
- 使用 script:
  - `scripts/create_notebooks_from_notion.py`
- Notion state DB:
  - database_id: `bcd120dacc8d41c082282aa263c5cdcb`

## 重要な設計

### 1. キューは Notion の `sync_status=discovered`

この skill の入力は Notion DB に積まれた `discovered` 行。

- 成功: `created`
- 同名 notebook 既存: `existing_title`
- 失敗: `error`

`error` を再試行したい時だけ `--retry-errors` を付ける。

### 2. X 本文コンテキストは最小限

この段階では X を再読しないため、NotebookLM に入れる context は
Notion に残っている URL / author / status_id などの最小情報が中心になる。

## 実行手順

### Step 1: NotebookLM 認証確認

```bash
notebooklm auth check --test --json
```

失効していれば認証回復を先に行う。

### Step 2: pending 行を dry-run で確認

```bash
python3 ~/.agents/skills/x-bookmark-links/scripts/create_notebooks_from_notion.py \
  --skip-existing-title \
  --json
```

### Step 3: NotebookLM 作成を実行

```bash
python3 ~/.agents/skills/x-bookmark-links/scripts/create_notebooks_from_notion.py \
  --execute \
  --skip-existing-title \
  --generate-audio \
  --audio-no-wait \
  --json > /tmp/x_bookmark_notebooks.json
```

必要なら件数制限:

```bash
python3 ~/.agents/skills/x-bookmark-links/scripts/create_notebooks_from_notion.py \
  --limit 10 \
  --execute \
  --skip-existing-title \
  --json
```

### Step 4: 結果を報告する

報告では最低限これを含める。

- pending 行数
- Notebook 作成件数
- `existing_title` 件数
- `error` 件数
- podcast 生成を投げた件数
