-- わが家の研究所(`services/lab_service.py`・`/dashboard/lab`)の4つの表。
--
-- 研究所は家を実験場にして、家族が毎週「問い」を出し、「実験」で確かめ、週に1枚の
-- 「速報」にまとめる仕組み。家の既存の記録(室温・電気のメーター・天気)は読むだけで、
-- ここに書くのは研究所自身の記録だけ。
--
-- 決まり: 子どもの名前・顔・学校は記録に入れない。問いを出した人は名前ではなく
-- 役割(`asked_by`: kodomo / otona / claude)で持つ。

-- 計測: 研究所が自分で測った値(空の写真の明るさ、手で測った葉の長さなど)。
-- 家の既存センサーの値はここへ写さず、元の表を読む。
CREATE TABLE IF NOT EXISTS lab_measurements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    measured_at TEXT NOT NULL,
    kind TEXT NOT NULL,
    value REAL NOT NULL,
    unit TEXT,
    note TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_lab_measurements_kind_time ON lab_measurements (kind, measured_at);

-- 問い: 「今週の問い」。asked_on は問いを出した日(JSTの YYYY-MM-DD)。
CREATE TABLE IF NOT EXISTS lab_questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    question TEXT NOT NULL,
    asked_by TEXT NOT NULL,
    asked_on TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL
);

-- 実験: 問いを確かめるための仮説と方法、結果。outcome は hit(当たり) / miss(外れ) /
-- unclear(わからない)。結果が出るまでは NULL。外れも消さずに残す。
CREATE TABLE IF NOT EXISTS lab_experiments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    question_id INTEGER NOT NULL REFERENCES lab_questions(id),
    hypothesis TEXT NOT NULL,
    method TEXT NOT NULL,
    analysis TEXT,
    result TEXT,
    outcome TEXT,
    started_on TEXT NOT NULL,
    ended_on TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_lab_experiments_question ON lab_experiments (question_id);

-- 速報: 週に1枚。week_start はその週の月曜(JSTの YYYY-MM-DD)。summary_json は
-- 速報の材料にした日ごとの集計(外に出してよい形。時刻ごとの値は入れない)。
-- source は auto(ラズパイが自動で書いた下書き) / claude / person。
CREATE TABLE IF NOT EXISTS lab_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    week_start TEXT NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    summary_json TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'auto',
    created_at TEXT NOT NULL,
    UNIQUE (week_start, source)
);
