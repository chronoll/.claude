---
name: media-sync
description: |
  YouTube / Apple Podcasts / note.com / ヘルシカ&InBody の4つの日次同期スキルを並列実行する統合スキル。
  「media-sync」と明示的に呼ばれた時のみ発火する。それ以外の一般的な依頼では発火しない。
  内部的に youtube-sync / podcasts-sync / note-sync / healthika-sync を Agent tool で並列起動し、結果を集計してレポートする。
  各サブスキルの仕様（対象範囲・重複チェック・媒体）はそれぞれのSKILL.mdに従う。
---

# media-sync: 4つの日次同期を並列実行

`youtube-sync` / `podcasts-sync` / `note-sync` / `healthika-sync` を **同時に並列実行** する統合スキル。
（名称は media-sync ですが、健康データ同期もまとめて扱う1日の同期スキルとして機能します）

## 起動条件

ユーザーが `media-sync` を**明示的に**指定した場合のみ発火する。

## 前提

各サブスキルが正常動作する状態であること（playwright-cli セッションのログイン保持、Notionトークン設定済み、等）。

---

## 実行手順

**1メッセージ内で 3つの Agent tool を並列起動する**。これにより3つの sync が同時並行で動く。

### Agent 1: youtube-sync

- subagent_type: `general-purpose`
- description: "YouTube history sync"
- prompt:

```
~/.claude/skills/youtube-sync/SKILL.md を読んで、その手順に従って youtube-sync を実行してください。

- 対象日は今日（指定なしのデフォルト）
- 完了後、登録件数・重複スキップ件数・新規登録した動画タイトル一覧を簡潔に報告してください
- ブラウザは終了させて、一時ファイルもクリーンアップしてから終了
- 200字以内で結果サマリだけ返答すること
```

### Agent 2: podcasts-sync

- subagent_type: `general-purpose`
- description: "Apple Podcasts sync"
- prompt:

```
~/.claude/skills/podcasts-sync/SKILL.md を読んで、その手順に従って podcasts-sync を実行してください。

- 完聴・未完聴を問わず「最近再生した項目」の全件を登録対象とする
- 完了後、表示総数（完聴/未完聴の内訳）・登録件数・重複スキップ件数・新規登録したエピソードタイトル一覧を簡潔に報告
- ブラウザは終了させて、一時ファイルもクリーンアップしてから終了
- 200字以内で結果サマリだけ返答すること
```

### Agent 3: note-sync

- subagent_type: `general-purpose`
- description: "note.com likes sync"
- prompt:

```
~/.claude/skills/note-sync/SKILL.md を読んで、その手順に従って note-sync を実行してください。

- 完了後、取得件数・登録件数・重複スキップ件数・新規登録した記事タイトル一覧を簡潔に報告
- ブラウザは終了させて、一時ファイルもクリーンアップしてから終了
- 200字以内で結果サマリだけ返答すること
```

### Agent 4: healthika-sync

- subagent_type: `general-purpose`
- description: "Healthika & InBody sync"
- prompt:

```
~/.claude/skills/healthika-sync/SKILL.md を読んで、その手順に従って healthika-sync を実行してください。

- 対象日は今日（指定なし）
- ヘルシカ（食事管理）と InBody（体組成）の両方を順番に処理
- 完了後、各DBへの登録件数・スクリーンショット未検出時はその旨を簡潔に報告
- 200字以内で結果サマリだけ返答すること
```

### 注意点

- **4つのAgent tool callを必ず1メッセージにまとめる**（並列実行のため）
- 各サブエージェントは独立コンテキストで動作するため、お互いに干渉しない
- 各サブスキルは `playwright-cli` のセッション名が異なるため（`youtube` / `podcasts` / `note`）、ブラウザも並行起動して問題なし
- healthika-sync はブラウザを使わずOCR処理のみのため、他3つと完全独立

---

## 結果集計

4つのAgentが完了したら、各々の結果を統合して以下のフォーマットで報告:

```
media-sync 完了

📺 YouTube: <登録N件 / スキップM件>
🎙️  Podcasts: <表示X件中、登録P件 / スキップQ件>
📝 note: <取得Y件中、登録R件 / スキップS件>
🍱 ヘルシカ: <栄養データ登録の有無>
⚖️  InBody: <体組成データ登録の有無>

摂取記録DB: https://www.notion.so/2f3fe3f55f9a807887d8fa6baa3e9957
```

新規登録したアイテムのタイトル一覧は、サービス別に箇条書きで列挙する。

---

## エラーハンドリング

- **サブエージェントの一部が失敗** → 失敗したサービス名を明示しつつ、成功したものは結果を出す
- **すべて失敗** → エラー内容をまとめて報告

ログイン期限切れ等で1つだけ失敗するケースが多いので、部分成功は許容する。

---

## 設計上の判断

- **オーケストレータはAgent並列起動方式**: 既存の3つのSKILL.mdをそのまま活用、変更不要
- **サブエージェントは独立コンテキスト**: 各々のメイン処理結果のみが上位に返るため、コンテキスト圧迫が最小
- **playwright-cliセッション名が異なる**: 並列起動でも干渉なし
- **トリガーは明示呼び出しのみ**: 誤発火防止のため広範な発火条件は設定しない
