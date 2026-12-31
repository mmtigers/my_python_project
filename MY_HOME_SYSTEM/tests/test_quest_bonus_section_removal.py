# MY_HOME_SYSTEM/tests/test_quest_bonus_section_removal.py
"""
「ボーナスクエスト」廃止(2026-12-31、要件確認済み)の回帰テスト。

折りたたみ欄にあった20件のうち16件を消し、4件だけをふつうのクエストとして残した。
"""
import os
import sys

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import config
from core.database import get_db_cursor
from services.quest_service import approval_service, game_system

_REMOVED_IDS = {7, 11, 15, 18, 44, 46, 48, 56, 60, 306, 503, 504, 505, 506, 507, 901}
# 旧id=305「ママ・パパのおてつだい」(2026-09-23廃止)も戻さない。
_REMOVED_EARLIER_IDS = {305}
_KEPT = {31: ('son', 80, 80), 1009: ('son', 100, 150), 302: ('daughter', 30, 50), 307: ('daughter', 30, 30)}


def test_sync_removes_the_bonus_quests_and_keeps_the_four(isolated_db):
    """同期すると、DBに残っていた廃止クエストも消え、残した4件は報酬が変わらない。"""
    with get_db_cursor(commit=True) as cur:
        for quest_id in _REMOVED_IDS:
            cur.execute("INSERT INTO quest_master (quest_id, title, required) VALUES (?, '旧クエスト', 0)", (quest_id,))

    game_system.sync_master_data()

    with get_db_cursor() as cur:
        rows = {
            row['quest_id']: (row['target_user'], row['gold_gain'], row['exp_gain'])
            for row in cur.execute("SELECT quest_id, target_user, gold_gain, exp_gain FROM quest_master")
        }
    assert not (_REMOVED_IDS | _REMOVED_EARLIER_IDS) & set(rows)
    assert {quest_id: rows[quest_id] for quest_id in _KEPT} == _KEPT


def test_youtube_extension_quests_still_exist(isolated_db):
    """「プリントを1枚やると延びる」の対象が消えると、案内だけが残って延長できなくなる。"""
    game_system.sync_master_data()

    with get_db_cursor() as cur:
        types = {row['quest_id']: row['quest_type'] for row in cur.execute("SELECT quest_id, quest_type FROM quest_master")}
    assert config.YOUTUBE_EXTENSION_QUEST_IDS
    for quest_id in config.YOUTUBE_EXTENSION_QUEST_IDS:
        assert types.get(quest_id) == 'infinite'


def test_pending_history_of_a_removed_quest_can_still_be_approved(isolated_db):
    """廃止の前に申請したものは、廃止の後でも承認でき、報酬が入る。"""
    game_system.sync_master_data()
    with get_db_cursor(commit=True) as cur:
        history_id = cur.execute(
            "INSERT INTO quest_history (user_id, quest_id, quest_title, exp_earned, gold_earned, completed_at, status) "
            "VALUES ('son', 60, 'お風呂掃除', 50, 40, '2026-12-31T10:00:00+09:00', 'pending')"
        ).lastrowid
        before = cur.execute("SELECT gold FROM quest_users WHERE user_id = 'son'").fetchone()['gold']

    approval_service.process_approve_quest('dad', history_id)

    with get_db_cursor() as cur:
        after = cur.execute("SELECT gold FROM quest_users WHERE user_id = 'son'").fetchone()['gold']
        status = cur.execute("SELECT status FROM quest_history WHERE id = ?", (history_id,)).fetchone()['status']
    assert (after - before, status) == (40, 'approved')
