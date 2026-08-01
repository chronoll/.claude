---
name: healthika-sync
description: |
  Notionに保存された健康管理アプリのスクリーンショットからOCRでデータを抽出し、対応するNotionデータベースに自動転記する統合スキル。
  以下の2つのデータソースを1回の呼び出しで順番に処理する:
  1. ヘルシカ（食事管理アプリ） → 食事管理DB
  2. InBody（体組成計） → 体組成などDB
  「ヘルシカ」「食事記録」「栄養データを転記」「食事管理に入れて」「今日の食事を記録して」「ヘルシカから取り込んで」「食事データを同期して」
  「inbody同期」「InBodyデータを転記」「体組成データを記録して」「今日のデータを同期して」「健康データを取り込んで」など、
  ヘルシカやInBodyの画像データをNotionに反映させたいという意図が感じられたら、このスキルを使うこと。
  片方だけの処理でも、両方まとめての処理でも、このスキルで対応する。
  日付指定がある場合はその日付、なければ本日分を処理する。
---

# 健康データ → Notion DB 自動転記

ヘルシカ（食事管理）とInBody（体組成）のスクリーンショットからOCRでデータを読み取り、対応するNotionデータベースに挿入する統合スキル。

## 前提条件

- `tesseract` + 日本語言語パック（`tesseract-lang`）がインストール済みであること
- `curl` / `jq` / `python3` が利用可能であること
- Notion API トークン: `~/.config/notion/sync-token`（integration「データ自動登録用」、chmod 600）
  - この integration がヘルシカ・食事管理・InBody・体組成の各DBに共有されていること
- 共通 Notion ヘルパー: `~/.claude/skills/_shared/notion/notion_api.py`
  - 検索・画像URL抽出・登録の全てをこのヘルパー（REST API）で行う。**Notion MCP は使わない**
  - MCP はセッションによって切断され不安定だったため、API に一本化している
- 画像の一時保存先: `~/Repos/Private/sandbox/tmp/`

起動時に `which tesseract` で確認し、未インストールなら `brew install tesseract tesseract-lang` を案内する。

## 全体フロー

1. **日付の決定** — ユーザーの指定があればその日付、なければ本日（システム日付）を使用する
2. **ヘルシカ処理** — Part A を実行
3. **InBody処理** — Part B を実行
4. **最終報告** — 両方の結果をまとめてユーザーに報告

ユーザーが片方だけを指定した場合（例:「ヘルシカだけ同期して」）は、指定された方のみ実行する。
特に指定がなければ両方を順番に処理する。

---

## Part A: ヘルシカ → 食事管理DB

### A-1: ヘルシカDBからページを取得

対象データベース（ヘルシカ読み取り元）: database_id `329fe3f5-5f9a-8068-a866-e734a99ef488`

共通ヘルパーの `query-by-date` で、作成日時（JST）が対象日付のページIDを取得する:

```bash
python3 ~/.claude/skills/_shared/notion/notion_api.py \
  query-by-date --database 329fe3f5-5f9a-8068-a866-e734a99ef488 --date {対象日付}
```

- 出力は新しい順のページID（1行1件）。複数返ったら先頭（最新）の1件を対象とする
- 出力が0件なら、ユーザーに「指定日のヘルシカデータが見つかりません」と報告し、Part Bへ進む

### A-2: 画像URLを抽出

共通ヘルパーの `page-images` で、ページ内の画像ブロックから画像URLを抽出する:

```bash
python3 ~/.claude/skills/_shared/notion/notion_api.py page-images {ページID} --limit 1
```

- ヘルシカのページは栄養サマリ画像1枚。出力された先頭URLを使う
- 出力が空なら、ユーザーに報告してPart Bへ進む
- S3署名付きURLの有効期限は1時間。取得後すぐに次のステップ（ダウンロード）へ進むこと

### A-3: OCR + パース（サブエージェントに委譲）

以下の情報をサブエージェント（Agent tool）に渡す:

```
以下の手順で画像から栄養データを抽出してください。

1. 画像のダウンロード
   - URL: {画像URL}
   - 保存先: ~/Repos/Private/sandbox/tmp/healthika_{日付}.jpg
   - mkdir -p ~/Repos/Private/sandbox/tmp/ でディレクトリを作成
   - curl -s -o で保存し、-w "%{http_code}" でHTTPステータスコードが200であることを確認

2. OCR実行
   - コマンド: cd ~/Repos/Private/sandbox/tmp && tesseract healthika_{日付}.jpg healthika_{日付}_output -l jpn
   - 出力ファイル: ~/Repos/Private/sandbox/tmp/healthika_{日付}_output.txt

3. OCR結果のパース
   - 出力テキストから以下の数値を抽出してください:
     - 摂取カロリー（kcal） → 総合カロリー
     - 炭水化物（g）
     - 脂質（g）
     - たんぱく質（g） → タンパク質
     - 食物繊維（g）
   - 数値は小数点第1位まで
   - OCRの誤認識（例: 「。」→「.」、全角数字→半角）を補正すること

最終的に、以下のJSON形式で結果を返してください:
{
  "総合カロリー": 数値,
  "炭水化物": 数値,
  "脂質": 数値,
  "タンパク質": 数値,
  "食物繊維": 数値
}

パースに失敗した項目がある場合は null にしてください。
```

サブエージェントの結果を受け取ったら、null の項目がないか確認する。null がある場合はユーザーに確認を取る。

### A-4: 食事管理DBに挿入

対象データベース（書き込み先）: database_id `2cffe3f5-5f9a-8046-81e1-daac84ae8aff`

OCR結果を素のキー/値 JSON にして、共通ヘルパー `create-pages` に渡す:

```bash
echo '[{
  "備考": "",
  "食事日": "{対象日付 YYYY-MM-DD}",
  "総合カロリー": {総合カロリー},
  "炭水化物": {炭水化物},
  "脂質": {脂質},
  "タンパク質": {タンパク質},
  "食物繊維": {食物繊維}
}]' | python3 ~/.claude/skills/_shared/notion/notion_api.py create-pages \
    --parent-database 2cffe3f5-5f9a-8046-81e1-daac84ae8aff \
    --schema '{"備考":"title","食事日":"date","総合カロリー":"number","炭水化物":"number","脂質":"number","タンパク質":"number","食物繊維":"number"}'
```

- `備考` は title プロパティだが、日次合計は空タイトル（`""`）でよい。
- `食事日` は日付のみ（`YYYY-MM-DD`）。
- 「選択」（朝食/昼食/夕食/運動）や formula 列（C / F / P / 食事-運動）は日次合計には不要なので設定しない（formula は自動計算）。

---

## Part B: InBody → 体組成などDB

InBodyの測定は3日に1回程度。該当日のデータがなければ正常終了（エラーではない）。

### B-1: InBodyDBからページを取得

対象データベース（InBody読み取り元）: database_id `32bfe3f5-5f9a-805b-aec6-ed3a5b76cadf`

このDBのページはタイトルが空で画像のみのため、検索ではなく作成日時で照合する。
共通ヘルパーの `query-by-date` で、作成日時（JST）が対象日付のページIDを取得する:

```bash
python3 ~/.claude/skills/_shared/notion/notion_api.py \
  query-by-date --database 32bfe3f5-5f9a-805b-aec6-ed3a5b76cadf --date {対象日付}
```

- ページIDが返れば次のステップへ進む（複数返ったら先頭=最新の1件を使用）
- **出力が空の場合は、該当日のInBodyデータなしとみなしスキップする**
  - ユーザーへは「InBody: 該当日のデータなし（スキップ）」と軽く報告する
  - InBodyが見つからなくてもエラーにしない。これは正常な動作（3日に1回程度の測定のため）

### B-2: 画像URLを抽出

共通ヘルパーの `page-images` で、ページ内の画像ブロックから画像URLを**2つ**抽出する:

```bash
python3 ~/.claude/skills/_shared/notion/notion_api.py page-images {ページID} --limit 2
```

  - 画像1: 体重・筋肉量・体脂肪量が表示された画面
  - 画像2: 体脂肪率・骨格筋量・内臓脂肪レベル・基礎代謝量が表示された画面
- S3署名付きURLの有効期限は1時間。取得後すぐに次のステップ（ダウンロード）へ進むこと

### B-3: OCR + パース（サブエージェントに委譲）

以下の情報をサブエージェント（Agent tool）に渡す:

```
以下の2枚のInBody測定結果画像からOCRで体組成データを抽出してください。

1. 画像のダウンロード
   - mkdir -p ~/Repos/Private/sandbox/tmp/ でディレクトリを作成
   - 画像1 URL: {画像1URL}
     保存先: ~/Repos/Private/sandbox/tmp/inbody_1.png
   - 画像2 URL: {画像2URL}
     保存先: ~/Repos/Private/sandbox/tmp/inbody_2.png
   - curl -s -o で保存し、-w "%{http_code}" でHTTPステータスコードが200であることを確認

2. OCR実行（両方の画像に対して）
   - cd ~/Repos/Private/sandbox/tmp && tesseract inbody_1.png inbody_1_output -l jpn
   - cd ~/Repos/Private/sandbox/tmp && tesseract inbody_2.png inbody_2_output -l jpn

3. OCR結果のパース
   2枚の画像を合わせて、以下の項目を抽出してください:
   - 測定日時（画像上部に「YYYY年M月D日（曜）HH:MM」形式で表示されている）
   - 体重（kg）
   - 骨格筋量（kg）
   - 筋肉量（kg）
   - 体脂肪量（kg）
   - 体脂肪率（%）
   - 内臓脂肪レベル（小数点第1位まで）
   - 基礎代謝量（kcal、整数）

   OCRの誤認識（「。」→「.」、全角数字→半角、「O」→「0」など）を補正すること。
   数値は小数点第1位まで（基礎代謝量は整数）。

最終的に、以下のJSON形式で結果を返してください:
{
  "測定日時": "YYYY-MM-DDTHH:MM:00+09:00",
  "体重": 数値,
  "骨格筋量": 数値,
  "筋肉量": 数値,
  "体脂肪量": 数値,
  "体脂肪率": 数値,
  "内臓脂肪レベル": 数値,
  "基礎代謝量": 数値
}

パースに失敗した項目がある場合は null にしてください。
```

サブエージェントの結果を受け取ったら、null の項目がないか確認する。null がある場合はユーザーに確認を取る。

### B-4: 体組成などDBに挿入

対象データベース（書き込み先）: database_id `2e5fe3f5-5f9a-808f-a3f6-c6e85ff4f245`

OCR結果を素のキー/値 JSON にして、共通ヘルパー `create-pages` に渡す:

```bash
echo '[{
  "備考": "",
  "測定日": "{測定日時 YYYY-MM-DDTHH:MM:00+09:00}",
  "体重": {体重},
  "骨格筋量": {骨格筋量},
  "筋肉量": {筋肉量},
  "体脂肪量": {体脂肪量},
  "体脂肪率": {体脂肪率},
  "内臓脂肪レベル": {内臓脂肪レベル},
  "基礎代謝量": {基礎代謝量}
}]' | python3 ~/.claude/skills/_shared/notion/notion_api.py create-pages \
    --parent-database 2e5fe3f5-5f9a-808f-a3f6-c6e85ff4f245 \
    --schema '{"備考":"title","測定日":"datetime","体重":"number","骨格筋量":"number","筋肉量":"number","体脂肪量":"number","体脂肪率":"number","内臓脂肪レベル":"number","基礎代謝量":"number"}'
```

- `備考` は title プロパティだが空（`""`）でよい。`測定日` は時刻付き（`YYYY-MM-DDTHH:MM:00+09:00`）。
- お腹周り・ヒップ・太もも直径はInBody画像に含まれないため設定しない。

---

## 完了報告

すべての処理が完了したら、以下の形式でまとめて報告する:

```
## ヘルシカ → 食事管理DB ({日付})

| 項目 | 値 |
|------|-----|
| 総合カロリー | xxx kcal |
| 炭水化物 | xxx g |
| 脂質 | xxx g |
| タンパク質 | xxx g |
| 食物繊維 | xxx g |

## InBody → 体組成などDB ({日付})

| 項目 | 値 |
|------|-----|
| 体重 | xxx kg |
| 骨格筋量 | xxx kg |
| 筋肉量 | xxx kg |
| 体脂肪量 | xxx kg |
| 体脂肪率 | xxx % |
| 内臓脂肪レベル | xxx |
| 基礎代謝量 | xxx kcal |
```

片方のみ処理した場合は該当部分のみ表示する。
InBodyデータがなかった場合は「InBody: 該当日のデータなし（スキップ）」と1行で報告する。
