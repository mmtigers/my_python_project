# MY_HOME_SYSTEM/tests/test_dashboard_ux_improvements.py
"""ダッシュボードのUX改善(ホームのサマリー・カメラの録画状態/タップ再生・ライブ配信の自動停止・
定期チェック結果の表示・ログの日本語化 ほか)の回帰テスト。

いずれも「以前はこう見えていて困った」を固定するためのテスト。各テストのdocstringに、
直す前の挙動を書いてある。
"""
import os
import re
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest
import pytz
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from core import state_file
from routers import camera_router, dashboard_router
from services import (
    camera_service,
    dashboard_page_service,
    home_status_service,
    recording_status_service,
)
from services.home_status_service import StatusCard

JST = pytz.timezone("Asia/Tokyo")
NOW = JST.localize(datetime(2026, 11, 12, 20, 0, 0))
CAMERAS = [
    {"id": "cam_entrance", "name": "玄関カメラ", "enabled": True},
    {"id": "cam_garden", "name": "庭カメラ", "enabled": True},
    {"id": "cam_off", "name": "物置カメラ", "enabled": False},
]


@pytest.fixture(autouse=True)
def _clear_cache():
    home_status_service.clear_status_cache()
    yield
    home_status_service.clear_status_cache()


# === ホーム最上部の「いまの状態」 ===

class TestHomeSummary:
    def _card(self, title, value, theme, **kw):
        return StatusCard(title, value, theme, tab="watch", **kw)

    def test_all_normal_when_no_card_is_red(self):
        """以前はホームに結論が無く、10枚のカードを全部読まないと「大丈夫か」が分からなかった。"""
        cards = [self._card("高砂 (実家)", "元気(1時間以内)", "theme-green"),
                 self._card("伊丹 (自宅)", "静か(2時間前)", "theme-yellow")]
        alerts = home_status_service.build_home_alerts(cards, dashboard_path="/dashboard/")
        assert alerts == []
        assert "すべて正常です" in home_status_service.render_home_alerts_html(alerts)

    def test_red_cards_are_listed_with_links_and_without_emoji(self):
        cards = [self._card("高砂 (実家)", "5時間 動きなし", "theme-red", anchor="#takasago-log"),
                 self._card("カメラ", "庭カメラ 録画停止", "theme-red", anchor="#camera-section")]
        alerts = home_status_service.build_home_alerts(cards, dashboard_path="/dashboard/")
        assert [a.text for a in alerts] == ["高砂 (実家): 5時間 動きなし", "カメラ: 庭カメラ 録画停止"]
        html = home_status_service.render_home_alerts_html(alerts)
        assert "2件、確認が必要です" in html
        assert 'href="/dashboard/watch#takasago-log"' in html and 'href="/dashboard/watch#camera-section"' in html

    def test_yellow_and_gray_do_not_raise_the_summary(self):
        """留守のたびに付く「静か」(黄)まで数えると、サマリーが毎回埋まって意味を失う。"""
        cards = [self._card("a", "静か", "theme-yellow"), self._card("b", "データなし", "theme-gray")]
        assert home_status_service.build_home_alerts(cards, dashboard_path="/dashboard/") == []

    def test_health_anomalies_about_the_house_are_included_but_admin_ones_are_not(self):
        health = {"stale": False, "anomalies": [
            {"key": "recording", "label": "カメラの録画", "text": "x"},
            {"key": "repo_behind", "label": "更新の取り込み遅れ", "text": "y"},
        ], "history": []}
        alerts = home_status_service.build_home_alerts([], dashboard_path="/dashboard/", health=health)
        assert [a.text for a in alerts] == ["定期チェック: カメラの録画"]
        assert alerts[0].href == "/dashboard/sys/health"

    def test_only_admin_anomalies_keep_the_home_normal(self):
        health = {"stale": False, "anomalies": [{"key": "deploy_config", "label": "実機の設定の差分", "text": "y"}],
                  "history": []}
        assert home_status_service.build_home_alerts([], dashboard_path="/dashboard/", health=health) == []

    def test_text_is_escaped(self):
        alerts = [home_status_service.HomeAlert("<script>x</script>", "/a?b=1&c=2")]
        html = home_status_service.render_home_alerts_html(alerts)
        assert "<script>" not in html and "&amp;c=2" in html


# === カードの値 ===

class TestCardValues:
    def test_cost_fetch_failure_is_not_shown_as_zero_yen(self):
        """以前は取得失敗を 0 に丸めており、「0 円」と本当の0円を区別できなかった。"""
        assert home_status_service.get_cost_status(None) == ("取得できません", "theme-gray")
        assert home_status_service.get_cost_status(0) == ("0円", "theme-blue")
        assert home_status_service.get_cost_status(12345) == ("12,345円", "theme-blue")
        assert home_status_service.describe_cost(None, 1000) is None

    def test_materials_keep_none_when_cost_loader_fails(self):
        with patch.object(home_status_service.analysis_service, "calculate_monthly_cost_cumulative",
                          side_effect=RuntimeError("db")), \
             patch.object(home_status_service.analysis_service, "load_sensor_data", return_value=pd.DataFrame()):
            materials = home_status_service.get_cached_materials()
        assert materials.monthly_cost is None

    def test_server_card_speaks_plainly_and_puts_numbers_in_the_sub(self):
        """以前の値は「RAM: 3%」で、家族には正常かどうかが伝わらなかった。"""
        assert home_status_service.get_server_status({"percent": 42}) == ("正常", "theme-green")
        assert home_status_service.get_server_status({"percent": 91}) == ("メモリ不足", "theme-red")
        assert home_status_service.describe_server({"percent": 55}, {"percent": 42}) == "メモリ 42%・ディスク 55%"
        assert home_status_service.describe_server(None, None) is None

    def test_titles_and_values_have_no_emoji(self):
        cards = home_status_service.build_status_cards(NOW, pd.DataFrame(), None, {"percent": 10}, 100)
        for card in cards:
            # 絵文字は端末ごとに絵柄と色が変わるため、見出しにも値にも使わない(状態は印で示す)
            assert not re.search("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF]", card.title + card.value), card


class TestCameraCardWithRecording:
    def _states(self, *states):
        return [{"id": f"c{i}", "name": name, "state": state, "latest": latest}
                for i, (name, state, latest) in enumerate(states)]

    def test_all_recording_is_green(self):
        """以前のカードは最後の動体検知だけで、カメラが止まっていても「24時間 検知なし」(灰色)にしかならなかった。"""
        rec = self._states(("玄関カメラ", "ok", NOW), ("庭カメラ", "ok", NOW), ("駐車場カメラ", "ok", NOW))
        assert home_status_service.get_camera_status(pd.DataFrame(), NOW, rec) == ("3台とも録画中", "theme-green")

    def test_single_camera_wording(self):
        rec = self._states(("玄関カメラ", "ok", NOW))
        assert home_status_service.get_camera_status(pd.DataFrame(), NOW, rec) == ("録画中", "theme-green")

    def test_one_stopped_camera_is_red_and_named(self):
        latest = NOW - timedelta(minutes=45)
        rec = self._states(("玄関カメラ", "ok", NOW), ("庭カメラ", "stalled", latest))
        assert home_status_service.get_camera_status(pd.DataFrame(), NOW, rec) == ("庭カメラ 録画停止", "theme-red")
        assert home_status_service.describe_camera(pd.DataFrame(), NOW, rec) == "最新の録画 19:15"

    def test_several_stopped_cameras_are_counted(self):
        rec = self._states(("玄関カメラ", "missing", None), ("庭カメラ", "stalled", NOW - timedelta(hours=2)))
        assert home_status_service.get_camera_status(pd.DataFrame(), NOW, rec) == ("2台 録画停止", "theme-red")
        assert home_status_service.describe_camera(pd.DataFrame(), NOW, rec) == "今日・昨日の録画がありません"

    def test_unknown_recording_falls_back_to_last_motion_in_info_color(self):
        """NAS未マウント等で録画の状態が分からないときは、従来どおり最後の動体検知(警告色にしない)。"""
        assert home_status_service.get_camera_status(pd.DataFrame(), NOW, None) == ("データなし", "theme-gray")


# === 録画の状態(recording_status_service) ===

class TestRecordingStatusService:
    def _touch(self, base: Path, folder: str, stamp: datetime):
        d = base / folder
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{stamp.strftime('%Y%m%d_%H%M%S')}.mp4").write_bytes(b"")

    def _setup(self, monkeypatch, tmp_path, mounted=True):
        monkeypatch.setattr(config, "CAMERAS", [dict(c) for c in CAMERAS], raising=False)
        monkeypatch.setattr(config, "NVR_RECORD_DIR", str(tmp_path), raising=False)
        monkeypatch.setattr(recording_status_service.os.path, "ismount", lambda p: mounted)

    def test_states_per_enabled_camera(self, monkeypatch, tmp_path):
        self._setup(monkeypatch, tmp_path)
        self._touch(tmp_path, "玄関カメラ", NOW - timedelta(minutes=5))
        self._touch(tmp_path, "庭カメラ", NOW - timedelta(minutes=50))
        states = recording_status_service.camera_recording_states(NOW)
        assert [(s["name"], s["state"]) for s in states] == [("玄関カメラ", "ok"), ("庭カメラ", "stalled")]
        assert states[0]["latest"].strftime("%H:%M") == "19:55"

    def test_no_files_is_missing(self, monkeypatch, tmp_path):
        self._setup(monkeypatch, tmp_path)
        states = recording_status_service.camera_recording_states(NOW)
        assert {s["state"] for s in states} == {"missing"} and all(s["latest"] is None for s in states)

    def test_yesterday_file_is_found_right_after_midnight(self, monkeypatch, tmp_path):
        self._setup(monkeypatch, tmp_path)
        just_after_midnight = JST.localize(datetime(2026, 11, 13, 0, 3, 0))
        self._touch(tmp_path, "玄関カメラ", just_after_midnight - timedelta(minutes=8))
        states = recording_status_service.camera_recording_states(just_after_midnight)
        assert states[0]["state"] == "ok"

    def test_unmounted_nas_is_unknown_not_stopped(self, monkeypatch, tmp_path):
        """NASが外れているだけなのに「全カメラ録画停止」と出すと、原因を取り違える。"""
        self._setup(monkeypatch, tmp_path, mounted=False)
        assert recording_status_service.camera_recording_states(NOW) is None

    def test_nas_folder_setting_is_respected(self, monkeypatch, tmp_path):
        self._setup(monkeypatch, tmp_path)
        config.CAMERAS[0]["nas_folder"] = "entrance"
        self._touch(tmp_path, "entrance", NOW - timedelta(minutes=1))
        assert recording_status_service.camera_recording_states(NOW)[0]["state"] == "ok"

    def test_health_watch_uses_the_same_reader(self):
        import monitors.health_watch as health_watch
        with patch.object(recording_status_service, "recording_times", return_value=["sentinel"]) as spy:
            assert health_watch._recording_times("/x", NOW) == ["sentinel"]
        spy.assert_called_once_with("/x", NOW)
        assert health_watch.RECORDING_STALE_SEC == recording_status_service.RECORDING_STALE_SEC


class TestNasReadsDoNotBlockThePage:
    def test_slow_loader_times_out_as_unknown(self):
        """NAS(CIFS)が固まると一覧の取得が返ってこない。そのまま待つとホームごと開けなくなる。"""
        started = time.monotonic()
        value = home_status_service.cached_with_timeout("slow-test", lambda: time.sleep(1.0) or "late", timeout=0.05)
        assert value is None and time.monotonic() - started < 0.8

    def test_fast_loader_is_cached(self):
        calls = []
        loader = lambda: calls.append(1) or "v"  # noqa: E731
        assert home_status_service.cached_with_timeout("fast-test", loader) == "v"
        assert home_status_service.cached_with_timeout("fast-test", loader) == "v"
        assert len(calls) == 1

    def test_hung_read_is_not_waited_for_again(self):
        """以前は時間切れをキャッシュしなかったため、NASが固まっている間はホームを開くたびに
        毎回 `timeout` 秒ずつ待たされていた。2回目以降は最初の読み取りの続きを待つだけにする。"""
        calls = []
        loader = lambda: calls.append(1) or time.sleep(1.0) or "late"  # noqa: E731
        assert home_status_service.cached_with_timeout("hung-test", loader, timeout=0.2) is None
        started = time.monotonic()
        assert home_status_service.cached_with_timeout("hung-test", loader, timeout=0.2) is None
        assert time.monotonic() - started < 0.1
        assert len(calls) == 1


class TestRenderWithinBudget:
    """ホームの組み立て(`render_within_budget`)。以前は材料を1つずつ順番に取っていたため、
    キャッシュが切れていると外部サイト・NASの待ちが足し算になり、ホーム画面のアイコンから
    開いたときの起動画面が10秒以上続くことがあった。"""

    def test_loaders_run_concurrently(self):
        def build():
            return [home_status_service._cached(f"par-{i}", lambda i=i: time.sleep(0.3) or i) for i in range(3)]

        started = time.monotonic()
        values, pending = home_status_service.render_within_budget(build, budget_sec=1.0)
        assert values == [0, 1, 2] and pending is False
        assert time.monotonic() - started < 0.8  # 順番なら0.9秒以上

    def test_slow_optional_material_does_not_hold_the_page(self):
        def build():
            return (
                home_status_service._cached("db", lambda: "fresh"),
                home_status_service._cached("external", lambda: time.sleep(1.0) or True, optional=True),
                home_status_service.cached_with_timeout("nas", lambda: time.sleep(1.0) or ["x"]),
            )

        started = time.monotonic()
        values, pending = home_status_service.render_within_budget(build, budget_sec=0.2)
        assert time.monotonic() - started < 0.6
        assert values == ("fresh", None, None) and pending is True

    def test_db_material_is_always_waited_for(self):
        """DB由来の材料は古い値・空のまま出さない(家の状態を誤って見せない)。"""
        values, _ = home_status_service.render_within_budget(
            lambda: home_status_service._cached("db-slow", lambda: time.sleep(0.4) or "fresh"), budget_sec=0.05
        )
        assert values == "fresh"

    def test_recent_value_is_used_while_refreshing(self, monkeypatch):
        home_status_service._cache["ext"] = (time.monotonic() - 120, "old")
        values, pending = home_status_service.render_within_budget(
            lambda: home_status_service._cached("ext", lambda: time.sleep(1.0) or "new", optional=True),
            budget_sec=0.1,
        )
        assert values == "old" and pending is True

    def test_too_old_value_is_not_used(self):
        home_status_service._cache["ext-old"] = (
            time.monotonic() - home_status_service.STALE_SERVE_MAX_SEC - 1, "very old"
        )
        values, _ = home_status_service.render_within_budget(
            lambda: home_status_service._cached("ext-old", lambda: time.sleep(1.0) or "new", optional=True),
            budget_sec=0.1,
        )
        assert values is None

    def test_cleared_cache_is_not_refilled_by_an_old_refresh(self):
        home_status_service.render_within_budget(
            lambda: home_status_service._cached("late", lambda: time.sleep(0.3) or "v", optional=True), budget_sec=0.0
        )
        home_status_service.clear_status_cache()
        time.sleep(0.5)
        assert "late" not in home_status_service._cache


# === 定期チェック(health_watch)の結果 ===

class TestHealthResult:
    def _write(self, tmp_path, monkeypatch, data):
        monkeypatch.setattr(config, "LOG_DIR", str(tmp_path), raising=False)
        state_file.write_json_atomic(home_status_service.health_result_path(), data)

    def test_missing_file_is_none(self, tmp_path, monkeypatch):
        monkeypatch.setattr(config, "LOG_DIR", str(tmp_path), raising=False)
        assert home_status_service.read_health_result(NOW) is None

    def test_reads_anomalies_with_labels_and_history(self, tmp_path, monkeypatch):
        self._write(tmp_path, monkeypatch, {
            "checked_at": (NOW - timedelta(minutes=20)).isoformat(),
            "anomalies": [{"key": "recording", "text": "庭カメラ: 最新の録画が 19:00"}, {"key": "zzz", "text": "?"}],
            "history": [{"at": (NOW - timedelta(hours=3)).isoformat(), "keys": ["nas", "recording"]},
                        {"at": "broken", "keys": []}],
        })
        result = home_status_service.read_health_result(NOW)
        assert result["stale"] is False
        assert [a["label"] for a in result["anomalies"]] == ["カメラの録画", "zzz"]
        assert [h["labels"] for h in result["history"]] == [["NASの接続", "カメラの録画"]]

    def test_old_result_is_stale(self, tmp_path, monkeypatch):
        """チェックが動いていないのに「異常なし」と出すと、止まっていることに気づけない。"""
        self._write(tmp_path, monkeypatch, {"checked_at": (NOW - timedelta(hours=5)).isoformat(), "anomalies": []})
        assert home_status_service.read_health_result(NOW)["stale"] is True

    def test_broken_file_is_none(self, tmp_path, monkeypatch):
        self._write(tmp_path, monkeypatch, {"anomalies": []})
        assert home_status_service.read_health_result(NOW) is None

    def test_health_watch_writes_what_the_dashboard_reads(self, tmp_path, monkeypatch):
        import monitors.health_watch as health_watch
        assert health_watch.RESULT_STATE_FILENAME == home_status_service.HEALTH_RESULT_FILENAME
        monkeypatch.setattr(config, "LOG_DIR", str(tmp_path), raising=False)

        health_watch._write_result_state(["recording"], ["常時録画が止まっている可能性があります:\n" + "x" * 500])
        health_watch._write_result_state(["recording"], ["同じ異常が継続"])   # 同じ組は履歴を増やさない
        health_watch._write_result_state([], [])                              # 解消

        raw = state_file.read_json(home_status_service.health_result_path())
        assert [h["keys"] for h in raw["history"]] == [[], ["recording"]]
        result = home_status_service.read_health_result()
        assert result["stale"] is False and result["anomalies"] == []
        assert [h["labels"] for h in result["history"]] == [[], ["カメラの録画"]]

    def test_long_text_is_truncated(self, tmp_path, monkeypatch):
        import monitors.health_watch as health_watch
        monkeypatch.setattr(config, "LOG_DIR", str(tmp_path), raising=False)
        health_watch._write_result_state(["app_logs"], ["y" * 5000])
        raw = state_file.read_json(home_status_service.health_result_path())
        assert len(raw["anomalies"][0]["text"]) == health_watch.RESULT_TEXT_MAX_CHARS

    def test_write_failure_does_not_break_the_check(self, monkeypatch):
        import monitors.health_watch as health_watch
        monkeypatch.setattr(health_watch.state_file, "read_json", MagicMock(side_effect=OSError("disk")))
        health_watch._write_result_state(["nas"], ["x"])  # 例外を出さない

    def test_sys_page_box(self):
        render = dashboard_page_service._render_health_check_box
        assert "まだ記録がありません" in render(None)
        ok = {"checked_at": NOW, "stale": False, "anomalies": [], "history": []}
        assert "異常は見つかっていません" in render(ok)
        bad = {"checked_at": NOW, "stale": False, "history": [{"at": NOW, "labels": []}],
               "anomalies": [{"key": "nas", "label": "NASの接続", "text": "<b>NAS</b>"}]}
        html = render(bad)
        assert "1件の異常を検知しています" in html and "&lt;b&gt;NAS&lt;/b&gt;" in html and "異常なしに戻りました" in html
        assert "定期チェックが止まっています" in render({**ok, "stale": True})

    def test_sys_summary_counts_health_anomalies(self):
        health = {"checked_at": NOW, "stale": False, "history": [],
                  "anomalies": [{"key": "nas", "label": "x", "text": "y"}, {"key": "disk", "label": "x", "text": "y"}]}
        rows = dashboard_page_service.build_freshness_rows(pd.DataFrame(), None, {"percent": 10}, NOW)
        sys_cards = dashboard_page_service.build_sys_cards([], rows, health=health, link_health=None)
        html = dashboard_page_service.render_sys_page(sys_cards, rows, dashboard_path="/dashboard/", health=health)
        # #1223: 件数は赤のカードの枚数(「データの更新」(電気・NASがデータなし)と「定期チェック」の2枚)。
        # 以前は鮮度の行と異常の件数を足した数(4件)で、並ぶ赤のカードの数と一致しなかった。
        assert "2件、確認が必要です" in html
        assert "2件の異常" in html  # 定期チェックのカード
        assert 'href="/dashboard/sys/health"' in html and 'href="/dashboard/sys/data"' in html


# === 見守りログの言葉 ===

class TestStateLabels:
    @pytest.mark.parametrize("raw,expected", [
        ("open", "開いた"), ("close", "閉じた"), ("OPEN", "開いた"), ("timeOutNotClose", "開けっぱなし"),
        ("detected", "動きを検知"), ("ON", "動きを検知"), ("not_detected", "検知なし"),
        ("開 → 閉（12秒）", "開 → 閉（12秒）"), ("something_new", "something_new"), (None, ""), (float("nan"), ""),
    ])
    def test_label(self, raw, expected):
        assert dashboard_page_service.state_label(raw) == expected

    def test_table_shows_japanese_states(self):
        """以前は `open`/`close`/`detected` がそのまま出て、まとめ行の「開 → 閉」だけ日本語だった。"""
        df = pd.DataFrame({
            "timestamp": [pd.Timestamp("2026-11-12 19:00")] * 2,
            "friendly_name": ["冷蔵庫", "リビング"],
            "contact_state": ["open", None],
            "movement_state": [None, "detected"],
        })
        html = dashboard_page_service._render_simple_table(
            df, {"timestamp": "時刻", "friendly_name": "センサー", "movement_state": "動体", "contact_state": "開閉"})
        assert "開いた" in html and "動きを検知" in html
        assert ">open<" not in html and ">detected<" not in html


# === カメラ: タップしたカメラだけ再生 ===

class TestCameraTiles:
    def _html(self, **kw):
        return dashboard_page_service._render_camera_selector(CAMERAS[:2], **kw)

    def test_live_does_not_start_until_tapped(self):
        """以前は `autoplay` 付きで、ページを開いた時点で全台のライブ(ffmpeg×台数)が始まっていた。"""
        html = self._html()
        assert "autoplay" not in html
        assert html.count('class="camera-overlay camera-play"') == 2 and "ライブを見る" in html
        assert html.count('data-state="idle"') == 2

    def test_has_an_error_state_with_retry(self):
        """以前は接続できないと黒い枠で読み込み中が回り続けるだけだった。"""
        html = self._html()
        assert "接続できません" in html and html.count('class="camera-retry"') == 2
        script = (Path(dashboard_page_service._STATIC_DIR) / "camera.js").read_text(encoding="utf-8")
        assert "START_TIMEOUT_MS" in script and "data.fatal" in script and "visibilitychange" in script

    def test_poster_and_recording_badge(self):
        html = self._html(
            posters={"cam_entrance": "玄関カメラ_motion_20261112_200100.jpg"}, snapshot_url_prefix="/dashboard/snapshot",
            recording=[{"id": "cam_entrance", "name": "玄関カメラ", "state": "ok"},
                       {"id": "cam_garden", "name": "庭カメラ", "state": "stalled"}],
        )
        assert 'poster="/dashboard/snapshot/%E7%8E%84%E9%96%A2' in html
        assert "● 録画中" in html and "録画停止" in html

    def test_no_cameras(self):
        assert "カメラが登録されていません" in dashboard_page_service._render_camera_selector([])

    def test_watch_all_button_is_offered_only_with_several_cameras(self):
        """ふだんは1台ずつ。全台を同時に見たいときだけ「全部まとめて見る」で始められる。"""
        html = self._html()
        assert html.count('id="cameraAllBtn"') == 1 and "全部まとめて見る" in html
        assert html.index('id="cameraAllBtn"') < html.index('class="camera-grid"')
        assert "autoplay" not in html  # ボタンを押すまでは全台とも始めない
        single = dashboard_page_service._render_camera_selector(CAMERAS[:1])
        assert "cameraAllBtn" not in single

    def test_script_keeps_one_at_a_time_unless_watch_all_is_on(self):
        script = (Path(dashboard_page_service._STATIC_DIR) / "camera.js").read_text(encoding="utf-8")
        assert "if (!allMode)" in script, "1台ずつのときに、ほかのカメラを止める処理が無い"
        assert "function startAll()" in script and "function stopAll()" in script
        # 画面を離れたら全台止める(サーバー側は視聴が途絶えるとカメラへの接続を閉じる)
        assert "if (document.hidden) { stopAll(); }" in script
        # 全台が接続に失敗する等で動いているカメラが無くなったら、全台同時再生を終わりにする
        # (ボタンが「すべて止める」のまま残り、1台ずつ始めても前のカメラが止まらないのを防ぐ)
        assert script.count("leaveAllModeIfNothingRuns();") == 3  # stop・fail・startAll の末尾


class TestSnapshots:
    NAMES = [
        "玄関カメラ_motion_20261112_200100.jpg",
        "庭カメラ_motion_20261112_090000.jpg",
        "玄関カメラ_motion_20261111_120000.jpg",
        "庭カメラ_motion_20261112_203000.jpg",
        "形式の違う名前.jpg",
    ]

    def _patch_dir(self, monkeypatch, tmp_path):
        snap = tmp_path / "snapshots"
        snap.mkdir()
        for name in self.NAMES:
            (snap / name).write_bytes(b"x")
        monkeypatch.setattr(config, "ASSETS_DIR", str(tmp_path), raising=False)
        monkeypatch.setattr(config, "CAMERAS", [dict(c) for c in CAMERAS], raising=False)

    def test_sorted_by_capture_time_not_by_camera_name(self, monkeypatch, tmp_path):
        """ファイル名はカメラ名で始まるので、名前順だと「最近の写真」が1台のカメラの写真だけになっていた。"""
        self._patch_dir(monkeypatch, tmp_path)
        names = dashboard_page_service._snapshot_names_newest_first()
        assert names[:4] == [
            "庭カメラ_motion_20261112_203000.jpg", "玄関カメラ_motion_20261112_200100.jpg",
            "庭カメラ_motion_20261112_090000.jpg", "玄関カメラ_motion_20261111_120000.jpg",
        ]
        assert names[-1] == "形式の違う名前.jpg"

    def test_latest_per_camera_and_home_stills(self, monkeypatch, tmp_path):
        self._patch_dir(monkeypatch, tmp_path)
        cams = dashboard_page_service._enabled_cameras()
        assert [c["id"] for c in cams] == ["cam_entrance", "cam_garden"]  # 無効なカメラは出さない
        assert dashboard_page_service.latest_snapshot_by_camera(cams) == {
            "cam_entrance": "玄関カメラ_motion_20261112_200100.jpg",
            "cam_garden": "庭カメラ_motion_20261112_203000.jpg",
        }
        home_status_service.clear_status_cache()
        html = dashboard_page_service.render_camera_stills(
            dashboard_path="/dashboard/", snapshot_url_prefix="/dashboard/snapshot")
        assert html.count('class="cam-still"') == 2
        assert 'href="/dashboard/watch/live?camera=cam_entrance"' in html
        assert "11/12 20:01" in html and "<video" not in html  # 見守りの一覧ではライブを流さない

    def test_camera_without_photo_still_links_to_live(self, monkeypatch, tmp_path):
        monkeypatch.setattr(config, "ASSETS_DIR", str(tmp_path), raising=False)
        monkeypatch.setattr(config, "CAMERAS", [dict(c) for c in CAMERAS], raising=False)
        html = dashboard_page_service.render_camera_stills(dashboard_path="/dashboard/", snapshot_url_prefix="/s")
        assert html.count("写真なし") == 2 and html.count('class="cam-still"') == 2

    def test_no_cameras_renders_nothing(self, monkeypatch):
        monkeypatch.setattr(config, "CAMERAS", [], raising=False)
        assert dashboard_page_service.render_camera_stills(dashboard_path="/dashboard/", snapshot_url_prefix="/s") == ""


# === ライブ配信の自動停止 ===

class _FakeProc:
    def __init__(self, alive=True):
        self.alive, self.terminated = alive, False

    def poll(self):
        return None if self.alive else 0

    def terminate(self):
        self.terminated, self.alive = True, False

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.alive = False


class TestLiveIdleStop:
    @pytest.fixture(autouse=True)
    def _clean(self):
        saved = (dict(camera_service._active_processes), dict(camera_service._live_started_at),
                 dict(camera_service._live_last_access))
        for d in (camera_service._active_processes, camera_service._live_started_at, camera_service._live_last_access):
            d.clear()
        yield
        for d, s in zip((camera_service._active_processes, camera_service._live_started_at,
                         camera_service._live_last_access), saved):
            d.clear()
            d.update(s)

    def _register(self, cam_id, *, last_access_ago, alive=True):
        proc = _FakeProc(alive)
        camera_service._active_processes[cam_id] = proc
        camera_service._live_started_at[cam_id] = time.time() - 600
        camera_service._live_last_access[cam_id] = time.time() - last_access_ago
        return proc

    def test_unwatched_stream_is_stopped_and_watched_one_is_kept(self):
        """以前は一度始めたライブ用ffmpegが、ページを閉じてもサーバー再起動まで動き続けていた。"""
        idle = self._register("idle", last_access_ago=camera_service.HLS_LIVE_IDLE_SECONDS + 5)
        watched = self._register("watched", last_access_ago=3)
        assert camera_service.stop_idle_live_streams() == 1
        assert idle.terminated and not watched.terminated
        assert list(camera_service._active_processes) == ["watched"]
        assert "idle" not in camera_service._live_last_access

    def test_touch_keeps_the_stream_alive(self):
        proc = self._register("cam", last_access_ago=camera_service.HLS_LIVE_IDLE_SECONDS + 5)
        camera_service.touch_live("cam")
        assert camera_service.stop_idle_live_streams() == 0 and not proc.terminated

    def test_dead_process_is_forgotten_without_counting(self):
        self._register("dead", last_access_ago=1, alive=False)
        assert camera_service.stop_idle_live_streams() == 0
        assert camera_service._active_processes == {}

    def test_segment_request_counts_as_watching(self, tmp_path, monkeypatch):
        cam = {"id": "cam1", "name": "玄関"}
        monkeypatch.setattr(camera_router, "_require_camera", lambda camera_id: cam)
        monkeypatch.setattr(camera_service, "HLS_LIVE_DIR", str(tmp_path))
        (tmp_path / "cam1").mkdir()
        (tmp_path / "cam1" / "seg1.ts").write_bytes(b"ts")
        app = FastAPI()
        app.include_router(camera_router.router, prefix="/api/cameras")
        before = time.time()
        with TestClient(app) as client:
            assert client.get("/api/cameras/live/cam1/seg1.ts").status_code == 200
        assert camera_service._live_last_access["cam1"] >= before

    def test_start_marks_watching_and_does_not_restart_a_running_stream(self, tmp_path, monkeypatch):
        monkeypatch.setattr(camera_service, "HLS_LIVE_DIR", str(tmp_path))
        proc = self._register("cam1", last_access_ago=999)
        (tmp_path / "cam1").mkdir()
        (tmp_path / "cam1" / "stream.m3u8").write_text("#EXTM3U")
        with patch.object(camera_service.subprocess, "Popen") as popen:
            camera_service.start_hls_stream({"id": "cam1", "name": "玄関"})
        popen.assert_not_called()
        assert time.time() - camera_service._live_last_access["cam1"] < 5 and not proc.terminated


# === ページの並び・導線 ===

def _stub_loaders():
    defaults = {
        "load_sensor_data": pd.DataFrame(), "load_generic_data": pd.DataFrame(), "load_nas_status": None,
        "load_nas_history": pd.DataFrame(), "get_memory_usage": {"percent": 42.0},
        "calculate_monthly_cost_cumulative": 1234, "calculate_last_month_cost_same_point": 1000,
        "get_disk_usage": {"percent": 55.0}, "calculate_daily_cost_series": [],
        "load_hourly_climate": pd.DataFrame(), "load_activity_events": pd.DataFrame(),
    }
    return [patch.object(home_status_service.analysis_service, k, return_value=v) for k, v in defaults.items()]


def _get(path, **kw):
    patches = _stub_loaders() + [
        patch.object(home_status_service, "collect_link_health", return_value={"quest": True, "asa_note": True}),
        patch.object(home_status_service, "read_health_result", return_value=kw.get("health")),
    ]
    for p in patches:
        p.start()
    try:
        app = FastAPI()
        app.include_router(dashboard_router.router)
        with TestClient(app) as client:
            return client.get(f"{config.DASHBOARD_BASE_PATH}/{path}", follow_redirects=False)
    finally:
        for p in patches:
            p.stop()


class TestHomeLayout:
    def test_order_is_summary_then_houses_then_cameras_then_services(self):
        """結論 → 家ごとの様子と室温 → 駐車場・カメラ → システム・サービス。以前は見守りと室温が別の並びで、
        1つの家の様子を知るのに2か所を見る必要があった。"""
        text = _get("").text
        order = [text.index(marker) for marker in (
            'class="home-summary"', "家の様子</h2>", ">高砂 (実家)<", ">伊丹 (自宅)<", ">WIC<", ">長岡京<",
            "駐車場・カメラ</h2>", "システム・サービス</h2>",
        )]
        assert order == sorted(order)
        for title in ("サーバー", "NAS", "ファミクエ", "あさノート"):
            assert title in text.split("システム・サービス", 1)[1], title
        assert "録画" not in text.split("システム・サービス", 1)[1]  # #1233

    def test_weather_time_and_refresh_note_are_gone(self):
        """要望で外したもの: 今日の天気・取得時刻と「60秒ごとに自動更新」の表示。自動更新そのものは続ける。"""
        text = _get("").text
        assert "今日の天気" not in text and "秒ごとに自動更新" not in text and "時点" not in text
        assert "setInterval(update" in text  # 自動更新のスクリプトは残る

    def test_photos_today_heatmap_cost_and_link_list_moved_out_of_home(self):
        text = _get("").text
        for marker in ("cam-stills", "今日の動き", "今月の電気代", "よく使うリンク", "<h2>メニュー</h2>", 'class="nav-card"'):
            assert marker not in text, marker

    def test_fragment_matches_the_page_section(self):
        """自動更新のたびに並びや内容が変わらないこと(ページ本体とフラグメントは同じ材料から作る)。"""
        page = _get("").text
        fragment = _get("status").text
        assert fragment.startswith('<div id="status" class="home-status"')
        section = page.split('<div id="status"', 1)[1]
        # 取得時刻(data-fetched-at)以外は同じ
        import re
        strip = lambda t: re.sub(r'data-fetched-at="[^"]*"', "", t)  # noqa: E731
        assert strip(section).startswith(strip(fragment.split('<div id="status"', 1)[1]))

    def test_app_tiles_open_in_a_new_tab_and_show_their_state(self):
        text = _get("").text
        tile = text.split("ファミクエ", 1)[0].rsplit("<a ", 1)[1]
        assert 'target="_blank" rel="noopener"' in tile and "theme-green" in tile
        assert "稼働中" in text.split("ファミクエ", 1)[1][:200]

    def test_health_anomaly_reaches_the_home_summary(self):
        health = {"checked_at": NOW, "stale": False, "history": [],
                  "anomalies": [{"key": "recording", "label": "カメラの録画", "text": "x"}]}
        text = _get("", health=health).text
        assert "1件、確認が必要です" in text and "定期チェック: カメラの録画" in text
        assert 'href="/dashboard/sys/health"' in text


class TestServiceTiles:
    def _tiles(self, link_health=None, yoru=None):
        cards = home_status_service.build_status_cards(NOW, pd.DataFrame(), None, {"percent": 10}, None)
        return home_status_service.build_service_cards(
            cards, link_health=link_health,
            quest_path="/quest/", asa_note_url="https://asa.example", yoru_note_url=yoru,
        )

    def test_order_and_destinations(self):
        tiles = self._tiles({"quest": True, "asa_note": False, "yoru_note": None}, yoru="https://yoru.example")
        # #1233: 「録画」タイルは見守りの「カメラ」カードと同じ内容だったのでやめた(5枚)。
        assert [t.title for t in tiles] == ["サーバー", "NAS", "ファミクエ", "あさノート", "よるノート"]
        assert all(t.group == "service" for t in tiles)
        hrefs = [home_status_service.card_detail_href(t, "/dashboard/") for t in tiles]
        assert hrefs[:2] == ["/dashboard/sys/server", "/dashboard/sys/nas"]
        assert hrefs[2:] == ["/quest/", "https://asa.example", "https://yoru.example"]
        assert [t.new_tab for t in tiles] == [False, False, True, True, True]
        assert [t.theme for t in tiles[2:]] == ["theme-green", "theme-red", "theme-gray"]

    def test_server_tile_uses_the_same_judgement_as_the_server_card(self):
        server = self._tiles()[0]
        assert (server.value, server.theme) == home_status_service.get_server_status({"percent": 10})

    def test_yoru_note_is_left_out_without_its_url(self):
        assert "よるノート" not in [t.title for t in self._tiles()]

    def test_no_recording_tile(self):
        """#1233: 録画が止まると「カメラ」カードと「録画」タイルの両方が赤になり、同じことを2回出していた。"""
        assert all("録画" not in t.title for t in self._tiles())

    def test_services_hide_the_sub_line(self):
        html = home_status_service.render_home_body_html(self._tiles(), dashboard_path="/dashboard/")
        assert "status-sub" not in html and "home-note" not in html


def _home_card(title, value, theme="theme-green", **kw):
    return home_status_service.StatusCard(title, value, theme, tab="watch", **kw)


class TestHomeHouses:
    """ホームは家ごとに1まとまり。左端に最後に動きがあった時刻、右端に室温。"""

    def _render(self, *cards):
        return home_status_service.render_home_body_html(cards, dashboard_path="/dashboard/")

    def test_state_and_climate_of_a_house_are_in_one_block_with_their_own_links(self):
        html = self._render(
            _home_card("高砂 (実家)", "元気", group="watch", place="高砂", seen_at="18:59", anchor="/takasago"),
            _home_card("伊丹 (自宅)", "活動中", group="watch", place="伊丹"),
            _home_card("高砂の室温", "19.6℃ / 40%", group="climate", place="高砂", anchor="#climate"),
        )
        house = html.split('<div class="home-house">')[1]
        assert "高砂 (実家)" in house and "19.6℃" in house and "40%" in house and "伊丹" not in house
        assert house.count("<a ") == 2
        assert '<span class="home-time">18:59</span>' in house

    def test_a_past_day_is_shown_above_the_time(self):
        html = self._render(_home_card("高砂 (実家)", "x", group="watch", place="高砂", seen_at="昨日 14:06"))
        assert '<span class="home-time"><small>昨日</small>14:06</span>' in html

    def test_no_record_keeps_the_time_column_empty(self):
        html = self._render(_home_card("高砂 (実家)", "データなし", "theme-gray", group="watch", place="高砂"))
        assert '<span class="home-time"></span>' in html and "mark-unknown" in html

    def test_an_unknown_place_is_not_dropped(self):
        assert "神戸" in self._render(_home_card("神戸の室温", "20.0℃ / 50%", group="climate", place="神戸"))

    def test_text_is_escaped(self):
        html = self._render(_home_card("<b>t", "<i>v", group="watch", place="高砂", seen_at="<u>", note="<s>"))
        for raw in ("<b>t", "<i>v", "<u>", "<s>"):
            assert raw not in html

    def test_a_stopped_camera_shows_the_last_recording_instead_of_the_motion_time(self):
        recording = [{"id": "a", "name": "庭カメラ", "state": "stalled", "latest": None}]
        assert home_status_service.camera_home_note(pd.DataFrame(), NOW, recording) == (
            None, "今日・昨日の録画がありません")


class TestStatusMarks:
    def test_each_state_has_its_own_shape_and_information_has_none(self):
        marks = {t: home_status_service.status_mark_html(t) for t, _, _ in home_status_service.CARD_THEME_MEANINGS}
        assert marks["theme-blue"] == ""
        assert len({m for m in marks.values() if m}) == 4


class TestSysPageLayout:
    def test_overview_is_cards_that_open_detail_pages(self):
        """以前は各機能の最終更新・定期チェック・NASのグラフ・バックアップ・管理者向けの折りたたみが縦に並び、
        スマホでは下までスクロールしないと全体が分からなかった。今はカードだけで、中身は詳細画面にある。"""
        text = _get("sys").text
        for section, _title in dashboard_page_service.SYS_SECTIONS:
            assert f'href="/dashboard/sys/{section}"' in text, section
        for marker in ('id="git-status"', 'id="restartBtn"', 'id="deployBtn"', 'id="backupBtn"', "nas-chart-line"):
            assert marker not in text, marker
        assert "maintenance.js" not in text

    def test_every_detail_page_opens_with_a_back_link_and_its_card(self):
        for section, title in dashboard_page_service.SYS_SECTIONS:
            res = _get(f"sys/{section}")
            assert res.status_code == 200, section
            assert "← システムへ戻る" in res.text and f"<h1>{title}</h1>" in res.text, section
            assert res.text.count('class="status-card') == 1, section

    def test_admin_page_keeps_the_dangerous_buttons_disabled_and_backup_is_separate(self):
        admin = _get("sys/admin").text
        for marker in ('id="git-status"', 'id="log-download"', 'id="restartBtn" disabled', 'id="deployBtn" disabled'):
            assert marker in admin, marker
        assert 'id="backupBtn"' not in admin
        backup = _get("sys/backup").text
        assert 'id="backupBtn"' in backup and 'id="deployBtn"' not in backup

    def test_unknown_section_and_old_nas_days_url_redirect(self):
        assert _get("sys/nope").headers["location"] == "/dashboard/sys"
        assert _get("sys?nas_days=7").headers["location"] == "/dashboard/sys/nas?nas_days=7"

    def test_maintenance_script_only_touches_buttons_that_are_on_the_page(self):
        script = (Path(dashboard_page_service._STATIC_DIR) / "maintenance.js").read_text(encoding="utf-8")
        boot = script.split('document.addEventListener("DOMContentLoaded"', 1)[1]
        assert 'getElementById("deployBtn")' in boot and 'getElementById("backupBtn")' in boot


class TestOfflineAndTheme:
    def test_service_worker_is_served_at_the_dashboard_root(self):
        """スコープを `/dashboard/` にするため、`static/` 配下ではなくベースパス直下で返す。"""
        res = _get("sw.js")
        assert res.status_code == 200 and "javascript" in res.headers["content-type"]
        assert res.headers["cache-control"] == "no-cache" and "navigate" in res.text

    def test_every_page_loads_app_js_and_has_the_theme_toggle(self):
        for path in ("", "watch", "watch/live", "watch/takasago", "life", "sys", "sys/nas", "updates", "power"):
            text = _get(path).text
            assert "/static/app.js?v=" in text and 'id="themeToggle"' in text, path
