"""休日に朝のやることを終えた日は、午後のすごろくが始まると宿題の前でも自由時間になることのテスト
(要件確認済み、2026-12-31: 朝に家族で出かけると朝の自由時間がなくなり、宿題を終えるまで
YouTubeの券が使えなかったため)。"""
import datetime

import pytest

from core.database import get_db_cursor
from services.quest.locks import JST
from services.routine_service import routine_service

MORNING = ('meal', 'clothes', 'wash', 'teeth', 'toilet', 'print')
WEEKDAY_MORNING = ('meal', 'clothes', 'wash', 'teeth', 'toilet')
SATURDAY = 21  # 2026-11-21(土)
THURSDAY = 19  # 2026-11-19(木)


def _at(day: int, hour: int, minute: int = 0) -> datetime.datetime:
    return datetime.datetime(2026, 11, day, hour, minute, tzinfo=JST)


@pytest.fixture
def son(isolated_db):
    with get_db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO quest_users (user_id, name, job_class, level, exp, gold, role) "
            "VALUES ('son', 'テスト', 'Novice', 1, 0, 0, 'role_child')"
        )


def _morning(when: datetime.datetime, keys=MORNING) -> None:
    for key in keys:
        routine_service.complete_step('son', 'am', key, now=when)


def _free(when: datetime.datetime) -> bool:
    return routine_service.is_user_currently_in_free_time('son', now=when)


def test_offday_morning_done_gives_free_time_before_homework(son):
    _morning(_at(SATURDAY, 8))
    assert _free(_at(SATURDAY, 8, 1)) is True
    routine_service.process_deadlines(now=_at(SATURDAY, 12, 1))
    # お昼(12〜14時)はテレビも券もおやすみ。午後のすごろくはまだ始まっていない。
    assert _free(_at(SATURDAY, 13, 30)) is False
    # 14時からは、宿題をしていなくても自由時間。
    assert _free(_at(SATURDAY, 14, 1)) is True
    assert routine_service.get_today_state('son', now=_at(SATURDAY, 14, 1))['flows']['pm']['in_free_time'] is False
    assert _free(_at(SATURDAY, 17, 59)) is True


def test_offday_carryover_ends_at_the_evening_deadline(son):
    """夕方の自由時間の終わり(休日18:00)は延ばさない。"""
    _morning(_at(SATURDAY, 8))
    routine_service.process_deadlines(now=_at(SATURDAY, 12, 1))
    routine_service.process_deadlines(now=_at(SATURDAY, 18, 1))
    assert _free(_at(SATURDAY, 18, 2)) is False
    assert _free(_at(SATURDAY, 19, 30)) is False


def test_offday_morning_not_done_keeps_homework_first(son):
    routine_service.process_deadlines(now=_at(SATURDAY, 12, 1))
    assert _free(_at(SATURDAY, 14, 1)) is False


def test_offday_morning_partly_done_does_not_count(son):
    """朝のやることが1つでも残ったまま締切(12:00)を過ぎた日は、今までどおり宿題が先。

    朝のチェックリストは締切後に押せないため、出かける前に全部終えておく必要がある。
    """
    _morning(_at(SATURDAY, 8), MORNING[:-1])
    routine_service.process_deadlines(now=_at(SATURDAY, 12, 1))
    assert _free(_at(SATURDAY, 14, 1)) is False


def test_weekday_is_unchanged(son):
    _morning(_at(THURSDAY, 7), WEEKDAY_MORNING)
    routine_service.process_deadlines(now=_at(THURSDAY, 7, 51))
    assert _free(_at(THURSDAY, 15)) is False
