# MY_HOME_SYSTEM/services/lab_service.py
"""わが家の研究所: 家族の「問い・実験・速報」の記録と、週の速報の下書き作り。

家を実験場にして、子どもが「今週の問い」を出し、家族が「実験」(仮説と方法)で確かめ、
週に1枚の「研究速報」にまとめる。画面は `/dashboard/lab`(`routers/lab_router.py`・
`services/lab_page_service.py`)。

- 研究所の記録は `lab_questions`・`lab_experiments`・`lab_reports`・`lab_measurements`
  (`migrations/0031_add_home_lab.sql`)。
- 家の既存の記録(伊丹の室温・電気のメーター・伊丹の天気)は **読むだけ**(`get_ro_connection`)。
- 速報の材料(`build_weekly_summary`)は日ごとの集計だけにする。時刻ごとの値(在宅が分かる値)、
  子どもの名前・顔・学校は入れない。問いを出した人は役割(こども・おとな・Claude)で持つ。

速報の本文は、まずラズパイがデータから決まった形で下書きを書く(`source='auto'`)。
Claude や家族が書き直した版は別の `source` で同じ週に保存できる。
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from statistics import mean
from typing import Any, Callable

import config
from core.database import get_db_cursor, get_ro_connection
from core.logger import setup_logging
from core.utils import get_now_iso, get_now_jst
from services import home_status_service

logger = setup_logging("lab")

# 研究所の拠点(室温・電気のメーターをどの拠点の記録から読むか)。実験場は伊丹の家。
LAB_SITE = "伊丹"

# 問いを出した人の役割。名前は記録しない(研究所の決まり)。
ASKED_BY_LABELS: dict[str, str] = {"kodomo": "こども", "otona": "おとな", "claude": "Claude"}
# 実験の結果の判定。外れも消さずに残す。
OUTCOME_LABELS: dict[str, str] = {"hit": "当たり", "miss": "外れ", "unclear": "わからない"}
QUESTION_STATUSES = ("open", "closed")
REPORT_SOURCES = ("auto", "claude", "person")

QUESTION_MAX_LEN = 200
TEXT_MAX_LEN = 500

# 昼の電気を見る時間帯(この時刻を含む開始〜含まない終了、JST)。太陽光がよく発電する時間。
MIDDAY_START_HOUR = 10
MIDDAY_END_HOUR = 14

# 天気(weather_history.weather_desc、Open-Meteo の WMO コードの日本語)を3つに分ける。
SKY_GROUPS: dict[str, tuple[str, ...]] = {
    "sunny": ("快晴", "晴れ", "晴れ時々くもり"),
    "cloudy": ("くもり", "霧"),
    "rainy": ("霧雨", "雨", "雪", "雷雨"),
}
SKY_GROUP_LABELS: dict[str, str] = {"sunny": "晴れ", "cloudy": "くもり", "rainy": "雨・雪"}


@dataclass(frozen=True)
class Analysis:
    """実験にひも付けられる、データからの自動の調べ方。"""
    key: str
    label: str
    description: str


ANALYSES: dict[str, Analysis] = {
    "sun_vs_cloud": Analysis(
        "sun_vs_cloud", "晴れとくもりで、昼の電気はどう違う?",
        "10時〜14時の電気のメーターの平均を、天気ごとに比べる。マイナスは、太陽光で作った電気が"
        "家で使う分より多く、外へ売っていたということ。",
    ),
    "in_vs_out": Analysis(
        "in_vs_out", "外が暑い(寒い)と、家の中はどれくらい変わる?",
        "その日の外の最高気温と、家の中(伊丹の室温計)の最高気温を比べる。",
    ),
    "dryness": Analysis(
        "dryness", "家の中は、どの日に乾いていた?",
        f"家の中の湿度の1日の平均が{home_status_service.CLIMATE_DRY_PCT:g}%未満の日を数える。",
    ),
}

# 問いが出ていない週に、速報が「次の問い」として挙げる候補(週ごとに順番に出す)。
STARTER_QUESTIONS: tuple[str, ...] = (
    "おうちの太陽光は、雲がある日にどれくらい減る?",
    "カーテンを閉めた日と開けた日で、家の中の暑さは変わる?",
    "雨の日の次の日は、家の中がしめっている?",
    "いちばん電気を売れたのは、何曜日だった?",
    "外が寒い朝、家の中はどれくらい冷える?",
)


# === 日付 ===

def today_jst() -> date:
    """今日(JST)。"""
    return get_now_jst().date()


def week_start_of(day: date) -> date:
    """その日を含む週の月曜日。"""
    return day - timedelta(days=day.weekday())


def last_completed_week_start(today: date | None = None) -> date:
    """今日から見て、最後に終わった週(先週)の月曜日。"""
    today = today or today_jst()
    return week_start_of(today) - timedelta(days=7)


def parse_week_start(value: str | None) -> date | None:
    """`YYYY-MM-DD` を週の月曜日にそろえて返す。不正なら None。"""
    if not value:
        return None
    try:
        return week_start_of(date.fromisoformat(value.strip()))
    except ValueError:
        return None


def _parse_ts(value: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


# === 入力の検証 ===

def _clean_text(value: Any, *, field: str, max_len: int, required: bool = True) -> str | None:
    text = str(value or "").strip()
    if not text:
        if required:
            raise ValueError(f"{field}を書いてください")
        return None
    if len(text) > max_len:
        raise ValueError(f"{field}は{max_len}文字までです")
    return text


# === 問い ===

def add_question(question: str, asked_by: str) -> int:
    """今週の問いを足す。出した人は役割(kodomo/otona/claude)で持つ。"""
    text = _clean_text(question, field="問い", max_len=QUESTION_MAX_LEN)
    if asked_by not in ASKED_BY_LABELS:
        raise ValueError("問いを出した人がわかりません")
    now = get_now_jst()
    with get_db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO lab_questions (question, asked_by, asked_on, status, created_at) VALUES (?, ?, ?, 'open', ?)",
            (text, asked_by, now.date().isoformat(), now.isoformat()),
        )
        return int(cur.lastrowid or 0)


def set_question_status(question_id: int, status: str) -> bool:
    """問いを閉じる(またはもう一度開く)。問いが無ければ False。"""
    if status not in QUESTION_STATUSES:
        raise ValueError("問いの状態が正しくありません")
    with get_db_cursor(commit=True) as cur:
        cur.execute("UPDATE lab_questions SET status = ? WHERE id = ?", (status, question_id))
        return cur.rowcount > 0


def list_questions(limit: int = 20) -> list[dict[str, Any]]:
    """新しい順の問い。"""
    with get_db_cursor() as cur:
        cur.execute(
            "SELECT id, question, asked_by, asked_on, status FROM lab_questions ORDER BY id DESC LIMIT ?",
            (limit,),
        )
        return [dict(row) for row in cur.fetchall()]


def current_question() -> dict[str, Any] | None:
    """いちばん新しい、まだ開いている問い。無ければ None。"""
    with get_db_cursor() as cur:
        cur.execute(
            "SELECT id, question, asked_by, asked_on, status FROM lab_questions"
            " WHERE status = 'open' ORDER BY id DESC LIMIT 1"
        )
        row = cur.fetchone()
        return dict(row) if row else None


# === 実験 ===

def add_experiment(question_id: int, hypothesis: str, method: str, analysis: str | None = None) -> int:
    """問いを確かめる実験(仮説と方法)を足す。`analysis` は自動で調べる方法(`ANALYSES` のキー)。"""
    hyp = _clean_text(hypothesis, field="仮説", max_len=TEXT_MAX_LEN)
    how = _clean_text(method, field="やり方", max_len=TEXT_MAX_LEN)
    if analysis is not None and analysis not in ANALYSES:
        raise ValueError("自動の調べ方がわかりません")
    now = get_now_jst()
    with get_db_cursor(commit=True) as cur:
        cur.execute("SELECT 1 FROM lab_questions WHERE id = ?", (question_id,))
        if cur.fetchone() is None:
            raise LookupError("その問いはありません")
        cur.execute(
            "INSERT INTO lab_experiments (question_id, hypothesis, method, analysis, started_on, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (question_id, hyp, how, analysis, now.date().isoformat(), now.isoformat()),
        )
        return int(cur.lastrowid or 0)


def record_result(experiment_id: int, result: str, outcome: str) -> bool:
    """実験の結果と、仮説が当たったか(hit/miss/unclear)を書く。実験が無ければ False。"""
    text = _clean_text(result, field="結果", max_len=TEXT_MAX_LEN)
    if outcome not in OUTCOME_LABELS:
        raise ValueError("当たり・外れ・わからないのどれかを選んでください")
    with get_db_cursor(commit=True) as cur:
        cur.execute(
            "UPDATE lab_experiments SET result = ?, outcome = ?, ended_on = ? WHERE id = ?",
            (text, outcome, get_now_jst().date().isoformat(), experiment_id),
        )
        return cur.rowcount > 0


def list_experiments(question_id: int | None = None, limit: int = 30) -> list[dict[str, Any]]:
    """新しい順の実験。問いの文もいっしょに返す。"""
    where = "WHERE e.question_id = ?" if question_id is not None else ""
    params: tuple = (question_id, limit) if question_id is not None else (limit,)
    with get_db_cursor() as cur:
        cur.execute(
            "SELECT e.id, e.question_id, q.question, e.hypothesis, e.method, e.analysis, e.result,"
            " e.outcome, e.started_on, e.ended_on"
            " FROM lab_experiments e JOIN lab_questions q ON q.id = e.question_id"
            f" {where} ORDER BY e.id DESC LIMIT ?",
            params,
        )
        return [dict(row) for row in cur.fetchall()]


# === 計測(研究所が自分で測った値) ===

def add_measurement(kind: str, value: float, *, unit: str | None = None, note: str | None = None,
                    measured_at: str | None = None) -> int:
    """研究所が自分で測った値を1つ足す(空の写真の明るさ、手で測った長さなど)。"""
    kind_text = _clean_text(kind, field="種類", max_len=40)
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError("値は数字で書いてください") from None
    if number != number or number in (float("inf"), float("-inf")):
        raise ValueError("値は数字で書いてください")
    when = measured_at or get_now_iso()
    if _parse_ts(when) is None:
        raise ValueError("測った時刻が正しくありません")
    with get_db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO lab_measurements (measured_at, kind, value, unit, note, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (when, kind_text, number, _clean_text(unit, field="単位", max_len=20, required=False),
             _clean_text(note, field="メモ", max_len=TEXT_MAX_LEN, required=False), get_now_iso()),
        )
        return int(cur.lastrowid or 0)


# === 家の記録を読む(読むだけ) ===

def _read_rows(query: str, params: tuple) -> list[dict[str, Any]]:
    """家のDBを読み取り専用で開いて読む。表が無い・読めないときは空(速報を止めない)。"""
    try:
        with get_ro_connection() as conn:
            return [dict(row) for row in conn.execute(query, params).fetchall()]
    except Exception as exc:  # noqa: BLE001 — 記録が読めなくても、研究所の画面と速報は出す
        logger.warning("🔬 家の記録を読めませんでした: %s", exc)
        return []


def _is_lab_site_climate(device_id: Any, device_name: Any) -> bool:
    return home_status_service.climate_location(device_id, device_name) == LAB_SITE


def _is_lab_site_meter(device_id: Any, device_name: Any) -> bool:
    """伊丹のスマートメーターか。`devices.json` の拠点を優先し、無ければ保存名の先頭(`伊丹_`)で判定。"""
    for dev in config.MONITOR_DEVICES:
        if dev.get("id") == device_id:
            return dev.get("location") == LAB_SITE
    return str(device_name or "").startswith(f"{LAB_SITE}_")


def load_indoor_climate(start: date, end: date) -> list[dict[str, Any]]:
    """伊丹の室温計の記録(時刻・温度・湿度)。`start` 以上 `end` 未満の日。"""
    params = (start.isoformat(), end.isoformat())
    rows = _read_rows(
        f"SELECT timestamp, device_id, device_name, temperature, humidity FROM {config.SQLITE_TABLE_SWITCHBOT_LOGS}"
        " WHERE timestamp >= ? AND timestamp < ?",
        params,
    )
    return [r for r in rows if _is_lab_site_climate(r.get("device_id"), r.get("device_name"))]


def load_meter_power(start: date, end: date) -> list[dict[str, Any]]:
    """伊丹のスマートメーターの瞬時電力(W。マイナスは売電)。`start` 以上 `end` 未満の日。"""
    rows = _read_rows(
        f"SELECT timestamp, device_id, device_name, wattage FROM {config.SQLITE_TABLE_POWER_USAGE}"
        " WHERE device_category = 'smart_meter' AND timestamp >= ? AND timestamp < ?",
        (start.isoformat(), end.isoformat()),
    )
    return [r for r in rows if _is_lab_site_meter(r.get("device_id"), r.get("device_name"))]


def load_weather(start: date, end: date) -> dict[str, dict[str, Any]]:
    """伊丹の日ごとの天気(`weather_history`)。キーは日付の文字列。"""
    rows = _read_rows(
        "SELECT date, min_temp, max_temp, weather_desc FROM weather_history"
        " WHERE location = ? AND date >= ? AND date < ?",
        (config.WEATHER_LOCATION_NAME, start.isoformat(), end.isoformat()),
    )
    return {str(r["date"]): r for r in rows}


# === 週の集計 ===

def sky_group(weather_desc: Any) -> str | None:
    """天気の言葉を sunny / cloudy / rainy に分ける。分からなければ None。"""
    text = str(weather_desc or "")
    for key, words in SKY_GROUPS.items():
        if text in words:
            return key
    return None


def _round(value: float | None, digits: int = 1) -> float | None:
    return None if value is None else round(value, digits)


def _stats(values: list[float]) -> tuple[float | None, float | None, float | None]:
    if not values:
        return None, None, None
    return mean(values), min(values), max(values)


def build_daily_rows(week_start: date, *, climate: list[dict[str, Any]], power: list[dict[str, Any]],
                     weather: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """週の7日分の、日ごとの集計。時刻ごとの値は持たない(外に出してよい形)。"""
    temps: dict[str, list[float]] = {}
    hums: dict[str, list[float]] = {}
    for row in climate:
        ts = _parse_ts(row.get("timestamp"))
        if ts is None:
            continue
        key = ts.date().isoformat()
        if row.get("temperature") is not None:
            temps.setdefault(key, []).append(float(row["temperature"]))
        if row.get("humidity"):  # 0 は「湿度なし」の保存値(nature_remo_monitor)なので捨てる
            hums.setdefault(key, []).append(float(row["humidity"]))
    midday: dict[str, list[float]] = {}
    for row in power:
        ts = _parse_ts(row.get("timestamp"))
        if ts is None or row.get("wattage") is None:
            continue
        if MIDDAY_START_HOUR <= ts.hour < MIDDAY_END_HOUR:
            midday.setdefault(ts.date().isoformat(), []).append(float(row["wattage"]))

    days = []
    for offset in range(7):
        day = (week_start + timedelta(days=offset)).isoformat()
        w = weather.get(day, {})
        in_mean, in_min, in_max = _stats(temps.get(day, []))
        hum_mean = mean(hums[day]) if hums.get(day) else None
        watts = midday.get(day, [])
        days.append({
            "date": day,
            "weather": w.get("weather_desc"),
            "sky": sky_group(w.get("weather_desc")),
            "out_max_c": _round(w.get("max_temp")),
            "out_min_c": _round(w.get("min_temp")),
            "in_mean_c": _round(in_mean),
            "in_min_c": _round(in_min),
            "in_max_c": _round(in_max),
            "in_humidity_pct": _round(hum_mean, 0),
            "midday_grid_w": _round(mean(watts) if watts else None, 0),
            "midday_selling_share": _round(sum(1 for v in watts if v < 0) / len(watts) if watts else None, 2),
            "climate_samples": len(temps.get(day, [])),
            "power_samples": len(watts),
        })
    return days


def this_week_rows(today: date | None = None) -> list[dict[str, Any]]:
    """今週の月曜から今日までの、日ごとの集計(研究所の画面の表)。"""
    today = today or today_jst()
    ws = week_start_of(today)
    end = today + timedelta(days=1)
    days = build_daily_rows(
        ws, climate=load_indoor_climate(ws, end), power=load_meter_power(ws, end), weather=load_weather(ws, end),
    )
    return [d for d in days if d["date"] <= today.isoformat()]


def analyze_sun_vs_cloud(days: list[dict[str, Any]]) -> dict[str, Any]:
    """天気ごとの昼の電気の平均。2種類以上の天気がそろわなければ結論なし。"""
    groups: dict[str, list[float]] = {}
    for d in days:
        if d["sky"] and d["midday_grid_w"] is not None:
            groups.setdefault(d["sky"], []).append(d["midday_grid_w"])
    by_sky = {k: {"days": len(v), "midday_grid_w": round(mean(v))} for k, v in groups.items()}
    enough = len(by_sky) >= 2
    if not by_sky:
        text = "昼の電気と天気がそろった日がありませんでした。"
    else:
        parts = [
            f"{SKY_GROUP_LABELS[k]}の日({v['days']}日)が{_format_watts(v['midday_grid_w'])}"
            for k, v in sorted(by_sky.items(), key=lambda item: list(SKY_GROUPS).index(item[0]))
        ]
        text = "昼(10時〜14時)の電気の平均は、" + "、".join(parts) + "でした。"
        if not enough:
            text += "ほかの天気の日がまだ無いので、比べるのは来週以降です。"
    return {"key": "sun_vs_cloud", "enough_data": enough, "by_sky": by_sky, "text": text}


def _format_watts(watts: float) -> str:
    """メーターの値(マイナスは売電)を「900Wの売り」「250Wの買い」にする。"""
    if watts < 0:
        return f"{abs(watts):,.0f}Wの売り"
    return f"{watts:,.0f}Wの買い"


def analyze_in_vs_out(days: list[dict[str, Any]]) -> dict[str, Any]:
    """外の最高気温と家の中の最高気温。3日以上そろえば、外が1℃上がると中が何℃上がるかを出す。"""
    pairs = [(d["out_max_c"], d["in_max_c"]) for d in days if d["out_max_c"] is not None and d["in_max_c"] is not None]
    if not pairs:
        return {"key": "in_vs_out", "enough_data": False, "pairs": 0, "text": "外と家の中の気温がそろった日がありませんでした。"}
    gap = mean(i - o for o, i in pairs)
    text = f"家の中の最高気温は、外の最高気温より平均{abs(gap):.1f}℃{'高' if gap >= 0 else '低'}い日が続きました。"
    slope = None
    outs = [o for o, _ in pairs]
    if len(pairs) >= 3 and max(outs) - min(outs) >= 2:
        mo, mi = mean(outs), mean(i for _, i in pairs)
        var = sum((o - mo) ** 2 for o in outs)
        slope = sum((o - mo) * (i - mi) for o, i in pairs) / var
        if abs(slope) < 0.1:
            text += "外の気温が変わっても、家の中の最高気温はほとんど変わりませんでした。"
        else:
            text += f"外が1℃上がると、家の中はおよそ{abs(slope):.1f}℃{'上が' if slope > 0 else '下が'}っていました。"
    return {"key": "in_vs_out", "enough_data": slope is not None, "pairs": len(pairs),
            "mean_gap_c": round(gap, 1), "slope": None if slope is None else round(slope, 2), "text": text}


def analyze_dryness(days: list[dict[str, Any]]) -> dict[str, Any]:
    """家の中の湿度の1日平均が乾燥の目安を下回った日。"""
    threshold = home_status_service.CLIMATE_DRY_PCT
    measured = [d for d in days if d["in_humidity_pct"] is not None]
    dry = [d["date"] for d in measured if d["in_humidity_pct"] < threshold]
    if not measured:
        text = "家の中の湿度の記録がありませんでした。"
    elif dry:
        text = f"湿度の1日の平均が{threshold:g}%を下回った日が{len(dry)}日ありました({'・'.join(_md(d) for d in dry)})。"
    else:
        text = f"湿度の1日の平均が{threshold:g}%を下回った日はありませんでした。"
    return {"key": "dryness", "enough_data": bool(measured), "dry_days": dry, "text": text}


_ANALYZERS: dict[str, Callable[[list[dict[str, Any]]], dict[str, Any]]] = {
    "sun_vs_cloud": analyze_sun_vs_cloud,
    "in_vs_out": analyze_in_vs_out,
    "dryness": analyze_dryness,
}


def _md(day_text: str) -> str:
    d = date.fromisoformat(day_text)
    return f"{d.month}/{d.day}"


def _experiments_in_week(week_start: date) -> list[dict[str, Any]]:
    """その週に始まったか、結果が出たか、まだ続いている実験。"""
    end = week_start + timedelta(days=7)
    with get_db_cursor() as cur:
        cur.execute(
            "SELECT e.id, q.question, q.asked_by, e.hypothesis, e.method, e.analysis, e.result, e.outcome,"
            " e.started_on, e.ended_on FROM lab_experiments e JOIN lab_questions q ON q.id = e.question_id"
            " WHERE e.started_on < ? AND (e.ended_on IS NULL OR e.ended_on >= ?) ORDER BY e.id",
            (end.isoformat(), week_start.isoformat()),
        )
        return [dict(row) for row in cur.fetchall()]


def _questions_in_week(week_start: date) -> list[dict[str, Any]]:
    """その週に出た問いと、その週の終わりにまだ開いている問い。"""
    end = week_start + timedelta(days=7)
    with get_db_cursor() as cur:
        cur.execute(
            "SELECT id, question, asked_by, asked_on, status FROM lab_questions"
            " WHERE asked_on < ? AND (asked_on >= ? OR status = 'open') ORDER BY id",
            (end.isoformat(), week_start.isoformat()),
        )
        return [dict(row) for row in cur.fetchall()]


def build_weekly_summary(week_start: date) -> dict[str, Any]:
    """速報の材料。日ごとの集計と自動の調べ方の結果、その週の問いと実験。

    外に出してよい形にする: 時刻ごとの値、機器の名前・ID、子どもの名前は入れない。
    """
    week_start = week_start_of(week_start)
    end = week_start + timedelta(days=7)
    days = build_daily_rows(
        week_start,
        climate=load_indoor_climate(week_start, end),
        power=load_meter_power(week_start, end),
        weather=load_weather(week_start, end),
    )
    return {
        "week_start": week_start.isoformat(),
        "week_end": (end - timedelta(days=1)).isoformat(),
        "site": LAB_SITE,
        "days": days,
        "analyses": {key: fn(days) for key, fn in _ANALYZERS.items()},
        "questions": [
            {"question": q["question"], "asked_by": q["asked_by"], "asked_on": q["asked_on"], "status": q["status"]}
            for q in _questions_in_week(week_start)
        ],
        "experiments": [
            {k: e[k] for k in ("question", "hypothesis", "method", "analysis", "result", "outcome", "started_on", "ended_on")}
            for e in _experiments_in_week(week_start)
        ],
    }


# === 速報 ===

def next_question_ideas(summary: dict[str, Any], week_start: date) -> list[str]:
    """速報の「次の問い」の候補。データの足りないところから1つ、決まった候補から1つ。"""
    ideas: list[str] = []
    sun = summary["analyses"]["sun_vs_cloud"]
    missing = [SKY_GROUP_LABELS[k] for k in SKY_GROUPS if k not in sun["by_sky"]]
    if sun["by_sky"] and missing:
        ideas.append(f"{missing[0]}の日の昼は、電気をどれくらい売れる? 次の{missing[0]}の日に確かめよう。")
    starter = STARTER_QUESTIONS[(week_start.toordinal() // 7) % len(STARTER_QUESTIONS)]
    if starter not in ideas:
        ideas.append(starter)
    return ideas


def render_report(summary: dict[str, Any], report_no: int) -> tuple[str, str]:
    """速報の題と本文(プレーンテキスト)。「問い・仮説・やったこと・結果・外れた仮説・次の問い」の順。"""
    ws, we = date.fromisoformat(summary["week_start"]), date.fromisoformat(summary["week_end"])
    title = f"研究速報 第{report_no}号({ws.month}/{ws.day}〜{we.month}/{we.day})"
    lines: list[str] = []

    questions = summary["questions"]
    lines.append("■ 今週の問い")
    if questions:
        lines += [f"・{q['question']}({ASKED_BY_LABELS.get(q['asked_by'], q['asked_by'])})" for q in questions]
    else:
        lines.append("・今週は問いがありませんでした。")

    experiments = summary["experiments"]
    lines.append("")
    lines.append("■ 仮説とやり方")
    if experiments:
        for e in experiments:
            lines.append(f"・仮説: {e['hypothesis']}")
            lines.append(f"　やり方: {e['method']}")
    else:
        lines.append("・まだ実験がありません。問いに「こうなると思う」を書くと、ここに載ります。")

    days = summary["days"]
    climate_days = sum(1 for d in days if d["climate_samples"])
    power_days = sum(1 for d in days if d["power_samples"])
    weather_days = sum(1 for d in days if d["weather"])
    lines.append("")
    lines.append("■ やったこと")
    lines.append(f"・7日のうち、室温は{climate_days}日、昼の電気は{power_days}日、天気は{weather_days}日分の記録をまとめました。")

    lines.append("")
    lines.append("■ 結果")
    analyses = summary["analyses"]
    linked = [e["analysis"] for e in experiments if e.get("analysis")]
    order = list(dict.fromkeys(linked + list(analyses)))
    lines += [f"・{analyses[key]['text']}" for key in order if key in analyses]
    for e in experiments:
        if e.get("result"):
            outcome = OUTCOME_LABELS.get(e.get("outcome") or "", "")
            lines.append(f"・「{e['hypothesis']}」は{outcome}でした。{e['result']}")

    misses = [e for e in experiments if e.get("outcome") == "miss"]
    lines.append("")
    lines.append("■ 外れた仮説")
    if misses:
        lines += [f"・{e['hypothesis']}(なぜ外れたかが、次の問いのたねです)" for e in misses]
    else:
        lines.append("・今週はありませんでした。外れた仮説も、消さずに残します。")

    lines.append("")
    lines.append("■ 次の問い")
    lines += [f"・{idea}" for idea in next_question_ideas(summary, ws)]
    return title, "\n".join(lines)


def _report_count_before(week_start: date) -> int:
    with get_db_cursor() as cur:
        cur.execute("SELECT COUNT(DISTINCT week_start) FROM lab_reports WHERE week_start < ?", (week_start.isoformat(),))
        row = cur.fetchone()
        return int(row[0] or 0)


def get_report(week_start: date, source: str = "auto") -> dict[str, Any] | None:
    with get_db_cursor() as cur:
        cur.execute(
            "SELECT id, week_start, title, body, summary_json, source, created_at FROM lab_reports"
            " WHERE week_start = ? AND source = ?",
            (week_start.isoformat(), source),
        )
        row = cur.fetchone()
        return dict(row) if row else None


def generate_weekly_report(week_start: date | None = None, *, overwrite: bool = False) -> dict[str, Any]:
    """その週(既定は先週)の速報の下書きを作って保存する。すでにあれば、`overwrite` でなければそのまま返す。

    まだ終わっていない週(今週)は作らない(7日そろう前の速報になるため)。
    """
    today = today_jst()
    ws = week_start_of(week_start) if week_start else last_completed_week_start(today)
    if ws + timedelta(days=7) > today:
        raise ValueError("その週はまだ終わっていません")
    existing = get_report(ws)
    if existing and not overwrite:
        return existing
    summary = build_weekly_summary(ws)
    title, body = render_report(summary, _report_count_before(ws) + 1)
    summary_json = json.dumps(summary, ensure_ascii=False)
    with get_db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO lab_reports (week_start, title, body, summary_json, source, created_at)"
            " VALUES (?, ?, ?, ?, 'auto', ?)"
            " ON CONFLICT (week_start, source) DO UPDATE SET title = excluded.title, body = excluded.body,"
            " summary_json = excluded.summary_json, created_at = excluded.created_at",
            (ws.isoformat(), title, body, summary_json, get_now_iso()),
        )
    logger.info("🔬 研究速報を作りました: %s", title)
    report = get_report(ws)
    assert report is not None, "直前に保存した速報が読めない"
    return report


def save_written_report(week_start: date, title: str, body: str, source: str) -> dict[str, Any]:
    """Claude や家族が書き直した速報を保存する(同じ週・同じ書き手なら上書き)。"""
    if source not in REPORT_SOURCES or source == "auto":
        raise ValueError("書いた人がわかりません")
    ws = week_start_of(week_start)
    clean_title = _clean_text(title, field="題", max_len=QUESTION_MAX_LEN)
    clean_body = _clean_text(body, field="本文", max_len=10000)
    summary = build_weekly_summary(ws)
    with get_db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO lab_reports (week_start, title, body, summary_json, source, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)"
            " ON CONFLICT (week_start, source) DO UPDATE SET title = excluded.title, body = excluded.body,"
            " summary_json = excluded.summary_json, created_at = excluded.created_at",
            (ws.isoformat(), clean_title, clean_body, json.dumps(summary, ensure_ascii=False), source, get_now_iso()),
        )
    report = get_report(ws, source)
    assert report is not None, "直前に保存した速報が読めない"
    return report


def list_reports(limit: int = 12) -> list[dict[str, Any]]:
    """新しい週から順の速報。同じ週に書き直した版があれば、自動の下書きより先に並べる。"""
    with get_db_cursor() as cur:
        cur.execute(
            "SELECT id, week_start, title, body, source, created_at FROM lab_reports"
            " ORDER BY week_start DESC, CASE source WHEN 'auto' THEN 1 ELSE 0 END, id DESC LIMIT ?",
            (limit,),
        )
        return [dict(row) for row in cur.fetchall()]
