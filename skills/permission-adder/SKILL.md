---
name: permission-adder
description: >
  Claude Codeのpermission要求テキストを貼り付けるだけで、settings.jsonにallow設定を追加するスキル。
  「この権限追加して」「permission通して」「これ許可して」「allow追加して」「権限追加」
  「permissionに入れて」「設定に追加して」など、permission要求のテキストと一緒に許可追加の意図が
  感じられたら発火する。permission要求テキストがなくても「pnpmのpermission追加して」のように
  ツール名やコマンド名が指定されていれば発火する。
  ただし、permissionの削除・確認・一覧表示だけの場合や、hooks/env等の他の設定変更では発火しない
  （それらはupdate-configの領域）。
---

# Permission Adder

Claude Codeのpermission要求テキストからallow設定を自動生成し、設定ファイルに追加するスキル。

## 手順

### 1. 入力の解析

ユーザーが貼り付けたテキストからツール名とコマンド/引数を抽出する。

想定される入力形式：

- **permissionダイアログのコピペ**: `Allow Bash: pnpm test --coverage` や `Bash(command="pnpm test --coverage")`
- **ツールコール形式**: `Bash(pnpm test --coverage)`
- **自然言語**: 「pnpm testのpermission追加して」
- **コマンドだけ**: `pnpm test --coverage`
- **パスアクセスのプロンプト**: `Claude requested permissions to write to /path/to/dir`、`Yes, and always allow access to X/ from this project`

ツール種別を判定する：

- **Bash**: コマンド文字列を含む → `Bash(パターン *)`
- **Read**: ファイル/ディレクトリの読み取りアクセス → `Read(パスパターン)`
- **Write**: ファイル/ディレクトリの書き込みアクセス → `Write(パスパターン)`
- **Edit**: ファイル/ディレクトリの編集アクセス → `Edit(パスパターン)`
- **mcp__***: MCPツール名 → そのまま `mcp__server__tool`
- **WebFetch**: ドメイン指定 → `WebFetch(domain:xxx)`
- **その他のツール**: Search, Grep, WebSearch等 → ツール名そのまま

### 2. パターンの生成

#### Bashコマンドの場合

コマンドをトークン分割し、2つのワイルドカード候補を提示する。

例: `pnpm install --save-dev vitest` の場合

```
以下のどちらのパターンで追加しますか？

1. Bash(pnpm *)          ← pnpmの全サブコマンドを許可
2. Bash(pnpm install *)  ← pnpm installのみ許可（引数は自由）

保存先: .claude/settings.local.json（ローカル）
「グローバル」と言われたら ~/.claude/settings.json に変更
```

- 候補1: 第1トークン + ` *`（広い）
- 候補2: 第1〜2トークン + ` *`（狭い）
- トークンが1つしかない場合（例: `pwd`）は候補1のみ提示
- **重要**: スペース区切り `Bash(cmd *)` が正規フォーマット。コロン区切り `Bash(cmd:*)` はレガシー（非推奨）

#### パスベースのアクセス（Read/Write/Edit）の場合

パスパターンを生成する。パスの書き方：

| 記法 | 意味 | 例 |
|------|------|-----|
| `//path` | ファイルシステムの絶対パス | `Read(//Users/alice/secrets/**)` |
| `~/path` | ホームディレクトリ相対 | `Read(~/.claude/**)` |
| `/path` | プロジェクトルート相対 | `Edit(/.claude/skills/**)` |
| `path` | カレントディレクトリ相対 | `Read(*.env)` |

- `*` — 単一ディレクトリ内のマッチ
- `**` — 再帰的マッチ（サブディレクトリを含む）
- **Glob/Grep のアクセス制御は `Read()` で行う**（Glob/Grep 専用の設定はない）

2つの候補を提示する：

```
以下のどちらのパターンで追加しますか？

1. Read(~/.claude/**)           ← ~/.claude/ 配下すべて
2. Read(~/.claude/plugins/**)   ← plugins/ 配下のみ

保存先: .claude/settings.local.json（ローカル）
```

#### MCP/WebFetch/その他ツールの場合

ワイルドカード選択不要。そのまま追加内容を提示する。

### 3. 保存先の決定

- **デフォルト**: `.claude/settings.local.json`（プロジェクトローカル）
- ユーザーが「グローバル」「global」「全プロジェクト」と指定した場合: `~/.claude/settings.json`

### 4. ユーザー確認

追加内容と保存先を明示して確認を求める。

```
以下を追加します：

  パターン: Read(~/.claude/**)
  保存先:   ~/.claude/settings.json

OKですか？
```

### 5. 設定ファイルの更新

確認を得たら設定ファイルを更新する。

- ファイルが存在する場合はReadで読み込み、`permissions.allow` 配列に追記
- ファイルが存在しない場合は `{"permissions": {"allow": []}}` を新規作成してから追記
- 既に同じパターンが存在する場合は「既に登録済みです」と報告して追記しない
- 追加するパターンが既存のより広いパターンに包含される場合（例: `Read(~/.claude/**)` が既にあるのに `Read(~/.claude/plugins/**)` を追加しようとする場合）、その旨を伝える

### 6. 完了報告

追加したパターンとファイルパスを簡潔に報告する。

## 全フォーマット一覧

| ツール種別 | フォーマット | 例 |
|-----------|------------|-----|
| Bash | `Bash(cmd *)` | `Bash(git commit *)`, `Bash(pnpm *)` |
| Read | `Read(パスパターン)` | `Read(~/.claude/**)`, `Read(/src/**)` |
| Write | `Write(パスパターン)` | `Write(~/.claude/**)`, `Write(/tmp/**)` |
| Edit | `Edit(パスパターン)` | `Edit(/app/**)`, `Edit(~/.zshrc)` |
| WebFetch | `WebFetch(domain:ドメイン)` | `WebFetch(domain:github.com)` |
| WebSearch | `WebSearch` | `WebSearch` |
| MCP | `mcp__server__tool` | `mcp__notion__notion-search` |
| Search/Glob | `Read()` で制御 | `Read(~/.claude/plugins/cache/**)` |
| Grep | `Read()` で制御 | `Read(/src/**)` |

## 注意点

- 設定ファイルのJSON構造を壊さないよう、必ずReadで既存内容を確認してからWriteする
- `permissions.deny` には触れない。allowのみ操作する
- hookやenv等の他の設定項目には触れない
- 危険なパターン（`Bash(rm *)` `Bash(sudo *)` 等）の場合は警告を出すが、ユーザーが明示的に承認すれば追加する
- Bashパターンはスペース区切り `Bash(cmd *)` を使う（コロン区切り `:*` はレガシー非推奨）
