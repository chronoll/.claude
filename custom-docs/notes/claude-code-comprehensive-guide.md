# Claude Code 総合ガイド - ベストプラクティスと設定マニュアル

> 作成日: 2026/02/22
> ソース: Claude Code 公式ドキュメント (code.claude.com)
> 目的: Claude Code の設定・運用を継続的に改善するためのリファレンスマニュアル

---

## 目次

1. [基本原則 - コンテキストウィンドウの管理](#1-基本原則---コンテキストウィンドウの管理)
2. [ベストプラクティス](#2-ベストプラクティス)
3. [CLAUDE.md の設計指針](#3-claudemd-の設計指針)
4. [Skills（スキル）の活用](#4-skillsスキルの活用)
5. [Subagents（サブエージェント）の活用](#5-subagentsサブエージェントの活用)
6. [Agent Teams（エージェントチーム）](#6-agent-teamsエージェントチーム)
7. [MCP（Model Context Protocol）の活用](#7-mcpmodel-context-protocolの活用)
8. [Hooks（フック）の活用](#8-hooksフックの活用)
9. [Plugins（プラグイン）の活用](#9-pluginsプラグインの活用)
10. [拡張機能の選択ガイド](#10-拡張機能の選択ガイド)
11. [一般的なワークフロー](#11-一般的なワークフロー)
12. [アンチパターンと回避策](#12-アンチパターンと回避策)
13. [コスト最適化とパフォーマンス](#13-コスト最適化とパフォーマンス)

---

## 1. 基本原則 - コンテキストウィンドウの管理

### 最も重要な制約

Claude Code のほぼすべてのベストプラクティスは、**コンテキストウィンドウの管理**という1つの制約に基づく。コンテキストウィンドウには会話全体、読み取ったファイル、コマンド出力がすべて格納される。

**なぜ重要か:**
- コンテキストが埋まるとLLMの性能が劣化する
- 初期の指示を「忘れる」ようになる
- ミスが増加する

**対策:**
- `/statusline` でコンテキスト使用量を常時監視する
- 無関係なタスク間では `/clear` を実行してリセットする
- 自動コンパクション発動時、重要な情報が保持されるよう CLAUDE.md に圧縮方針を記述する
  - 例: `"When compacting, always preserve the full list of modified files and any test commands"`
- サブエージェントを活用して調査作業をメインコンテキストから分離する
- `/compact <instructions>` で手動コンパクションを実行可能
- `Esc + Esc` または `/rewind` で部分的な要約も可能（「Summarize from here」）

---

## 2. ベストプラクティス

### 2.1 検証手段を提供する（最重要）

Claude にテスト、スクリーンショット、期待出力を与えて自己検証させる。これが最もレバレッジの高い施策。

| 戦略 | 悪い例 | 良い例 |
|------|--------|--------|
| 検証基準の提供 | "メール検証関数を実装して" | "validateEmail関数を書いて。テストケース: user@example.com→true, invalid→false。実装後にテスト実行して" |
| UIの視覚的検証 | "ダッシュボードを改善して" | "[スクショ貼付] このデザインを実装して。結果のスクショを撮って比較し、差異を修正して" |
| 根本原因への対処 | "ビルドが失敗する" | "ビルドがこのエラーで失敗: [エラー貼付]。修正してビルド成功を確認。エラーを抑制せず根本原因に対処して" |

### 2.2 探索→計画→実装→コミットのフロー

1. **探索 (Plan Mode)**: コードベースを読み取り、理解する
2. **計画 (Plan Mode)**: 詳細な実装計画を作成する（`Ctrl+G` でエディタで直接編集可能）
3. **実装 (Normal Mode)**: 計画に基づいてコーディング、テスト実行
4. **コミット (Normal Mode)**: コミット＆PR作成

**Plan Mode が有効な場面:**
- アプローチが不確かな場合
- 複数ファイルにまたがる変更
- 馴染みのないコードの修正

**Plan Mode が不要な場面:**
- スコープが明確で修正が小さい場合（タイポ修正、ログ追加、変数リネーム）
- diffを一文で説明できる場合

### 2.3 具体的なコンテキストを提供する

| 戦略 | 悪い例 | 良い例 |
|------|--------|--------|
| スコープ指定 | "foo.pyにテスト追加して" | "foo.pyのユーザーログアウト時のエッジケースのテストを書いて。モック不使用で" |
| ソース指定 | "なぜAPIが変なのか" | "ExecutionFactoryのgit履歴を見て、APIがどう変遷したか要約して" |
| パターン参照 | "カレンダーウィジェット追加" | "ホームページの既存ウィジェット実装を見て。HotDogWidget.phpが良い例。同じパターンで..." |
| 症状の記述 | "ログインバグ修正して" | "セッションタイムアウト後にログインが失敗する。src/auth/のトークンリフレッシュを確認..." |

### 2.4 リッチコンテンツの活用

- **`@`参照**: ファイルパスの直接参照（`@src/utils/auth.js`）
- **画像貼付**: ドラッグ＆ドロップまたは `Ctrl+V` で画像を貼付
- **URL提供**: ドキュメントやAPIリファレンスのURL
- **パイプ入力**: `cat error.log | claude` でファイル内容を直接送信
- **Claude自身に取得させる**: Bashコマンド、MCPツール、ファイル読み取り

### 2.5 インタビュー形式でスペック作成

大規模な機能の場合、Claudeにインタビューさせてから実装する。

```
[簡単な説明]を構築したい。AskUserQuestionツールを使って詳細にインタビューして。
技術実装、UI/UX、エッジケース、懸念点、トレードオフについて質問。
すべてカバーしたら、完全なスペックをSPEC.mdに書いて。
```

スペック完成後、新しいセッションで実装する（クリーンなコンテキスト）。

### 2.6 セッション管理

- **`Esc`**: Claude を途中停止（コンテキスト保持）
- **`Esc + Esc`** / **`/rewind`**: チェックポイントに戻る（会話のみ/コードのみ/両方を選択可能）
- **`/clear`**: 無関係なタスク間でコンテキストをリセット
- **`claude --continue`**: 最新の会話を再開
- **`claude --resume`**: 会話一覧から選択して再開
- **`/rename`**: セッションに説明的な名前を付ける（`oauth-migration` など）

**重要ルール:** 同じ問題でClaude を2回以上修正した場合、`/clear` して学んだことを活かしたより具体的なプロンプトで再開する。

---

## 3. CLAUDE.md の設計指針

### 基本概要

CLAUDE.md は Claude が毎セッション開始時に読み込む特殊ファイル。Bashコマンド、コードスタイル、ワークフロー規則を記載する。

### 配置場所と適用範囲

| 場所 | 適用範囲 |
|------|----------|
| `~/.claude/CLAUDE.md` | 全セッション（グローバル） |
| `./CLAUDE.md` | プロジェクトルート（gitにチェックイン → チーム共有） |
| `./CLAUDE.local.md` | プロジェクトローカル（.gitignore推奨） |
| 親ディレクトリの CLAUDE.md | モノレポで自動的に読み込まれる |
| 子ディレクトリの CLAUDE.md | 該当ディレクトリの作業時にオンデマンド読み込み |

### CLAUDE.md の書き方ガイドライン

**含めるべきもの:**
- Claude が推測できないBashコマンド
- デフォルトと異なるコードスタイル規則
- テスト手順と推奨テストランナー
- リポジトリ慣例（ブランチ命名、PR規約）
- プロジェクト固有のアーキテクチャ決定
- 開発環境の特殊事情（必須環境変数）
- よくあるゴッチャや非自明な動作

**含めないもの:**
- Claude がコードを読めば分かること
- 言語の標準的な慣例
- 詳細なAPIドキュメント（リンクで十分）
- 頻繁に変わる情報
- 長い説明やチュートリアル
- ファイルごとのコードベース説明
- 「クリーンなコードを書く」のような自明な指示

### 重要なルール

- **500行以下を維持する**。長くなったらSkillsに移す
- 各行について「これを削除するとClaude がミスするか？」と問う。No なら削除
- 強調（"IMPORTANT" や "YOU MUST"）で遵守率を上げられる
- `@path/to/import` 構文で他ファイルをインポート可能
- CLAUDE.md はコードと同様にレビュー、定期的に剪定し、変更の効果を観察する
- Claude が指示を無視する場合 → ファイルが長すぎてルールが埋もれている可能性
- Claude が CLAUDE.md に書いてある質問をする場合 → 表現が曖昧な可能性

### `/init` コマンド

`/init` でプロジェクト構造に基づくスターター CLAUDE.md を自動生成。ビルドシステム、テストフレームワーク、コードパターンを検出する。

---

## 4. Skills（スキル）の活用

### 概要

Skills は Claude の知識と能力を拡張するマークダウンファイル。`SKILL.md` ファイルを作成すると、Claude が関連する場面で自動的に読み込むか、ユーザーが `/skill-name` で直接呼び出せる。

### スキルの配置場所

| 場所 | パス | 適用範囲 |
|------|------|----------|
| Enterprise | managed settings 経由 | 組織全体 |
| Personal | `~/.claude/skills/<name>/SKILL.md` | 全プロジェクト |
| Project | `.claude/skills/<name>/SKILL.md` | 現在のプロジェクトのみ |
| Plugin | `<plugin>/skills/<name>/SKILL.md` | プラグイン有効時 |

同名の場合、優先順位: enterprise > personal > project

### スキルの種類

**リファレンスコンテンツ（知識）:**
- API設計パターン、コーディング規約、スタイルガイド
- 会話のインラインで適用される

**タスクコンテンツ（ワークフロー）:**
- デプロイ手順、コミット手順、コード生成ワークフロー
- `disable-model-invocation: true` で手動呼び出し専用にする

### フロントマターの設定項目

```yaml
---
name: my-skill               # スキル名（スラッシュコマンド名）
description: 説明文            # Claude が自動判断に使う（推奨）
argument-hint: [issue-number] # 引数のヒント
disable-model-invocation: true # Claude の自動呼び出しを禁止
user-invocable: false          # /メニューから非表示（Claude専用）
allowed-tools: Read, Grep      # 使用可能ツールの制限
model: sonnet                  # 使用モデル
context: fork                  # サブエージェントで隔離実行
agent: Explore                 # fork時のエージェントタイプ
---
```

### 呼び出し制御

| 設定 | ユーザー呼出 | Claude呼出 | コンテキストコスト |
|------|------------|-----------|-----------------|
| デフォルト | 可 | 可 | 説明文は常時、本体は呼出時 |
| `disable-model-invocation: true` | 可 | 不可 | 呼出時のみ（ゼロコスト） |
| `user-invocable: false` | 不可 | 可 | 説明文は常時、本体は呼出時 |

### 文字列置換

- `$ARGUMENTS`: 呼び出し時の全引数
- `$ARGUMENTS[N]` / `$N`: N番目の引数（0始まり）
- `${CLAUDE_SESSION_ID}`: セッションID

### 動的コンテキスト注入

`` !`command` `` 構文でシェルコマンドをスキル読み込み前に実行し、出力を埋め込む。

```yaml
## PRコンテキスト
- PR diff: !`gh pr diff`
- PRコメント: !`gh pr view --comments`
```

### サブエージェントでの実行

`context: fork` を指定すると、スキルが隔離されたサブエージェントで実行される。メインコンテキストを消費しない。

```yaml
---
name: deep-research
description: トピックを徹底調査
context: fork
agent: Explore
---
$ARGUMENTS を徹底的に調査して...
```

### サポートファイル

SKILL.md 以外にテンプレート、例、スクリプトを同ディレクトリに配置可能。SKILL.md から参照する。

```
my-skill/
├── SKILL.md           # メイン指示（必須）
├── reference.md       # 詳細ドキュメント
├── examples/          # 出力例
└── scripts/           # スクリプト
```

### スキルの制限とトラブルシューティング

- スキル説明文の合計がコンテキストの2%（フォールバック16,000文字）を超えると一部が除外される
- `SLASH_COMMAND_TOOL_CHAR_BUDGET` 環境変数で上限変更可能
- `/context` で除外されたスキルの警告を確認可能

---

## 5. Subagents（サブエージェント）の活用

### 概要

サブエージェントは独自のコンテキストウィンドウ、カスタムシステムプロンプト、特定のツールアクセス、独立した権限で動作する特化型AIアシスタント。

### サブエージェントの利点

- **コンテキスト保全**: 探索・実装をメインの会話から分離
- **制約の強制**: ツールアクセスの制限
- **再利用**: ユーザーレベルのサブエージェントは全プロジェクトで利用可能
- **特化動作**: 特定ドメイン向けのフォーカスされたプロンプト
- **コスト制御**: Haiku などの軽量モデルにタスクをルーティング

### ビルトインサブエージェント

| エージェント | モデル | ツール | 用途 |
|------------|--------|-------|------|
| **Explore** | Haiku（高速） | 読み取り専用 | ファイル検索、コード検索、コードベース探索 |
| **Plan** | 継承 | 読み取り専用 | Plan Mode でのコードベースリサーチ |
| **general-purpose** | 継承 | 全ツール | 複雑な調査、マルチステップ操作、コード変更 |
| Bash | 継承 | - | 別コンテキストでのターミナルコマンド |
| statusline-setup | Sonnet | - | `/statusline` 設定 |
| Claude Code Guide | Haiku | - | Claude Code の機能に関する質問 |

### カスタムサブエージェントの作成

**配置場所と優先順位:**

| 場所 | スコープ | 優先順位 |
|------|----------|---------|
| `--agents` CLIフラグ | 現セッション | 1（最高） |
| `.claude/agents/` | 現プロジェクト | 2 |
| `~/.claude/agents/` | 全プロジェクト | 3 |
| Plugin の `agents/` | プラグイン有効時 | 4（最低） |

**ファイル形式:**

```markdown
---
name: code-reviewer
description: コード品質とベストプラクティスのレビュー
tools: Read, Glob, Grep, Bash
model: sonnet
permissionMode: default
maxTurns: 50
skills:
  - api-conventions
memory: user
---
あなたはコードレビュアーです。呼び出されたら...
```

### フロントマター設定項目

| フィールド | 必須 | 説明 |
|-----------|------|------|
| `name` | Yes | 一意の識別子（小文字とハイフン） |
| `description` | Yes | Claude が委任判断に使う説明 |
| `tools` | No | 使用可能ツール（省略時は全ツール継承） |
| `disallowedTools` | No | 拒否するツール |
| `model` | No | `sonnet`, `opus`, `haiku`, `inherit`（デフォルト: inherit） |
| `permissionMode` | No | `default`, `acceptEdits`, `dontAsk`, `bypassPermissions`, `plan` |
| `maxTurns` | No | 最大エージェントターン数 |
| `skills` | No | 起動時にプリロードするスキル |
| `mcpServers` | No | 利用可能なMCPサーバー |
| `hooks` | No | サブエージェント固有のフック |
| `memory` | No | 永続メモリスコープ: `user`, `project`, `local` |

### 永続メモリ

`memory` フィールドでセッション間で知識を蓄積できる。

| スコープ | 保存場所 | 用途 |
|---------|---------|------|
| `user` | `~/.claude/agent-memory/<name>/` | 全プロジェクトで学習を記憶（推奨デフォルト） |
| `project` | `.claude/agent-memory/<name>/` | プロジェクト固有（VCS共有可） |
| `local` | `.claude/agent-memory-local/<name>/` | プロジェクト固有（VCS非共有） |

### フォアグラウンド vs バックグラウンド

- **フォアグラウンド**: メイン会話をブロック。権限プロンプトが通過する
- **バックグラウンド**: 並行実行。事前に権限を取得。MCP ツール使用不可
- `Ctrl+B` で実行中タスクをバックグラウンドに移動可能

### 活用パターン

- **大量出力の隔離**: テスト実行、ドキュメント取得、ログ処理をサブエージェントに委任
- **並列リサーチ**: 独立した調査を複数のサブエージェントで同時実行
- **チェーン**: `code-reviewer → optimizer` のように順次委任
- **レジューム**: 完了したサブエージェントの作業を続行可能

### サブエージェント vs メイン会話の使い分け

**メイン会話が適切:**
- 頻繁なやり取りや反復的な改善
- 複数フェーズで共有コンテキストが必要
- 素早い修正
- レイテンシが重要

**サブエージェントが適切:**
- 冗長な出力がメインコンテキストに不要
- 特定のツール制限が必要
- 自己完結的で要約を返せるタスク

---

## 6. Agent Teams（エージェントチーム）

### 概要

> **実験的機能** - デフォルトで無効。`CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS` を設定で有効化。

Agent Teams は複数の独立した Claude Code インスタンスが協調して作業する仕組み。

### サブエージェントとの違い

| 項目 | サブエージェント | Agent Teams |
|------|----------------|-------------|
| コンテキスト | 独自。結果が呼び出し元に返る | 独自。完全に独立 |
| コミュニケーション | メインエージェントにのみ報告 | チームメイト同士で直接通信 |
| 調整 | メインエージェントが管理 | 共有タスクリストで自己調整 |
| 最適用途 | 結果のみが重要なタスク | 議論と協力が必要な複雑な作業 |
| トークンコスト | 低い | 高い（各メンバーが独立インスタンス） |

### 有効な使用場面

- **リサーチ＆レビュー**: 複数の観点から同時調査
- **新モジュール/機能**: チームメイトが別々のピースを担当
- **競合仮説によるデバッグ**: 異なる理論を並行テスト
- **クロスレイヤー調整**: フロント/バック/テストを各担当

### 有効化と使用

```json
// settings.json
{
  "env": {
    "CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "1"
  }
}
```

### 表示モード

- **In-process**: 全チームメイトがメインターミナル内（Shift+Down で切り替え）
- **Split panes**: tmux/iTerm2 で各メンバーが独自ペイン

### 制限事項

- セッション再開時に in-process チームメイトは復元されない
- タスクステータスが遅延することがある
- 1セッション1チーム
- チームのネストは不可
- リーダーは固定
- VS Code統合ターミナルではスプリットペイン非対応

---

## 7. MCP（Model Context Protocol）の活用

### 概要

MCP は AI-ツール統合のオープンスタンダード。外部のツール、データベース、API に Claude Code を接続する。

### 主な活用例

- **イシュートラッカーからの機能実装**: "JIRA の ENG-4521 の機能を実装して PR 作成"
- **モニタリングデータ分析**: "Sentry と Statsig で ENG-4521 の利用状況を確認"
- **データベースクエリ**: "PostgreSQL から ENG-4521 を使ったユーザー10人のメール取得"
- **デザイン統合**: "Figma のデザインに基づいてメールテンプレートを更新"
- **ワークフロー自動化**: "10人のユーザーにフィードバックセッション招待のGmail下書き作成"

### サーバーの追加方法

**HTTP サーバー（推奨）:**
```bash
claude mcp add --transport http <name> <url>
# 例: claude mcp add --transport http notion https://mcp.notion.com/mcp
```

**SSE サーバー（非推奨）:**
```bash
claude mcp add --transport sse <name> <url>
```

**Stdio サーバー（ローカル）:**
```bash
claude mcp add --transport stdio --env KEY=value <name> -- <command> [args...]
```

### スコープ

| スコープ | 保存場所 | 用途 |
|---------|---------|------|
| **local**（デフォルト） | `~/.claude.json` のプロジェクトパス下 | 個人・実験的な設定 |
| **project** | `.mcp.json`（プロジェクトルート） | チーム共有（VCSチェックイン） |
| **user** | `~/.claude.json` | 全プロジェクトで個人利用 |

**優先順位**: local > project > user

### 環境変数展開

`.mcp.json` で `${VAR}` や `${VAR:-default}` が利用可能。`command`, `args`, `env`, `url`, `headers` で展開される。

### OAuth認証

```bash
claude mcp add --transport http sentry https://mcp.sentry.dev/mcp
# Claude Code 内で: /mcp → ブラウザでログイン
```

事前設定されたOAuth資格情報が必要な場合:
```bash
claude mcp add --transport http \
  --client-id your-client-id --client-secret --callback-port 8080 \
  my-server https://mcp.example.com/mcp
```

### MCP Tool Search

多数のMCPサーバーを設定している場合、ツール定義がコンテキストの10%を超えるとTool Searchが自動有効化。ツールをオンデマンドで読み込む。

```bash
# カスタム閾値（5%）
ENABLE_TOOL_SEARCH=auto:5 claude
# 無効化
ENABLE_TOOL_SEARCH=false claude
```

### MCP サーバーの管理コマンド

```bash
claude mcp list              # 全サーバー一覧
claude mcp get <name>        # 詳細表示
claude mcp remove <name>     # 削除
/mcp                         # Claude Code 内でステータス確認
claude mcp add-json <name> '<json>'  # JSON設定から追加
claude mcp add-from-claude-desktop   # Claude Desktopからインポート
```

### Claude Code 自体を MCP サーバーとして使用

```bash
claude mcp serve
```

Claude Desktop の設定:
```json
{
  "mcpServers": {
    "claude-code": {
      "type": "stdio",
      "command": "claude",
      "args": ["mcp", "serve"]
    }
  }
}
```

### 組織向け管理設定

**方法1: `managed-mcp.json` による排他制御**
- macOS: `/Library/Application Support/ClaudeCode/managed-mcp.json`
- Linux/WSL: `/etc/claude-code/managed-mcp.json`

**方法2: 許可/拒否リストによるポリシー制御**
- `allowedMcpServers`: サーバー名、コマンド、URLパターンで許可
- `deniedMcpServers`: 拒否リスト（常に優先）

---

## 8. Hooks（フック）の活用

### 概要

Hooks は Claude Code のライフサイクルの特定ポイントで自動実行されるシェルコマンド。CLAUDE.md の指示が「助言的」なのに対し、Hooks は**決定論的**でアクションの実行を保証する。

### フックイベント一覧

| イベント | 発火タイミング |
|---------|--------------|
| `SessionStart` | セッション開始/再開時 |
| `UserPromptSubmit` | プロンプト送信時（Claude 処理前） |
| `PreToolUse` | ツール実行前（ブロック可能） |
| `PermissionRequest` | 権限ダイアログ表示時 |
| `PostToolUse` | ツール実行成功後 |
| `PostToolUseFailure` | ツール実行失敗後 |
| `Notification` | 通知送信時 |
| `SubagentStart` | サブエージェント起動時 |
| `SubagentStop` | サブエージェント完了時 |
| `Stop` | Claude 応答完了時 |
| `TeammateIdle` | チームメイトがアイドルに入る時 |
| `TaskCompleted` | タスク完了マーク時 |
| `PreCompact` | コンテキスト圧縮前 |
| `SessionEnd` | セッション終了時 |

### フックの種類

1. **`type: "command"`**: シェルコマンドを実行（最も一般的）
2. **`type: "prompt"`**: Claude モデル（Haiku デフォルト）に yes/no 判断を依頼
3. **`type: "agent"`**: サブエージェントを起動してファイル検査やコマンド実行で検証

### 入出力

**入力**: JSON が stdin で渡される（`session_id`, `cwd`, `hook_event_name`, `tool_name`, `tool_input` など）

**出力（終了コード）:**
- **Exit 0**: アクション続行。stdout の内容がコンテキストに追加される
- **Exit 2**: アクションをブロック。stderr の理由が Claude にフィードバックされる
- **その他**: アクション続行。stderr はログのみ

### 実用的な設定例

**デスクトップ通知（macOS）:**
```json
{
  "hooks": {
    "Notification": [{
      "matcher": "",
      "hooks": [{
        "type": "command",
        "command": "osascript -e 'display notification \"Claude Code needs your attention\" with title \"Claude Code\"'"
      }]
    }]
  }
}
```

**ファイル編集後の自動フォーマット:**
```json
{
  "hooks": {
    "PostToolUse": [{
      "matcher": "Edit|Write",
      "hooks": [{
        "type": "command",
        "command": "jq -r '.tool_input.file_path' | xargs npx prettier --write"
      }]
    }]
  }
}
```

**保護ファイルの編集ブロック:**
```json
{
  "hooks": {
    "PreToolUse": [{
      "matcher": "Edit|Write",
      "hooks": [{
        "type": "command",
        "command": "\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/protect-files.sh"
      }]
    }]
  }
}
```

**コンパクション後のコンテキスト再注入:**
```json
{
  "hooks": {
    "SessionStart": [{
      "matcher": "compact",
      "hooks": [{
        "type": "command",
        "command": "echo 'Reminder: use Bun, not npm. Run bun test before committing.'"
      }]
    }]
  }
}
```

**Prompt-based フック（タスク完了検証）:**
```json
{
  "hooks": {
    "Stop": [{
      "hooks": [{
        "type": "prompt",
        "prompt": "全タスクが完了したか確認。未完了なら {\"ok\": false, \"reason\": \"残タスク\"} で応答。"
      }]
    }]
  }
}
```

**Agent-based フック（テスト実行検証）:**
```json
{
  "hooks": {
    "Stop": [{
      "hooks": [{
        "type": "agent",
        "prompt": "全ユニットテストがパスするか検証。テストスイートを実行して結果を確認。",
        "timeout": 120
      }]
    }]
  }
}
```

### フックの配置場所

| 場所 | スコープ | 共有可能 |
|------|---------|---------|
| `~/.claude/settings.json` | 全プロジェクト | No |
| `.claude/settings.json` | 単一プロジェクト | Yes（リポジトリにコミット） |
| `.claude/settings.local.json` | 単一プロジェクト | No（gitignore） |
| Managed policy | 組織全体 | Yes |
| Plugin `hooks/hooks.json` | プラグイン有効時 | Yes |
| Skill/Agent frontmatter | スキル/エージェント実行中 | Yes |

### マッチャー

| イベント | マッチ対象 | 例 |
|---------|----------|-----|
| `PreToolUse` / `PostToolUse` | ツール名 | `Bash`, `Edit\|Write`, `mcp__.*` |
| `SessionStart` | 開始方法 | `startup`, `resume`, `clear`, `compact` |
| `Notification` | 通知タイプ | `permission_prompt`, `idle_prompt` |
| `SubagentStart/Stop` | エージェントタイプ | `Bash`, `Explore`, カスタム名 |

### トラブルシューティング

- **Stopフックの無限ループ**: `stop_hook_active` フィールドを確認して早期リターンする
- **JSON検証エラー**: `~/.zshrc` の `echo` 文を `if [[ $- == *i* ]]` で囲む
- **デバッグ**: `Ctrl+O` で verbose モード、`claude --debug` で詳細

---

## 9. Plugins（プラグイン）の活用

### 概要

プラグインは Skills、Hooks、Subagents、MCP サーバーを1つのインストール可能なユニットにパッケージ化する仕組み。

### スタンドアロン vs プラグイン

| アプローチ | スキル名 | 最適用途 |
|-----------|---------|---------|
| スタンドアロン（`.claude/`） | `/hello` | 個人ワークフロー、プロジェクト固有、実験 |
| プラグイン | `/plugin-name:hello` | チーム共有、コミュニティ配布、バージョン管理 |

### プラグインの構造

```
my-plugin/
├── .claude-plugin/
│   └── plugin.json     # マニフェスト（必須）
├── skills/             # スキル
├── agents/             # エージェント
├── commands/           # コマンド（スキルとして動作）
├── hooks/
│   └── hooks.json      # フック設定
├── .mcp.json           # MCP サーバー設定
└── .lsp.json           # LSP サーバー設定
```

**重要**: `commands/`, `agents/`, `skills/`, `hooks/` は `.claude-plugin/` 内に入れない。プラグインルートに配置する。

### マニフェスト（plugin.json）

```json
{
  "name": "my-plugin",
  "description": "プラグインの説明",
  "version": "1.0.0",
  "author": { "name": "Your Name" }
}
```

### テストとインストール

```bash
# ローカルテスト
claude --plugin-dir ./my-plugin

# 複数プラグインのテスト
claude --plugin-dir ./plugin-one --plugin-dir ./plugin-two
```

### プラグイン内 MCP サーバー

`.mcp.json` またはインラインで `plugin.json` に定義。`${CLAUDE_PLUGIN_ROOT}` でプラグイン相対パスを参照可能。

### 既存設定からの移行

1. プラグインディレクトリ構造を作成
2. `.claude/commands/`, `.claude/agents/`, `.claude/skills/` をコピー
3. `settings.json` のフックを `hooks/hooks.json` に移行
4. `--plugin-dir` でテスト

---

## 10. 拡張機能の選択ガイド

### 機能比較一覧

| 機能 | 役割 | 最適用途 | コンテキストコスト |
|------|------|---------|-----------------|
| **CLAUDE.md** | 毎セッション読み込まれる永続コンテキスト | "常にXする"規則 | 毎リクエスト（全文） |
| **Skills** | オンデマンドの知識・ワークフロー | 参照資料、再利用可能タスク | 低（説明文のみ毎回）* |
| **Subagents** | 隔離された実行コンテキスト | コンテキスト分離、並列タスク | メインから分離 |
| **Agent Teams** | 複数独立セッションの調整 | 並列リサーチ、新機能開発 | 各メンバーが独立（高コスト） |
| **MCP** | 外部サービス接続 | DB、Slack、ブラウザ制御 | 毎リクエスト（ツール定義） |
| **Hooks** | イベント駆動の決定論的スクリプト | 自動化（lint、通知、バリデーション） | ゼロ** |

\* `disable-model-invocation: true` でゼロコスト
\** フック出力がメッセージとして追加されない限り

### 組み合わせパターン

| パターン | 仕組み | 例 |
|---------|--------|-----|
| Skill + MCP | MCP が接続を提供、Skill が使い方を教える | MCP: DB接続、Skill: スキーマとクエリパターン |
| Skill + Subagent | Skill がサブエージェントを起動 | `/review` がセキュリティ・パフォーマンス・スタイルの各エージェントを起動 |
| CLAUDE.md + Skills | CLAUDE.md は常時ルール、Skills はオンデマンド参照 | CLAUDE.md: "API規約に従え"、Skill: 完全なAPIスタイルガイド |
| Hook + MCP | フックがMCP経由で外部アクション実行 | ファイル編集後にSlack通知 |

### 類似機能の使い分け

**CLAUDE.md vs Skill:**
- CLAUDE.md: "常にXする"ルール → 毎セッション自動読み込み
- Skill: 参照資料・ワークフロー → オンデマンド読み込み
- **目安**: CLAUDE.md は500行以下に保つ。超えたらSkillに移す

**Skill vs Subagent:**
- Skill: 再利用可能なコンテンツ（任意のコンテキストで読み込み可能）
- Subagent: コンテキスト分離（作業が別で実行され、要約のみ返る）

**Subagent vs Agent Team:**
- Subagent: 結果のみが重要な focused タスク
- Agent Team: チームメイト間のディスカッションと協力が必要な複雑な作業

**MCP vs Skill:**
- MCP: 外部サービスとの接続（能力）
- Skill: 接続の効果的な使い方の知識（知識）

---

## 11. 一般的なワークフロー

### コードベース理解

```
give me an overview of this codebase
explain the main architecture patterns used here
what are the key data models?
how is authentication handled?
```

### バグ修正

1. エラーを共有 → 2. 修正提案を求める → 3. 修正を適用 → 4. テストで検証

### リファクタリング

1. レガシーコード特定 → 2. 推奨事項取得 → 3. 変更適用 → 4. テスト検証

### テスト作成

1. 未テストコード特定 → 2. テストスカフォールド生成 → 3. エッジケース追加 → 4. 実行＆修正

### PR 作成

```
/commit-push-pr
```
または段階的に: 変更要約 → PR作成 → 説明文強化

### Git Worktrees で並列作業

```bash
git worktree add ../project-feature-a -b feature-a
cd ../project-feature-a && claude
```

### ヘッドレスモード

```bash
# 一発クエリ
claude -p "このプロジェクトの説明"

# 構造化出力
claude -p "全APIエンドポイント一覧" --output-format json

# ストリーミング
claude -p "ログファイル分析" --output-format stream-json
```

### 大規模バッチ処理

```bash
for file in $(cat files.txt); do
  claude -p "Migrate $file from React to Vue." \
    --allowedTools "Edit,Bash(git commit *)"
done
```

### Extended Thinking（拡張思考）

- デフォルトで有効
- `Option+T`/`Alt+T` でトグル
- `Ctrl+O` で思考プロセスを表示
- Opus 4.6: adaptive reasoning（effort level で制御: low/medium/high）
- `MAX_THINKING_TOKENS` 環境変数で制限可能（Opus 4.6 では 0 以外は無視）

---

## 12. アンチパターンと回避策

### キッチンシンクセッション

**問題**: 1つのセッションで無関係なタスクを混在させる。コンテキストが無関係な情報で溢れる。

**対策**: `/clear` を無関係なタスク間で実行する。

### 繰り返し修正

**問題**: Claude が間違い→修正→まだ間違い→修正…。コンテキストが失敗したアプローチで汚染される。

**対策**: 2回の修正失敗後、`/clear` して学んだことを活かしたより良い初期プロンプトで再開。

### 過剰な CLAUDE.md

**問題**: CLAUDE.md が長すぎて重要なルールがノイズに埋もれる。

**対策**: 無慈悲に剪定。Claude が指示なしで正しく動作するなら削除するか Hook に変換。

### 信頼→検証のギャップ

**問題**: もっともらしい実装がエッジケースを処理しない。

**対策**: 常に検証手段（テスト、スクリプト、スクリーンショット）を提供。検証できなければ出荷しない。

### 無限探索

**問題**: スコープなしの「調査」で数百ファイルを読み込み、コンテキストが枯渇。

**対策**: 調査のスコープを狭めるか、サブエージェントを使ってメインコンテキストを保護。

---

## 13. コスト最適化とパフォーマンス

### コンテキストコスト管理

- CLAUDE.md を短く保つ（500行以下）
- 不要な MCP サーバーを切断する（`/mcp` で確認）
- `disable-model-invocation: true` で手動呼び出し専用スキルのコストをゼロにする
- サブエージェントを活用してメインコンテキストの消費を抑える
- Hook は外部で実行されるためコンテキストコストがゼロ

### モデル選択

- **Haiku**: 高速・低コスト → Explore エージェント、簡単な検索
- **Sonnet**: バランス型 → 一般的な開発、コードレビュー
- **Opus**: 最高性能 → 複雑なアーキテクチャ決定、難しいバグ

### ヘッドレスモードの活用

- CI/CDパイプラインで `claude -p` を使用
- `--allowedTools` でバッチ操作時の権限を制限
- `--dangerously-skip-permissions` はインターネットアクセスのないサンドボックス内のみで使用

### CLI ツールの活用

- `gh`（GitHub CLI）、`aws`、`gcloud`、`sentry-cli` などを積極的に活用
- CLI ツールはコンテキスト効率が最も高い外部サービス連携手段
- 未知の CLI ツールも `--help` で学習させられる

---

## 付録: 設定ファイル一覧

| ファイル | 場所 | 用途 |
|---------|------|------|
| `CLAUDE.md` | プロジェクトルート | プロジェクト規約・指示 |
| `~/.claude/CLAUDE.md` | ホーム | グローバル指示 |
| `CLAUDE.local.md` | プロジェクトルート | 個人用プロジェクト指示 |
| `.claude/settings.json` | プロジェクト | プロジェクト設定（共有可） |
| `.claude/settings.local.json` | プロジェクト | 個人用プロジェクト設定 |
| `~/.claude/settings.json` | ホーム | グローバル設定 |
| `~/.claude.json` | ホーム | MCP サーバー設定（user/local） |
| `.mcp.json` | プロジェクトルート | MCP サーバー設定（project） |
| `.claude/skills/` | プロジェクト | プロジェクトスキル |
| `~/.claude/skills/` | ホーム | 個人スキル |
| `.claude/agents/` | プロジェクト | プロジェクトサブエージェント |
| `~/.claude/agents/` | ホーム | 個人サブエージェント |

---

## 付録: よく使うコマンド・ショートカット

| コマンド/ショートカット | 用途 |
|---------------------|------|
| `/init` | CLAUDE.md の自動生成 |
| `/clear` | コンテキストのリセット |
| `/compact <instructions>` | 手動コンパクション |
| `/rewind` / `Esc+Esc` | チェックポイントに戻る |
| `/hooks` | フック管理メニュー |
| `/agents` | サブエージェント管理 |
| `/mcp` | MCP サーバー管理 |
| `/permissions` | 権限管理 |
| `/rename` | セッション名変更 |
| `/resume` | セッション選択・再開 |
| `/statusline` | ステータスライン設定 |
| `/plugin` | プラグインマーケットプレイス |
| `Shift+Tab` | 権限モード切替（Normal→Auto-Accept→Plan） |
| `Ctrl+G` | プランをエディタで開く |
| `Ctrl+O` | verbose モード切替 |
| `Ctrl+B` | タスクをバックグラウンドに移動 |
| `Option+T` / `Alt+T` | thinking モード切替 |
| `Esc` | Claude を途中停止 |
| `claude --continue` | 最新会話を再開 |
| `claude --resume` | 会話選択して再開 |
| `claude --from-pr 123` | PR に紐づいたセッション再開 |
| `claude -p "prompt"` | ヘッドレスモード |
| `claude --permission-mode plan` | Plan Mode で起動 |
