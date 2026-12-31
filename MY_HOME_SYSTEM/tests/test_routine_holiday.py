# MY_HOME_SYSTEM/tests/test_routine_holiday.py
"""祝日のすごろく(ルーティン)が土日と同じ「休日」として動くことのテスト。

祝日という概念が無かった頃は `weekday() >= 5` だけで休日を判定していたため、
祝日は完全に平日扱いで「朝の締切が7:50のまま」「休日にだけ出るステップが出ない」
「パパのお仕事ステップが祝日にも出る」といった状態だった。
判定は `core.jp_holidays.is_offday`(土日 + 国民の祝日 + config.EXTRA_HOLIDAY_DATES)
に集約されており、ここではその結果がすごろくの各分岐に効いていることを固定する。

基準日は 2026-09 のシルバーウィーク(19土・20日・21月=敬老の日・22火=国民の休日・
23水=秋分の日)と、祝日でない平日 2026-09-28(月)。
"""
import datetime

import config
import pytest
from core.database import get_db_cursor
from services.quest.quest_service import matches_day_of_week
from services.routine_service import routine_service

JST = datetime.timezone(datetime.timedelta(hours=9), 'JST')

FRIDAY = datetime.date(2026, 9, 18)           # 平日(連休の直前)
SATURDAY = datetime.date(2026, 9, 19)
SUNDAY = datetime.date(2026, 9, 20)
HOLIDAY_MONDAY = datetime.date(2026, 9, 21)   # 敬老の日
CITIZENS_TUESDAY = datetime.date(2026, 9, 22)  # 国民の休日
PLAIN_MONDAY = datetime.date(2026, 9, 28)     # 祝日でない月曜


def _at(day: datetime.date, hour: int, minute: int) -> datetime.datetime:
    return datetime.datetime(day.year, day.month, day.day, hour, minute, tzinfo=JST)


def _seed_user(user_id='daughter', gold=0, exp=0, level=1, role='role_child'):
    with get_db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO quest_users (user_id, name, job_class, level, exp, gold, role) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, 'テスト子', 'Novice', level, exp, gold, role),
        )


def _statuses(state, flow_key):
    return {s['key']: s['status'] for s in state['flows'][flow_key]['steps']}


class TestHolidayMorningDeadline:
    """朝(am)の締切は平日7:50・休日12:00。祝日は12:00側になる。"""

    def test_checkpoint_time_is_1200_on_a_holiday(self, isolated_db):
        _seed_user()
        state = routine_service.get_today_state('daughter', now=_at(HOLIDAY_MONDAY, 6, 0))
        assert state['flows']['am']['checkpoint_time'] == '12:00'

    def test_checkpoint_time_is_750_on_a_plain_monday(self, isolated_db):
        _seed_user()
        state = routine_service.get_today_state('daughter', now=_at(PLAIN_MONDAY, 6, 0))
        assert state['flows']['am']['checkpoint_time'] == '07:50'

    def test_not_forced_past_at_800_on_a_holiday(self, isolated_db):
        """平日なら7:50超えで強制通過する8:00でも、祝日は自由時間のまま。"""
        _seed_user(gold=0, exp=0)
        for key in ('meal', 'clothes', 'wash', 'teeth', 'toilet', 'print'):
            routine_service.complete_step('daughter', 'am', key, now=_at(HOLIDAY_MONDAY, 6, 0))
        state = routine_service.process_deadlines(now=_at(HOLIDAY_MONDAY, 8, 0))
        assert state['transitions'] == 0

        after = routine_service.get_today_state('daughter', now=_at(HOLIDAY_MONDAY, 8, 0))
        assert after['flows']['am']['in_free_time'] is True

    def test_forced_past_at_1201_on_a_holiday(self, isolated_db):
        _seed_user(gold=0, exp=0)
        for key in ('meal', 'clothes', 'wash', 'teeth', 'toilet', 'print'):
            routine_service.complete_step('daughter', 'am', key, now=_at(HOLIDAY_MONDAY, 6, 0))
        routine_service.process_deadlines(now=_at(HOLIDAY_MONDAY, 12, 1))
        state = routine_service.get_today_state('daughter', now=_at(HOLIDAY_MONDAY, 12, 1))
        assert state['flows']['am']['in_free_time'] is False
        assert state['flows']['am']['bonus_gold'] == 150

    def test_morning_print_is_only_on_offdays(self, isolated_db):
        """「朝のプリント1枚」は休日の朝だけ未完了で出て、平日はスキップ(done)扱い。"""
        _seed_user()
        holiday = routine_service.get_today_state('daughter', now=_at(HOLIDAY_MONDAY, 6, 0))
        plain = routine_service.get_today_state('daughter', now=_at(PLAIN_MONDAY, 6, 0))
        h = {s['key']: s for s in holiday['flows']['am']['steps']}
        p = {s['key']: s for s in plain['flows']['am']['steps']}
        assert h['print']['status'] == 'current' and h['print']['is_checklist'] is True
        assert p['print']['status'] == 'done'
        # 平日は画面に出さない(hidden)。休日は出す。他の項目は平日でも隠さない
        assert p['print']['hidden'] is True
        assert h['print']['hidden'] is False
        assert p['meal']['hidden'] is False

    def test_morning_print_label_differs_only_for_son(self, isolated_db):
        """智矢だけ休日の朝のプリントが「朝のプリント1枚で100点をとる」。涼花は従来の表示名のまま。"""
        _seed_user('son')
        _seed_user('daughter')
        son = routine_service.get_today_state('son', now=_at(HOLIDAY_MONDAY, 6, 0))
        daughter = routine_service.get_today_state('daughter', now=_at(HOLIDAY_MONDAY, 6, 0))
        s = {st['key']: st for st in son['flows']['am']['steps']}
        d = {st['key']: st for st in daughter['flows']['am']['steps']}
        assert s['print']['label'] == 'あさの プリント 1まいで 100てんを とる'
        assert s['print']['status'] == 'current' and s['print']['hidden'] is False
        assert d['print']['label'] == '朝のプリント1枚'

    def test_citizens_holiday_is_treated_the_same(self, isolated_db):
        """国民の休日(2026-09-22)も休日として扱う。"""
        _seed_user()
        state = routine_service.get_today_state('daughter', now=_at(CITIZENS_TUESDAY, 6, 0))
        assert state['flows']['am']['checkpoint_time'] == '12:00'


class TestHolidayEveningFlow:
    def test_pm_starts_in_free_time_on_a_holiday(self, isolated_db):
        """休日は手洗い・おやつ休憩(weekend_skip)を飛ばし、宿題も金曜に完了済みなら14:00から自由時間に入る。"""
        _seed_user()
        for key in ('handwash', 'snack', 'homework'):
            routine_service.complete_step('daughter', 'pm', key, now=_at(FRIDAY, 14, 0))
        state = routine_service.get_today_state('daughter', now=_at(HOLIDAY_MONDAY, 14, 0))
        statuses = _statuses(state, 'pm')
        assert statuses['handwash'] == 'done'
        assert statuses['snack'] == 'done'
        assert statuses['homework'] == 'done'
        assert statuses['free'] == 'current'
        assert state['flows']['pm']['current_step_index'] == 3
        assert state['flows']['pm']['in_free_time'] is True

    def test_pm_checkpoint_time_is_1800_on_a_holiday(self, isolated_db):
        _seed_user()
        state = routine_service.get_today_state('daughter', now=_at(HOLIDAY_MONDAY, 14, 0))
        assert state['flows']['pm']['checkpoint_time'] == '18:00'

    def test_pm_starts_from_handwash_on_a_plain_monday(self, isolated_db):
        _seed_user()
        state = routine_service.get_today_state('daughter', now=_at(PLAIN_MONDAY, 14, 0))
        statuses = _statuses(state, 'pm')
        assert statuses['handwash'] == 'current'


class TestHolidayHomeworkSkip:
    """宿題は連休直前の登校日〜連休中に完了していれば休日はスキップ(`weekend_carryover`)、
    未完了なら休日も繰り越して出ること。連休が明けた平日には再び通常どおり必要になる。"""

    def test_homework_done_friday_skips_the_whole_three_day_weekend(self, isolated_db):
        _seed_user()
        for key in ('handwash', 'snack', 'homework'):
            routine_service.complete_step('daughter', 'pm', key, now=_at(FRIDAY, 14, 0))

        for day in (SATURDAY, SUNDAY, HOLIDAY_MONDAY):
            state = routine_service.get_today_state('daughter', now=_at(day, 14, 0))
            assert _statuses(state, 'pm')['homework'] == 'done', day

    def test_homework_is_required_again_on_the_next_school_day(self, isolated_db):
        """連休明けの平日(2026-09-24 木)は繰越の対象外で、宿題が必要になる。"""
        _seed_user()
        for key in ('handwash', 'snack', 'homework'):
            routine_service.complete_step('daughter', 'pm', key, now=_at(FRIDAY, 14, 0))

        next_school_day = datetime.date(2026, 9, 24)
        state = routine_service.get_today_state('daughter', now=_at(next_school_day, 14, 0))
        assert _statuses(state, 'pm')['homework'] == 'locked'

    def test_homework_is_carried_over_on_holidays_if_not_done_on_friday(self, isolated_db):
        """金曜に未完了なら、連休中も完了するまで宿題が出る。"""
        _seed_user()
        routine_service.complete_step('daughter', 'pm', 'handwash', now=_at(FRIDAY, 14, 0))
        routine_service.complete_step('daughter', 'pm', 'snack', now=_at(FRIDAY, 14, 5))

        for day in (SATURDAY, SUNDAY, HOLIDAY_MONDAY):
            state = routine_service.get_today_state('daughter', now=_at(day, 14, 0))
            assert _statuses(state, 'pm')['homework'] == 'current', day

        routine_service.complete_step('daughter', 'pm', 'homework', now=_at(SUNDAY, 14, 0))
        state = routine_service.get_today_state('daughter', now=_at(HOLIDAY_MONDAY, 14, 0))
        assert _statuses(state, 'pm')['homework'] == 'done'


class TestSchoolBreakHomework:
    """学校の長期休み(config.SCHOOL_BREAK_PERIODS)の間は、宿題を毎日出す。"""

    BREAK = (datetime.date(2026, 12, 30), datetime.date(2027, 1, 7))

    @pytest.mark.parametrize('user_id', ['son', 'daughter'])
    def test_homework_comes_back_every_day_of_the_break(self, isolated_db, monkeypatch, user_id):
        monkeypatch.setattr(config, 'SCHOOL_BREAK_PERIODS', (self.BREAK,))
        _seed_user(user_id)
        day, last = self.BREAK
        while day <= last:  # 土日・元日も含む
            state = routine_service.get_today_state(user_id, now=_at(day, 14, 0))
            assert _statuses(state, 'pm')['homework'] == 'current', day
            routine_service.complete_step(user_id, 'pm', 'homework', now=_at(day, 14, 0))
            day += datetime.timedelta(days=1)

    def test_weekend_after_the_break_carries_over_again(self, isolated_db, monkeypatch):
        """休み明けの金曜(1/8)に終えていれば、土日は今までどおり不要。"""
        monkeypatch.setattr(config, 'SCHOOL_BREAK_PERIODS', (self.BREAK,))
        _seed_user()
        friday = datetime.date(2027, 1, 8)
        for key in ('handwash', 'snack', 'homework'):
            routine_service.complete_step('daughter', 'pm', key, now=_at(friday, 14, 0))
        state = routine_service.get_today_state('daughter', now=_at(datetime.date(2027, 1, 9), 14, 0))
        assert _statuses(state, 'pm')['homework'] == 'done'


class TestTomorrowPrepBeforeSchoolDay:
    """「明日の準備」は、休み中に終えていても、翌日が登校日の日には必ず出す。"""

    @pytest.mark.parametrize('done_on, still_done, last_day', [
        # 普通の週末: 金曜に終えたら土曜は不要、日曜に出る
        (datetime.date(2026, 10, 2), datetime.date(2026, 10, 3), datetime.date(2026, 10, 4)),
        # 冬休み: 12/30に終えたら1/6までは不要、1/7(始業前日)に出る
        (datetime.date(2026, 12, 30), datetime.date(2027, 1, 6), datetime.date(2027, 1, 7)),
    ])
    def test_prep_comes_back_on_the_eve_of_school(self, isolated_db, monkeypatch, done_on, still_done, last_day):
        monkeypatch.setattr(
            config, 'SCHOOL_BREAK_PERIODS', ((datetime.date(2026, 12, 30), datetime.date(2027, 1, 7)),)
        )
        _seed_user('child')
        routine_service.process_deadlines(_at(done_on, 18, 30))
        routine_service.complete_step('child', 'pm', 'tomorrow_prep', now=_at(done_on, 18, 30))

        day = done_on + datetime.timedelta(days=1)
        while day <= last_day:
            routine_service.process_deadlines(_at(day, 18, 30))
            state = routine_service.get_today_state('child', now=_at(day, 18, 30))
            assert _statuses(state, 'pm')['tomorrow_prep'] == ('done' if day <= still_done else 'current'), day
            day += datetime.timedelta(days=1)


class TestDadHolidayFlow:
    """パパのpmは平日「お仕事」のみ、休日はキッチン/リビングリセット。"""

    def test_work_step_is_skipped_on_a_holiday(self, isolated_db):
        _seed_user(user_id='dad', role='role_adult')
        state = routine_service.get_today_state('dad', now=_at(HOLIDAY_MONDAY, 14, 0))
        statuses = _statuses(state, 'pm')
        assert statuses['work'] == 'done'         # weekend_skip
        assert statuses['kitchen_reset'] == 'current'
        assert statuses['living_reset'] == 'locked'

    def test_reset_steps_are_skipped_on_a_plain_monday(self, isolated_db):
        _seed_user(user_id='dad', role='role_adult')
        state = routine_service.get_today_state('dad', now=_at(PLAIN_MONDAY, 14, 0))
        statuses = _statuses(state, 'pm')
        assert statuses['work'] == 'current'
        assert statuses['kitchen_reset'] == 'done'  # weekday_skip
        assert statuses['living_reset'] == 'done'

    def test_work_step_cannot_be_completed_on_a_holiday(self, isolated_db):
        """休日はスキップ済みのため、お仕事ステップの完了報告は弾かれる。"""
        from fastapi import HTTPException
        _seed_user(user_id='dad', role='role_adult')
        with pytest.raises(HTTPException) as exc_info:
            routine_service.complete_step('dad', 'pm', 'work', now=_at(HOLIDAY_MONDAY, 14, 0))
        assert exc_info.value.status_code == 409


class TestDadWorksDuringSchoolBreak:
    """学校の長期休みの間も、パパだけは平日扱い(土日・祝日は休み)。"""

    BREAK_MONDAY = datetime.date(2027, 1, 4)
    NEW_YEAR = datetime.date(2027, 1, 1)
    BREAK_SATURDAY = datetime.date(2027, 1, 2)

    @pytest.fixture(autouse=True)
    def _break(self, monkeypatch):
        days = frozenset(datetime.date(2026, 12, 30) + datetime.timedelta(days=i) for i in range(9))
        monkeypatch.setattr(config, 'SCHOOL_BREAK_PERIODS', ((min(days), max(days)),))
        monkeypatch.setattr(config, 'EXTRA_HOLIDAY_DATES', days)

    def test_dad_gets_the_weekday_flow_and_the_reward(self, isolated_db):
        _seed_user(user_id='dad', role='role_adult')
        am = routine_service.get_today_state('dad', now=_at(self.BREAK_MONDAY, 6, 0))
        assert am['flows']['am']['checkpoint_time'] == '07:50'
        state = routine_service.get_today_state('dad', now=_at(self.BREAK_MONDAY, 14, 0))
        assert state['flows']['pm']['checkpoint_time'] == '17:30'
        assert _statuses(state, 'pm')['work'] == 'current'
        assert _statuses(state, 'pm')['kitchen_reset'] == 'done'
        done = routine_service.complete_step('dad', 'pm', 'work', now=_at(self.BREAK_MONDAY, 14, 1))
        assert done['granted_gold'] == 100

    @pytest.mark.parametrize('day', [NEW_YEAR, BREAK_SATURDAY])
    def test_dad_is_off_on_holidays_and_weekends(self, isolated_db, day):
        _seed_user(user_id='dad', role='role_adult')
        state = routine_service.get_today_state('dad', now=_at(day, 14, 0))
        assert state['flows']['pm']['checkpoint_time'] == '18:00'
        assert _statuses(state, 'pm')['kitchen_reset'] == 'current'

    @pytest.mark.parametrize('user_id, role', [('mom', 'role_adult'), ('son', 'role_child')])
    def test_the_rest_of_the_family_stays_off(self, isolated_db, user_id, role):
        _seed_user(user_id=user_id, role=role)
        state = routine_service.get_today_state(user_id, now=_at(self.BREAK_MONDAY, 14, 0))
        assert state['flows']['pm']['checkpoint_time'] == '18:00'
        assert _statuses(state, 'pm')['handwash'] == 'done'

    def test_deadline_job_uses_each_persons_own_time(self, isolated_db):
        """17:31の締切処理は、パパだけ寝る準備へ進める(ママは18時まで)。"""
        _seed_user(user_id='dad', role='role_adult')
        _seed_user(user_id='mom', role='role_adult')
        now = _at(self.BREAK_MONDAY, 17, 31)
        routine_service.process_deadlines(now)
        assert _statuses(routine_service.get_today_state('dad', now=now), 'pm')['work'] == 'remind'
        assert _statuses(routine_service.get_today_state('mom', now=now), 'pm')['snack'] == 'current'

    def test_quests_follow_the_target_persons_own_offday(self):
        weekday, weekend = [0, 1, 2, 3, 4], [5, 6]
        assert matches_day_of_week(self.BREAK_MONDAY, weekday, 'dad') is True
        assert matches_day_of_week(self.BREAK_MONDAY, weekend, 'dad') is False
        for target in ('son', 'mom', 'all', None):
            assert matches_day_of_week(self.BREAK_MONDAY, weekday, target) is False
            assert matches_day_of_week(self.BREAK_MONDAY, weekend, target) is True


class TestExtraHolidayDatesAffectRoutine:
    """config.EXTRA_HOLIDAY_DATES(年末年始・お盆など)もすごろくに効く。"""

    TARGET = datetime.date(2026, 12, 29)  # 火曜。祝日ではない

    def test_is_a_plain_weekday_without_the_setting(self, isolated_db):
        _seed_user()
        state = routine_service.get_today_state('daughter', now=_at(self.TARGET, 6, 0))
        assert state['flows']['am']['checkpoint_time'] == '07:50'
        pm = routine_service.get_today_state('daughter', now=_at(self.TARGET, 14, 0))
        assert _statuses(pm, 'pm')['handwash'] == 'current'

    def test_configured_family_offday_uses_the_weekend_rules(self, isolated_db, monkeypatch):
        _seed_user()
        monkeypatch.setattr(config, "EXTRA_HOLIDAY_DATES", frozenset({self.TARGET}))
        state = routine_service.get_today_state('daughter', now=_at(self.TARGET, 6, 0))
        assert state['flows']['am']['checkpoint_time'] == '12:00'
        pm = routine_service.get_today_state('daughter', now=_at(self.TARGET, 14, 0))
        assert _statuses(pm, 'pm')['handwash'] == 'done'
