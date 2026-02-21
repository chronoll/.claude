# `/selections/new` セレクション一括登録ページ 実装計画

## Context

ブランチ `topic/create-selections-new-page` でセレクション機能を実装中。一覧ページ（`pages/selections/index.vue`）は完成済み。次のステップとして、CSVファイルをアップロードしてキーワードを一括登録する新規作成ページ `/selections/new` を追加する。

API は `POST /dashboard/seo_target_keywords/upload_csv`（multipart/form-data、フィールド名 `csv`）。成功時 `{"data": null}`、エラー時 `{"message": "..."}` で 400 系を返す。

**追加要件**: サーバー送信前にフロント側でできる範囲の CSV バリデーションを行う。

## 作成・変更ファイル

| ファイル | 操作 | 内容 |
|---------|------|------|
| `model-helper/selection.js` | **変更** | CSV バリデーション関数 + 定数を追加 |
| `test/model-helper/selection.spec.js` | **新規** | `validateSeoTargetKeywordsCsv` のテスト |
| `pages/selections/new.vue` | **新規** | 一括登録ページ |

ACL（`selections-new`）は `model-helper/page-acl.js:539-541` に登録済み。メニューも対応済み。

---

## Step 1: `model-helper/selection.js` にバリデーション関数を追加

### 追加する定数

既存の `GENERATED_LIST_STATE_COLOR` 定義の後に追加:

```javascript
const CSV_MAX_FILE_SIZE = 10 * 1024 * 1024
const CSV_HEADER = 'keyword,normalized_keyword'
const CSV_KEYWORD_MAX_LENGTH = 64
```

### 追加する関数: `validateSeoTargetKeywordsCsv(text)`

エラーメッセージはサーバー側（`docs/api/post-seo-target-keywords-upload-csv.md`）と同一文言に合わせる。

```javascript
function validateSeoTargetKeywordsCsv(text) {
  const errors = []
  const lines = text.replace(/\r\n/g, '\n').replace(/\r/g, '\n').split('\n')

  // 末尾の空行を除去
  while (lines.length > 0 && lines[lines.length - 1].trim() === '') {
    lines.pop()
  }

  if (lines.length === 0) {
    return ['CSVファイルのヘッダーがありません']
  }

  if (lines[0].trim() !== CSV_HEADER) {
    return ['CSVファイルのヘッダーが不正です']
  }

  if (lines.length < 2) {
    return ['CSVファイルが空です']
  }

  const seenKeywords = new Set()

  for (let i = 1; i < lines.length; i++) {
    const lineNum = i + 1
    const columns = lines[i].split(',')
    const keyword = (columns[0] || '').trim()
    const normalizedKeyword = (columns[1] || '').trim()

    if (!keyword || !normalizedKeyword) {
      errors.push(`${lineNum}行目: キーワードと記事生成用キーワードは必須です`)
      continue
    }

    if (keyword.length > CSV_KEYWORD_MAX_LENGTH) {
      errors.push(`${lineNum}行目: キーワードは64文字以内で入力してください（現在: ${keyword.length}文字）`)
    }

    if (normalizedKeyword.length > CSV_KEYWORD_MAX_LENGTH) {
      errors.push(
        `${lineNum}行目: 記事生成用キーワードは64文字以内で入力してください（現在: ${normalizedKeyword.length}文字）`
      )
    }

    if (seenKeywords.has(keyword)) {
      errors.push(`${lineNum}行目: CSVファイル内に重複するキーワードが存在します: ${keyword}`)
    }
    seenKeywords.add(keyword)
  }

  return errors
}
```

**設計ポイント:**
- 改行コードを `\r\n` / `\r` / `\n` すべて正規化（Windows/Mac 互換）
- keyword/normalized_keyword が空の行は `continue` で文字数・重複チェックをスキップ
- カンマ含む値のクォート処理は非対応（API 仕様上 keyword にカンマは想定されない）

### export に追加

```javascript
export {
  // ... 既存のエクスポート
  CSV_MAX_FILE_SIZE,
  validateSeoTargetKeywordsCsv,
}
```

`CSV_HEADER` と `CSV_KEYWORD_MAX_LENGTH` は関数内部でのみ使用するため export しない。

---

## Step 2: `test/model-helper/selection.spec.js` を新規作成

table-driven test で `validateSeoTargetKeywordsCsv` をテスト:

```javascript
import { validateSeoTargetKeywordsCsv } from '~/model-helper/selection'

describe('selection', () => {
  describe('validateSeoTargetKeywordsCsv', () => {
    test.each([
      ['正常なCSV', 'keyword,normalized_keyword\n夏野菜 レシピ,夏野菜\n青ネギ レシピ,青ネギ\n', []],
      ['空文字列', '', ['CSVファイルのヘッダーがありません']],
      ['ヘッダーのみ', 'keyword,normalized_keyword\n', ['CSVファイルが空です']],
      ['不正なヘッダー', 'keyword,other\nfoo,bar\n', ['CSVファイルのヘッダーが不正です']],
      [
        'keyword が空',
        'keyword,normalized_keyword\n,夏野菜\n',
        ['2行目: キーワードと記事生成用キーワードは必須です'],
      ],
      [
        'normalized_keyword が空',
        'keyword,normalized_keyword\n夏野菜 レシピ,\n',
        ['2行目: キーワードと記事生成用キーワードは必須です'],
      ],
      [
        'keyword が65文字',
        `keyword,normalized_keyword\n${'あ'.repeat(65)},foo\n`,
        ['2行目: キーワードは64文字以内で入力してください（現在: 65文字）'],
      ],
      [
        'normalized_keyword が65文字',
        `keyword,normalized_keyword\nfoo,${'あ'.repeat(65)}\n`,
        ['2行目: 記事生成用キーワードは64文字以内で入力してください（現在: 65文字）'],
      ],
      [
        'keyword重複',
        'keyword,normalized_keyword\n夏野菜,夏野菜\n夏野菜,別の値\n',
        ['3行目: CSVファイル内に重複するキーワードが存在します: 夏野菜'],
      ],
      [
        '複数エラーが同時に返る',
        `keyword,normalized_keyword\n,\n${'あ'.repeat(65)},${'い'.repeat(65)}\n`,
        [
          '2行目: キーワードと記事生成用キーワードは必須です',
          '3行目: キーワードは64文字以内で入力してください（現在: 65文字）',
          '3行目: 記事生成用キーワードは64文字以内で入力してください（現在: 65文字）',
        ],
      ],
      ['末尾に空行があっても正常', 'keyword,normalized_keyword\n夏野菜 レシピ,夏野菜\n\n\n', []],
      ['Windows改行コード(CRLF)', 'keyword,normalized_keyword\r\n夏野菜 レシピ,夏野菜\r\n', []],
    ])('%s', (_label, input, expected) => {
      expect(validateSeoTargetKeywordsCsv(input)).toEqual(expected)
    })
  })
})
```

---

## Step 3: `pages/selections/new.vue` を新規作成

### テンプレート

```html
<template>
  <d-header-content-layout>
    <template v-slot:left-header>
      <h1>セレクション 一括登録</h1>
    </template>

    <v-card class="pa-4">
      <v-card-text>
        <v-file-input v-model="csvFile" label="CSVファイルを選択" accept=".csv" prepend-icon="mdi-file-delimited" show-size />

        <v-expansion-panels accordion flat multiple>
          <v-expansion-panel>
            <v-expansion-panel-header>
              <v-alert dense type="info" class="mb-0">データ形式について</v-alert>
            </v-expansion-panel-header>
            <v-expansion-panel-content>
              <v-textarea
                outlined
                no-resize
                readonly
                hide-details
                rows="3"
                label="記述例"
                value="keyword,normalized_keyword
夏野菜 レシピ,夏野菜
青ネギ レシピ,青ネギ"
              />
              <div class="mt-2">
                <div>・keyword: 必須、64文字以内</div>
                <div>・normalized_keyword: 必須、64文字以内</div>
                <div>・ファイルサイズ上限: 10MB</div>
              </div>
            </v-expansion-panel-content>
          </v-expansion-panel>
        </v-expansion-panels>
      </v-card-text>

      <v-card-actions>
        <v-spacer />
        <v-btn text color="accent" @click="$router.push('/selections')">キャンセル</v-btn>
        <v-btn :disabled="!csvFile" :loading="loading" color="primary" @click="upload">アップロード</v-btn>
      </v-card-actions>
    </v-card>
  </d-header-content-layout>
</template>
```

### スクリプト

```javascript
import { mapMutations } from 'vuex'
import DHeaderContentLayout from '~/components/atoms/layouts/d-header-content-layout.vue'
import { CSV_MAX_FILE_SIZE, validateSeoTargetKeywordsCsv } from '~/model-helper/selection'

export default {
  components: {
    DHeaderContentLayout,
  },

  data() {
    return {
      csvFile: null,
      loading: false,
    }
  },

  methods: {
    ...mapMutations({
      pushValidationErrors: 'error/pushValidationErrors',
    }),

    readFileAsText(file) {
      return new Promise((resolve, reject) => {
        const reader = new FileReader()
        reader.onload = (e) => resolve(e.target.result)
        reader.onerror = (e) => reject(e)
        reader.readAsText(file)
      })
    },

    async upload() {
      // 1. ファイルサイズチェック（FileReader前に弾く）
      if (this.csvFile.size > CSV_MAX_FILE_SIZE) {
        this.pushValidationErrors(['CSVファイルが大きすぎます。10MB以下でアップロードしてください。'])
        return
      }

      // 2. CSV内容のバリデーション
      const text = await this.readFileAsText(this.csvFile)
      const errors = validateSeoTargetKeywordsCsv(text)
      if (errors.length > 0) {
        this.pushValidationErrors(errors)
        return
      }

      // 3. サーバーへ送信
      this.loading = true
      try {
        const form = new FormData()
        form.append('csv', this.csvFile)
        await this.$axios.post('/seo_target_keywords/upload_csv', form, {
          headers: { 'Content-Type': 'multipart/form-data' },
        })
        this.$store.commit('http-success/setMessage', { message: 'CSVアップロードが完了しました' })
        this.$router.push('/selections')
      } catch (e) {
        return
      } finally {
        this.loading = false
      }
    },
  },

  head() {
    return {
      title: 'セレクション 一括登録',
    }
  },
}
```

**upload() の処理フロー:**
1. ファイルサイズ > 10MB → `pushValidationErrors` でスナックバー表示、return
2. FileReader でテキスト読み込み → `validateSeoTargetKeywordsCsv` でバリデーション
3. エラーあり → `pushValidationErrors` でスナックバー表示、return
4. バリデーション通過 → FormData で API 送信（既存パターンと同じ）

---

## 設計判断

| 検討項目 | 判断 | 理由 |
|---------|------|------|
| バリデーション関数の配置 | **`model-helper/selection.js`** | 純粋関数でテスト可能。model-helper の役割（ヘルパー関数集約）に合致 |
| CSV パース方法 | **FileReader + 手動パース** | 固定2列の単純構造。PapaParse 等の外部ライブラリ追加は不要 |
| エラー表示方法 | **`error/pushValidationErrors`** | 既存パターン（`pages/tags/new.vue` 等）と同じ。バリデーションスナックバーで表示される |
| ファイルサイズチェック位置 | **ページ側、FileReader 前** | 10MB のファイルを不必要にメモリに読み込むのを防ぐ。`File.size` はブラウザ API で純粋関数ではないため model-helper には置かない |
| store 新規作成 | **不要** | 保持すべき状態がない |
| page-organism 分離 | **不要** | UI がファイル入力+ボタンのみ |
| leaveGuardMixin | **不要** | ファイル選択のみ |
| `d-submit-buttons` | **不使用** | `disabled`/`loading` props 未対応 |

### フロントで再現できるバリデーション一覧

| # | チェック内容 | エラーメッセージ | 実装箇所 |
|---|-------------|----------------|---------|
| 1 | ファイル未選択 | _(ボタン disabled)_ | テンプレート |
| 2 | ファイルサイズ > 10MB | `CSVファイルが大きすぎます。10MB以下でアップロードしてください。` | ページ upload() |
| 3 | ヘッダー行なし | `CSVファイルのヘッダーがありません` | model-helper |
| 4 | ヘッダーが不正 | `CSVファイルのヘッダーが不正です` | model-helper |
| 5 | データ行なし | `CSVファイルが空です` | model-helper |
| 6 | keyword/normalized_keyword が空 | `<n>行目: キーワードと記事生成用キーワードは必須です` | model-helper |
| 7 | keyword が64文字超 | `<n>行目: キーワードは64文字以内で入力してください（現在: <m>文字）` | model-helper |
| 8 | normalized_keyword が64文字超 | `<n>行目: 記事生成用キーワードは64文字以内で入力してください（現在: <m>文字）` | model-helper |
| 9 | CSV内 keyword 重複 | `<n>行目: CSVファイル内に重複するキーワードが存在します: <keyword>` | model-helper |
| - | DB上の既存 keyword と重複 | _(サーバーのみ)_ | - |

---

## 参考実装

| 要素 | 参考ファイル |
|------|-------------|
| `v-file-input` + FormData | `components/page-organisms/checkin-campaigns/d-checkin-campaign-shops-upload-dialog.vue` |
| `v-expansion-panels` | 同上 |
| `d-header-content-layout` | `pages/selections/index.vue` |
| `pushValidationErrors` | `pages/tags/new.vue`、`components/page-organisms/curations/d-curation-edit-view.vue` |
| `http-success/setMessage` → `$router.push` | new.vue 共通パターン |

---

## 検証方法

1. `npm test` で `test/model-helper/selection.spec.js` が全件パスすることを確認
2. `npm run lint` でリントエラーがないことを確認
3. `npm run dev` で開発サーバー起動
4. `/selections/new` にアクセスできることを確認
5. 不正な CSV（ヘッダー不正、空データ、64文字超、重複 keyword）をアップロード → フロント側でスナックバーにエラー表示され、API リクエストが飛ばないことを確認
6. 正しい CSV をアップロード → API リクエストが飛び、成功メッセージ表示 → `/selections` に遷移
