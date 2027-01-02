-- このファイルは生成物です。手で編集しないでください。
--
-- migrations/ 配下の全マイグレーションを空の SQLite DB へ適用した結果のスキーマ
-- (sqlite_master の CREATE 文を作成順に列挙したもの)で、参照用ドキュメントです。
-- 実行時にはどこからも読み込まれず、スキーマの唯一の定義元は migrations/ です
-- (Issue #330。位置づけの経緯は migrations/README.md の「current_schema.sql との関係」参照)。
--
-- 再生成: MY_HOME_SYSTEM/ で
--   python init_unified_db.py --dump-schema
-- tests/test_current_schema_sql.py が「本ファイル == 再生成結果」を検証するため、
-- マイグレーションを追加・変更した PR では必ず再生成してコミットすること。
CREATE TABLE schema_migrations (
            version TEXT PRIMARY KEY,
            applied_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );
CREATE TABLE sqlite_sequence(name,seq);
CREATE TABLE daily_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT,
    category TEXT NOT NULL, 
    detail TEXT,
    timestamp DATETIME NOT NULL
);
CREATE TABLE switchbot_meter_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT,
    device_name TEXT,
    temperature REAL,
    humidity REAL,
    timestamp DATETIME NOT NULL
);
CREATE TABLE power_usage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT,
    device_name TEXT,
    wattage REAL,
    timestamp DATETIME NOT NULL
, device_category TEXT);
CREATE TABLE device_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp DATETIME NOT NULL,
    device_name TEXT,
    device_id TEXT,
    device_type TEXT,
    power_watts REAL,
    temperature_celsius REAL,
    humidity_percent REAL,
    contact_state TEXT,
    movement_state TEXT,
    brightness_state TEXT,
    hub_onoff TEXT,
    cam_onoff TEXT,
    threshold_watts REAL
, nas_usage_percent REAL);
CREATE TABLE ohayo_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT,
    user_name TEXT,
    message TEXT,
    timestamp TEXT,
    recognized_keyword TEXT
);
CREATE TABLE food_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT,
    user_name TEXT,
    meal_date TEXT,
    meal_time_category TEXT,
    menu_category TEXT,
    timestamp DATETIME
);
CREATE TABLE daily_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT,
    user_name TEXT,
    date TEXT,
    category TEXT,
    value TEXT,
    timestamp DATETIME
);
CREATE TABLE health_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_name TEXT,
    status TEXT,
    note TEXT,
    timestamp DATETIME
);
CREATE TABLE car_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    action TEXT,
    rule_name TEXT,
    timestamp DATETIME,
    score REAL
);
CREATE TABLE child_health_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT,
    user_name TEXT,
    child_name TEXT,
    condition TEXT,
    timestamp DATETIME NOT NULL
);
CREATE TABLE defecation_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT,
    user_name TEXT,
    record_type TEXT,
    condition TEXT,
    note TEXT,
    timestamp DATETIME NOT NULL
);
CREATE TABLE ai_report_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    message TEXT,
    timestamp DATETIME NOT NULL
);
CREATE TABLE shopping_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    platform TEXT,
    order_date TEXT,
    item_name TEXT,
    price INTEGER,
    email_id TEXT UNIQUE,
    timestamp DATETIME NOT NULL
);
CREATE TABLE haircut_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    platform TEXT,
    visit_date TEXT,
    shop_name TEXT,
    menu TEXT,
    price INTEGER,
    email_id TEXT UNIQUE,
    timestamp DATETIME NOT NULL
);
CREATE TABLE weather_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    location TEXT DEFAULT '伊丹',
    min_temp REAL,
    max_temp REAL,
    weather_desc TEXT,
    max_pop INTEGER,
    umbrella_level TEXT,
    recorded_at TEXT,
    UNIQUE(date, location)
);
CREATE TABLE security_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT,
    device_name TEXT,
    classification TEXT,
    image_path TEXT,
    recorded_at TEXT
);
CREATE TABLE bicycle_parking_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    area_name TEXT,
    status_text TEXT,
    waiting_count INTEGER,
    timestamp DATETIME NOT NULL
);
CREATE TABLE land_price_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trade_id TEXT UNIQUE,
    prefecture TEXT,
    city TEXT,
    district TEXT,
    type TEXT,
    price INTEGER,
    area_m2 INTEGER,
    price_per_m2 INTEGER,
    transaction_period TEXT,
    recorded_at DATETIME NOT NULL
);
CREATE TABLE nas_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp DATETIME NOT NULL,
    device_name TEXT,
    ip_address TEXT,
    status_ping TEXT,
    status_mount TEXT,
    total_gb INTEGER,
    used_gb INTEGER,
    free_gb INTEGER,
    percent REAL
);
CREATE TABLE quest_users (
    user_id TEXT PRIMARY KEY,
    name TEXT,
    job_class TEXT,
    level INTEGER DEFAULT 1,
    exp INTEGER DEFAULT 0,
    gold INTEGER DEFAULT 0,
    medal_count INTEGER DEFAULT 0,
    avatar TEXT DEFAULT '🙂',
    updated_at DATETIME
, role TEXT);
CREATE TABLE reward_master (
    reward_id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    cost_gold INTEGER,
    category TEXT,
    icon_key TEXT,
    desc TEXT,
    target TEXT DEFAULT 'all'
, description TEXT);
CREATE TABLE equipment_master (
    equipment_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    type TEXT, 
    power INTEGER,
    cost_gold INTEGER,
    icon_key TEXT
);
CREATE TABLE user_equipments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT,
    equipment_id INTEGER,
    is_equipped INTEGER DEFAULT 0,
    acquired_at DATETIME,
    UNIQUE(user_id, equipment_id)
);
CREATE TABLE party_state (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    current_boss_id INTEGER DEFAULT 1,
    current_hp INTEGER DEFAULT 0,
    max_hp INTEGER DEFAULT 100,
    week_start_date TEXT,
    is_defeated INTEGER DEFAULT 0,
    total_damage INTEGER DEFAULT 0,
    charge_gauge INTEGER DEFAULT 0,
    updated_at TEXT
);
CREATE TABLE family_mileage (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    target_name TEXT NOT NULL,
    current_exp INTEGER DEFAULT 0,
    target_exp INTEGER NOT NULL,
    updated_at DATETIME
);
CREATE TABLE family_mileage_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    target_name TEXT NOT NULL,
    achieved_exp INTEGER NOT NULL,
    target_exp INTEGER NOT NULL,
    completed_at DATETIME NOT NULL
);
CREATE TABLE bounties (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    description TEXT,
    reward_gold INTEGER DEFAULT 0,
    reward_exp INTEGER DEFAULT 0,
    target_type TEXT NOT NULL,
    target_user_id TEXT,
    status TEXT DEFAULT 'OPEN',
    created_by TEXT NOT NULL,
    assignee_id TEXT,
    created_at DATETIME NOT NULL,
    updated_at DATETIME,
    completed_at DATETIME
);
CREATE TABLE suumo_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    property_id TEXT UNIQUE,
    title TEXT,
    address TEXT,
    rent_price INTEGER,
    url TEXT,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_power_usage_device_ts
ON power_usage (device_id, timestamp DESC);
CREATE INDEX idx_switchbot_logs_device_ts
ON switchbot_meter_logs (device_id, timestamp DESC);
CREATE INDEX idx_device_records_device_ts
ON device_records (device_id, timestamp DESC);
CREATE TABLE "quest_master" (
        quest_id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        description TEXT,
        quest_type TEXT DEFAULT 'daily',
        exp_gain INTEGER DEFAULT 10,
        gold_gain INTEGER DEFAULT 5,
        icon_key TEXT,
        day_of_week TEXT,
        target_user TEXT DEFAULT 'all',
        start_date TEXT,
        end_date TEXT,
        occurrence_chance REAL DEFAULT 1.0,
        start_time TEXT,
        end_time TEXT,
        days TEXT,
        pre_requisite_quest_id INTEGER DEFAULT NULL,
        reset_period TEXT DEFAULT 'daily'
, required INTEGER NOT NULL DEFAULT 1);
CREATE INDEX idx_device_records_ts
    ON device_records (timestamp);
CREATE INDEX idx_power_usage_ts
    ON power_usage (timestamp);
CREATE INDEX idx_switchbot_meter_logs_ts
    ON switchbot_meter_logs (timestamp);
CREATE INDEX idx_nas_records_ts
    ON nas_records (timestamp);
CREATE INDEX idx_bicycle_parking_records_ts
    ON bicycle_parking_records (timestamp);
CREATE INDEX idx_security_logs_ts
    ON security_logs (timestamp);
CREATE TABLE "quest_history" (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT,
    quest_id INTEGER,
    quest_title TEXT,
    status TEXT DEFAULT 'approved',
    completed_at DATETIME NOT NULL,
    exp_earned INTEGER NOT NULL DEFAULT 0,
    gold_earned INTEGER NOT NULL DEFAULT 0,
    medals_earned INTEGER NOT NULL DEFAULT 0,
    linked_history_id INTEGER DEFAULT NULL,
    FOREIGN KEY (user_id) REFERENCES quest_users(user_id)
);
CREATE INDEX idx_quest_history_user_quest_completed
    ON quest_history (user_id, quest_id, completed_at DESC, status);
CREATE INDEX idx_quest_history_status_completed
    ON quest_history (status, completed_at DESC);
CREATE TABLE "reward_history" (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT,
    reward_id INTEGER,
    reward_title TEXT,
    cost_gold INTEGER,
    redeemed_at DATETIME NOT NULL,
    FOREIGN KEY (user_id) REFERENCES quest_users(user_id)
);
CREATE INDEX idx_reward_history_user_reward_redeemed
    ON reward_history (user_id, reward_id, redeemed_at DESC);
CREATE TABLE "user_inventory" (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT,
    reward_id INTEGER,
    status TEXT DEFAULT 'owned',
    purchased_at DATETIME NOT NULL,
    used_at DATETIME,
    FOREIGN KEY (user_id) REFERENCES quest_users(user_id),
    FOREIGN KEY (reward_id) REFERENCES reward_master(reward_id)
);
CREATE INDEX idx_user_inventory_user_status
    ON user_inventory (user_id, status);
CREATE INDEX idx_user_inventory_user_reward_used
    ON user_inventory (user_id, reward_id, used_at DESC);
CREATE TABLE "routine_progress" (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    flow_key TEXT NOT NULL,
    progress_date TEXT NOT NULL,
    current_step_index INTEGER NOT NULL DEFAULT 0,
    in_free_time INTEGER NOT NULL DEFAULT 0,
    steps_status TEXT NOT NULL DEFAULT '{}',
    bonus_gold INTEGER NOT NULL DEFAULT 0,
    bonus_exp INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    skipped_keys TEXT NOT NULL DEFAULT '[]', clear_gold INTEGER NOT NULL DEFAULT 0, clear_exp INTEGER NOT NULL DEFAULT 0, has_night_draw INTEGER NOT NULL DEFAULT 1, has_morning_draw INTEGER NOT NULL DEFAULT 1,
    UNIQUE(user_id, flow_key, progress_date),
    FOREIGN KEY (user_id) REFERENCES quest_users(user_id)
);
CREATE INDEX idx_routine_progress_user_date
    ON routine_progress(user_id, progress_date);
CREATE TABLE "routine_step_events" (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    flow_key TEXT NOT NULL,
    progress_date TEXT NOT NULL,
    step_key TEXT NOT NULL,
    from_status TEXT,
    to_status TEXT NOT NULL,
    source TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES quest_users(user_id)
);
CREATE INDEX idx_routine_step_events_user_date
    ON routine_step_events(user_id, progress_date);
CREATE INDEX idx_routine_step_events_occurred
    ON routine_step_events(occurred_at);
CREATE TABLE "quest_cancellation_audit" (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    history_id INTEGER NOT NULL,
    user_id TEXT,
    cancelled_by TEXT NOT NULL,
    quest_id INTEGER,
    quest_title TEXT,
    status_before TEXT,
    completed_at DATETIME,
    exp_earned INTEGER,
    gold_earned INTEGER,
    medals_earned INTEGER,
    linked_history_id INTEGER,
    cascaded INTEGER NOT NULL DEFAULT 0,
    rewards_reverted INTEGER NOT NULL DEFAULT 0,
    cancelled_at DATETIME NOT NULL,
    FOREIGN KEY (user_id) REFERENCES quest_users(user_id)
);
CREATE INDEX idx_quest_cancellation_audit_history
    ON quest_cancellation_audit (history_id);
CREATE INDEX idx_quest_cancellation_audit_user_time
    ON quest_cancellation_audit (user_id, cancelled_at DESC);
CREATE TABLE mfujin_blog_notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    article_url TEXT NOT NULL UNIQUE,
    article_title TEXT NOT NULL,
    published_at TEXT,
    fetched_at TEXT NOT NULL,
    sent_at TEXT,
    status TEXT NOT NULL,
    image_count INTEGER NOT NULL DEFAULT 0,
    error_detail TEXT
, attempt_count INTEGER NOT NULL DEFAULT 0);
CREATE TABLE ui_tap_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT NOT NULL UNIQUE,   
    user_id TEXT,                    
    session_id TEXT NOT NULL,        
    occurred_at TEXT NOT NULL,       
    received_at TEXT NOT NULL,       
    screen TEXT NOT NULL,            
    element_id TEXT,                 
    element_tag TEXT,                
    is_interactive INTEGER NOT NULL, 
    x_pct REAL,                      
    y_pct REAL,                      
    layout_mode TEXT                 
);
CREATE INDEX idx_ui_tap_events_occurred_at
    ON ui_tap_events(occurred_at);
CREATE INDEX idx_ui_tap_events_user_occurred
    ON ui_tap_events(user_id, occurred_at);
CREATE TABLE server_boot_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    booted_at TEXT NOT NULL,      
    commit_sha TEXT,              
    commit_subject TEXT,          
    branch TEXT,                  
    pid INTEGER,                  
    reason TEXT NOT NULL DEFAULT 'unknown'
);
CREATE INDEX idx_server_boot_events_booted_at
    ON server_boot_events(booted_at);
CREATE TABLE parking_recordings (
    file TEXT PRIMARY KEY,                 
    started_at TEXT NOT NULL,              
    status TEXT NOT NULL,
    observation_count INTEGER NOT NULL DEFAULT 0,
    processed_at TEXT NOT NULL             
);
CREATE INDEX idx_parking_recordings_started_at
    ON parking_recordings(started_at);
CREATE TABLE parking_observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    observed_at TEXT NOT NULL,
    file TEXT NOT NULL,                    
    is_ir INTEGER NOT NULL,                
    saturation REAL NOT NULL,
    flagstone_edge REAL NOT NULL,
    flagstone_lap_var REAL NOT NULL,
    floor_mean REAL NOT NULL,
    floor_std REAL NOT NULL,
    floor_edge REAL NOT NULL,
    floor_outlier REAL NOT NULL
);
CREATE INDEX idx_parking_observations_observed_at
    ON parking_observations(observed_at);
CREATE TABLE dashboard_push_subscriptions (
    endpoint TEXT PRIMARY KEY,
    p256dh TEXT NOT NULL,
    auth TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE gear_special_draws (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    earned_date TEXT NOT NULL,
    kind TEXT NOT NULL,
    drawn_at TEXT NOT NULL,
    UNIQUE (user_id, earned_date),
    UNIQUE (user_id, kind)
);
CREATE TABLE gear_second_draws (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    earned_date TEXT NOT NULL,
    kind TEXT NOT NULL,
    drawn_at TEXT NOT NULL,
    UNIQUE (user_id, earned_date),
    UNIQUE (user_id, kind)
);
CREATE TABLE gear_third_draws (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    earned_date TEXT NOT NULL,
    kind TEXT NOT NULL,
    drawn_at TEXT NOT NULL,
    UNIQUE (user_id, earned_date),
    UNIQUE (user_id, kind)
);
CREATE TABLE gear_medal_draws (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    exchanged_date TEXT NOT NULL,
    exchanged_at TEXT NOT NULL,
    kind TEXT,
    drawn_at TEXT,
    UNIQUE (user_id, kind)
);
CREATE TABLE lab_measurements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    measured_at TEXT NOT NULL,
    kind TEXT NOT NULL,
    value REAL NOT NULL,
    unit TEXT,
    note TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX idx_lab_measurements_kind_time ON lab_measurements (kind, measured_at);
CREATE TABLE lab_questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    question TEXT NOT NULL,
    asked_by TEXT NOT NULL,
    asked_on TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL
);
CREATE TABLE lab_experiments (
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
CREATE INDEX idx_lab_experiments_question ON lab_experiments (question_id);
CREATE TABLE lab_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    week_start TEXT NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    summary_json TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'auto',
    created_at TEXT NOT NULL,
    UNIQUE (week_start, source)
);
