# SE-final｜暨大管院空間管理系統

## 功能總覽

- **首頁與公告系統**：系統入口、分類公告瀏覽、管理員發布／刪除公告
- **多語系切換**：支援繁體中文與英文介面切換
- **共用登入與帳號管理**：帳號密碼與 Google 登入／綁定、教師註冊與管理員審核
- **A 模組｜空間查詢與導覽**：教室條件篩選、空間詳細頁（平面圖／360° 全景）、後台教室與座標管理
- **B 模組｜空間／物品預約借用**：依教室或日期查詢可借時段、教室與物品借用、借用審核／領取／歸還、設備庫存管理
- **C 模組｜志願排課模組**：教師／管理員排課、週日曆總覽、與借用時段雙向衝突檢查、教師帳號對應

---

## 功能說明

### 首頁與公告系統
從首頁 `/` 進入各模組並瀏覽公告（支援依「借用」或「排課」分類）。管理員可透過 `/api/announcements` 新增或刪除公告，支援置頂、標籤樣式與站內連結。

### 多語系切換
導覽列可透過 `/language/{language}` 在繁體中文（`zh-Hant`）與英文（`en`）間切換，設定會儲存於 Cookie 中。

### 共用登入與帳號管理
- 從導覽列進入 `/login`，可使用原帳號密碼或 Google 登入，並可於登入後進入帳號設定完成 Google 綁定。
- 首次以未綁定的 Google 帳號登入會自動建立一般使用者帳號；已綁定帳號則沿用原本角色與審核狀態。
- 提供教師帳號註冊（`/register/teacher`）及管理員審核頁面。

### A 模組｜空間查詢與導覽
無須登入即可直接瀏覽：
- **空間查詢**（`/rooms-page`）：依空間名稱／編號、樓層、容納人數與設備篩選教室。
- **樓層導覽**（`/floorplans-page`）：互動式樓層平面圖瀏覽各空間位置。
- **空間詳細頁**（`/rooms-page/{room_id}`）：檢視空間實景、設備資訊、平面圖位置、360° 全景（Pannellum），並可直接連往該教室可借時段。
- **管理員後台**（`/admin/rooms-page`、`/admin/positions-page`）：新增、修改、刪除教室資料，以及設定平面圖上的教室座標。

### B 模組｜空間／物品預約借用
需登入且通過審核後方可使用：
- **查詢與借用**（`/borrows-page`、`/borrows-room-page`、`/borrows-date-page`）：支援依教室週視圖或依日期查詢可借時段，可同時借用多項物品，並自動檢查是否與排課時段衝突。
- **我的借用紀錄**（`/my-borrows-page`）：查看個人申請紀錄與狀態，並可取消待審核（`pending`）的申請。
- **管理員後台**（`/admin/borrows-page`、`/admin/inventory`）：審核借用申請、登記領取與歸還，以及管理可借設備與庫存數量。

### C 模組｜志願排課模組
僅限**教師**與**管理員**使用（`/scheduling-page`、`/admin/scheduling-page`）：
- **教師**：新增、修改自己的多節次排課志願，檢視個人清單與週日曆總覽。
- **管理員**：檢視並調動全系課程、管理授課教師與系統帳號的對應關係。
- 與 B 模組共用時段佔用檢查，避免排課與借用彼此衝突。

---

## 設定與接入說明

### 啟用 Google 登入
1. 對共用 PostgreSQL 資料庫執行最新版 `schema.sql`，既有帳號會取得可留空的 Google 識別欄位。
2. 在 Google Cloud 建立「網頁應用程式」OAuth 用戶端，將下方回呼網址加入「已授權的重新導向 URI」（測試模式需加入測試使用者）。
3. 將下列設定加入 `.env` 後重啟伺服器；正式環境請使用 HTTPS 網址並設定 `SESSION_HTTPS_ONLY=true`：

```dotenv
GOOGLE_CLIENT_ID=你的 OAuth 用戶端 ID
GOOGLE_CLIENT_SECRET=你的 OAuth 用戶端密鑰
GOOGLE_REDIRECT_URI=http://localhost:8000/auth/google/callback
```

4. 本機測試時，請使用與回呼網址相同的主機名開啟應用程式（例如 `http://localhost:8000/rooms-page`）。

### 資料庫與 B、C 模組接入
- 受保護的路由請使用 `Depends(require_approved_user)`（`routes.auth`），並依模組規則檢查角色或資料擁有者；HTML 頁面未登入時可透過 `routes.signin.login_url(站內路徑)` 導向共用登入頁。
- 既有含 `course_schedules` 的資料庫，請由資料庫擁有者執行一次 [課表遷移](migrations/001_editable_department_schedule.sql)（共用 Neon 已套用）；全新資料庫可直接使用 `schema.sql` 建表。
