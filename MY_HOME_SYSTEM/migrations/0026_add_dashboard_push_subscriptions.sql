-- ダッシュボードのアプリ通知(Web Push)を受け取る端末の登録。
--
-- services/web_push_service.py が読み書きする。端末の「通知をオンにする」で1行増え、
-- 「オフにする」か、配信サービスが「登録は無効」(404/410)と返したときに消える。
-- endpoint は知っていれば通知を送り付けられる値なので、ログには出さない。
CREATE TABLE IF NOT EXISTS dashboard_push_subscriptions (
    endpoint TEXT PRIMARY KEY,
    p256dh TEXT NOT NULL,
    auth TEXT NOT NULL,
    created_at TEXT NOT NULL
);
