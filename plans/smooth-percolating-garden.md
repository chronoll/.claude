# Plan: selections 画面仕様書の作成

## Context

別リポジトリで管理している `/selections/:id` という Web ページの管理画面として、ダッシュボードに `/selections` 一覧ページを新設する。`/curations` が `/curations/:id` Web ページの管理画面一覧であるのと同じ構造。

menu.js にはすでに「セレクション」エントリが存在するが、ページ・ストア・コンポーネントは一切未実装。

API は `GET /dashboard/seo_target_keywords`（仕様: `docs/api/get-seo-target-keywords.md`）を使用する。

## やること

`docs/page-specs/selections.md` に、`docs/templates/screen-spec-template.md` テンプレートに沿った画面仕様書を作成する。

## 仕様書ドラフト

以下の内容で `docs/page-specs/selections.md` を作成する。

---

### 1. 画面概要

- **画面名**: セレクション管理
- **ドメイン知識**:
  - SEO対象キーワード（`seo_target_keyword`）は、検索エンジン経由の流入を狙って管理者が登録するキーワード
  - 各キーワードには `keyword`（SEO対象キーワード）と `normalized_keyword`（記事生成用キーワード）がある
  - 1つのキーワードに対して生成リスト（`generated_list`）が 0件 or 1件紐づく（LEFT JOIN、ユニーク制約）
  - `seo_target_keyword.state`: `0`=未作成、`1`=作成済み
  - `generated_list.state`: `0`=無効、`1`=有効
  - `generated_list` が null の場合、まだ生成リストが作成されていない状態
- **対象ユーザー・利用シーン**: SEO担当者が、SEO対象キーワードの一覧と生成リストの紐付け状況を確認する

### 2. 画面構成

- **ページ**: 一覧のみ（`/selections`）
- **ページタイトル**: 「セレクション一覧」
- **アクセス権限**: roles: admin, owner, leader, member（cx: false, point: false）
- **メニュー**: 既存エントリ（「セレクション」, `/selections`, visibleInPrd: true）をそのまま使用

### 3. API

| 操作 | エンドポイント | API仕様書 |
|------|---------------|-----------|
| 一覧取得 | `GET /dashboard/seo_target_keywords` | `@docs/api/get-seo-target-keywords.md` |

- **関連データの取得**: なし
- **型変換方針**:
  - `id`: 文字列のまま保持（数値変換しない）
  - `state`（seo_target_keyword / generated_list ともに）: 文字列 `"0"`, `"1"` → `parseInt` で数値に変換し、既存の state 定数パターンに合わせる

### 4. 一覧ページの仕様

- **表示形式**: カード形式（curations と同じパターン）
- **ヘッダー右エリア**:
  - 検索テキストフィールド（`v-text-field` + `mdi-magnify` アイコン、Enter で検索実行）
  - 新規作成ボタン: なし
- **カード表示内容**:

| 表示項目 | フィールド | 表示変換 | 備考 |
|---------|-----------|---------|------|
| ID | `id` | そのまま表示 | `mdi-link-variant` アイコン付き |
| SEO対象キーワード | `keyword` | そのまま表示 | 太字 |
| 記事生成用キーワード | `normalized_keyword` | そのまま表示 | |
| キーワード状態 | `state` | チップ表示 | 下記参照 |
| 生成リストタイトル | `generated_list.title` | そのまま表示 | generated_list が null → 「-」 |
| 生成リスト状態 | `generated_list.state` | チップ表示 | generated_list が null → 非表示 |
| 生成リスト作成日時 | `generated_list.created_at` | `YYYY/MM/DD HH:mm` | generated_list が null → 非表示 |
| 生成リスト更新日時 | `generated_list.updated_at` | `YYYY/MM/DD HH:mm` | generated_list が null → 非表示 |
| 生成リスト更新者 | `generated_list.updated_by_admin_user_name` | そのまま表示 | 省略時（omitempty）→ 空欄 |

- **per**: 50（API デフォルト）
- **ページネーション**: あり（`d-pagination` コンポーネント）
- **検索**: テキスト検索あり、Enter キーでトリガー、`watchQuery: ['page', 'q']`
- **空状態**: データ 0件「データがありません」/ 検索結果 0件「検索結果がありません」
- **行クリック時の動作**: なし（編集・詳細ページは未実装のため）
- **state の表示形式**:

  **seo_target_keyword.state:**
  | 値 | 表示テキスト | 色 |
  |----|------------|-----|
  | 0 | 未作成 | grey |
  | 1 | 作成済み | green |

  **generated_list.state:**
  | 値 | 表示テキスト | 色 |
  |----|------------|-----|
  | 0 | 無効 | grey |
  | 1 | 有効 | green |

- **行アクション**: なし

### 5〜7: 該当なし（一覧ページのみ）

### 8. その他・実装上の注意点

- ストアファイル名は `store/selections.js`（ページパスに合わせる）。内部で `/seo_target_keywords` API を呼び出す
- model-helper は `model-helper/selection.js` に state 定数・変換関数を定義
- カードコンポーネントは `components/page-organisms/selections/d-selection-card.vue` として新規作成
- `generated_list` は null になりうるため、カードコンポーネント内で必ず null チェックを行う
- `updated_by_admin_user_name` はキー自体が省略される場合がある（omitempty）
- API の検索（`q`）は `keyword`, `normalized_keyword`, `generated_lists.title` に対する OR 部分一致検索。curations のように fetch/search アクションを分ける必要はなく、`q` パラメータの有無で統一的に処理できる
- menu.js のエントリは既存のものをそのまま使用（変更不要）

---

## 実装時に作成・変更するファイル

| ファイル | 操作 | 内容 |
|---------|------|------|
| `docs/page-specs/selections.md` | 新規 | 本プランの仕様書ドラフト |
| `pages/selections/index.vue` | 新規 | 一覧ページ（実装時） |
| `store/selections.js` | 新規 | 一覧用ストア（実装時） |
| `model-helper/selection.js` | 新規 | state 定数・ヘルパー（実装時） |
| `components/page-organisms/selections/d-selection-card.vue` | 新規 | カードコンポーネント（実装時） |
| `model-helper/page-acl.js` | 変更 | `selections` ルートの ACL 追加（実装時） |
| `model-helper/menu.js` | 変更不要 | エントリ既存 |

## 今回の作業範囲

仕様書（`docs/page-specs/selections.md`）の作成のみ。実装は `/implement-page` で別途行う。

## 検証方法

- テンプレート（`docs/templates/screen-spec-template.md`）の全セクションに対して過不足がないか確認
- API 仕様書（`docs/api/get-seo-target-keywords.md`）との整合性確認
- curations 一覧ページとの構造的一貫性確認
