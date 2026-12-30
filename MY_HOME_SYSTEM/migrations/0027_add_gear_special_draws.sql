-- 「はぐるまで あそぶ」のとくべつガチャで引いた歯車。
--
-- services/quest/gear_service.py が読み書きする。「宿題」が終わった日1日につき1行で、
-- earned_date は宿題を終えた日(引いた日ではない)。1日に2回は引けず、同じ歯車も2回は出ないことを、2つのUNIQUEで保証する。
CREATE TABLE IF NOT EXISTS gear_special_draws (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    earned_date TEXT NOT NULL,
    kind TEXT NOT NULL,
    drawn_at TEXT NOT NULL,
    UNIQUE (user_id, earned_date),
    UNIQUE (user_id, kind)
);
