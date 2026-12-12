-- 共用帳號資料表
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(50) UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    name VARCHAR(100) NOT NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'user'
        CHECK (role IN ('user', 'teacher', 'admin')),
    status VARCHAR(20) NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'approved', 'rejected')),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 共用教室資料表
CREATE TABLE IF NOT EXISTS rooms (
    id SERIAL PRIMARY KEY,
    code VARCHAR(20) UNIQUE NOT NULL,
    name VARCHAR(100) NOT NULL,
    floor VARCHAR(10) NOT NULL,
    capacity INTEGER NOT NULL CHECK (capacity > 0),
    equipment TEXT,
    description TEXT,
    image_url TEXT,
    panorama_url TEXT,
    map_x DOUBLE PRECISION,
    map_y DOUBLE PRECISION,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
-- 帳號審核紀錄
ALTER TABLE users
ADD COLUMN IF NOT EXISTS reviewed_at TIMESTAMP;

ALTER TABLE users
ADD COLUMN IF NOT EXISTS reviewed_by INTEGER
REFERENCES users(id) ON DELETE SET NULL;

-- Google 登入使用 Google 帳號的固定識別碼
ALTER TABLE users ADD COLUMN IF NOT EXISTS google_sub VARCHAR(255);
CREATE UNIQUE INDEX IF NOT EXISTS users_google_sub_unique ON users (google_sub);
