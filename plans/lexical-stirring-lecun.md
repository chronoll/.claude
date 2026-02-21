# Claude Code 設定改善計画

## Context

**目的**: 「要件を渡したり相談するだけで、既存のコードやアーキテクチャパターンに沿いながら最適な実装が出来上がる」を実現するための Claude Code 設定改善。

**現状の課題**:
- CLAUDE.md + 11 docs（計 ~1060行）が毎セッション全量ロードされ、コンテキスト圧迫
- 大きなドキュメント（code-patterns 405行, new-page-checklist 201行, component-catalog 114行）は実装時のみ必要
- Commands は旧形式。Skills の `context: fork`（サブエージェント実行）や supporting files が活用されていない
- 仕様設計フェーズのワークフローが未整備（仕様 → 実装 → レビューの一気通貫がない）
- `@docs/screen-spec-template.md` が壊れた参照（実体は `docs/templates/screen-spec-template.md`）
- implement-page にテスト・レビュー・git ステップが欠落

---

## 提案一覧

| # | 提案 | 対象ファイル | 優先度 |
|---|------|------------|--------|
| 1 | CLAUDE.md のコンテキスト最適化 | `CLAUDE.md` | 高 |
| 2 | implement-page の Skills 化 + 強化 | `.claude/skills/implement-page/SKILL.md` | 高 |
| 3 | 画面仕様設計スキルの新設 | `.claude/skills/design-spec/SKILL.md` | 高 |
| 4 | レビューコマンドの Skills 化 | `.claude/skills/review-*/SKILL.md` | 中 |
| 5 | onboarding コマンドの廃止 | `.claude/commands/onboarding.md` | 低 |
| 6 | Compaction Hook の追加 | `.claude/settings.local.json` | 中 |

---

## 提案1: CLAUDE.md のコンテキスト最適化

### 目的
毎セッションで ~1060行ロードされるコンテキストを ~340行に削減（約68%削減）。実装時にのみ必要な大型ドキュメントは Skills の supporting files に移動し、オンデマンドで読み込ませる。

### 変更内容

**CLAUDE.md から以下の @docs 参照を削除**（Skills に移動するため）:
- `@docs/code-patterns.md`（405行） → implement-page / review スキルで参照
- `@docs/new-page-checklist.md`（201行） → implement-page スキルで参照
- `@docs/component-catalog.md`（114行） → implement-page スキルで参照
- `@docs/screen-spec-template.md`（壊れた参照） → design-spec スキルで参照

**CLAUDE.md に残す @docs 参照**（毎セッション必要）:
- `@docs/auth.md`（9行）
- `@docs/ci-cd.md`（8行）
- `@docs/code-format.md`（10行）
- `@docs/error-handling.md`（7行）
- `@docs/model-helper.md`（8行）
- `@docs/environment.md`（27行）
- `@docs/testing.md`（38行）
- `@docs/git-conventions.md`（26行）

**CLAUDE.md に追加するセクション**:
```markdown
### スキルによるワークフロー

実装タスクでは以下のスキルが利用可能。各スキルは必要なリファレンスドキュメントを自動的に参照する:

- `/design-spec` - 画面仕様の設計・検討
- `/implement-page` - 仕様書に基づく画面実装
- `/review-impl` - 実装のセルフレビュー（自動修正あり）
- `/review-structure` - 構造レビュー（レポートのみ）
- `/review-consistency` - Vuetify 一貫性レビュー（レポートのみ）
```

### 対象ファイル
- `CLAUDE.md`（編集）

---

## 提案2: implement-page の Skills 化 + 強化

### 目的
- Supporting files として大型ドキュメントを参照（CLAUDE.md からの削減分）
- テスト・レビュー・git ステップを追加して一気通貫ワークフローを実現
- `context: main`（ファイル編集が必要なため）

### ファイル構成
```
.claude/skills/implement-page/
  SKILL.md
```

### SKILL.md の内容

```markdown
---
name: implement-page
description: 画面仕様書に基づいて、既存のコード・アーキテクチャパターンに沿った画面実装を行う
context: main
---

仕様書の内容: $ARGUMENTS

以下の手順で画面実装を行ってください。

## 参照ドキュメント

以下のドキュメントを実装開始前に読み込むこと:
- `docs/new-page-checklist.md` - 必要ファイルの一覧と標準パターン
- `docs/component-catalog.md` - 再利用可能コンポーネントカタログ
- `docs/code-patterns.md` - 既存コードのパターンと傾向

## Phase 1: 仕様の理解と実装計画

1. 仕様書を読み、必要なページ（一覧・新規・編集・詳細）を特定する
2. `docs/new-page-checklist.md` を参照し、作成が必要な全ファイルを列挙する
3. `docs/component-catalog.md` を参照し、再利用すべき既存コンポーネントを特定する
4. `docs/code-patterns.md` を参照し、既存パターンとの整合性を確認する
5. 同じドメイン・用途の既存ページを最低2つ特定し、実装の参考にする
6. 実装計画をユーザーに提示し、承認を得る

## Phase 2: 実装（以下の順序で進める）

### Step 1: model-helper
- 定数定義（列挙型 + 逆引きマッピング + セレクト用配列の3点セット）
- ヘルパー関数
- エクスポートは `export const` / `export function` のインライン形式

### Step 2: store（複数形 → 単数形の順）
- 複数形ストア: pagination + list パターン、response.data.data でデータ取得
- 単数形ストア: getter/setter ペア（foo → setFoo）、createEmpty mutation 必須
- import: `import pagination from '~/model-helper/pagination'`（デフォルトエクスポート）
- 非同期: 単純な fetch は .then()、複雑な処理のみ async/await

### Step 3: page-organisms コンポーネント
- mapBinders で Vuex 双方向バインディング
- ValidationObserver/ValidationProvider でフォームバリデーション
- template → script → style の順序

### Step 4: pages
- 一覧: fetch + mapGetters + watchQuery + head
- 新規/編集: leaveGuardMixin + validate（編集のみ）+ head
- 成功通知: `this.$store.commit('http-success/setMessage', { message })`

### Step 5: ACL 登録（忘れると画面にアクセスできない）
- model-helper/page-acl.js にルート名と roles を追加
- ルート名は Nuxt 自動生成規則に従う（パスを `-` で結合）

### Step 6: メニュー登録（サイドバーに表示する場合）
- model-helper/menu.js の MENU_LIST に追加

## Phase 3: 検証

1. 全ファイルが作成されたか `docs/new-page-checklist.md` で確認
2. page-acl.js に全ルートが登録されているか確認
3. lint を実行: `npm run lint -- --fix`
4. model-helper に複雑なロジックがある場合、`test/model-helper/` にテストを追加する
   - `test.each` を使った table-driven test 形式で記述する
   - テストを書いたら `npm test` で実行し、パスを確認する

## Phase 4: セルフレビュー

実装完了後、以下の観点でセルフレビューを実施し、問題があれば自動修正する:

### ファイル構成の完全性
- `docs/new-page-checklist.md` の全項目が満たされているか
- page-acl.js に全ルートが登録されているか（ルート名が正確か）
- menu.js にメニューエントリが追加されているか

### 既存パターンとの整合性
- store の非同期は .then() パターンか（複雑な場合のみ async/await）
- lodash は `import _ from 'lodash'` か
- API レスポンスは `response.data.data` でアクセスしているか
- pagination は `pagination.parsePagination(page, response)` を使っているか
- import パスは `~/` エイリアスか（相対パス不使用）
- 成功通知は `http-success/setMessage` か
- コメントは必要最小限か（原則書かない）

### コンポーネント実装
- SFC 順序: template → script → style
- script 内オプション順序が既存と一致しているか
- Props はオブジェクト形式（type + default/required）か
- 命名: `d-` プレフィックス + kebab-case か

### store 実装
- 単数形/複数形の命名が正しいか
- getter `foo` に対して mutation が `setFoo` か
- `createEmpty` mutation が定義されているか（新規作成がある場合）
- `import pagination from '~/model-helper/pagination'` か

問題が見つかった場合は自動修正し、修正内容をユーザーに報告する。
```

### 旧コマンドの扱い
- `.claude/commands/implement-page.md` → 削除（Skills に移行）
- `.claude/commands/review-impl.md` → 削除（implement-page の Phase 4 に統合）

### 対象ファイル
- `.claude/skills/implement-page/SKILL.md`（新規作成）
- `.claude/commands/implement-page.md`（削除）
- `.claude/commands/review-impl.md`（削除）

---

## 提案3: 画面仕様設計スキルの新設

### 目的
「要件を渡したり相談する」フェーズを構造化する。ユーザーの要件を受け取り、既存パターンを参照しながら画面仕様書を設計する。出力は `/implement-page` に直接渡せる形式。

### ファイル構成
```
.claude/skills/design-spec/
  SKILL.md
```

### SKILL.md の内容

```markdown
---
name: design-spec
description: ユーザーの要件を元に、既存パターンに沿った画面仕様書を設計する
context: main
---

ユーザーの要件: $ARGUMENTS

以下の手順で画面仕様書を設計してください。

## 参照ドキュメント

以下のドキュメントを設計開始前に読み込むこと:
- `docs/templates/screen-spec-template.md` - 画面仕様書テンプレート
- `docs/component-catalog.md` - 利用可能なコンポーネント
- `docs/new-page-checklist.md` - ページ構成要素の全体像

## Phase 1: 要件のヒアリング

ユーザーの要件から以下を確認し、不明点があれば質問する:
- 画面の目的と対象ユーザー
- 必要なページの種類（一覧・作成・編集・詳細のどれが必要か）
- 主要エンティティとフィールド
- API エンドポイント（既存 or 新規）
- アクセス権限

## Phase 2: 類似機能の調査

要件に最も近い既存機能を特定し、参考にする:

1. `pages/` ディレクトリから類似の画面構成を持つページを2-3個特定する
2. 特定したページの実装を読み、以下を把握する:
   - 使用しているコンポーネント
   - store の構成
   - 表示形式（テーブル / カード / 特殊レイアウト）
3. 類似機能との差異を明確にする

## Phase 3: 仕様書の作成

`docs/templates/screen-spec-template.md` のテンプレートに沿って仕様書を作成する。
以下の点に特に注意:

- **既存パターンの活用**: 類似機能で使われている表示形式・コンポーネントを優先的に採用
- **セクションの取捨選択**: テンプレートの全セクションを埋める必要はない。不要なセクションは省略する
- **具体的な値**: state の値・表示テキスト・色、per の件数、フォーマット形式などを明示する
- **判断根拠の提示**: 「既存の○○ページと同じ形式」のように、参考にした既存機能を明記する

## Phase 4: レビューと確定

作成した仕様書をユーザーに提示し、以下を確認する:
- 要件の漏れがないか
- 表示形式・操作の方針に同意するか
- 追加の要望はないか

ユーザーの承認を得たら、仕様書を確定する。
確定した仕様書はそのまま `/implement-page` に渡せる形式になっている旨を伝える。
```

### 対象ファイル
- `.claude/skills/design-spec/SKILL.md`（新規作成）

---

## 提案4: レビューコマンドの Skills 化

### 目的
`context: fork` でサブエージェントとして実行することで、メインコンテキストを消費せずにレビューを実行する。レビューは多数の既存ファイルを読む必要があるため、独立したコンテキストウィンドウで実行するのが適切。

### 4-A: review-structure

```
.claude/skills/review-structure/
  SKILL.md
```

SKILL.md の frontmatter:
```yaml
---
name: review-structure
description: 新規・変更コンポーネントの構造レビュー。既存の兄弟コンポーネントと比較して責務・依存関係・階層の適切さを検証する
context: fork
---
```

本文は現在の `.claude/commands/review-structure.md` の内容をそのまま移行し、冒頭に以下を追加:
```markdown
## 参照ドキュメント
以下のドキュメントをレビュー開始前に読み込むこと:
- `docs/code-patterns.md` - 既存コードのパターンと傾向
- `docs/component-catalog.md` - 再利用可能コンポーネントカタログ
- `components/README.md` - Atomic Design ガイドライン
```

### 4-B: review-consistency

```
.claude/skills/review-consistency/
  SKILL.md
```

SKILL.md の frontmatter:
```yaml
---
name: review-consistency
description: 新規・変更コンポーネントの Vuetify プロパティ・レイアウトパターンの一貫性レビュー
context: fork
---
```

本文は現在の `.claude/commands/review-consistency.md` の内容をそのまま移行し、冒頭に以下を追加:
```markdown
## 参照ドキュメント
以下のドキュメントをレビュー開始前に読み込むこと:
- `docs/code-patterns.md` - 既存コードのパターンと傾向
```

### 旧コマンドの扱い
- `.claude/commands/review-structure.md` → 削除
- `.claude/commands/review-consistency.md` → 削除

### 対象ファイル
- `.claude/skills/review-structure/SKILL.md`（新規作成）
- `.claude/skills/review-consistency/SKILL.md`（新規作成）
- `.claude/commands/review-structure.md`（削除）
- `.claude/commands/review-consistency.md`（削除）

---

## 提案5: onboarding コマンドの廃止

### 理由
CLAUDE.md と @docs 参照は毎セッション自動ロードされるため、「読み込み」を指示する onboarding コマンドは実質的に不要。Skills に移行した大型ドキュメントも、スキル実行時に自動で参照される。

### 代替
CLAUDE.md の「スキルによるワークフロー」セクション（提案1で追加）が onboarding の役割を担う。

### 対象ファイル
- `.claude/commands/onboarding.md`（削除）

---

## 提案6: Compaction Hook の追加

### 目的
長時間の実装セッションでコンテキストが圧縮される際に、重要なルールがリマインドされるようにする。

### 変更内容

`.claude/settings.local.json` の `hooks` に以下を追加:

```json
{
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "Edit|Write",
        "hooks": [
          {
            "type": "command",
            "command": "file=$(jq -r '.tool_input.file_path') && [[ \"$file\" =~ \\.(js|vue)$ ]] && cd \"$CLAUDE_PROJECT_DIR\" && npx eslint --fix \"$file\" 2>&1 || true"
          }
        ]
      }
    ],
    "Compaction": [
      {
        "matcher": "",
        "hooks": [
          {
            "type": "command",
            "command": "echo '[REMINDER] コンテキスト圧縮が発生しました。以下を再確認してください: (1) page-acl.js への ACL 登録漏れがないか (2) 既存パターンに沿っているか (3) docs/code-patterns.md のルールに従っているか'"
          }
        ]
      }
    ]
  }
}
```

### 対象ファイル
- `.claude/settings.local.json`（編集）

---

## 実装順序

```
Phase 1（基盤整備）:
  1. CLAUDE.md の @docs 参照を整理（提案1）
  2. .claude/settings.local.json にフック追加（提案6）

Phase 2（スキル作成）:
  3. design-spec スキルの新設（提案3）
  4. implement-page のスキル化（提案2）

Phase 3（レビュースキル移行）:
  5. review-structure のスキル化（提案4-A）
  6. review-consistency のスキル化（提案4-B）

Phase 4（クリーンアップ）:
  7. 旧コマンドの削除（implement-page, review-impl, review-structure, review-consistency, onboarding）
```

---

## 検証方法

1. **コンテキスト削減の確認**: CLAUDE.md の @docs 参照が4つ減っていること
2. **スキルの動作確認**: `/design-spec テスト要件` `/implement-page テスト仕様` で正常にスキルが起動すること
3. **レビュースキルの fork 動作確認**: `/review-structure` `/review-consistency` がサブエージェントとして実行され、メインコンテキストに影響しないこと
4. **Compaction Hook の確認**: 長いセッションでコンテキスト圧縮時にリマインダーが表示されること
5. **ワークフロー E2E 確認**: `/design-spec` → 仕様確定 → `/implement-page` → `/review-structure` → `/review-consistency` の一連のフローが機能すること

---

## 完成後のファイル構成

```
.claude/
  settings.local.json              # ESLint hook + Compaction hook
  commands/                        # 空（全コマンドをスキルに移行済み）
  skills/
    design-spec/
      SKILL.md                     # 画面仕様設計スキル（context: main）
    implement-page/
      SKILL.md                     # 画面実装スキル（context: main、review-impl 統合済み）
    review-structure/
      SKILL.md                     # 構造レビュー（context: fork）
    review-consistency/
      SKILL.md                     # 一貫性レビュー（context: fork）
```

## リスクと対策

| リスク | 対策 |
|--------|------|
| Skills の `docs/` 参照が正しく解決されない | SKILL.md 内でフルパスを指定（`docs/code-patterns.md`）。動作しなければ Read ツールでの明示的読み込みを指示 |
| `context: fork` でレビュー品質が低下 | 問題があれば `context: main` に変更。fork は Explore エージェント相当で読み取り専用タスクに適している |
| 旧コマンドと新スキルの名前衝突 | スキルを先に作成 → 動作確認 → 旧コマンド削除の順で移行 |
| CLAUDE.md から大型ドキュメントを外すことで通常の質問応答品質が低下 | アーキテクチャパターンの要約（ページ実装パターン、Vuex ストアパターン等）は CLAUDE.md に残すため、基本的な質問には影響なし。詳細パターンが必要な場合はスキル経由で読み込まれる |
