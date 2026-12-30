"""智矢がすごろくの「宿題」などを終えたとき、宿題のクエストも申請されることのテスト。"""
import datetime

import pytest
from freezegun import freeze_time

import quest_data
from core.database import get_db_cursor
from routine_data import SON_ROUTINE_FLOWS, STEP_LINKED_QUESTS
from services.quest.approval_service import ApprovalService
from services.quest.quest_service import QuestService
from services.routine_service import routine_service

JST = datetime.timezone(datetime.timedelta(hours=9), 'JST')
WEEKDAY_QUEST, OFFDAY_QUEST = 1021, 1023


def _at(day: int, hour: int, minute: int = 0) -> datetime.datetime:
    """2026年11月(19日=木、20日=金、21日=土)のJSTの時刻。"""
    return datetime.datetime(2026, 11, day, hour, minute, tzinfo=JST)


@pytest.fixture
def son(isolated_db):
    with get_db_cursor(commit=True) as cur:
        for user_id, role in (('son', 'role_child'), ('mom', 'role_adult')):
            cur.execute(
                "INSERT INTO quest_users (user_id, name, job_class, level, exp, gold, role) VALUES (?, ?, 'Novice', 1, 0, 0, ?)",
                (user_id, 'テスト', role),
            )
        for quest in quest_data.QUESTS:
            if quest['id'] in (WEEKDAY_QUEST, OFFDAY_QUEST):
                cur.execute(
                    "INSERT INTO quest_master (quest_id, title, quest_type, target_user, exp_gain, gold_gain, day_of_week, reset_period) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (quest['id'], quest['title'], quest['type'], quest['target'], quest['exp'], quest['gold'],
                     quest.get('days'), quest.get('reset_period', 'daily')),
                )


def _tap(when: datetime.datetime, *keys: str, undo: bool = False) -> None:
    action = routine_service.undo_step if undo else routine_service.complete_step
    with freeze_time(when):
        for key in keys:
            action('son', 'pm', key)


def _history() -> list[tuple[int, str]]:
    with get_db_cursor() as cur:
        rows = cur.execute("SELECT quest_id, status FROM quest_history ORDER BY id").fetchall()
    return [(row['quest_id'], row['status']) for row in rows]


def _approve_all(when: datetime.datetime) -> None:
    with get_db_cursor() as cur:
        ids = [r['id'] for r in cur.execute("SELECT id FROM quest_history WHERE status = 'pending'").fetchall()]
    with freeze_time(when):
        for history_id in ids:
            ApprovalService().process_approve_quest('mom', history_id)


def test_weekday_quest_is_submitted_when_homework_and_prep_are_done(son):
    _tap(_at(19, 15), 'handwash', 'unpack', 'homework', 'piano')
    assert _history() == []
    _tap(_at(19, 18), 'tomorrow_prep')
    assert _history() == [(WEEKDAY_QUEST, 'pending')]


def test_late_homework_also_submits(son):
    _tap(_at(19, 18), 'tomorrow_prep')
    assert _history() == []
    _tap(_at(19, 18, 5), 'homework')
    assert _history() == [(WEEKDAY_QUEST, 'pending')]


def test_day_before_offday_submits_the_weekend_quest_too(son):
    """金曜に終えた宿題は土日に繰り越されて出ないので、その場で申請しないと機会が無い。"""
    _tap(_at(20, 18), 'handwash', 'unpack', 'homework')
    assert _history() == [(OFFDAY_QUEST, 'pending')]
    _tap(_at(20, 19, 5), 'tomorrow_prep')
    assert _history() == [(OFFDAY_QUEST, 'pending'), (WEEKDAY_QUEST, 'pending')]


def test_undo_withdraws_and_redo_submits_once(son):
    _tap(_at(21, 15), 'homework')
    _tap(_at(21, 15), 'homework', undo=True)
    assert _history() == []
    _tap(_at(21, 15), 'homework')
    assert _history() == [(OFFDAY_QUEST, 'pending')]


def test_undo_after_approval_keeps_the_reward_and_does_not_pay_twice(son):
    _tap(_at(21, 15), 'homework')
    _approve_all(_at(21, 15, 1))
    _tap(_at(21, 15, 2), 'homework', undo=True)
    _tap(_at(21, 15, 3), 'homework')
    assert _history() == [(OFFDAY_QUEST, 'approved')]


def test_already_submitted_quest_does_not_break_the_routine(son):
    with freeze_time(_at(21, 10)):
        QuestService().process_complete_quest('son', OFFDAY_QUEST)
    _tap(_at(21, 15), 'homework')
    assert _history() == [(OFFDAY_QUEST, 'pending')]


def test_unexpected_quest_error_does_not_break_the_routine(son, monkeypatch):
    def fail(*_args):
        raise RuntimeError("boom")

    monkeypatch.setattr(QuestService, 'process_complete_quest', fail)
    _tap(_at(21, 15), 'homework')
    with freeze_time(_at(21, 15, 1)):
        steps = routine_service.get_today_state('son')['flows']['pm']['steps']
    assert next(s for s in steps if s['key'] == 'homework')['status'] == 'done'


def test_linked_ids_and_steps_exist():
    """クエストは画面に出ないので、idやステップがずれると気付けないまま申請できなくなる。"""
    step_keys = {step['key'] for step in SON_ROUTINE_FLOWS['pm']['steps']}
    targets = {quest['id']: quest['target'] for quest in quest_data.QUESTS}
    for user_id, quests in STEP_LINKED_QUESTS.items():
        for quest_id, keys in quests.items():
            assert targets[quest_id] == user_id
            assert set(keys) <= step_keys
