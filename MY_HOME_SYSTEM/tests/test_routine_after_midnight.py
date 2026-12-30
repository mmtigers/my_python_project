"""0時を過ぎても朝5時までは、前の日のすごろくの続きとして扱うことのテスト(要件確認済み、2026-12-30)。"""
import datetime

import pytest
from fastapi import HTTPException
from freezegun import freeze_time

import config
import quest_data
from core.database import get_db_cursor
from services import switchbot_service
from services.quest.gear_service import get_gear_state
from services.quest.locks import JST
from services.routine_service import routine_service

NIGHT = ('dinner', 'bath', 'nightclothes', 'nightteeth', 'tomorrow_prep')


def _at(day: int, hour: int, minute: int = 0) -> datetime.datetime:
    """2026年11月(19日=木、20日=金、21日=土)のJSTの時刻。"""
    return datetime.datetime(2026, 11, day, hour, minute, tzinfo=JST)


@pytest.fixture
def son(isolated_db):
    with get_db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO quest_users (user_id, name, job_class, level, exp, gold, role) "
            "VALUES ('son', 'テスト', 'Novice', 1, 0, 0, 'role_child')"
        )


def _gold() -> int:
    with get_db_cursor() as cur:
        return cur.execute("SELECT gold FROM quest_users WHERE user_id = 'son'").fetchone()['gold']


def _tap(when: datetime.datetime, *keys: str) -> None:
    for key in keys:
        routine_service.complete_step('son', 'pm', key, now=when)


def _pm(when: datetime.datetime) -> dict:
    return routine_service.get_today_state('son', now=when)['flows']['pm']


def test_sleep_can_be_pressed_and_undone_after_midnight(son):
    routine_service.process_deadlines(now=_at(19, 18))
    _tap(_at(19, 21), *NIGHT)
    before = _gold()

    _tap(_at(20, 0, 5), 'sleep')
    assert _pm(_at(20, 0, 6))['is_complete'] is True
    routine_service.undo_step('son', 'pm', 'sleep', now=_at(20, 0, 7))
    assert _gold() == before
    _tap(_at(20, 4, 59), 'sleep')
    rewarded = _gold()
    with pytest.raises(HTTPException):  # 2回目の報酬は無い
        _tap(_at(20, 4, 59), 'sleep')
    assert _gold() == rewarded

    # 記録は前の日の行に、押した時刻のまま残る。
    with get_db_cursor() as cur:
        event = cur.execute(
            "SELECT progress_date, occurred_at FROM routine_step_events WHERE step_key = 'sleep' ORDER BY id DESC"
        ).fetchone()
    assert (event['progress_date'], event['occurred_at']) == ('2026-11-19', _at(20, 4, 59).isoformat())


def test_new_day_starts_at_five(son):
    state = routine_service.get_today_state('son', now=_at(20, 5))
    assert state['date'] == '2026-11-20'
    assert state['flows']['am']['started'] is True
    assert state['flows']['pm']['started'] is False


def test_gear_play_time_does_not_reset_at_midnight(son):
    """0時で区切ると、夜更かしした日に次の日の持ち時間まで遊べてしまう。"""
    late = get_gear_state('son', _at(21, 0, 30))  # 土曜になっているが、金曜の続き
    assert (late['date'], late['daily_limit_seconds']) == ('2026-11-20', 5 * 60)
    assert get_gear_state('son', _at(21, 5))['date'] == '2026-11-21'


def test_homework_after_midnight_does_not_use_up_the_next_day_quest(son):
    """クエストの日付は0時で変わるので、申請すると次の日の分になってしまう。"""
    with get_db_cursor(commit=True) as cur:
        for quest in quest_data.QUESTS:
            if quest['id'] in (1021, 1023):
                cur.execute(
                    "INSERT INTO quest_master (quest_id, title, quest_type, target_user, exp_gain, gold_gain, day_of_week, reset_period) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (quest['id'], quest['title'], quest['type'], quest['target'], quest['exp'], quest['gold'],
                     quest.get('days'), quest.get('reset_period', 'daily')),
                )
    routine_service.process_deadlines(now=_at(19, 18))
    with freeze_time(_at(20, 0, 10)):
        _tap(_at(20, 0, 10), 'homework', 'tomorrow_prep')
    with get_db_cursor() as cur:
        assert cur.execute("SELECT COUNT(*) AS n FROM quest_history").fetchone()['n'] == 0


class TestFreeTimeAfterLateHomework:
    """締切後に宿題などを終えた日は、テレビと同じくYouTubeの券も使える。"""

    PATH = ('handwash', 'unpack', 'homework', 'piano')

    def test_free_time_starts_when_the_path_is_done(self, son):
        routine_service.process_deadlines(now=_at(19, 17, 31))
        _tap(_at(19, 18), *self.PATH[:-1])
        assert routine_service.is_user_currently_in_free_time('son', now=_at(19, 18, 1)) is False
        _tap(_at(19, 18, 2), self.PATH[-1])
        assert routine_service.is_user_currently_in_free_time('son', now=_at(19, 18, 3)) is True
        _tap(_at(19, 19), *NIGHT, 'sleep')
        assert routine_service.is_user_currently_in_free_time('son', now=_at(19, 19, 1)) is False

    def test_finishing_in_time_still_ends_at_the_deadline(self, son):
        """締切までに終えた日の区切りは変えない。取り消して押し直しても延びない。"""
        _tap(_at(19, 15), *self.PATH)
        assert routine_service.is_user_currently_in_free_time('son', now=_at(19, 17, 29)) is True
        routine_service.process_deadlines(now=_at(19, 17, 31))
        assert routine_service.is_user_currently_in_free_time('son', now=_at(19, 17, 32)) is False
        routine_service.undo_step('son', 'pm', 'homework', now=_at(19, 17, 33))
        _tap(_at(19, 17, 34), 'homework')
        assert routine_service.is_user_currently_in_free_time('son', now=_at(19, 17, 35)) is False


@pytest.mark.parametrize(('when', 'sent'), [
    (_at(19, 19, 59), True), (_at(19, 20), False), (_at(20, 0, 30), False), (_at(20, 4, 59), False), (_at(20, 5), True),
])
def test_tv_is_not_turned_on_at_night_even_on_weekdays(monkeypatch, when, sent):
    calls = []
    monkeypatch.setattr(config, 'TV_PLUG_DEVICE_ID', 'plug')
    monkeypatch.setattr(switchbot_service.threading, 'Thread', lambda **kw: type('T', (), {'start': lambda self: calls.append(kw)})())
    with freeze_time(when):
        switchbot_service.trigger_tv_unlock('test')
    assert bool(calls) is sent
