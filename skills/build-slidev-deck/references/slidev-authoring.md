# Slidev Authoring Reference

Slidev deck を書くときの最小限のリファレンス。詳細仕様を丸ごと覚えるより、このファイルで deck 作成時の判断を揃える。

## 1. 公式ベースの基本事項

- 標準の deck entry は `slides.md`
- 先頭スライドの frontmatter で deck 全体の設定を行う
- スライド区切りは `---`
- スピーカーノートは各スライド末尾の HTML コメント
- `two-cols` は `::right::` で左右分割する
- `v-click` または `<v-click>` で段階表示できる
- Vue component を Markdown 内で直接使える
- 一般的な scripts は `dev`, `build`, `export`

## 2. 最小 frontmatter 例

```yaml
---
theme: default
title: "Deck Title"
info: "One-line summary"
author: "Your Name"
presenter: true
download: false
exportFilename: "deck-title"
aspectRatio: 16/9
defaults:
  layout: default
layout: cover
---
```

必要な項目だけ残し、不要な設定は増やさない。

## 3. 代表的な記法

### 3-1. スライド区切り

```markdown
# Slide 1

---

# Slide 2
```

### 3-2. スピーカーノート

```markdown
# Slide Title

- Bullet
- Bullet

<!-- ここに話す内容や補足を書く -->
```

ノートはスライド末尾に置く。途中に置くと通常コンテンツとして解釈されることがある。

### 3-3. `two-cols`

```markdown
---
layout: two-cols
---

# Left

- Point A
- Point B

::right::

# Right

- Point C
- Point D
```

比較、before/after、選択肢の整理以外では多用しない。

### 3-4. 段階表示

```markdown
- 先に見せる点
- 次に見せる点

<v-click>

- 最後に出す点

</v-click>
```

アニメーションのために複雑化させない。発表順が理解に効く箇所だけで使う。

### 3-5. Vue component

```markdown
# Demo

<MyComponent :count="3" />
```

component を使うなら、既存コンポーネントの再利用を優先する。

## 4. レイアウト判断

- `cover`: タイトルスライドや節の入口
- `default`: 迷ったときの基本
- `two-cols`: 比較、左右分割
- `quote`: 強いメッセージの強調

テーマ固有レイアウトは `layouts/` やテーマ定義を確認してから使う。存在確認せずに `section`, `center`, `hero` などを決め打ちしない。

## 5. 内容密度の目安

- 箇条書きは 3-5 個を目安にする
- 1 枚で複数の論点を詰め込みすぎない
- 細かい補足や話し言葉はノートへ移す
- タイトルだけを縦読みして流れが追えるようにする

## 6. 検証チェックリスト

- frontmatter が壊れていないか
- layout 名が実在するか
- component 名と path が正しいか
- 画像 path が正しいか
- `---` の位置が崩れていないか
- ノートが本文に混ざっていないか

## 7. 参考にした公式事項

以下の公式ドキュメントで確認した内容を要約している。

- [Slidev Guide](https://sli.dev/guide)
- [Slide Syntax](https://sli.dev/guide/syntax.html)
- [Layouts](https://sli.dev/guide/layout)
- [Built-in Layouts](https://sli.dev/builtin/layouts)
- [Animations](https://sli.dev/guide/animations.html)
- [Components](https://sli.dev/guide/component)
- [Custom Frontmatter](https://sli.dev/custom/index)
