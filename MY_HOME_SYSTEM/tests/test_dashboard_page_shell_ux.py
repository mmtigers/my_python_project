# MY_HOME_SYSTEM/tests/test_dashboard_page_shell_ux.py
"""ダッシュボードの画面の共通の仕組み(取り直し・エラーの案内画面・ログのダウンロード・戻るリンク)の回帰テスト。

- #1224: ホーム以外のページは開いたままだと古い内容のまま更新されなかった。
- #1225: エラーで英語のJSONだけの画面になり、戻る手段が無かった。
- #1236: アップデートの「← システムへ戻る」が、開いた元の「🛠️ 管理者向け」ではなく一覧へ戻っていた。
- #1237: ログを1つも選ばずにダウンロードを押せ、上限を超える選択も押した後でしか分からなかった。
"""
import os
import sys

import pytest
from starlette.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from services import dashboard_page_service, home_status_service
from services import log_download_service as lds

BASE = config.DASHBOARD_BASE_PATH
HTML_ACCEPT = {"accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}
STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "dashboard")


def _read_static(name: str) -> str:
    with open(os.path.join(STATIC_DIR, name), encoding="utf-8") as f:
        return f.read()


@pytest.fixture
def log_dir(tmp_path, monkeypatch):
    d = tmp_path / "logs"
    d.mkdir()
    monkeypatch.setattr(config, "LOG_DIR", str(d), raising=False)
    monkeypatch.setattr(lds, "_ddd_log_dir", lambda: str(tmp_path / "no_ddd"))
    return d


@pytest.fixture
def quiet_links(monkeypatch):
    """外部アプリの稼働チェックで実際の通信をしない。"""
    monkeypatch.setattr(home_status_service, "check_quest_app_health", lambda: True)
    monkeypatch.setattr(home_status_service, "check_asa_note_health", lambda url: True)
    home_status_service.clear_status_cache()
    yield
    home_status_service.clear_status_cache()


# === #1224: 画面に戻ったときの取り直し ===

class TestAutoReloadOnReturn:
    @pytest.mark.parametrize("path", [
        "/watch", "/watch/takasago", "/watch/security", "/life", "/sys", "/sys/server", "/sys/admin", "/power",
    ])
    def test_card_pages_ask_app_js_to_reload(self, api_client, quiet_links, path):
        res = api_client.get(f"{BASE}{path}")
        assert res.status_code == 200
        assert f'<body data-auto-reload-sec="{home_status_service.MOBILE_PAGE_REFRESH_SEC}">' in res.text

    @pytest.mark.parametrize("path", ["/", "/watch/live"])
    def test_home_and_camera_are_left_alone(self, api_client, quiet_links, path):
        """ホームはカードだけを差し替える自前の自動更新があり、カメラは再生中の映像を止め直さない。"""
        res = api_client.get(f"{BASE}{path}")
        assert res.status_code == 200
        assert "data-auto-reload-sec" not in res.text

    def test_app_js_reloads_on_return_and_shows_the_same_stale_text_as_home(self):
        js = _read_static("app.js")
        css = _read_static("dashboard.css")
        assert "visibilitychange" in js and "data-auto-reload-sec" in js and "location.reload()" in js
        stale_text = "更新できていません(表示は最後に取得できた内容です)"
        assert stale_text in js and stale_text in css

    def test_no_fetched_time_is_added(self, api_client, quiet_links):
        """取得時刻を常に出すことはしない(ホームで要望により外した経緯)。"""
        res = api_client.get(f"{BASE}/watch")
        assert "取得時刻" not in res.text and "最終取得" not in res.text


# === #1225: エラーの案内画面 ===

class TestDashboardErrorPage:
    def test_log_download_without_selection_is_a_japanese_page_with_a_way_back(self, api_client, log_dir):
        res = api_client.get(f"{BASE}/sys/logs", headers=HTML_ACCEPT)
        assert res.status_code == 400
        assert res.headers["content-type"].startswith("text/html")
        assert "ダウンロードするログを選んでください" in res.text
        assert f'href="{BASE}/sys/admin#log-download"' in res.text and "管理者向けへ戻る" in res.text
        assert 'class="bottom-nav"' in res.text
        assert '"detail"' not in res.text

    def test_log_download_over_the_limit_explains_why(self, api_client, log_dir, monkeypatch):
        monkeypatch.setattr(config, "LOG_DOWNLOAD_MAX_MB", 1)
        monkeypatch.setattr(config, "LOG_DOWNLOAD_MAX_TOTAL_MB", 1)
        (log_dir / "a.log").write_bytes(b"x" * 700_000)
        (log_dir / "b.log").write_bytes(b"x" * 700_000)
        res = api_client.get(f"{BASE}/sys/logs?group=a.log&group=b.log", headers=HTML_ACCEPT)
        assert res.status_code == 413
        assert "上限" in res.text and "選択を減らしてください" in res.text

    def test_fetch_without_html_accept_keeps_json(self, api_client, log_dir):
        res = api_client.get(f"{BASE}/sys/logs")
        assert res.status_code == 400
        assert res.json() == {"detail": "ダウンロードするログを選んでください"}

    def test_unknown_dashboard_page_is_a_japanese_page(self, api_client):
        res = api_client.get(f"{BASE}/no-such-page/x", headers=HTML_ACCEPT)
        assert res.status_code == 404
        assert "ページが見つかりませんでした" in res.text and 'class="bottom-nav"' in res.text
        assert "Not Found" not in res.text

    def test_render_failure_is_a_japanese_page_without_exception_details(self, isolated_db, monkeypatch, quiet_links):
        import unified_server

        def boom(*args, **kwargs):
            raise RuntimeError("SecretInternalBoom")

        monkeypatch.setattr(dashboard_page_service, "render_life_page", boom)
        client = TestClient(unified_server.app, raise_server_exceptions=False)
        res = client.get(f"{BASE}/life", headers=HTML_ACCEPT)
        assert res.status_code == 500
        assert res.headers["content-type"].startswith("text/html")
        assert "表示できませんでした" in res.text and "もう一度読み込む" in res.text
        for leaked in ("SecretInternalBoom", "RuntimeError", "Traceback", "Internal Server Error"):
            assert leaked not in res.text

    def test_api_responses_stay_json(self, isolated_db):
        import unified_server

        client = TestClient(unified_server.app, raise_server_exceptions=False)
        res = client.get("/api/system/no-such-endpoint", headers=HTML_ACCEPT)
        assert res.status_code == 404
        assert res.headers["content-type"].startswith("application/json")

    def test_static_and_snapshot_errors_stay_json(self, api_client):
        for path in (f"{BASE}/static/nope.js", f"{BASE}/snapshot/nope.jpg"):
            res = api_client.get(path, headers=HTML_ACCEPT)
            assert res.status_code == 404
            assert res.headers["content-type"].startswith("application/json"), path


# === #1237: ログのダウンロードの選択 ===

class TestLogDownloadSelection:
    def test_box_shows_the_limit_and_carries_sizes(self, api_client, log_dir, monkeypatch):
        monkeypatch.setattr(config, "LOG_DOWNLOAD_MAX_TOTAL_MB", 5)
        (log_dir / "home_system.log").write_bytes(b"x" * 2048)
        res = api_client.get(f"{BASE}/sys/admin")
        assert "合計 5MB まで" in res.text
        assert f'data-max-bytes="{5 * 1024 * 1024}"' in res.text
        assert 'value="home_system.log" data-bytes="2048"' in res.text
        assert 'id="logDownloadTotal"' in res.text and 'id="logDownloadBtn"' in res.text

    def test_sizes_match_the_server_judgement(self, log_dir):
        (log_dir / "a.log").write_bytes(b"x" * 1000)
        (log_dir / "a.log.1").write_bytes(b"x" * 500)
        group = lds.list_log_groups()[0]
        html = dashboard_page_service._render_log_download_box([group], sys_path=f"{BASE}/sys")
        assert f'data-bytes="{lds.estimated_download_bytes([group])}"' in html

    def test_button_is_disabled_by_script_not_by_markup(self, log_dir):
        """JSが無くても押せる(サーバー側のエラーは日本語の案内画面になる)。無効化はスクリプトが行う。"""
        (log_dir / "a.log").write_text("x", encoding="utf-8")
        html = dashboard_page_service._render_log_download_box(lds.list_log_groups(), sys_path=f"{BASE}/sys")
        assert "disabled" not in html
        js = _read_static("maintenance.js")
        assert "logDownloadUpdate" in js and "btn.disabled = true" in js
        assert "ダウンロードするログを選んでください" in js and "上限" in js


# === #1236: アップデートの戻り先 ===

def test_updates_page_goes_back_to_the_admin_page():
    html = dashboard_page_service.render_updates_page([], {}, dashboard_path=f"{BASE}/")
    assert f'class="back-link" href="{BASE}/sys/admin"' in html and "← 管理者向けへ戻る" in html


# === 実画面相当の確認(jsdom)で見つかった細部 ===

def test_small_log_totals_are_not_shown_as_zero():
    """1KBのログを選んで「合計 0.0MB」と出ると、何も選んでいないように読める。"""
    js = _read_static("maintenance.js")
    assert "0.1MB未満" in js and "bytes < 104858" in js


def test_app_health_log_names_the_checked_url(monkeypatch, caplog):
    """あさノート・よるノートの両方で同じ関数を使うので、ログにどちらを確かめたかを出す。"""
    import logging

    import requests

    def boom(*args, **kwargs):
        raise requests.exceptions.ConnectionError("down")

    monkeypatch.setattr(home_status_service.requests, "get", boom)
    with caplog.at_level(logging.WARNING):
        result = home_status_service.check_asa_note_health("https://yoru.example.invalid/")
    assert result == home_status_service.LINK_UNREACHABLE
    assert "https://yoru.example.invalid/" in caplog.text
    assert "あさノートの稼働チェック" not in caplog.text
