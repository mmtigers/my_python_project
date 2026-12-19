# MY_HOME_SYSTEM/tests/test_dashboard_page_details.py
"""個別の画面(くらしのヒートマップ・電気・防犯ログ・カメラ)のUX改善の回帰テスト。

- #1231: ヒートマップのマスは `title` だけで、スマホでは値を確かめられなかった。
- #1232: ヒートマップの切り替えボタンが最大4段並び、各段が何を切り替えるか分からなかった。
- #1238: 防犯ログの絞り込みの説明に、選べない「機器」が出ていた。
- #1239: ライブ映像に接続できないとき、原因の見当と次にできることが分からなかった。
(#1234・#1235 の電気ページは tests/test_power_page_service.py)
"""
import os
import sys
from datetime import date, datetime

import pandas as pd
import pytest
import pytz

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from services import dashboard_page_service as dps

JST = pytz.timezone("Asia/Tokyo")
NOW = JST.localize(datetime(2026, 12, 19, 12, 0, 0))
STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "dashboard")


def _static(name: str) -> str:
    with open(os.path.join(STATIC_DIR, name), encoding="utf-8") as f:
        return f.read()


# === #1231: マスの値をタップで確かめる ===

class TestHeatmapCellsCanBeRead:
    def test_cell_carries_the_value_for_tap_and_screen_readers(self):
        cell = dps._climate_cell(NOW.date(), 9, 21.34, "temp", NOW, "℃")
        assert 'data-tip="12/19 9時台: 21.3℃"' in cell
        assert 'role="img"' in cell and 'aria-label="12/19 9時台: 21.3℃"' in cell
        assert 'title="12/19 9時台: 21.3℃"' in cell  # PCのマウス用には残す

    def test_tip_is_escaped(self):
        assert "<x>" not in dps._heat_cell("hm-1", "<x>")

    @pytest.mark.parametrize("metric", ["temp", "hum"])
    def test_climate_heatmap_has_a_readout_line(self, metric):
        # `load_hourly_climate` の戻り値の形。拠点は機器名の先頭(「伊丹_」)で決まる。
        df = pd.DataFrame([[NOW.date().isoformat(), 9, "remo-a", "伊丹_Remo", 21.0, 40.0, 12]],
                          columns=["date", "hour", "device_id", "device_name", "temp_avg", "hum_avg", "n"])
        html = dps.render_home_climate_heatmap(df, NOW, dashboard_path="/dashboard/", metric=metric, days=2)
        assert "記録がまだありません" not in html
        assert 'class="climate-readout"' in html and 'data-tip="12/19 9時台: ' in html

    def test_activity_and_car_heatmaps_have_tips_and_readout(self):
        activity = {"security": {NOW.date().isoformat(): [0] * 24}, "devices": {}}
        html = dps.render_home_climate_heatmap(
            pd.DataFrame(), NOW, dashboard_path="/dashboard/", metric="act", days=2, activity=activity)
        assert 'class="climate-readout"' in html and 'data-tip="12/19 9時台: 動きなし"' in html
        car = dps.render_home_climate_heatmap(
            pd.DataFrame(), NOW, dashboard_path="/dashboard/", metric="car", days=2,
            car_away={NOW.date().isoformat(): [0.0] * 24})
        assert 'class="climate-readout"' in car and 'data-tip="12/19 9時台: 車あり"' in car

    def test_life_page_loads_the_tap_script(self):
        html = dps.render_life_page([], dashboard_path="/dashboard/", climate_html="")
        assert "/static/heatmap.js" in html
        js = _static("heatmap.js")
        assert ".climate-readout" in js and "data-tip" in js and "click" in js
        assert "heatmap.js" in dps.STATIC_ASSET_FILES


# === #1232: 切り替えの段の見出し ===

class TestHeatmapSwitchLabels:
    def _labels(self, html: str) -> list[str]:
        return [part.split("</span>", 1)[0] for part in html.split('<span class="climate-switch-label">')[1:]]

    def test_each_row_has_a_label(self):
        html = dps._climate_switch("/dashboard/", location="伊丹", metric="temp", source="security",
                                   locations=["伊丹", "高砂"])
        assert self._labels(html) == ["見るもの", "表示", "場所"]

    def test_day_compare_row_is_labelled_date(self):
        html = dps._climate_switch("/dashboard/", location="伊丹", metric="temp", source="security",
                                   locations=["伊丹", "高砂"], view="day", day=date(2026, 12, 18),
                                   today=NOW.date(), days=30)
        assert self._labels(html) == ["見るもの", "表示", "日付"]

    def test_activity_rows_include_the_device_row(self):
        html = dps._climate_switch("/dashboard/", location="伊丹", metric="act", source="itami", locations=[],
                                   devices=[("a", "玄関"), ("b", "居間")])
        assert self._labels(html) == ["見るもの", "場所", "機器"]

    def test_buttons_keep_their_44px_height(self):
        css = _static("dashboard.css")
        rule = css.split(".climate-switch a {", 1)[1].split("}", 1)[0]
        assert "min-height: 44px" in rule


# === #1238: 防犯ログの絞り込みの説明 ===

class TestLogFilterHint:
    def test_security_log_does_not_mention_devices(self):
        html = dps._render_log_date_filter("/dashboard/", None, page="watch/security")
        assert "機器" not in html and "日付を選ぶと、その日のログを全件表示します" in html

    def test_sensor_logs_still_mention_devices(self):
        html = dps._render_log_date_filter("/dashboard/", None, [("d1", "玄関")], page="watch/takasago")
        assert "日付や機器を選ぶと" in html

    def test_security_detail_page(self):
        html = dps.render_watch_detail_page("security", pd.DataFrame(), dashboard_path="/dashboard/")
        filter_html = html.split('id="log-filter"', 1)[1].split("</div>", 1)[0]
        assert "機器" not in filter_html


# === #1239: ライブ映像に接続できないとき ===

class TestCameraFailureHints:
    CAMERAS = [{"id": "cam_a", "name": "玄関"}, {"id": "cam_b", "name": "庭"}, {"id": "cam_c", "name": "物置"}]

    def test_tiles_carry_recording_state_and_a_photo_link(self):
        html = dps._render_camera_selector(
            self.CAMERAS, posters={"cam_a": "cam_a_20261219_1100.jpg"}, snapshot_url_prefix="/dashboard/snapshot",
            recording=[{"id": "cam_a", "state": "ok"}, {"id": "cam_b", "state": "stalled"}],
        )
        tile_a, tile_b, tile_c = html.split('class="camera-tile"')[1:]
        assert 'data-recording="ok"' in tile_a and 'data-recording="stalled"' in tile_b and 'data-recording=""' in tile_c
        assert 'class="camera-photo-link" href="/dashboard/snapshot/cam_a_20261219_1100.jpg"' in tile_a
        assert 'class="camera-photo-link" href="#recent-photos"' in tile_b  # 写真が無ければページの最近の写真へ

    def test_live_page_has_the_recent_photos_anchor(self, monkeypatch):
        monkeypatch.setattr(config, "CAMERAS", [], raising=False)
        html = dps.render_watch_live_page(dashboard_path="/dashboard/", snapshot_url_prefix="/dashboard/snapshot")
        assert 'id="recent-photos"' in html

    def test_script_explains_the_likely_cause(self):
        js = _static("camera.js")
        assert "カメラが止まっている可能性があります(録画も停止中)" in js
        assert "少し待ってからお試しください" in js
        assert "dataset.recording" in js

