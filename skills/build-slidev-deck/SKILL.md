---
name: build-slidev-deck
description: Slidev のスライドを原稿・メモ・ブログ草案・登壇案から作成または更新するスキル。「Slidevでスライド化して」「この原稿から発表資料を作って」「構成を整えて Slidev の deck を作って」「slides.md を更新して」など、ソース文章を Slidev の `slides.md` や関連資産へ落とし込みたいときに使う。ユーザーが分業・subagent・複数 agent を望む場合は、内容改善担当と Slidev 作成担当の 2 段構成で進める。subagent が使えない場合は同じ流れを単独で実行する。
---

# Build Slidev Deck

原稿の整理から Slidev deck の作成・更新までを一気通貫で進める。既存の Slidev プロジェクトがある場合はその構成を尊重し、ない場合は最小構成を作ってから `slides.md` を仕上げる。

`agents/content-improver.md` は内容改善と構成整理を担当し、`agents/slide-builder.md` は Slidev Markdown への変換と deck ファイルの編集を担当する。Slidev の文法やテンプレートは `references/slidev-authoring.md` と `assets/slides-template.md` を参照する。

## ワークフロー

### Step 1: ワークスペースと既存 deck を把握する

最初に以下を確認する。

- `package.json` と使用中の package manager
- `slides.md` の有無
- 既存の scripts (`dev`, `build`, `export` など)
- `components/`, `layouts/`, `public/`, `setup/`, `styles/` などの deck 関連ディレクトリ
- テーマ指定やブランド制約
- 画像や図表など既存アセットの置き場

既存の Slidev プロジェクトがあるなら、その構成・テーマ・レイアウト命名を優先する。新規作成なら、公式の一般的な流れに沿って Slidev を初期化し、標準エントリである `slides.md` を起点にする。`npm init slidev` 系の初期化では `dev`, `build`, `export` scripts が用意されるので、既存構成と衝突しない範囲で合わせる。

### Step 2: 原稿の制約を正規化する

原稿を読む前に、足りない前提を整理する。推定でもよいが、最終出力には明示する。

- 想定 audience
- 発表時間
- 発表の目的
- 1枚目で約束する価値
- 必ず入れる論点
- 削ってよい論点
- 発表言語
- スピーカーノートの可否

発表時間が不明な場合は、密度の高い技術発表なら「1-2分で1スライド」、軽い共有なら「2-3分で1スライド」を目安に概算する。細かな説明は本文に詰め込まず、ノートに逃がす前提で構成する。

### Step 3: 内容改善担当を動かす

ユーザーが分業・subagent・複数 agent を明示したか、現在の実行環境で subagent 利用が許可される場合は、まず Agent tool で subagent を 1 つ起動して内容整理だけを担当させる（subagent_type は `general-purpose` でよい）。許可されない場合は、このステップを自分で行う。

subagent には `agents/content-improver.md` の指示を守らせ、以下のように渡す。

```text
agents/content-improver.md の指示に従って、以下の原稿を Slidev 向け構成案に整理してください。

- 想定 audience: ...
- 発表時間: ...
- 発表目的: ...
- 絶対に残す内容: ...
- 既存のブランド / テーマ制約: ...
- あなたの担当は構成整理だけです。ワークスペースのファイルは編集しないでください。

--- 原稿 ---
...
--- 原稿ここまで ---
```

期待する成果物は次の通り。

- deck の狙いを短くまとめた brief
- スライド単位の構成案
- 各スライドで画面に出す情報と、ノートに逃がす情報の切り分け
- 事実確認が必要な論点
- 削除候補と appendix 候補

返ってきた構成案はそのまま採用せず、以下をレビューする。

- 1スライド1メッセージになっているか
- 本文に説明を詰め込みすぎていないか
- デモや具体例の位置が適切か
- タイトルだけで流れが追えるか
- 論点の飛躍がないか

### Step 4: Slidev 作成担当を動かす

内容整理が済んだら、Agent tool で subagent を 1 つ起動して `slides.md` と必要最小限の関連ファイルだけを編集させる。subagent が使えない場合は、このステップも自分で行う。

subagent には `agents/slide-builder.md` の指示を守らせ、以下のように渡す。

```text
agents/slide-builder.md の指示に従って、以下の構成案を Slidev deck に変換してください。

- 作業ディレクトリ: <workspace>
- あなたの担当ファイル: slides.md と deck に必要な最小限の関連ファイル
- 他の worker もいる前提で、担当外の変更を巻き戻さないでください
- 既存のテーマ・components・styles があれば再利用してください
- 新規プロジェクトなら `assets/slides-template.md` を叩き台にしてかまいません
- 最後に、変更ファイル一覧・推定スライド枚数・未解決事項だけ簡潔に報告してください

--- 構成案 ---
...
--- 構成案ここまで ---
```

Slidev の文法と定石は必ず `references/slidev-authoring.md` を参照する。特に以下を守る。

- 既存プロジェクトが CLI 引数で別エントリを使っていない限り、`slides.md` を使う
- 先頭 frontmatter は必要最小限に保つ
- スライド区切りは `---` を使う
- スピーカーノートは各スライド末尾の HTML コメントに置く
- 追加レイアウトはテーマ依存なので、見つからないものを決め打ちしない
- `v-click` は説明順に意味がある箇所だけで使う

### Step 5: ローカルで仕上げる

subagent の成果を受け取ったら、必ず自分で deck を読み返す。見るポイントは以下。

- 1枚目のタイトルと全体メッセージが一致しているか
- 似たスライドが重複していないか
- `two-cols` の左右で情報量が偏りすぎていないか
- 画像やコードがなくても成立する構成になっているか
- ノートに逃がすべき説明が本文に残っていないか
- path, component 名, asset 名が実在するか

必要なら `slides.md` を自分で仕上げ直す。subagent の返答をそのまま出して終わらない。

### Step 6: 検証する

実装後は、既存 scripts に合わせて関連コマンドを実行して検証する。新規 Slidev プロジェクトなら、少なくとも build 系の確認を優先する。

- `npm run build`
- `pnpm build`
- `npm run export`
- プロジェクト固有の preview / lint / check コマンド

失敗したら、frontmatter, layout 名, component import, asset path, Markdown 構文を先に疑う。

### Step 7: 結果を報告する

最後に次だけを簡潔に伝える。

- 作成または更新した主なファイル
- 検証コマンドと結果
- 残っている制約や要確認事項

## 参考リソース

- Slidev の文法・レイアウト・ノート・検証観点: `references/slidev-authoring.md`
- 最小 deck テンプレート: `assets/slides-template.md`
- 内容改善担当: `agents/content-improver.md`
- スライド作成担当: `agents/slide-builder.md`
