"""家族ミッションコントロール(`services/mission_control_service.py`・`routers/mission_control_router.py`)のテスト。

天気の目安の決め方・予報が取れる日の範囲・外部取得の失敗時のふるまいと、
DB・通知に何も書かないことを固定する。外部(Open-Meteo)には実際には繋がない。
"""
from datetime import date

import pytest
import requests

import config
from services import mission_control_service as svc

TODAY = date(2027, 3, 20)


@pytest.fixture(autouse=True)
def _clear_cache():
    svc.clear_cache()
    yield
    svc.clear_cache()


class _Res:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.exceptions.HTTPError(str(self.status_code))

    def json(self):
        return self._payload


def _forecast(day: date, code=1, max_c=18.0, min_c=8.0, pop=10, wind=4.0):
    return {"daily": {
        "time": [day.isoformat()],
        "weather_code": [code],
        "temperature_2m_max": [max_c],
        "temperature_2m_min": [min_c],
        "precipitation_probability_max": [pop],
        "wind_speed_10m_max": [wind],
    }}


# --- 係 ---

def test_consoles_have_unique_ids_and_items():
    ids = [c.console_id for c in svc.CONSOLES]
    assert len(ids) == len(set(ids))
    assert ids[:2] == ["weather", "bags"]  # 子どもに任せる天気係・持ち物係が先
    assert all(c.items for c in svc.CONSOLES)
    payload = svc.consoles_payload()
    assert payload[0]["console_id"] == "weather" and isinstance(payload[0]["items"], list)


def test_members_come_from_config(monkeypatch):
    monkeypatch.setitem(config.FAMILY_SETTINGS, "members", ["A", " ", "B"])
    assert svc.members() == ["A", "B"]


# --- 天気の目安 ---

def test_judge_fine_day_is_go():
    result = svc.judge_day({"code": 1, "max_c": 20.0, "min_c": 10.0, "pop": 10.0, "wind_ms": 3.0})
    assert result["level"] == "go"
    assert result["emoji"] == "☀️"
    assert result["extra_items"] == []


def test_judge_rain_adds_umbrella():
    result = svc.judge_day({"code": 61, "max_c": 15.0, "min_c": 9.0, "pop": 70.0, "wind_ms": 5.0})
    assert result["level"] == "go_with"
    assert "かさ" in result["extra_items"]


@pytest.mark.parametrize(
    "day",
    [
        {"code": 95, "max_c": 25.0, "min_c": 18.0, "pop": 80.0, "wind_ms": 6.0},
        {"code": 3, "max_c": 15.0, "min_c": 8.0, "pop": 20.0, "wind_ms": svc.HOLD_WIND_MS},
        {"code": 75, "max_c": 0.0, "min_c": -4.0, "pop": 90.0, "wind_ms": 6.0},
    ],
)
def test_judge_thunder_strong_wind_heavy_snow_is_hold(day):
    assert svc.judge_day(day)["level"] == "hold"


def test_judge_hot_and_cold_days():
    hot = svc.judge_day({"code": 0, "max_c": 33.0, "min_c": 25.0, "pop": 0.0, "wind_ms": 2.0})
    cold = svc.judge_day({"code": 2, "max_c": 6.0, "min_c": 0.0, "pop": 0.0, "wind_ms": 2.0})
    assert hot["level"] == cold["level"] == "go_with"
    assert "ぼうし" in hot["extra_items"]
    assert "うわぎ" in cold["extra_items"]


def test_judge_missing_values_does_not_crash():
    result = svc.judge_day({"code": None, "max_c": None, "min_c": None, "pop": None, "wind_ms": None})
    assert result["level"] == "go" and result["emoji"] == "❔"


@pytest.mark.parametrize(
    "day,expected",
    [
        (date(2027, 3, 19), "past"),
        (TODAY, "ok"),
        (date(2027, 4, 4), "ok"),  # 今日を含めて16日目
        (date(2027, 4, 5), "too_far"),
    ],
)
def test_forecast_status(day, expected):
    assert svc.forecast_status(day, today=TODAY) == expected


def test_get_weather_home_and_dest(monkeypatch):
    calls = []

    def fake_get(url, params=None, timeout=None):
        calls.append(params)
        pop = 80 if params["latitude"] == 36.05 else 10
        return _Res(_forecast(TODAY, code=61 if pop == 80 else 1, pop=pop))

    monkeypatch.setattr(svc.requests, "get", fake_get)
    result = svc.get_weather(TODAY, {"name": "かつやま", "lat": 36.05, "lon": 136.5}, today=TODAY)
    assert result["home"]["status"] == "ok" and result["home"]["level"] == "go"
    assert result["home"]["name"] == config.WEATHER_LOCATION_NAME
    assert result["dest"]["name"] == "かつやま" and result["dest"]["level"] == "go_with"
    # 2回目はキャッシュから(外部に取りに行かない)
    svc.get_weather(TODAY, {"name": "かつやま", "lat": 36.05, "lon": 136.5}, today=TODAY)
    assert len(calls) == 2


def test_get_weather_too_far_does_not_call_api(monkeypatch):
    monkeypatch.setattr(svc.requests, "get", lambda *a, **k: pytest.fail("予報の範囲外で外部に取りに行った"))
    result = svc.get_weather(date(2027, 5, 1), None, today=TODAY)
    assert result["home"]["status"] == "too_far"
    assert result["dest"] is None


def test_get_weather_api_failure_is_error_status(monkeypatch):
    def boom(*a, **k):
        raise requests.exceptions.ConnectionError("down")

    monkeypatch.setattr(svc.requests, "get", boom)
    result = svc.get_weather(TODAY, None, today=TODAY)
    assert result["home"]["status"] == "error"


def test_get_weather_day_missing_in_payload_is_error(monkeypatch):
    monkeypatch.setattr(svc.requests, "get", lambda *a, **k: _Res(_forecast(date(2027, 3, 21))))
    assert svc.get_weather(TODAY, None, today=TODAY)["home"]["status"] == "error"


# --- 地名検索 ---

def test_parse_places_drops_bad_coords_and_limits():
    payload = {"results": [
        {"name": "勝山市", "admin1": "福井県", "latitude": 36.0608, "longitude": 136.5008},
        {"name": "へんな所", "latitude": "x", "longitude": 1},
        {"name": "", "latitude": 1, "longitude": 1},
        {"name": "遠く", "country": "アメリカ", "latitude": 200, "longitude": 1},
    ] + [{"name": f"n{i}", "latitude": 35, "longitude": 135} for i in range(10)]}
    places = svc.parse_places(payload)
    assert places[0] == {"name": "勝山市", "area": "福井県", "lat": 36.0608, "lon": 136.5008}
    assert len(places) == svc.MAX_PLACES
    assert all(p["name"] not in ("へんな所", "遠く", "") for p in places)


def test_search_places_empty_and_long_query_do_not_call_api(monkeypatch):
    monkeypatch.setattr(svc.requests, "get", lambda *a, **k: pytest.fail("空の問い合わせで外部に取りに行った"))
    assert svc.search_places("  ") == []
    assert svc.search_places("あ" * (svc.MAX_PLACE_QUERY_LEN + 1)) == []


def test_search_places_failure_is_none(monkeypatch):
    monkeypatch.setattr(svc.requests, "get", lambda *a, **k: _Res({}, status=500))
    assert svc.search_places("かつやま") is None


# --- API ---

def test_page_and_setup(api_client):
    page = api_client.get(f"{config.DASHBOARD_BASE_PATH}/mission")
    assert page.status_code == 200
    assert "ミッションコントロール" in page.text
    setup = api_client.get("/api/mission/setup").json()
    assert [c["console_id"] for c in setup["consoles"]] == [c.console_id for c in svc.CONSOLES]
    assert setup["members"] == svc.members()
    assert setup["weather_rules"]["umbrella_pop"] == svc.UMBRELLA_POP


def test_places_api(api_client, monkeypatch):
    monkeypatch.setattr(svc, "search_places", lambda q: [{"name": q, "area": "", "lat": 1.0, "lon": 2.0}])
    assert api_client.get("/api/mission/places", params={"q": "かつやま"}).json()["places"][0]["name"] == "かつやま"
    monkeypatch.setattr(svc, "search_places", lambda q: None)
    assert api_client.get("/api/mission/places", params={"q": "かつやま"}).status_code == 502
    assert api_client.get("/api/mission/places", params={"q": "あ" * 41}).status_code == 422


def test_weather_api_validates_and_passes_dest(api_client, monkeypatch):
    seen = {}

    def fake(day, dest):
        seen["day"], seen["dest"] = day, dest
        return {"date": day.isoformat(), "home": {}, "dest": None}

    monkeypatch.setattr(svc, "get_weather", fake)
    ok = api_client.get("/api/mission/weather", params={"date": "2027-03-20", "lat": 36.05, "lon": 136.5, "name": "かつやま"})
    assert ok.status_code == 200
    assert seen["day"] == date(2027, 3, 20) and seen["dest"]["name"] == "かつやま"
    api_client.get("/api/mission/weather", params={"date": "2027-03-20"})
    assert seen["dest"] is None
    assert api_client.get("/api/mission/weather", params={"date": "nope"}).status_code == 422
    assert api_client.get("/api/mission/weather", params={"date": "2027-03-20", "lat": 91, "lon": 0}).status_code == 422


def test_mission_control_writes_nothing_to_db(api_client, isolated_db, monkeypatch):
    """画面と材料のAPIを一通り呼んでも、DBのどの表の行数も変わらない。"""
    import sqlite3

    monkeypatch.setattr(svc.requests, "get", lambda *a, **k: _Res(_forecast(TODAY)))

    def counts():
        conn = sqlite3.connect(config.SQLITE_DB_PATH)
        try:
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
            return {t: conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tables}
        finally:
            conn.close()

    before = counts()
    api_client.get(f"{config.DASHBOARD_BASE_PATH}/mission")
    api_client.get("/api/mission/setup")
    api_client.get("/api/mission/weather", params={"date": date.today().isoformat()})
    assert counts() == before


def test_life_page_links_to_mission():
    from services import dashboard_page_service

    html = dashboard_page_service.render_outing_links("/dashboard/")
    assert 'href="/dashboard/mission"' in html
