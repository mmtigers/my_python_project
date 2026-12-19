# MY_HOME_SYSTEM/tests/test_dashboard_page_service.py
"""services/dashboard_page_service.py の見守り/くらしページ組み立てのテスト。

NAS(config.ASSETS_DIR)には一切触れず、tmp_pathへ差し替える。
"""
import os
import sys
from pathlib import Path
from datetime import date, datetime, timedelta

import pandas as pd
import pytest
import pytz

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import config
from services import dashboard_page_service

_JST = pytz.timezone("Asia/Tokyo")


def _jst(*args) -> datetime:
    return _JST.localize(datetime(*args))  # noqa: DTZ001 -- localize()で直後にtz付与する


@pytest.fixture(autouse=True)
def _isolate_assets_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ASSETS_DIR", str(tmp_path / "assets"))


class TestListSnapshotFiles:
    def test_returns_jpg_filenames_newest_first(self, tmp_path):
        snap_dir = os.path.join(config.ASSETS_DIR, "snapshots")
        os.makedirs(snap_dir)
        for name in ("a.jpg", "b.jpg"):
            with open(os.path.join(snap_dir, name), "w") as f:
                f.write("x")
        files = dashboard_page_service._list_snapshot_files()
        assert set(files) == {"a.jpg", "b.jpg"}

    def test_missing_directory_returns_empty_list(self):
        assert dashboard_page_service._list_snapshot_files() == []

    def test_oserror_is_swallowed(self, monkeypatch):
        def _raise(*args, **kwargs):
            raise OSError("NAS unreachable")

        monkeypatch.setattr(dashboard_page_service.glob, "glob", _raise)
        assert dashboard_page_service._list_snapshot_files() == []


class TestResolveSnapshotPath:
    def test_existing_file_resolves(self):
        snap_dir = os.path.join(config.ASSETS_DIR, "snapshots")
        os.makedirs(snap_dir)
        target = os.path.join(snap_dir, "photo.jpg")
        with open(target, "w") as f:
            f.write("x")
        assert dashboard_page_service.resolve_snapshot_path("photo.jpg") == os.path.realpath(target)

    def test_missing_file_returns_none(self):
        os.makedirs(os.path.join(config.ASSETS_DIR, "snapshots"))
        assert dashboard_page_service.resolve_snapshot_path("missing.jpg") is None

    def test_path_traversal_is_rejected(self):
        os.makedirs(os.path.join(config.ASSETS_DIR, "snapshots"))
        with open(os.path.join(config.ASSETS_DIR, "secret.txt"), "w") as f:
            f.write("x")
        assert dashboard_page_service.resolve_snapshot_path("../secret.txt") is None

    def test_oserror_while_resolving_base_dir_returns_none(self, monkeypatch):
        def _raise(*args, **kwargs):
            raise OSError("NAS unreachable")

        monkeypatch.setattr(dashboard_page_service.os.path, "realpath", _raise)
        assert dashboard_page_service.resolve_snapshot_path("photo.jpg") is None


class TestRenderSnapshotGallery:
    def test_empty_shows_placeholder(self):
        html = dashboard_page_service._render_snapshot_gallery("/dashboard/snapshot")
        assert "写真なし" in html

    def test_non_empty_renders_img_tags(self):
        snap_dir = os.path.join(config.ASSETS_DIR, "snapshots")
        os.makedirs(snap_dir)
        with open(os.path.join(snap_dir, "photo.jpg"), "w") as f:
            f.write("x")
        html = dashboard_page_service._render_snapshot_gallery("/dashboard/snapshot")
        assert "<img" in html
        assert "/dashboard/snapshot/photo.jpg" in html

    def test_image_is_wrapped_in_a_link_to_enlarge_it(self):
        """不具合修正: 以前は<img>のみで、タップしても拡大表示できなかった。"""
        snap_dir = os.path.join(config.ASSETS_DIR, "snapshots")
        os.makedirs(snap_dir)
        with open(os.path.join(snap_dir, "photo.jpg"), "w") as f:
            f.write("x")
        html = dashboard_page_service._render_snapshot_gallery("/dashboard/snapshot")
        assert '<a class="snapshot-item" href="/dashboard/snapshot/photo.jpg"' in html
        assert 'target="_blank"' in html

    def test_shows_capture_time_parsed_from_filename(self):
        """不具合修正: 以前は撮影日時がどこにも表示されなかった。"""
        snap_dir = os.path.join(config.ASSETS_DIR, "snapshots")
        os.makedirs(snap_dir)
        with open(os.path.join(snap_dir, "玄関_motion_20260115_083045.jpg"), "w") as f:
            f.write("x")
        html = dashboard_page_service._render_snapshot_gallery("/dashboard/snapshot")
        assert "01/15 08:30" in html

    def test_unparseable_filename_shows_no_caption_but_still_renders(self):
        snap_dir = os.path.join(config.ASSETS_DIR, "snapshots")
        os.makedirs(snap_dir)
        with open(os.path.join(snap_dir, "legacy.jpg"), "w") as f:
            f.write("x")
        html = dashboard_page_service._render_snapshot_gallery("/dashboard/snapshot")
        assert "snapshot-caption" not in html
        assert "<img" in html


class TestSnapshotTimestamp:
    def test_parses_the_trailing_timestamp(self):
        moment = dashboard_page_service._snapshot_timestamp("駐車場_motion_20260115_083045.jpg")
        assert moment is not None
        assert moment.strftime("%Y-%m-%d %H:%M:%S") == "2026-01-15 08:30:45"

    def test_camera_name_containing_underscores_does_not_confuse_parsing(self):
        moment = dashboard_page_service._snapshot_timestamp("entrance_cam_1_motion_20260115_083045.jpg")
        assert moment is not None

    def test_unrecognized_format_returns_none(self):
        assert dashboard_page_service._snapshot_timestamp("legacy.jpg") is None


class TestRenderSimpleTable:
    def test_empty_dataframe_shows_placeholder(self):
        html = dashboard_page_service._render_simple_table(pd.DataFrame(), {"timestamp": "時刻"})
        assert "表示できるデータがありません" in html

    def test_renders_rows_with_relative_timestamp(self):
        df = pd.DataFrame({
            "timestamp": [pd.Timestamp("2026-01-01 00:00:00")],
            "friendly_name": ["玄関"],
        })
        html = dashboard_page_service._render_simple_table(
            df, {"timestamp": "時刻", "friendly_name": "デバイス"}
        )
        assert "<table" in html
        assert "玄関" in html


class TestRenderCollapsibleLogTable:
    """UI改善: 防犯ログ・センサーログが縦に長く連なりスクロールが大変だった問題の改善。"""

    def _df(self, n: int) -> pd.DataFrame:
        return pd.DataFrame({
            "timestamp": [pd.Timestamp("2026-01-01") + pd.Timedelta(minutes=i) for i in range(n)],
            "friendly_name": [f"デバイス{i}" for i in range(n)],
        })

    def test_empty_dataframe_shows_placeholder(self):
        html = dashboard_page_service._render_collapsible_log_table(pd.DataFrame(), {"timestamp": "時刻"})
        assert "表示できるデータがありません" in html

    def test_few_rows_show_no_details_disclosure(self):
        """行数が常時表示件数以下なら、折りたたみ自体が不要。"""
        html = dashboard_page_service._render_collapsible_log_table(
            self._df(3), {"timestamp": "時刻", "friendly_name": "デバイス"}, visible=5
        )
        assert "<details>" not in html
        assert "デバイス0" in html
        assert "デバイス2" in html

    def test_extra_rows_are_collapsed_behind_details(self):
        html = dashboard_page_service._render_collapsible_log_table(
            self._df(8), {"timestamp": "時刻", "friendly_name": "デバイス"}, visible=5
        )
        assert "<details>" in html
        assert "さらに3件を表示" in html
        # 常時表示分(0〜4)は<details>の外、残り(5〜7)は<details>で折りたたまれる
        visible_part = html.split("<details>", 1)[0]
        collapsed_part = html.split("<details>", 1)[1]
        assert "デバイス0" in visible_part
        assert "デバイス4" in visible_part
        assert "デバイス5" not in visible_part
        assert "デバイス7" in collapsed_part


class TestRenderCameraSelector:
    def test_no_cameras_shows_placeholder(self):
        html = dashboard_page_service._render_camera_selector([])
        assert "カメラが登録されていません" in html

    def test_renders_a_video_tile_per_camera_all_at_once(self):
        """全台を初期表示から同時に並べる(切替ボタンは無い)。"""
        html = dashboard_page_service._render_camera_selector(
            [{"id": "entrance", "name": "玄関"}, {"id": "garden", "name": "庭"}, {"id": "parking", "name": "駐車場"}]
        )
        assert html.count('class="camera-video"') == 3
        for cid in ("entrance", "garden", "parking"):
            assert f'data-camera-id="{cid}"' in html
        assert "camera-btn" not in html
        assert "玄関" in html and "庭" in html and "駐車場" in html


class TestRenderWatchPage:
    def test_renders_without_error_when_data_is_empty(self, monkeypatch):
        monkeypatch.setattr(config, "CAMERAS", [{"id": "entrance", "name": "玄関", "enabled": True}])
        html = dashboard_page_service.render_watch_page(
            [],
            dashboard_path="/dashboard",
            snapshot_url_prefix="/dashboard/snapshot",
        )
        assert "見守り" in html
        assert "玄関" in html

    def test_disabled_cameras_are_excluded(self, monkeypatch):
        monkeypatch.setattr(
            config,
            "CAMERAS",
            [
                {"id": "entrance", "name": "玄関", "enabled": True},
                {"id": "garden", "name": "庭", "enabled": False},
            ],
        )
        html = dashboard_page_service.render_watch_page(
            [],
            dashboard_path="/dashboard",
            snapshot_url_prefix="/dashboard/snapshot",
        )
        assert "玄関" in html
        assert "庭" not in html

    def test_overview_shows_the_watch_cards_and_links_to_the_details(self, monkeypatch):
        """一覧は見守りの4枚のカード(各詳細画面へのリンク)・カメラの写真・今日の動きで、ログは載せない
        (スマホで下までスクロールしなくても済むように、ログは詳細画面へ移した)。"""
        from services import home_status_service

        monkeypatch.setattr(config, "CAMERAS", [{"id": "entrance", "name": "玄関", "enabled": True}])
        cards = home_status_service.build_status_cards(_jst(2026, 1, 1, 12), pd.DataFrame(), None, None, None)
        html = dashboard_page_service.render_watch_page(
            cards, dashboard_path="/dashboard/", snapshot_url_prefix="/dashboard/snapshot",
            df_today=pd.DataFrame(), now=_jst(2026, 1, 1, 12),
        )
        for href in ("/dashboard/watch/takasago", "/dashboard/watch/itami", "/dashboard/watch/live",
                     "/dashboard/watch/security"):
            assert f'href="{href}' in html, href
        assert "/dashboard/watch/live?camera=entrance" in html  # 写真のタップでそのカメラのライブへ
        assert "📊 今日の動き" in html
        assert 'id="takasago-log"' not in html and "simple-table" not in html
        # カードは見守りの4枚だけ(室温・電気代・システムは出さない)
        assert html.count('class="status-card') == 4

    def test_sensor_rows_are_split_into_takasago_and_itami_details(self, monkeypatch):
        """不具合修正: 以前は伊丹のセンサーログがどこにも表示されず、高砂だけの
        表だった。今は高砂/伊丹それぞれ専用の詳細画面(`/watch/takasago`・`/watch/itami`)に
        分けて表示し、見守りカードのタップ先として使う。"""
        monkeypatch.setattr(config, "CAMERAS", [])
        df_sensor = pd.DataFrame({
            "location": ["高砂", "伊丹"],
            "timestamp": [pd.Timestamp("2026-01-01"), pd.Timestamp("2026-01-01")],
            "friendly_name": ["センサーA", "センサーB"],
            "contact_state": ["OPEN", "CLOSE"],
        })
        takasago = dashboard_page_service.render_watch_detail_page("takasago", df_sensor, dashboard_path="/dashboard")
        itami = dashboard_page_service.render_watch_detail_page("itami", df_sensor, dashboard_path="/dashboard")

        assert 'id="takasago-log"' in takasago and 'id="itami-log"' in itami
        assert "センサーA" in takasago and "センサーB" not in takasago
        assert "センサーB" in itami and "センサーA" not in itami
        assert "← 見守りへ戻る" in takasago

    def test_security_log_shows_camera_motion_detections(self, monkeypatch):
        """不具合修正: 防犯ログは以前`security_logs`テーブル(書き込むコードが無く
        常に空)を読んでおり、常に「表示できるデータがありません」だった。
        カメラの動体検知(device_records)を正のデータとして表示する。"""
        monkeypatch.setattr(config, "CAMERAS", [])
        df_sensor = pd.DataFrame({
            "device_type": ["ONVIF_CAMERA"],
            "movement_state": ["ON"],
            "timestamp": [pd.Timestamp("2026-01-01 10:00:00")],
            "friendly_name": ["駐車場カメラ"],
        })
        html = dashboard_page_service.render_watch_detail_page("security", df_sensor, dashboard_path="/dashboard")

        security_section = html.split('id="security-log"', 1)[1]
        assert "防犯ログ" in html
        assert "駐車場カメラ" in security_section
        assert "表示できるデータがありません" not in security_section

    def test_unknown_source_falls_back_to_security(self, monkeypatch):
        monkeypatch.setattr(config, "CAMERAS", [])
        html = dashboard_page_service.render_watch_detail_page("bogus", pd.DataFrame(), dashboard_path="/dashboard")
        assert 'id="security-log"' in html


class TestRenderWatchLivePage:
    def test_has_camera_tiles_photos_and_timelapse_and_marks_camera_in_nav(self, monkeypatch):
        monkeypatch.setattr(config, "CAMERAS", [{"id": "entrance", "name": "玄関", "enabled": True}])
        html = dashboard_page_service.render_watch_live_page(
            dashboard_path="/dashboard/", snapshot_url_prefix="/dashboard/snapshot"
        )
        assert 'id="camera-section"' in html and 'class="camera-video"' in html
        assert "🖼️ 最近の写真" in html and 'id="timelapse-section"' in html
        assert "camera.js" in html
        assert 'href="/dashboard/watch/live" aria-current="page"' in html


class TestWatchPageLogDateFilter:
    def _sensor_rows(self, count: int) -> pd.DataFrame:
        return pd.DataFrame({
            "location": ["高砂"] * count,
            "device_id": [f"dev{i}" for i in range(count)],
            "timestamp": [pd.Timestamp("2026-10-01 10:00:00") + pd.Timedelta(minutes=i) for i in range(count)],
            "friendly_name": [f"センサー{i}" for i in range(count)],
            "contact_state": ["OPEN"] * count,
        })

    def _render(self, df, selected_date=None):
        return dashboard_page_service.render_watch_detail_page(
            "takasago",
            df,
            dashboard_path="/dashboard/",
            selected_date=selected_date,
        )

    def test_filter_form_is_shown_without_selection(self, monkeypatch):
        monkeypatch.setattr(config, "CAMERAS", [])
        html = self._render(pd.DataFrame())
        assert 'type="date"' in html
        assert 'action="/dashboard/watch/takasago#log-filter"' in html
        assert 'class="log-filter-clear"' not in html

    def test_selected_date_is_prefilled_and_clear_link_shown(self, monkeypatch):
        monkeypatch.setattr(config, "CAMERAS", [])
        html = self._render(pd.DataFrame(), date(2026, 10, 1))
        assert 'value="2026-10-01"' in html
        assert 'href="/dashboard/watch/takasago#log-filter"' in html
        assert "2026/10/01 のログを全件表示" in html

    def test_without_selection_logs_are_capped_at_50_rows(self, monkeypatch):
        monkeypatch.setattr(config, "CAMERAS", [])
        html = self._render(self._sensor_rows(60))
        assert "さらに45件を表示" in html

    def test_with_selection_all_rows_of_the_day_are_shown(self, monkeypatch):
        monkeypatch.setattr(config, "CAMERAS", [])
        html = self._render(self._sensor_rows(60), date(2026, 10, 1))
        assert "さらに55件を表示" in html
        assert "センサー0" in html and "センサー59" in html


class TestParseLogDate:
    def test_valid_date(self):
        assert dashboard_page_service.parse_log_date("2026-10-01") == date(2026, 10, 1)

    @pytest.mark.parametrize("value", [None, "", "abc", "2026-13-01", "20261001'; DROP TABLE x;--"])
    def test_invalid_or_missing_is_none(self, value):
        assert dashboard_page_service.parse_log_date(value) is None


class TestBuildFreshnessRows:
    def test_missing_data_is_flagged_red_when_threshold_set(self):
        rows = dashboard_page_service.build_freshness_rows(
            pd.DataFrame(), None, None, _jst(2026, 1, 1)
        )
        electric_row = next(r for r in rows if r["label"] == "⚡ 電気・環境の見守り")
        assert electric_row["state"] == "red"
        server_row = next(r for r in rows if r["label"] == "🖥️ サーバー本体")
        assert server_row["state"] == "red"

    def test_no_matching_device_type_is_treated_as_missing(self):
        rows = dashboard_page_service.build_freshness_rows(
            pd.DataFrame({"device_type": ["Camera"], "timestamp": [_jst(2026, 1, 1)]}),
            None,
            None,
            _jst(2026, 1, 1),
        )
        electric_row = next(r for r in rows if r["label"] == "⚡ 電気・環境の見守り")
        assert electric_row["state"] == "red"

    def test_stale_update_beyond_threshold_is_red(self):
        now = _jst(2026, 1, 1, 12, 0, 0)
        df_sensor = pd.DataFrame({
            "device_type": ["Plug"],
            "timestamp": [now - timedelta(hours=2)],
        })
        rows = dashboard_page_service.build_freshness_rows(df_sensor, None, {"percent": 10}, now)
        electric_row = next(r for r in rows if r["label"] == "⚡ 電気・環境の見守り")
        assert electric_row["state"] == "red"
        assert "更新が止まっています" in electric_row["text"]
        server_row = next(r for r in rows if r["label"] == "🖥️ サーバー本体")
        assert server_row["state"] == "ok"

    def test_recent_update_within_threshold_is_ok(self):
        now = _jst(2026, 1, 1, 12, 0, 0)
        df_sensor = pd.DataFrame({
            "device_type": ["Plug"],
            "timestamp": [now - timedelta(minutes=5)],
        })
        rows = dashboard_page_service.build_freshness_rows(df_sensor, None, {"percent": 10}, now)
        electric_row = next(r for r in rows if r["label"] == "⚡ 電気・環境の見守り")
        assert electric_row["state"] == "ok"

    def test_nas_timestamp_is_parsed_from_series(self):
        now = _jst(2026, 1, 1, 12, 0, 0)
        nas_data = pd.Series({"timestamp": now - timedelta(minutes=1)})
        rows = dashboard_page_service.build_freshness_rows(pd.DataFrame(), nas_data, None, now)
        nas_row = next(r for r in rows if r["label"] == "🗄️ 保存装置(NAS)")
        assert nas_row["state"] == "ok"

    def test_unparseable_nas_timestamp_is_treated_as_missing(self):
        now = _jst(2026, 1, 1, 12, 0, 0)
        nas_data = pd.Series({"timestamp": "not-a-timestamp"})
        rows = dashboard_page_service.build_freshness_rows(pd.DataFrame(), nas_data, None, now)
        nas_row = next(r for r in rows if r["label"] == "🗄️ 保存装置(NAS)")
        assert nas_row["state"] == "red"

    def test_missing_timestamp_key_does_not_raise(self):
        now = _jst(2026, 1, 1, 12, 0, 0)
        nas_data = pd.Series({"other": 1})
        rows = dashboard_page_service.build_freshness_rows(pd.DataFrame(), nas_data, None, now)
        nas_row = next(r for r in rows if r["label"] == "🗄️ 保存装置(NAS)")
        assert nas_row["state"] == "red"


    def test_parking_occupancy_row_ok_and_stale(self):
        """#1182: 在否判定の最後の観測を出し、45分を超えたら赤(ホームのカードと同じ判定)。"""
        from services.parking_record_service import CarSummary
        now = _jst(2026, 11, 27, 12, 0, 0)
        naive = now.replace(tzinfo=None)

        fresh = CarSummary(state="present", since=None, last_observed_at=naive - timedelta(minutes=12), trips_today=0)
        rows = dashboard_page_service.build_freshness_rows(pd.DataFrame(), None, {"percent": 1}, now, car=fresh)
        row = next(r for r in rows if r["label"] == "🚗 駐車場の在否判定")
        assert row["state"] == "ok" and "12分前" in row["text"]

        stale = CarSummary(state="present", since=None, last_observed_at=naive - timedelta(minutes=50), trips_today=0)
        rows = dashboard_page_service.build_freshness_rows(pd.DataFrame(), None, {"percent": 1}, now, car=stale)
        row = next(r for r in rows if r["label"] == "🚗 駐車場の在否判定")
        assert row["state"] == "red" and "止まっています" in row["text"]
        # 動体検知の参考行は残す
        assert any(r["label"] == "🚗 駐車場カメラ(参考)" for r in rows)

    def test_no_parking_occupancy_row_without_data(self):
        now = _jst(2026, 11, 27, 12, 0, 0)
        rows = dashboard_page_service.build_freshness_rows(pd.DataFrame(), None, {"percent": 1}, now)
        assert not any(r["label"] == "🚗 駐車場の在否判定" for r in rows)


class TestRenderSysSummary:
    def _card(self, title, value, theme, anchor):
        return dashboard_page_service.home_status_service.StatusCard(title, value, theme, tab="sys", anchor=anchor)

    def test_all_ok_shows_positive_message(self):
        html = dashboard_page_service.render_sys_summary(
            [self._card("🖥️ サーバー", "🟢 正常", "theme-green", "/server")], dashboard_path="/dashboard/"
        )
        assert "すべて正常です" in html

    def test_red_cards_are_counted(self):
        html = dashboard_page_service.render_sys_summary(
            [self._card("🖥️ サーバー", "🔴 メモリ不足", "theme-red", "/server"),
             self._card("🗄️ NAS", "🟢 稼働中", "theme-green", "/nas")],
            dashboard_path="/dashboard/",
        )
        assert "1件、確認が必要です" in html
        assert 'href="/dashboard/sys/server"' in html


class TestRenderLifePage:
    def test_renders_only_life_group_cards(self):
        cards = [
            dashboard_page_service.home_status_service.StatusCard(
                title="⚡ 電気", value="1,200円", theme="ok", group="life"
            ),
            dashboard_page_service.home_status_service.StatusCard(
                title="🚗 駐車場", value="動きあり", theme="info", group="watch"
            ),
        ]
        html = dashboard_page_service.render_life_page(cards, dashboard_path="/dashboard")
        assert "電気" in html
        assert "駐車場" not in html

    def test_cost_card_links_to_the_power_page_and_daily_list_is_gone(self):
        """今月の電気代カードはタップで「⚡ 電気」ページ(今月のまとめ)を開く。日別の電気代(30日)は
        優先度が低いのでくらしページからは外し、電気ページへ移した。"""
        from services import home_status_service

        cards = home_status_service.build_status_cards(_jst(2026, 9, 15, 12), pd.DataFrame(), None, None, 1234)
        html = dashboard_page_service.render_life_page(cards, dashboard_path="/dashboard/")
        assert 'href="/dashboard/power"' in html
        assert "1,234 円" in html
        assert "日別の電気代" not in html and "cost-history" not in html

    def test_cards_come_before_the_heatmap(self):
        from services import home_status_service

        cards = home_status_service.build_status_cards(_jst(2026, 9, 15, 12), pd.DataFrame(), None, None, 0)
        html = dashboard_page_service.render_life_page(
            cards, dashboard_path="/dashboard/", climate_html='<div id="climate-heatmap"></div>'
        )
        assert html.index("今月の電気代") < html.index("🏠 伊丹の室温") < html.index('id="climate-heatmap"')


class TestRenderDailyCostHistory:
    def test_empty_rows_shows_placeholder(self):
        html = dashboard_page_service._render_daily_cost_history([])
        assert "表示できるデータがありません" in html

    def test_first_row_is_labeled_today(self):
        html = dashboard_page_service._render_daily_cost_history([(date(2026, 9, 15), 300)])
        assert "今日" in html
        assert "09/15" not in html

    def test_other_rows_are_labeled_by_date(self):
        html = dashboard_page_service._render_daily_cost_history(
            [(date(2026, 9, 15), 300), (date(2026, 9, 14), 150)]
        )
        assert "09/14" in html

    def test_bar_width_is_relative_to_the_maximum(self):
        html = dashboard_page_service._render_daily_cost_history(
            [(date(2026, 9, 15), 100), (date(2026, 9, 14), 50)]
        )
        assert "width:100%" in html
        assert "width:50%" in html

    def test_today_is_matched_by_date_when_given(self):
        html = dashboard_page_service._render_daily_cost_history(
            [(date(2026, 9, 15), 300), (date(2026, 9, 14), 150)], date(2026, 9, 14)
        )
        assert "09/15" in html and "今日" in html

    def test_amount_and_date_do_not_wrap(self):
        """スマホで4桁以上の金額の「円」だけが次の行に落ちてレイアウトが崩れていた。"""
        css = open(dashboard_page_service.resolve_static_asset("dashboard.css")[0], encoding="utf-8").read()
        rule = css.split(".cost-value {", 1)[1].split("}", 1)[0]
        assert "white-space: nowrap" in rule and "min-width" in rule
        assert "white-space: nowrap" in css.split(".cost-date {", 1)[1].split("}", 1)[0]

    def test_zero_cost_day_still_shows_a_visible_sliver(self):
        """幅0%だとバー自体が見えなくなり「データが無い」ように見えてしまうため、
        最小幅を確保する。"""
        html = dashboard_page_service._render_daily_cost_history(
            [(date(2026, 9, 15), 0), (date(2026, 9, 14), 100)]
        )
        assert "width:2%" in html


class TestRenderNasHistoryChart:
    """NASカードのタップ先(容量推移グラフ)。不具合修正で新設。"""

    def test_empty_dataframe_shows_placeholder(self):
        html = dashboard_page_service._render_nas_history_chart(pd.DataFrame())
        assert "表示できるデータがありません" in html

    def test_single_row_shows_placeholder(self):
        """折れ線を引くには最低2点必要。"""
        df = pd.DataFrame({"timestamp": [pd.Timestamp("2026-09-15")], "percent": [42.0], "free_gb": [100]})
        html = dashboard_page_service._render_nas_history_chart(df)
        assert "表示できるデータがありません" in html

    def test_renders_svg_line_and_current_value(self):
        df = pd.DataFrame({
            "timestamp": [pd.Timestamp("2026-09-14"), pd.Timestamp("2026-09-15")],
            "percent": [30.0, 42.0],
            "free_gb": [120, 100],
        })
        html = dashboard_page_service._render_nas_history_chart(df)
        assert "<svg" in html
        assert "<polyline" in html
        assert "現在 42%" in html

    def test_includes_a_collapsible_detail_table(self):
        """グラフだけでは正確な値が読み取れないため、詳細テーブルを併設する。"""
        df = pd.DataFrame({
            "timestamp": [pd.Timestamp("2026-09-14"), pd.Timestamp("2026-09-15")],
            "percent": [30.0, 42.0],
            "free_gb": [120, 100],
        })
        html = dashboard_page_service._render_nas_history_chart(df)
        assert "<details>" in html
        assert "詳細データを見る" in html
        assert "<table" in html


class TestNasChartImprovements:
    """NAS容量グラフ: 実測レンジの縦軸・時刻軸・増加ペースと満杯予測・期間切替・間引き。"""

    @staticmethod
    def _history(days, per_day_gb, total=1000, start_used=500, step_hours=1):
        n = int(days * 24 / step_hours) + 1
        ts = [pd.Timestamp("2026-09-01") + pd.Timedelta(hours=i * step_hours) for i in range(n)]
        used = [start_used + per_day_gb * (i * step_hours / 24) for i in range(n)]
        return pd.DataFrame({
            "timestamp": ts,
            "used_gb": used,
            "free_gb": [total - u for u in used],
            "percent": [u / total * 100 for u in used],
        })

    def test_y_axis_follows_measured_range_not_0_to_100(self):
        html = dashboard_page_service._render_nas_history_chart(self._history(10, 1.0))
        # 使用率はおよそ50〜51%。0%や100%の目盛りは出ない。
        assert ">0%<" not in html and ">100%<" not in html
        assert "%</text>" in html

    def test_points_are_positioned_by_time_not_by_index(self):
        df = pd.DataFrame({
            "timestamp": [pd.Timestamp("2026-09-01"), pd.Timestamp("2026-09-02"), pd.Timestamp("2026-09-10")],
            "percent": [50.0, 51.0, 60.0],
            "free_gb": [500, 490, 400],
        })
        html = dashboard_page_service._render_nas_history_chart(df)
        xs = [float(p.split(",")[0]) for p in html.split('points="')[1].split('"')[0].split()]
        # 1日目→2日目の間隔は、2日目→10日目(8日)の1/8
        assert (xs[1] - xs[0]) * 8 == pytest.approx(xs[2] - xs[1], rel=0.01)

    def test_forecast_shows_growth_rate_and_days_to_full(self):
        df = self._history(10, 5.0, total=1000, start_used=500)  # 5GB/日、終点で空き450GB
        forecast = dashboard_page_service.compute_nas_forecast(df)
        assert forecast["per_day"] == pytest.approx(5.0)
        assert forecast["days_to_full"] == pytest.approx(90.0, rel=0.01)
        html = dashboard_page_service._render_nas_history_chart(df)
        assert "+5.0GB/日" in html and "約90日後" in html
        assert "空き 450GB" in html

    def test_no_growth_has_no_days_to_full(self):
        forecast = dashboard_page_service.compute_nas_forecast(self._history(10, -2.0))
        assert forecast["per_day"] < 0 and forecast["days_to_full"] is None
        assert "増えていません" in dashboard_page_service._render_nas_history_chart(self._history(10, -2.0))

    def test_forecast_needs_at_least_two_days(self):
        assert dashboard_page_service.compute_nas_forecast(self._history(1, 5.0)) is None
        assert "データ不足" in dashboard_page_service._render_nas_history_chart(self._history(1, 5.0))

    def test_forecast_is_skipped_without_used_gb(self):
        df = pd.DataFrame({
            "timestamp": [pd.Timestamp("2026-09-01"), pd.Timestamp("2026-09-09")],
            "percent": [50.0, 52.0], "free_gb": [500, 480],
        })
        assert dashboard_page_service.compute_nas_forecast(df) is None

    def test_many_points_are_thinned(self):
        html = dashboard_page_service._render_nas_history_chart(self._history(90, 1.0))  # 2161点
        n_points = len(html.split('points="')[1].split('"')[0].split())
        assert n_points <= dashboard_page_service._NAS_CHART_MAX_POINTS

    def test_flat_usage_still_gets_a_minimum_span(self):
        df = pd.DataFrame({
            "timestamp": [pd.Timestamp("2026-09-01"), pd.Timestamp("2026-09-05")],
            "percent": [100.0, 100.0], "free_gb": [0, 0],
        })
        html = dashboard_page_service._render_nas_history_chart(df)
        assert "<polyline" in html

    def test_period_links_mark_the_current_period(self):
        html = dashboard_page_service._render_nas_history_chart(
            self._history(10, 1.0), days=30, sys_path="/dashboard/sys"
        )
        assert 'href="/dashboard/sys?nas_days=7#nas-history"' in html
        assert 'href="/dashboard/sys?nas_days=90#nas-history"' in html
        assert 'href="/dashboard/sys?nas_days=30#nas-history"' not in html
        assert '<span class="nas-period-current">30日</span>' in html


class TestSensorDeviceFilter:
    """見守りの詳細画面(高砂・伊丹)のセンサーログを機器ごとに絞る(?device=)。"""

    @staticmethod
    def _df():
        rows = []
        for i, (dev, name, loc) in enumerate([("A", "伊丹のリビング", "伊丹"), ("B", "伊丹の書斎", "伊丹"), ("C", "高砂の玄関", "高砂")]):
            rows.append({
                "device_id": dev, "friendly_name": name, "location": loc,
                "timestamp": pd.Timestamp("2026-10-01 10:00:00") + pd.Timedelta(minutes=i),
                "contact_state": "open", "movement_state": None,
            })
        return pd.DataFrame(rows)

    def _render(self, device=None, src="itami"):
        return dashboard_page_service.render_watch_detail_page(
            src, self._df(), dashboard_path="/dashboard/", selected_device=device,
        )

    def test_select_lists_the_devices_of_that_place_only(self, monkeypatch):
        monkeypatch.setattr(config, "CAMERAS", [])
        html = self._render()
        assert 'name="device"' in html
        for name in ("伊丹のリビング", "伊丹の書斎"):
            assert f">{name}</option>" in html
        assert ">高砂の玄関</option>" not in html
        assert "すべての機器" in html

    def test_security_page_has_no_device_select(self, monkeypatch):
        monkeypatch.setattr(config, "CAMERAS", [])
        assert 'name="device"' not in self._render(src="security")

    def test_selected_device_limits_the_sensor_logs(self, monkeypatch):
        monkeypatch.setattr(config, "CAMERAS", [])
        html = self._render("A")
        log_part = html.split('id="itami-log"', 1)[1]
        assert "伊丹のリビング" in log_part
        assert "伊丹の書斎" not in log_part and "高砂の玄関" not in log_part
        assert '<option value="A" selected>' in html
        assert 'class="log-filter-clear"' in html

    def test_unknown_device_is_ignored(self, monkeypatch):
        monkeypatch.setattr(config, "CAMERAS", [])
        html = self._render("C")  # 高砂の機器は伊丹の画面では選べない
        log_part = html.split('id="itami-log"', 1)[1]
        assert "伊丹のリビング" in log_part and "伊丹の書斎" in log_part
        assert 'class="log-filter-clear"' not in html

    def test_options_come_from_unfiltered_devices(self, monkeypatch):
        """絞り込み後も、他の機器へ選び直せること。"""
        monkeypatch.setattr(config, "CAMERAS", [])
        html = self._render("A")
        assert ">伊丹の書斎</option>" in html


class TestSysPageBootAndGit:
    """システムの詳細画面の「起動履歴」(🖥️ サーバー)と「Gitの状態」(🛠️ 管理者向け)。"""

    @staticmethod
    def _render(boots=None, section=None):
        # 起動履歴だけを見るテストはサーバー、Gitの状態は管理者向けの画面
        return dashboard_page_service.render_sys_detail_page(
            section or ("server" if boots else "admin"), dashboard_path="/dashboard/",
            memory={"percent": 1.0}, disk={"percent": 1.0}, boot_history=boots,
        )

    def test_empty_history_shows_a_placeholder(self):
        html = self._render([], section="server")
        assert 'id="boot-history"' in html and "起動の記録はまだありません" in html

    def test_history_rows_show_time_commit_and_reason_label(self):
        html = self._render([
            {"booted_at": "2026-10-09T21:05:00+09:00", "commit_sha": "abc1234",
             "commit_subject": "バグ修正", "branch": "master", "pid": 1, "reason": "update"},
            {"booted_at": "2026-10-08T03:00:00+09:00", "commit_sha": None,
             "commit_subject": None, "branch": None, "pid": 2, "reason": "unknown"},
        ])
        assert "10/09 21:05" in html and "abc1234" in html and "バグ修正" in html
        assert "ダッシュボードから更新" in html
        assert "不明(自動復旧・電源など)" in html

    def test_commit_subject_is_html_escaped(self):
        html = self._render([
            {"booted_at": "2026-10-09T21:05:00+09:00", "commit_sha": "abc1234",
             "commit_subject": "<script>alert(1)</script>", "branch": "m", "pid": 1, "reason": "manual"},
        ])
        assert "<script>alert(1)</script>" not in html
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html

    def test_git_box_is_filled_by_js_not_by_the_page(self):
        """git fetch は遅いので、ページ本体では呼ばず専用APIから非同期に取る。"""
        html = self._render([])
        assert 'id="git-status"' in html and 'id="gitStatusBody"' in html
        assert "確認中" in html
        assert "git_status.js" in html  # 取得処理は外部JS(#949)
        assert "/api/system/git/status" in (Path(dashboard_page_service._STATIC_DIR) / "git_status.js").read_text(encoding="utf-8")

    def test_git_script_renders_with_textcontent_not_innerhtml(self):
        """コミット件名は外部由来の文字列。DOMへは textContent で入れる(XSS対策)。"""
        script = (Path(dashboard_page_service._STATIC_DIR) / "git_status.js").read_text(encoding="utf-8")
        assert "innerHTML" not in script and "textContent" in script


class TestBottomNavAndBootCards:
    """フッターナビ(5項目・ホームが真ん中・現在地)と、起動履歴のカード表示。"""

    def test_footer_has_five_items_with_home_in_the_middle(self):
        html = dashboard_page_service._render_bottom_nav("/dashboard/", "life")
        labels = ["見守り", "くらし", "ホーム", "システム", "カメラ"]
        positions = [html.index(f"<span>{label}</span>") for label in labels]
        assert positions == sorted(positions)  # 見守り・くらし・ホーム・システム・カメラの順
        # 「アップデート」は毎日見るものではないので常設しない(システムページから開く)
        assert "アップデート" not in html and html.count("<li") == 5
        # 真ん中のホームだけ目立たせる印が付く
        assert html.count('class="bn-home"') == 1
        assert '<li class="bn-home"><a href="/dashboard/"' in html
        assert html.count('aria-current="page"') == 1
        assert 'href="/dashboard/life" aria-current="page"' in html
        assert 'href="/dashboard/watch/live"' in html

    def test_camera_is_current_on_the_camera_key(self):
        html = dashboard_page_service._render_bottom_nav("/dashboard/", "camera")
        assert 'href="/dashboard/watch/live" aria-current="page"' in html

    def test_home_is_current_on_the_home_key(self):
        html = dashboard_page_service._render_bottom_nav("/dashboard/", "home")
        assert 'href="/dashboard/" aria-current="page"' in html

    def test_shell_adds_footer_only_when_dashboard_path_is_given(self):
        assert 'class="bottom-nav"' not in dashboard_page_service._page_shell("t", "<p>x</p>")
        assert 'class="bottom-nav"' in dashboard_page_service._page_shell("t", "x", dashboard_path="/dashboard/", current="sys")

    def test_boot_history_is_cards_and_first_is_latest(self):
        html = TestSysPageBootAndGit._render(section="server", boots=[
            {"booted_at": "2026-10-09T21:05:00+09:00", "commit_sha": "abc1234",
             "commit_subject": "s", "branch": "master", "pid": 1, "reason": "update"},
            {"booted_at": "2026-10-08T03:00:00+09:00", "commit_sha": None,
             "commit_subject": None, "branch": None, "pid": 2, "reason": "unknown"},
        ])
        assert "<table" not in html.split('id="boot-history"')[1].split("</div>")[0]
        assert html.count("最新の起動") == 1 and html.count("boot-card") >= 2
        assert "ブランチ: master" in html

    def test_git_box_comes_before_maintenance_and_history_is_on_the_server_page(self):
        html = TestSysPageBootAndGit._render([], section="admin")
        assert html.index('id="git-status"') < html.index('id="log-download"') < html.index("メンテナンス")
        assert 'id="boot-history"' not in html


class TestRenderUpdatesPage:
    """アップデートページ(全アプリの更新履歴)。"""

    @staticmethod
    def _entry(app, label, date, title="t", version="1.0.0", summary="s", details=("d1",)):
        return {"app": app, "app_label": label, "version": version, "date": date,
                "title": title, "summary": summary, "details": list(details)}

    @staticmethod
    def _sources(**oks):
        apps = [("dashboard", "ダッシュボード"), ("quest", "ファミクエ"), ("asa", "あさノート"), ("yoru", "よるノート")]
        return [{"app": a, "label": l, "entries": [], "ok": oks.get(a, True), "stale": False,
                 "error": "取得できませんでした" if not oks.get(a, True) else ""} for a, l in apps]

    def _render(self, entries, sources=None, selected=None):
        return dashboard_page_service.render_updates_page(
            entries, sources or self._sources(), dashboard_path="/dashboard/", selected_app=selected,
        )

    def test_entries_show_badge_version_date_title_summary_and_details(self):
        html = self._render([self._entry("asa", "あさノート", "2026-10-09", "題名", "0.4.21", "要約", ("一つ目", "二つ目"))])
        assert "release-badge-asa" in html and "あさノート" in html
        assert "v0.4.21" in html and "2026-10-09" in html
        assert "題名" in html and "要約" in html
        assert "<li>一つ目</li>" in html and "<li>二つ目</li>" in html

    def test_version_is_omitted_when_the_app_has_none(self):
        html = self._render([self._entry("dashboard", "ダッシュボード", "2026-10-10", version="")])
        assert ">v<" not in html and "v</span>" not in html

    def test_external_text_is_html_escaped(self):
        evil = "<script>alert(1)</script>"
        html = self._render([self._entry("asa", "あさノート", "2026-10-09", title=evil, summary=evil, details=(evil,), version=evil)])
        assert evil not in html
        assert html.count("&lt;script&gt;alert(1)&lt;/script&gt;") >= 4

    def test_filter_chips_show_counts_and_mark_the_selected_app(self):
        sources = self._sources()
        sources[1]["entries"] = [1, 2, 3]
        html = self._render([self._entry("quest", "ファミクエ", "2026-10-04")] * 3, sources, selected="quest")
        assert 'href="/dashboard/updates?app=quest" class="active">ファミクエ(3)' in html
        assert 'href="/dashboard/updates">すべて(3)' in html

    def test_selected_app_filters_the_cards(self):
        entries = [self._entry("quest", "ファミクエ", "2026-10-04", title="Q"), self._entry("asa", "あさノート", "2026-10-09", title="A")]
        html = self._render(entries, selected="asa")
        assert "release-title\">A<" in html and "release-title\">Q<" not in html

    def test_unknown_filter_is_ignored(self):
        entries = [self._entry("quest", "ファミクエ", "2026-10-04", title="Q")]
        assert "release-title\">Q<" in self._render(entries, selected="nonsense")

    def test_failed_source_shows_a_warning(self):
        html = self._render([], self._sources(asa=False))
        assert "⚠️ あさノート: 取得できませんでした" in html
        assert "表示できる更新履歴がありません" in html

    def test_warning_is_scoped_to_the_selected_app(self):
        html = self._render([], self._sources(asa=False), selected="quest")
        assert "⚠️ あさノート" not in html

    def test_many_entries_are_folded_after_the_visible_limit(self):
        n = dashboard_page_service._RELEASES_VISIBLE + 5
        html = self._render([self._entry("quest", "ファミクエ", "2026-10-04", title=f"T{i}") for i in range(n)])
        assert "さらに5件を表示" in html
        assert html.count('class="release-card"') == n

    def test_has_a_back_link_to_the_system_page(self):
        html = self._render([])
        # #1236: 開いた元の「🛠️ 管理者向け」へ戻る
        assert 'class="back-link" href="/dashboard/sys/admin"' in html and "管理者向けへ戻る" in html
        # 下部ナビでは親の「システム」を現在地にする
        assert 'href="/dashboard/sys" aria-current="page"' in html


class TestPageNavigation:
    """ページ間の移動は下部ナビに一本化した(以前はサブページ上部に「ホームへ戻る」とページ切替タブが
    あり、下部ナビ・ホームの「メニュー」と同じ行き先が重複して各ページの先頭を占有していた)。"""

    def test_top_level_pages_have_no_duplicate_navigation_at_the_top(self):
        pages = (
            dashboard_page_service.render_life_page([], dashboard_path="/dashboard/"),
            dashboard_page_service.render_watch_page(pd.DataFrame(), dashboard_path="/dashboard/", snapshot_url_prefix="/s"),
        )
        for html in pages:
            assert "ホームへ戻る" not in html and "page-tabs" not in html and 'class="back-link"' not in html
            assert 'class="bottom-nav"' in html

    def test_back_link_points_to_the_parent_page(self):
        html = dashboard_page_service._back_link("/dashboard/", "life", "くらし")
        assert 'href="/dashboard/life"' in html and "← くらしへ戻る" in html

    def test_life_page_does_not_repeat_its_title_as_a_group_heading(self):
        html = dashboard_page_service.render_life_page([], dashboard_path="/dashboard/")
        assert 'class="group-title"' not in html


class TestMergeOpenCloseEvents:
    """開閉センサーの「open」の直後(60秒以内)の「close」を、開いた時刻の1行にまとめる。"""

    @staticmethod
    def _df(rows):
        return pd.DataFrame(
            rows, columns=["timestamp", "device_id", "contact_state", "movement_state"]
        )

    def _merge(self, rows):
        return dashboard_page_service.merge_open_close_events(self._df(rows))

    def test_open_then_close_within_a_minute_becomes_one_row_at_open_time(self):
        out = self._merge([
            (_jst(2026, 10, 2, 6, 24, 12), "door", "close", None),
            (_jst(2026, 10, 2, 6, 24, 0), "door", "open", None),
        ])
        assert len(out) == 1
        row = out.iloc[0]
        assert row["timestamp"] == _jst(2026, 10, 2, 6, 24, 0)
        assert row["contact_state"] == "開 → 閉（12秒）"

    def test_exactly_60_seconds_is_merged(self):
        out = self._merge([
            (_jst(2026, 10, 2, 6, 25, 0), "door", "close", None),
            (_jst(2026, 10, 2, 6, 24, 0), "door", "open", None),
        ])
        assert list(out["contact_state"]) == ["開 → 閉（60秒）"]

    def test_over_60_seconds_is_not_merged(self):
        out = self._merge([
            (_jst(2026, 10, 2, 6, 25, 1), "door", "close", None),
            (_jst(2026, 10, 2, 6, 24, 0), "door", "open", None),
        ])
        assert list(out["contact_state"]) == ["close", "open"]

    def test_close_then_open_is_not_merged(self):
        out = self._merge([
            (_jst(2026, 10, 2, 6, 24, 10), "door", "open", None),
            (_jst(2026, 10, 2, 6, 24, 0), "door", "close", None),
        ])
        assert list(out["contact_state"]) == ["open", "close"]

    def test_timeoutnotclose_and_detected_are_left_alone(self):
        out = self._merge([
            (_jst(2026, 10, 2, 6, 24, 30), "door", "close", None),
            (_jst(2026, 10, 2, 6, 24, 20), "door", "timeoutnotclose", None),
            (_jst(2026, 10, 2, 6, 24, 10), "pir", "detected", None),
            (_jst(2026, 10, 2, 6, 24, 0), "door", "open", None),
        ])
        assert len(out) == 4

    def test_other_device_in_between_does_not_block_merge(self):
        out = self._merge([
            (_jst(2026, 10, 2, 6, 24, 20), "door", "close", None),
            (_jst(2026, 10, 2, 6, 24, 10), "window", "open", None),
            (_jst(2026, 10, 2, 6, 24, 0), "door", "open", None),
        ])
        by_device = {r["device_id"]: r["contact_state"] for _, r in out.iterrows()}
        assert by_device == {"door": "開 → 閉（20秒）", "window": "open"}

    def test_pairs_of_different_devices_are_not_mixed(self):
        """door が open、window が close でも、別機器同士はまとめない。"""
        out = self._merge([
            (_jst(2026, 10, 2, 6, 24, 10), "window", "close", None),
            (_jst(2026, 10, 2, 6, 24, 0), "door", "open", None),
        ])
        assert len(out) == 2

    def test_multiple_visits_are_merged_independently_and_sorted_newest_first(self):
        out = self._merge([
            (_jst(2026, 10, 2, 9, 0, 5), "door", "close", None),
            (_jst(2026, 10, 2, 9, 0, 0), "door", "open", None),
            (_jst(2026, 10, 2, 6, 24, 30), "door", "close", None),
            (_jst(2026, 10, 2, 6, 24, 0), "door", "open", None),
        ])
        assert list(out["contact_state"]) == ["開 → 閉（5秒）", "開 → 閉（30秒）"]
        assert list(out["timestamp"]) == [_jst(2026, 10, 2, 9, 0, 0), _jst(2026, 10, 2, 6, 24, 0)]

    def test_rows_with_movement_state_are_not_merged(self):
        out = self._merge([
            (_jst(2026, 10, 2, 6, 24, 10), "door", "close", "detected"),
            (_jst(2026, 10, 2, 6, 24, 0), "door", "open", None),
        ])
        assert len(out) == 2

    def test_case_and_whitespace_insensitive(self):
        out = self._merge([
            (_jst(2026, 10, 2, 6, 24, 10), "door", " CLOSE ", None),
            (_jst(2026, 10, 2, 6, 24, 0), "door", "Open", None),
        ])
        assert list(out["contact_state"]) == ["開 → 閉（10秒）"]

    def test_non_datetime_timestamp_or_missing_columns_are_returned_unchanged(self):
        df = pd.DataFrame({"timestamp": [2, 1], "device_id": ["d", "d"], "contact_state": ["close", "open"]})
        assert dashboard_page_service.merge_open_close_events(df) is df
        assert dashboard_page_service.merge_open_close_events(pd.DataFrame()).empty
        no_device = pd.DataFrame({"timestamp": [_jst(2026, 10, 2, 6, 24, 10), _jst(2026, 10, 2, 6, 24, 0)],
                                  "contact_state": ["close", "open"]})
        assert dashboard_page_service.merge_open_close_events(no_device) is no_device

    def test_does_not_modify_the_input_dataframe(self):
        df = self._df([
            (_jst(2026, 10, 2, 6, 24, 12), "door", "close", None),
            (_jst(2026, 10, 2, 6, 24, 0), "door", "open", None),
        ])
        before = df.copy()
        dashboard_page_service.merge_open_close_events(df)
        pd.testing.assert_frame_equal(df, before)


class TestWatchPageMergesOpenClose:
    def test_watch_page_shows_one_row_for_open_close_pair(self, monkeypatch):
        monkeypatch.setattr(config, "CAMERAS", [])
        df_sensor = pd.DataFrame({
            "location": ["高砂", "高砂"],
            "device_id": ["door", "door"],
            "timestamp": [_jst(2026, 10, 2, 6, 24, 12), _jst(2026, 10, 2, 6, 24, 0)],
            "friendly_name": ["玄関ドア", "玄関ドア"],
            "contact_state": ["close", "open"],
        })
        html = dashboard_page_service.render_watch_detail_page("takasago", df_sensor, dashboard_path="/dashboard/")
        takasago = html.split('id="takasago-log"', 1)[1].split("📋 ログ", 1)[1]
        assert takasago.count("玄関ドア") == 1
        assert "開 → 閉（12秒）" in takasago


class TestSensorStateChangeLog:
    """見守りページのセンサーログを「開閉/動体の状態変化」だけに絞る(ノイズ軽減)。"""

    @staticmethod
    def _df(rows):
        return pd.DataFrame(
            rows, columns=["timestamp", "device_id", "contact_state", "movement_state"]
        )

    def test_drops_meter_and_power_rows_without_contact_or_movement_state(self):
        df = self._df([
            (_jst(2026, 10, 2, 10, 5), "meter", None, None),
            (_jst(2026, 10, 2, 10, 0), "door", "open", None),
            (_jst(2026, 10, 2, 9, 55), "plug", None, None),
        ])
        out = dashboard_page_service.sensor_state_change_log(df)
        assert list(out["device_id"]) == ["door"]

    def test_collapses_consecutive_identical_states_per_device(self):
        df = self._df([
            (_jst(2026, 10, 2, 10, 20), "door", "closed", None),
            (_jst(2026, 10, 2, 10, 15), "door", "open", None),
            (_jst(2026, 10, 2, 10, 10), "door", "open", None),
            (_jst(2026, 10, 2, 10, 5), "door", "open", None),
        ])
        out = dashboard_page_service.sensor_state_change_log(df)
        # 最初のopen(10:05)と、open->closedの変化(10:20)だけが残り、新しい順に並ぶ
        assert list(out["timestamp"]) == [_jst(2026, 10, 2, 10, 20), _jst(2026, 10, 2, 10, 5)]

    def test_presence_sensor_keeps_only_detection_starts(self):
        """人感センサーは「検知した」行だけ残す(not_detectedは出さない)。"""
        df = self._df([
            (_jst(2026, 10, 2, 10, 4), "pir", "not_detected", None),
            (_jst(2026, 10, 2, 10, 3), "pir", "detected", None),
            (_jst(2026, 10, 2, 10, 2), "pir", "not_detected", None),
            (_jst(2026, 10, 2, 10, 1), "pir", "detected", None),
        ])
        out = dashboard_page_service.sensor_state_change_log(df)
        assert list(out["contact_state"]) == ["detected", "detected"]
        assert list(out["timestamp"]) == [_jst(2026, 10, 2, 10, 3), _jst(2026, 10, 2, 10, 1)]

    def test_repeated_detections_are_still_collapsed(self):
        """連続する同じ`detected`は従来どおり最初の1行だけ(間に not_detected が無い場合)。"""
        df = self._df([
            (_jst(2026, 10, 2, 10, 3), "pir", "detected", None),
            (_jst(2026, 10, 2, 10, 2), "pir", "detected", None),
            (_jst(2026, 10, 2, 10, 1), "pir", "detected", None),
        ])
        out = dashboard_page_service.sensor_state_change_log(df)
        assert list(out["timestamp"]) == [_jst(2026, 10, 2, 10, 1)]

    def test_not_detected_matching_is_case_and_space_insensitive(self):
        df = self._df([
            (_jst(2026, 10, 2, 10, 2), "pir", " NOT_DETECTED ", None),
            (_jst(2026, 10, 2, 10, 1), "pir", "detected", None),
        ])
        out = dashboard_page_service.sensor_state_change_log(df)
        assert list(out["contact_state"]) == ["detected"]

    def test_door_and_camera_states_are_unaffected_by_the_presence_rule(self):
        df = self._df([
            (_jst(2026, 10, 2, 10, 3), "door", "close", None),
            (_jst(2026, 10, 2, 10, 2), "door", "open", None),
            (_jst(2026, 10, 2, 10, 1), "cam", None, "OFF"),
        ])
        out = dashboard_page_service.sensor_state_change_log(df)
        assert set(out["device_id"]) == {"door", "cam"} and len(out) == 3

    def test_presence_rule_applies_even_without_a_device_column(self):
        df = pd.DataFrame({"timestamp": [2, 1], "contact_state": ["not_detected", "detected"]})
        out = dashboard_page_service.sensor_state_change_log(df)
        assert list(out["contact_state"]) == ["detected"]

    def test_devices_are_compared_independently(self):
        df = self._df([
            (_jst(2026, 10, 2, 10, 10), "a", "open", None),
            (_jst(2026, 10, 2, 10, 5), "b", "open", None),
        ])
        out = dashboard_page_service.sensor_state_change_log(df)
        assert set(out["device_id"]) == {"a", "b"}

    def test_empty_or_missing_columns_returns_empty(self):
        assert dashboard_page_service.sensor_state_change_log(pd.DataFrame()).empty
        assert dashboard_page_service.sensor_state_change_log(
            pd.DataFrame({"timestamp": [1], "device_id": ["x"]})
        ).empty
        # device_id/friendly_nameが無くても状態のある行は残る(重複除去だけ行わない)
        no_device = pd.DataFrame({"timestamp": [2, 1], "contact_state": ["open", "open"]})
        assert len(dashboard_page_service.sensor_state_change_log(no_device)) == 2

    def test_watch_page_hides_periodic_meter_rows(self):
        df = pd.DataFrame({
            "timestamp": [_jst(2026, 10, 2, 10, 5), _jst(2026, 10, 2, 10, 0)],
            "device_id": ["meter", "door"],
            "friendly_name": ["洗面所温湿度計", "玄関ドア"],
            "location": ["高砂", "高砂"],
            "contact_state": [None, "open"],
            "movement_state": [None, None],
        })
        html = dashboard_page_service.render_watch_detail_page("takasago", df, dashboard_path="/dashboard/")
        assert "玄関ドア" in html
        assert "洗面所温湿度計" not in html


class TestActivityHeatmap:
    """見守りページの「1日の活動ヒートマップ」(機器×0〜23時)。"""

    @staticmethod
    def _df(times, name="玄関センサー"):
        return pd.DataFrame({
            "timestamp": times,
            "friendly_name": [name] * len(times),
            "device_id": ["d1"] * len(times),
            "contact_state": ["detected"] * len(times),
        })

    def test_counts_per_hour_for_the_given_day_only(self):
        df = self._df([
            _jst(2026, 10, 2, 6, 5), _jst(2026, 10, 2, 6, 40), _jst(2026, 10, 2, 23, 59),
            _jst(2026, 10, 1, 6, 0), _jst(2026, 10, 3, 0, 0),  # 別の日は数えない
        ])
        counts = dashboard_page_service.hourly_activity_counts(df, date(2026, 10, 2))
        assert counts["玄関センサー"][6] == 2
        assert counts["玄関センサー"][23] == 1
        assert sum(counts["玄関センサー"]) == 3

    def test_empty_or_missing_columns_returns_empty(self):
        day = date(2026, 10, 2)
        assert dashboard_page_service.hourly_activity_counts(pd.DataFrame(), day) == {}
        assert dashboard_page_service.hourly_activity_counts(pd.DataFrame({"timestamp": []}), day) == {}

    @pytest.mark.parametrize("count,level", [(0, 0), (1, 1), (2, 1), (3, 2), (9, 2), (10, 3), (50, 3)])
    def test_level_thresholds(self, count, level):
        assert dashboard_page_service._heatmap_level(count) == level

    def test_render_marks_levels_and_future_hours_today(self):
        times = [_jst(2026, 10, 2, 8, m) for m in range(12)] + [_jst(2026, 10, 2, 9, 0)]
        html = dashboard_page_service._render_activity_heatmap(
            self._df(times), date(2026, 10, 2), _jst(2026, 10, 2, 10, 30)
        )
        assert "8時台: 12回" in html and 'hm-3' in html
        assert "9時台: 1回" in html and 'hm-1' in html
        assert "7時台: 動きなし" in html
        assert "11時台: まだ先です" in html  # 現在(10時台)より先
        assert "10時台: 動きなし" in html  # 現在の時間帯は未来扱いにしない

    def test_past_day_has_no_future_cells(self):
        html = dashboard_page_service._render_activity_heatmap(
            self._df([_jst(2026, 10, 1, 8, 0)]), date(2026, 10, 1), _jst(2026, 10, 2, 10, 0)
        )
        assert "まだ先です" not in html

    def test_empty_day_shows_note(self):
        html = dashboard_page_service._render_activity_heatmap(
            self._df([_jst(2026, 10, 1, 8, 0)]), date(2026, 10, 2), _jst(2026, 10, 2, 10, 0)
        )
        assert "この日の動きの記録はありません" in html

    def test_watch_page_renders_heatmap_for_selected_date(self, monkeypatch):
        monkeypatch.setattr(config, "CAMERAS", [])
        df_sensor = pd.DataFrame({
            "location": ["高砂"],
            "device_id": ["pir"],
            "timestamp": [_jst(2026, 10, 2, 7, 10)],
            "friendly_name": ["廊下の人感"],
            "contact_state": ["detected"],
        })
        takasago = dashboard_page_service.render_watch_detail_page(
            "takasago", df_sensor, dashboard_path="/dashboard/", selected_date=date(2026, 10, 2),
        )
        assert 'class="heatmap"' in takasago and "7時台: 1回" in takasago
        itami = dashboard_page_service.render_watch_detail_page(
            "itami", df_sensor, dashboard_path="/dashboard/", selected_date=date(2026, 10, 2),
        )
        assert "この日の動きの記録はありません" in itami

    def test_watch_page_heatmap_uses_df_heatmap_when_given(self, monkeypatch):
        """キャッシュ由来の df_sensor に今日の早い時間帯が無くても、df_heatmap(今日の全件)で集計する。"""
        monkeypatch.setattr(config, "CAMERAS", [])
        monkeypatch.setattr(
            dashboard_page_service.home_status_service, "get_now_jst", lambda: _jst(2026, 10, 2, 12, 0)
        )
        cols = {"location": ["高砂"], "device_id": ["pir"], "friendly_name": ["廊下の人感"], "contact_state": ["detected"]}
        df_sensor = pd.DataFrame({**cols, "timestamp": [_jst(2026, 10, 2, 11, 0)]})
        df_heatmap = pd.DataFrame({
            "location": ["高砂"] * 3, "device_id": ["pir"] * 3, "friendly_name": ["廊下の人感"] * 3,
            "contact_state": ["detected", "not_detected", "detected"],
            "timestamp": [_jst(2026, 10, 2, 1, 0), _jst(2026, 10, 2, 2, 0), _jst(2026, 10, 2, 11, 0)],
        })
        takasago = dashboard_page_service.render_watch_detail_page(
            "takasago", df_sensor, dashboard_path="/dashboard/", df_heatmap=df_heatmap,
        )
        assert "1時台: 1回" in takasago and "11時台: 1回" in takasago


class TestHeatmapTapToHourDetail:
    """ヒートマップ: 防犯の追加・ホームへの集約・マスのタップで時間帯の詳細ログ。"""

    DAY = date(2026, 10, 2)

    @staticmethod
    def _sensor_df():
        rows = [
            # (location, device_id, friendly_name, contact_state, movement_state, timestamp)
            ("高砂", "pir", "廊下の人感", "detected", None, _jst(2026, 10, 2, 7, 10)),
            ("高砂", "pir", "廊下の人感", "not_detected", None, _jst(2026, 10, 2, 7, 12)),
            ("高砂", "pir", "廊下の人感", "detected", None, _jst(2026, 10, 2, 7, 40)),
            ("伊丹", "door", "玄関ドア", "open", None, _jst(2026, 10, 2, 9, 0)),
            ("伊丹", "cam1", "駐車場カメラ", None, "ON", _jst(2026, 10, 2, 9, 30)),
        ]
        df = pd.DataFrame(rows, columns=["location", "device_id", "friendly_name", "contact_state", "movement_state", "timestamp"])
        df["device_type"] = ["Hub" if d != "cam1" else dashboard_page_service.home_status_service.CAMERA_DEVICE_TYPE for d in df["device_id"]]
        return df

    @pytest.fixture(autouse=True)
    def _no_cameras(self, monkeypatch):
        monkeypatch.setattr(config, "CAMERAS", [])
        monkeypatch.setattr(
            dashboard_page_service.home_status_service, "get_now_jst", lambda: _jst(2026, 10, 2, 12, 0)
        )

    def _watch(self, src="security", **kwargs):
        return dashboard_page_service.render_watch_detail_page(
            src, self._sensor_df(), dashboard_path="/dashboard/", selected_date=self.DAY, **kwargs,
        )

    def test_parsers_reject_invalid_values(self):
        assert dashboard_page_service.parse_log_hour("7") == 7
        for bad in (None, "", "24", "-1", "abc"):
            assert dashboard_page_service.parse_log_hour(bad) is None
        assert dashboard_page_service.parse_log_source("itami") == "itami"
        assert dashboard_page_service.parse_log_source("evil") is None

    def test_watch_page_has_security_heatmap_and_links_only_for_active_cells(self):
        html = self._watch()
        security = html.split('id="security-log"', 1)[1]
        assert 'class="heatmap"' in security
        assert "9時台: 1回" in security
        # 件数のあるマスだけがリンク。動きなしのマスはリンクにしない
        assert 'href="/dashboard/watch/security?date=2026-10-02&amp;hour=9&amp;hdev=cam1#hour-log"' in security
        assert security.count("<a class=\"heatmap-cell") == 1

    def test_hour_detail_lists_only_that_hour_for_that_source(self):
        html = self._watch("takasago", hour=7)
        detail = html.split('id="hour-log"', 1)[1].split('id="takasago-log"', 1)[0]
        assert "10/02 7時台のログ" in detail
        assert "廊下の人感" in detail and "玄関ドア" not in detail
        assert "2件" in detail  # detected が2回(not_detected は除外済み)
        assert "前の時間" in detail and "次の時間" in detail and "閉じる" in detail

    def test_hour_detail_can_filter_by_device(self):
        html = self._watch("itami", hour=9, hour_device="door")
        detail = html.split('id="hour-log"', 1)[1].split('id="itami-log"', 1)[0]
        assert "玄関ドア" in detail and "駐車場カメラ" not in detail

    def test_hour_detail_edges_have_no_out_of_range_neighbors(self):
        html = self._watch("security", hour=0)
        detail = html.split('id="hour-log"', 1)[1].split('id="security-log"', 1)[0]
        assert "前の時間" not in detail and "次の時間" in detail
        assert "この時間のログはありません" in detail

    def test_no_detail_without_hour(self):
        assert 'id="hour-log"' not in self._watch("takasago")
        assert 'id="hour-log"' not in self._watch()

    def test_hour_detail_close_link_returns_to_the_same_detail_page(self):
        html = self._watch("takasago", hour=7)
        assert 'href="/dashboard/watch/takasago?date=2026-10-02#takasago-log">閉じる' in html

    def test_today_heatmaps_aggregate_three_rows_and_link_to_the_details(self):
        html = dashboard_page_service.render_home_activity_heatmaps(
            self._sensor_df(), _jst(2026, 10, 2, 12, 0), dashboard_path="/dashboard/"
        )
        assert "今日の動き" in html
        for label in ("防犯", "高砂", "伊丹"):
            assert label in html
        assert html.count('class="heatmap-row"') == 3
        assert 'href="/dashboard/watch/takasago?date=2026-10-02&amp;hour=7#hour-log"' in html

    def test_home_heatmaps_render_even_with_no_data(self):
        html = dashboard_page_service.render_home_activity_heatmaps(
            pd.DataFrame(), _jst(2026, 10, 2, 12, 0), dashboard_path="/dashboard/"
        )
        assert html.count('class="heatmap-row"') == 3
        assert "<a class=\"heatmap-cell" not in html
