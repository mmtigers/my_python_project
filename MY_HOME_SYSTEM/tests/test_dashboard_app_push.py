"""ダッシュボードのアプリ通知(Web Push)とインストール用の付帯物のテスト。"""
import os
import stat

import pytest
from pywebpush import WebPushException

import config
from monitors import dashboard_push_monitor as monitor
from services import home_status_service, web_push_service

BASE = config.DASHBOARD_BASE_PATH
ENDPOINT = "https://fcm.googleapis.com/fcm/send/abc"
P256DH = "B" * 87
AUTH = "a" * 22


@pytest.fixture(autouse=True)
def _paths(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DASHBOARD_VAPID_KEY_PATH", str(tmp_path / "vapid.pem"))
    monkeypatch.setattr(config, "DASHBOARD_ENABLED", True)
    monkeypatch.setattr(monitor, "_STATE_FILE", str(tmp_path / "push_state.json"))


def _subscribe(client, endpoint=ENDPOINT):
    return client.post(f"{BASE}/push/subscribe", json={"endpoint": endpoint, "keys": {"p256dh": P256DH, "auth": AUTH}})


class TestSubscriptionApi:
    def test_subscribe_and_unsubscribe(self, isolated_db, api_client):
        assert _subscribe(api_client).status_code == 200
        assert _subscribe(api_client).status_code == 200
        assert [s["endpoint"] for s in web_push_service.list_subscriptions()] == [ENDPOINT]
        assert api_client.post(f"{BASE}/push/unsubscribe", json={"endpoint": ENDPOINT}).status_code == 200
        assert web_push_service.list_subscriptions() == []

    @pytest.mark.parametrize("endpoint", [
        "http://fcm.googleapis.com/x",
        "https://192.168.1.1/admin",
        "https://fcm.googleapis.com.example.com/x",
        "https://fcm.googleapis.com:8443/x",
        "https://user@fcm.googleapis.com/x",
        "https://example.com\\@fcm.googleapis.com/x",
    ])
    def test_rejects_other_destinations(self, isolated_db, api_client, endpoint):
        assert _subscribe(api_client, endpoint).status_code == 400
        assert web_push_service.list_subscriptions() == []

    def test_old_subscriptions_are_dropped(self, isolated_db, monkeypatch):
        monkeypatch.setattr(web_push_service, "MAX_SUBSCRIPTIONS", 2)
        for i in range(3):
            web_push_service.save_subscription(f"{ENDPOINT}{i}", P256DH, AUTH)
        assert len(web_push_service.list_subscriptions()) == 2

    def test_public_key_is_stable_and_private_key_is_owner_only(self, api_client):
        first = api_client.get(f"{BASE}/push/key").json()["key"]
        assert len(first) == 87
        assert api_client.get(f"{BASE}/push/key").json()["key"] == first
        assert stat.S_IMODE(os.stat(config.DASHBOARD_VAPID_KEY_PATH).st_mode) == 0o600


class TestSend:
    def test_gone_subscription_is_deleted(self, isolated_db, monkeypatch):
        web_push_service.save_subscription(ENDPOINT, P256DH, AUTH)

        def gone(**kwargs):
            raise WebPushException("gone", response=type("R", (), {"status_code": 410})())

        monkeypatch.setattr(web_push_service, "webpush", gone)
        assert web_push_service.send_notification("t", "b", "/") == 0
        assert web_push_service.list_subscriptions() == []

    def test_real_encryption_and_signature(self, isolated_db, monkeypatch):
        """pywebpush は差し替えず、HTTP送信だけを差し替えて、暗号化と署名が通ることを確かめる。"""
        import base64

        import requests
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ec

        point = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        b64 = lambda raw: base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
        web_push_service.save_subscription(ENDPOINT, b64(point), b64(os.urandom(16)))
        posted = []

        def fake_post(url, **kwargs):
            posted.append((url, kwargs["headers"]))
            return type("R", (), {"status_code": 201, "reason": "Created", "text": "", "headers": {}})()

        monkeypatch.setattr(requests, "post", fake_post)
        assert web_push_service.send_notification("t", "本文", "/") == 1
        assert posted[0][0] == ENDPOINT
        headers = {k.lower(): v for k, v in posted[0][1].items()}
        assert headers["authorization"].startswith("vapid ")
        assert headers["urgency"] == "high"


class TestMonitor:
    @pytest.fixture
    def harness(self, monkeypatch):
        state = {"alerts": [], "sent": [], "ok": 1}
        monkeypatch.setattr(web_push_service, "list_subscriptions", lambda: [{"endpoint": ENDPOINT}])
        monkeypatch.setattr(home_status_service, "collect_status_cards", lambda: ([], None))
        monkeypatch.setattr(
            home_status_service, "collect_home_alerts", lambda cards, dashboard_path: ([], state["alerts"]))

        def send(title, body, url):
            state["sent"].append((body, url))
            return state["ok"]

        monkeypatch.setattr(web_push_service, "send_notification", send)
        return state

    def test_notifies_once_even_when_value_changes(self, harness):
        Alert = home_status_service.HomeAlert
        harness["alerts"] = [Alert("実家: 3時間動きなし", "/dashboard/watch/takasago")]
        assert monitor.run(now=1000) == 1
        harness["alerts"] = [Alert("実家: 4時間動きなし", "/dashboard/watch/takasago")]
        assert monitor.run(now=1300) == 0
        assert harness["sent"] == [("実家: 3時間動きなし", "/dashboard/watch/takasago")]

    def test_notifies_again_only_after_resolved_for_a_while(self, harness):
        alerts = [home_status_service.HomeAlert("NAS: 応答なし", "/dashboard/sys/nas")]
        harness["alerts"] = alerts
        monitor.run(now=0)
        harness["alerts"] = []
        monitor.run(now=300)
        harness["alerts"] = alerts
        assert monitor.run(now=600) == 0
        harness["alerts"] = []
        monitor.run(now=600 + monitor.RESOLVE_AFTER_SEC)
        harness["alerts"] = alerts
        assert monitor.run(now=900 + monitor.RESOLVE_AFTER_SEC) == 1

    def test_new_health_anomaly_is_notified_alone(self, harness):
        Alert = home_status_service.HomeAlert
        harness["alerts"] = [Alert("定期チェック: ディスク", "/h")]
        monitor.run(now=0)
        harness["alerts"] = [Alert("定期チェック: ディスク・バックアップ", "/h")]
        assert monitor.run(now=300) == 1
        assert harness["sent"][-1] == ("定期チェック: バックアップ", "/h")

    def test_retries_when_nothing_was_delivered(self, harness):
        harness["alerts"] = [home_status_service.HomeAlert("NAS: 応答なし", None)]
        harness["ok"] = 0
        assert monitor.run(now=0) == 0
        harness["ok"] = 1
        assert monitor.run(now=300) == 1
        assert harness["sent"][-1][1] == f"{BASE}/"

    def test_does_nothing_without_subscribers(self, monkeypatch):
        monkeypatch.setattr(web_push_service, "list_subscriptions", lambda: [])
        monkeypatch.setattr(home_status_service, "collect_status_cards", lambda: pytest.fail("集めない"))
        assert monitor.run() == 0


class TestInstall:
    def test_app_page_and_assets(self, isolated_db, api_client):
        page = api_client.get(f"{BASE}/app")
        assert page.status_code == 200
        assert "app.webmanifest" in page.text and "push.js" in page.text
        assert api_client.get(f"{BASE}/static/push.js").status_code == 200
        assert api_client.get(f"{BASE}/badge.png").headers["content-type"] == "image/png"

    def test_manifest_has_maskable_icons_and_shortcuts(self, api_client):
        manifest = api_client.get(f"{BASE}/app.webmanifest").json()
        assert {i["purpose"] for i in manifest["icons"]} == {"any", "maskable"}
        assert [s["url"] for s in manifest["shortcuts"]] == [f"{BASE}/watch/live", f"{BASE}/watch", f"{BASE}/sys"]
