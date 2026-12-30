-- 「就寝」をやめて、夜のやることが全部できたときに報酬とガチャを渡すための列とテーブル。
--
-- clear_gold / clear_exp: 夜が全部できたときに実際に渡した額。取り消したときに、渡した分だけを返してもらう。
-- 「就寝」を押し終えた日は、そのときの報酬(70G・50EXP)を渡し済みとして写す。これが無いと、
-- 反映した日に夜の項目を押し直したときに二重に渡り、冒険の記録でも過去の日の額が減って見える。
ALTER TABLE routine_progress ADD COLUMN clear_gold INTEGER NOT NULL DEFAULT 0;
ALTER TABLE routine_progress ADD COLUMN clear_exp INTEGER NOT NULL DEFAULT 0;
-- 夜のガチャを数える日か。反映より前の日の分がまとめて引けないよう、過去の行だけ0にする
-- (JSTの朝5時で日付が変わるので、UTCの+4時間)。
ALTER TABLE routine_progress ADD COLUMN has_night_draw INTEGER NOT NULL DEFAULT 1;

UPDATE routine_progress SET clear_gold = 70, clear_exp = 50
WHERE flow_key = 'pm' AND clear_gold = 0 AND json_extract(steps_status, '$.sleep') = 'done';
UPDATE routine_progress SET has_night_draw = 0 WHERE progress_date < date('now', '+4 hours');

-- 同じ日に引いた2回目のガチャ。1回目は gear_special_draws(1日1行)のまま変えない。
CREATE TABLE IF NOT EXISTS gear_second_draws (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    earned_date TEXT NOT NULL,
    kind TEXT NOT NULL,
    drawn_at TEXT NOT NULL,
    UNIQUE (user_id, earned_date),
    UNIQUE (user_id, kind)
);
