---
name: x-bookmark-links
description: |
  X（旧Twitter）のブックマーク上位20件を `playwright-cli` で走査し、Notion の state DB に未登録の外部リンクだけを同期したうえで、
  Notion へ安全に移せた投稿は X の bookmark から外し、さらに未処理行から NotebookLM ノートブック作成と podcast（deep-dive 音声）生成まで順番に進める統合スキル。
  「x-bookmark-links」と明示された時、または「X ブックマークを一通り同期して」
  「ブックマークの未処理分を Notion と NotebookLM まで流して」のように、
  X bookmarks 取得から後段処理までまとめて回したい依頼で使う。
---

# X bookmarks 統合フロー

この skill は以下の 2 段階を順に実行するオーケストレータ。

1. `X bookmarks -> Notion state DB`
2. `Notion state DB -> NotebookLM`

単体で使いたい場合は、別 skill の `x-bookmark-sync` と `x-bookmark-notebooklm-sync` を使う。

## 前提

- `playwright-cli` がインストール済み
- X にログインできる `x-bookmarks` named session を開けること
- `notebooklm` CLI が利用可能であること
- NotebookLM 認証が有効であること
- Notion API token: `~/.config/youtube-sync/notion-token`
- ベースディレクトリ: `~/.agents/skills/x-bookmark-links/`
- 共通 script:
  - `scripts/scan_bookmarks.py`
  - `scripts/sync_bookmarks_to_notion.py`
  - `scripts/create_notebooks_from_notion.py`
- ローカル cursor state: `state/bookmark_state.json`
- Notion state DB:
  - database_id: `bcd120dacc8d41c082282aa263c5cdcb`

## 重要な設計

### 1. named session は sandbox 外で触る

`playwright-cli -s=x-bookmarks ...` の named session は、この環境では sandbox 内から触ると
`EPERM` になりうる。guard を無視して raw の `playwright-cli` を直接叩かないこと。

したがって、以下は必ず escalated permissions で実行する。

- `playwright-cli -s=x-bookmarks open --persistent --headed https://x.com/i/bookmarks`
- `playwright-cli -s=x-bookmarks --raw eval ...`

### 2. 既定の走査は `top 20 + Notion dedupe`

この統合フローでは、X bookmarks を「未処理キュー」とみなす。
毎回 **上位20件だけ** を再取得し、その中で Notion DB に未登録の外部リンクだけを新規対象にする。

- 差分判定の source of truth は Notion
- local cursor は統合フローの既定では使わない
- 20件を超える burst は許容して、定期実行頻度で吸収する前提

### 3. X の bookmark は Notion 同期成功後に外すのを標準とする

この統合フローでは、**Notion に積めた投稿を X に残し続けない**。
Step 3 では `--remove-bookmarks` を付けて同期し、bookmark の保持場所は X ではなく Notion に寄せる。

- Notion 書き込みで `errors=0` の時だけ removal を実行
- removal に失敗しても Notion 同期結果は残す
- 後段の NotebookLM は Notion を見れば再開できる

### 4. NotebookLM の pending queue は Notion の `sync_status=discovered`

X 走査後に Notion DB へ入った新規行は `sync_status=discovered` とする。
NotebookLM 化が成功すると `created`、同名 notebook が既にあれば `existing_title`、
失敗時は `error` に更新する。

## 実行手順

### Step 1: X bookmarks を開く

```bash
playwright-cli -s=x-bookmarks open --persistent --headed https://x.com/i/bookmarks
playwright-cli -s=x-bookmarks --raw eval "location.href"
```

ログイン画面なら、ユーザーに X ログイン完了を依頼してから続ける。

### Step 2: ブックマーク差分を抽出する

```bash
python3 ~/.agents/skills/x-bookmark-links/scripts/scan_bookmarks.py \
  --ignore-state-cursor \
  --limit-posts 20 \
  --output /tmp/x_bookmark_links.json \
  --json
```

統合フローの既定は `top 20` をそのまま取得すること。
差分判定は後段の Notion dedupe で行う。

### Step 3: 抽出結果を Notion state DB に同期する

```bash
python3 ~/.agents/skills/x-bookmark-links/scripts/sync_bookmarks_to_notion.py \
  /tmp/x_bookmark_links.json \
  --execute \
  --migrate-local-state \
  --remove-bookmarks \
  --json > /tmp/x_bookmark_notion_sync.json
```

- 新規 URL は Notion に `sync_status=discovered` で upsert
- 既存 URL は再登録しない
- `playwright-cli -s=x-bookmarks ...` を使うので escalated permissions で実行する
- removal は Notion 同期 `errors=0` の時だけ走る
- removal に失敗しても Notion 同期結果は残る

ユーザーが「Notion まででよい」と言うならここで終了する。

### Step 4: NotebookLM 認証を確認する

```bash
notebooklm auth check --test --json
```

失効していれば認証回復を先に行う。

### Step 5: Notion の pending 行から NotebookLM を作る

```bash
python3 ~/.agents/skills/x-bookmark-links/scripts/create_notebooks_from_notion.py \
  --execute \
  --skip-existing-title \
  --generate-audio \
  --audio-no-wait \
  --json > /tmp/x_bookmark_notebooks.json
```

- `sync_status=discovered` の行を読む
- NotebookLM 作成成功で `created`
- 同名 notebook が既にあれば `existing_title`
- 失敗時は `error`
- 音声は NotebookLM の deep-dive フォーマット（2人のホストによる対話形式の podcast、長さ標準）で生成される
  （script のデフォルトが `--audio-format deep-dive` / `--audio-length default`）

### Step 6: 結果を報告する

報告では最低限これを含める。

- X から何件見つかったか
- Notion に何件新規同期したか
- Notion 既存で何件スキップしたか
- NotebookLM を何件作成したか
- `existing_title` / `error` 件数

## 補足

- `x-bookmark-sync`: `X -> Notion` だけ回す専用 skill
- `x-bookmark-notebooklm-sync`: `Notion -> NotebookLM` だけ回す専用 skill
- 既存の `scripts/create_notebooks_from_bookmarks.py` は互換ラッパーとして残してよい
