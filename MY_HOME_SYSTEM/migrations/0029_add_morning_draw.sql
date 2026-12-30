-- 朝のやることが全部できたときのガチャを足す(昼・夜とあわせて1日3回まで)。
--
-- has_morning_draw: 朝のガチャを数える日か(flow_key='am' の行だけで使う)。反映より前の日の分が
-- まとめて引けないよう、過去の行だけ0にする(JSTの朝5時で日付が変わるので、UTCの+4時間)。
ALTER TABLE routine_progress ADD COLUMN has_morning_draw INTEGER NOT NULL DEFAULT 1;

UPDATE routine_progress SET has_morning_draw = 0 WHERE progress_date < date('now', '+4 hours');

-- 同じ日に引いた3回目のガチャ。gear_special_draws・gear_second_draws は変えない。
CREATE TABLE IF NOT EXISTS gear_third_draws (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    earned_date TEXT NOT NULL,
    kind TEXT NOT NULL,
    drawn_at TEXT NOT NULL,
    UNIQUE (user_id, earned_date),
    UNIQUE (user_id, kind)
);
