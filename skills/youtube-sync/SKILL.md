---
name: youtube-sync
description: |
  YouTubeの再生履歴ページから指定日（デフォルトは今日）に視聴した動画を取得し、
  Notion「摂取記録」DBに媒体=Youtubeとして登録するスキル。
  「youtube-sync」と明示的に呼ばれた時のみ発火する。それ以外（一般的な「YouTube記録して」等）では発火しない。
  日付指定なしなら今日、「昨日」「2026-04-30」「昨日と今日」のような複数日や範囲指定にも対応する。
  既にDBに同じURLで登録済みの動画はスキップする（全日付で一意・video ID基準）。Shorts動画は登録しない。
---

# YouTube履歴 → Notion 摂取記録DB 同期

YouTube再生履歴ページを `playwright-cli` で開いて指定日の動画を抽出し、
Notion摂取記録DBに「タイトル / URL / 媒体=Youtube / 日付」で登録する。
Shortsは除外し、video ID基準でURL重複（全日付）はスキップする。

## 起動条件

ユーザーが `youtube-sync` を**明示的に**指定した場合のみ発火すること。
「YouTubeを記録して」「動画ログ取って」のような一般的な依頼では発火しない。

## 前提

- `playwright-cli` がインストール済み
- `jq` / `perl` / `curl` / `python3` が利用可能（macOS標準）
- Notion API トークン: `~/.config/notion/sync-token`（integration「データ自動登録用」、chmod 600）
  - この integration が「摂取記録」DB に共有されていること
- 共通 Notion ヘルパー: `~/.claude/skills/_shared/notion/notion_api.py`
  - 重複チェックも登録もこのヘルパー（REST API）で行う。**Notion MCP は使わない**
  - MCP はセッションによって切断され不安定だったため、API に一本化している
- 摂取記録DB:
  - database_id: `2f3fe3f5-5f9a-8078-87d8-fa6baa3e9957`
  - 主要プロパティ: `タイトル`(title), `URL`(url), `媒体`(select), `日付`(date), `公開`(checkbox)
- ベースディレクトリ: `~/.claude/skills/youtube-sync/`

---

## 全体フロー

### Step 1: 対象日の決定

ユーザーの指示から **対象日（YYYY-MM-DD のISO配列）** を決定する。今日の日付は `date +%Y-%m-%d` で取得する。

| ユーザー指示 | targetDates 例 |
| --- | --- |
| 指定なし | `["<今日>"]` |
| 「昨日」 | `["<昨日>"]` |
| 「昨日と今日」 | `["<昨日>", "<今日>"]` |
| 「2026-04-30」 | `["2026-04-30"]` |
| 「先週」（月-日） | 7日分の配列 |

範囲が3日以上になる場合、視聴量によってはYouTube履歴ページのスクロールが必要になる点に注意（Step 3-1）。

### Step 2: ブラウザを開く

```bash
playwright-cli -s=youtube list                              # 状態確認
playwright-cli -s=youtube open --persistent --headed https://www.youtube.com/feed/history
playwright-cli -s=youtube --raw eval "document.title"       # ログイン確認
```

`--persistent` でログイン状態を保存。`--headed` を必ず付ける（不可視モードはユーザーがログインできないため）。

ページタイトルに `再生履歴` または `Watch history` が含まれなければ「Googleにログインしてください」と伝え、ログイン完了の合図を待つ。

### Step 3: 履歴データの抽出

#### 3-1. 必要に応じてスクロール

`targetDates` の中で最も古い日付のセクションが描画されるまで:

```bash
playwright-cli -s=youtube --raw eval "
(async () => {
  let prev = 0;
  for (let i = 0; i < 20; i++) {
    window.scrollTo(0, document.body.scrollHeight);
    await new Promise(r => setTimeout(r, 800));
    if (document.body.scrollHeight === prev) break;
    prev = document.body.scrollHeight;
  }
  return 'done';
})()
"
```

「今日」「昨日」だけならスクロール不要。

#### 3-2. 動画リスト抽出

`scripts/extract_history.js` をテンプレートとして使う。`__TARGET_DATES_JSON__` をJSON文字列に置換:

```bash
SCRIPT=$(sed 's|__TARGET_DATES_JSON__|["2026-05-04"]|' \
  ~/.claude/skills/youtube-sync/scripts/extract_history.js)
playwright-cli -s=youtube --raw eval "$SCRIPT"
```

スクリプトの責務:
- 各 `ytd-item-section-renderer` のヘッダーを正規化（「今日」/「昨日」/「火曜日」/「4月25日」/「2026-04-25」を全てISO日付に）
- `targetDates` に一致するセクションだけを処理
- 内部の `a[href*="/watch"]` から video ID を抽出（Shorts は除外）
- video ID 単位でユニーク化、最初に見つかった非タイムスタンプのテキストをタイトルとする
- 戻り値: `{videos: [{id, url, title, watchedDate}], sections: [{header, normalized, matched}], targetDates}`

### Step 4: 重複チェック（Notion REST API + 集合差分）

候補が空なら「対象日に視聴した動画はありませんでした」と報告して Step 7 へ。

#### 4-1. DB既存IDを取得

共通ヘルパーの `query` を使う。`媒体=Youtube` で全件取得し、URL から video ID を抽出する:

```bash
python3 ~/.claude/skills/_shared/notion/notion_api.py \
  query --database 2f3fe3f5-5f9a-8078-87d8-fa6baa3e9957 --media Youtube --extract youtube \
  > /tmp/existing_yt_ids.txt
```

`--extract youtube` は URL から video ID（11文字）を抽出する（`watch?v=`, `youtu.be/`, `shorts/`, `embed/`, `live/` の各フォーマットに対応）。内部でページネーションして全件取得し、ソート + ユニーク化済みの ID を1行ずつ出力する。

#### 4-2. 候補IDと差分を取る

候補のIDをファイルに書き出し、`comm` で集合差分:

```bash
# 候補IDをソートして書き出し（candidate JSON から）
echo "$CANDIDATE_JSON" | jq -r '.[].id' | sort > /tmp/cand_ids.txt

# 新規 (cand - existing)
comm -23 /tmp/cand_ids.txt /tmp/existing_yt_ids.txt > /tmp/new_ids.txt

# スキップ (cand ∩ existing)
comm -12 /tmp/cand_ids.txt /tmp/existing_yt_ids.txt > /tmp/skip_ids.txt
```

#### なぜこの方式か

`媒体=Youtube` の厳密フィルタ + ページネーションで全件取得し、video ID 単位で集合差分を取る。
ローカル比較は `comm`（ソート済み2ファイルの集合演算）で瞬時。
コンテキストには `wc -l` の数値だけ載せれば、URL そのものを展開する必要はない。

注: trash済み（archived）レコードはAPIから返らないため、自動的に除外される。
trashから復元したレコードは次回再取得時に既存扱いになる。

### Step 5: 新規分を一括登録（共通ヘルパー / REST API）

`/tmp/new_ids.txt` のIDに対応する候補を登録用 JSON 配列に整形し、共通ヘルパー `create-pages` に渡す。
各要素はプロパティ名そのままの素の値でよい（ヘルパーが `--schema` に従って Notion 形式へ変換する）。

```bash
# 候補JSON（$CANDIDATE_JSON）から new_ids.txt のIDだけを選び、登録用に整形して投入
jq --rawfile newids /tmp/new_ids.txt '
  ($newids | split("\n") | map(select(length > 0))) as $new
  | [ .[] | select(.id | IN($new[]))
      | {"タイトル": .title, "URL": .url, "媒体": "Youtube", "日付": .watchedDate, "公開": true} ]
' <<< "$CANDIDATE_JSON" \
| python3 ~/.claude/skills/_shared/notion/notion_api.py create-pages \
    --parent-database 2f3fe3f5-5f9a-8078-87d8-fa6baa3e9957 \
    --schema '{"タイトル":"title","URL":"url","媒体":"select","日付":"date","公開":"checkbox"}'
```

- `--parent-database` に摂取記録DBの database_id を渡す。
- **`公開` は常に `true`（真偽値）で固定する**（ユーザー指定）。REST API の checkbox は boolean で渡す（MCP 時代の `"__YES__"` 文字列は不要）。
- ヘルパーは結果を `{created:[...], failed:[...]}` の JSON で返し、件数サマリを stderr に出す。1件ずつ POST するため100件超でもそのまま渡せる。失敗があれば exit 3。

### Step 6: 結果報告

```
完了:
- 登録: N件
- 重複スキップ: M件
- 対象日: [...]
DB: https://www.notion.so/2f3fe3f55f9a807887d8fa6baa3e9957
```

新規登録した動画タイトルを箇条書きで列挙すると見やすい。

### Step 7: クリーンアップ

```bash
playwright-cli -s=youtube close
rm -f /tmp/existing_yt_ids.txt /tmp/cand_ids.txt /tmp/new_ids.txt /tmp/skip_ids.txt
```

永続プロファイルなのでログイン状態は保持される。

---

## エラーハンドリング

| 状況 | 対応 |
| --- | --- |
| ページタイトルが「再生履歴」を含まない | 「Googleにログインしてください」と伝えて待機 |
| 対象日のセクションが `sections` に存在するが空 | その日視聴なし。「対象日に視聴履歴なし」と報告 |
| 対象日のセクションがそもそも `sections` に無い | スクロール不足の可能性。Step 3-1 を再実行 |
| 共通ヘルパー `query` が non-zero 終了 | トークン未設定/失効/integration未共有(404)。エラーメッセージをユーザーに伝える |
| `create-pages` が部分失敗（exit 3 / `failed` 配列） | 成功/失敗を分けて報告 |

---

## 設計上の判断

- **重複チェックも登録も共通ヘルパー(REST API)に一本化**: Notion MCP はセッションによって切断され不安定だったため。REST API なら `媒体` の厳密フィルタも冪等な登録も確実に行える
- **共通ヘルパー `_shared/notion/notion_api.py` を youtube/podcasts/note/healthika で共用**: 重複コードを避け、トークンや API バージョンの変更点を一箇所に集約する
- **video ID（11文字）で照合**: 既存DB に `youtu.be/`, `&si=`, `&pp=` 付きURLが混在しても破綻しない
- **Shortsは extract 段階で除外**: ユーザー指定通り、登録対象外
- **archive されたレコードは「未登録」扱い**: REST API がそもそも返さないため自然にこの挙動になる
- **playwright-cli セッション名は `youtube` 固定**: 永続プロファイルを使い回す
