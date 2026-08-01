---
name: note-sync
description: |
  note.com の「スキした記事」一覧から最大10件をAPI経由で取得し、
  Notion「摂取記録」DBに媒体=noteとして登録するスキル。
  「note-sync」と明示的に呼ばれた時のみ発火する。それ以外（「note記録」「ノート同期」等）では発火しない。
  note.comの仕様で /notes/liked は最新10件のみ返すため、定期的に呼ぶ運用が前提。
  日付は記録されないため、登録日（同期実行日）を「日付」にセットする。
  重複は note key（URLの `/n/<key>` 値）で全DB範囲チェック。
---

# note.com 「スキした記事」 → Notion 摂取記録DB 同期

note.com の「いいね（スキ）」を付けた記事を取得し、Notion摂取記録DBに「タイトル / URL / 媒体=note / 日付」で登録する。

## 起動条件

ユーザーが `note-sync` を**明示的に**指定した場合のみ発火する。

## 前提

- `playwright-cli` がインストール済み
- `jq` / `perl` / `curl` / `python3` 利用可能
- Notion API トークン: `~/.config/notion/sync-token`（integration「データ自動登録用」、chmod 600）
- 共通 Notion ヘルパー: `~/.claude/skills/_shared/notion/notion_api.py`
  - 重複チェックも登録もこのヘルパー（REST API）で行う。**Notion MCP は使わない**
- 摂取記録DB:
  - database_id: `2f3fe3f5-5f9a-8078-87d8-fa6baa3e9957`
  - 主要プロパティ: `タイトル`(title), `URL`(url), `媒体`(select), `日付`(date), `公開`(checkbox)
  - 媒体の選択肢名は **`note`**（小文字）
- ベースディレクトリ: `~/.claude/skills/note-sync/`

## note.com の制約（重要）

- `/notes/liked` ページも `/api/v1/notes/liked` も **最新10件のみ** 返す（page=2以降は空）
- いいねした日時は取得不可（記事の publish_at は出るが、自分のいいね日時は出ない）→ 登録 `日付` には**同期実行日**を入れる
- 多くいいねする日は、その日のうちに古いものが押し出される → 毎日呼ぶ運用が前提

---

## 全体フロー

### Step 1: ブラウザを開く

```bash
playwright-cli -s=note list
playwright-cli -s=note open --persistent --headed https://note.com/notes/liked
```

ログイン状態の確認:

```bash
playwright-cli -s=note --raw eval '
  fetch("/api/v2/current_user", {credentials:"include"}).then(r => r.status === 200 ? "ok" : "need_login")
'
```

`ok` ならそのまま進む。`need_login` または200以外なら「note.comにログインしてください」と伝えてユーザーのログイン完了を待つ。

### Step 2: いいね記事を取得（API直叩き）

`scripts/extract_likes.js` を `eval` で実行。スクリプトは `/api/v1/notes/liked?note_intro_only=true&page=1` をブラウザCookie付きで呼び出す:

```bash
SCRIPT=$(cat ~/.claude/skills/note-sync/scripts/extract_likes.js)
playwright-cli -s=note --raw eval "$SCRIPT" > /tmp/note_extract.json
jq -r '.' /tmp/note_extract.json > /tmp/note_extract_clean.json
jq '.stats' /tmp/note_extract_clean.json
```

戻り値: `{items: [{key, title, url, author}], stats: {total}}`

候補が空なら「いいねした記事はありませんでした」と報告して Step 6 へ。

### Step 3: DB既存keyを取得

共通ヘルパーの `query` で `媒体=note` を全件取得し、URL から note key（`/n/<key>`）を抽出する:

```bash
python3 ~/.claude/skills/_shared/notion/notion_api.py \
  query --database 2f3fe3f5-5f9a-8078-87d8-fa6baa3e9957 --media note --extract notekey \
  > /tmp/existing_note_keys.txt
```

内部でページネーションして全件取得し、ソート + ユニーク化済みの key を1行ずつ出力する。

### Step 4: 集合差分

```bash
jq -r '.items[].key' /tmp/note_extract_clean.json | sort > /tmp/note_cand_keys.txt
comm -23 /tmp/note_cand_keys.txt /tmp/existing_note_keys.txt > /tmp/note_new_keys.txt
comm -12 /tmp/note_cand_keys.txt /tmp/existing_note_keys.txt > /tmp/note_skip_keys.txt
```

### Step 5: 新規分を一括登録（共通ヘルパー / REST API）

新規 key に対応する候補を登録用 JSON に整形し、共通ヘルパー `create-pages` に渡す。
実行日は `date +%Y-%m-%d` で取得（note.com はいいね日時を出さないため同期実行日を使う）。

```bash
DATE=$(date +%Y-%m-%d)
jq --rawfile newkeys /tmp/note_new_keys.txt --arg date "$DATE" '
  ($newkeys | split("\n") | map(select(length > 0))) as $new
  | [ .items[] | select(.key | IN($new[]))
      | {"タイトル": .title, "URL": .url, "媒体": "note", "日付": $date, "公開": true} ]
' /tmp/note_extract_clean.json \
| python3 ~/.claude/skills/_shared/notion/notion_api.py create-pages \
    --parent-database 2f3fe3f5-5f9a-8078-87d8-fa6baa3e9957 \
    --schema '{"タイトル":"title","URL":"url","媒体":"select","日付":"date","公開":"checkbox"}'
```

- **媒体は `note`（小文字）**。**`公開` は常に `true`（真偽値）で固定**（MCP 時代の `"__YES__"` 文字列は不要）。
- ヘルパーは結果を `{created:[...], failed:[...]}` の JSON で返す。

### Step 6: 結果報告

```
完了:
- いいね取得: N件 / 登録: P件 / 重複スキップ: Q件
- 対象日: <同期実行日>
DB: https://www.notion.so/2f3fe3f55f9a807887d8fa6baa3e9957
```

新規登録した記事タイトルは箇条書きで列挙すると見やすい。

### Step 7: クリーンアップ

```bash
playwright-cli -s=note close
rm -f /tmp/note_extract.json /tmp/note_extract_clean.json /tmp/existing_note_keys.txt /tmp/note_cand_keys.txt /tmp/note_new_keys.txt /tmp/note_skip_keys.txt
```

---

## エラーハンドリング

| 状況 | 対応 |
| --- | --- |
| ログイン未済 | 「note.comにログインしてください」と伝えて待機 |
| API 401/403 | セッション失効。再ログインを依頼 |
| API 200だがnotes空 | 「いいね一覧が空です」と報告して終了 |
| 共通ヘルパー `query` 非ゼロ | Notionトークン未設定/失効/integration未共有(404) |
| `create-pages` 部分失敗（exit 3 / `failed` 配列） | 成功/失敗を分けて報告 |

---

## 設計上の判断

- **API直叩き（DOMスクレイピング不要）**: ブラウザはCookie保持専用、データ取得は `/api/v1/notes/liked` を fetch
- **重複は note key（URLの `/n/<key>`）で全範囲チェック**: 共通ヘルパー query + comm 差分パターン
- **日付は同期実行日**: note.comはいいね日時を出さない
- **登録も共通ヘルパー(REST API)**: Notion MCP は接続が不安定だったため API に一本化
- **playwright-cli セッション名は `note` 固定**: 永続プロファイルで2回目以降ログイン不要
- **媒体は `note`（小文字）**: DBスキーマで定義された選択肢名と一致させる
