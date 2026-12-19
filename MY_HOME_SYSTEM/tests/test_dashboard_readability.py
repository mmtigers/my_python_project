# MY_HOME_SYSTEM/tests/test_dashboard_readability.py
"""ダッシュボードの読みやすさ・色と表記の一貫性の回帰テスト。

- #1226: 小さすぎる文字(0.65〜0.68rem・SVGの8px)と、対比の足りない文字色(`--faint`)が多かった。
- #1227: 青・灰の意味が画面ごとに違い、状態の色が入口のカードにも使われていた。
- #1228: 「1h」と「5時間」、「12,345 円」「12,345円」「¥12,345」、「NAS」「保存装置(NAS)」が混在していた。
- #1229: 別のアプリへ移るリンクが、ダッシュボード内の移動と見分けられなかった。
- #1230: カードの色と判定の基準を確かめる手段が無かった。
"""
import os
import re
import sys
from datetime import datetime, timedelta

import pandas as pd
import pytest
import pytz

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services import dashboard_page_service, home_status_service, power_page_service
from services.parking_record_service import CarSummary

JST = pytz.timezone("Asia/Tokyo")
NOW = JST.localize(datetime(2026, 12, 19, 12, 0, 0))
CSS_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "dashboard", "dashboard.css")
ROOT_PX = 16.0


def _css() -> str:
    with open(CSS_PATH, encoding="utf-8") as f:
        return f.read()


# === #1226: 文字の大きさと色の対比 ===

# SVGグラフの文字(viewBoxの単位。スマホ幅でも viewBox より狭く描かれないので、この値が実際の最小px)。
_SVG_LABEL_SELECTORS = (".nas-chart-label", ".bar-label")
_MIN_TEXT_REM = 0.7
_MIN_SVG_PX = 10.0


def _font_sizes(css: str):
    """(セレクタの先頭, font-size の値)を順に返す。"""
    for match in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
        selector = match.group(1).strip().splitlines()[-1].strip()
        for size in re.findall(r"font-size:\s*([0-9.]+(?:rem|px|em))", match.group(2)):
            yield selector, size


@pytest.mark.parametrize("css", [_css(), home_status_service.STATUS_CARD_CSS], ids=["dashboard.css", "STATUS_CARD_CSS"])
def test_no_text_smaller_than_the_minimum(css):
    too_small = []
    for selector, size in _font_sizes(css):
        value = float(re.match(r"[0-9.]+", size).group())
        if size.endswith("rem"):
            if value < _MIN_TEXT_REM:
                too_small.append((selector, size))
        elif size.endswith("px"):
            minimum = _MIN_SVG_PX if selector.startswith(_SVG_LABEL_SELECTORS) else _MIN_TEXT_REM * ROOT_PX
            if value < minimum:
                too_small.append((selector, size))
    assert too_small == []


def _tokens(block: str) -> dict[str, str]:
    return dict(re.findall(r"--([a-z0-9-]+):\s*(#[0-9a-fA-F]{6})", block))


def _themes() -> dict[str, dict[str, str]]:
    css = _css()
    light = css[css.index(":root {"):css.index("@media (prefers-color-scheme: dark)")]
    dark_start = css.index(':root[data-theme="dark"] {')
    dark = css[dark_start:css.index("}", dark_start)]
    return {"light": _tokens(light), "dark": _tokens(dark)}


def _luminance(hex_color: str) -> float:
    def channel(c: int) -> float:
        v = c / 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def _contrast(a: str, b: str) -> float:
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


# 文字に使う色と、その文字が載る背景。
_TEXT_PAIRS = [
    ("text", "bg"), ("text", "surface"), ("text", "surface-2"),
    ("muted", "bg"), ("muted", "surface"), ("muted", "surface-2"),
    ("muted", "ok-bg"), ("muted", "warn-bg"), ("muted", "bad-bg"), ("muted", "accent-soft"), ("muted", "neutral-bg"),
    ("ok", "ok-bg"), ("warn", "warn-bg"), ("bad", "bad-bg"), ("accent", "accent-soft"), ("accent", "surface"),
    ("neutral", "neutral-bg"),
]


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_text_colors_have_enough_contrast(theme):
    tokens = _themes()[theme]
    low = [(fg, bg, round(_contrast(tokens[fg], tokens[bg]), 2)) for fg, bg in _TEXT_PAIRS
           if _contrast(tokens[fg], tokens[bg]) < 4.5]
    assert low == []


def test_faint_is_not_used_for_text():
    """`--faint` は明るい表示で背景との対比が3:1前後しかないので、罫線・枠・軸線にだけ使う。"""
    css = _css() + home_status_service.STATUS_CARD_CSS
    assert not re.search(r"(?<![-\w])color:\s*var\(--faint\)", css)
    assert not re.search(r"fill:\s*var\(--faint\)", css)


# === #1227: 色の意味 ===

class TestCardColorMeaning:
    def test_meanings_are_defined_once_for_every_state_color(self):
        themes = [t for t, _, _ in home_status_service.CARD_THEME_MEANINGS]
        assert themes == ["theme-green", "theme-yellow", "theme-red", "theme-blue", "theme-gray"]

    def test_entry_cards_do_not_use_state_colors(self):
        cards = dashboard_page_service.build_sys_cards([], [], health=None, link_health=None)
        by_title = {c.title: c for c in cards}
        for title in ("📦 バックアップ", "🛠️ 管理者向け"):
            assert by_title[title].theme == home_status_service.NAV_CARD_THEME
            assert not by_title[title].theme.startswith("theme-")

    def _climate(self, minutes_ago, temp, humidity=50.0):
        # 拠点は機器名の先頭(「伊丹_」)で決まる(`climate_location`)
        return pd.DataFrame([{
            "timestamp": pd.Timestamp(NOW - timedelta(minutes=minutes_ago)), "device_type": "Meter",
            "device_id": "remo-a", "device_name": "伊丹_Remo", "temperature_celsius": temp, "humidity_percent": humidity,
        }])

    @pytest.mark.parametrize("temp,word", [(14.0, "寒い"), (31.0, "暑い")])
    def test_cold_and_hot_are_written_not_only_colored(self, temp, word):
        df = self._climate(3, temp)
        sub = home_status_service.describe_climate(df, "伊丹", NOW)
        assert sub is not None and word in sub

    def test_cold_is_no_longer_the_information_blue(self):
        assert home_status_service.get_climate_status(self._climate(3, 14.0), "伊丹", NOW)[1] == "theme-yellow"

    def test_stopped_and_no_data_look_different(self):
        stale_car = CarSummary(state="present", since=None,
                               last_observed_at=NOW.replace(tzinfo=None) - timedelta(minutes=60), trips_today=0)
        stopped = home_status_service.get_car_status(stale_car, NOW)
        unknown = home_status_service.get_car_status(
            CarSummary(state="unknown", since=None, last_observed_at=NOW.replace(tzinfo=None), trips_today=0), NOW)
        assert stopped == ("🟡 判定が止まっています", "theme-yellow")
        assert unknown is not None and unknown[1] == "theme-gray"
        stale_climate = home_status_service.get_climate_status(self._climate(40, 20.0), "伊丹", NOW)
        no_data = home_status_service.get_climate_status(pd.DataFrame(), "伊丹", NOW)
        assert stale_climate[1] == "theme-yellow" and no_data == ("⚪ データなし", "theme-gray")


# === #1228: 表記 ===

class TestNotation:
    def _sensor(self, location, minutes_ago, state="open"):
        return pd.DataFrame([{"timestamp": NOW - timedelta(minutes=minutes_ago), "location": location,
                              "contact_state": state, "device_type": "Contact", "device_id": "c", "device_name": "ドア",
                              "movement_state": None}])

    @pytest.mark.parametrize("minutes", [10, 90, 400])
    def test_takasago_uses_hours_in_japanese(self, minutes):
        value, _ = home_status_service.get_takasago_status(self._sensor("高砂", minutes), NOW)
        assert not re.search(r"\dh", value) and "時間" in value

    def test_money_is_number_then_yen(self):
        assert home_status_service.get_cost_status(12345)[0] == "12,345円"
        assert power_page_service._yen(12345) == "12,345円"
        assert home_status_service.describe_cost(12345, 10000).startswith("先月同日 10,000円")

    def test_nas_has_one_name(self):
        nas = pd.Series({"timestamp": NOW, "status_ping": "OK"})
        cards = home_status_service.build_status_cards(NOW, pd.DataFrame(), nas, {"percent": 10}, None)
        rows = dashboard_page_service.build_freshness_rows(pd.DataFrame(), nas, {"percent": 10}, NOW)
        assert any(c.title == "🗄️ NAS" for c in cards)
        assert any(r["label"] == "🗄️ NAS" for r in rows)
        assert home_status_service.HEALTH_CHECK_LABELS["nas"].startswith("NAS")
        assert "保存装置" not in home_status_service.HEALTH_CHECK_LABELS["nas"]


# === #1229: 別のアプリへ移るリンク ===

class TestExternalLinksAreMarked:
    def test_app_tile_has_a_symbol_and_a_spoken_label(self):
        val, theme = home_status_service.get_app_tile_status(True)
        tiles = [home_status_service.StatusCard("⚔️ ファミクエ", val, theme, href="/quest", group="service", new_tab=True)]
        html = home_status_service.render_status_grid_html(tiles, dashboard_path="/dashboard/", variants={"service": "tiles"})
        quest = html.split('<div class="status-title">⚔️ ファミクエ', 1)[0].rsplit("<a ", 1)[1]
        assert '<span class="external-mark" aria-hidden="true">↗</span>' in quest
        assert 'aria-label="⚔️ ファミクエを別の画面で開く(いまの状態: 🟢 稼働中)"' in quest

    def test_internal_cards_have_no_external_mark(self):
        cards = home_status_service.build_status_cards(NOW, pd.DataFrame(), None, {"percent": 10}, None)
        html = home_status_service.render_status_grid_html(cards, dashboard_path="/dashboard/")
        assert "↗" not in html and "別の画面で開く" not in html

    def test_apps_page_links_say_they_open_elsewhere(self):
        html = dashboard_page_service._render_external_link("https://asa.example", "📝 あさノート", True)
        assert "↗" in html and "開く" in html and "別の画面で開く" in html
        assert "<span>›</span>" not in html


# === #1230: 見方のページ ===

class TestHelpPage:
    def test_every_color_and_card_is_explained(self):
        html = dashboard_page_service.render_help_page(dashboard_path="/dashboard/")
        for _, name, _ in home_status_service.CARD_THEME_MEANINGS:
            assert name in html
        for title in ("👵 高砂", "🏠 伊丹", "🚗 駐車場", "🎥 カメラ", "🌡️ 室温", "🖥️ サーバー", "🗄️ NAS", "🩺 定期チェック", "📱 アプリ"):
            assert title in html

    def test_criteria_come_from_the_constants(self, monkeypatch):
        monkeypatch.setattr(home_status_service, "TAKASAGO_ACTIVE_MIN", 90)
        monkeypatch.setattr(home_status_service, "CLIMATE_COLD_C", 12.0)
        monkeypatch.setattr(home_status_service, "CAR_STATE_STALE_MINUTES", 70)
        html = dashboard_page_service.render_help_page(dashboard_path="/dashboard/")
        assert "1.5時間以内" in html and "12℃未満" in html and "70分以上" in html

    def test_reachable_from_the_system_page(self):
        html = dashboard_page_service.render_sys_page([], [], dashboard_path="/dashboard/")
        assert 'href="/dashboard/help"' in html

    def test_route(self, api_client):
        res = api_client.get("/dashboard/help")
        assert res.status_code == 200
        assert "📖 カードの色と見方" in res.text and 'class="bottom-nav"' in res.text
