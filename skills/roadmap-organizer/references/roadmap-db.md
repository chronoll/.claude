# RoadMap DB リファレンス

## 接続情報

### RoadMap DB
- DB URL: `https://www.notion.so/2e6fe3f55f9a80bd9da8db7f55e86b30`
- データソースURL: `collection://2e6fe3f5-5f9a-80a4-aaed-000b3720e289`

### 日報 DB
- DB URL: `https://www.notion.so/279fe3f55f9a80f99e95ef60549a6fd0`
- データソースURL: `collection://279fe3f5-5f9a-802e-a1ca-000b819426f5`

## RoadMap DBスキーマ

| プロパティ | 型 | 説明 |
|---|---|---|
| 名前 | title | 目標・タスクの内容 |
| 選択 | select | 時間軸。上位から: ゴール, 5年後, 3年後, 1年後, 半年後, 次回評価, 3ヶ月後, 今月, 今週, 今日 |
| タグ | multi_select | カテゴリ: 仕事・スキル, 発信, 資産運用, アウトプット, 美容・健康, タスク |
| 日付 | date | 対象期間（開始〜終了の範囲） |
| 済 | checkbox | 完了フラグ |
| 自己評価 | number | 0-100の達成度スコア |
| RoadMapとのリレーション | relation | 上位目標への紐付け（自己参照リレーション） |
| 最終更新日時 | last_edited_time | 自動記録 |

## 日報 DBスキーマ

| プロパティ | 型 | 用途 |
|---|---|---|
| 名前 | title | ページタイトル |
| 日付 | date | 日付 |
| 種類 | multi_select | 「振り返り」「週」「月」「日」のいずれか |

## 時間軸の階層ルール

「選択」プロパティの値は以下の順序で上位→下位を表す:

```
ゴール（最上位・最終到達点）
  └─ 5年後
       └─ 3年後
            └─ 1年後
                 └─ 半年後
                      └─ 次回評価
                           └─ 3ヶ月後
                                └─ 今月
                                     └─ 今週
                                          └─ 今日（最下位・直近のアクション）
```

「RoadMapとのリレーション」で上位目標と下位タスクが紐づけられている。
例えば「今週」の目標エントリが「今月」の目標エントリへのリレーションを持つ場合、
その週次目標は月次目標の下位タスクである。

## データ取得手順

### RoadMapエントリの取得: スクリプト方式（推奨）

`scripts/fetch_active_goals.sh` を実行する。
このスクリプトはNotion APIを直接叩き、全件取得 + ローカル日付フィルタで
「今日が日付範囲内にあるエントリ」を正確に抽出する。

```bash
NOTION_API_KEY="$NOTION_API_KEY" bash scripts/fetch_active_goals.sh [target_date]
```

- `NOTION_API_KEY` 環境変数が必須
- `target_date` 省略時は今日の日付
- 出力はJSON（タグごとにグループ化済み、時間軸順にソート済み）

出力JSON構造:
```json
{
  "target_date": "2026-03-28",
  "total_in_db": 115,
  "matching": 25,
  "by_tag": {
    "仕事・スキル": [
      {
        "id": "...", "title": "...", "start": "...", "end": "...",
        "select": "今週", "tags": [...], "done": false,
        "score": null, "relations": [...], "url": "..."
      }
    ]
  }
}
```

各エントリのページ本文（振り返りメモ等）が必要な場合は、
JSONの `id` を使って `notion-fetch` で個別に取得する。

### 今日の日記の取得

1. `notion-search` で日報データソースから検索
   - データソース: `collection://279fe3f5-5f9a-802e-a1ca-000b819426f5`
   - 今日の日付で検索
2. `notion-fetch` で候補ページを取得
   - 「種類」に「日」を含むエントリを対象
   - 今日の日付を優先、なければ直近
