-- ちいさなメダル1枚でガチャを1回引けるようにする(1人1日3枚まで)。
--
-- メダルを使った時点で1行足し(kind は NULL)、引いたときに kind と drawn_at を埋める。
-- kind が NULL の行は、まだ引いていない1回分で、期限は無い。
CREATE TABLE IF NOT EXISTS gear_medal_draws (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    exchanged_date TEXT NOT NULL,
    exchanged_at TEXT NOT NULL,
    kind TEXT,
    drawn_at TEXT,
    UNIQUE (user_id, kind)
);
