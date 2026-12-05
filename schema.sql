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





--  節次表（全組共用）
CREATE TABLE IF NOT EXISTS periods (
    period_no   INTEGER PRIMARY KEY,
    start_time  TIME NOT NULL,
    end_time    TIME NOT NULL,
    is_break    BOOLEAN NOT NULL DEFAULT FALSE,
    CHECK (start_time < end_time)
);

INSERT INTO periods (period_no, start_time, end_time, is_break) VALUES
    (1,  '08:10', '09:00', FALSE),
    (2,  '09:10', '10:00', FALSE),
    (3,  '10:10', '11:00', FALSE),
    (4,  '11:10', '12:00', FALSE),
    (5,  '12:10', '13:00', TRUE),   -- 午休（可借用，僅標記）
    (6,  '13:30', '14:20', FALSE),
    (7,  '14:30', '15:20', FALSE),
    (8,  '15:30', '16:20', FALSE),
    (9,  '16:30', '17:20', FALSE),
    (10, '17:30', '18:20', FALSE),
    (11, '18:30', '19:20', FALSE),
    (12, '19:30', '20:20', FALSE),
    (13, '20:30', '21:20', FALSE)
ON CONFLICT (period_no) DO NOTHING;


-- 學期表（模組三「每週固定排課」會用到）

CREATE TABLE IF NOT EXISTS semesters (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(20) UNIQUE NOT NULL,   -- 例：113-1、113-2
    start_date  DATE NOT NULL,
    end_date    DATE NOT NULL,
    is_current  BOOLEAN NOT NULL DEFAULT FALSE,
    CHECK (start_date < end_date)
);

-- 保證同時間最多只有一個「當前學期」
CREATE UNIQUE INDEX IF NOT EXISTS uniq_current_semester
    ON semesters (is_current) WHERE is_current = TRUE;

-- 預設學期供測試
INSERT INTO semesters (name, start_date, end_date, is_current) VALUES
    ('113-1', '2024-09-09', '2025-01-10', TRUE)
ON CONFLICT (name) DO NOTHING;


-- 可借物品
CREATE TABLE IF NOT EXISTS items (
    id          SERIAL PRIMARY KEY,
    item_code   VARCHAR(20) UNIQUE NOT NULL,
    name        VARCHAR(100) NOT NULL,
    category    VARCHAR(20) NOT NULL,           -- key / projector / laptop / cable
    total_qty   INTEGER NOT NULL DEFAULT 1
                CHECK (total_qty >= 0),
    is_active   BOOLEAN NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);



-- 4. 借用申請單
CREATE TABLE IF NOT EXISTS borrow_requests (
    id              SERIAL PRIMARY KEY,
    user_id         INTEGER NOT NULL REFERENCES users(id),
    room_id         INTEGER NOT NULL REFERENCES rooms(id),
    borrow_date     DATE NOT NULL,
    start_period    INTEGER NOT NULL REFERENCES periods(period_no),
    end_period      INTEGER NOT NULL REFERENCES periods(period_no),
    purpose         TEXT,
    status          VARCHAR(20) NOT NULL DEFAULT 'pending'
        CHECK (status IN
            ('pending', 'approved', 'rejected', 'cancelled',
             'checked_out', 'returned')),
    reviewer_id     INTEGER REFERENCES users(id),
    review_comment  TEXT,
    reviewed_at     TIMESTAMP,
    checked_out_at  TIMESTAMP,
    checked_out_by  INTEGER REFERENCES users(id),
    returned_at     TIMESTAMP,
    returned_by     INTEGER REFERENCES users(id),
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CHECK (end_period >= start_period)
);

-- 週視圖查詢：WHERE room_id = ? AND borrow_date BETWEEN ? AND ?
CREATE INDEX IF NOT EXISTS idx_borrow_room_date
    ON borrow_requests (room_id, borrow_date);

-- 我的申請列表
CREATE INDEX IF NOT EXISTS idx_borrow_user
    ON borrow_requests (user_id);

-- 管理員待審 / 全部紀錄篩選
CREATE INDEX IF NOT EXISTS idx_borrow_status
    ON borrow_requests (status);


-- 5. 申請單的物品明細（一張單可借多項）
CREATE TABLE IF NOT EXISTS borrow_request_items (
    id                 SERIAL PRIMARY KEY,
    borrow_request_id  INTEGER NOT NULL
        REFERENCES borrow_requests(id) ON DELETE CASCADE,
    item_id            INTEGER NOT NULL REFERENCES items(id),
    quantity           INTEGER NOT NULL DEFAULT 1
        CHECK (quantity > 0),
    UNIQUE (borrow_request_id, item_id)
);
-- ==========================================
-- 6. 課程排課表（模組三：志願排課模組）
-- ==========================================
CREATE TABLE IF NOT EXISTS course_schedules (
    id              SERIAL PRIMARY KEY,
    course_name     VARCHAR(100) NOT NULL,                      -- 課程名稱
    teacher_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, -- 授課教師
    room_id         INTEGER NOT NULL REFERENCES rooms(id) ON DELETE CASCADE, -- 教室
    course_date     DATE NOT NULL,                              -- 排課日期 (YYYY-MM-DD)
    start_period    INTEGER NOT NULL REFERENCES periods(period_no), -- 開始節次 (1~13)
    end_period      INTEGER NOT NULL REFERENCES periods(period_no),   -- 結束節次 (1~13)
    created_by      INTEGER REFERENCES users(id),               -- 建立者（老師自行登記或管理員指派）
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CHECK (end_period >= start_period)
);

-- 加速週日曆查詢與衝堂檢查的索引
CREATE INDEX IF NOT EXISTS idx_course_date_room
    ON course_schedules (course_date, room_id);

CREATE INDEX IF NOT EXISTS idx_course_teacher
    ON course_schedules (teacher_id);

-- ==========================================
-- 6. 課程排課表（模組三：志願排課模組）
-- ==========================================
CREATE TABLE IF NOT EXISTS course_schedules (
    id              SERIAL PRIMARY KEY,
    course_name     VARCHAR(100) NOT NULL,                      -- 課程名稱
    teacher_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, -- 授課教師
    room_id         INTEGER NOT NULL REFERENCES rooms(id) ON DELETE CASCADE, -- 教室
    course_date     DATE NOT NULL,                              -- 排課日期 (YYYY-MM-DD)
    start_period    INTEGER NOT NULL REFERENCES periods(period_no), -- 開始節次 (1~13)
    end_period      INTEGER NOT NULL REFERENCES periods(period_no),   -- 結束節次 (1~13)
    created_by      INTEGER REFERENCES users(id),               -- 建立者（老師自行登記或管理員指派）
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CHECK (end_period >= start_period)
);

-- 加速週日曆查詢與衝堂檢查的索引
CREATE INDEX IF NOT EXISTS idx_course_date_room
    ON course_schedules (course_date, room_id);

CREATE INDEX IF NOT EXISTS idx_course_teacher
    ON course_schedules (teacher_id);