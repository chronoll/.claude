# seo_target_keywords CSV一括登録機能 実装計画

## 概要
dashboardのAPIエンドポイントとして、CSVファイルから`seo_target_keywords`テーブルへキーワードを一括登録する機能を実装します。

## CSVフォーマット
```csv
検索キーワード,記事生成用キーワード
夏野菜 レシピ,夏野菜
青ネギ レシピ,青ネギ
```

- ヘッダー: `検索キーワード`, `記事生成用キーワード`（日本語）
- エンコーディング: UTF-8

## 実装ファイル

### 新規作成
1. **`model/seo_target_keywords_csv_input.go`** - CSV入力用モデル

### 既存ファイルへの追加
2. **`repository/seo_target_keyword.go`** - インターフェースにメソッド追加
3. **`infrastructure/sql/seo_target_keyword.go`** - BulkInsert/LoadByKeywords実装
4. **`dashboard/service/seo_target_keyword.go`** - CSV処理ロジック
5. **`dashboard/handler/seo_target_keyword.go`** - CSVアップロードエンドポイント
6. **`dashboard/router/router.go`** - ルート定義

### テストファイル
7. **`infrastructure/sql/seo_target_keyword_test.go`**
8. **`dashboard/service/seo_target_keyword_test.go`**
9. **`dashboard/handler/seo_target_keyword_test.go`**

## 実装詳細

### 1. Model層: CSV入力モデル
**ファイル**: `model/seo_target_keywords_csv_input.go`

```go
package model

type (
    SeoTargetKeywordsCSVInput struct {
        Keyword           string `csv:"検索キーワード"`
        NormalizedKeyword string `csv:"記事生成用キーワード"`
    }
    SeoTargetKeywordsCSVInputs []SeoTargetKeywordsCSVInput
)
```

### 2. Repository層: インターフェース追加
**ファイル**: `repository/seo_target_keyword.go`

```go
type SeoTargetKeyword interface {
    LoadWithGeneratedListByPaging(ctx context.Context, page, per uint64, query string) (model.SeoTargetKeywordJoinGeneratedLists, *common.Paginate, error)
    // 追加
    BulkInsert(ctx context.Context, keywords model.SeoTargetKeywords) (int64, error)
    LoadByKeywords(ctx context.Context, keywords []string) (model.SeoTargetKeywords, error)
}
```

### 3. Infrastructure層: 実装追加
**ファイル**: `infrastructure/sql/seo_target_keyword.go`

**LoadByKeywords**: 既存キーワードの重複チェック用
```go
func (r *SeoTargetKeyword) LoadByKeywords(ctx context.Context, keywords []string) (model.SeoTargetKeywords, error) {
    m := model.SeoTargetKeywords{}
    if len(keywords) == 0 {
        return m, nil
    }

    _, err := db.GetSession(r.getDatabase()).
        Select("*").
        From(r.getTable()).
        Where("keyword IN ?", keywords).
        LoadContext(ctx, &m)
    if err != nil {
        return nil, e.Wrap(err, "couldn't load "+r.getTable()+" by keywords")
    }
    return m, nil
}
```

**BulkInsert**: 一括登録
```go
func (r *SeoTargetKeyword) BulkInsert(ctx context.Context, keywords model.SeoTargetKeywords) (int64, error) {
    return r.BulkInsertTx(ctx, db.GetSession(r.getDatabase()), keywords)
}

func (r *SeoTargetKeyword) BulkInsertTx(ctx context.Context, tx dbr.SessionRunner, keywords model.SeoTargetKeywords) (int64, error) {
    if keywords == nil || len(keywords) == 0 {
        return 0, nil
    }

    stmt := tx.InsertInto(r.getTable()).
        Columns(
            "keyword",
            "normalized_keyword",
            "state",
        )
    for _, v := range keywords {
        stmt.Record(v)
    }
    result, err := stmt.ExecContext(ctx)
    if err != nil {
        return 0, e.Wrap(err, "couldn't create "+r.getTable())
    }
    n, err := result.RowsAffected()
    if err != nil {
        return 0, e.Wrap(err, "couldn't create "+r.getTable())
    }
    return n, nil
}
```

### 4. Service層: CSV処理ロジック
**ファイル**: `dashboard/service/seo_target_keyword.go`

**インターフェース追加**:
```go
type SeoTargetKeyword interface {
    GetWithPaging(ctx context.Context, page, per uint64, query string) (model.SeoTargetKeywordJoinGeneratedLists, *common.Paginate, error)
    BulkInsertFromCSV(csvData []byte) error  // 追加
}
```

**エラー定義**:
```go
var (
    PrefixDuplicateKeywords = "次のキーワードは既に登録されています: "
)
```

**実装**:
```go
func (s *SeoTargetKeywordImpl) BulkInsertFromCSV(csvData []byte) error {
    ctx := context.TODO()

    // CSVパース
    seoTargetKeywordsCSVInputs := new(model.SeoTargetKeywordsCSVInputs)
    if err := csvutil.Unmarshal(csvData, seoTargetKeywordsCSVInputs); err != nil {
        return err
    }

    // 空チェック
    if len(*seoTargetKeywordsCSVInputs) == 0 {
        return types.ErrInvalidParameters
    }

    // バリデーション + CSV内重複除去
    keywords := make([]string, 0)
    seen := make(map[string]bool)

    for _, input := range *seoTargetKeywordsCSVInputs {
        // 必須チェック
        if input.Keyword == "" || input.NormalizedKeyword == "" {
            return errors.New("キーワードと記事生成用キーワードは必須です")
        }

        // 文字数チェック
        if len(input.Keyword) > 64 || len(input.NormalizedKeyword) > 64 {
            return errors.New("キーワードは64文字以内で入力してください")
        }

        // CSV内重複除去
        if !seen[input.Keyword] {
            keywords = append(keywords, input.Keyword)
            seen[input.Keyword] = true
        }
    }

    // 既存DB重複チェック
    existingKeywords, err := s.seoTargetKeywordRepo.LoadByKeywords(ctx, keywords)
    if err != nil {
        return err
    }
    if len(existingKeywords) > 0 {
        duplicates := make([]string, 0)
        for _, existing := range existingKeywords {
            duplicates = append(duplicates, existing.Keyword)
        }
        return fmt.Errorf(PrefixDuplicateKeywords+"%v", duplicates)
    }

    // モデル変換（NewSeoTargetKeyword使用でstate=0が自動設定される）
    seoTargetKeywords := model.SeoTargetKeywords{}
    for _, input := range *seoTargetKeywordsCSVInputs {
        if seen[input.Keyword] {
            seoTargetKeywords = append(seoTargetKeywords,
                model.NewSeoTargetKeyword(input.Keyword, input.NormalizedKeyword))
            seen[input.Keyword] = false
        }
    }

    // BulkInsert
    _, err = s.seoTargetKeywordRepo.BulkInsert(ctx, seoTargetKeywords)
    return err
}
```

### 5. Handler層: CSVアップロードエンドポイント
**ファイル**: `dashboard/handler/seo_target_keyword.go`

```go
func (h *SeoTargetKeywordImpl) UploadCSV(c echo.Context) error {
    csvFile, err := util.ExtractAsFile(c, "csv")
    if err != nil {
        return err
    }
    if csvFile == nil {
        return echo.NewHTTPError(400, "CSVファイルがありません。")
    }
    defer func() {
        err = os.Remove(csvFile.RealPath)
    }()

    csvByte, err := os.ReadFile(csvFile.RealPath)
    if err != nil {
        return echo.NewHTTPError(401, "CSVファイルを開けませんでした。")
    }

    if err := h.seoTargetKeywordService.BulkInsertFromCSV(csvByte); err != nil {
        switch {
        case sErrors.Is(err, types.ErrInvalidParameters),
            strings.Contains(err.Error(), service.PrefixDuplicateKeywords):
            return errors.NewHTTPError(conf.HTTPStatusBadRequest, err, err.Error())
        default:
            return err
        }
    }

    return JSONHTTPDashboardSuccessHandler(nil, c)
}
```

### 6. Router層: ルート追加
**ファイル**: `dashboard/router/router.go`

```go
seoTargetKeyword := handler.NewSeoTargetKeyword()
d.GET("/seo_target_keywords", seoTargetKeyword.GetList)
d.POST("/seo_target_keywords/upload_csv", seoTargetKeyword.UploadCSV)  // 追加
```

## バリデーション仕様

1. **CSVパースエラー**: `types.ErrInvalidParameters`
2. **空データ**: `types.ErrInvalidParameters`
3. **必須項目未入力**: `errors.New("キーワードと記事生成用キーワードは必須です")`
4. **文字数超過**: `errors.New("キーワードは64文字以内で入力してください")`
5. **CSV内重複**: 自動除去（最初の1件のみ採用）
6. **DB重複**: `fmt.Errorf(PrefixDuplicateKeywords+"%v", duplicates)`

## テスト実装（table-driven）

### Infrastructure層テスト
- BulkInsert: 正常系（複数件、1件、0件）、異常系（重複）
- LoadByKeywords: 正常系（存在、非存在）

### Service層テスト
- BulkInsertFromCSV: 正常系、空CSV、CSV内重複、DB重複、文字数超過

### Handler層テスト
- UploadCSV: 正常系、CSVファイルなし、サービスエラー

## 実装順序

1. Model層: CSV入力モデル作成
2. Repository/Infrastructure層: BulkInsert/LoadByKeywords実装 + テスト
3. Service層: BulkInsertFromCSV実装 + テスト
4. Handler層: UploadCSV実装 + テスト
5. Router層: ルート追加

## 検証方法

### ローカルテスト
```bash
# ユニットテスト実行
go test ./dashboard/handler -run TestSeoTargetKeywordImpl_UploadCSV
go test ./dashboard/service -run TestSeoTargetKeywordImpl_BulkInsertFromCSV
go test ./infrastructure/sql -run TestSeoTargetKeyword_BulkInsert
```

### 手動テスト
```bash
# CSVファイル作成
cat > test.csv << EOF
検索キーワード,記事生成用キーワード
夏野菜 レシピ,夏野菜
青ネギ レシピ,青ネギ
EOF

# curlでアップロード
curl -X POST http://localhost:8080/dashboard/seo_target_keywords/upload_csv \
  -F "csv=@test.csv"
```

## 注意事項

- `model.NewSeoTargetKeyword()`を使用することで`state=0`が自動設定される
- 既存ヘルパー活用: `db.GetSession()`, `e.Wrap()`
- CSV内重複は自動除去、DB重複はエラー返却
- 一時ファイルは必ずクリーンアップ（defer）
