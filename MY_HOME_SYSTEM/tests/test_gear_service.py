# MY_HOME_SYSTEM/tests/test_gear_service.py
"""「はぐるまで あそぶ」の可否と1日の持ち時間の回帰テスト(要件確認済み、2026-12-30)。"""
import datetime
import random
import re
from collections import Counter
from pathlib import Path

import pytest
from fastapi import HTTPException
from freezegun import freeze_time

from core.database import get_db_cursor
from core.jp_holidays import is_offday
from services.quest.gear_service import (
    PLUSH_KINDS, SOUVENIR_KINDS, SPECIAL_GEAR_KINDS, _choose_kind, draw_special_gear,
    exchange_medal_for_draw, get_gear_state,
)
from services.quest.locks import JST
from services.routine_service import routine_service

AFTERNOON = datetime.datetime(2026, 11, 10, 16, 0, tzinfo=JST)  # 火曜


@pytest.fixture(autouse=True)
def _db(isolated_db):
    """get_gear_state はすごろくの進み具合とガチャの記録をDBから読む。"""


@pytest.fixture
def son():
    with get_db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO quest_users (user_id, name, job_class, level, exp, gold, role) "
            "VALUES ('son', 'son', 'Novice', 1, 0, 100, 'role_child')"
        )


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (datetime.datetime(2026, 11, 10, 17, 0, tzinfo=JST), 5 * 60),  # 火曜
        (datetime.datetime(2026, 11, 14, 17, 0, tzinfo=JST), 10 * 60),  # 土曜
        (datetime.datetime(2026, 11, 15, 17, 0, tzinfo=JST), 10 * 60),  # 日曜
        (datetime.datetime(2026, 11, 3, 17, 0, tzinfo=JST), 10 * 60),  # 火曜・文化の日
    ],
)
def test_daily_limit_is_5_minutes_on_weekdays_and_10_on_offdays(day, expected, son):
    state = get_gear_state("son", day)
    assert state["daily_limit_seconds"] == expected
    assert state["date"] == day.strftime("%Y-%m-%d")


@freeze_time("2026-11-09 20:30:00")  # = JST 2026-11-10 05:30(UTCではまだ前日)
def test_endpoint_uses_jst_date_and_writes_nothing(son, api_client):
    with get_db_cursor() as cur:
        tables = [r["name"] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")]

        def counts():
            return {t: cur.execute(f'SELECT COUNT(*) AS c FROM "{t}"').fetchone()["c"] for t in tables}

        before = counts()
        res = api_client.get("/api/quest/gear/son")
        assert counts() == before

    assert res.status_code == 200
    assert res.json() == {
        "date": "2026-11-10",
        "can_play": False,
        "daily_limit_seconds": 300,
        "seconds_until_play_end": 15 * 3600 + 30 * 60,
        "special_draws_left": 0,
        "special_kinds": [],
        "medal_draws_left_today": 3,
    }


# --- 遊べるのは宿題と夜のすごろくが全部終わってから ---
def test_can_play_after_the_whole_night_checklist(son):
    night = AFTERNOON.replace(hour=18)
    routine_service.process_deadlines(night)
    steps = ["dinner", "bath", "nightclothes", "nightteeth", "tomorrow_prep"]
    for step in steps:
        assert get_gear_state("son", night)["can_play"] is False
        routine_service.complete_step("son", "pm", step, now=night)
    # 宿題かピアノが残っていれば遊べない。遅れて終えれば、その場で遊べるようになる。
    for step in ("homework", "piano"):
        assert get_gear_state("son", night)["can_play"] is False
        routine_service.complete_step("son", "pm", step, now=night)
    assert get_gear_state("son", night)["can_play"] is True

    assert get_gear_state("son", night + datetime.timedelta(days=1))["can_play"] is False


# --- 遊べるのは21時まで(要件確認済み、2026-12-31・2027-01-01) ---
@pytest.mark.parametrize("day", [10, 14])  # 火曜・土曜
def test_gear_play_ends_at_21(son, day):
    night = AFTERNOON.replace(day=day, hour=20, minute=59, second=59)
    for step in ("homework", "piano", "dinner", "bath", "nightclothes", "nightteeth", "tomorrow_prep"):
        routine_service.complete_step("son", "pm", step, now=night)
    assert get_gear_state("son", night)["can_play"] is True

    nine = AFTERNOON.replace(day=day, hour=21)
    state = get_gear_state("son", nine)
    assert state["can_play"] is False
    assert state["special_draws_left"] > 0  # ガチャは21時を過ぎても引ける
    # 0時を過ぎても、朝5時までは前の日の続きなので遊べないまま。
    assert get_gear_state("son", nine + datetime.timedelta(hours=4))["can_play"] is False


@pytest.mark.parametrize(
    ("hour", "minute", "second", "expected"),
    [(20, 58, 0, 120), (20, 59, 59, 1), (21, 0, 0, 0), (23, 0, 0, 0), (4, 59, 0, 0), (5, 0, 0, 16 * 3600)],
)
def test_seconds_until_play_end(son, hour, minute, second, expected):
    now = AFTERNOON.replace(hour=hour, minute=minute, second=second)
    assert get_gear_state("son", now)["seconds_until_play_end"] == expected


def test_adults_have_no_play_end():
    with get_db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO quest_users (user_id, name, job_class, level, exp, gold, role) "
            "VALUES ('mom', 'mom', 'Novice', 1, 0, 100, 'role_adult')"
        )
    assert get_gear_state("mom", AFTERNOON)["seconds_until_play_end"] is None


# --- とくべつガチャ(「宿題」と、夜のチェックリスト全部で1回ずつ) ---
def _do_homework(now):
    for step in ("handwash", "unpack", "homework"):
        routine_service.complete_step("son", "pm", step, now=now)


def _left(now):
    return get_gear_state("son", now)["special_draws_left"]


def test_special_draw_once_per_homework(son):
    assert _left(AFTERNOON) == 0
    with pytest.raises(HTTPException) as e:
        draw_special_gear("son", AFTERNOON)
    assert e.value.status_code == 409

    _do_homework(AFTERNOON)
    assert _left(AFTERNOON) == 1
    kind = draw_special_gear("son", AFTERNOON)["kind"]
    state = get_gear_state("son", AFTERNOON)
    assert (state["special_draws_left"], state["special_kinds"]) == (0, [kind])
    with pytest.raises(HTTPException):
        draw_special_gear("son", AFTERNOON)


def test_homework_after_the_deadline_also_counts(son):
    late = AFTERNOON.replace(hour=19)
    routine_service.process_deadlines(late)
    routine_service.complete_step("son", "pm", "homework", now=late)
    assert _left(late) == 1


def test_undrawn_chance_is_kept_for_a_week(son):
    _do_homework(AFTERNOON)
    assert _left(AFTERNOON + datetime.timedelta(days=6)) == 1
    assert _left(AFTERNOON + datetime.timedelta(days=7)) == 0


NIGHT_STEPS = ("dinner", "bath", "nightclothes", "nightteeth")


@pytest.mark.parametrize(
    ("user_id", "friday_steps", "weekend_steps"),
    [
        ("son", ("handwash", "unpack", "homework"), ("piano",)),
        ("daughter", ("handwash", "snack", "homework"), ()),
    ],
)
def test_weekend_without_homework_gives_a_draw_after_the_night_steps(isolated_db, user_id, friday_steps, weekend_steps):
    """金曜に宿題を終えて土日に出なくても、土日それぞれ夜の1回を引ける(要件確認済み、2026-12-30)。"""
    with get_db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO quest_users (user_id, name, job_class, level, exp, gold, role) "
            "VALUES (?, ?, 'Novice', 1, 0, 100, 'role_child')",
            (user_id, user_id),
        )
    friday = datetime.datetime(2026, 11, 13, 16, 0, tzinfo=JST)
    for step in friday_steps:
        routine_service.complete_step(user_id, "pm", step, now=friday)
    draw_special_gear(user_id, friday)

    for days in (1, 2):
        noon = friday + datetime.timedelta(days=days)
        night = noon.replace(hour=18, minute=30)
        for step in weekend_steps:
            routine_service.complete_step(user_id, "pm", step, now=noon)
        assert get_gear_state(user_id, noon)["special_draws_left"] == 0  # 済み扱いの宿題だけでは引けない
        routine_service.process_deadlines(night)
        remaining = [*NIGHT_STEPS, *(("tomorrow_prep",) if user_id == "son" else ())]
        for step in remaining:
            assert get_gear_state(user_id, night)["special_draws_left"] == 0
            routine_service.complete_step(user_id, "pm", step, now=night)
        state = get_gear_state(user_id, night)
        assert (state["can_play"], state["special_draws_left"]) == (True, 1)
        draw_special_gear(user_id, night)
        assert get_gear_state(user_id, night)["special_draws_left"] == 0


def _finish_night(user_id, now):
    """夜のチェックリストを全部終える。"""
    routine_service.process_deadlines(now)
    pm = routine_service.get_today_state(user_id, now)["flows"]["pm"]
    for step in pm["steps"]:
        if step["is_checklist"] and step["status"] != "done":
            routine_service.complete_step(user_id, "pm", step["key"], now=now)


def test_night_gives_a_second_draw_even_with_homework_left(son):
    """昼のやり残しがあっても、夜の1回は引ける。後から宿題を終えれば昼の1回も引ける。"""
    night = AFTERNOON.replace(hour=18)
    _finish_night("son", night)
    assert _left(night) == 1
    first = draw_special_gear("son", night)["kind"]
    assert _left(night) == 0
    routine_service.complete_step("son", "pm", "homework", now=night)
    assert _left(night) == 1
    second = draw_special_gear("son", night)["kind"]
    state = get_gear_state("son", night)
    assert (state["special_draws_left"], state["special_kinds"]) == (0, [first, second])
    with pytest.raises(HTTPException):
        draw_special_gear("son", night)


def test_undo_after_drawing_gives_no_extra_draw(son):
    _do_homework(AFTERNOON)
    night = AFTERNOON.replace(hour=18)
    _finish_night("son", night)
    assert _left(night) == 2
    draw_special_gear("son", night)
    draw_special_gear("son", night)
    for key in ("bath", "homework"):
        routine_service.undo_step("son", "pm", key, now=night)
        assert _left(night) == 0
        routine_service.complete_step("son", "pm", key, now=night)
        assert _left(night) == 0
    assert len(get_gear_state("son", night)["special_kinds"]) == 2


def test_night_draw_is_not_given_for_days_before_the_release(son):
    """反映より前の日は、宿題の1回だけ(migrations/0028 の has_night_draw)。"""
    _do_homework(AFTERNOON)
    night = AFTERNOON.replace(hour=18)
    _finish_night("son", night)
    with get_db_cursor(commit=True) as cur:
        cur.execute("UPDATE routine_progress SET has_night_draw = 0")
    assert _left(night) == 1
    # 宿題が出なかった日の1回(これまでのルール)は、そのまま引ける。
    with get_db_cursor(commit=True) as cur:
        cur.execute("""UPDATE routine_progress SET skipped_keys = '["homework"]'""")
    assert _left(night) == 0  # ピアノが残っている
    routine_service.complete_step("son", "pm", "piano", now=night)
    assert _left(night) == 1


def _finish_morning(user_id, now):
    am = routine_service.get_today_state(user_id, now)["flows"]["am"]
    keys = [step["key"] for step in am["steps"] if step["is_checklist"] and step["status"] != "done"]
    for key in keys:
        assert get_gear_state(user_id, now)["special_draws_left"] == 0
        routine_service.complete_step(user_id, "am", key, now=now)


@pytest.mark.parametrize("user_id", ["son", "daughter", "dad", "mom"])
@pytest.mark.parametrize("day", [10, 14])  # 火曜と土曜
def test_morning_gives_a_draw(isolated_db, user_id, day):
    with get_db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO quest_users (user_id, name, job_class, level, exp, gold, role) "
            "VALUES (?, ?, 'Novice', 1, 0, 100, ?)",
            (user_id, user_id, "role_adult" if user_id in ("dad", "mom") else "role_child"),
        )
    morning = datetime.datetime(2026, 11, day, 7, 0, tzinfo=JST)
    _finish_morning(user_id, morning)
    assert get_gear_state(user_id, morning)["special_draws_left"] == 1
    # 引き忘れても、締切の後や次の日に引ける。
    routine_service.process_deadlines(morning.replace(hour=13))
    assert get_gear_state(user_id, morning + datetime.timedelta(days=1))["special_draws_left"] == 1
    draw_special_gear(user_id, morning)
    assert get_gear_state(user_id, morning)["special_draws_left"] == 0


def test_unfinished_morning_gives_no_draw_after_the_deadline(son):
    morning = AFTERNOON.replace(hour=7)
    routine_service.complete_step("son", "am", "meal", now=morning)
    late = AFTERNOON.replace(hour=8)
    routine_service.process_deadlines(late)
    assert _left(late) == 0
    with pytest.raises(HTTPException):
        routine_service.complete_step("son", "am", "wash", now=late)
    assert _left(late) == 0


def test_three_draws_a_day_and_undo_gives_no_extra(son):
    morning = AFTERNOON.replace(hour=7)
    _finish_morning("son", morning)
    first = draw_special_gear("son", morning)["kind"]
    routine_service.undo_step("son", "am", "meal", now=morning)
    routine_service.complete_step("son", "am", "meal", now=morning)
    assert _left(morning) == 0
    _do_homework(AFTERNOON)
    night = AFTERNOON.replace(hour=18)
    _finish_night("son", night)
    assert _left(night) == 2
    kinds = [first] + [draw_special_gear("son", night)["kind"] for _ in range(2)]
    state = get_gear_state("son", night)
    assert (state["special_draws_left"], state["special_kinds"], len(set(kinds))) == (0, kinds, 3)
    with pytest.raises(HTTPException):
        draw_special_gear("son", night)


def test_morning_draw_is_not_given_for_days_before_the_release(son):
    morning = AFTERNOON.replace(hour=7)
    _finish_morning("son", morning)
    with get_db_cursor(commit=True) as cur:
        cur.execute("UPDATE routine_progress SET has_morning_draw = 0")
    assert _left(morning) == 0


def test_all_kinds_come_without_duplicates_then_stop(son):
    first = datetime.datetime(2027, 1, 13, 16, 0, tzinfo=JST)
    wednesdays = [first + datetime.timedelta(days=7 * i) for i in range(len(SPECIAL_GEAR_KINDS) + 12)]
    days = [day for day in wednesdays if not is_offday(day.date())]  # 祝日は宿題が出ない
    kinds = []
    for now in days[:len(SPECIAL_GEAR_KINDS)]:
        _do_homework(now)
        kinds.append(draw_special_gear("son", now)["kind"])
    assert sorted(kinds) == sorted(SPECIAL_GEAR_KINDS)
    now = days[len(SPECIAL_GEAR_KINDS)]
    _do_homework(now)
    assert _left(now) == 0


@freeze_time("2026-11-10 07:00:00")  # = JST 16:00
def test_draw_endpoint_does_not_touch_gold(son, api_client):
    _do_homework(datetime.datetime.now(JST))
    res = api_client.post("/api/quest/gear/son/draw")
    assert res.status_code == 200
    assert res.json()["kind"] in SPECIAL_GEAR_KINDS
    assert api_client.post("/api/quest/gear/son/draw").status_code == 409
    with get_db_cursor() as cur:
        user = cur.execute("SELECT gold, exp FROM quest_users WHERE user_id='son'").fetchone()
    assert (user["gold"], user["exp"]) == (100, 0)


def test_kinds_match_the_gear_app():
    html = (Path(__file__).resolve().parents[2] / "family-quest/public/gear/index.html").read_text(encoding="utf-8")
    assert re.findall(r"\{id:'(\w+)',name:'[^']+',r:4,", html) == list(SPECIAL_GEAR_KINDS)
    assert len(set(SPECIAL_GEAR_KINDS)) == 60
    for kind in SPECIAL_GEAR_KINDS:  # 絵が無いギアを出さない
        assert f"id==='{kind}'" in html or re.search(rf"^ {kind}\(\{{", html, re.M), kind


# --- 涼花は歯車のかわりに、ぬいぐるみと服(要件確認済み、2026-12-30) ---
def test_daughter_draws_plush_and_plays_after_the_four_night_steps(isolated_db):
    with get_db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO quest_users (user_id, name, job_class, level, exp, gold, role) "
            "VALUES ('daughter', 'daughter', 'Novice', 1, 0, 100, 'role_child')"
        )
    for step in ("handwash", "snack", "homework"):
        routine_service.complete_step("daughter", "pm", step, now=AFTERNOON)
    assert draw_special_gear("daughter", AFTERNOON)["kind"] in PLUSH_KINDS

    night = AFTERNOON.replace(hour=18)
    routine_service.process_deadlines(night)
    for step in ("dinner", "bath", "nightclothes", "nightteeth"):
        assert get_gear_state("daughter", night)["can_play"] is False
        routine_service.complete_step("daughter", "pm", step, now=night)
    assert get_gear_state("daughter", night)["can_play"] is True
    assert get_gear_state("daughter", night.replace(hour=20, minute=59))["can_play"] is True
    state = get_gear_state("daughter", night.replace(hour=21, minute=0))
    assert state["can_play"] is False
    assert state["special_draws_left"] > 0  # ガチャは21時を過ぎても引ける


def test_plush_kinds_match_the_plush_app():
    html = (Path(__file__).resolve().parents[2] / "family-quest/public/nui/index.html").read_text(encoding="utf-8")
    listed = re.search(r"const GACHA=\[([^\]]+)\]", html)
    assert listed is not None
    assert re.findall(r"'(\w+)'", listed.group(1)) == list(PLUSH_KINDS)
    assert len(PLUSH_KINDS) == len(set(PLUSH_KINDS)) == 61
    # 絵の定義が抜けていると、引いた瞬間に画面が止まる。
    drawn = set(re.findall(r"(\w+):\['[^']+','(?:#\w{6}|head|body|neck|back)'", html))
    assert set(PLUSH_KINDS) <= drawn


# --- 大人のおみやげガチャ ---
@pytest.fixture
def adults():
    with get_db_cursor(commit=True) as cur:
        for user_id in ("dad", "mom"):
            cur.execute(
                "INSERT INTO quest_users (user_id, name, job_class, level, exp, gold, role) "
                "VALUES (?, ?, 'Novice', 1, 0, 100, 'role_adult')",
                (user_id, user_id),
            )


def _finish(user_id, *keys, now=AFTERNOON):
    for key in keys:
        routine_service.complete_step(user_id, "pm", key, now=now)


def _draws(user_id, now=AFTERNOON):
    return get_gear_state(user_id, now)["special_draws_left"]


def test_mom_draws_after_cooking_and_can_always_open_the_book(adults):
    assert get_gear_state("mom", AFTERNOON)["can_play"] is True
    _finish("mom", "handwash", "snack")
    assert _draws("mom") == 0
    _finish("mom", "cook_dinner")
    assert _draws("mom") == 1
    kind = draw_special_gear("mom", AFTERNOON)["kind"]
    assert kind in SOUVENIR_KINDS
    assert _draws("mom") == 0
    assert get_gear_state("mom", AFTERNOON)["special_kinds"] == [kind]


def test_dad_draws_after_work_on_weekdays(adults):
    _finish("dad", "work")
    assert _draws("dad") == 1
    draw_special_gear("dad", AFTERNOON)
    assert _draws("dad") == 0  # 昼は1回まで


@pytest.mark.parametrize("user_id", ["dad", "mom"])
def test_adults_also_draw_after_the_night_checklist(adults, user_id):
    night = AFTERNOON.replace(hour=21)
    _finish_night(user_id, night)
    assert _draws(user_id, night) == 1
    draw_special_gear(user_id, night)
    assert _draws(user_id, night) == 0


def test_dad_draws_after_living_reset_on_offdays(adults):
    saturday = AFTERNOON.replace(day=14)
    _finish("dad", "kitchen_reset", now=saturday)
    assert _draws("dad", saturday) == 0  # 出ていない「お仕事」では引けない
    _finish("dad", "living_reset", now=saturday)
    assert _draws("dad", saturday) == 1


def test_souvenirs_are_three_rarities_for_each_prefecture():
    assert len(SOUVENIR_KINDS) == len(set(SOUVENIR_KINDS)) == 47 * 3
    assert SOUVENIR_KINDS[:3] == ("01n", "01r", "01s")
    assert SOUVENIR_KINDS[-1] == "47s"


def test_rarity_changes_how_often_a_souvenir_comes():
    random.seed(0)
    counts = Counter(_choose_kind(list(SOUVENIR_KINDS))[-1] for _ in range(4000))
    assert counts["n"] / 4000 == pytest.approx(0.70, abs=0.03)
    assert counts["r"] / 4000 == pytest.approx(0.25, abs=0.03)
    assert counts["s"] / 4000 == pytest.approx(0.05, abs=0.02)
    assert _choose_kind(["13s"]) == "13s"  # ほかを集め終わったら、残りだけから出る


def test_souvenir_book_has_every_prefecture():
    html = (Path(__file__).parents[2] / "family-quest" / "public" / "omiyage" / "index.html").read_text(encoding="utf-8")
    items = html.split("const ITEMS=[", 1)[1].split("\n];", 1)[0]
    rows = [line for line in items.splitlines() if line.strip()]
    assert len(rows) == 47
    assert all(line.count("','") >= 6 and line.count("['") == 3 for line in rows)


def test_souvenir_pictures_match_the_count_in_the_page():
    """絵は ITEMS の順に入れていく。枚数(ART)とファイルがずれると、絵が出ない・使われない札ができる。"""
    page = Path(__file__).parents[2] / "family-quest" / "public" / "omiyage"
    count = int(re.search(r"const ART=(\d+),", (page / "index.html").read_text(encoding="utf-8")).group(1))
    assert {path.stem for path in (page / "art").iterdir()} == set(SOUVENIR_KINDS[:count])


# --- ちいさなメダル1枚でガチャ1回。1人1日3枚まで(要件確認済み、2027-01-02) ---
def _set_medals(count, user_id="son"):
    with get_db_cursor(commit=True) as cur:
        cur.execute("UPDATE quest_users SET medal_count = ? WHERE user_id = ?", (count, user_id))


def _medals(user_id="son"):
    with get_db_cursor() as cur:
        return cur.execute("SELECT medal_count FROM quest_users WHERE user_id = ?", (user_id,)).fetchone()[0]


def _refused(now, user_id="son"):
    with pytest.raises(HTTPException) as e:
        exchange_medal_for_draw(user_id, now)
    assert e.value.status_code == 409
    return e.value.detail


def test_medal_gives_one_draw_and_double_tap_uses_only_one(son):
    _set_medals(2)
    state = exchange_medal_for_draw("son", AFTERNOON)
    assert (state["special_draws_left"], state["medal_draws_left_today"]) == (1, 2)
    _refused(AFTERNOON)  # まだ引いていないので、もう1枚は使えない
    assert _medals() == 1

    kind = draw_special_gear("son", AFTERNOON)["kind"]
    state = get_gear_state("son", AFTERNOON)
    assert (state["special_draws_left"], state["special_kinds"]) == (0, [kind])
    with pytest.raises(HTTPException):
        draw_special_gear("son", AFTERNOON)


def test_medal_draws_are_limited_to_three_a_day_until_5am(son):
    _set_medals(5)
    for _ in range(3):
        exchange_medal_for_draw("son", AFTERNOON)
        draw_special_gear("son", AFTERNOON)
    assert get_gear_state("son", AFTERNOON)["medal_draws_left_today"] == 0
    assert "1日3かい" in _refused(AFTERNOON)
    _refused(AFTERNOON + datetime.timedelta(hours=12))  # 朝4時は、まだ前の日の続き
    assert _medals() == 2
    exchange_medal_for_draw("son", AFTERNOON + datetime.timedelta(hours=13))
    assert _medals() == 1


def test_no_medal_no_draw(son):
    _set_medals(0)
    assert "たりません" in _refused(AFTERNOON)
    assert _medals() == 0


def test_routine_draw_goes_first_and_medal_draw_does_not_eat_it(son):
    _set_medals(1)
    exchange_medal_for_draw("son", AFTERNOON)
    _do_homework(AFTERNOON)
    assert _left(AFTERNOON) == 2
    draw_special_gear("son", AFTERNOON)
    # 期限のある宿題の分から減り、メダルの分は何日たっても残る。
    assert _left(AFTERNOON + datetime.timedelta(days=30)) == 1
    draw_special_gear("son", AFTERNOON + datetime.timedelta(days=30))


def test_medal_is_refused_while_a_routine_draw_is_left(son):
    _set_medals(1)
    _do_homework(AFTERNOON)
    assert "さきに" in _refused(AFTERNOON)
    assert _medals() == 1


def test_medal_is_not_used_after_the_collection_is_complete(son):
    _set_medals(1)
    with get_db_cursor(commit=True) as cur:
        cur.executemany(
            "INSERT INTO gear_medal_draws (user_id, exchanged_date, exchanged_at, kind, drawn_at) "
            "VALUES ('son', '2026-01-01', 'x', ?, 'x')", [(kind,) for kind in SPECIAL_GEAR_KINDS],
        )
    assert get_gear_state("son", AFTERNOON)["medal_draws_left_today"] is None
    assert "ぜんぶ" in _refused(AFTERNOON)
    assert _medals() == 1


def test_unused_medal_is_returned_when_a_routine_draw_takes_the_last_one(son):
    """メダルを使ったあと宿題の分が増え、そちらが最後の1つを取っても、メダルは戻る。"""
    last = SPECIAL_GEAR_KINDS[-1]
    with get_db_cursor(commit=True) as cur:
        cur.executemany(
            "INSERT INTO gear_medal_draws (user_id, exchanged_date, exchanged_at, kind, drawn_at) "
            "VALUES ('son', '2026-01-01', 'x', ?, 'x')", [(kind,) for kind in SPECIAL_GEAR_KINDS if kind != last],
        )
    _set_medals(1)
    exchange_medal_for_draw("son", AFTERNOON)
    assert _medals() == 0
    _do_homework(AFTERNOON)
    assert draw_special_gear("son", AFTERNOON)["kind"] == last
    assert _medals() == 1
    assert _left(AFTERNOON) == 0
    with get_db_cursor() as cur:
        left = cur.execute("SELECT COUNT(*) AS c FROM gear_medal_draws WHERE user_id = 'son' AND kind IS NULL").fetchone()
    assert left["c"] == 0


def test_adults_and_daughter_can_use_medals_too(adults):
    with get_db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO quest_users (user_id, name, role) VALUES ('daughter', 'd', 'role_child')")
    for user_id, kinds in (("mom", SOUVENIR_KINDS), ("dad", SOUVENIR_KINDS), ("daughter", PLUSH_KINDS)):
        _set_medals(1, user_id)
        exchange_medal_for_draw(user_id, AFTERNOON)
        assert draw_special_gear(user_id, AFTERNOON)["kind"] in kinds


def test_medal_endpoint(son, api_client):
    _set_medals(1)
    res = api_client.post("/api/quest/gear/son/medal")
    assert res.status_code == 200
    assert res.json()["special_draws_left"] == 1
    assert api_client.post("/api/quest/gear/son/medal").status_code == 409
    assert api_client.post("/api/quest/gear/nobody/medal").status_code == 404
    with get_db_cursor() as cur:
        row = cur.execute("SELECT gold, medal_count FROM quest_users WHERE user_id = 'son'").fetchone()
    assert (row["gold"], row["medal_count"]) == (100, 0)
