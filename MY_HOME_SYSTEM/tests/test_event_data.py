"""季節イベント(event_data.py)と、毎年くり返す 'MM-DD' 期間の判定のテスト。

アイデア「自動運営されるファミクエ」の最初の版。ここで固定するのは次の3つ:

1. 年間カレンダーが決まり(報酬の上限・1つの月に収まる期間・IDの重なり無し)を守ること
   — 「報酬が膨らむ」ことへの備えはこのテストが支えている
2. 'MM-DD' の期間が毎年その期間だけクエストを出し、完了も1イベント1回になること
3. 決まりを破るイベントは外れるだけで、ほかのクエストの同期は止めないこと
"""
import datetime
import os
import sys

import pytest
from freezegun import freeze_time

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import event_data
import quest_data
from models.quest import MasterQuest
from services.quest_service import QuestService
from services.quest.locks import JST


def _at(y, m, d, hh=10, mm=0):
    return datetime.datetime(y, m, d, hh, mm, tzinfo=JST)


def _row(start, end, **overrides):
    base = {
        "quest_id": 8011, "quest_type": "limited", "start_date": start, "end_date": end,
        "occurrence_chance": 1.0, "start_time": None, "end_time": None, "day_of_week": None,
        "target_user": "son", "icon_key": "🎍", "reset_period": "monthly",
    }
    base.update(overrides)
    return base


class TestSeasonalCalendar:
    def test_every_event_follows_the_rules(self):
        for event in event_data.SEASONAL_EVENTS:
            assert event_data.validate_event(event) == [], event.get('name')

    def test_no_event_is_dropped(self):
        quests = event_data.build_event_quests()
        slots = sum(
            1 for e in event_data.SEASONAL_EVENTS for s in ('son', 'daughter', 'siblings') if s in e
        )
        assert len(quests) == slots

    def test_one_event_every_month(self):
        months = sorted(int(e['start'][:2]) for e in event_data.SEASONAL_EVENTS)
        assert months == list(range(1, 13))

    def test_event_numbers_are_unique(self):
        numbers = [e['no'] for e in event_data.SEASONAL_EVENTS]
        assert len(numbers) == len(set(numbers))

    def test_quests_are_valid_master_quests(self):
        for q in event_data.build_event_quests():
            MasterQuest(**q)
            assert q['type'] == 'limited'
            assert q['reset_period'] == 'monthly'

    def test_ids_do_not_collide_with_other_quests(self):
        ids = [q['id'] for q in quest_data.QUESTS]
        assert len(ids) == len(set(ids))
        event_ids = {q['id'] for q in event_data.build_event_quests()}
        assert event_ids <= set(ids)
        assert all(8000 < i < 9000 for i in event_ids)

    def test_gold_per_child_stays_within_budget(self):
        """1人が1回のイベントで得られるゴールド(ふたりいっしょの分を含む)が上限以内。"""
        for event in event_data.SEASONAL_EVENTS:
            for child in ('son', 'daughter'):
                total = sum(
                    event[slot]['gold'] for slot in ('son', 'daughter', 'siblings')
                    if slot in event and child in event_data._BUDGET_SHARES[slot]
                )
                assert total <= event_data.EVENT_GOLD_BUDGET_PER_CHILD

    def test_yearly_gold_is_small_next_to_a_youtube_ticket_a_month(self):
        """1年分の上限が、YouTube 60分券(300G)を毎月1枚より少ないこと。"""
        youtube_60 = next(r for r in quest_data.REWARDS if r['id'] == 12)['cost_gold']
        assert event_data.EVENT_GOLD_BUDGET_PER_CHILD < youtube_60


class TestValidateEvent:
    def _event(self, **overrides):
        event = {
            'no': 50, 'name': 'てすと', 'icon': '⭐', 'start': '06-01', 'end': '06-10',
            'son': {'title': 'a', 'desc': '', 'icon': '⭐', 'exp': 10, 'gold': 100},
        }
        event.update(overrides)
        return event

    def test_rejects_gold_over_quest_max(self):
        event = self._event(son={'title': 'a', 'desc': '', 'icon': '⭐', 'exp': 10, 'gold': 999})
        assert event_data.validate_event(event)

    def test_counts_siblings_reward_for_both_children(self):
        quest = {'title': 'a', 'desc': '', 'icon': '⭐', 'exp': 10, 'gold': 150}
        event = self._event(son=quest, siblings=quest)  # 智矢は 150 + 150 = 300G
        assert any('上限' in p for p in event_data.validate_event(event))

    @pytest.mark.parametrize("start,end", [
        ("06-25", "07-05"),   # 月をまたぐと、reset_period='monthly' で2回クリアできてしまう
        ("06-10", "06-01"),
        ("02-29", "02-29"),   # 毎年は来ない
        ("6-1", "6-10"),
        ("2027-06-01", "2027-06-10"),
    ])
    def test_rejects_bad_periods(self, start, end):
        assert event_data.validate_event(self._event(start=start, end=end))

    def test_broken_event_is_dropped_and_others_kept(self, caplog):
        good = self._event(no=51)
        bad = self._event(no=52, start='06-25', end='07-05')
        duplicate = self._event(no=51)
        quests = event_data.build_event_quests([good, bad, duplicate])
        assert [q['id'] for q in quests] == [8000 + 51 * 10 + 1]
        assert '外しました' in caplog.text


class TestYearlyPeriodIsActive:
    @pytest.mark.parametrize("now,expected", [
        (_at(2027, 1, 1), False),
        (_at(2027, 1, 2, 0, 0), True),      # 初日を含む
        (_at(2028, 1, 15, 23, 59), True),   # 最終日を含む。翌年もくり返す
        (_at(2030, 1, 16, 0, 0), False),
    ])
    def test_same_month_period(self, now, expected):
        assert QuestService()._is_quest_currently_active(_row('01-02', '01-15'), now) is expected

    @pytest.mark.parametrize("now,expected", [
        (_at(2027, 12, 24), False),
        (_at(2027, 12, 31), True),
        (_at(2028, 1, 7), True),
        (_at(2028, 1, 8), False),
    ])
    def test_period_across_new_year(self, now, expected):
        assert QuestService()._is_quest_currently_active(_row('12-25', '01-07'), now) is expected

    def test_half_yearly_range_is_not_shown(self):
        assert QuestService()._is_quest_currently_active(_row('01-02', None), _at(2027, 1, 5)) is False

    def test_full_dates_still_work_once(self):
        row = _row('2027-01-02', '2027-01-15')
        assert QuestService()._is_quest_currently_active(row, _at(2027, 1, 5)) is True
        assert QuestService()._is_quest_currently_active(row, _at(2028, 1, 5)) is False


class TestOncePerEvent:
    def test_monthly_reset_means_once_per_event(self):
        """イベント中に1回クリアしたら、同じイベントの間は完了済み。翌年はまたできる。"""
        service = QuestService()
        with freeze_time("2027-01-10 10:00:00+09:00"):
            assert service.is_within_reset_period("2027-01-03T09:00:00+09:00", "monthly") is True
        with freeze_time("2028-01-10 10:00:00+09:00"):
            assert service.is_within_reset_period("2027-01-03T09:00:00+09:00", "monthly") is False


class TestEventQuestsOnFreshDb:
    """実の quest_data を同期し、イベント中だけ出て、1イベント1回だけ完了できること。"""

    SON_EVENT_QUEST_ID = 8011  # おしょうがつ: 書き初めをする

    def test_synced_and_shown_only_during_the_event(self, isolated_db):
        from core.database import get_db_cursor
        from services.quest_service import GameSystem

        GameSystem().sync_master_data()
        with get_db_cursor() as cur:
            rows = cur.execute(
                "SELECT * FROM quest_master WHERE quest_id BETWEEN 8000 AND 8999"
            ).fetchall()
        assert len(rows) == len(event_data.build_event_quests())

        service = QuestService()
        row = next(r for r in rows if r["quest_id"] == self.SON_EVENT_QUEST_ID)
        assert service._is_quest_currently_active(row, _at(2027, 1, 5)) is True
        assert service._is_quest_currently_active(row, _at(2027, 2, 5)) is False
        shown_in_january = [
            r["quest_id"] for r in rows if service._is_quest_currently_active(r, _at(2027, 1, 5))
        ]
        assert sorted(shown_in_january) == [8011, 8012, 8013]

    def test_completed_once_per_event(self, isolated_db):
        from fastapi import HTTPException

        from services.quest_service import ApprovalService, GameSystem

        GameSystem().sync_master_data()
        service = QuestService()
        with freeze_time("2027-01-05 10:00:00+09:00"):
            first = service.process_complete_quest("son", self.SON_EVENT_QUEST_ID)
            assert first["status"] == "pending"
        with freeze_time("2027-01-05 10:05:00+09:00"):
            from core.database import get_db_cursor
            with get_db_cursor() as cur:
                hist = cur.execute(
                    "SELECT id FROM quest_history WHERE user_id='son' AND quest_id=?",
                    (self.SON_EVENT_QUEST_ID,),
                ).fetchone()
            assert ApprovalService().process_approve_quest("dad", hist["id"])["status"] == "success"
        with freeze_time("2027-01-12 10:00:00+09:00"):
            with pytest.raises(HTTPException):
                service.process_complete_quest("son", self.SON_EVENT_QUEST_ID)
        with freeze_time("2027-02-05 10:00:00+09:00"):
            with pytest.raises(HTTPException):
                service.process_complete_quest("son", self.SON_EVENT_QUEST_ID)
