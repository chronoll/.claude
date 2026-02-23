# Claude Code グローバル設定 改善計画

## Context

現在の `~/.claude/` 設定は最小限（CLAUDE.md に日本語指示のみ、Hook は Stop 通知のみ、スキル1つ、エージェントなし）。
公式ドキュメントのベストプラクティスに基づき、全プロジェクトで有用な汎用設定を網羅的に提案・実装する。

## 実装内容

### 1. 提案ドキュメントの作成
- `custom-docs/notes/global-settings-proposals.md` に全提案を記載
- カテゴリ別: CLAUDE.md / Skills / Agents / Hooks / Settings
- 各提案に優先度と実装コードを付与

### 2. ユーザー確認後に選択された設定を実装

## 対象ファイル
- `~/.claude/custom-docs/notes/global-settings-proposals.md`（新規: 提案ドキュメント）

## 検証
- ドキュメントの内容を確認し、具体的な設定コードが含まれていること
