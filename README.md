# SE-final

## 共用登入

A 模組的空間查詢、樓層導覽和教室詳細頁可直接瀏覽。從導覽列進入 `/login`，可用原帳號密碼或 Google 登入。首次以未綁定的 Google 帳號登入，會建立並登入一般使用者帳號。已有綁定的 Google 帳號會沿用原本的帳號、角色和審核狀態。需要沿用既有帳號時，可先用原帳號密碼登入，再到「帳號」完成 Google 綁定。Google 登入後可點選導覽列頭像進入帳號設定。

### 啟用 Google 登入

1. 對共用 PostgreSQL 資料庫執行最新版 `schema.sql`，既有帳號會取得可留空的 Google 識別欄位。
2. 在 Google Cloud 建立「網頁應用程式」OAuth 用戶端，將下方的回呼網址加入「已授權的重新導向 URI」。若 OAuth 應用程式使用測試模式，將測試者加入測試使用者名單。
3. 將下列設定加入現有的 `.env` 並重新啟動伺服器。正式環境使用實際 HTTPS 網址，並設定 `SESSION_HTTPS_ONLY=true`。

```dotenv
GOOGLE_CLIENT_ID=你的 OAuth 用戶端 ID
GOOGLE_CLIENT_SECRET=你的 OAuth 用戶端密鑰
GOOGLE_REDIRECT_URI=http://localhost:8000/auth/google/callback
```

4. 本機測試時，以與回呼網址相同的主機名開啟應用程式，例如 `http://localhost:8000/rooms-page`。

### B、C 模組接入

把模組掛到同一個 FastAPI 應用程式並沿用共用的 PostgreSQL 資料庫和 Session。受保護的路由使用 `Depends(require_approved_user)`（`routes.auth`），並依模組規則檢查角色或資料擁有者。HTML 頁面可在未登入時透過 `routes.signin.login_url(原本的站內路徑)` 導向共用登入頁。已登入的使用者仍須通過各路由的授權檢查。登入成功後會返回傳入的站內路徑。

已有 `course_schedules` 的資料庫，請由資料庫擁有者執行一次 [課表遷移](migrations/001_editable_department_schedule.sql)，以啟用多節次排課和教師名單，並匯入 115-1 Demo 課程。共用 Neon 已套用此次遷移。全新資料庫可用 `schema.sql` 建立資料表。
