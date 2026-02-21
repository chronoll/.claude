# GeneratedList Response に SeoTargetKeyword を追加する実装計画

## 目的

`dashboard/response/generated_list.go` の `GeneratedList` 構造体に定義されている `SeoTargetKeyword` フィールドに、実際の値が入るように実装を修正する。

## 現状の問題

- `SeoTargetKeyword *SeoTargetKeywordBasic` フィールドが Response に定義されているが、値が設定されていない
- Model層の `GeneratedList` には `SeoTargetKeywordID` が存在するが、関連データを取得していない
- `ConvertGeneratedListDetail` 関数で `SeoTargetKeyword` を設定する処理が未実装

## 実装方針

**AdminUser の取得パターンと同様のアプローチを採用**：
1. Repository層に `LoadByID` メソッド追加
2. Service層に `GetByID` メソッド追加
3. Handler層で SeoTargetKeyword を取得
4. Response層の変換関数に SeoTargetKeyword を追加

---

## 変更ファイルと実装内容

### 1. Repository Interface 追加

**ファイル**: `repository/seo_target_keyword.go`

**追加内容**: `LoadByID` メソッドを追加

```go
type SeoTargetKeyword interface {
	// 既存メソッド
	LoadWithGeneratedListByPaging(ctx context.Context, page, per uint64, query string) (...)
	BulkInsertTx(ctx context.Context, tx dbr.SessionRunner, keywords model.SeoTargetKeywords) (...)

	// 新規追加
	LoadByID(ctx context.Context, id int64) (*model.SeoTargetKeyword, error)
}
```

---

### 2. SQL実装追加

**ファイル**: `infrastructure/sql/seo_target_keyword.go`

**追加位置**: 既存メソッドの後

```go
// LoadByID loads a single seo target keyword by ID
func (r *SeoTargetKeyword) LoadByID(ctx context.Context, id int64) (*model.SeoTargetKeyword, error) {
	keyword := &model.SeoTargetKeyword{}

	err := db.GetSession(r.getDatabase()).
		Select("*").
		From(r.getTable()).
		Where("id = ?", id).
		LoadOneContext(ctx, keyword)

	if err != nil {
		return nil, e.Wrap(err, "couldn't load seo target keyword")
	}

	if keyword.ID == 0 {
		return nil, nil
	}

	return keyword, nil
}
```

**ポイント**:
- `LoadOneContext` を使用して単一レコード取得
- ID が 0 の場合は nil を返す（存在しない場合）
- context 対応

---

### 3. Service Interface 追加

**ファイル**: `dashboard/service/seo_target_keyword.go`

**追加内容**: `GetByID` メソッドを追加

```go
type SeoTargetKeyword interface {
	// 既存メソッド
	GetWithPaging(ctx context.Context, page, per uint64, query string) (...)
	BulkInsertFromCSV(ctx context.Context, csvData []byte) error

	// 新規追加
	GetByID(ctx context.Context, id int64) (*model.SeoTargetKeyword, error)
}
```

**実装追加**:

```go
// GetByID get seo target keyword by ID
func (s *SeoTargetKeywordImpl) GetByID(ctx context.Context, id int64) (*model.SeoTargetKeyword, error) {
	keyword, err := s.seoTargetKeywordRepo.LoadByID(ctx, id)
	if err != nil {
		return nil, err
	}
	if keyword == nil || keyword.ID == 0 {
		return nil, nil
	}
	return keyword, nil
}
```

---

### 4. Handler 構造体の修正

**ファイル**: `dashboard/handler/generated_list.go`

**変更前** (構造体):
```go
type GeneratedListImpl struct {
	generatedListService service.GeneratedList
	recipeService        service.Recipe
	adminUserService     service.AdminUser
}
```

**変更後**:
```go
type GeneratedListImpl struct {
	generatedListService  service.GeneratedList
	recipeService         service.Recipe
	adminUserService      service.AdminUser
	seoTargetKeywordService service.SeoTargetKeyword  // 追加
}
```

**コンストラクタ修正**:

**変更前**:
```go
func NewGeneratedList() *GeneratedListImpl {
	return &GeneratedListImpl{
		generatedListService: service.NewGeneratedList(),
		recipeService:        service.NewRecipe(),
		adminUserService:     service.NewAdminUser(),
	}
}
```

**変更後**:
```go
func NewGeneratedList() *GeneratedListImpl {
	return &GeneratedListImpl{
		generatedListService:    service.NewGeneratedList(),
		recipeService:           service.NewRecipe(),
		adminUserService:        service.NewAdminUser(),
		seoTargetKeywordService: service.NewSeoTargetKeyword(),  // 追加
	}
}
```

---

### 5. Handler メソッドの修正

**ファイル**: `dashboard/handler/generated_list.go`

**変更前** (GetGeneratedList メソッド、72-80行目付近):
```go
// admin_user ドメイン：管理者ユーザー情報を取得（service経由）
var adminUser *model.AdminUser
if detail.List.UpdatedByAdminUserID.Valid {
	var err error
	adminUser, err = h.adminUserService.GetUserByID(ctx, detail.List.UpdatedByAdminUserID.Int64)
	if err != nil {
		return err
	}
}

// Response層：フラットなModel構造 → Response構造に変換
responseDetail := response.ConvertGeneratedListDetail(
	detail.List,
	detail.Groups,
	detail.Contents,
	detail.RecipeItems,
	recipeMap,
	ingredientGroupsMap,
	adminUser,
)
```

**変更後**:
```go
// admin_user ドメイン：管理者ユーザー情報を取得（service経由）
var adminUser *model.AdminUser
if detail.List.UpdatedByAdminUserID.Valid {
	var err error
	adminUser, err = h.adminUserService.GetUserByID(ctx, detail.List.UpdatedByAdminUserID.Int64)
	if err != nil {
		return err
	}
}

// seo_target_keyword ドメイン：SEO対象キーワード情報を取得（service経由）
var seoTargetKeyword *model.SeoTargetKeyword
if detail.List.SeoTargetKeywordID > 0 {
	var err error
	seoTargetKeyword, err = h.seoTargetKeywordService.GetByID(ctx, detail.List.SeoTargetKeywordID)
	if err != nil {
		return err
	}
}

// Response層：フラットなModel構造 → Response構造に変換
responseDetail := response.ConvertGeneratedListDetail(
	detail.List,
	detail.Groups,
	detail.Contents,
	detail.RecipeItems,
	recipeMap,
	ingredientGroupsMap,
	adminUser,
	seoTargetKeyword,  // 追加
)
```

**ポイント**:
- AdminUser と同じパターンで取得
- `SeoTargetKeywordID > 0` の場合のみ取得（NULL チェック不要、int64 型のため）
- エラーハンドリングを統一

---

### 6. Response 変換関数の修正

**ファイル**: `dashboard/response/generated_list.go`

**変更前** (ConvertGeneratedListDetail 関数、75-83行目):
```go
func ConvertGeneratedListDetail(
	list *model.GeneratedList,
	groups model.GeneratedListGroups,
	contents model.GeneratedListContents,
	recipeItems model.GeneratedListRecipeItems,
	recipeMap map[int64]model.Recipe,
	ingredientGroupsMap map[int64]IngredientGroups,
	adminUser *model.AdminUser,
) *GeneratedList {
```

**変更後**:
```go
func ConvertGeneratedListDetail(
	list *model.GeneratedList,
	groups model.GeneratedListGroups,
	contents model.GeneratedListContents,
	recipeItems model.GeneratedListRecipeItems,
	recipeMap map[int64]model.Recipe,
	ingredientGroupsMap map[int64]IngredientGroups,
	adminUser *model.AdminUser,
	seoTargetKeyword *model.SeoTargetKeyword,  // 追加
) *GeneratedList {
```

**変更前** (関数内、101-104行目付近):
```go
// 管理者ユーザー名の設定
if adminUser != nil {
	res.UpdatedByAdminUserName = &adminUser.Name
}

// フラットなデータからグループ・コンテンツを変換
res.Groups = convertGroupsFlat(groups, contents, recipeItems, recipeMap, ingredientGroupsMap)

return res
```

**変更後**:
```go
// 管理者ユーザー名の設定
if adminUser != nil {
	res.UpdatedByAdminUserName = &adminUser.Name
}

// SEO対象キーワードの設定
if seoTargetKeyword != nil && seoTargetKeyword.ID > 0 {
	res.SeoTargetKeyword = &SeoTargetKeywordBasic{
		ID:                seoTargetKeyword.ID,
		Keyword:           seoTargetKeyword.Keyword,
		NormalizedKeyword: seoTargetKeyword.NormalizedKeyword,
		State:             int64(seoTargetKeyword.State),
	}
}

// フラットなデータからグループ・コンテンツを変換
res.Groups = convertGroupsFlat(groups, contents, recipeItems, recipeMap, ingredientGroupsMap)

return res
```

**ポイント**:
- `seoTargetKeyword != nil && seoTargetKeyword.ID > 0` でチェック
- `SeoTargetKeywordBasic` に変換（Response 用の簡易構造体）
- `State` は `int64` にキャスト

---

### 7. Handler テストの修正

**ファイル**: `dashboard/handler/generated_list_test.go`

**変更箇所1**: setupMock 関数のシグネチャ変更

**変更前**:
```go
setupMock: func(glsMock *service.MockGeneratedList, recMock *service.MockRecipe, auMock *service.MockAdminUser) any {
```

**変更後**:
```go
setupMock: func(glsMock *service.MockGeneratedList, recMock *service.MockRecipe, auMock *service.MockAdminUser, stkMock *service.MockSeoTargetKeyword) any {
```

**変更箇所2**: Mock の追加（正常系テストケース）

**追加位置**: AdminUser の GetUserByID の後

```go
auMock.EXPECT().GetUserByID(gomock.Any(), int64(5)).Return(&model.AdminUser{
	ID:   5,
	Name: "Admin User",
}, nil)

// 追加: SeoTargetKeyword の取得
stkMock.EXPECT().GetByID(gomock.Any(), int64(100)).Return(&model.SeoTargetKeyword{
	ID:                100,
	Keyword:           "夏野菜レシピ",
	NormalizedKeyword: "夏野菜れしぴ",
	State:             1,
}, nil)
```

**変更箇所3**: テストループ内の Mock 初期化

**変更前**:
```go
glsMock := service.NewMockGeneratedList(ctrl)
recMock := service.NewMockRecipe(ctrl)
auMock := service.NewMockAdminUser(ctrl)

tt.setupMock(glsMock, recMock, auMock)

handler := &GeneratedListImpl{
	generatedListService: glsMock,
	recipeService:        recMock,
	adminUserService:     auMock,
}
```

**変更後**:
```go
glsMock := service.NewMockGeneratedList(ctrl)
recMock := service.NewMockRecipe(ctrl)
auMock := service.NewMockAdminUser(ctrl)
stkMock := service.NewMockSeoTargetKeyword(ctrl)

tt.setupMock(glsMock, recMock, auMock, stkMock)

handler := &GeneratedListImpl{
	generatedListService:    glsMock,
	recipeService:           recMock,
	adminUserService:        auMock,
	seoTargetKeywordService: stkMock,
}
```

---

### 8. Response テストの修正

**ファイル**: `dashboard/response/generated_list_test.go`

**変更箇所**: ConvertGeneratedListDetail の呼び出しに SeoTargetKeyword 引数を追加

**変更前**:
```go
result := ConvertGeneratedListDetail(
	tt.list,
	tt.groups,
	tt.contents,
	tt.recipeItems,
	tt.recipeMap,
	tt.ingredientGroupsMap,
	tt.adminUser,
)
```

**変更後**:
```go
result := ConvertGeneratedListDetail(
	tt.list,
	tt.groups,
	tt.contents,
	tt.recipeItems,
	tt.recipeMap,
	tt.ingredientGroupsMap,
	tt.adminUser,
	tt.seoTargetKeyword,  // 追加
)
```

**テストケースへの追加**:

正常系テストケースに `seoTargetKeyword` フィールドと期待値を追加:

```go
{
	name: "正常系: グループとコンテンツが変換される",
	list: &model.GeneratedList{
		ID:                 1,
		SeoTargetKeywordID: 100,  // 既に存在
		Title:              "【夏野菜】人気レシピ10選",
		// ...
	},
	// ... 他のフィールド ...
	seoTargetKeyword: &model.SeoTargetKeyword{
		ID:                100,
		Keyword:           "夏野菜レシピ",
		NormalizedKeyword: "夏野菜れしぴ",
		State:             1,
	},
	want: &GeneratedList{
		ID:    1,
		Title: "【夏野菜】人気レシピ10選",
		SeoTargetKeyword: &SeoTargetKeywordBasic{
			ID:                100,
			Keyword:           "夏野菜レシピ",
			NormalizedKeyword: "夏野菜れしぴ",
			State:             1,
		},
		// ...
	},
},
```

---

### 9. Service テストの追加

**ファイル**: `dashboard/service/seo_target_keyword_test.go`

**追加内容**: `GetByID` メソッドのテスト

```go
func TestSeoTargetKeywordImpl_GetByID(t *testing.T) {
	t.Parallel()

	type fields struct {
		seoTargetKeywordRepo repository.SeoTargetKeyword
	}
	type args struct {
		id int64
	}
	tests := []struct {
		name      string
		fields    func(*gomock.Controller) fields
		args      args
		want      *model.SeoTargetKeyword
		assertion assert.ErrorAssertionFunc
	}{
		{
			name: "正常系: IDでSeoTargetKeywordを取得できる",
			fields: func(ctrl *gomock.Controller) fields {
				stkRepo := mock_repository.NewMockSeoTargetKeyword(ctrl)
				stkRepo.EXPECT().LoadByID(gomock.Any(), int64(1)).Return(
					&model.SeoTargetKeyword{
						ID:                1,
						Keyword:           "夏野菜レシピ",
						NormalizedKeyword: "夏野菜れしぴ",
						State:             1,
					}, nil)
				return fields{
					seoTargetKeywordRepo: stkRepo,
				}
			},
			args: args{
				id: 1,
			},
			want: &model.SeoTargetKeyword{
				ID:                1,
				Keyword:           "夏野菜レシピ",
				NormalizedKeyword: "夏野菜れしぴ",
				State:             1,
			},
			assertion: assert.NoError,
		},
		{
			name: "正常系: 存在しないIDの場合はnilを返す",
			fields: func(ctrl *gomock.Controller) fields {
				stkRepo := mock_repository.NewMockSeoTargetKeyword(ctrl)
				stkRepo.EXPECT().LoadByID(gomock.Any(), int64(999)).Return(nil, nil)
				return fields{
					seoTargetKeywordRepo: stkRepo,
				}
			},
			args: args{
				id: 999,
			},
			want:      nil,
			assertion: assert.NoError,
		},
		{
			name: "異常系: リポジトリエラー",
			fields: func(ctrl *gomock.Controller) fields {
				stkRepo := mock_repository.NewMockSeoTargetKeyword(ctrl)
				stkRepo.EXPECT().LoadByID(gomock.Any(), int64(1)).Return(nil, errors.New("database error"))
				return fields{
					seoTargetKeywordRepo: stkRepo,
				}
			},
			args: args{
				id: 1,
			},
			want:      nil,
			assertion: assert.Error,
		},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			t.Parallel()

			ctrl := gomock.NewController(t)
			defer ctrl.Finish()

			fields := tt.fields(ctrl)
			s := &SeoTargetKeywordImpl{
				seoTargetKeywordRepo: fields.seoTargetKeywordRepo,
			}
			got, err := s.GetByID(context.TODO(), tt.args.id)
			tt.assertion(t, err)
			if diff := cmp.Diff(tt.want, got); diff != "" {
				t.Errorf("GetByID() mismatch (-want +got):\n%s", diff)
			}
		})
	}
}
```

---

### 10. SQL テストの追加

**ファイル**: `infrastructure/sql/seo_target_keyword_test.go`

**追加内容**: `LoadByID` メソッドのテスト

```go
func TestSeoTargetKeyword_LoadByID(t *testing.T) {
	t.Parallel()

	repo := NewSeoTargetKeyword()
	testutil.CleanupTables(t, repo.getTable())

	now := time.Date(2025, 1, 15, 10, 0, 0, 0, time.UTC)

	// テストデータ作成
	keyword1 := &model.SeoTargetKeyword{
		ID:                1,
		Keyword:           "夏野菜レシピ",
		NormalizedKeyword: "夏野菜れしぴ",
		State:             1,
		Timestamp:         common.Timestamp{CreatedAt: now, UpdatedAt: now},
	}
	insertSeoTargetKeyword(t, keyword1)

	tests := []struct {
		name    string
		id      int64
		want    *model.SeoTargetKeyword
		wantErr bool
	}{
		{
			name:    "正常系: 存在するIDで取得成功",
			id:      1,
			want:    keyword1,
			wantErr: false,
		},
		{
			name:    "正常系: 存在しないIDの場合はnil",
			id:      999,
			want:    nil,
			wantErr: false,
		},
	}

	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			ctx := context.Background()
			got, err := repo.LoadByID(ctx, tt.id)

			if tt.wantErr {
				assert.Error(t, err)
			} else {
				assert.NoError(t, err)
				if tt.want == nil {
					assert.Nil(t, got)
				} else {
					assert.NotNil(t, got)
					assert.Equal(t, tt.want.ID, got.ID)
					assert.Equal(t, tt.want.Keyword, got.Keyword)
					assert.Equal(t, tt.want.NormalizedKeyword, got.NormalizedKeyword)
					assert.Equal(t, tt.want.State, got.State)
				}
			}
		})
	}
}

func insertSeoTargetKeyword(t *testing.T, keyword *model.SeoTargetKeyword) {
	_, err := db.GetSession("m1").InsertInto("seo_target_keywords").
		Columns("id", "keyword", "normalized_keyword", "state", "created_at", "updated_at").
		Record(keyword).
		Exec()
	assert.NoError(t, err)
}
```

---

### 11. Mock 再生成

**コマンド**:
```bash
go tool gomockhandler mockgen
```

または pre-commit hook で自動実行される。

---

## Critical Files まとめ

### 新規追加・変更が必要なファイル（11ファイル）

1. **repository/seo_target_keyword.go** - LoadByID インターフェース追加
2. **infrastructure/sql/seo_target_keyword.go** - LoadByID 実装追加
3. **dashboard/service/seo_target_keyword.go** - GetByID 追加
4. **dashboard/handler/generated_list.go** - SeoTargetKeyword 取得ロジック追加
5. **dashboard/response/generated_list.go** - ConvertGeneratedListDetail に引数追加
6. **dashboard/handler/generated_list_test.go** - Mock 追加
7. **dashboard/response/generated_list_test.go** - テストケース修正
8. **dashboard/service/seo_target_keyword_test.go** - GetByID テスト追加
9. **infrastructure/sql/seo_target_keyword_test.go** - LoadByID テスト追加
10. **dashboard/service/mock_seo_target_keyword.go** - Mock 再生成
11. **repository/mock_repository/mock_seo_target_keyword.go** - Mock 再生成

---

## 検証方法

### 1. SQL層テスト
```bash
go test -v ./infrastructure/sql -run TestSeoTargetKeyword_LoadByID
```

### 2. Service層テスト
```bash
go test -v ./dashboard/service -run TestSeoTargetKeywordImpl_GetByID
```

### 3. Handler テスト
```bash
go test -v ./dashboard/handler -run TestGeneratedListImpl_GetGeneratedList
```

### 4. Response テスト
```bash
go test -v ./dashboard/response -run TestConvertGeneratedListDetail
```

### 5. 全テスト実行
```bash
go test -v ./dashboard/handler ./dashboard/service ./dashboard/response ./infrastructure/sql
```

---

## 実装後の動作イメージ

```json
GET /dashboard/generated_lists/1

{
  "id": 1,
  "title": "【夏野菜】人気レシピ10選",
  "description": "今夏人気の夏野菜を使ったレシピをご紹介！",
  "seo_target_keyword": {
    "id": 100,
    "keyword": "夏野菜レシピ",
    "normalized_keyword": "夏野菜れしぴ",
    "state": 1
  },
  "updated_by_admin_user_name": "Admin User",
  "groups": [...]
}
```
