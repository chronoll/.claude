---
name: podcasts-sync
description: |
  Apple Podcastsの「最近再生した項目」からエピソードを取得し（完聴・未完聴を問わない）、
  Notion「摂取記録」DBに媒体=Podcastとして登録するスキル。
  「podcasts-sync」と明示的に呼ばれた時のみ発火する。
  「Podcast記録」「ポッドキャスト記録」のような一般的な依頼では発火しない。
  Apple Podcasts Webは「最近再生」を**最大10件**しか出さないため、定期的に呼ぶ運用が前提。
  視聴日は記録されないため、登録日（同期実行日）を「日付」にセットする。
  重複は episode ID（URLの `?i=` 値）で全DB範囲チェック。
---

# Apple Podcasts 「最近再生」 → Notion 摂取記録DB 同期

Apple Podcasts ホームページの「最近再生した項目」セクションをplaywright-cliで読み取り、
表示されたエピソードを完聴・未完聴問わずNotion摂取記録DBに「タイトル / URL / 媒体=Podcast / 日付」で登録する。

## 起動条件

ユーザーが `podcasts-sync` を**明示的に**指定した場合のみ発火する。

## 前提

- `playwright-cli` がインストール済み
- `jq` / `perl` / `curl` / `python3` 利用可能
- Notion API トークン: `~/.config/notion/sync-token`（integration「データ自動登録用」、chmod 600）
- 共通 Notion ヘルパー: `~/.claude/skills/_shared/notion/notion_api.py`
  - 重複チェックも登録もこのヘルパー（REST API）で行う。**Notion MCP は使わない**
- 摂取記録DB:
  - database_id: `2f3fe3f5-5f9a-8078-87d8-fa6baa3e9957`
  - 主要プロパティ: `タイトル`(title), `URL`(url), `媒体`(select), `日付`(date), `公開`(checkbox)
- ベースディレクトリ: `~/.claude/skills/podcasts-sync/`

## Apple Podcasts Webの制約（重要）

- 「最近再生した項目」は**最大10件**まで
- 視聴日は**取得不可**（公開日しか出ない）→ 登録の `日付` には**同期実行日**を入れる
- 1日に10件以上聴くと、その日のうちに古いものが押し出される → 毎日呼ぶ運用が前提

---

## 全体フロー

### Step 1: ブラウザを開く

```bash
playwright-cli -s=podcasts list
playwright-cli -s=podcasts open --persistent --headed https://podcasts.apple.com/jp/home
playwright-cli -s=podcasts --raw eval "document.body.innerText.includes('サインイン') && !document.body.innerText.includes('サインアウト')"
```

サインインが必要なら「Apple IDでサインインしてください（2FA含めて完了させてください）」と伝えてユーザーのログイン完了を待つ。`--persistent` で次回以降は不要。

### Step 2: エピソード抽出

`scripts/extract_recents.js` を `eval` で実行:

```bash
SCRIPT=$(cat ~/.claude/skills/podcasts-sync/scripts/extract_recents.js)
playwright-cli -s=podcasts --raw eval "$SCRIPT" > /tmp/podcasts_extract.json
```

スクリプトは:
- 「最近再生した項目」セクションを特定
- 右矢印（`shelf-button-right`）を disabled になるまでクリックして全10件をロード
- 各 lockup container をスキャン（**完聴・未完聴を問わず全件を候補にする**）
- **完聴判定（統計用）**: `[data-testid="episode-duration"]` が**無い**ものを完聴扱い（"残り N 分" の表示が消えているため）。登録可否には影響しない
- URLから `episodeId`（`?i=` の値）と `showId`（`/id` の値）を抽出
- 戻り値: `{ items: [{episodeId, showId, url, title, completed}], stats: {total, completed, incomplete} }`

戻り値はJSON文字列としてエスケープされて返るので、`jq -r .` でアンエスケープしてから処理する:

```bash
jq -r '.' /tmp/podcasts_extract.json > /tmp/podcasts_extract_clean.json
jq '.stats' /tmp/podcasts_extract_clean.json   # total/completed/incomplete を確認
```

候補が空（`items` が空）なら「最近再生したエピソードはありませんでした」と報告して Step 6 へ。

### Step 3: DB既存IDを取得

共通ヘルパーの `query` で `媒体=Podcast` を全件取得し、URL から episode ID（`?i=` の値）を抽出する:

```bash
python3 ~/.claude/skills/_shared/notion/notion_api.py \
  query --database 2f3fe3f5-5f9a-8078-87d8-fa6baa3e9957 --media Podcast --extract episode \
  > /tmp/existing_pod_ids.txt
```

内部でページネーションして全件取得し、ソート + ユニーク化済みの ID を1行ずつ出力する。

### Step 4: 集合差分

```bash
jq -r '.items[].episodeId' /tmp/podcasts_extract_clean.json | sort > /tmp/pod_cand_ids.txt
comm -23 /tmp/pod_cand_ids.txt /tmp/existing_pod_ids.txt > /tmp/pod_new_ids.txt
comm -12 /tmp/pod_cand_ids.txt /tmp/existing_pod_ids.txt > /tmp/pod_skip_ids.txt
```

### Step 5: 新規分を一括登録（共通ヘルパー / REST API）

新規 episode ID に対応する候補を登録用 JSON に整形し、共通ヘルパー `create-pages` に渡す。
日付は `date +%Y-%m-%d` で取得した同期実行日を使う（Apple は視聴日を出さないため）。

```bash
DATE=$(date +%Y-%m-%d)
jq --rawfile newids /tmp/pod_new_ids.txt --arg date "$DATE" '
  ($newids | split("\n") | map(select(length > 0))) as $new
  | [ .items[] | select(.episodeId | IN($new[]))
      | {"タイトル": .title, "URL": .url, "媒体": "Podcast", "日付": $date, "公開": true} ]
' /tmp/podcasts_extract_clean.json \
| python3 ~/.claude/skills/_shared/notion/notion_api.py create-pages \
    --parent-database 2f3fe3f5-5f9a-8078-87d8-fa6baa3e9957 \
    --schema '{"タイトル":"title","URL":"url","媒体":"select","日付":"date","公開":"checkbox"}'
```

- **`公開` は常に `true`（真偽値）で固定する**（ユーザー指定）。MCP 時代の `"__YES__"` 文字列は不要。
- ヘルパーは結果を `{created:[...], failed:[...]}` の JSON で返す。

### Step 6: 結果報告

```
完了:
- 表示総数: M件（完聴: N件 / 未完聴: K件、いずれも登録対象）
- 登録: P件 / 重複スキップ: Q件
DB: https://www.notion.so/2f3fe3f55f9a807887d8fa6baa3e9957
```

新規登録したエピソードタイトルは箇条書きで列挙すると見やすい。

### Step 7: クリーンアップ

```bash
playwright-cli -s=podcasts close
rm -f /tmp/podcasts_extract.json /tmp/podcasts_extract_clean.json /tmp/existing_pod_ids.txt /tmp/pod_cand_ids.txt /tmp/pod_new_ids.txt /tmp/pod_skip_ids.txt
```

---

## エラーハンドリング

| 状況 | 対応 |
| --- | --- |
| サインイン画面が出ている | 「Apple IDでサインインしてください（2FA含む）」と伝えて待機 |
| 「最近再生した項目」セクションが見つからない | 視聴履歴がまだ無い可能性。「セクション未検出」と報告 |
| 候補件数 0 | 「最近再生したエピソードはありません」と報告して終了 |
| 共通ヘルパー `query` 非ゼロ | トークン未設定/失効/integration未共有(404)。エラー内容を伝える |
| `create-pages` 部分失敗（exit 3 / `failed` 配列） | 成功/失敗を分けて報告 |

---

## 設計上の判断

- **完聴・未完聴を問わず登録**: ユーザー指定（2026-07-08変更）。以前は完聴のみだったが、視聴中のものも記録対象に含める。未完聴で登録済みのものは episode ID の重複チェックにより完聴後も二重登録されない
- **完聴判定は `episode-duration` 要素の有無**: 統計（完聴/未完聴の内訳報告）にのみ使用。progress.value/max ratio より単純で確実（Apple側の表示ロジックに乗る）
- **重複は episode ID で全範囲チェック**: 共通ヘルパー query + comm 差分（YouTube版と同じパターン）
- **日付は同期実行日**: Apple Webは視聴日を出さない。代替として「Notionに記録した日」を使う
- **登録も共通ヘルパー(REST API)**: Notion MCP は接続が不安定だったため API に一本化
- **playwright-cli セッション名は `podcasts` 固定**: 永続プロファイルで2回目以降ログイン不要
