"""休日に朝のやることを終えた日は、宿題などを終えたあとの自由時間が夕方の締切(18:00)の
あとも続くことのテスト(要件確認済み、2026-12-31: 朝に家族で出かけると朝の自由時間が
なくなるため。宿題を先にする順番は変えない)。"""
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


def _afternoon_path(day: int) -> tuple[str, ...]:
    """その日の午後の、自由時間より前の一本道のステップ(休日に済み扱いのものは除く)。"""
    pm = routine_service.get_today_state('son', now=_at(day, 14, 1))['flows']['pm']
    keys = []
    for step in pm['steps']:
        if step['is_checkpoint']:
            break
        if not step['hidden'] and step['status'] != 'done':
            keys.append(step['key'])
    return tuple(keys)


def _afternoon(when: datetime.datetime, keys) -> None:
    for key in keys:
        routine_service.complete_step('son', 'pm', key, now=when)


def _free(when: datetime.datetime) -> bool:
    return routine_service.is_user_currently_in_free_time('son', now=when)


def _saturday_morning_done() -> None:
    _morning(_at(SATURDAY, 8))
    routine_service.process_deadlines(now=_at(SATURDAY, 12, 1))


def test_homework_still_comes_first(son):
    """朝を終えた休日でも、宿題などを終えるまでは自由時間にならない。"""
    _saturday_morning_done()
    assert _free(_at(SATURDAY, 14, 1)) is False


def test_offday_morning_done_extends_evening_free_time(son):
    _saturday_morning_done()
    _afternoon(_at(SATURDAY, 15), _afternoon_path(SATURDAY))
    assert _free(_at(SATURDAY, 15, 1)) is True
    routine_service.process_deadlines(now=_at(SATURDAY, 18, 1))
    # 締切(18:00)のあとも続く。20時以降に券を使えないことは inventory_service が判定する。
    assert _free(_at(SATURDAY, 18, 2)) is True
    assert _free(_at(SATURDAY, 19, 50)) is True


def test_offday_morning_not_done_ends_at_the_deadline(son):
    """朝のやることが残ったまま朝の締切を過ぎた日は、今までどおり18:00まで。"""
    _morning(_at(SATURDAY, 8), MORNING[:-1])
    routine_service.process_deadlines(now=_at(SATURDAY, 12, 1))
    _afternoon(_at(SATURDAY, 15), _afternoon_path(SATURDAY))
    assert _free(_at(SATURDAY, 15, 1)) is True
    routine_service.process_deadlines(now=_at(SATURDAY, 18, 1))
    assert _free(_at(SATURDAY, 18, 2)) is False


def test_weekday_is_unchanged(son):
    _morning(_at(THURSDAY, 7), WEEKDAY_MORNING)
    routine_service.process_deadlines(now=_at(THURSDAY, 7, 51))
    assert _free(_at(THURSDAY, 15)) is False
    _afternoon(_at(THURSDAY, 15), _afternoon_path(THURSDAY))
    assert _free(_at(THURSDAY, 15, 1)) is True
    routine_service.process_deadlines(now=_at(THURSDAY, 17, 31))
    assert _free(_at(THURSDAY, 17, 32)) is False
