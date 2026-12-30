# MY_HOME_SYSTEM/tests/test_gear_service.py
"""「はぐるまで あそぶ」の可否と1日の持ち時間の回帰テスト(要件確認済み、2026-12-30)。"""
import datetime

import pytest
from freezegun import freeze_time

from core.database import get_db_cursor
from services.quest.gear_service import get_gear_state
from services.quest.locks import JST
from services.routine_service import routine_service

WEEKDAY_NAP = datetime.datetime(2026, 11, 10, 14, 0, tzinfo=JST)  # 火曜
WEEKDAY_EVENING = datetime.datetime(2026, 11, 10, 17, 0, tzinfo=JST)


def _set_free_time(monkeypatch, value: bool) -> None:
    monkeypatch.setattr(routine_service, "is_user_currently_in_free_time", lambda *a, **k: value)


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (datetime.datetime(2026, 11, 10, 17, 0, tzinfo=JST), 5 * 60),  # 火曜
        (datetime.datetime(2026, 11, 14, 17, 0, tzinfo=JST), 15 * 60),  # 土曜
        (datetime.datetime(2026, 11, 15, 17, 0, tzinfo=JST), 15 * 60),  # 日曜
        (datetime.datetime(2026, 11, 3, 17, 0, tzinfo=JST), 15 * 60),  # 火曜・文化の日
    ],
)
def test_daily_limit_is_5_minutes_on_weekdays_and_15_on_offdays(monkeypatch, day, expected):
    _set_free_time(monkeypatch, True)
    state = get_gear_state("son", day)
    assert state["daily_limit_seconds"] == expected
    assert state["date"] == day.strftime("%Y-%m-%d")


def test_son_can_play_only_in_free_time(monkeypatch):
    _set_free_time(monkeypatch, False)
    assert get_gear_state("son", WEEKDAY_EVENING)["can_play"] is False
    _set_free_time(monkeypatch, True)
    assert get_gear_state("son", WEEKDAY_EVENING)["can_play"] is True


def test_daughter_can_play_outside_free_time_but_not_during_weekday_nap(monkeypatch):
    _set_free_time(monkeypatch, False)
    evening = get_gear_state("daughter", WEEKDAY_EVENING)
    assert evening["can_play"] is True
    assert evening["nap_block_ends_at"] is None

    nap = get_gear_state("daughter", WEEKDAY_NAP)
    assert nap["can_play"] is False
    assert nap["nap_block_ends_at"] == "15:00"


@freeze_time("2026-11-09 15:30:00")  # = JST 2026-11-10 00:30(UTCではまだ前日)
def test_endpoint_uses_jst_date_and_writes_nothing(isolated_db, api_client):
    with get_db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO quest_users (user_id, name, job_class, level, exp, gold, role) "
            "VALUES ('son', 'son', 'Novice', 1, 0, 0, 'role_child')"
        )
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
        "nap_block_ends_at": None,
        "daily_limit_seconds": 300,
    }
