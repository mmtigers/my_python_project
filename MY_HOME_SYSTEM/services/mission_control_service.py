# MY_HOME_SYSTEM/services/mission_control_service.py
"""家族ミッションコントロール: おでかけの前に、係ごとに Go/No-Go を決める画面の材料。

宇宙管制の「Go/No-Go 判定」を家族のおでかけに使う。子どもに天気係・持ち物係を任せ、
出発の前に全員の「GO」がそろったら出発する。画面は `static/mission/index.html`、
入口は `routers/mission_control_router.py`(`{DASHBOARD_BASE_PATH}/mission`)。

ここが持つのは次の3つだけで、DB・ファイル・通知には一切触れない(家の記録は変わらない)。
チェックの進み具合・決めた係・ミッションの記録は、使う端末のブラウザ(localStorage)にだけ残る。

- `CONSOLES`: 係(コンソール)の並びと、最初から入れておくチェック項目。
- `search_places()`: 行き先の地名から緯度・経度を探す(Open-Meteo の地名検索。キー不要)。
- `get_weather()`: 出発する日の天気を Open-Meteo の予報から取り、天気係向けの目安にする。

天気の目安は判断の材料で、決めるのは係(と大人)。雷雨・強い風・大雪のときだけ「ホールド
(大人と相談)」を勧める。外部通信の失敗は例外にせず、画面に「天気が取れない」と出す。
"""
from __future__ import annotations

import math
import threading
import time
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from typing import Any

import config
import requests
from core.logger import setup_logging
from core.utils import get_now_jst
from services.weather_history_service import describe_weather_code

logger = setup_logging("mission_control")

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
REQUEST_TIMEOUT_SEC = 10
# Open-Meteo の予報は今日から16日分(今日を含む)。それより先は「まだ予報が出ていない」。
FORECAST_DAYS = 16
# 同じ地点・日付の天気は30分、地名検索は1日、取り直さずに使う(家族で何度も開くため)。
WEATHER_CACHE_SEC = 30 * 60
PLACE_CACHE_SEC = 24 * 60 * 60
_CACHE_MAX_ENTRIES = 200
MAX_PLACE_QUERY_LEN = 40
MAX_PLACES = 5

# 天気の目安の基準(定数にして、画面の説明もここから作る)。
UMBRELLA_POP = 50  # 降水確率(%)がこれ以上なら、かさ・レインコートを持つ
HOLD_WIND_MS = 15.0  # 最大風速(m/s)がこれ以上なら、ホールド(大人と相談)
HOT_MAX_C = 30.0  # 最高気温がこれ以上なら、水分と帽子
COLD_MIN_C = 3.0  # 最低気温がこれ以下なら、上着と手袋
# 雷雨(95・96・99)と強い雪(75・86)は、ホールド(大人と相談)を勧める。
HOLD_WEATHER_CODES = frozenset({75, 86, 95, 96, 99})
SNOW_WEATHER_CODES = frozenset({71, 73, 75, 77, 85, 86})
# WMO weather code → 天気係の画面に出す絵文字。
_WEATHER_EMOJI: tuple[tuple[frozenset[int], str], ...] = (
    (frozenset({0, 1}), "☀️"),
    (frozenset({2}), "🌤️"),
    (frozenset({3, 45, 48}), "☁️"),
    (frozenset({51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82}), "☔"),
    (SNOW_WEATHER_CODES, "⛄"),
    (frozenset({95, 96, 99}), "⛈️"),
)


@dataclass(frozen=True)
class Console:
    """係(コンソール)1つ分。文言は子どもが読めるよう、ひらがな中心にする。"""

    console_id: str
    emoji: str
    name: str
    # 画面で「この係が見ること」として出す一言。
    mission: str
    # 最初から入れておくチェック項目(画面で足したり消したりできる。端末に残る)。
    items: tuple[str, ...]
    # おすすめの担当(子ども向けか大人向けか)。決めるのは画面で。
    for_kids: bool


CONSOLES: tuple[Console, ...] = (
    Console(
        "weather", "🌤️", "てんき係", "おうち と いきさき の そら を しらべる",
        ("おうち の てんき を みた", "いきさき の てんき を みた", "かさ が いるか きめた"),
        True,
    ),
    Console(
        "bags", "🎒", "もちもの係", "みんな の にもつ を たしかめる",
        ("ハンカチ", "すいとう", "おやつ", "きがえ", "ぼうし", "おくすり"),
        True,
    ),
    Console(
        "health", "🩺", "げんき係", "みんな が げんき か たしかめる",
        ("ねつ は ない", "トイレ に いった", "くつ を はいた"),
        False,
    ),
    Console(
        "house", "🏠", "おうち係", "でかける まえ の おうち を たしかめる",
        ("まど を しめた", "ガス・ひ を けした", "エアコン・でんき を けした", "げんかん の かぎ"),
        False,
    ),
    Console(
        "route", "🚗", "ルート係", "のりもの と みち を たしかめる",
        ("しゅっぱつ の じかん", "ガソリン・じゅうでん", "きっぷ・ETCカード", "じゅうたい・うんこう"),
        False,
    ),
)


def consoles_payload() -> list[dict[str, Any]]:
    """画面に渡す係の一覧(並び順どおり)。"""
    return [{**asdict(c), "items": list(c.items)} for c in CONSOLES]


def members() -> list[str]:
    """係を任せる家族の候補(`config.FAMILY_SETTINGS["members"]`)。"""
    return [str(m) for m in config.FAMILY_SETTINGS.get("members", []) if str(m).strip()]


def weather_rules() -> dict[str, Any]:
    """天気の目安の基準(画面の「目安の決め方」の説明に使う)。"""
    return {
        "umbrella_pop": UMBRELLA_POP,
        "hold_wind_ms": HOLD_WIND_MS,
        "hot_max_c": HOT_MAX_C,
        "cold_min_c": COLD_MIN_C,
    }


# === キャッシュ(単一プロセス前提。スレッドから読まれるので錠を掛ける) ===

_cache_lock = threading.Lock()
_cache: dict[tuple, tuple[float, Any]] = {}


def _cache_get(key: tuple, ttl: float) -> Any:
    with _cache_lock:
        hit = _cache.get(key)
        if hit and time.monotonic() - hit[0] < ttl:
            return hit[1]
    return None


def _cache_put(key: tuple, value: Any) -> None:
    with _cache_lock:
        if len(_cache) >= _CACHE_MAX_ENTRIES:
            _cache.clear()
        _cache[key] = (time.monotonic(), value)


def clear_cache() -> None:
    """テスト用。"""
    with _cache_lock:
        _cache.clear()


def _get_json(url: str, params: dict[str, Any]) -> Any:
    """APIを呼んでJSONを返す。通信失敗・HTTPエラー・JSON不正は None(警告ログのみ)。"""
    try:
        res = requests.get(url, params=params, timeout=REQUEST_TIMEOUT_SEC)
        res.raise_for_status()
        return res.json()
    except (requests.exceptions.RequestException, ValueError) as e:
        logger.warning(f"ミッションコントロールの外部取得に失敗しました ({url}): {type(e).__name__}")
        return None


# === 行き先の地名検索 ===

def search_places(query: str) -> list[dict[str, Any]] | None:
    """地名から候補を最大 `MAX_PLACES` 件返す。空の問い合わせは []、取得失敗は None。

    各候補は `{name, area, lat, lon}`。`area` は都道府県(無ければ国名)。
    """
    q = (query or "").strip()
    if not q or len(q) > MAX_PLACE_QUERY_LEN:
        return []
    key = ("place", q)
    cached = _cache_get(key, PLACE_CACHE_SEC)
    if cached is not None:
        return cached
    payload = _get_json(GEOCODING_URL, {"name": q, "count": MAX_PLACES, "language": "ja", "format": "json"})
    if payload is None:
        return None
    places = parse_places(payload)
    _cache_put(key, places)
    return places


def parse_places(payload: Any) -> list[dict[str, Any]]:
    """地名検索の応答を `{name, area, lat, lon}` のリストにする。座標が不正な候補は捨てる。"""
    results = payload.get("results") if isinstance(payload, dict) else None
    places: list[dict[str, Any]] = []
    for r in results or []:
        if not isinstance(r, dict):
            continue
        lat, lon = _valid_coord(r.get("latitude"), r.get("longitude"))
        name = str(r.get("name") or "").strip()
        if lat is None or not name:
            continue
        area = str(r.get("admin1") or r.get("country") or "").strip()
        places.append({"name": name, "area": area, "lat": lat, "lon": lon})
        if len(places) >= MAX_PLACES:
            break
    return places


def _valid_coord(lat: Any, lon: Any) -> tuple[float | None, float | None]:
    try:
        lat_f, lon_f = float(lat), float(lon)
    except (TypeError, ValueError):
        return None, None
    if not (math.isfinite(lat_f) and math.isfinite(lon_f)) or not (-90 <= lat_f <= 90 and -180 <= lon_f <= 180):
        return None, None
    return round(lat_f, 4), round(lon_f, 4)


# === 天気 ===

def weather_emoji(code: int | None) -> str:
    if code is None:
        return "❔"
    for codes, emoji in _WEATHER_EMOJI:
        if code in codes:
            return emoji
    return "❔"


def _num(values: Any, i: int) -> float | None:
    try:
        v = float(values[i])
    except (TypeError, ValueError, IndexError, KeyError):
        return None
    return v if math.isfinite(v) else None


def parse_day(payload: Any, day: date) -> dict[str, Any] | None:
    """予報の応答(`daily`)から `day` の1日分を取り出す。その日が無ければ None。"""
    daily = payload.get("daily") if isinstance(payload, dict) else None
    if not isinstance(daily, dict):
        return None
    dates = daily.get("time") or []
    try:
        i = list(dates).index(day.isoformat())
    except ValueError:
        return None
    code = _num(daily.get("weather_code"), i)
    return {
        "code": int(code) if code is not None else None,
        "max_c": _num(daily.get("temperature_2m_max"), i),
        "min_c": _num(daily.get("temperature_2m_min"), i),
        "pop": _num(daily.get("precipitation_probability_max"), i),
        "wind_ms": _num(daily.get("wind_speed_10m_max"), i),
    }


def judge_day(day: dict[str, Any]) -> dict[str, Any]:
    """1日分の予報を、天気係向けの目安にする。

    `level` は `go`(そのまま出発してよさそう)・`go_with`(持ち物を足して出発)・
    `hold`(大人と相談)。`advice` は子どもが読める短い文のリスト、`extra_items` は
    もちもの係に足すとよいもの。
    """
    code, pop, wind = day.get("code"), day.get("pop"), day.get("wind_ms")
    max_c, min_c = day.get("max_c"), day.get("min_c")
    advice: list[str] = []
    extra: list[str] = []
    level = "go"
    if code in HOLD_WEATHER_CODES:
        level = "hold"
        advice.append("かみなり か おおゆき の よほう。おとな と そうだん しよう")
    if wind is not None and wind >= HOLD_WIND_MS:
        level = "hold"
        advice.append(f"かぜ が とても つよい (さいだい {wind:.0f}m)。おとな と そうだん しよう")
    if pop is not None and pop >= UMBRELLA_POP:
        level = "go_with" if level == "go" else level
        advice.append(f"あめ が ふるかも ({pop:.0f}%)。かさ を もっていこう")
        extra += ["かさ", "レインコート"]
    if code in SNOW_WEATHER_CODES and code not in HOLD_WEATHER_CODES:
        level = "go_with" if level == "go" else level
        advice.append("ゆき が ふるかも。あったかく して いこう")
        extra += ["てぶくろ"]
    if max_c is not None and max_c >= HOT_MAX_C:
        level = "go_with" if level == "go" else level
        advice.append(f"あつい ひ (さいこう {max_c:.0f}ど)。のみもの と ぼうし")
        extra += ["のみもの", "ぼうし"]
    if min_c is not None and min_c <= COLD_MIN_C:
        level = "go_with" if level == "go" else level
        advice.append(f"さむい ひ (さいてい {min_c:.0f}ど)。うわぎ を きよう")
        extra += ["うわぎ", "てぶくろ"]
    if not advice:
        advice.append("いい てんき に なりそう")
    return {
        **day,
        "emoji": weather_emoji(code),
        "label": describe_weather_code(code) if code is not None else None,
        "level": level,
        "advice": advice,
        "extra_items": list(dict.fromkeys(extra)),
    }


def _fetch_day(lat: float, lon: float, day: date) -> dict[str, Any] | None:
    key = ("weather", lat, lon, day.isoformat())
    cached = _cache_get(key, WEATHER_CACHE_SEC)
    if cached is not None:
        return cached
    payload = _get_json(FORECAST_URL, {
        "latitude": lat,
        "longitude": lon,
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,wind_speed_10m_max",
        "wind_speed_unit": "ms",
        "timezone": "Asia/Tokyo",
        "forecast_days": FORECAST_DAYS,
    })
    if payload is None:
        return None
    parsed = parse_day(payload, day)
    if parsed is None:
        return None
    result = judge_day(parsed)
    _cache_put(key, result)
    return result


def forecast_status(day: date, today: date | None = None) -> str:
    """その日の予報が取れるか: `ok`・`past`(過ぎた日)・`too_far`(まだ予報が出ていない)。"""
    today = today or get_now_jst().date()
    if day < today:
        return "past"
    if day > today + timedelta(days=FORECAST_DAYS - 1):
        return "too_far"
    return "ok"


def _place_weather(name: str, lat: float, lon: float, day: date, status: str) -> dict[str, Any]:
    base = {"name": name, "lat": lat, "lon": lon, "status": status}
    if status != "ok":
        return base
    day_weather = _fetch_day(lat, lon, day)
    if day_weather is None:
        return {**base, "status": "error"}
    return {**base, **day_weather}


def get_weather(day: date, dest: dict[str, Any] | None = None, today: date | None = None) -> dict[str, Any]:
    """出発日の「おうち」と「いきさき」の天気の目安を返す。

    `dest` は `{name, lat, lon}`(無ければ行き先の天気は返さない)。それぞれの `status` は
    `ok`・`past`・`too_far`・`error`(取得失敗)。`ok` のときだけ `judge_day` の中身が付く。
    """
    status = forecast_status(day, today)
    home = _place_weather(
        config.WEATHER_LOCATION_NAME, float(config.WEATHER_LATITUDE), float(config.WEATHER_LONGITUDE), day, status,
    )
    result: dict[str, Any] = {"date": day.isoformat(), "home": home, "dest": None}
    if dest:
        lat, lon = _valid_coord(dest.get("lat"), dest.get("lon"))
        if lat is not None:
            name = str(dest.get("name") or "いきさき")[:MAX_PLACE_QUERY_LEN]
            result["dest"] = _place_weather(name, lat, lon, day, status)
    return result
