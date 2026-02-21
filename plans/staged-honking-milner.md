# Generated Lists Preview機能 実装プラン

## 概要

`/web/articles/:id`エンドポイントの既存preview機能を`/web/generated_lists/:id`エンドポイントに適用します。

### Articlesのpreview機能の仕組み

1. **クエリパラメータ**: `?preview={hash}`でプレビューハッシュを受け取る
2. **ハッシュ検証**: `GeneratedListID + salt("dkt") + 日付(YYYY-MM-DD)`のSHA256ハッシュを検証
3. **データ取得**:
   - Preview有効時: `cache.Load(id)` - 全データ（公開/非公開問わず）
   - Preview無効時: `cache.LoadOpened(id)` - 公開済みデータのみ
4. **有効期限**: 当日のみ有効（日付が変わると無効化）
5. **認証**: Articlesは`GetUserWithSkippableAuth`を使用、GeneratedListsは認証なし（現状維持）

## 実装箇所

### 1. Model層 - ハッシュ生成

**ファイル**: `model/generated_list.go`

```go
// GetGeneratedListPreviewHash get generated list preview hash
func GetGeneratedListPreviewHash(generatedListID int64, time time.Time) string {
    salt := "dkt"
    key := strconv.Itoa(int(generatedListID)) + salt + time.UTC().Format("2006-01-02")
    return crypto.GenerateSha256Str(key)
}
```

**インポート追加**: `github.com/everytv/delish-server/util/crypto`

---

### 2. Form層 - パラメータ受け取り

**ファイル**: `web/form/generated_list.go`

```go
type (
    // GeneratedList generated list form struct
    GeneratedList struct {
        Preview string `json:"preview" form:"preview" query:"preview"`
    }
)

// NewGeneratedList returns new generated list form instance
func NewGeneratedList() *GeneratedList {
    return &GeneratedList{}
}
```

---

### 3. Cache Repository Interface

**ファイル**: `repository/cache/generated_list.go`

```go
type GeneratedListGetter interface {
    GetOpened(ctx context.Context) model.GeneratedLists
    LoadOpened(ctx context.Context, id int64) (model.GeneratedList, error)
    Load(ctx context.Context, id int64) (model.GeneratedList, error)  // 追加
}
```

---

### 4. Cache Repository Implementation

**ファイル**: `infrastructure/remotecache/generated_list.go`

```go
// Load returns a generated list by ID (regardless of open/closed status)
func (c *GeneratedListCache) Load(ctx context.Context, id int64) (model.GeneratedList, error) {
    list, err := c.generatedListRepo.Load(id)
    if err != nil {
        return model.GeneratedList{}, err
    }
    if list == nil || list.ID == 0 {
        return model.GeneratedList{}, nil
    }
    return *list, nil
}
```

---

### 5. Service層 - Preview検証とデータ取得

**ファイル**: `web/service/generated_list.go`

#### 5.1 インターフェース変更

```go
type GeneratedList interface {
    GetGeneratedLists(ctx context.Context, page, per uint64) (model.GeneratedListSummaries, *common.Paginate, error)
    GetGeneratedList(ctx context.Context, generatedListID int64, preview string) (*model.GeneratedListDetail, error)
}
```

#### 5.2 GetGeneratedListメソッド変更

```go
func (s *GeneratedListImpl) GetGeneratedList(ctx context.Context, generatedListID int64, preview string) (*model.GeneratedListDetail, error) {
    generatedList, contents, err := s.loadGeneratedListWithContents(ctx, generatedListID, preview)
    // ... 既存の処理（変更なし）
}
```

#### 5.3 loadGeneratedListWithContentsメソッド変更

```go
func (s *GeneratedListImpl) loadGeneratedListWithContents(ctx context.Context, generatedListID int64, preview string) (model.GeneratedList, model.GeneratedListContents, error) {
    generatedList, err := s.generatedListsGetter.LoadOpened(ctx, generatedListID)
    isAvailablePreview := s.availablePreview(generatedListID, preview)

    if err != nil && !isAvailablePreview {
        return model.GeneratedList{}, nil, types.ErrNotFound
    }

    if isAvailablePreview {
        generatedList, err = s.generatedListsGetter.Load(ctx, generatedListID)
        if err != nil {
            return model.GeneratedList{}, nil, err
        }
    }

    if generatedList.ID == 0 || generatedList.ID != generatedListID {
        return model.GeneratedList{}, nil, types.ErrNotFound
    }

    contents := s.generatedListContentsGetter.LoadByGeneratedListID(ctx, generatedListID)
    return generatedList, contents, nil
}
```

#### 5.4 availablePreviewメソッド追加

```go
// availablePreview available preview
func (s *GeneratedListImpl) availablePreview(generatedListID int64, preview string) bool {
    if preview == "" {
        return false
    }
    return preview == model.GetGeneratedListPreviewHash(generatedListID, timecop.Now())
}
```

**インポート追加**: `github.com/bluele/go-timecop`

---

### 6. Handler層 - Form Binding

**ファイル**: `web/handler/generated_list.go`

```go
func (h *GeneratedListImpl) GetGeneratedList(c echo.Context) error {
    id, err := strconv.ParseInt(c.Param("id"), 10, 64)
    if err != nil {
        return types.ErrInvalidParameters
    }

    f := form.NewGeneratedList()  // 追加
    if err := c.Bind(f); err != nil {  // 追加
        return types.ErrInvalidParameters
    }

    ctx := c.Request().Context()
    detail, err := h.service.GetGeneratedList(ctx, id, f.Preview)  // preview引数追加
    // ... 既存の処理（変更なし）
}
```

---

## 実装順序

### Phase 1: 基礎層（並列実装可能）
1. **Model層**: `GetGeneratedListPreviewHash()` 追加 + テスト
2. **Form層**: `GeneratedList` struct 追加

### Phase 2: Repository層
3. **Cache Repository Interface**: `Load()` メソッド追加
4. **Cache Repository Implementation**: `Load()` 実装
5. Mock生成: `make gen-mock`

### Phase 3: Service層
6. **Service層**:
   - `availablePreview()` 追加
   - `GetGeneratedList()` のシグネチャ変更
   - `loadGeneratedListWithContents()` 変更
7. **Service層テスト**: table-driven testで全シナリオカバー

### Phase 4: Handler層
8. **Handler層**: `GetGeneratedList()` のForm binding追加

---

## テスト戦略

### Model層テスト (`model/generated_list_test.go`)

```go
func TestGetGeneratedListPreviewHash(t *testing.T) {
    fixedTime := time.Date(2024, 1, 15, 12, 0, 0, 0, time.UTC)

    tests := []struct {
        name            string
        generatedListID int64
        time            time.Time
        want            string
    }{
        {
            name:            "固定IDと固定時刻",
            generatedListID: 123,
            time:            fixedTime,
            want:            crypto.GenerateSha256Str("123dkt2024-01-15"),
        },
        // ... 他のケース
    }
    // ... table-driven test実装
}
```

### Service層テスト (`web/service/generated_list_test.go`)

**重要**: `timecop.Freeze()`で固定時刻を使用

テストケース:
1. ✅ 公開中のリスト（preview無し）→ 200 OK
2. ✅ 公開前のリスト（有効なpreviewあり）→ 200 OK
3. ❌ 公開前のリスト（無効なpreview）→ 404 Not Found
4. ❌ 前日のpreviewハッシュ（無効）→ 404 Not Found
5. ✅ 非アクティブリスト（有効なpreviewあり）→ 200 OK
6. ❌ 存在しないID → 404 Not Found

---

## エッジケース処理

| ケース | 挙動 |
|--------|------|
| 公開前ページ + 有効なpreview | 表示可能 |
| 公開前ページ + 無効なpreview | 404 Not Found |
| 前日のpreviewハッシュ | 404 Not Found（日付で自動無効化） |
| 非公開ページ + 有効なpreview | 表示可能 |
| 公開中ページ + previewあり | 通常通り表示（previewは無視） |
| 空のpreviewパラメータ | preview無効として扱う |

---

## 検証方法

### 1. Unit Test
```bash
go test ./web/service/... -v -run TestGeneratedListImpl_GetGeneratedList
go test ./model/... -v -run TestGetGeneratedListPreviewHash
```

### 2. 手動確認

#### 公開中ページ（preview無し）
```bash
curl http://localhost:8080/web/generated_lists/1
# → 200 OK
```

#### 公開前ページ（有効なpreview）
```go
// ハッシュ生成（Goコンソールで実行）
hash := model.GetGeneratedListPreviewHash(2, time.Now())
```
```bash
curl "http://localhost:8080/web/generated_lists/2?preview={hash}"
# → 200 OK（非公開でも表示）
```

#### 公開前ページ（無効なpreview）
```bash
curl "http://localhost:8080/web/generated_lists/2?preview=invalid"
# → 404 Not Found
```

#### 前日のハッシュ
```go
// 前日のハッシュ生成
hash := model.GetGeneratedListPreviewHash(2, time.Now().AddDate(0, 0, -1))
```
```bash
curl "http://localhost:8080/web/generated_lists/2?preview={hash}"
# → 404 Not Found
```

---

## Critical Files

1. [web/service/generated_list.go](web/service/generated_list.go) - コアビジネスロジック
2. [model/generated_list.go](model/generated_list.go) - ハッシュ生成
3. [infrastructure/remotecache/generated_list.go](infrastructure/remotecache/generated_list.go) - データ取得実装
4. [web/service/generated_list_test.go](web/service/generated_list_test.go) - テスト
5. [repository/cache/generated_list.go](repository/cache/generated_list.go) - インターフェース

---

## リリース前チェックリスト

- [ ] 全Unit testがpass
- [ ] Table-driven形式でテスト実装
- [ ] timecop使用（time.Now()は使わない）
- [ ] 未使用インポート削除
- [ ] Mock生成完了（`make gen-mock`）
- [ ] 公開中ページ（preview無し）が正常表示
- [ ] 公開前ページ（有効なpreview）が表示
- [ ] 公開前ページ（無効なpreview）が404
- [ ] 前日のpreviewハッシュで404
- [ ] パフォーマンスに影響なし（preview無しリクエスト）
