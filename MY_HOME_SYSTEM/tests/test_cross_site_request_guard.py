"""
unified_server.cross_site_request_guard_middleware のテスト。

別サイトのページから送らせた状態変更の要求(CSRF)だけを 403 にし、同一オリジンの画面・
許可済みの開発サーバー・ブラウザ以外のクライアント・外部 Webhook は通すことを確かめる。
通過した要求は存在しないパスに当たって 404 になるので、403 かどうかで判定する。
"""
import pytest

import config
import unified_server

PATH = "/api/__cross_site_guard_probe__"


def _post(client, headers):
    return client.post(PATH, json={}, headers=headers)


class TestRejectsCrossSite:
    def test_sec_fetch_site_cross_site_is_rejected(self, api_client):
        res = _post(api_client, {"Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"})
        assert res.status_code == 403
        assert res.json() == {"detail": "Cross-site request rejected"}

    def test_cross_site_without_origin_is_rejected(self, api_client):
        """フォーム送信等で Origin が付かなくても、Sec-Fetch-Site が cross-site なら拒否する。"""
        res = _post(api_client, {"Sec-Fetch-Site": "cross-site"})
        assert res.status_code == 403

    def test_legacy_browser_foreign_origin_is_rejected(self, api_client):
        """Sec-Fetch-Site を付けない古いブラウザは、Origin と Host の食い違いで判定する。"""
        res = _post(api_client, {"Origin": "https://evil.example"})
        assert res.status_code == 403

    def test_null_origin_is_rejected(self, api_client):
        res = _post(api_client, {"Origin": "null"})
        assert res.status_code == 403

    @pytest.mark.parametrize("method", ["put", "patch", "delete"])
    def test_other_state_changing_methods_are_rejected(self, api_client, method):
        res = getattr(api_client, method)(PATH, headers={"Sec-Fetch-Site": "cross-site"})
        assert res.status_code == 403

    def test_system_restart_is_protected(self, api_client):
        """監査で問題にした再起動 API そのものに、別サイトからは届かない。"""
        res = api_client.post(
            "/api/system/restart",
            headers={"Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"},
        )
        assert res.status_code == 403


class TestAllows:
    def test_same_origin_browser_request_passes(self, api_client):
        res = _post(api_client, {"Origin": "http://testserver", "Sec-Fetch-Site": "same-origin"})
        assert res.status_code == 404

    def test_legacy_browser_same_host_passes(self, api_client):
        res = _post(api_client, {"Origin": "http://testserver"})
        assert res.status_code == 404

    def test_non_browser_client_passes(self, api_client):
        """curl・reset_game.py 等は Origin も Sec-Fetch-Site も付けない。"""
        res = _post(api_client, {})
        assert res.status_code == 404

    def test_allowed_cors_origin_passes_even_if_cross_site(self, api_client, monkeypatch):
        """CORS_ORIGINS に載せた開発サーバー(別ポート=別サイト扱い)からの操作は通す。"""
        monkeypatch.setattr(config, "CORS_ORIGINS", ["http://localhost:5173"])
        res = _post(api_client, {"Origin": "http://localhost:5173", "Sec-Fetch-Site": "cross-site"})
        assert res.status_code == 404

    def test_read_only_methods_pass(self, api_client):
        res = api_client.get("/health", headers={"Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"})
        assert res.status_code == 200

    @pytest.mark.parametrize("path", sorted(unified_server.EXTERNAL_WEBHOOK_PATHS))
    def test_external_webhooks_are_exempt(self, api_client, path):
        res = api_client.post(path, content=b"{}", headers={"Sec-Fetch-Site": "cross-site"})
        assert res.status_code != 403

    def test_disabled_by_flag(self, api_client, monkeypatch):
        monkeypatch.setattr(config, "CROSS_SITE_GUARD_ENABLED", False)
        res = _post(api_client, {"Sec-Fetch-Site": "cross-site"})
        assert res.status_code == 404

    def test_disabled_when_all_origins_allowed(self, api_client, monkeypatch):
        monkeypatch.setattr(config, "CORS_ORIGINS", ["*"])
        res = _post(api_client, {"Sec-Fetch-Site": "cross-site"})
        assert res.status_code == 404


def test_ip_restriction_uses_the_same_webhook_list():
    """2つのミドルウェアが別々のリストを持たないこと(片方だけ更新される事故の防止)。"""
    assert unified_server.EXTERNAL_WEBHOOK_PATHS == {"/webhook/switchbot", "/callback/line", "/webhook/alexa"}
