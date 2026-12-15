-- Once on the existing SE-final database.
-- Source: https://timetable.im.ncnu.edu.tw/courses/115-1 (third-year courses)
BEGIN;
SET LOCAL lock_timeout = '5s';
LOCK TABLE public.borrow_requests IN SHARE ROW EXCLUSIVE MODE;
CREATE TABLE public.course_instructors (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) UNIQUE NOT NULL CHECK (btrim(name) <> ''),
    user_id INTEGER UNIQUE REFERENCES public.users(id) ON DELETE SET NULL
);

ALTER TABLE public.course_schedules
    ALTER COLUMN teacher_id DROP NOT NULL,
    ADD COLUMN IF NOT EXISTS end_period_no INTEGER REFERENCES public.periods(period_no)
        CHECK (end_period_no >= period_no),
    ADD COLUMN instructor_id INTEGER REFERENCES public.course_instructors(id)
        CHECK ((instructor_id IS NULL) <> (teacher_id IS NULL)),
    ADD COLUMN name_en VARCHAR(200),
    ADD COLUMN source_code VARCHAR(20) UNIQUE,
    ADD COLUMN starts_on DATE,
    ADD COLUMN ends_on DATE CHECK (
        (starts_on IS NULL AND ends_on IS NULL) OR
        (starts_on IS NOT NULL AND ends_on IS NOT NULL AND starts_on <= ends_on)
    );

GRANT SELECT, UPDATE (user_id) ON public.course_instructors TO se_final_app;

CREATE TEMP TABLE course_import (
    code text, name text, name_en text, instructor text,
    room text, day text, starts_at time, ends_at time
) ON COMMIT DROP;

INSERT INTO course_import VALUES
    ('130061', '行銷管理', 'Marketing Management', '洪嘉良', '管226', 'Mon', '09:10', '12:00'),
    ('130049', '作業系統設計與實作', 'Operating System Design and Implementation', '姜美玲', '管241', 'Mon', '13:30', '16:20'),
    ('130019', '組織行為', 'Organization Behavior', '戴榮賦', '管226', 'Mon', '13:30', '16:20'),
    ('130040', '作業系統', 'Operating Systems', '姜美玲', '管228', 'Tue', '09:10', '12:00'),
    ('130050', '生產與作業管理', 'Production and Operations Management', '白炳豐', '管226', 'Tue', '13:30', '16:20'),
    ('130077', '網頁程式設計', 'Web Programming', '陳彥錚', '管241', 'Wed', '09:10', '12:00'),
    ('130033', '作業研究', 'Operations Research', '余菁蓉', '管457', 'Wed', '13:30', '16:20'),
    ('130097', '資訊安全管理與技術', 'Information Security management and Technology', '簡宏宇', '管228', 'Thu', '13:30', '16:20'),
    ('130094', 'Linux 系統管理實務（一，入門）', 'Practical Linux System Administration - Level I, Basic', '練喆明', '管228', 'Thu', '16:30', '19:20'),
    ('130031', '軟體工程', 'Software Engineering', '陳建宏', '管241', 'Fri', '13:30', '16:20');

INSERT INTO public.course_instructors (name)
SELECT DISTINCT instructor FROM course_import;

INSERT INTO public.course_schedules
    (name, name_en, instructor_id, room_id, day, period_no, end_period_no, source_code, starts_on, ends_on)
SELECT c.name, c.name_en, i.id, r.id, c.day, first.period_no, last.period_no,
       c.code, DATE '2026-09-01', DATE '2026-12-25'
FROM course_import AS c
JOIN public.course_instructors AS i ON i.name = c.instructor
JOIN public.rooms AS r ON r.code = c.room
JOIN public.periods AS first ON first.start_time = c.starts_at AND NOT first.is_break
JOIN public.periods AS last ON last.end_time = c.ends_at AND NOT last.is_break;

DO $$
BEGIN
    IF (SELECT count(*) FROM public.course_schedules WHERE source_code IS NOT NULL) <> 10 THEN
        RAISE EXCEPTION 'Expected ten courses. Check room codes and period times.';
    END IF;
    IF EXISTS (
        SELECT 1 FROM public.course_schedules AS c
        JOIN public.borrow_requests AS b ON b.room_id = c.room_id
        WHERE c.source_code IS NOT NULL AND b.borrow_date BETWEEN c.starts_on AND c.ends_on
          AND c.day = (ARRAY['Mon','Tue','Wed','Thu','Fri','Sat','Sun'])[EXTRACT(ISODOW FROM b.borrow_date)::integer]
          AND b.status IN ('approved','checked_out') AND b.start_period <= c.end_period_no
          AND b.end_period >= c.period_no
    ) THEN
        RAISE EXCEPTION 'An existing confirmed booking overlaps a course.';
    END IF;
END $$;

COMMIT;
