---
name: skill-packager
description: |
  ~/.claude/skills/ 配下のスキルを claude.ai（Web・Desktop・モバイル）アップロード用のzipに
  パッケージ化するスキル。検証（SKILL.mdとfrontmatterの存在確認）→不要ファイル除外→
  ~/Private/upload-skills/<スキル名>.zip へのzip生成→アップロード手順の案内まで行う。
  「スキルをzipにして」「〇〇をパッケージして」「claude.aiに上げる用のzip作って」
  「スキルを再パッケージして」「zipを作り直して」「デスクトップ/Webで使えるようにして」など、
  既存スキルのzip化・再パッケージ・claude.aiへの配布準備の意図が感じられたら積極的に発火すること。
  スキルの新規作成・改善はskill-creatorの領域、スキルの構造分析はskill-explorerの領域なので発火しない。
---

# skill-packager

既存スキルを claude.ai アップロード用の zip にパッケージ化する。
zip生成までは全自動。**claude.ai へのアップロードだけは手動**（カスタムスキルを登録する外部APIがないため）。最後に必ずアップロード手順を案内して引き継ぐ。

## 手順

### 1. 対象スキルの特定

- スキル名が指定されたら `~/.claude/skills/<スキル名>/` を対象とする。パス指定ならそのパス。
- 「全部」「まとめて」と言われたら `~/.claude/skills/` 直下のディレクトリを列挙し、対象を確認してから進める（`_shared` や `*-workspace` は除外）。
- 対象が見つからない場合は `ls ~/.claude/skills/` の結果から近い名前を提示する。

### 2. 検証（zip前チェック）

パッケージ前に最低限の妥当性を確認する。壊れたスキルをアップロードすると claude.ai 側で発火しないだけで原因が分かりにくいため、ここで弾くのが親切。

```bash
SKILL_DIR=~/.claude/skills/<スキル名>
# SKILL.md が存在するか
test -f "$SKILL_DIR/SKILL.md"
# frontmatter に name: と description: があるか
head -30 "$SKILL_DIR/SKILL.md" | grep -E '^name:' && head -30 "$SKILL_DIR/SKILL.md" | grep -E '^description:'
```

- `name:` の値とディレクトリ名が一致しているかも確認する。不一致なら警告して、どちらに合わせるかユーザーに確認する。
- SKILL.md 内から参照されているファイル（references/ や scripts/ など）が実在するかをざっと確認し、リンク切れがあれば報告する（zip自体は続行してよい）。

### 3. zip生成

出力先は **`~/Private/upload-skills/<スキル名>.zip`**。Finderやアップロードダイアログから開きやすい場所として、`~/.claude/skills/` ではなくこの専用ディレクトリに集約する（なければ作成する）。
claude.ai はトップレベルにスキル名のフォルダがあり、その直下に SKILL.md がある構造を期待するので、zip は必ず `~/.claude/skills/` をカレントにして相対パスで実行する。

```bash
mkdir -p ~/Private/upload-skills && \
  cd ~/.claude/skills && rm -f ~/Private/upload-skills/<スキル名>.zip && \
  zip -r ~/Private/upload-skills/<スキル名>.zip <スキル名> \
    -x "*.DS_Store" -x "*__MACOSX*" -x "*/.git/*" \
    -x "*/node_modules/*" -x "*/evals/*" -x "*.zip"
```

- 開発用の成果物（evals/、workspace系、ログ、.zip の入れ子）は必ず除外する。配布物は SKILL.md と、スキルが実行時に参照するファイルだけでよい。
- 生成後に `unzip -l` で内容を表示し、(1) トップレベルが `<スキル名>/` になっているか、(2) `<スキル名>/SKILL.md` が含まれるか、(3) 余計なファイルが混ざっていないかを確認する。

### 4. ユーザーへの受け渡し

1. 生成した zip を SendUserFile（display: attach）でユーザーに送る。
2. アップロード手順を短く添える:
   - claude.ai（WebまたはDesktop）→ 設定 → 機能（Capabilities）
   - 「コード実行（ファイル作成）」がオンであることを確認
   - スキル（Skills）セクション →「スキルをアップロード」→ zip を選択
   - 同一アカウントの Web・Desktop・モバイルすべてに反映される
3. **再パッケージ（更新）の場合**: claude.ai 側では旧バージョンを差し替える必要があることを伝える（アップロードし直し）。

## 自動化の境界（ユーザーに聞かれたら）

- **自動化できる**: 検証、除外、zip生成、命名、内容確認 — このスキルの範囲。
- **自動化できない**: claude.ai へのアップロード。カスタムスキル登録の公開APIがなく、設定画面での手動アップロードが必要。ブラウザ自動化（playwright）で突破することも技術的には可能だが、ログインセッションとUI変更に脆いため推奨しない。
