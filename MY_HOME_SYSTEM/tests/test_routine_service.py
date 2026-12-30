# MY_HOME_SYSTEM/tests/test_routine_service.py
"""
services/routine_service.py のテスト。

quest_service.py の既存テストと異なり、本サービスの主要な分岐(フローの
開始判定・チェックポイント通過判定)は現在時刻に依存するため、
datetime.datetime.now() をmonkeypatchせず、公開メソッドに now を明示的に
注入できる設計にしている(quest_service._is_quest_currently_activeの
既存パターンに合わせた)。テストは常に2024-01-15(月曜日, JST)を基準にする。

基準日が2024-01-01(元日)ではないのは、祝日を休日として扱うようになった
(core/jp_holidays.py)ため。元日を基準にすると「平日の月曜」のテストが
休日の挙動になってしまう。祝日そのものの挙動は
tests/test_routine_holiday.py が固定する。
"""
import datetime
import json
from unittest.mock import MagicMock

import pytest
from freezegun import freeze_time

from core.database import get_db_cursor
import config
import routine_data
from services import switchbot_service
from services.routine_service import routine_service

JST = datetime.timezone(datetime.timedelta(hours=9), 'JST')
MONDAY = datetime.datetime(2024, 1, 15, tzinfo=JST)  # 2024-01-15は月曜日(祝日ではない)


def _seed_user(user_id='daughter', gold=0, exp=0, level=1, role='role_child'):
    with get_db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO quest_users (user_id, name, job_class, level, exp, gold, role) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, 'テスト子', 'Novice', level, exp, gold, role),
        )


def _at(hour, minute):
    return MONDAY.replace(hour=hour, minute=minute)


def _state_after_deadlines(user_id, now):
    """締切処理(スケジューラ相当)を走らせてから、当日の状態を読み取る。

    Issue #738 (AUDIT-008)より前は `GET /api/routine/today`(= get_today_state)自身が
    当日行のINSERTと締切超過の強制遷移・ボーナス付与を行っていたため、テストも
    「締切時刻を過ぎた now で get_today_state を呼ぶ」ことで状態を進めていた。
    現在その書き込みは `process_deadlines`(スケジューラが
    `monitors/routine_deadline_job.py` 経由で60秒ごとに呼ぶ)へ移り、
    get_today_state は純粋な読み取りになっている。

    「締切が来た後の状態」を確かめる既存テストの意図はそのままに、
    書き込みの担い手だけを差し替えるためのヘルパー。process_deadlines は冪等なので、
    既に遷移済みの時刻で呼んでも二重付与は起きない。
    """
    routine_service.process_deadlines(now=now)
    return routine_service.get_today_state(user_id, now=now)


def _friday_at(hour, minute):
    return (MONDAY + datetime.timedelta(days=4)).replace(hour=hour, minute=minute)  # 2024-01-19は金曜日


def _saturday_at(hour, minute):
    return (MONDAY + datetime.timedelta(days=5)).replace(hour=hour, minute=minute)  # 2024-01-20は土曜日


def _sunday_at(hour, minute):
    return (MONDAY + datetime.timedelta(days=6)).replace(hour=hour, minute=minute)  # 2024-01-21は日曜日



def _finish_friday_pm():
    """金曜の手洗い・おやつ・宿題を完了させる(休日に宿題が繰り越されない前提を作る)。"""
    for key in ('handwash', 'snack', 'homework'):
        routine_service.complete_step('daughter', 'pm', key, now=_friday_at(14, 0))


def _finish_pm_with_night(user_id, at):
    """登校日の午後を、宿題から「明日の準備」まで終える。"""
    for key in ('handwash', 'unpack', 'homework', 'piano'):
        routine_service.complete_step(user_id, 'pm', key, now=at(14, 30))
    routine_service.complete_step(user_id, 'pm', 'tomorrow_prep', now=at(19, 5))


class TestFlowStartGating:
    def test_am_flow_not_started_before_5am(self, isolated_db):
        _seed_user()
        # 5時までは前の日の続きなので、今日のamはまだ出ない。
        state = routine_service.get_today_state('daughter', now=_at(4, 59))
        assert state['date'] == (MONDAY - datetime.timedelta(days=1)).strftime('%Y-%m-%d')
        assert state['flows']['pm']['started'] is True

    def test_am_flow_started_after_5am(self, isolated_db):
        """朝の準備5項目(チェックリスト)は順番を問わず全て最初から'current'
        (チェック可能)になり、自由時間・出発だけが'locked'のまま(要件確認済み)。"""
        _seed_user()
        state = routine_service.get_today_state('daughter', now=_at(5, 0))
        am = state['flows']['am']
        assert am['started'] is True
        checklist_keys = ['meal', 'clothes', 'wash', 'teeth', 'toilet']
        statuses = {s['key']: s['status'] for s in am['steps']}
        assert [s['key'] for s in am['steps'][:5]] == checklist_keys
        assert all(statuses[k] == 'current' for k in checklist_keys)
        assert statuses['free'] == 'locked'
        assert am['current_step_index'] == 0

    def test_am_flow_started_on_weekend(self, isolated_db):
        """土日も平日と同じ05:00開始トリガーでフローが始まる(要件: 平日と揃える)。"""
        _seed_user()
        state = routine_service.get_today_state('daughter', now=_saturday_at(6, 0))
        am = state['flows']['am']
        assert am['started'] is True
        assert am['steps'][0]['status'] == 'current'

    def test_pm_flow_not_started_before_14(self, isolated_db):
        _seed_user()
        state = routine_service.get_today_state('daughter', now=_at(13, 59))
        assert state['flows']['pm']['started'] is False

    def test_pm_flow_started_after_14(self, isolated_db):
        _seed_user()
        state = routine_service.get_today_state('daughter', now=_at(14, 0))
        assert state['flows']['pm']['started'] is True
        assert state['flows']['pm']['steps'][0]['status'] == 'current'

    def test_pm_flow_started_after_14_on_weekend(self, isolated_db):
        """夕方(pm)の開始トリガーは土日も平日と同じ14:00(要件確認済み)。

        土日は手洗い・うがい・おやつ休憩・宿題をすべてスキップし、14:00の開始と
        同時に自由時間(steps[3])に入る(要件: 14時から自動で自由時間)。
        """
        _seed_user()
        _finish_friday_pm()
        state = routine_service.get_today_state('daughter', now=_saturday_at(14, 0))
        pm = state['flows']['pm']
        assert pm['started'] is True
        statuses = {s['key']: s['status'] for s in pm['steps']}
        assert statuses['handwash'] == 'done'
        assert statuses['snack'] == 'done'
        assert statuses['homework'] == 'done'
        assert pm['steps'][3]['key'] == 'free'
        assert pm['steps'][3]['status'] == 'current'
        assert pm['current_step_index'] == 3
        assert pm['in_free_time'] is True

    def test_unknown_user_returns_404(self, isolated_db):
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as exc_info:
            routine_service.get_today_state('nobody', now=_at(6, 0))
        assert exc_info.value.status_code == 404


class TestStepCompletion:
    def test_completing_checklist_step_in_any_order(self, isolated_db):
        """朝の準備は順不同でチェックできる(要件確認済み)。表示順(meal→clothes→
        wash→teeth→toilet)を無視して、後ろの項目から先にチェックしても良い。"""
        _seed_user()
        state = routine_service.complete_step('daughter', 'am', 'toilet', now=_at(6, 0))
        statuses = {s['key']: s['status'] for s in state['steps']}
        assert statuses['toilet'] == 'done'
        assert statuses['meal'] == 'current'  # 他の項目は引き続きチェック可能なまま
        assert state['current_step_index'] == 0  # チェックリストフェーズの目印は不変

        state = routine_service.complete_step('daughter', 'am', 'meal', now=_at(6, 1))
        statuses = {s['key']: s['status'] for s in state['steps']}
        assert statuses['meal'] == 'done'
        assert statuses['toilet'] == 'done'

    def test_toggling_checklist_step_off_again(self, isolated_db):
        """一度チェックした項目は取り消せる(要件確認済み)。"""
        _seed_user()
        routine_service.complete_step('daughter', 'am', 'wash', now=_at(6, 0))
        state = routine_service.undo_step('daughter', 'am', 'wash', now=_at(6, 1))
        statuses = {s['key']: s['status'] for s in state['steps']}
        assert statuses['wash'] == 'current'

    def test_second_completion_does_not_uncheck(self, isolated_db):
        """続けて2回押したとき・別の端末の古い画面から押したときも、チェックは外れない。"""
        _seed_user()
        for _ in range(2):
            state = routine_service.complete_step('daughter', 'am', 'wash', now=_at(6, 0))
        assert {s['key']: s['status'] for s in state['steps']}['wash'] == 'done'
        assert len(_step_events(source='user')) == 1

    def test_completing_all_checklist_items_advances_to_free_time(self, isolated_db):
        _seed_user()
        for key in ('meal', 'clothes', 'wash', 'teeth', 'toilet'):
            state = routine_service.complete_step('daughter', 'am', key, now=_at(6, 0))
        # 平日は休日専用の'print'(index5)がスキップ済みなので、'free'はindex6
        assert state['current_step_index'] == 6  # 'free'(チェックポイント)が現在地
        assert state['in_free_time'] is True
        assert state['steps'][6]['status'] == 'current'

    def test_unchecking_after_all_done_reverts_to_checklist_phase(self, isolated_db):
        """5項目全てチェックして自由時間に入った後、1つ取り消すとチェックリスト
        フェーズに戻り、まだ出発(チェックポイント通過)していない扱いになる。"""
        _seed_user()
        for key in ('meal', 'clothes', 'wash', 'teeth', 'toilet'):
            routine_service.complete_step('daughter', 'am', key, now=_at(6, 0))
        state = routine_service.undo_step('daughter', 'am', 'toilet', now=_at(6, 1))
        assert state['current_step_index'] == 0
        assert state['in_free_time'] is False
        assert state['steps'][6]['status'] == 'locked'  # 'free'

    def test_unknown_step_key_returns_404(self, isolated_db):
        from fastapi import HTTPException
        _seed_user()
        with pytest.raises(HTTPException) as exc_info:
            routine_service.complete_step('daughter', 'am', 'not_a_real_step', now=_at(6, 0))
        assert exc_info.value.status_code == 404

    def test_wrong_step_key_returns_409_for_non_checklist_step(self, isolated_db):
        """チェックリストでないステップ(寝る準備チェックリストより後の'sleep')は
        引き続き逐次進行のまま。（画面非表示化でamの'leave'が廃止されたため、
        同種の非チェックリストステップとしてpmの'sleep'を使う）"""
        from fastapi import HTTPException
        _seed_user()
        for key in ('handwash', 'snack', 'homework'):
            routine_service.complete_step('daughter', 'pm', key, now=_at(14, 0))
        _state_after_deadlines('daughter', now=_at(18, 1))  # チェックポイント通過
        for key in ('dinner', 'bath', 'nightclothes', 'nightteeth'):
            routine_service.complete_step('daughter', 'pm', key, now=_at(18, 5))
        # 現在地は非チェックリストの'sleep'。既に完了済みの非チェックリストステップ
        # 'homework'を渡すと(現在地と不一致のため)409。'dinner'等チェックリスト側の
        # キーは対象が違うため使えない(_toggle_checklist_step経由となり409にならない)。
        with pytest.raises(HTTPException) as exc_info:
            routine_service.complete_step('daughter', 'pm', 'homework', now=_at(18, 6))
        assert exc_info.value.status_code == 409

    def test_completing_checkpoint_step_directly_is_rejected(self, isolated_db):
        from fastapi import HTTPException
        _seed_user()
        for key in ('meal', 'clothes', 'wash', 'teeth', 'toilet'):
            routine_service.complete_step('daughter', 'am', key, now=_at(6, 0))
        with pytest.raises(HTTPException) as exc_info:
            routine_service.complete_step('daughter', 'am', 'free', now=_at(6, 30))
        assert exc_info.value.status_code == 400

    def test_toggling_checklist_step_after_departure_is_rejected(self, isolated_db):
        """チェックポイントを過ぎて出発済みになった後は、チェックリストの
        取り消し・再チェックはできない(要件確認済み: ボーナス確定後はロック)。"""
        from fastapi import HTTPException
        _seed_user(gold=0, exp=0)
        for key in ('meal', 'clothes', 'wash', 'teeth', 'toilet'):
            routine_service.complete_step('daughter', 'am', key, now=_at(6, 0))
        _state_after_deadlines('daughter', now=_at(7, 51))  # チェックポイント強制通過
        with pytest.raises(HTTPException) as exc_info:
            routine_service.complete_step('daughter', 'am', 'toilet', now=_at(7, 52))
        assert exc_info.value.status_code == 400

    def test_completing_before_flow_start_is_rejected(self, isolated_db):
        from fastapi import HTTPException
        _seed_user()
        with pytest.raises(HTTPException) as exc_info:
            routine_service.complete_step('daughter', 'am', 'wash', now=_at(4, 0))
        assert exc_info.value.status_code == 400


class TestIsUserCurrentlyInFreeTime:
    """is_user_currently_in_free_time() の回帰テスト(要件確認済み、2026-09-23:
    YouTube視聴・時間消費型ごほうびの使用は自由時間中のみ許可する、の判定元)。"""

    def test_false_before_am_flow_starts(self, isolated_db):
        _seed_user()
        assert routine_service.is_user_currently_in_free_time('daughter', now=_at(4, 59)) is False

    def test_false_while_morning_checklist_is_in_progress(self, isolated_db):
        _seed_user()
        routine_service.complete_step('daughter', 'am', 'meal', now=_at(6, 0))
        assert routine_service.is_user_currently_in_free_time('daughter', now=_at(6, 0)) is False

    def test_true_after_completing_the_morning_checklist(self, isolated_db):
        _seed_user()
        for key in ('meal', 'clothes', 'wash', 'teeth', 'toilet'):
            routine_service.complete_step('daughter', 'am', key, now=_at(6, 0))
        assert routine_service.is_user_currently_in_free_time('daughter', now=_at(6, 0)) is True

    def test_false_again_once_checkpoint_is_passed(self, isolated_db):
        """自由時間チェックポイントを通過(出発)すると、amフローはもう自由時間ではない。"""
        _seed_user()
        for key in ('meal', 'clothes', 'wash', 'teeth', 'toilet'):
            routine_service.complete_step('daughter', 'am', key, now=_at(6, 0))
        _state_after_deadlines('daughter', now=_at(7, 51))  # チェックポイント強制通過
        assert routine_service.is_user_currently_in_free_time('daughter', now=_at(7, 51)) is False


class TestMorningChecklistTvUnlock:
    """（毎朝ミッション統合で新規追加）朝の準備チェックリストが新たに全項目達成
    状態へ遷移した瞬間、旧「毎朝ミッション」クエスト承認時と同じTV電源ON処理
    (switchbot_service.trigger_tv_unlock)を呼ぶことのテスト。

    対象は智矢(user_id='son')に限定されるため、テストも'son'を使う
    (TV_UNLOCK_TARGET_USER_ID参照)。"""

    def test_completing_all_am_checklist_items_triggers_tv_unlock(self, isolated_db, monkeypatch):
        monkeypatch.setattr(config, "TV_PLUG_DEVICE_ID", "plug-1")
        mock_trigger = MagicMock()
        monkeypatch.setattr(switchbot_service, "trigger_tv_unlock", mock_trigger)
        _seed_user(user_id='son', role='role_child')

        for key in ('meal', 'clothes', 'wash', 'teeth'):
            routine_service.complete_step('son', 'am', key, now=_at(6, 0))
        mock_trigger.assert_not_called()  # まだ4/5項目なので発火しない

        routine_service.complete_step('son', 'am', 'toilet', now=_at(6, 0))
        mock_trigger.assert_called_once()

    def test_tv_unlock_not_triggered_without_device_id_configured(self, isolated_db, monkeypatch):
        monkeypatch.setattr(config, "TV_PLUG_DEVICE_ID", None)
        mock_trigger = MagicMock()
        monkeypatch.setattr(switchbot_service, "trigger_tv_unlock", mock_trigger)
        _seed_user(user_id='son', role='role_child')

        for key in ('meal', 'clothes', 'wash', 'teeth', 'toilet'):
            routine_service.complete_step('son', 'am', key, now=_at(6, 0))
        mock_trigger.assert_not_called()

    def test_tv_unlock_not_triggered_for_adult_role(self, isolated_db, monkeypatch):
        """親自身がルーティンを完了させても、子供向けのTV解錠報酬は発火しない。"""
        monkeypatch.setattr(config, "TV_PLUG_DEVICE_ID", "plug-1")
        mock_trigger = MagicMock()
        monkeypatch.setattr(switchbot_service, "trigger_tv_unlock", mock_trigger)
        _seed_user(user_id='dad', role='role_adult')

        for key in ('meal', 'clothes', 'wash', 'teeth', 'toilet'):
            routine_service.complete_step('dad', 'am', key, now=_at(6, 0))
        mock_trigger.assert_not_called()

    def test_tv_unlock_not_triggered_for_non_target_child(self, isolated_db, monkeypatch):
        """涼花(daughter)もrole_childだが、TV解錠の対象は智矢(son)に限定されている
        ため、涼花が完了させても発火しない(要件確認済み)。"""
        monkeypatch.setattr(config, "TV_PLUG_DEVICE_ID", "plug-1")
        mock_trigger = MagicMock()
        monkeypatch.setattr(switchbot_service, "trigger_tv_unlock", mock_trigger)
        _seed_user(user_id='daughter', role='role_child')

        for key in ('meal', 'clothes', 'wash', 'teeth', 'toilet'):
            routine_service.complete_step('daughter', 'am', key, now=_at(6, 0))
        mock_trigger.assert_not_called()

    def test_tv_unlock_fires_again_after_uncheck_and_recomplete(self, isolated_db, monkeypatch):
        """全達成→1つ取り消し→再チェック、で再度「新たに全達成」になった場合は
        再度発火する(取り消し自体では発火しない)。"""
        monkeypatch.setattr(config, "TV_PLUG_DEVICE_ID", "plug-1")
        mock_trigger = MagicMock()
        monkeypatch.setattr(switchbot_service, "trigger_tv_unlock", mock_trigger)
        _seed_user(user_id='son', role='role_child')

        for key in ('meal', 'clothes', 'wash', 'teeth', 'toilet'):
            routine_service.complete_step('son', 'am', key, now=_at(6, 0))
        assert mock_trigger.call_count == 1

        routine_service.undo_step('son', 'am', 'toilet', now=_at(6, 1))  # 取り消し
        assert mock_trigger.call_count == 1  # 取り消しでは発火しない

        routine_service.complete_step('son', 'am', 'toilet', now=_at(6, 2))  # 再チェック
        assert mock_trigger.call_count == 2


class TestEveningFreeTimeTvUnlock:
    """（夕方フリータイムTV解錠で新規追加）pmフローで宿題・明日の準備まで完了し、
    自由時間('free'ステップ)に到達した瞬間にTV電源ON処理
    (switchbot_service.trigger_tv_unlock)を呼ぶことのテスト。朝の準備チェックリスト
    と異なり、pmはchecklist=Falseの逐次ステップの完了(complete_stepの非チェック
    リスト分岐)がトリガーであり、チェックポイント締切(18:00)超過による強制遷移
    (_apply_forced_transition)経由では発火しない点が特徴。

    対象は智矢(user_id='son')に限定されるため、テストも'son'を使う
    (TV_UNLOCK_TARGET_USER_ID参照)。"""

    def test_completing_the_path_triggers_tv_unlock(self, isolated_db, monkeypatch):
        """一本道(手洗い→持ち物を出す→宿題→ピアノ)の最後を終えた瞬間に自由時間が始まる。

        明日の準備は寝る準備チェックリストへ移したため、自由時間の条件から外れている。
        """
        monkeypatch.setattr(config, "TV_PLUG_DEVICE_ID", "plug-1")
        mock_trigger = MagicMock()
        monkeypatch.setattr(switchbot_service, "trigger_tv_unlock", mock_trigger)
        _seed_user(user_id='son', role='role_child')

        for key in ('handwash', 'unpack', 'homework'):
            routine_service.complete_step('son', 'pm', key, now=_at(14, 0))
        mock_trigger.assert_not_called()  # ピアノがまだなので発火しない

        state = routine_service.complete_step('son', 'pm', 'piano', now=_at(14, 0))
        mock_trigger.assert_called_once_with("夕方の自由時間開始(宿題・明日の準備完了)")
        assert state['in_free_time'] is True

    def test_tv_unlock_not_triggered_without_device_id_configured(self, isolated_db, monkeypatch):
        monkeypatch.setattr(config, "TV_PLUG_DEVICE_ID", None)
        mock_trigger = MagicMock()
        monkeypatch.setattr(switchbot_service, "trigger_tv_unlock", mock_trigger)
        _seed_user(user_id='son', role='role_child')

        for key in ('handwash', 'unpack', 'homework'):
            routine_service.complete_step('son', 'pm', key, now=_at(14, 0))
        mock_trigger.assert_not_called()

    def test_tv_unlock_not_triggered_for_adult_role(self, isolated_db, monkeypatch):
        """親自身が完了させても、子供向けのTV解錠報酬は発火しない。

        パパのpmフローは子ども用と別物(平日は「お仕事」だけ)なので、そのユーザー
        自身のステップkeyで自由時間まで進める。
        """
        monkeypatch.setattr(config, "TV_PLUG_DEVICE_ID", "plug-1")
        mock_trigger = MagicMock()
        monkeypatch.setattr(switchbot_service, "trigger_tv_unlock", mock_trigger)
        _seed_user(user_id='dad', role='role_adult')

        routine_service.complete_step('dad', 'pm', 'work', now=_at(14, 0))
        mock_trigger.assert_not_called()

    def test_tv_unlock_not_triggered_for_non_target_child(self, isolated_db, monkeypatch):
        """涼花(daughter)もrole_childだが、TV解錠の対象は智矢(son)に限定されている
        ため、涼花が完了させても発火しない(要件確認済み)。"""
        monkeypatch.setattr(config, "TV_PLUG_DEVICE_ID", "plug-1")
        mock_trigger = MagicMock()
        monkeypatch.setattr(switchbot_service, "trigger_tv_unlock", mock_trigger)
        _seed_user(user_id='daughter', role='role_child')

        for key in ('handwash', 'snack', 'homework'):
            routine_service.complete_step('daughter', 'pm', key, now=_at(14, 0))
        mock_trigger.assert_not_called()

    def test_tv_unlock_not_triggered_when_deadline_forces_skip_past_free_time(self, isolated_db, monkeypatch):
        """宿題・明日の準備を完了しないまま18:00の締切を過ぎた場合、
        _apply_forced_transitionが寝る準備チェックリストへ直接進める(自由時間を
        経由しない)ため、TVは発火しない。"""
        monkeypatch.setattr(config, "TV_PLUG_DEVICE_ID", "plug-1")
        mock_trigger = MagicMock()
        monkeypatch.setattr(switchbot_service, "trigger_tv_unlock", mock_trigger)
        _seed_user(user_id='son', role='role_child')

        routine_service.complete_step('son', 'pm', 'handwash', now=_at(14, 0))
        routine_service.complete_step('son', 'pm', 'unpack', now=_at(14, 0))
        # 宿題・明日の準備は完了させないまま締切(18:00)を過ぎる
        state = _state_after_deadlines('son', now=_at(18, 1))
        pm = state['flows']['pm']
        assert pm['in_free_time'] is False
        mock_trigger.assert_not_called()

    def test_tv_unlock_not_triggered_by_pm_night_checklist_completion(self, isolated_db, monkeypatch):
        """自由時間開始トリガーが1回発火した後、寝る準備チェックリスト
        (_toggle_checklist_step経由、amのみが対象)の完了ではそれ以上増えない。"""
        monkeypatch.setattr(config, "TV_PLUG_DEVICE_ID", "plug-1")
        mock_trigger = MagicMock()
        monkeypatch.setattr(switchbot_service, "trigger_tv_unlock", mock_trigger)
        _seed_user(user_id='son', role='role_child')

        for key in ('handwash', 'unpack', 'homework', 'piano'):
            routine_service.complete_step('son', 'pm', key, now=_at(14, 0))
        assert mock_trigger.call_count == 1  # 'piano'完了で自由時間開始トリガーが発火

        _state_after_deadlines('son', now=_at(18, 1))  # チェックポイント通過
        for key in ('dinner', 'bath', 'nightclothes', 'nightteeth'):
            routine_service.complete_step('son', 'pm', key, now=_at(18, 5))

        assert mock_trigger.call_count == 1  # 寝る準備チェックリストの完了では増えない


class TestCheckpointBonus:
    def test_full_completion_awards_full_bonus(self, isolated_db):
        _seed_user(gold=0, exp=0)
        for key in ('meal', 'clothes', 'wash', 'teeth', 'toilet'):
            routine_service.complete_step('daughter', 'am', key, now=_at(6, 0))

        # 7:50を過ぎてから状態取得すると、チェックポイントを強制的に通過する
        state = _state_after_deadlines('daughter', now=_at(7, 51))
        am = state['flows']['am']
        assert am['bonus_gold'] == 150
        assert am['bonus_exp'] == 30
        # （画面非表示化で変更）amは'free'がフロー最後のステップのため、チェックポイント
        # 通過(=len(steps)に到達)が即is_complete=Trueになり、画面が表示されなくなる。
        assert am['current_step_index'] == 7
        assert am['is_complete'] is True
        assert am['steps'][6]['status'] == 'done'  # 'free' も通過済みとして完了扱い

        with get_db_cursor() as cur:
            row = cur.execute("SELECT gold, exp FROM quest_users WHERE user_id='daughter'").fetchone()
        assert row['gold'] == 150
        assert row['exp'] == 30
        # Issue #738 (AUDIT-008)で変更: ボーナスを付与したのはスケジューラ側
        # (process_deadlines)であり、GET は読み取り専用になったため、「その1回の
        # レスポンスでだけ立つ」性質のフラグ(leveled_up / new_level)は GET には
        # 載らなくなった(常に False / None)。DBの付与結果は上で検証済み。
        assert am['leveled_up'] is False
        assert am['new_level'] is None

    def test_checkpoint_bonus_level_up_is_applied_even_without_any_client_access(self, isolated_db):
        """チェックポイント通過ボーナスでのレベルアップがDBに反映されること。

        Lv1→2の必要経験値は100(game_logic.calculate_next_level_exp)なので、
        既存exp=80 + 満額ボーナスexp=30 = 110 でレベルアップする。

        Issue #738 (AUDIT-008): 付与の担い手が GET のポーリングから
        スケジューラ(process_deadlines)へ移ったため、誰も画面を開いていなくても
        締切時刻に付与されること自体がここでの関心事になる。
        """
        _seed_user(gold=0, exp=80)
        for key in ('meal', 'clothes', 'wash', 'teeth', 'toilet'):
            routine_service.complete_step('daughter', 'am', key, now=_at(6, 0))

        # 状態取得(GET)を一切行わず、スケジューラ相当の処理だけを走らせる
        routine_service.process_deadlines(now=_at(7, 51))

        with get_db_cursor() as cur:
            row = cur.execute("SELECT level, exp FROM quest_users WHERE user_id='daughter'").fetchone()
        assert row['level'] == 2
        assert row['exp'] == 10

    def test_checkpoint_bonus_level_up_is_reported_when_a_completion_triggers_it(self, isolated_db):
        """チェックポイント通過ボーナスでレベルアップした場合、それが**ユーザー操作の
        応答として起きた**なら従来どおり leveled_up/new_level が載ること
        (#コードレビューで発覚した欠落の回帰防止)。

        Issue #738 (AUDIT-008)以降、GET は読み取り専用のためこのフラグを運べない。
        残る配信経路は complete_step の応答で、締切を過ぎてから一本道を完了報告した
        (= complete_step 内の _apply_forced_transition が通過処理を行う)ケースがそれ。
        pmの按分は3ステップ中2つで round(30 * 2/3) = 20、既存exp=80と合わせて100。
        """
        _seed_user(gold=0, exp=80)
        routine_service.complete_step('daughter', 'pm', 'handwash', now=_at(14, 0))
        routine_service.complete_step('daughter', 'pm', 'snack', now=_at(14, 5))

        state = routine_service.complete_step('daughter', 'pm', 'homework', now=_at(17, 31))
        assert state['leveled_up'] is True
        assert state['new_level'] == 2

        with get_db_cursor() as cur:
            row = cur.execute("SELECT level, exp FROM quest_users WHERE user_id='daughter'").fetchone()
        assert row['level'] == 2
        assert row['exp'] == 0

    def test_partial_completion_prorates_bonus_and_marks_remind(self, isolated_db):
        _seed_user(gold=0, exp=0)
        # 5項目中2つだけ完了させる
        routine_service.complete_step('daughter', 'am', 'wash', now=_at(6, 0))
        routine_service.complete_step('daughter', 'am', 'meal', now=_at(6, 5))

        state = _state_after_deadlines('daughter', now=_at(7, 51))
        am = state['flows']['am']
        assert am['bonus_gold'] == 60  # round(150 * 2/5)
        assert am['bonus_exp'] == 12  # round(30 * 2/5)

        statuses = {s['key']: s['status'] for s in am['steps']}
        assert statuses['wash'] == 'done'
        assert statuses['meal'] == 'done'
        assert statuses['clothes'] == 'remind'
        assert statuses['teeth'] == 'remind'
        assert statuses['toilet'] == 'remind'
        # （画面非表示化で変更）チェックリストを一部しか終えていなくても、チェックポイント
        # 通過(=強制切替)が起きれば即is_complete=Trueになり画面は表示されなくなる。
        assert am['is_complete'] is True

        with get_db_cursor() as cur:
            row = cur.execute("SELECT gold, exp FROM quest_users WHERE user_id='daughter'").fetchone()
        assert row['gold'] == 60
        assert row['exp'] == 12

    def test_preview_bonus_gold_grows_as_checklist_items_are_checked(self, isolated_db):
        """出発ボーナスの見込み額は、チェックポイント通過前でもチェックした分だけ
        画面に反映される(要件確認済み: チェックのたびに増えていくのが分かるように)。"""
        _seed_user()
        state = routine_service.get_today_state('daughter', now=_at(6, 0))
        assert state['flows']['am']['preview_bonus_gold'] == 0
        assert state['flows']['am']['bonus_full_gold'] == 150

        state = routine_service.complete_step('daughter', 'am', 'meal', now=_at(6, 1))
        assert state['preview_bonus_gold'] == 30  # round(150 * 1/5)

        state = routine_service.complete_step('daughter', 'am', 'wash', now=_at(6, 2))
        assert state['preview_bonus_gold'] == 60  # round(150 * 2/5)

        # チェックポイント通過後は最終的なbonus_goldと一致する(値が飛ばない)。
        state = _state_after_deadlines('daughter', now=_at(7, 51))
        am = state['flows']['am']
        assert am['preview_bonus_gold'] == am['bonus_gold'] == 60

    def test_checkpoint_passage_is_idempotent(self, isolated_db):
        """チェックポイント通過後に何度状態取得しても、ボーナスは1回しか付与されない。"""
        _seed_user(gold=0, exp=0)
        for key in ('meal', 'clothes', 'wash', 'teeth', 'toilet'):
            routine_service.complete_step('daughter', 'am', key, now=_at(6, 0))

        _state_after_deadlines('daughter', now=_at(7, 51))
        _state_after_deadlines('daughter', now=_at(8, 30))
        _state_after_deadlines('daughter', now=_at(9, 0))

        with get_db_cursor() as cur:
            row = cur.execute("SELECT gold, exp FROM quest_users WHERE user_id='daughter'").fetchone()
        assert row['gold'] == 150
        assert row['exp'] == 30

    def test_forced_transition_while_still_in_checklist_phase(self, isolated_db):
        """チェックリストが途中(自由時間に入る前)で締切時刻を過ぎても強制的に通過する。"""
        _seed_user(gold=0, exp=0)
        routine_service.complete_step('daughter', 'am', 'wash', now=_at(6, 0))
        # チェックリストが1/5しか終わっていないまま7:50を過ぎる
        state = _state_after_deadlines('daughter', now=_at(8, 0))
        am = state['flows']['am']
        assert am['current_step_index'] == 7
        assert am['is_complete'] is True
        # 平日は休日専用の'print'が母数から除外されるため、従来どおり1/5
        assert am['bonus_gold'] == round(150 * (1 / 5))


class TestWeekendCheckpointOverride:
    """土日は朝(am)のチェックポイントだけ12:00に後ろ倒しする(要件: なるべく平日と揃える)。"""

    def test_am_checkpoint_time_field_is_930_on_saturday(self, isolated_db):
        _seed_user()
        state = routine_service.get_today_state('daughter', now=_saturday_at(6, 0))
        assert state['flows']['am']['checkpoint_time'] == '12:00'

    def test_am_checkpoint_time_field_is_750_on_weekday(self, isolated_db):
        _seed_user()
        state = routine_service.get_today_state('daughter', now=_at(6, 0))
        assert state['flows']['am']['checkpoint_time'] == '07:50'

    def test_am_not_forced_past_at_800_on_saturday(self, isolated_db):
        """平日なら7:50超えで強制通過する8:00でも、土日は12:00まではまだ猶予がある。"""
        _seed_user(gold=0, exp=0)
        for key in ('meal', 'clothes', 'wash', 'teeth', 'toilet', 'print'):
            routine_service.complete_step('daughter', 'am', key, now=_saturday_at(6, 0))
        state = routine_service.get_today_state('daughter', now=_saturday_at(8, 0))
        am = state['flows']['am']
        assert am['in_free_time'] is True
        assert am['bonus_gold'] == 0

    def test_am_forced_past_at_1201_on_saturday(self, isolated_db):
        _seed_user(gold=0, exp=0)
        for key in ('meal', 'clothes', 'wash', 'teeth', 'toilet', 'print'):
            routine_service.complete_step('daughter', 'am', key, now=_saturday_at(6, 0))
        state = _state_after_deadlines('daughter', now=_saturday_at(12, 1))
        am = state['flows']['am']
        assert am['in_free_time'] is False
        assert am['bonus_gold'] == 150

    def test_pm_checkpoint_time_is_1800_on_saturday(self, isolated_db):
        """夕方(pm)の自由時間は土日祝だけ18:00まで(要件確認済み)。"""
        _seed_user()
        state = routine_service.get_today_state('daughter', now=_saturday_at(15, 0))
        assert state['flows']['pm']['checkpoint_time'] == '18:00'

    def test_pm_checkpoint_time_is_1730_on_weekday(self, isolated_db):
        _seed_user()
        state = routine_service.get_today_state('daughter', now=_friday_at(15, 0))
        assert state['flows']['pm']['checkpoint_time'] == '17:30'

    def test_pm_not_forced_past_at_1731_on_saturday(self, isolated_db):
        """平日なら17:30超えで強制通過するが、土日は18:00まで自由時間が続く。"""
        _seed_user(gold=0, exp=0)
        _finish_friday_pm()
        state = _state_after_deadlines('daughter', now=_saturday_at(17, 31))
        assert state['flows']['pm']['in_free_time'] is True

    def test_youtube_free_time_follows_the_holiday_schedule(self, isolated_db):
        """休日のYouTubeは朝の準備後〜12:00と14:00〜18:00だけ(18:00〜20:00は見られない)。"""
        _seed_user()
        _finish_friday_pm()
        for key in ('meal', 'clothes', 'wash', 'teeth', 'toilet', 'print'):
            routine_service.complete_step('daughter', 'am', key, now=_saturday_at(6, 0))
        assert routine_service.is_user_currently_in_free_time('daughter', now=_saturday_at(10, 0)) is True
        _state_after_deadlines('daughter', now=_saturday_at(12, 1))
        assert routine_service.is_user_currently_in_free_time('daughter', now=_saturday_at(13, 0)) is False
        assert routine_service.is_user_currently_in_free_time('daughter', now=_saturday_at(14, 0)) is True
        assert routine_service.is_user_currently_in_free_time('daughter', now=_saturday_at(17, 59)) is True
        _state_after_deadlines('daughter', now=_saturday_at(18, 1))
        assert routine_service.is_user_currently_in_free_time('daughter', now=_saturday_at(19, 0)) is False

    def test_pm_forced_past_at_1801_on_saturday(self, isolated_db):
        _seed_user(gold=0, exp=0)
        _state_after_deadlines('daughter', now=_saturday_at(14, 0))
        state = _state_after_deadlines('daughter', now=_saturday_at(18, 1))
        assert state['flows']['pm']['in_free_time'] is False


class TestWeekendPmSkipAndCarryover:
    """休日PM: 手洗い・おやつ休憩はスキップし、宿題が完了済みなら14:00から自由時間に入る。"""

    def test_saturday_pm_starts_in_free_time(self, isolated_db):
        _seed_user()
        _finish_friday_pm()
        state = routine_service.get_today_state('daughter', now=_saturday_at(14, 0))
        pm = state['flows']['pm']
        statuses = {s['key']: s['status'] for s in pm['steps']}
        assert statuses['handwash'] == 'done'
        assert statuses['snack'] == 'done'
        assert statuses['homework'] == 'done'
        assert statuses['free'] == 'current'
        assert pm['current_step_index'] == 3

    def test_sunday_pm_starts_in_free_time(self, isolated_db):
        _seed_user()
        _finish_friday_pm()
        state = routine_service.get_today_state('daughter', now=_sunday_at(14, 0))
        pm = state['flows']['pm']
        statuses = {s['key']: s['status'] for s in pm['steps']}
        assert statuses['snack'] == 'done'
        assert statuses['homework'] == 'done'
        assert statuses['free'] == 'current'
        assert pm['current_step_index'] == 3

    def test_homework_is_carried_over_to_weekend_if_not_done_on_friday(self, isolated_db):
        """金曜に宿題を終えていなければ、休日も完了するまで宿題が出る(自由時間はその後)。"""
        _seed_user()
        routine_service.complete_step('daughter', 'pm', 'handwash', now=_friday_at(14, 0))
        routine_service.complete_step('daughter', 'pm', 'snack', now=_friday_at(14, 5))

        state = routine_service.get_today_state('daughter', now=_saturday_at(14, 0))
        statuses = {s['key']: s['status'] for s in state['flows']['pm']['steps']}
        assert statuses['homework'] == 'current'
        assert statuses['free'] == 'locked'

        routine_service.complete_step('daughter', 'pm', 'homework', now=_saturday_at(14, 30))

        # 土曜に完了すれば日曜は不要(連休内の完了も繰越判定の対象)。
        state = routine_service.get_today_state('daughter', now=_sunday_at(14, 0))
        statuses = {s['key']: s['status'] for s in state['flows']['pm']['steps']}
        assert statuses['homework'] == 'done'
        assert statuses['free'] == 'current'

    def test_weekday_friday_homework_never_skipped(self, isolated_db):
        """金曜自身は平日なので休日スキップの対象外(常に通常どおり表示)。"""
        _seed_user()
        state = routine_service.get_today_state('daughter', now=_friday_at(14, 0))
        pm = state['flows']['pm']
        statuses = {s['key']: s['status'] for s in pm['steps']}
        assert statuses['handwash'] == 'current'
        assert statuses['homework'] == 'locked'

    def test_skipped_steps_do_not_earn_bonus_on_their_own(self, isolated_db):
        """休日は当日やるべきステップが無いので、何もしなくてもボーナスは0になる。"""
        _seed_user(gold=0, exp=0)
        state = _state_after_deadlines('daughter', now=_saturday_at(18, 1))
        pm_sat = state['flows']['pm']
        assert pm_sat['bonus_gold'] == 0
        assert pm_sat['bonus_exp'] == 0

    def test_weekend_skip_alone_does_not_inflate_the_preview(self, isolated_db):
        """按分見込み(preview_bonus_gold)もスキップ分では増えない。"""
        _seed_user(gold=0, exp=0)
        state = routine_service.get_today_state('daughter', now=_saturday_at(14, 0))
        assert state['flows']['pm']['preview_bonus_gold'] == 0


class TestPmEveningSplit:
    """夜の切り替え(自由時間→寝る準備)を18:00にし、寝る準備を晩ごはん・お風呂・
    着替え・歯磨きの4項目(順不同チェックリスト)に分割し、宿題の次に「明日の準備」を
    追加した機能(要件確認済み)のテスト。智矢・涼花は専用のフローなので、標準の子ども用フロー
    (user_id固有の定義が無い子ども)で確かめる。"""

    def _finish_pre_checkpoint_steps(self, now):
        for key in ('handwash', 'snack', 'homework'):
            routine_service.complete_step('child', 'pm', key, now=now)

    def test_step_order_includes_tomorrow_prep_and_night_checklist(self, isolated_db):
        """明日の準備は一本道ではなく寝る準備チェックリストの一員になった。"""
        _seed_user('child')
        state = routine_service.get_today_state('child', now=_at(14, 0))
        pm = state['flows']['pm']
        assert [s['key'] for s in pm['steps']] == [
            'handwash', 'snack', 'homework', 'free',
            'dinner', 'bath', 'nightclothes', 'nightteeth', 'tomorrow_prep', 'sleep',
        ]
        checklist_flags = {s['key']: s['is_checklist'] for s in pm['steps']}
        assert checklist_flags['dinner'] is True
        assert checklist_flags['bath'] is True
        assert checklist_flags['nightclothes'] is True
        assert checklist_flags['nightteeth'] is True
        assert checklist_flags['tomorrow_prep'] is True
        assert checklist_flags['free'] is False

    def test_night_checklist_locked_before_checkpoint(self, isolated_db):
        """寝る準備4項目は、自由時間→寝る準備のチェックポイント(18:00)を通過する
        までは'locked'で、トグルしようとすると400になる(要件外の事故防止)。"""
        from fastapi import HTTPException
        _seed_user('child')
        self._finish_pre_checkpoint_steps(now=_at(14, 0))
        state = routine_service.get_today_state('child', now=_at(17, 0))
        statuses = {s['key']: s['status'] for s in state['flows']['pm']['steps']}
        assert statuses['dinner'] == 'locked'

        with pytest.raises(HTTPException) as exc_info:
            routine_service.complete_step('child', 'pm', 'dinner', now=_at(17, 1))
        assert exc_info.value.status_code == 400

    def test_night_checklist_activates_all_at_once_after_checkpoint(self, isolated_db):
        _seed_user('child', gold=0, exp=0)
        self._finish_pre_checkpoint_steps(now=_at(14, 0))
        state = _state_after_deadlines('child', now=_at(18, 1))
        pm = state['flows']['pm']
        statuses = {s['key']: s['status'] for s in pm['steps']}
        assert all(
            statuses[k] == 'current'
            for k in ('dinner', 'bath', 'nightclothes', 'nightteeth', 'tomorrow_prep')
        )
        assert statuses['sleep'] == 'locked'
        assert pm['current_step_index'] == 4  # 'dinner'
        assert pm['in_free_time'] is False
        assert pm['bonus_gold'] == 150  # 出発ボーナスは既に確定済み(寝る準備とは無関係)

    def test_completing_night_checklist_in_any_order(self, isolated_db):
        _seed_user('child')
        self._finish_pre_checkpoint_steps(now=_at(14, 0))
        _state_after_deadlines('child', now=_at(18, 1))  # チェックポイント通過

        state = routine_service.complete_step('child', 'pm', 'nightteeth', now=_at(18, 5))
        statuses = {s['key']: s['status'] for s in state['steps']}
        assert statuses['nightteeth'] == 'done'
        assert statuses['dinner'] == 'current'  # 他の項目は引き続きチェック可能
        assert state['current_step_index'] == 4  # フェーズの目印は不変

    def test_all_night_checklist_done_advances_to_sleep(self, isolated_db):
        _seed_user('child')
        self._finish_pre_checkpoint_steps(now=_at(14, 0))
        _state_after_deadlines('child', now=_at(18, 1))
        state = None
        for key in ('dinner', 'bath', 'nightclothes', 'nightteeth', 'tomorrow_prep'):
            state = routine_service.complete_step('child', 'pm', key, now=_at(18, 5))
        assert state['current_step_index'] == 9  # 'sleep'
        assert state['in_free_time'] is False  # 'sleep'にはcheckpoint_timeが無いため
        assert state['steps'][9]['status'] == 'current'

    def test_unchecking_after_all_night_items_done_reverts_to_checklist_phase(self, isolated_db):
        _seed_user('child')
        self._finish_pre_checkpoint_steps(now=_at(14, 0))
        _state_after_deadlines('child', now=_at(18, 1))
        for key in ('dinner', 'bath', 'nightclothes', 'nightteeth', 'tomorrow_prep'):
            routine_service.complete_step('child', 'pm', key, now=_at(18, 5))

        state = routine_service.undo_step('child', 'pm', 'bath', now=_at(18, 10))
        assert state['current_step_index'] == 4  # 'dinner'に巻き戻る
        assert state['steps'][9]['status'] == 'locked'  # 'sleep'

    def test_wrong_step_key_returns_409_before_night_checklist_done(self, isolated_db):
        """寝る準備4項目が終わるまでは'sleep'を直接完了できない。"""
        from fastapi import HTTPException
        _seed_user('child')
        self._finish_pre_checkpoint_steps(now=_at(14, 0))
        _state_after_deadlines('child', now=_at(18, 1))
        with pytest.raises(HTTPException) as exc_info:
            routine_service.complete_step('child', 'pm', 'sleep', now=_at(18, 5))
        assert exc_info.value.status_code == 409

    def test_toggling_night_checklist_after_sleep_completed_is_rejected(self, isolated_db):
        """就寝まで完了した後は、寝る準備のチェック変更もできない(その日のフローは
        完了しているため)。"""
        from fastapi import HTTPException
        _seed_user('child')
        self._finish_pre_checkpoint_steps(now=_at(14, 0))
        _state_after_deadlines('child', now=_at(18, 1))
        for key in ('dinner', 'bath', 'nightclothes', 'nightteeth', 'tomorrow_prep'):
            routine_service.complete_step('child', 'pm', key, now=_at(18, 5))
        routine_service.complete_step('child', 'pm', 'sleep', now=_at(18, 10))

        with pytest.raises(HTTPException) as exc_info:
            routine_service.complete_step('child', 'pm', 'dinner', now=_at(18, 15))
        assert exc_info.value.status_code == 400

    def test_carried_over_night_item_cannot_be_unchecked_before_night(self, isolated_db):
        """繰り越しで済みの「明日の準備」は、昼のうちは外せない。

        外せると現在地が自由時間を飛び越え、ピアノの練習が終えられず、締切のボーナスも付かない。
        """
        from fastapi import HTTPException
        _seed_user('son')
        _finish_pm_with_night(user_id='son', at=_friday_at)
        state = routine_service.get_today_state('son', now=_saturday_at(14, 5))
        assert {s['key']: s['status'] for s in state['flows']['pm']['steps']}['tomorrow_prep'] == 'done'

        with pytest.raises(HTTPException) as exc_info:
            routine_service.complete_step('son', 'pm', 'tomorrow_prep', now=_saturday_at(14, 6))
        assert exc_info.value.status_code == 400

        flow = routine_service.complete_step('son', 'pm', 'piano', now=_saturday_at(14, 7))
        assert flow['in_free_time'] is True
        assert _state_after_deadlines('son', _saturday_at(18, 1))['flows']['pm']['bonus_gold'] > 0

    def test_tomorrow_prep_done_friday_skips_saturday_but_returns_on_sunday(self, isolated_db):
        """金曜に終えた明日の準備は土曜は不要、登校前日の日曜には出る(要件確認済み)。

        寝る準備チェックリストへ移した後も繰越は効く。金曜はチェックポイントを
        通過させてからでないとチェックリストに手が届かないため、18:01まで進める。
        """
        _seed_user('child')
        for key in ('handwash', 'snack', 'homework'):
            routine_service.complete_step('child', 'pm', key, now=_friday_at(14, 0))
        _state_after_deadlines('child', now=_friday_at(18, 1))
        routine_service.complete_step('child', 'pm', 'tomorrow_prep', now=_friday_at(18, 5))

        sat_state = routine_service.get_today_state('child', now=_saturday_at(14, 0))
        statuses_sat = {s['key']: s['status'] for s in sat_state['flows']['pm']['steps']}
        assert statuses_sat['tomorrow_prep'] == 'done'

        sun_state = routine_service.get_today_state('child', now=_sunday_at(14, 0))
        statuses_sun = {s['key']: s['status'] for s in sun_state['flows']['pm']['steps']}
        assert statuses_sun['tomorrow_prep'] == 'locked'  # 自由時間が終わると着手できる

    def test_partial_pre_checkpoint_completion_prorates_bonus_over_three_steps(self, isolated_db):
        """出発ボーナスの対象は自由時間より前の3項目(handwash/snack/homework)。

        明日の準備を寝る準備チェックリストへ移したため、按分の母数は4→3へ戻った。
        """
        _seed_user('child', gold=0, exp=0)
        routine_service.complete_step('child', 'pm', 'handwash', now=_at(14, 0))
        routine_service.complete_step('child', 'pm', 'snack', now=_at(14, 5))

        state = _state_after_deadlines('child', now=_at(18, 1))
        pm = state['flows']['pm']
        assert pm['bonus_gold'] == round(150 * (2 / 3))
        assert pm['bonus_exp'] == round(30 * (2 / 3))


def _progress_rows(user_id=None):
    sql = "SELECT * FROM routine_progress"
    params: tuple = ()
    if user_id:
        sql += " WHERE user_id=?"
        params = (user_id,)
    with get_db_cursor() as cur:
        return [dict(row) for row in cur.execute(sql, params)]


class TestGetTodayStateIsSideEffectFree:
    """Issue #738 (AUDIT-008): `GET /api/routine/today` は書き込みを一切行わないこと。

    このエンドポイントは全端末が15秒間隔でポーリングする。以前は
    `_get_or_create_progress`(当日行のINSERT)と `_apply_forced_transition`
    (ステップ書き換え・ゴールド/経験値の付与)をこの中で行っていたため、
    プリフェッチやReact Queryのリトライがそのまま報酬付与のトリガーになっていた。
    書き込みは `process_deadlines`(スケジューラ)と `complete_step`(ユーザー操作)だけが行う。
    """

    def test_get_does_not_create_the_progress_row(self, isolated_db):
        _seed_user()
        state = routine_service.get_today_state('daughter', now=_at(6, 0))

        # 表示上はフローが開始している(行が無くても初期状態を組み立てて返す)
        assert state['flows']['am']['started'] is True
        assert state['flows']['am']['steps'][0]['status'] == 'current'
        # しかしDBには何も書かれていない
        assert _progress_rows() == []
        assert _step_events() == []

    def test_get_after_the_deadline_does_not_grant_anything(self, isolated_db):
        """締切を過ぎた時刻でポーリングされても、GETだけではゴールドが動かないこと。"""
        _seed_user(gold=0, exp=0)
        for key in ('meal', 'clothes', 'wash', 'teeth', 'toilet'):
            routine_service.complete_step('daughter', 'am', key, now=_at(6, 0))
        gold_before, exp_before, _level = _user_balance('daughter')

        for _ in range(5):
            routine_service.get_today_state('daughter', now=_at(7, 51))

        assert _user_balance('daughter')[:2] == (gold_before, exp_before)
        with get_db_cursor() as cur:
            row = cur.execute(
                "SELECT bonus_gold, current_step_index FROM routine_progress "
                "WHERE user_id='daughter' AND flow_key='am'"
            ).fetchone()
        assert row['bonus_gold'] == 0
        assert row['current_step_index'] == 6  # 'free'(チェックポイント)のまま

    def test_get_does_not_update_the_progress_row(self, isolated_db):
        """既存行がある場合も updated_at ごと一切変更されないこと。"""
        _seed_user()
        routine_service.complete_step('daughter', 'am', 'wash', now=_at(6, 0))
        before = _progress_rows('daughter')

        routine_service.get_today_state('daughter', now=_at(7, 51))

        assert _progress_rows('daughter') == before

    def test_state_reflects_the_deadline_once_the_scheduler_has_run(self, isolated_db):
        """GETが遅れて追従すること(スケジューラ実行後は従来どおりの状態が見える)。"""
        _seed_user(gold=0, exp=0)
        routine_service.complete_step('daughter', 'am', 'wash', now=_at(6, 0))

        before = routine_service.get_today_state('daughter', now=_at(7, 51))['flows']['am']
        assert before['bonus_gold'] == 0
        assert before['is_complete'] is False

        routine_service.process_deadlines(now=_at(7, 51))

        after = routine_service.get_today_state('daughter', now=_at(7, 51))['flows']['am']
        assert after['bonus_gold'] == round(150 * (1 / 5))
        assert after['is_complete'] is True


class TestProcessDeadlines:
    """Issue #738 (AUDIT-008): 締切処理をスケジューラ側へ移したことのテスト。"""

    def test_applies_the_deadline_without_any_client_access(self, isolated_db):
        """誰も画面を開いていなくても締切処理が走ること(以前の不整合の解消)。"""
        _seed_user(gold=0, exp=0)
        result = routine_service.process_deadlines(now=_at(7, 51))

        assert result['date'] == '2024-01-15'
        assert result['processed_users'] == 1
        assert result['failed_users'] == 0
        # 1つも終えていないので按分は0だが、状態は'remind'へ確定する
        state = routine_service.get_today_state('daughter', now=_at(7, 51))['flows']['am']
        statuses = {s['key']: s['status'] for s in state['steps']}
        assert statuses['meal'] == 'remind'
        assert state['is_complete'] is True
        assert _user_balance('daughter')[0] == 0

    def test_creates_the_progress_row_when_the_flow_has_started(self, isolated_db):
        """締切前でも、フローが始まっていれば当日行の作成はスケジューラが行う。"""
        _seed_user()
        routine_service.process_deadlines(now=_at(6, 0))

        rows = _progress_rows('daughter')
        assert [r['flow_key'] for r in rows] == ['am']

    def test_does_nothing_before_the_flow_starts(self, isolated_db):
        _seed_user()
        result = routine_service.process_deadlines(now=_at(4, 59))
        assert result['transitions'] == 0
        assert _progress_rows() == []

    def test_is_idempotent(self, isolated_db):
        """何度走っても報酬は1回だけ(15秒ポーリングの代わりに60秒間隔で走るため重要)。"""
        _seed_user(gold=0, exp=0)
        for key in ('meal', 'clothes', 'wash', 'teeth', 'toilet'):
            routine_service.complete_step('daughter', 'am', key, now=_at(6, 0))

        first = routine_service.process_deadlines(now=_at(7, 51))
        second = routine_service.process_deadlines(now=_at(7, 52))
        third = routine_service.process_deadlines(now=_at(8, 30))

        assert first['transitions'] == 1
        assert second['transitions'] == 0
        assert third['transitions'] == 0
        assert _user_balance('daughter')[:2] == (150, 30)

    def test_processes_every_user(self, isolated_db):
        _seed_user(user_id='daughter', role='role_child', gold=0, exp=0)
        _seed_user(user_id='son', role='role_child', gold=0, exp=0)
        _seed_user(user_id='mom', role='role_adult', gold=0, exp=0)

        result = routine_service.process_deadlines(now=_at(7, 51))
        assert result['processed_users'] == 3
        assert {r['user_id'] for r in _progress_rows()} == {'daughter', 'son', 'mom'}

    def test_one_user_failure_does_not_stop_the_others(self, isolated_db, monkeypatch):
        """1ユーザーの失敗でスケジューラのタスク全体を落とさないこと。"""
        _seed_user(user_id='daughter', role='role_child')
        _seed_user(user_id='son', role='role_child')

        original = routine_service._process_user_deadlines

        def _flaky(user_id, role, date_str, now):
            if user_id == 'daughter':
                raise RuntimeError("database is locked")
            return original(user_id, role, date_str, now)

        monkeypatch.setattr(routine_service, '_process_user_deadlines', _flaky)

        result = routine_service.process_deadlines(now=_at(7, 51))
        assert result['failed_users'] == 1
        assert result['processed_users'] == 1
        assert {r['user_id'] for r in _progress_rows()} == {'son'}

    def test_does_not_open_a_write_transaction_when_there_is_nothing_to_do(self, isolated_db, monkeypatch):
        """変化が無い実行では書き込みトランザクションも残高ロックも取らないこと。

        60秒ごとに走るため、状態が変わらない大多数の実行で `commit=True` の接続を
        開かないことが SD カードの寿命に直結する(Issue #738 の指摘3)。
        """
        _seed_user()
        routine_service.process_deadlines(now=_at(6, 0))  # 当日行をここで作る

        import services.routine_service as routine_module

        commits: list = []
        original_cursor = routine_module.get_db_cursor

        def _spy(commit: bool = False):
            commits.append(commit)
            return original_cursor(commit=commit)

        monkeypatch.setattr(routine_module, 'get_db_cursor', _spy)
        routine_service.process_deadlines(now=_at(6, 1))

        assert commits and not any(commits), f"書き込みトランザクションが開かれた: {commits}"


class TestProcessDeadlinesJstBoundary:
    """`now` 未指定時の基準時刻が JST であること(Issue #658 の規約に従い freezegun で固定)。

    締切(07:50 / 17:30)も進捗の日付(progress_date)も JST の壁時計で決まるため、
    ホストOSのTZやUTC基準で判定すると「日付が変わる瞬間」に別の日の行を触る。

    基準の月曜を 2026-09-21 から 2026-09-28 へ移したのは、前者が敬老の日で、
    祝日を休日として扱うようになった(core/jp_holidays.py)いま平日の締切
    (07:50)ではなく休日の締切(12:00)が適用されるため。
    """

    @freeze_time("2026-09-27 22:51:00")  # = JST 2026-09-28(月) 07:51
    def test_uses_jst_for_the_deadline_and_the_progress_date(self, isolated_db):
        _seed_user(gold=0, exp=0)
        result = routine_service.process_deadlines()

        assert result['date'] == '2026-09-28'
        rows = _progress_rows('daughter')
        assert [r['progress_date'] for r in rows] == ['2026-09-28']
        # JST 07:51 は平日amの締切(07:50)超過なので強制遷移が適用されている
        assert result['transitions'] == 1

    @freeze_time("2026-09-27 22:49:00")  # = JST 2026-09-28(月) 07:49
    def test_does_not_transition_one_minute_before_the_jst_deadline(self, isolated_db):
        _seed_user(gold=0, exp=0)
        result = routine_service.process_deadlines()
        assert result['date'] == '2026-09-28'
        assert result['transitions'] == 0

    @freeze_time("2026-09-27 14:59:59")  # = JST 2026-09-27(日) 23:59:59
    def test_just_before_jst_midnight_targets_the_previous_day(self, isolated_db):
        _seed_user(gold=0, exp=0)
        routine_service.process_deadlines()
        assert {r['progress_date'] for r in _progress_rows('daughter')} == {'2026-09-27'}

    @freeze_time("2026-09-27 15:00:01")  # = JST 2026-09-28(月) 00:00:01
    def test_just_after_jst_midnight_starts_a_new_day(self, isolated_db):
        """JSTの0時直後はどのフローも未開始(am 05:00 / pm 14:00)なので行を作らない。"""
        _seed_user(gold=0, exp=0)
        result = routine_service.process_deadlines()
        assert result['date'] == '2026-09-28'
        assert _progress_rows('daughter') == []


class TestUndoStep:
    """押し間違えた完了を戻せること。"""

    @staticmethod
    def _statuses(flow):
        return {s['key']: s['status'] for s in flow['steps']}

    @staticmethod
    def _undoable(flow):
        return [s['key'] for s in flow['steps'] if s['can_undo']]

    def test_undo_brings_back_the_step(self, isolated_db):
        _seed_user('daughter')
        flow = routine_service.complete_step('daughter', 'pm', 'handwash', now=_at(14, 5))
        assert self._undoable(flow) == ['handwash']
        flow = routine_service.undo_step('daughter', 'pm', 'handwash', now=_at(14, 6))
        assert flow['current_step_index'] == 0
        assert self._statuses(flow)['handwash'] == 'current'
        assert self._statuses(flow)['snack'] == 'locked'

    def test_undo_out_of_order_keeps_the_other_done_steps(self, isolated_db):
        _seed_user('daughter')
        for key in ('handwash', 'snack', 'homework'):
            routine_service.complete_step('daughter', 'pm', key, now=_at(14, 5))
        flow = routine_service.undo_step('daughter', 'pm', 'handwash', now=_at(14, 6))
        assert flow['in_free_time'] is False
        flow = routine_service.undo_step('daughter', 'pm', 'homework', now=_at(14, 7))
        assert self._statuses(flow)['homework'] == 'locked'
        flow = routine_service.complete_step('daughter', 'pm', 'handwash', now=_at(14, 8))
        assert self._statuses(flow)['snack'] == 'done'
        assert self._statuses(flow)['homework'] == 'current'
        flow = routine_service.complete_step('daughter', 'pm', 'homework', now=_at(14, 9))
        assert flow['in_free_time'] is True

    def test_undo_after_deadline_becomes_remind_without_touching_gold(self, isolated_db):
        _seed_user('daughter', gold=0)
        for key in ('handwash', 'snack', 'homework'):
            routine_service.complete_step('daughter', 'pm', key, now=_at(14, 5))
        _state_after_deadlines('daughter', _at(18, 1))
        balance = _user_balance('daughter')
        flow = routine_service.undo_step('daughter', 'pm', 'homework', now=_at(18, 2))
        assert (self._statuses(flow)['homework'], self._statuses(flow)['free']) == ('remind', 'remind')
        assert self._statuses(flow)['dinner'] == 'current'
        flow = routine_service.complete_step('daughter', 'pm', 'homework', now=_at(18, 3))
        assert self._statuses(flow)['free'] == 'done'
        assert _user_balance('daughter') == balance

    def test_undo_reopens_the_finished_morning_checklist(self, isolated_db):
        _seed_user('daughter')
        for key in ('meal', 'clothes', 'wash', 'teeth', 'toilet'):
            flow = routine_service.complete_step('daughter', 'am', key, now=_at(7, 0))
        assert flow['in_free_time'] is True
        flow = routine_service.undo_step('daughter', 'am', 'toilet', now=_at(7, 1))
        assert flow['in_free_time'] is False
        assert self._statuses(flow)['toilet'] == 'current'

    def test_skipped_steps_cannot_be_undone(self, isolated_db):
        from fastapi import HTTPException
        _seed_user('daughter')
        flow = routine_service.get_today_state('daughter', now=_saturday_at(14, 5))['flows']['pm']
        assert self._statuses(flow)['handwash'] == 'done' and self._undoable(flow) == []
        with pytest.raises(HTTPException) as exc_info:
            routine_service.undo_step('daughter', 'pm', 'handwash', now=_saturday_at(14, 6))
        assert exc_info.value.status_code == 409

    def _sleep_with_homework_left(self, user_id):
        flow = _state_after_deadlines(user_id, _at(18, 1))['flows']['pm']
        for key in [s['key'] for s in flow['steps'] if s['is_checklist']]:
            routine_service.complete_step(user_id, 'pm', key, now=_at(19, 0))
        before = _user_balance(user_id)
        flow = routine_service.complete_step(user_id, 'pm', 'sleep', now=_at(20, 0))
        assert flow['is_complete'] is True and flow['granted_gold'] == 70
        return before

    def test_undo_sleep_returns_the_reward_and_reopens_the_rest(self, isolated_db):
        _seed_user('daughter', gold=0)
        before = self._sleep_with_homework_left('daughter')
        after = _user_balance('daughter')
        flow = routine_service.undo_step('daughter', 'pm', 'sleep', now=_at(20, 1))
        assert _user_balance('daughter') == before
        assert flow['is_complete'] is False and self._statuses(flow)['sleep'] == 'current'
        routine_service.complete_step('daughter', 'pm', 'homework', now=_at(20, 2))
        routine_service.undo_step('daughter', 'pm', 'nightteeth', now=_at(20, 3))
        routine_service.complete_step('daughter', 'pm', 'nightteeth', now=_at(20, 4))
        flow = routine_service.complete_step('daughter', 'pm', 'sleep', now=_at(20, 5))
        assert flow['is_complete'] is True
        assert _user_balance('daughter') == after

    def test_undo_sleep_is_refused_when_the_gold_is_already_spent(self, isolated_db):
        from fastapi import HTTPException
        _seed_user('daughter', gold=0)
        self._sleep_with_homework_left('daughter')
        with get_db_cursor(commit=True) as cur:
            cur.execute("UPDATE quest_users SET gold = 69 WHERE user_id = 'daughter'")
        spent = _user_balance('daughter')
        with pytest.raises(HTTPException) as exc_info:
            routine_service.undo_step('daughter', 'pm', 'sleep', now=_at(20, 1))
        assert exc_info.value.status_code == 409
        assert _user_balance('daughter') == spent
        flow = routine_service.get_today_state('daughter', now=_at(20, 2))['flows']['pm']
        assert flow['is_complete'] is True

    def test_undo_rewarded_step_keeps_level_and_gold_consistent(self, isolated_db):
        _seed_user('mom', role='role_adult', gold=0)
        for key in ('handwash', 'snack'):
            routine_service.complete_step('mom', 'pm', key, now=_at(14, 5))
        before = _user_balance('mom')
        flow = routine_service.complete_step('mom', 'pm', 'cook_dinner', now=_at(14, 6))
        assert flow['leveled_up'] is True
        after = _user_balance('mom')
        routine_service.undo_step('mom', 'pm', 'cook_dinner', now=_at(14, 7))
        assert _user_balance('mom') == before
        routine_service.complete_step('mom', 'pm', 'cook_dinner', now=_at(14, 8))
        assert _user_balance('mom') == after

    def test_undo_endpoint_rejects_a_step_that_is_not_done(self, api_client):
        _seed_user('daughter')
        body = {"user_id": "daughter", "flow_key": "am", "step_key": "nope"}
        assert api_client.post("/api/routine/undo", json=body).status_code in (400, 404)


class TestRouterHttp:
    def test_get_today_unknown_user_returns_404(self, api_client):
        res = api_client.get("/api/routine/today", params={"user_id": "nobody"})
        assert res.status_code == 404

    def test_process_deadlines_endpoint_returns_a_summary(self, api_client):
        """スケジューラのタスク(monitors/routine_deadline_job.py)が叩くエンドポイント。"""
        _seed_user()
        res = api_client.post("/api/routine/deadlines/process")
        assert res.status_code == 200
        body = res.json()
        assert body['processed_users'] == 1
        assert body['failed_users'] == 0
        assert 'date' in body and 'transitions' in body

    def test_process_deadlines_endpoint_ignores_a_client_supplied_now(self, api_client):
        """締切判定の基準時刻をクライアントから指定できないこと。

        指定できるとチェックポイント通過(＝ボーナス確定)を任意の時刻で強制できてしまう。
        """
        _seed_user()
        res = api_client.post("/api/routine/deadlines/process", json={"now": "2024-01-15T23:59:00+09:00"})
        assert res.status_code == 200
        # 実時刻基準で処理されるため、2024-01-15 の行は作られない
        assert [r for r in _progress_rows('daughter') if r['progress_date'] == '2024-01-15'] == []

    def test_complete_invalid_flow_key_returns_422(self, api_client):
        res = api_client.post(
            "/api/routine/complete",
            json={"user_id": "daughter", "flow_key": "evening", "step_key": "wash"},
        )
        assert res.status_code == 422

    def test_get_today_missing_user_id_returns_422(self, api_client):
        res = api_client.get("/api/routine/today")
        assert res.status_code == 422


def _step_events(user_id='daughter', flow_key=None, source=None):
    """routine_step_events(migrations/0011)を記録順に取得するヘルパー。"""
    sql = "SELECT * FROM routine_step_events WHERE user_id=?"
    params: list = [user_id]
    if flow_key:
        sql += " AND flow_key=?"
        params.append(flow_key)
    if source:
        sql += " AND source=?"
        params.append(source)
    sql += " ORDER BY id"
    with get_db_cursor() as cur:
        return [dict(row) for row in cur.execute(sql, tuple(params))]


class TestStepEventRecording:
    """ステップの状態遷移が routine_step_events へ時刻つきで追記されること
    (migrations/0011)。steps_status は「今どうなっているか」しか持たないため、
    「何時に何を終えたか」はこのテーブルにしか残らない。"""

    def test_checklist_check_records_user_event_with_occurred_at(self, isolated_db):
        _seed_user()
        routine_service.complete_step('daughter', 'am', 'wash', now=_at(6, 12))

        events = _step_events(flow_key='am', source='user')
        assert len(events) == 1
        ev = events[0]
        assert ev['step_key'] == 'wash'
        assert ev['from_status'] == 'current'
        assert ev['to_status'] == 'done'
        assert ev['source'] == 'user'
        assert ev['progress_date'] == '2024-01-15'
        # 実時刻ではなく注入された now を基準にすること(テスト可能性のため)
        assert ev['occurred_at'] == _at(6, 12).isoformat()

    def test_uncheck_records_reverse_transition(self, isolated_db):
        """チェックリストは取り消せる(要件)。取り消しも遷移として残し、
        集計側が「6:12に終えたが6:15に取り消した」を復元できるようにする。"""
        _seed_user()
        routine_service.complete_step('daughter', 'am', 'wash', now=_at(6, 12))
        routine_service.undo_step('daughter', 'am', 'wash', now=_at(6, 15))

        events = _step_events(flow_key='am', source='user')
        assert [(e['from_status'], e['to_status'], e['occurred_at']) for e in events] == [
            ('current', 'done', _at(6, 12).isoformat()),
            ('done', 'current', _at(6, 15).isoformat()),
        ]

    def test_each_checklist_item_records_its_own_time(self, isolated_db):
        """所要時間の算出に必要な「項目ごとの時刻」が個別に残ること。"""
        _seed_user()
        routine_service.complete_step('daughter', 'am', 'meal', now=_at(6, 30))
        routine_service.complete_step('daughter', 'am', 'clothes', now=_at(6, 41))

        done_times = {
            e['step_key']: e['occurred_at']
            for e in _step_events(flow_key='am', source='user') if e['to_status'] == 'done'
        }
        assert done_times == {
            'meal': _at(6, 30).isoformat(),
            'clothes': _at(6, 41).isoformat(),
        }

    def test_forced_transition_is_distinguishable_from_user_action(self, isolated_db):
        """締切超過による'remind'/'done'は source='forced_transition' で記録され、
        自分でチェックした分(source='user')と区別できること。両者を同じ'done'として
        混ぜると所要時間の統計が壊れるため、この区別が本テーブルの肝になる。"""
        _seed_user()
        routine_service.complete_step('daughter', 'am', 'wash', now=_at(6, 0))
        routine_service.complete_step('daughter', 'am', 'meal', now=_at(6, 5))

        _state_after_deadlines('daughter', now=_at(7, 51))

        forced = _step_events(flow_key='am', source='forced_transition')
        # 締切までに一本道(ここでは朝の準備チェックリスト)を終えていないため、
        # 自由時間も'done'ではなく'remind'になる(自由時間の時間固定をやめる変更)。
        assert {e['step_key']: e['to_status'] for e in forced} == {
            'clothes': 'remind',
            'teeth': 'remind',
            'toilet': 'remind',
            'free': 'remind',
        }
        assert all(e['occurred_at'] == _at(7, 51).isoformat() for e in forced)

        user_done = {e['step_key'] for e in _step_events(flow_key='am', source='user')}
        assert user_done == {'wash', 'meal'}

    def test_forced_transition_recorded_only_once(self, isolated_db):
        """_apply_forced_transition は冪等(GET/POSTのどちらからも呼ばれる)。
        ポーリングのたびにイベントが増えないこと。"""
        _seed_user()
        routine_service.complete_step('daughter', 'am', 'wash', now=_at(6, 0))
        _state_after_deadlines('daughter', now=_at(7, 51))
        before = len(_step_events(flow_key='am'))

        _state_after_deadlines('daughter', now=_at(7, 52))
        _state_after_deadlines('daughter', now=_at(8, 30))

        assert len(_step_events(flow_key='am')) == before

    def test_no_duplicate_events_within_single_request(self, isolated_db):
        """complete_step は保存後にもう一度 _apply_forced_transition を通すため、
        1リクエスト内で _save_progress が2回走りうる。同じ遷移が二重に
        記録されないこと(occurred_atまで含めて完全一致する行が無いこと)。"""
        _seed_user()
        # 18:00の締切を過ぎてから寝る準備(チェックリスト)をチェックする経路
        routine_service.complete_step('daughter', 'pm', 'dinner', now=_at(18, 1))

        events = _step_events(flow_key='pm')
        keys = [
            (e['step_key'], e['from_status'], e['to_status'], e['source'], e['occurred_at'])
            for e in events
        ]
        assert len(keys) == len(set(keys))
        # 強制遷移の直後に dinner を自分でチェックした、という2種類が並ぶ
        assert ('dinner', 'current', 'done', 'user', _at(18, 1).isoformat()) in keys
        # 進行が'free'へ到達しないまま締切を過ぎたため、'free'は locked -> remind になる
        # (時間が来ただけでは自由時間を達成扱いにしない)
        assert ('free', 'locked', 'remind', 'forced_transition', _at(18, 1).isoformat()) in keys

    def test_non_checklist_step_completion_is_recorded(self, isolated_db):
        _seed_user()
        routine_service.complete_step('daughter', 'pm', 'handwash', now=_at(14, 3))

        events = _step_events(flow_key='pm')
        done = [e for e in events if e['step_key'] == 'handwash']
        assert len(done) == 1
        assert done[0]['to_status'] == 'done'
        assert done[0]['source'] == 'user'
        assert done[0]['occurred_at'] == _at(14, 3).isoformat()

    def test_weekend_skip_is_recorded_as_carryover_skip(self, isolated_db):
        """土日にスキップされた手洗いは「当日実施していないのにdone」なので、
        source='carryover_skip' として区別する(集計が0時ちょうどの達成として
        誤って所要時間に混ぜないため)。"""
        _seed_user()
        _finish_friday_pm()
        _state_after_deadlines('daughter', now=_saturday_at(14, 0))

        skips = _step_events(flow_key='pm', source='carryover_skip')
        assert [e['step_key'] for e in skips] == ['handwash', 'snack', 'homework']
        assert skips[0]['from_status'] is None
        assert skips[0]['to_status'] == 'done'
        assert skips[0]['progress_date'] == '2024-01-20'
        assert skips[0]['occurred_at'] == _saturday_at(14, 0).isoformat()

    def test_homework_carryover_from_friday_is_recorded_as_skip(self, isolated_db):
        """金曜に終わらせた宿題が土曜に繰越スキップされる場合、
        土曜側は 'user' ではなく 'carryover_skip' として残ること。"""
        _seed_user()
        for key in ('handwash', 'snack', 'homework'):
            routine_service.complete_step('daughter', 'pm', key, now=_friday_at(14, 0))

        _state_after_deadlines('daughter', now=_saturday_at(14, 0))

        saturday_skips = {
            e['step_key'] for e in _step_events(flow_key='pm', source='carryover_skip')
            if e['progress_date'] == '2024-01-20'
        }
        assert 'homework' in saturday_skips
        assert 'handwash' in saturday_skips

        friday_user = {
            e['step_key'] for e in _step_events(flow_key='pm', source='user')
            if e['progress_date'] == '2024-01-19' and e['to_status'] == 'done'
        }
        assert friday_user == {'handwash', 'snack', 'homework'}

    def test_am_and_pm_events_are_separated_by_flow_key(self, isolated_db):
        _seed_user()
        routine_service.complete_step('daughter', 'am', 'teeth', now=_at(6, 50))
        routine_service.complete_step('daughter', 'pm', 'handwash', now=_at(14, 2))

        assert {e['step_key'] for e in _step_events(flow_key='am', source='user')} == {'teeth'}
        assert {e['step_key'] for e in _step_events(flow_key='pm')} == {'handwash', 'snack'}


def _user_balance(user_id):
    with get_db_cursor() as cur:
        row = cur.execute(
            "SELECT gold, exp, level FROM quest_users WHERE user_id=?", (user_id,)
        ).fetchone()
    return row['gold'], row['exp'], row['level']


class TestAdultFlows:
    """パパ・ママには子ども用ではなく大人用のフローを出す。

    以前は全ユーザーが ROUTINE_FLOWS(子ども用)を共用していたため、親の画面にも
    「宿題」「明日の準備」が表示されていた(要件: これを無くし、代わりに大人版の
    すごろくを出す)。
    """

    def test_child_still_gets_child_flow(self, isolated_db):
        _seed_user(user_id='son', role='role_child')
        state = routine_service.get_today_state('son', now=_at(14, 0))
        keys = [s['key'] for s in state['flows']['pm']['steps']]
        assert 'homework' in keys
        assert 'tomorrow_prep' in keys

    def test_parent_pm_flow_has_no_child_steps(self, isolated_db):
        """パパのpmは14:00時点でまだ勤務中のため一本道の先頭が「お仕事」で、
        「帰宅・手洗い」「ひと休み」は持たない(要件確認済み: 平日の昼はお仕事だけ)。"""
        _seed_user(user_id='dad', role='role_adult')
        state = routine_service.get_today_state('dad', now=_at(14, 0))
        keys = [s['key'] for s in state['flows']['pm']['steps']]
        assert 'homework' not in keys
        assert 'tomorrow_prep' not in keys
        assert 'handwash' not in keys
        assert 'snack' not in keys
        assert keys == [
            'work', 'kitchen_reset', 'living_reset', 'free',
            'dinner', 'bath', 'nightclothes', 'nightteeth', 'sleep',
        ]

    def test_dad_weekday_pm_shows_only_work_before_checkpoint(self, isolated_db):
        """平日はキッチン/リビングリセットがweekday_skipで'done'扱いになるため、
        チェックポイントより前に実際にやることは「お仕事」だけになる。"""
        _seed_user(user_id='dad', role='role_adult')
        state = routine_service.get_today_state('dad', now=_at(14, 0))
        statuses = {s['key']: s['status'] for s in state['flows']['pm']['steps']}
        assert statuses['work'] == 'current'
        assert statuses['kitchen_reset'] == 'done'
        assert statuses['living_reset'] == 'done'

    def test_mom_pm_flow_has_her_own_task_step(self, isolated_db):
        _seed_user(user_id='mom', role='role_adult')
        state = routine_service.get_today_state('mom', now=_at(14, 0))
        keys = [s['key'] for s in state['flows']['pm']['steps']]
        assert keys == [
            'handwash', 'snack', 'cook_dinner', 'free',
            'dinner', 'bath', 'nightclothes', 'nightteeth', 'sleep',
        ]
        assert 'work' not in keys  # パパ固有のステップは混ざらない

    def test_parent_am_flow_matches_child_am_flow(self, isolated_db):
        """朝のチェックリストは子どもと同一(左右対称に見せるため)。"""
        _seed_user(user_id='dad', role='role_adult')
        _seed_user(user_id='son', role='role_child')
        dad = routine_service.get_today_state('dad', now=_at(6, 0))['flows']['am']
        son = routine_service.get_today_state('son', now=_at(6, 0))['flows']['am']
        # 休日専用の「朝のプリント1枚」(print)は子ども用だけの項目なので除いて比べる
        assert [s['key'] for s in dad['steps']] == [s['key'] for s in son['steps'] if s['key'] != 'print']

    def test_unknown_adult_falls_back_to_generic_adult_flow(self, isolated_db):
        """dad/mom以外のrole_adultユーザーも、子ども用フローには落ちない。"""
        _seed_user(user_id='grandpa', role='role_adult')
        state = routine_service.get_today_state('grandpa', now=_at(14, 0))
        keys = [s['key'] for s in state['flows']['pm']['steps']]
        assert 'homework' not in keys
        assert keys[:3] == ['handwash', 'snack', 'free']

    def test_role_null_user_falls_back_to_child_flow(self, isolated_db):
        """quest_users.roleがNULLの旧データは従来どおり子ども用フローになる。"""
        with get_db_cursor(commit=True) as cur:
            cur.execute(
                "INSERT INTO quest_users (user_id, name, job_class, level, exp, gold) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                ('legacy', 'レガシー', 'Novice', 1, 0, 0),
            )
        state = routine_service.get_today_state('legacy', now=_at(14, 0))
        assert 'homework' in [s['key'] for s in state['flows']['pm']['steps']]

    def test_parent_cannot_complete_a_child_only_step(self, isolated_db):
        from fastapi import HTTPException
        _seed_user(user_id='dad', role='role_adult')
        with pytest.raises(HTTPException) as exc_info:
            routine_service.complete_step('dad', 'pm', 'homework', now=_at(14, 0))
        assert exc_info.value.status_code == 404

    def test_dad_work_step_is_skipped_on_weekend(self, isolated_db):
        """土日は勤務が無いため「お仕事」はスキップされ、代わりにキッチン/リビング
        リセットが出る(要件確認済み: 土日は別のステップにする)。

        これが無いと土日はチェックポイントより前のステップが0個になり、何もせずに
        満額ボーナスが入ってしまう。
        """
        _seed_user(user_id='dad', role='role_adult')
        state = routine_service.get_today_state('dad', now=_saturday_at(14, 0))
        statuses = {s['key']: s['status'] for s in state['flows']['pm']['steps']}
        assert statuses['work'] == 'done'
        # 一本道(チェックリストではない)なので、先頭のキッチンリセットだけが
        # 'current' になり、リビングリセットはその完了待ちで 'locked' のまま。
        assert statuses['kitchen_reset'] == 'current'
        assert statuses['living_reset'] == 'locked'

    def test_mom_cook_dinner_step_is_not_skipped_on_weekend(self, isolated_db):
        """夕食づくりは毎日行うため、元クエスト(id=21、'days'指定なし)と同じく
        土日もスキップされない。"""
        _seed_user(user_id='mom', role='role_adult')
        state = routine_service.get_today_state('mom', now=_saturday_at(14, 0))
        statuses = {s['key']: s['status'] for s in state['flows']['pm']['steps']}
        assert statuses['cook_dinner'] == 'locked'


class TestStepRewards:
    """quest_data.QUESTS から大人用すごろくへ寄せたクエストの、ステップ個別報酬。"""

    def test_child_steps_have_no_step_reward(self, isolated_db):
        _seed_user(user_id='son', role='role_child', gold=0, exp=0)
        state = routine_service.complete_step('son', 'pm', 'handwash', now=_at(14, 0))
        assert state['granted_gold'] == 0
        assert state['granted_exp'] == 0
        assert _user_balance('son')[:2] == (0, 0)

    def test_work_grants_the_retired_quest_reward_and_undo_takes_it_back(self, isolated_db):
        """旧クエスト id=10「会社勤務(通常)」と同額(exp200/gold100)が入り、もどすと戻る。"""
        _seed_user(user_id='dad', role='role_adult', gold=0, exp=0)
        before = _user_balance('dad')
        state = routine_service.complete_step('dad', 'pm', 'work', now=_at(14, 0))
        assert state['granted_gold'] == 100
        assert state['granted_exp'] == 200
        assert _user_balance('dad')[0] == 100

        routine_service.undo_step('dad', 'pm', 'work', now=_at(14, 1))
        assert _user_balance('dad') == before

    def test_work_reported_after_the_deadline_still_grants_the_reward(self, isolated_db):
        """仕事が締切(17:30)を過ぎて終わった日も、後から押せば同じ額が入る。"""
        _seed_user(user_id='dad', role='role_adult', gold=0, exp=0)
        _state_after_deadlines('dad', now=_at(17, 31))
        gold_before = _user_balance('dad')[0]
        state = routine_service.complete_step('dad', 'pm', 'work', now=_at(20, 0))
        assert state['granted_gold'] == 100
        assert _user_balance('dad')[0] == gold_before + 100

    def test_cook_dinner_grants_the_retired_quest_reward(self, isolated_db):
        """旧クエスト id=21「夕食を作る」と同額(exp150/gold150)がその場で入る。"""
        _seed_user(user_id='mom', role='role_adult', gold=0, exp=0)
        routine_service.complete_step('mom', 'pm', 'handwash', now=_at(14, 0))
        state = routine_service.complete_step('mom', 'pm', 'snack', now=_at(14, 1))
        assert state['granted_gold'] == 0  # ひと休みには報酬が無い

        state = routine_service.complete_step('mom', 'pm', 'cook_dinner', now=_at(14, 2))
        assert state['granted_gold'] == 150
        assert state['granted_exp'] == 150
        gold, _exp, _level = _user_balance('mom')
        assert gold == 150

    def test_step_reward_is_not_granted_twice(self, isolated_db):
        """一本道のステップは完了後に再度completeできない(=二重付与にならない)。"""
        from fastapi import HTTPException
        _seed_user(user_id='mom', role='role_adult', gold=0, exp=0)
        routine_service.complete_step('mom', 'pm', 'handwash', now=_at(14, 0))
        routine_service.complete_step('mom', 'pm', 'snack', now=_at(14, 1))
        routine_service.complete_step('mom', 'pm', 'cook_dinner', now=_at(14, 2))
        assert _user_balance('mom')[0] == 150

        with pytest.raises(HTTPException) as exc_info:
            routine_service.complete_step('mom', 'pm', 'cook_dinner', now=_at(14, 3))
        assert exc_info.value.status_code == 409
        assert _user_balance('mom')[0] == 150

    def test_weekend_skipped_step_grants_nothing(self, isolated_db):
        """weekend_skipで'done'扱いになったステップには報酬が入らない。

        パパの「お仕事」は報酬を持たないため、報酬を持つステップでこの性質を
        確かめられるよう、ここではママの土曜フローで cook_dinner が(スキップ
        されず)'locked'のままであり報酬も入っていないことを併せて確認する。
        """
        _seed_user(user_id='dad', role='role_adult', gold=0, exp=0)
        _seed_user(user_id='mom', role='role_adult', gold=0, exp=0)
        dad = routine_service.get_today_state('dad', now=_saturday_at(14, 0))
        dad_statuses = {s['key']: s['status'] for s in dad['flows']['pm']['steps']}
        assert dad_statuses['work'] == 'done'
        assert _user_balance('dad')[0] == 0

        routine_service.get_today_state('mom', now=_saturday_at(14, 0))
        assert _user_balance('mom')[0] == 0

    def test_missed_step_at_checkpoint_grants_nothing(self, isolated_db):
        """18:00の締切までに完了しなかったステップは'remind'になり、報酬は入らない
        (チェックポイント通過ボーナスの按分だけが入る)。"""
        _seed_user(user_id='mom', role='role_adult', gold=0, exp=0)
        routine_service.complete_step('mom', 'pm', 'handwash', now=_at(14, 0))
        state = _state_after_deadlines('mom', now=_at(18, 1))['flows']['pm']
        statuses = {s['key']: s['status'] for s in state['steps']}
        assert statuses['cook_dinner'] == 'remind'
        # 3ステップ中1つだけ完了 → 満額150Goldの1/3。夕食づくりの150Goldは入らない。
        gold, _exp, _level = _user_balance('mom')
        assert gold == round(150 * (1 / 3))

    def test_step_rewards_are_exposed_per_step(self, isolated_db):
        _seed_user(user_id='mom', role='role_adult')
        state = routine_service.get_today_state('mom', now=_at(14, 0))
        by_key = {s['key']: s for s in state['flows']['pm']['steps']}
        assert (by_key['cook_dinner']['gold'], by_key['cook_dinner']['exp']) == (150, 150)
        assert (by_key['snack']['gold'], by_key['snack']['exp']) == (0, 0)

    def test_get_today_state_never_grants_step_rewards(self, isolated_db):
        _seed_user(user_id='mom', role='role_adult', gold=0, exp=0)
        for _ in range(3):
            state = routine_service.get_today_state('mom', now=_at(14, 0))
            assert state['flows']['pm']['granted_gold'] == 0
        assert _user_balance('mom')[0] == 0

    def test_step_reward_level_up_is_reported(self, isolated_db):
        """ステップ個別報酬でレベルアップした場合もleveled_upが立つ
        (チェックポイントボーナスと同じ扱い)。"""
        _seed_user(user_id='mom', role='role_adult', gold=0, exp=0, level=1)
        routine_service.complete_step('mom', 'pm', 'handwash', now=_at(14, 0))
        routine_service.complete_step('mom', 'pm', 'snack', now=_at(14, 1))
        state = routine_service.complete_step('mom', 'pm', 'cook_dinner', now=_at(14, 2))
        _gold, _exp, level = _user_balance('mom')
        assert state['leveled_up'] is (level > 1)
        if state['leveled_up']:
            assert state['new_level'] == level


class TestDadWeekdayWeekendSplit:
    """パパのpmは平日「お仕事」のみ、土日はキッチン/リビングリセットに入れ替わる。

    土日に「お仕事」だけをスキップすると、チェックポイントより前のステップが0個になり
    何もせずに満額ボーナスが入ってしまうため、weekday_skip=True のステップを土日側に
    置いて按分対象を確保している(要件確認済み)。
    """

    def test_weekday_bonus_is_full_after_completing_work_alone(self, isolated_db):
        """平日は「お仕事」1つを終えれば按分対象が全て'done'になり満額ボーナス。"""
        _seed_user(user_id='dad', role='role_adult', gold=0, exp=0)
        routine_service.complete_step('dad', 'pm', 'work', now=_at(14, 0))
        _state_after_deadlines('dad', now=_at(17, 31))  # チェックポイント通過
        gold, _exp, _level = _user_balance('dad')
        assert gold == 250  # 満額150 + 「お仕事」の個別報酬100

    def test_weekend_bonus_is_zero_when_nothing_is_done(self, isolated_db):
        """土日に何もしなければボーナスは0になる。

        以前は2段階で壊れていた: (1) 土日のチェックポイント前ステップが0個で
        _eligible_done_ratio がゼロ除算回避のため 1.0 を返し常に満額だった、
        (2) 土日用ステップを足した後も、スキップされた「お仕事」が'done'扱いの
        まま按分の分子・分母の両方に入り 1/3 = 50Gold が入っていた。
        スキップ分を分母からも除くようにして(migrations/0012)、両方とも解消した。
        """
        _seed_user(user_id='dad', role='role_adult', gold=0, exp=0)
        _state_after_deadlines('dad', now=_saturday_at(18, 1))
        gold, _exp, _level = _user_balance('dad')
        assert gold == 0

    def test_weekend_full_bonus_requires_both_reset_steps(self, isolated_db):
        """土日はキッチン/リビングの2つを終えて初めて満額になる。

        あわせて、旧クエスト id=12/13 と同額(各exp80/gold50)がその場で入る。
        """
        _seed_user(user_id='dad', role='role_adult', gold=0, exp=0)
        state = routine_service.complete_step('dad', 'pm', 'kitchen_reset', now=_saturday_at(15, 0))
        assert state['granted_gold'] == 50
        assert state['granted_exp'] == 80
        state = routine_service.complete_step('dad', 'pm', 'living_reset', now=_saturday_at(15, 1))
        assert state['granted_gold'] == 50

        _state_after_deadlines('dad', now=_saturday_at(18, 1))  # チェックポイント通過
        gold, _exp, _level = _user_balance('dad')
        assert gold == 50 + 50 + 150  # ステップ個別報酬2件 + 満額ボーナス

    def test_weekday_reset_steps_grant_nothing(self, isolated_db):
        """平日はweekday_skipで'done'扱いになるだけで、報酬は入らない。"""
        _seed_user(user_id='dad', role='role_adult', gold=0, exp=0)
        routine_service.get_today_state('dad', now=_at(14, 0))
        assert _user_balance('dad')[0] == 0

    def test_weekday_reset_step_cannot_be_completed(self, isolated_db):
        """平日はスキップ済みのため、キッチンリセットを完了報告しようとしても弾かれる。"""
        from fastapi import HTTPException
        _seed_user(user_id='dad', role='role_adult', gold=0, exp=0)
        with pytest.raises(HTTPException) as exc_info:
            routine_service.complete_step('dad', 'pm', 'kitchen_reset', now=_at(14, 0))
        assert exc_info.value.status_code == 409
        assert _user_balance('dad')[0] == 0


class TestPmCheckpointIsSeventeenThirty:
    """夕方(自由時間→寝る準備)の締切は全員共通で17:30(要件確認済み)。"""

    def test_child_pm_checkpoint(self, isolated_db):
        _seed_user(user_id='son', role='role_child')
        state = routine_service.get_today_state('son', now=_at(14, 0))
        assert state['flows']['pm']['checkpoint_time'] == '17:30'

    def test_parent_pm_checkpoint(self, isolated_db):
        _seed_user(user_id='dad', role='role_adult')
        _seed_user(user_id='mom', role='role_adult')
        for uid in ('dad', 'mom'):
            state = routine_service.get_today_state(uid, now=_at(14, 0))
            assert state['flows']['pm']['checkpoint_time'] == '17:30'

    def test_am_checkpoint_is_unchanged(self, isolated_db):
        """朝の締切(平日07:50/土日12:00)は変更していない。"""
        _seed_user(user_id='son', role='role_child')
        assert routine_service.get_today_state('son', now=_at(6, 0))['flows']['am']['checkpoint_time'] == '07:50'
        assert routine_service.get_today_state('son', now=_saturday_at(6, 0))['flows']['am']['checkpoint_time'] == '12:00'

    def test_child_homework_is_reminded_after_1730(self, isolated_db):
        """17:30を過ぎると一本道の未完了ステップは'remind'になり、寝る準備へ進む。

        明日の準備は寝る準備チェックリストへ移したので、締切では'current'になる。
        """
        _seed_user(user_id='son', role='role_child')
        state = _state_after_deadlines('son', now=_at(17, 31))['flows']['pm']
        statuses = {x['key']: x['status'] for x in state['steps']}
        assert statuses['homework'] == 'remind'
        assert statuses['tomorrow_prep'] == 'current'
        assert state['in_free_time'] is False

    def test_child_flow_still_active_just_before_1730(self, isolated_db):
        """17:29時点ではまだ通過していない。"""
        _seed_user(user_id='son', role='role_child')
        state = routine_service.get_today_state('son', now=_at(17, 29))['flows']['pm']
        statuses = {x['key']: x['status'] for x in state['steps']}
        assert statuses['homework'] != 'remind'


class TestRetiredQuestsAreGone:
    """すごろくへ寄せたクエストが quest_data.QUESTS に残っていないこと(二重計上防止)。

    逆に、すごろくへ寄せていないクエストは残っていることも併せて確認する。
    """

    def test_moved_quest_removed_from_quest_master_data(self):
        import quest_data
        ids = {q['id'] for q in quest_data.QUESTS}
        assert 21 not in ids    # 夕食を作る(ママ) → MOM_ROUTINE_FLOWS の cook_dinner へ
        assert 1006 not in ids  # 幼稚園の連絡帳記入 → 現在行っていないため廃止
        assert 10 not in ids    # 会社勤務(パパ) → DAD_ROUTINE_FLOWS の work へ
        assert 12 not in ids    # キッチンリセット(パパ) → DAD_ROUTINE_FLOWS の土日ステップへ
        assert 13 not in ids    # リビングリセット(パパ) → 同上
        assert 1100 not in ids  # 【朝】毎朝ミッション → amの朝の準備チェックリストへ統合
        assert 1105 not in ids  # 【夜】就寝ミッション → pmの「就寝」ステップへ報酬ごと移設

    def test_quests_not_moved_to_routine_remain(self):
        """残業の日の「会社勤務(高負荷・残業)」は、すごろくに無いのでクエストのまま残す。"""
        import quest_data
        by_id = {q['id']: q for q in quest_data.QUESTS}
        assert 11 in by_id


class TestSkippedKeysPersistence:
    """スキップ分を按分の母数から除くための土台(migrations/0012 skipped_keys)。"""

    def test_skipped_keys_are_persisted_on_the_progress_row(self, isolated_db):
        """行の作成時にスキップ判定が確定値として保存される。"""
        _seed_user(gold=0, exp=0)
        _finish_friday_pm()
        _state_after_deadlines('daughter', now=_saturday_at(14, 0))
        with get_db_cursor() as cur:
            row = cur.execute(
                "SELECT skipped_keys FROM routine_progress "
                "WHERE user_id='daughter' AND flow_key='pm' AND progress_date='2024-01-20'"
            ).fetchone()
        # 土曜のpmは手洗い・おやつ休憩・宿題がスキップ対象(明日の準備は金曜未完了)。
        assert sorted(json.loads(row['skipped_keys'])) == ['handwash', 'homework', 'snack']

    def test_weekday_progress_has_no_skipped_keys(self, isolated_db):
        """平日の子ども用フローはスキップ無しなので空配列で始まる。"""
        _seed_user(gold=0, exp=0)
        _state_after_deadlines('daughter', now=_friday_at(14, 0))
        with get_db_cursor() as cur:
            row = cur.execute(
                "SELECT skipped_keys FROM routine_progress "
                "WHERE user_id='daughter' AND flow_key='pm'"
            ).fetchone()
        assert json.loads(row['skipped_keys']) == []

    def test_ratio_is_zero_when_every_eligible_step_is_skipped(self):
        """チェックポイント前が全てスキップなら満額ではなく0(ゼロ除算回避の穴)。

        現行のフロー定義では起こらないが、以前はこの場合に1.0(満額)を返しており、
        「何もしていないのに満額」の入口になっていたため、合成フローで固定しておく。
        """
        flow = {
            'title': 'テスト用',
            'day_of_week': routine_data.ALL_DAYS,
            'start_trigger_time': '14:00',
            'steps': [
                {'key': 'a', 'label': 'a', 'icon_key': 'free', 'checkpoint_time': None,
                 'weekend_checkpoint_time': None, 'weekend_skip': True,
                 'weekend_carryover': False, 'checklist': False},
                {'key': 'free', 'label': '自由時間', 'icon_key': 'free', 'checkpoint_time': '17:30',
                 'weekend_checkpoint_time': None, 'weekend_skip': False,
                 'weekend_carryover': False, 'checklist': False},
            ],
        }
        progress = {'steps_status': {'a': 'done', 'free': 'locked'}, 'skipped_keys': {'a'}}
        assert routine_service._eligible_done_ratio(flow, progress) == 0.0


class TestCatchUpAfterDeadline:
    """自由時間の時間固定をやめる変更(要件: 宿題を飛ばして自由時間に入らせない／
    遅れても終わらせたらテレビはつく)。締切は満額ボーナスの締切としてだけ残る。"""

    def test_free_time_is_not_granted_by_the_clock(self, isolated_db, monkeypatch):
        """締切が来ただけでは自由時間は'done'にならず、TVも解錠されない。"""
        monkeypatch.setattr(config, "TV_PLUG_DEVICE_ID", "plug-1")
        mock_trigger = MagicMock()
        monkeypatch.setattr(switchbot_service, "trigger_tv_unlock", mock_trigger)
        _seed_user(user_id='son', role='role_child', gold=0, exp=0)

        state = _state_after_deadlines('son', now=_at(17, 31))['flows']['pm']
        statuses = {x['key']: x['status'] for x in state['steps']}
        assert statuses['free'] == 'remind'
        assert state['in_free_time'] is False
        mock_trigger.assert_not_called()
        # 寝る準備は締切で活性化する(晩ごはん・お風呂は宿題の進捗と無関係に進むため)
        assert statuses['dinner'] == 'current'

    def test_catch_up_after_deadline_unlocks_tv(self, isolated_db, monkeypatch):
        """締切後でも一本道を全部終えれば自由時間が'done'になりTVがつく。"""
        monkeypatch.setattr(config, "TV_PLUG_DEVICE_ID", "plug-1")
        mock_trigger = MagicMock()
        monkeypatch.setattr(switchbot_service, "trigger_tv_unlock", mock_trigger)
        _seed_user(user_id='son', role='role_child', gold=0, exp=0)

        _state_after_deadlines('son', now=_at(17, 31))  # 締切通過
        routine_service.complete_step('son', 'pm', 'handwash', now=_at(18, 0))
        routine_service.complete_step('son', 'pm', 'unpack', now=_at(18, 5))
        routine_service.complete_step('son', 'pm', 'homework', now=_at(18, 10))
        mock_trigger.assert_not_called()  # ピアノが残っているうちは解錠しない

        state = routine_service.complete_step('son', 'pm', 'piano', now=_at(18, 20))
        statuses = {x['key']: x['status'] for x in state['steps']}
        assert statuses['piano'] == 'done'
        assert statuses['free'] == 'done'
        mock_trigger.assert_called_once_with("夕方の一本道を締切後に完了(追いつき)")

    def test_catch_up_does_not_increase_the_bonus(self, isolated_db):
        """追いつき完了でもボーナスは締切時点の按分のまま(締切の意味を残すため)。"""
        _seed_user(gold=0, exp=0)
        routine_service.complete_step('daughter', 'pm', 'handwash', now=_at(14, 0))
        _state_after_deadlines('daughter', now=_at(17, 31))  # 1/3で確定
        fixed_gold, _exp, _level = _user_balance('daughter')
        assert fixed_gold == round(150 * (1 / 3))

        routine_service.complete_step('daughter', 'pm', 'snack', now=_at(18, 0))
        routine_service.complete_step('daughter', 'pm', 'homework', now=_at(18, 5))
        gold, _exp, _level = _user_balance('daughter')
        assert gold == fixed_gold  # 増えない

    def test_catch_up_is_possible_even_after_the_flow_is_finished(self, isolated_db):
        """就寝まで終えた後でも、残った「まだだよ」は完了報告できる。"""
        _seed_user('child', gold=0, exp=0)
        _state_after_deadlines('child', now=_at(17, 31))
        for key in ('dinner', 'bath', 'nightclothes', 'nightteeth', 'tomorrow_prep'):
            routine_service.complete_step('child', 'pm', key, now=_at(18, 0))
        routine_service.complete_step('child', 'pm', 'sleep', now=_at(20, 0))

        state = routine_service.complete_step('child', 'pm', 'homework', now=_at(20, 30))
        statuses = {x['key']: x['status'] for x in state['steps']}
        assert statuses['homework'] == 'done'
        assert statuses['free'] == 'remind'  # 手洗い・おやつがまだなので自由時間は未達成

    def test_catch_up_does_not_move_the_current_step(self, isolated_db):
        """追いつき完了は進行(current_step_index)を巻き戻さない。"""
        _seed_user(gold=0, exp=0)
        before = _state_after_deadlines('daughter', now=_at(17, 31))['flows']['pm']
        assert before['current_step_index'] == 4  # 'dinner'

        state = routine_service.complete_step('daughter', 'pm', 'handwash', now=_at(18, 0))
        assert state['current_step_index'] == 4

    def test_morning_checklist_has_no_catch_up(self, isolated_db):
        """朝の準備(チェックリスト)は締切後の追いつき対象外(登校時刻は動かせないため)。"""
        from fastapi import HTTPException
        _seed_user()
        _state_after_deadlines('daughter', now=_at(7, 51))
        with pytest.raises(HTTPException) as exc_info:
            routine_service.complete_step('daughter', 'am', 'clothes', now=_at(8, 0))
        assert exc_info.value.status_code == 400

    def test_checkpoint_itself_cannot_be_completed_as_a_catch_up(self, isolated_db):
        """自由時間(チェックポイント)自身は追いつき完了の対象外。

        締切超過時、一本道が終わっていなければチェックポイント自身も'remind'になる。
        これを直接完了報告できてしまうと、宿題を残したまま自由時間を'done'にできて
        しまうため(レビュー指摘)、`checkpoint_time`を持つステップは追いつきの対象から
        外している。
        """
        from fastapi import HTTPException
        _seed_user(gold=0, exp=0)
        state = _state_after_deadlines('daughter', now=_at(17, 31))['flows']['pm']
        assert {x['key']: x['status'] for x in state['steps']}['free'] == 'remind'

        with pytest.raises(HTTPException) as exc_info:
            routine_service.complete_step('daughter', 'pm', 'free', now=_at(18, 0))
        assert exc_info.value.status_code in (400, 409)

        after = _state_after_deadlines('daughter', now=_at(18, 1))['flows']['pm']
        assert {x['key']: x['status'] for x in after['steps']}['free'] == 'remind'

    def test_checkpoint_stays_completable_only_through_the_path(self, isolated_db, monkeypatch):
        """自由時間を直接叩こうとした後でも、一本道を終えればTVは正しく解錠される。"""
        monkeypatch.setattr(config, "TV_PLUG_DEVICE_ID", "plug-1")
        mock_trigger = MagicMock()
        monkeypatch.setattr(switchbot_service, "trigger_tv_unlock", mock_trigger)
        _seed_user(user_id='son', role='role_child', gold=0, exp=0)
        _state_after_deadlines('son', now=_at(17, 31))

        from fastapi import HTTPException
        with pytest.raises(HTTPException):
            routine_service.complete_step('son', 'pm', 'free', now=_at(18, 0))

        for key in ('handwash', 'unpack', 'homework', 'piano'):
            state = routine_service.complete_step('son', 'pm', key, now=_at(18, 5))
        assert {x['key']: x['status'] for x in state['steps']}['free'] == 'done'
        mock_trigger.assert_called_once_with("夕方の一本道を締切後に完了(追いつき)")

    def test_adult_step_reward_is_granted_on_catch_up(self, isolated_db):
        """ママが夕食を締切後に作っても、ステップ個別報酬は入る。"""
        _seed_user(user_id='mom', role='role_adult', gold=0, exp=0)
        _state_after_deadlines('mom', now=_at(17, 31))
        routine_service.complete_step('mom', 'pm', 'handwash', now=_at(18, 0))
        routine_service.complete_step('mom', 'pm', 'snack', now=_at(18, 5))
        state = routine_service.complete_step('mom', 'pm', 'cook_dinner', now=_at(18, 30))
        assert state['granted_gold'] == 150
        assert state['granted_exp'] == 150


class TestBedtimeMissionMovedToSleepStep:
    """退役した id=1105「【夜】就寝ミッション」(exp50/gold70)の報酬を「就寝」ステップへ
    移設したこと(要件: 同じことをクエストとすごろくで二重に報告させない)。

    寝る準備チェックリストはチェックポイント通過後にあり、チェックしても通過ボーナスは
    一切増えない。クエストを消すだけだと夜の生活動線が完全に無報酬になってしまうため、
    id=21/12/13 と同じ「クエストを退役させ報酬をステップへ寄せる」方式で移している。
    """

    def _reach_sleep(self, user_id):
        """寝る準備を全項目終えて「就寝」が'current'になるところまで進める。"""
        _state_after_deadlines(user_id, now=_at(17, 31))  # 締切通過で寝る準備が活性化
        for key in ('dinner', 'bath', 'nightclothes', 'nightteeth'):
            routine_service.complete_step(user_id, 'pm', key, now=_at(18, 0))

    def test_child_sleep_step_grants_the_retired_quest_reward(self, isolated_db):
        _seed_user('child', gold=0, exp=0)
        # 子ども用フローは明日の準備も寝る準備チェックリストの一員。
        _state_after_deadlines('child', now=_at(17, 31))
        for key in ('dinner', 'bath', 'nightclothes', 'nightteeth', 'tomorrow_prep'):
            routine_service.complete_step('child', 'pm', key, now=_at(18, 0))

        state = routine_service.complete_step('child', 'pm', 'sleep', now=_at(21, 0))
        assert state['granted_gold'] == 70
        assert state['granted_exp'] == 50

    def test_adult_sleep_step_grants_it_too(self, isolated_db):
        """元クエストは target='all' だったので大人も対象。"""
        _seed_user(user_id='dad', role='role_adult', gold=0, exp=0)
        self._reach_sleep('dad')

        state = routine_service.complete_step('dad', 'pm', 'sleep', now=_at(21, 0))
        assert state['granted_gold'] == 70
        assert state['granted_exp'] == 50

    def test_night_checklist_itself_grants_nothing(self, isolated_db):
        """報酬は「就寝」に集約する(チェックリスト各項目には付けない)。

        元クエストが「全部できたらクリア！」だったのと同じ条件を、就寝が寝る準備を
        全項目終えないと着手できないという既存の仕組みで表現している。
        """
        _seed_user(user_id='dad', role='role_adult', gold=0, exp=0)
        self._reach_sleep('dad')
        gold, exp, _level = _user_balance('dad')
        assert gold == 0
        assert exp == 0


class TestTvUnlockFiresOnlyAfterCommit:
    """Issue #737 (AUDIT-007): 不可逆な副作用をコミット後に起動する。

    trigger_tv_unlock は daemon スレッドを起動する fire-and-forget であり、呼んだ
    瞬間に取り消せない。以前は get_db_cursor(commit=True) の with ブロック内で
    呼んでいたため、その後のコミットが失敗(database is locked のリトライ超過・
    ディスクフル)してロールバックされても TV だけが点きうる状態だった。
    さらにチェックリスト経路では was_all_done が「今回の DB 状態」から計算される
    ため、ロールバック後にもう一度チェックすると **TV 解錠が二度発火する**。
    approval_service._process_approve_quest_locked と同じパターンへ揃えてある。
    """

    def test_tv_unlock_is_not_fired_when_the_transaction_fails(self, isolated_db, monkeypatch):
        monkeypatch.setattr(config, "TV_PLUG_DEVICE_ID", "plug-1")
        mock_trigger = MagicMock()
        monkeypatch.setattr(switchbot_service, "trigger_tv_unlock", mock_trigger)
        _seed_user(user_id='son', role='role_child')

        for key in ('meal', 'clothes', 'wash', 'teeth'):
            routine_service.complete_step('son', 'am', key, now=_at(6, 0))
        mock_trigger.assert_not_called()

        # 全項目達成の直後(= TV 解錠の判定後)に走る保存処理を失敗させる
        def _boom(*args, **kwargs):
            raise RuntimeError("database is locked")

        monkeypatch.setattr(routine_service, "_save_progress", _boom)
        with pytest.raises(RuntimeError):
            routine_service.complete_step('son', 'am', 'toilet', now=_at(6, 0))

        assert mock_trigger.call_count == 0, "コミットされていないのに TV が点いている"

    def test_tv_unlock_is_fired_once_the_transaction_succeeds(self, isolated_db, monkeypatch):
        """失敗後に再試行すれば、正常系では従来どおり1回だけ発火すること。"""
        monkeypatch.setattr(config, "TV_PLUG_DEVICE_ID", "plug-1")
        mock_trigger = MagicMock()
        monkeypatch.setattr(switchbot_service, "trigger_tv_unlock", mock_trigger)
        _seed_user(user_id='son', role='role_child')

        for key in ('meal', 'clothes', 'wash', 'teeth', 'toilet'):
            routine_service.complete_step('son', 'am', key, now=_at(6, 0))

        mock_trigger.assert_called_once()
        assert "朝の準備チェックリスト全項目達成" in mock_trigger.call_args[0][0]

    def test_internal_flag_does_not_leak_into_the_response(self, isolated_db, monkeypatch):
        """このリクエスト限りのフラグがAPIレスポンスへ漏れないこと。"""
        monkeypatch.setattr(config, "TV_PLUG_DEVICE_ID", "plug-1")
        monkeypatch.setattr(switchbot_service, "trigger_tv_unlock", MagicMock())
        _seed_user(user_id='son', role='role_child')

        result = None
        for key in ('meal', 'clothes', 'wash', 'teeth', 'toilet'):
            result = routine_service.complete_step('son', 'am', key, now=_at(6, 0))

        assert result is not None
        assert "_tv_unlock_reason" not in json.dumps(result, ensure_ascii=False, default=str)


class TestSonPmFlow:
    """智矢(son)の午後は「手洗い→給食袋・体操服・連絡物を出す→宿題→ピアノ」。
    涼花(daughter)は「手洗い→おやつ休憩→なぞり書き」。"""

    def test_son_pm_path_replaces_snack_with_unpack(self, isolated_db):
        _seed_user(user_id='son', role='role_child')
        _seed_user(user_id='daughter', role='role_child')
        son = routine_service.get_today_state('son', now=_at(14, 0))['flows']['pm']
        daughter = routine_service.get_today_state('daughter', now=_at(14, 0))['flows']['pm']
        assert [s['key'] for s in son['steps']][:5] == ['handwash', 'unpack', 'homework', 'piano', 'free']
        assert [s['key'] for s in daughter['steps']][:4] == ['handwash', 'snack', 'homework', 'free']

    def test_son_unpack_is_skipped_on_offdays(self, isolated_db):
        _seed_user(user_id='son', role='role_child')
        sat = routine_service.get_today_state('son', now=_saturday_at(14, 0))['flows']['pm']
        statuses = {s['key']: s['status'] for s in sat['steps']}
        assert statuses['handwash'] == 'done' and statuses['unpack'] == 'done'

    def test_son_piano_comes_every_day(self, isolated_db):
        """宿題が繰り越しで不要な土曜でも、ピアノは毎日出る(要件確認済み、2026-12-30)。"""
        _seed_user(user_id='son', role='role_child')
        for key in ('handwash', 'unpack', 'homework', 'piano'):
            routine_service.complete_step('son', 'pm', key, now=_friday_at(14, 0))
        sat = routine_service.get_today_state('son', now=_saturday_at(14, 0))['flows']['pm']
        statuses = {s['key']: s['status'] for s in sat['steps']}
        assert (statuses['homework'], statuses['piano'], statuses['free']) == ('done', 'current', 'locked')


class TestDaughterPmFlow:
    def test_no_tomorrow_prep_and_homework_is_tracing(self, isolated_db):
        _seed_user()
        pm = routine_service.get_today_state('daughter', now=_at(14, 0))['flows']['pm']
        assert [s['key'] for s in pm['steps']] == [
            'handwash', 'snack', 'homework', 'free', 'dinner', 'bath', 'nightclothes', 'nightteeth', 'sleep',
        ]
        assert pm['steps'][2]['label'] == 'なぞり書き'


class TestFlowChangedDuringTheDay:
    """ステップを足し引きしてデプロイした日に、変更前の定義で作られた当日行が残っている場合。"""

    OLD_SON = ['handwash', 'unpack', 'homework', 'free', 'dinner', 'bath', 'nightclothes', 'nightteeth',
               'tomorrow_prep', 'sleep']
    OLD_DAUGHTER = ['handwash', 'snack', *OLD_SON[2:]]

    def _seed_row(self, user_id, keys, statuses, index, in_free_time=0, bonus=0):
        _seed_user(user_id=user_id, role='role_child')
        with get_db_cursor(commit=True) as cur:
            cur.execute(
                "INSERT INTO routine_progress (user_id, flow_key, progress_date, current_step_index, in_free_time, "
                "steps_status, skipped_keys, bonus_gold, bonus_exp, created_at, updated_at) "
                "VALUES (?, 'pm', '2024-01-15', ?, ?, ?, '[]', ?, 0, 'x', 'x')",
                (user_id, index, in_free_time, json.dumps(dict(zip(keys, statuses, strict=True))), bonus),
            )

    def test_free_time_is_kept_and_the_new_step_is_not_required(self, isolated_db):
        self._seed_row('son', self.OLD_SON, ['done'] * 3 + ['current'] + ['locked'] * 6, 3, in_free_time=1)
        pm = routine_service.get_today_state('son', now=_at(16, 0))['flows']['pm']
        assert pm['in_free_time'] is True
        assert pm['steps'][pm['current_step_index']]['key'] == 'free'

    def test_deadline_bonus_is_not_granted_twice(self, isolated_db):
        self._seed_row('son', self.OLD_SON, ['done'] * 4 + ['current'] * 5 + ['locked'], 4, bonus=150)
        pm = _state_after_deadlines('son', now=_at(18, 0))['flows']['pm']
        assert _user_balance('son')[0] == 0  # 締切のボーナスは変更前に付与済み
        assert pm['steps'][pm['current_step_index']]['key'] == 'dinner'

    def test_before_homework_goes_on_without_the_new_step(self, isolated_db):
        self._seed_row('son', self.OLD_SON, ['done', 'done', 'current'] + ['locked'] * 7, 2)
        assert routine_service.complete_step('son', 'pm', 'homework', now=_at(16, 0))['in_free_time'] is True

    def test_removed_step_does_not_block_sleep(self, isolated_db):
        """残りが「明日の準備」だけだったら、そのまま就寝へ進める。"""
        self._seed_row('daughter', self.OLD_DAUGHTER, ['done'] * 8 + ['current', 'locked'], 4, bonus=150)
        assert routine_service.complete_step('daughter', 'pm', 'sleep', now=_at(20, 0))['is_complete'] is True

    def test_finished_day_stays_finished(self, isolated_db):
        self._seed_row('daughter', self.OLD_DAUGHTER, ['done'] * 10, 10, bonus=150)
        assert routine_service.get_today_state('daughter', now=_at(21, 0))['flows']['pm']['is_complete'] is True


