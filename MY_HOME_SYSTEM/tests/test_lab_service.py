"""わが家の研究所(`services/lab_service.py`・`routers/lab_router.py`・`services/lab_page_service.py`)のテスト。

固定すること:
- 問い・実験・結果・速報の記録と、入力の検証。
- 家の既存の記録(室温・電気のメーター・天気)は読むだけで、日ごとの集計にしか使わない
  (速報の材料に時刻ごとの値・機器の名前が入らない)。
- 先週の速報は1回だけ作られ、まだ終わっていない週は作らない。
"""
import json
import sqlite3
from datetime import date

import pytest
from freezegun import freeze_time

import config
from monitors import lab_weekly_report_job
from services import dashboard_page_service, lab_page_service
from services import lab_service as svc

# 2027-01-11(月)の朝。先週は 2027-01-04(月)〜01-10(日)。
NOW = "2027-01-11 09:00:00+09:00"
LAST_WEEK = date(2027, 1, 4)


def _insert(db_path, sql, rows):
    conn = sqlite3.connect(db_path)
    conn.executemany(sql, rows)
    conn.commit()
    conn.close()


def _count(db_path, table):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    finally:
        conn.close()


@pytest.fixture
def home_data(isolated_db):
    """先週の伊丹の室温・電気のメーター・天気と、ほかの拠点の記録(混ざらないことの確認用)。"""
    climate, power, weather = [], [], []
    skies = ["快晴", "晴れ", "くもり", "くもり", "雨", "晴れ", "くもり"]
    for i in range(7):
        day = f"2027-01-{4 + i:02d}"
        for hour, temp in ((8, 15.0), (14, 19.0 + i * 0.5), (20, 17.0)):
            climate.append(("remo-1", "伊丹_リビング", temp, 45.0 if i else 25.0, f"{day}T{hour:02d}:00:00+09:00"))
        climate.append(("remo-2", "高砂_リビング", 30.0, 60.0, f"{day}T14:00:00+09:00"))
        sunny = skies[i] in ("快晴", "晴れ")
        for hour, watts in ((7, 900.0), (11, -800.0 if sunny else 200.0), (13, -600.0 if sunny else 400.0), (19, 1200.0)):
            power.append(("meter-1", "伊丹_SmartMeter", watts, f"{day}T{hour:02d}:00:00+09:00", "smart_meter"))
        power.append(("meter-2", "高砂_SmartMeter", -5000.0, f"{day}T12:00:00+09:00", "smart_meter"))
        weather.append((day, config.WEATHER_LOCATION_NAME, 3.0, 10.0 + i, skies[i]))
    _insert(isolated_db, "INSERT INTO switchbot_meter_logs (device_id, device_name, temperature, humidity, timestamp)"
                         " VALUES (?, ?, ?, ?, ?)", climate)
    _insert(isolated_db, "INSERT INTO power_usage (device_id, device_name, wattage, timestamp, device_category)"
                         " VALUES (?, ?, ?, ?, ?)", power)
    _insert(isolated_db, "INSERT INTO weather_history (date, location, min_temp, max_temp, weather_desc)"
                         " VALUES (?, ?, ?, ?, ?)", weather)
    return isolated_db


# --- 日付 ---

def test_week_helpers():
    assert svc.week_start_of(date(2027, 1, 10)) == date(2027, 1, 4)
    assert svc.week_start_of(date(2027, 1, 11)) == date(2027, 1, 11)
    assert svc.last_completed_week_start(date(2027, 1, 11)) == LAST_WEEK
    assert svc.last_completed_week_start(date(2027, 1, 17)) == LAST_WEEK
    assert svc.parse_week_start("2027-01-07") == LAST_WEEK
    assert svc.parse_week_start("あした") is None
    assert svc.parse_week_start(None) is None


# --- 問い・実験 ---

@freeze_time(NOW)
def test_question_and_experiment_flow(isolated_db):
    qid = svc.add_question("  雲の日は太陽光が減る?  ", "kodomo")
    current = svc.current_question()
    assert current == {"id": qid, "question": "雲の日は太陽光が減る?", "asked_by": "kodomo",
                       "asked_on": "2027-01-11", "status": "open"}

    eid = svc.add_experiment(qid, "くもりは半分になる", "天気と昼の電気をくらべる", "sun_vs_cloud")
    assert svc.record_result(eid, "くもりは売れなかった", "miss") is True
    [exp] = svc.list_experiments(qid)
    assert exp["outcome"] == "miss" and exp["ended_on"] == "2027-01-11" and exp["question"] == "雲の日は太陽光が減る?"

    assert svc.set_question_status(qid, "closed") is True
    assert svc.current_question() is None
    assert svc.set_question_status(999, "closed") is False


@pytest.mark.parametrize(
    "call,message",
    [
        (lambda: svc.add_question("", "kodomo"), "問いを書いてください"),
        (lambda: svc.add_question("あ" * 201, "kodomo"), "200文字まで"),
        (lambda: svc.add_question("なぜ?", "ともや"), "出した人"),
        (lambda: svc.set_question_status(1, "done"), "状態"),
        (lambda: svc.add_experiment(1, "仮説", "", None), "やり方"),
        (lambda: svc.add_experiment(1, "仮説", "方法", "magic"), "調べ方"),
        (lambda: svc.record_result(1, "わかった", "maybe"), "当たり"),
        (lambda: svc.add_measurement("空の明るさ", "あかるい"), "数字"),
        (lambda: svc.add_measurement("空の明るさ", float("nan")), "数字"),
        (lambda: svc.add_measurement("空の明るさ", 1, measured_at="きのう"), "時刻"),
    ],
)
def test_validation_errors(isolated_db, call, message):
    with pytest.raises(ValueError, match=message):
        call()


def test_experiment_needs_existing_question(isolated_db):
    with pytest.raises(LookupError):
        svc.add_experiment(42, "仮説", "方法")
    assert svc.record_result(42, "結果", "hit") is False


@freeze_time(NOW)
def test_add_measurement(isolated_db):
    mid = svc.add_measurement("空の明るさ", 0.72, unit="割合", note="窓から")
    assert mid > 0 and _count(isolated_db, "lab_measurements") == 1


# --- 家の記録の集計(読むだけ) ---

@freeze_time(NOW)
def test_daily_rows_use_only_the_lab_site_and_daily_values(home_data):
    summary = svc.build_weekly_summary(LAST_WEEK)
    days = summary["days"]
    assert [d["date"] for d in days] == [f"2027-01-{d:02d}" for d in range(4, 11)]
    first = days[0]
    # 高砂の30℃・-5000Wは混ざらない
    assert first["in_max_c"] == 19.0 and first["in_min_c"] == 15.0
    assert first["midday_grid_w"] == -700  # 11時と13時だけ(7時・19時・高砂は入らない)
    assert first["midday_selling_share"] == 1.0
    assert first["sky"] == "sunny" and first["weather"] == "快晴"
    assert days[2]["midday_grid_w"] == 300 and days[2]["sky"] == "cloudy"

    # 外に出してよい形: 時刻ごとの値・機器の名前・IDが入らない
    dumped = json.dumps(summary, ensure_ascii=False)
    for forbidden in ("T11:00", "T14:00", "SmartMeter", "meter-1", "リビング", "remo-1"):
        assert forbidden not in dumped


@freeze_time(NOW)
def test_analyses(home_data):
    analyses = svc.build_weekly_summary(LAST_WEEK)["analyses"]
    sun = analyses["sun_vs_cloud"]
    assert sun["enough_data"] is True
    assert sun["by_sky"] == {"sunny": {"days": 3, "midday_grid_w": -700},
                             "cloudy": {"days": 3, "midday_grid_w": 300},
                             "rainy": {"days": 1, "midday_grid_w": 300}}
    assert "晴れの日(3日)が700Wの売り、くもりの日(3日)が300Wの買い" in sun["text"]

    inout = analyses["in_vs_out"]
    assert inout["pairs"] == 7 and inout["enough_data"] is True
    assert inout["slope"] == pytest.approx(0.5)
    assert "およそ0.5℃上がっていました" in inout["text"]

    dry = analyses["dryness"]
    assert dry["dry_days"] == ["2027-01-04"] and "1/4" in dry["text"]


@pytest.mark.parametrize(
    "ins,expected",
    [([20.0, 20.0, 20.0], "ほとんど変わりませんでした"), ([22.0, 21.0, 20.0], "およそ0.5℃下がっていました")],
)
def test_in_vs_out_wording(ins, expected):
    days = [{"out_max_c": o, "in_max_c": i} for o, i in zip([8.0, 10.0, 12.0], ins)]
    assert expected in svc.analyze_in_vs_out(days)["text"]


def test_analyses_without_data():
    empty = [{"sky": None, "midday_grid_w": None, "out_max_c": None, "in_max_c": None, "in_humidity_pct": None}]
    assert svc.analyze_sun_vs_cloud(empty)["enough_data"] is False
    assert svc.analyze_in_vs_out(empty)["pairs"] == 0
    assert "ありませんでした" in svc.analyze_dryness(empty)["text"]
    one_sky = [{"sky": "sunny", "midday_grid_w": -100.0}]
    assert "来週以降" in svc.analyze_sun_vs_cloud(one_sky)["text"]


def test_home_tables_missing_do_not_break(tmp_path, monkeypatch):
    """家の記録が読めなくても(表が無い・DBが無い)、集計は空の日で返る。"""
    monkeypatch.setattr(config, "SQLITE_DB_PATH", str(tmp_path / "missing.db"))
    assert svc.load_indoor_climate(LAST_WEEK, date(2027, 1, 11)) == []
    assert svc.load_weather(LAST_WEEK, date(2027, 1, 11)) == {}


# --- 速報 ---

@freeze_time(NOW)
def test_generate_weekly_report_once(home_data):
    qid = svc.add_question("雲の日は太陽光が減る?", "kodomo")
    _insert(home_data, "UPDATE lab_questions SET asked_on = ? WHERE id = ?", [("2027-01-05", qid)])
    eid = svc.add_experiment(qid, "くもりは半分", "天気とくらべる", "sun_vs_cloud")
    _insert(home_data, "UPDATE lab_experiments SET started_on = ? WHERE id = ?", [("2027-01-05", eid)])
    svc.record_result(eid, "くもりは買っていた", "miss")

    report = svc.generate_weekly_report()
    assert report["week_start"] == "2027-01-04"
    assert report["title"] == "研究速報 第1号(1/4〜1/10)"
    body = report["body"]
    for heading in ("■ 今週の問い", "■ 仮説とやり方", "■ やったこと", "■ 結果", "■ 外れた仮説", "■ 次の問い"):
        assert heading in body
    assert "雲の日は太陽光が減る?(こども)" in body
    assert "「くもりは半分」は外れでした" in body
    assert "室温は7日、昼の電気は7日、天気は7日" in body
    # 結果の先頭は、実験にひも付けた調べ方
    results = body.split("■ 結果")[1]
    assert results.index("昼(10時〜14時)") < results.index("家の中の最高気温")

    again = svc.generate_weekly_report(LAST_WEEK)
    assert again["id"] == report["id"] and _count(home_data, "lab_reports") == 1
    assert svc.generate_weekly_report(LAST_WEEK, overwrite=True)["id"] == report["id"]
    summary = json.loads(report["summary_json"])
    assert summary["questions"][0]["asked_by"] == "kodomo"


@freeze_time(NOW)
def test_report_refuses_unfinished_week(isolated_db):
    with pytest.raises(ValueError, match="まだ終わっていません"):
        svc.generate_weekly_report(date(2027, 1, 11))


@freeze_time(NOW)
def test_report_numbering_and_empty_week(isolated_db):
    first = svc.generate_weekly_report(date(2026, 12, 28))
    second = svc.generate_weekly_report(LAST_WEEK)
    assert "第1号" in first["title"] and "第2号" in second["title"]
    assert "今週は問いがありませんでした" in second["body"]
    assert "まだ実験がありません" in second["body"]
    assert any(q in second["body"] for q in svc.STARTER_QUESTIONS)


@freeze_time(NOW)
def test_written_report_is_kept_beside_the_draft(home_data):
    svc.generate_weekly_report(LAST_WEEK)
    written = svc.save_written_report(LAST_WEEK, "速報 第1号", "本文です", "claude")
    assert written["source"] == "claude"
    reports = svc.list_reports()
    assert [r["source"] for r in reports] == ["claude", "auto"]
    with pytest.raises(ValueError):
        svc.save_written_report(LAST_WEEK, "題", "本文", "auto")


def test_next_question_ideas_points_at_missing_weather():
    summary = {"analyses": {"sun_vs_cloud": {"by_sky": {"sunny": {"days": 2, "midday_grid_w": -500}}}}}
    ideas = svc.next_question_ideas(summary, LAST_WEEK)
    assert ideas[0].startswith("くもりの日の昼は")
    assert len(ideas) == 2


# --- 自動の下書き(スケジューラ) ---

@freeze_time(NOW)
def test_weekly_job_creates_last_week_once(home_data):
    assert lab_weekly_report_job.main() == 0
    assert lab_weekly_report_job.main() == 0
    assert _count(home_data, "lab_reports") == 1


def test_weekly_job_never_fails(monkeypatch):
    def boom(_week):
        raise RuntimeError("db locked")
    monkeypatch.setattr(svc, "get_report", boom)
    assert lab_weekly_report_job.main() == 0


def test_weekly_job_is_scheduled():
    import scheduler_boot
    task = next(t for t in scheduler_boot.TASKS if t["script"] == "monitors/lab_weekly_report_job.py")
    assert task["interval"] == 3600


# --- 画面とAPI ---

@freeze_time(NOW)
def test_api_flow(api_client, home_data):
    res = api_client.post("/api/lab/questions", json={"question": "雲の日は?", "asked_by": "kodomo"})
    assert res.status_code == 200
    qid = res.json()["id"]
    assert api_client.post("/api/lab/questions", json={"question": "", "asked_by": "kodomo"}).status_code == 400

    res = api_client.post("/api/lab/experiments", json={
        "question_id": qid, "hypothesis": "減る", "method": "くらべる", "analysis": "sun_vs_cloud"})
    assert res.status_code == 200
    eid = res.json()["id"]
    assert api_client.post("/api/lab/experiments", json={
        "question_id": 999, "hypothesis": "減る", "method": "くらべる"}).status_code == 404
    assert api_client.post("/api/lab/experiments", json={
        "question_id": qid, "hypothesis": "減る", "method": "くらべる", "analysis": "x"}).status_code == 400

    assert api_client.post(f"/api/lab/experiments/{eid}/result",
                           json={"result": "減った", "outcome": "hit"}).status_code == 200
    assert api_client.post("/api/lab/experiments/999/result",
                           json={"result": "減った", "outcome": "hit"}).status_code == 404
    assert api_client.post(f"/api/lab/experiments/{eid}/result",
                           json={"result": "減った", "outcome": "?"}).status_code == 400

    res = api_client.post("/api/lab/reports", json={})
    assert res.status_code == 200 and res.json()["week_start"] == "2027-01-04"
    assert api_client.post("/api/lab/reports", json={"week": "2027-01-11"}).status_code == 400
    assert api_client.post("/api/lab/reports", json={"week": "きのう"}).status_code == 400

    res = api_client.post("/api/lab/reports/written", json={
        "week": "2027-01-04", "title": "速報", "body": "本文", "source": "person"})
    assert res.status_code == 200 and res.json()["source"] == "person"
    assert api_client.post("/api/lab/reports/written", json={
        "week": "2027-01-04", "title": "速報", "body": "本文", "source": "auto"}).status_code == 400

    summary = api_client.get("/api/lab/weekly-summary", params={"week": "2027-01-06"}).json()
    assert summary["week_start"] == "2027-01-04" and len(summary["days"]) == 7
    assert api_client.get("/api/lab/weekly-summary").json()["week_start"] == "2027-01-04"

    assert api_client.post("/api/lab/measurements", json={"kind": "空の明るさ", "value": 0.5}).status_code == 200
    assert api_client.post("/api/lab/measurements",
                           json={"kind": "空の明るさ", "value": 0.5, "measured_at": "x"}).status_code == 400

    assert api_client.post(f"/api/lab/questions/{qid}/close").status_code == 200
    assert api_client.post("/api/lab/questions/999/close").status_code == 404


@freeze_time(NOW)
def test_lab_page_renders(api_client, home_data):
    qid = svc.add_question("雲の日は<b>?</b>", "kodomo")
    svc.add_experiment(qid, "減る", "くらべる", "sun_vs_cloud")
    res = api_client.get(f"{config.DASHBOARD_BASE_PATH}/lab")
    assert res.status_code == 200
    page = res.text
    assert "わが家の研究所" in page and "lab.js" in page
    assert "雲の日は&lt;b&gt;?&lt;/b&gt;" in page  # 問いはエスケープする
    assert 'data-lab-form="result"' in page
    assert "先週(1/4(月)から)の速報をつくる" in page
    assert "1/11(月)" in page  # 今週の表は今日まで

    svc.generate_weekly_report()
    page = api_client.get(f"{config.DASHBOARD_BASE_PATH}/lab").text
    assert "研究速報 第1号" in page and "の速報をつくる" not in page


@freeze_time(NOW)
def test_lab_page_without_question(api_client, isolated_db):
    page = api_client.get(f"{config.DASHBOARD_BASE_PATH}/lab").text
    assert "まだ問いがありません" in page
    assert 'data-lab-form="experiment"' not in page


def test_page_pieces():
    done = {"id": 1, "hypothesis": "減る", "method": "くらべる", "analysis": None, "outcome": "hit", "result": "減った"}
    assert "当たり" in lab_page_service._render_experiment(done)
    closed = [{"status": "closed", "asked_on": "2027-01-04", "question": "雨は?", "asked_by": "otona"}]
    assert "これまでの問い" in lab_page_service.render_past_questions(closed)
    assert lab_page_service.render_past_questions([]) == ""
    assert lab_page_service._watts(-120.0) == "売 120W" and lab_page_service._watts(None) == "—"
    reports = [{"title": "速報", "body": "本文", "source": "claude", "week_start": "2027-01-04"}]
    html = lab_page_service.render_reports_section(reports, last_week=LAST_WEEK, has_last_week=True, api_base="/api/lab")
    assert "Claudeが書いた版" in html and "weekly-summary?week=2027-01-04" in html


def test_life_page_links_to_lab():
    page = dashboard_page_service.render_life_page([], dashboard_path="/dashboard/", lab_question="雨は?")
    assert 'href="/dashboard/lab"' in page and "今週の問い: 雨は?" in page
    assert "家族で問いを出して" in dashboard_page_service.render_life_page([], dashboard_path="/dashboard/")


def test_life_route_survives_lab_errors(api_client, monkeypatch):
    def boom():
        raise sqlite3.OperationalError("no such table: lab_questions")
    monkeypatch.setattr(svc, "current_question", boom)
    res = api_client.get(f"{config.DASHBOARD_BASE_PATH}/life")
    assert res.status_code == 200 and "わが家の研究所" in res.text


def test_lab_js_is_served():
    assert dashboard_page_service.resolve_static_asset("lab.js") is not None


@freeze_time(NOW)
def test_list_experiments_all_questions(isolated_db):
    q1, q2 = svc.add_question("雨は?", "kodomo"), svc.add_question("風は?", "otona")
    svc.add_experiment(q1, "仮説1", "方法1")
    svc.add_experiment(q2, "仮説2", "方法2")
    assert [e["hypothesis"] for e in svc.list_experiments()] == ["仮説2", "仮説1"]
    assert [e["hypothesis"] for e in svc.list_experiments(q1)] == ["仮説1"]
