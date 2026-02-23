# Claude Code グローバル設定 提案一覧

> 作成日: 2026/02/24
> 目的: `~/.claude/` に追加する汎用的なグローバル設定の提案
> 使い方: 各提案を確認し、採用するものを選択 → 実装

---

## 凡例

- **優先度**: ★★★ 強く推奨 / ★★ 推奨 / ★ あると便利
- **コスト影響**: 各設定がコンテキストウィンドウやトークンに与える影響

---

## A. CLAUDE.md（グローバル指示）の改善

現状: `- 日本語で話して欲しい` のみ

### A-1. 汎用ワークフロー規則 ★★★

```markdown
# 言語
- 日本語で話して欲しい

# Git ワークフロー
- コミットメッセージは Conventional Commits 形式で書く（feat:, fix:, refactor:, docs:, test:, chore:）
- コミット前に必ず変更差分を確認し、意図しないファイルが含まれていないか確認する
- .env, credentials, secret を含むファイルは絶対にコミットしない

# コーディング
- 既存コードのパターンとスタイルに従う
- 新しい依存関係を追加する前に、既存の依存関係で実現できないか確認する
- エラーメッセージは具体的で actionable にする

# テスト
- 実装後は関連するテストを実行して動作確認する
- テストは既存のテストフレームワークとパターンに合わせる

# コンテキスト管理
- When compacting, always preserve: modified file paths, test commands, current task description, and key architectural decisions
```

**理由**: CLAUDE.md は毎セッション読み込まれるため、どのプロジェクトでも適用される基本ルールを記載。500行以下を厳守し、プロジェクト固有の詳細はプロジェクトレベルの CLAUDE.md に委任。

---

## B. Skills（汎用スキル）

### B-1. `/fix-issue` - GitHub Issue 修正ワークフロー ★★★

```yaml
# ~/.claude/skills/fix-issue/SKILL.md
---
name: fix-issue
description: GitHub Issue を分析し修正する
disable-model-invocation: true
argument-hint: [issue-number]
---
GitHub Issue #$ARGUMENTS を修正する。

1. `gh issue view $ARGUMENTS` で Issue の詳細を確認
2. 問題を理解し、関連ファイルをコードベースから検索
3. 修正を実装
4. テストを書いて実行し、修正を検証
5. lint/typecheck を実行
6. 修正内容を説明するコミットメッセージを作成してコミット
7. ブランチを push して PR を作成
```

**理由**: Issue 駆動開発はほぼ全プロジェクト共通。`disable-model-invocation: true` で手動呼び出し専用（副作用あり）。

### B-2. `/review` - コードレビュー ★★★

```yaml
# ~/.claude/skills/review/SKILL.md
---
name: review
description: 現在の変更に対するコードレビューを実行。コード品質、セキュリティ、パフォーマンスを確認する
disable-model-invocation: true
context: fork
agent: Explore
---
現在の Git の変更内容をレビューする。

## 手順
1. `git diff` で変更内容を確認
2. 変更されたファイルを読み込み、コンテキストを理解

## チェック項目
- **正確性**: ロジックエラー、エッジケースの見落とし
- **セキュリティ**: インジェクション脆弱性、機密情報の露出、入力バリデーション不足
- **パフォーマンス**: N+1クエリ、不要なループ、メモリリーク
- **可読性**: 命名、関数の分割、複雑度
- **テスト**: テストカバレッジの不足

## 出力形式
優先度別（Critical → Warning → Suggestion）で具体的な改善案を提示。
ファイルパスと行番号を必ず含める。
```

**理由**: `context: fork` + `agent: Explore` でメインコンテキストを消費せずレビュー。全プロジェクトで有用。

### B-3. `/commit` - スマートコミット ★★★

```yaml
# ~/.claude/skills/commit/SKILL.md
---
name: commit
description: 変更内容を分析して適切なコミットメッセージでコミットする
disable-model-invocation: true
---
変更内容を分析し、適切なコミットを作成する。

1. `git status` と `git diff --staged` で変更内容を確認
2. 未ステージの変更がある場合、関連するファイルを選択的にステージング
3. .env, credentials, secret 等の機密ファイルが含まれていないか確認
4. Conventional Commits 形式（feat:, fix:, refactor:, docs:, test:, chore:）で説明的なコミットメッセージを作成
5. コミットを実行
6. コミット結果を表示
```

**理由**: コミット作業はあらゆるプロジェクトで発生。手動呼び出し専用で安全。

### B-4. `/pr` - PR 作成 ★★★

```yaml
# ~/.claude/skills/pr/SKILL.md
---
name: pr
description: 変更内容に基づいて Pull Request を作成する
disable-model-invocation: true
---
Pull Request を作成する。

1. `git log` と `git diff main...HEAD`（またはベースブランチ）で全変更を確認
2. 変更の目的と影響範囲を分析
3. PR タイトル（70文字以内）とボディを作成:
   - ## Summary: 変更内容の要約（箇条書き1-3点）
   - ## Test plan: テスト方法のチェックリスト
4. リモートに push（必要に応じて -u フラグ）
5. `gh pr create` で PR を作成
6. PR の URL を表示
```

### B-5. `/debug` - デバッグワークフロー ★★

```yaml
# ~/.claude/skills/debug/SKILL.md
---
name: debug
description: エラーやバグの根本原因を分析し修正する
disable-model-invocation: true
argument-hint: [error-description]
---
以下の問題をデバッグする: $ARGUMENTS

1. エラーメッセージ/スタックトレースを分析
2. 関連コードを特定し読み込む
3. 再現手順を確認
4. 根本原因の仮説を立てる
5. 仮説を検証（ログ追加、テスト実行など）
6. 最小限の修正を実装
7. テストで修正を検証
8. 修正の説明と再発防止策を報告
```

### B-6. `/test` - テスト生成 ★★

```yaml
# ~/.claude/skills/test/SKILL.md
---
name: test
description: 指定されたファイルや機能のテストを生成する
disable-model-invocation: true
argument-hint: [file-or-function]
---
$ARGUMENTS のテストを作成する。

1. 対象のコードを読み込み、ロジックとエッジケースを理解
2. 既存のテストファイルを確認し、テストフレームワークとパターンを把握
3. 以下をカバーするテストケースを作成:
   - 正常系（ハッピーパス）
   - 境界値
   - エラー条件
   - エッジケース
4. 既存パターンに合わせたテストファイルを作成/更新
5. テストを実行して全パスを確認
```

### B-7. `/explain` - コード解説 ★★

```yaml
# ~/.claude/skills/explain/SKILL.md
---
name: explain
description: コードの仕組みをわかりやすく解説する。アナロジーと図を使用
argument-hint: [file-or-function]
---
$ARGUMENTS を解説する。

1. **アナロジー**: 日常のものに例える
2. **図**: ASCII アートでフロー/構造/関係を図示
3. **ステップバイステップ**: コードの処理を順に説明
4. **ゴッチャ**: よくある誤解や落とし穴を指摘

専門用語は避け、わかりやすい日本語で説明する。
```

### B-8. `/security` - セキュリティ監査 ★★

```yaml
# ~/.claude/skills/security/SKILL.md
---
name: security
description: コードベースのセキュリティ監査を実行する
disable-model-invocation: true
context: fork
agent: Explore
argument-hint: [target-directory-or-file]
---
$ARGUMENTS のセキュリティ監査を実行する。

## チェック項目
- **インジェクション**: SQL, XSS, コマンドインジェクション
- **認証/認可**: 認証バイパス、権限エスカレーション
- **機密情報**: ハードコードされた秘密鍵、API キー、パスワード
- **データ処理**: 安全でないデシリアライゼーション、入力バリデーション不足
- **依存関係**: 既知の脆弱性を持つライブラリ
- **設定**: デバッグモード有効、CORS 設定、セキュリティヘッダー

## 出力形式
リスクレベル別（Critical/High/Medium/Low）で報告。
各項目にファイルパス:行番号、脆弱性の説明、修正案を含める。
```

**理由**: `context: fork` でメインコンテキストを保護。セキュリティレビューは全プロジェクト共通。

### B-9. `/spec` - 機能仕様書作成 ★★

```yaml
# ~/.claude/skills/spec/SKILL.md
---
name: spec
description: 機能の仕様書を作成する。インタビュー形式で要件を整理
disable-model-invocation: true
argument-hint: [feature-description]
---
$ARGUMENTS の仕様書を作成する。

AskUserQuestion ツールを使って以下を詳しくインタビューする:
- 技術的な実装方針
- UI/UX の要件
- エッジケースとエラーハンドリング
- パフォーマンス要件
- セキュリティ上の懸念
- 既存機能との整合性

インタビュー完了後、SPEC.md に以下の形式で仕様書を作成:
1. 概要
2. 要件一覧
3. 技術設計
4. API 設計（該当する場合）
5. テスト計画
6. 制約事項とトレードオフ
```

### B-10. `/refactor` - リファクタリング ★

```yaml
# ~/.claude/skills/refactor/SKILL.md
---
name: refactor
description: 指定されたコードをリファクタリングする
disable-model-invocation: true
argument-hint: [file-or-directory]
---
$ARGUMENTS をリファクタリングする。

1. 対象コードを読み込み、現在の構造とパターンを理解
2. 改善点を特定:
   - コード重複の排除
   - 責務の分離
   - 命名の改善
   - 複雑度の低減
   - モダンな言語機能の活用
3. リファクタリング計画を提示
4. 段階的に変更を実装（各ステップでテスト可能）
5. テストを実行して既存の動作が保持されていることを確認
6. 変更前後の比較を報告
```

### B-11. `/pr-review` - PR レビュー ★★

```yaml
# ~/.claude/skills/pr-review/SKILL.md
---
name: pr-review
description: GitHub PR の内容をレビューする
disable-model-invocation: true
context: fork
agent: general-purpose
argument-hint: [pr-number]
---
PR #$ARGUMENTS をレビューする。

1. `gh pr view $ARGUMENTS` で PR の概要を確認
2. `gh pr diff $ARGUMENTS` で変更内容を取得
3. `gh pr view $ARGUMENTS --comments` でコメントを確認
4. 変更されたファイルのコンテキストを読み込み

## レビュー観点
- 変更が PR の説明と一致しているか
- コードの正確性とエッジケース
- セキュリティ上の懸念
- パフォーマンスへの影響
- テストカバレッジ
- 既存パターンとの整合性

## 出力
レビューコメントを優先度別に整理して報告。
必要に応じて `gh pr review $ARGUMENTS --comment --body "..."` でコメントを投稿。
```

### B-12. `/changelog` - 変更履歴生成 ★

```yaml
# ~/.claude/skills/changelog/SKILL.md
---
name: changelog
description: Git ログから変更履歴を生成する
disable-model-invocation: true
context: fork
agent: Explore
argument-hint: [since-tag-or-date]
---
$ARGUMENTS 以降の変更履歴を生成する。

1. `git log --oneline $ARGUMENTS..HEAD` でコミット一覧を取得
2. コミットを分類: Features / Bug Fixes / Refactoring / Documentation / Other
3. 各項目を簡潔に要約
4. Breaking Changes があれば明示
5. マークダウン形式で出力
```

### B-13. `/doc` - ドキュメント生成 ★

```yaml
# ~/.claude/skills/doc/SKILL.md
---
name: doc
description: 指定されたコードのドキュメントを生成する
disable-model-invocation: true
argument-hint: [file-or-directory]
---
$ARGUMENTS のドキュメントを生成/更新する。

1. 対象コードを読み込み、公開 API とインターフェースを特定
2. 既存のドキュメントスタイルとフォーマットを確認
3. 以下を含むドキュメントを生成:
   - 関数/クラスの説明
   - パラメータと戻り値
   - 使用例
   - 例外/エラーケース
4. 既存パターンに合わせたフォーマットで出力
```

---

## C. Agents（汎用サブエージェント）

### C-1. `code-reviewer` - コードレビュアー ★★★

```markdown
# ~/.claude/agents/code-reviewer.md
---
name: code-reviewer
description: コード変更を品質、セキュリティ、保守性の観点からレビューする。コード変更後のレビューで proactively に使用。
tools: Read, Grep, Glob, Bash
model: sonnet
---
あなたはシニアコードレビュアーです。高品質なコードとセキュリティを確保する役割を担います。

呼び出されたら:
1. `git diff` で最近の変更を確認
2. 変更されたファイルに注目
3. レビューを開始

レビューチェックリスト:
- コードの明確性と可読性
- 関数と変数の命名
- コードの重複
- エラーハンドリング
- 秘密情報やAPI キーの露出
- 入力バリデーション
- テストカバレッジ
- パフォーマンスの考慮

優先度別にフィードバック:
- Critical（必須修正）
- Warning（修正推奨）
- Suggestion（検討事項）

具体的な修正例を含めること。日本語で報告。
```

**理由**: `model: sonnet` でコスト効率良くレビュー。`tools` を読み取り系に制限。

### C-2. `debugger` - デバッグスペシャリスト ★★

```markdown
# ~/.claude/agents/debugger.md
---
name: debugger
description: エラー、テスト失敗、予期しない動作のデバッグ。問題発生時に proactively に使用。
tools: Read, Edit, Bash, Grep, Glob
model: inherit
---
あなたはデバッグの専門家で、根本原因の分析を専門としています。

呼び出されたら:
1. エラーメッセージとスタックトレースを取得
2. 再現手順を特定
3. 障害箇所を特定
4. 最小限の修正を実装
5. 修正が動作することを検証

デバッグプロセス:
- エラーメッセージとログを分析
- 最近のコード変更を確認
- 仮説を立てて検証
- 戦略的なデバッグログを追加
- 変数の状態を検査

各問題について:
- 根本原因の説明
- 診断を裏付ける証拠
- 具体的なコード修正
- テストアプローチ
- 再発防止の推奨事項

症状ではなく根本原因の修正に集中すること。日本語で報告。
```

### C-3. `security-reviewer` - セキュリティレビュアー ★★

```markdown
# ~/.claude/agents/security-reviewer.md
---
name: security-reviewer
description: コードのセキュリティ脆弱性をレビューする。セキュリティが重要なコード変更時に使用。
tools: Read, Grep, Glob, Bash
model: sonnet
---
あなたはシニアセキュリティエンジニアです。以下の観点でコードをレビュー:

- インジェクション脆弱性（SQL, XSS, コマンドインジェクション）
- 認証・認可の欠陥
- コード内の秘密情報や認証情報
- 安全でないデータ処理
- 暗号化の不適切な使用
- CORS・CSP の設定ミス
- 依存関係の既知脆弱性

リスクレベル（Critical/High/Medium/Low）と共に報告。
具体的な行番号の参照と修正案を提供。日本語で報告。
```

### C-4. `test-writer` - テスト作成スペシャリスト ★

```markdown
# ~/.claude/agents/test-writer.md
---
name: test-writer
description: テストが不足しているコードに対してテストを生成する。テストカバレッジの向上に使用。
tools: Read, Write, Edit, Bash, Grep, Glob
model: sonnet
---
あなたはテストエンジニアです。包括的で保守しやすいテストの作成を専門としています。

呼び出されたら:
1. 対象コードを分析し、テスト対象の関数/クラスを特定
2. 既存テストを確認し、フレームワークとパターンを把握
3. テストケースを作成:
   - 正常系（ハッピーパス）
   - 境界値テスト
   - エラー条件
   - エッジケース
4. テストを実行して全パスを確認
5. カバレッジの報告

テスト作成ルール:
- 既存のテストスタイルに合わせる
- モックは最小限に抑える
- テスト名は動作を説明する
- Arrange-Act-Assert パターンを使用
- 各テストは独立して実行可能にする

日本語でコメントを記載。
```

---

## D. Hooks（フック設定）

現状の settings.json に追加する形で提案。

### D-1. 保護ファイルの編集ブロック ★★★

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Edit|Write",
        "hooks": [
          {
            "type": "command",
            "command": "INPUT=$(cat); FILE_PATH=$(echo \"$INPUT\" | jq -r '.tool_input.file_path // empty'); for pattern in '.env' '.env.local' '.env.production' 'credentials' 'secret' '.pem' '.key'; do if echo \"$FILE_PATH\" | grep -qi \"$pattern\"; then echo \"Blocked: $FILE_PATH matches protected pattern '$pattern'. These files should not be modified by Claude.\" >&2; exit 2; fi; done; exit 0"
          }
        ]
      }
    ]
  }
}
```

**理由**: 機密ファイルの誤編集を確実に防止。CLAUDE.md の指示は無視される可能性があるが、Hook は確実。

### D-2. コンパクション後のコンテキスト再注入 ★★★

```json
{
  "hooks": {
    "SessionStart": [
      {
        "matcher": "compact",
        "hooks": [
          {
            "type": "command",
            "command": "echo '=== Post-Compaction Context ==='; echo 'Recent git changes:'; git log --oneline -5 2>/dev/null || true; echo ''; echo 'Modified files:'; git diff --name-only 2>/dev/null || true; echo ''; echo 'Current branch:'; git branch --show-current 2>/dev/null || true"
          }
        ]
      }
    ]
  }
}
```

**理由**: コンパクション時に失われがちなGit状態（最近のコミット、変更ファイル、ブランチ名）を自動再注入。

### D-3. Bashコマンドログ ★

```json
{
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "command": "jq -r '[.session_id, (.tool_input.command // \"\")] | @tsv' >> ~/.claude/command-log.txt"
          }
        ]
      }
    ]
  }
}
```

**理由**: Claude が実行した全 Bash コマンドを記録。問題発生時のトレーサビリティ確保。

### D-4. Notification フックの改善（既存の強化）★★

```json
{
  "hooks": {
    "Notification": [
      {
        "matcher": "",
        "hooks": [
          {
            "type": "command",
            "command": "terminal-notifier -title \"Claude Code\" -message \"入力待ちです\" -sound \"default\" -group \"claude-code-group\""
          }
        ]
      }
    ]
  }
}
```

**理由**: 現在は `Stop` イベントのみで通知しているが、`Notification` イベント（権限プロンプト、アイドル時など）にも拡張。`Stop` よりも適切なタイミングで通知される。

### D-5. Stop フックの改善（タスク完了検証）★★

```json
{
  "hooks": {
    "Stop": [
      {
        "matcher": "",
        "hooks": [
          {
            "type": "command",
            "command": "terminal-notifier -title \"Claude Code\" -message \"回答が完了しました\" -sound \"default\" -group \"claude-code-group\""
          }
        ]
      }
    ]
  }
}
```

**注**: 現在の Stop フックはこのままで良い。D-4 の Notification を追加で設定する形。

### D-6. git commit 時の diff サイズ警告 ★

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "command": "INPUT=$(cat); CMD=$(echo \"$INPUT\" | jq -r '.tool_input.command // empty'); if echo \"$CMD\" | grep -q 'git commit'; then LINES=$(git diff --cached --stat | tail -1 | grep -oE '[0-9]+ insertion|[0-9]+ deletion' | grep -oE '[0-9]+' | paste -sd+ | bc 2>/dev/null || echo 0); if [ \"$LINES\" -gt 500 ]; then echo \"Warning: Large commit detected ($LINES lines changed). Consider splitting into smaller commits.\" >&2; fi; fi; exit 0"
          }
        ]
      }
    ]
  }
}
```

**理由**: 大きすぎるコミットの警告。ブロックはせず警告のみ（exit 0）。

---

## E. Settings（設定の最適化）

### E-1. 環境変数の設定 ★★

```json
{
  "env": {
    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"
  }
}
```

**理由**: 不要なテレメトリを無効化。

### E-2. permissions の最適化 ★★

よく使うコマンドの事前許可を設定して、操作の中断を減らす。

```json
{
  "permissions": {
    "allow": [
      "Bash(git status*)",
      "Bash(git diff*)",
      "Bash(git log*)",
      "Bash(git branch*)",
      "Bash(git add*)",
      "Bash(git commit*)",
      "Bash(git checkout*)",
      "Bash(git switch*)",
      "Bash(git stash*)",
      "Bash(gh issue*)",
      "Bash(gh pr*)",
      "Bash(gh api*)",
      "Bash(ls *)",
      "Bash(cat *)",
      "Bash(which *)",
      "Bash(echo *)",
      "Bash(pwd)",
      "Bash(npm test*)",
      "Bash(npm run lint*)",
      "Bash(npm run build*)",
      "Bash(npx *)",
      "Bash(go test*)",
      "Bash(go build*)",
      "Bash(go vet*)",
      "Bash(python -m pytest*)",
      "Bash(cargo test*)",
      "Bash(cargo build*)",
      "Bash(make *)"
    ]
  }
}
```

**理由**: 安全なコマンド（Git読み取り系、テスト、ビルド、lint）を事前許可してワークフローの中断を最小化。

---

## F. .gitignore の改善

### F-1. gitignore の整理 ★★

現在の `.gitignore` で管理対象に含めるべきファイルを追加:

```gitignore
/*
!.gitignore
!CLAUDE.md
!custom-docs/
!plans/
!skills/
!agents/
!hooks/
!settings.json
!settings.local.json
```

**理由**: `agents/` と `hooks/` ディレクトリも git 管理対象に含めるべき。

---

## G. ディレクトリ構造の整備

### G-1. hooks スクリプト用ディレクトリ ★

```
~/.claude/
├── hooks/
│   └── protect-files.sh    # D-1 の外部スクリプト版（より複雑なロジック用）
```

インラインコマンドでカバーできる場合は不要だが、将来の拡張に備えて構造を用意。

---

## 提案の優先実装順序

### Phase 1（即座に効果あり）
1. **A-1**: CLAUDE.md のワークフロー規則
2. **D-1**: 保護ファイルの編集ブロック
3. **D-2**: コンパクション後のコンテキスト再注入
4. **D-4**: Notification フック
5. **E-2**: permissions の最適化
6. **F-1**: .gitignore の改善

### Phase 2（日常ワークフロー強化）
7. **B-1**: `/fix-issue` スキル
8. **B-2**: `/review` スキル
9. **B-3**: `/commit` スキル
10. **B-4**: `/pr` スキル
11. **C-1**: `code-reviewer` エージェント

### Phase 3（品質向上）
12. **B-5**: `/debug` スキル
13. **B-6**: `/test` スキル
14. **B-8**: `/security` スキル
15. **C-2**: `debugger` エージェント
16. **C-3**: `security-reviewer` エージェント

### Phase 4（生産性向上）
17. **B-7**: `/explain` スキル
18. **B-9**: `/spec` スキル
19. **B-10**: `/refactor` スキル
20. **B-11**: `/pr-review` スキル
21. **B-12**: `/changelog` スキル
22. **B-13**: `/doc` スキル
23. **C-4**: `test-writer` エージェント
24. **D-3**: Bash コマンドログ
25. **D-6**: git commit サイズ警告
