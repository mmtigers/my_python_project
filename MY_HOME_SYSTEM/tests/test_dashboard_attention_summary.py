# MY_HOME_SYSTEM/tests/test_dashboard_attention_summary.py
"""ホームとシステムの冒頭サマリー(「確認が必要です」)と、外部アプリの稼働表示の回帰テスト。

- #1223: システム冒頭が赤のカード(NASの応答なし・メモリ不足・アプリ停止)を数えず「✅ すべて正常です」と
  出していた。ホームは定期チェックが止まっていても何も出さなかった。
- #1240: 接続できない・時間切れだけで外部アプリを「停止中」(赤)にしていた。
- #1246: ホームのサマリーがアプリの「停止中」を数えず「すべて正常です」と出ていた。
"""
import os
import sys
from datetime import datetime, timedelta

import pandas as pd
import pytest
import pytz

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services import dashboard_page_service, home_status_service

JST = pytz.timezone("Asia/Tokyo")
NOW = JST.localize(datetime(2026, 12, 19, 12, 0, 0))
DASH = "/dashboard/"
ALL_APPS_UP = {"quest": True, "asa_note": True, "yoru_note": True}


def _fresh_sensor() -> pd.DataFrame:
    """電気・環境の見守りが直近に更新されている材料(最終更新の行を赤にしない)。"""
    return pd.DataFrame([{
        "timestamp": NOW - timedelta(minutes=5),
        "device_type": "Meter", "device_id": "m1", "device_name": "温湿度計",
    }])


def _nas(ping: str = "OK") -> pd.Series:
    return pd.Series({"timestamp": NOW - timedelta(minutes=3), "status_ping": ping,
                      "used_gb": 1.0, "free_gb": 9.0, "total_gb": 10.0, "percent": 10.0})


def _health(*, stale=False, anomalies=()):
    return {"checked_at": NOW, "stale": stale, "history": [],
            "anomalies": [{"key": k, "label": home_status_service.HEALTH_CHECK_LABELS[k], "text": "x"} for k in anomalies]}


def _materials(*, nas_ping="OK", memory_percent=10.0, link_health=None, health=None):
    """ホームとシステムの両方のサマリーを、同じ材料から作る。"""
    df = _fresh_sensor()
    nas = _nas(nas_ping)
    memory = {"percent": memory_percent}
    cards = home_status_service.build_status_cards(NOW, df, nas, memory, 1000)
    rows = dashboard_page_service.build_freshness_rows(df, nas, memory, NOW)
    health = health if health is not None else _health()
    sys_cards = dashboard_page_service.build_sys_cards(
        cards, rows, health=health, link_health=link_health if link_health is not None else ALL_APPS_UP
    )
    home_alerts = home_status_service.build_home_alerts(cards, dashboard_path=DASH, health=health)
    sys_alerts = home_status_service.build_attention_alerts(sys_cards, dashboard_path=DASH)
    sys_html = dashboard_page_service.render_sys_page(sys_cards, rows, dashboard_path=DASH, health=health)
    return home_alerts, sys_alerts, sys_html, sys_cards


class TestSysSummaryCountsRedCards:
    def test_all_green_is_all_normal(self):
        _, sys_alerts, html, sys_cards = _materials()
        assert sys_alerts == []
        assert "✅ すべて正常です" in html
        assert not any(c.theme == "theme-red" for c in sys_cards)

    def test_nas_not_responding(self):
        home, sys_alerts, html, _ = _materials(nas_ping="NG")
        assert "⚠️ 1件、確認が必要です" in html
        assert [a.text for a in sys_alerts] == ["NAS: 応答なし"]
        assert 'href="/dashboard/sys/nas"' in html.split("home-summary", 1)[1].split("</div>", 1)[0]

    def test_memory_shortage(self):
        _, sys_alerts, html, _ = _materials(memory_percent=home_status_service.SERVER_MEMORY_ALERT_PERCENT + 5)
        assert "⚠️ 1件、確認が必要です" in html
        assert [a.text for a in sys_alerts] == ["サーバー: メモリ不足"]

    def test_app_stopped(self):
        _, sys_alerts, html, _ = _materials(link_health={**ALL_APPS_UP, "asa_note": False})
        assert "⚠️ 1件、確認が必要です" in html
        assert [a.text for a in sys_alerts] == ["アプリ: 1件停止"]
        assert sys_alerts[0].href == "/dashboard/sys/apps"

    def test_count_matches_the_number_of_red_cards(self):
        _, sys_alerts, html, sys_cards = _materials(
            nas_ping="NG", memory_percent=95, link_health={**ALL_APPS_UP, "quest": False},
            health=_health(anomalies=("disk",)),
        )
        red = [c for c in sys_cards if c.theme == "theme-red"]
        assert len(sys_alerts) == len(red) == 4
        assert f"⚠️ {len(red)}件、確認が必要です" in html

    def test_server_without_response_is_still_counted(self):
        """「🖥️ サーバー」カードは応答が取れないと灰(分からない)なので、「⚡ データの更新」側で数える。"""
        df = _fresh_sensor()
        rows = dashboard_page_service.build_freshness_rows(df, _nas(), None, NOW)
        cards = home_status_service.build_status_cards(NOW, df, _nas(), None, 1000)
        sys_cards = dashboard_page_service.build_sys_cards(cards, rows, health=_health(), link_health=ALL_APPS_UP)
        alerts = home_status_service.build_attention_alerts(sys_cards, dashboard_path=DASH)
        assert [a.text for a in alerts] == ["データの更新: 1件停止"]


class TestHomeShowsStoppedHealthCheck:
    def test_stale_health_check_is_one_item_linking_to_the_health_page(self):
        alerts = home_status_service.build_home_alerts([], dashboard_path=DASH, health=_health(stale=True))
        assert [a.text for a in alerts] == ["定期チェックが止まっています"]
        assert alerts[0].href == "/dashboard/sys/health"
        assert "定期チェックが止まっています" in home_status_service.render_home_alerts_html(alerts)

    def test_yellow_and_gray_are_still_not_counted(self):
        """黄・灰をホームのサマリーに数えない方針(過去の要望)は変えない。"""
        cards = [home_status_service.StatusCard("a", "🟡 静か", "theme-yellow"),
                 home_status_service.StatusCard("b", "⚪ データなし", "theme-gray")]
        assert home_status_service.build_home_alerts(cards, dashboard_path=DASH, health=_health()) == []


class TestHomeCountsStoppedApps:
    """#1246: アプリのタイルの「停止中」(赤)だけをホームのサマリーに数える。"""

    def _tiles(self, link_health):
        return [t for t in home_status_service.build_service_cards(
            [], link_health=link_health, quest_path="/quest",
            asa_note_url="https://a.example/", yoru_note_url="https://y.example/") if t.new_tab]

    def test_stopped_app_is_one_item_linking_to_the_apps_page(self):
        tiles = self._tiles({**ALL_APPS_UP, "quest": False})
        alerts = home_status_service.build_home_alerts([], dashboard_path=DASH, health=_health(), app_tiles=tiles)
        assert [(a.text, a.href) for a in alerts] == [("ファミクエ: 停止中", "/dashboard/sys/apps")]

    def test_unreachable_and_healthy_apps_are_not_counted(self):
        unreachable = home_status_service.LINK_UNREACHABLE
        tiles = self._tiles({"quest": True, "asa_note": unreachable, "yoru_note": unreachable})
        assert home_status_service.build_home_alerts([], dashboard_path=DASH, health=_health(), app_tiles=tiles) == []

    def test_other_cards_still_count_only_red(self):
        """黄・灰のカードを数えない方針はそのまま。アプリの停止だけが加わる。"""
        cards = [home_status_service.StatusCard("a", "🟡 静か", "theme-yellow")]
        tiles = self._tiles({**ALL_APPS_UP, "asa_note": False, "yoru_note": False})
        alerts = home_status_service.build_home_alerts(cards, dashboard_path=DASH, health=_health(), app_tiles=tiles)
        assert [a.text for a in alerts] == ["あさノート: 停止中", "よるノート: 停止中"]


# ホームとシステムの両方に出る「家の状態に関わる赤」の行き先。
_HOUSE_HREFS = {"/dashboard/sys/server", "/dashboard/sys/nas", "/dashboard/sys/health"}


class TestHomeAndSysAgree:
    @pytest.mark.parametrize("kwargs", [
        {},
        {"nas_ping": "NG"},
        {"memory_percent": 95},
        {"health": _health(stale=True)},
        {"nas_ping": "NG", "memory_percent": 95, "health": _health(anomalies=("nas",))},
    ])
    def test_house_related_red_counts_match(self, kwargs):
        home, sys_alerts, _, _ = _materials(**kwargs)
        assert (sum(a.href in _HOUSE_HREFS for a in home)
                == sum(a.href in _HOUSE_HREFS for a in sys_alerts))


class TestAppsUnreachableIsNotStopped:
    def test_tile_shows_cannot_confirm(self):
        assert home_status_service.get_app_tile_status(home_status_service.LINK_UNREACHABLE) == (
            "⚪ 確認できません", "theme-gray")
        assert home_status_service.get_app_tile_status(False) == ("🔴 停止中", "theme-red")

    def test_apps_card_follows_the_same_distinction(self):
        unreachable = home_status_service.LINK_UNREACHABLE
        val, theme, sub = dashboard_page_service._apps_card_status(
            {"quest": True, "asa_note": unreachable, "yoru_note": True})
        assert (val, theme) == ("⚪ 1件 確認できません", "theme-gray") and sub == "あさノート"
        val, theme, sub = dashboard_page_service._apps_card_status(
            {"quest": True, "asa_note": unreachable, "yoru_note": unreachable})
        assert theme == "theme-gray" and "インターネットにつながっていない可能性" in sub
        val, theme, _ = dashboard_page_service._apps_card_status(
            {"quest": True, "asa_note": False, "yoru_note": unreachable})
        assert (val, theme) == ("🔴 1件停止", "theme-red")

    def test_unreachable_apps_do_not_raise_the_sys_summary(self):
        unreachable = home_status_service.LINK_UNREACHABLE
        _, sys_alerts, html, _ = _materials(link_health={**ALL_APPS_UP, "asa_note": unreachable})
        assert sys_alerts == [] and "✅ すべて正常です" in html

    def test_app_link_shows_cannot_confirm(self):
        html = dashboard_page_service._render_external_link("https://a.example", "📝 あさノート",
                                                            home_status_service.LINK_UNREACHABLE)
        assert "確認できません" in html and "稼働中" not in html and "停止中" not in html

    def test_failed_check_outside_the_budget_is_unreachable(self):
        """チェック自体が例外で取れなかった(None)ときも停止中にはしない。"""
        assert home_status_service._health_flag(None) == home_status_service.LINK_UNREACHABLE
        assert home_status_service._health_flag(False) is False
        assert home_status_service._health_flag(True) is True
