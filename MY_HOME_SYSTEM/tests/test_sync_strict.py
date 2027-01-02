# MY_HOME_SYSTEM/tests/test_sync_strict.py
"""
sync_strict.py のテスト。

M-9-6: このスクリプトは quest_data.py(マスタ)に無い行を quest_master/reward_master
から**無確認でDELETE**しており、QUESTS/REWARDSが空リストになった場合は全件削除される。
quest_data.py のID変更ミス一発で本番マスタが消えるリスクがあるため、実行前に
(1) 空マスタでの全件削除を拒否する安全ガード、(2) 対話的な確認プロンプト、
(3) 何も変更しないdry-runモード、を追加した。

Issue #664: 同期の実体は `GameSystem.sync_master_data(strict=True)` へ統合され、
sync_strict.py は引数解析と上記の安全ガードだけを持つ薄いCLIになった。それに伴い
マスタの差し替え先も `sync_strict.QUESTS/REWARDS` というモジュールグローバルから
互換シム(`services.quest_service.quest_data`)へ移っている(`_patch_master`)。
**各テストのアサーションは統合前から一切変えていない** — strict 経路の結果が
旧実装と同じであることを、この既存テスト群がそのまま固定している。
"""
import os
import pathlib
import sys

import pytest

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from core.utils import get_now_iso
from core.database import get_db_cursor
import sync_strict


def _patch_master(monkeypatch, quests=None, rewards=None, users=None):
    """互換シム経由で参照される quest_data を差し替える(Issue #664)。

    `GameSystem.sync_master_data` は `importlib.reload` してから読むため、実モジュール
    ではないフェイクを渡せるよう reload も恒等関数に差し替える(他のquest系テストと同じ手順)。
    """
    from services import quest_service as qs

    fake_quest_data = type("FakeQuestData", (), {
        "USERS": list(users or []),
        "QUESTS": list(quests or []),
        "REWARDS": list(rewards or []),
    })
    monkeypatch.setattr(qs, "quest_data", fake_quest_data)
    monkeypatch.setattr("services.quest.game_system.importlib.reload", lambda module: module)
    return fake_quest_data


def _seed_quest_master_row(quest_id: int = 9999, title: str = "Stale Quest"):
    with get_db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO quest_master (quest_id, title, quest_type, exp_gain, gold_gain) VALUES (?, ?, ?, ?, ?)",
            (quest_id, title, "daily", 10, 5),
        )


def _seed_reward_master_row(reward_id: int = 8888, title: str = "Stale Reward"):
    with get_db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO reward_master (reward_id, title, cost_gold) VALUES (?, ?, ?)",
            (reward_id, title, 100),
        )


def _seed_user_inventory_row(reward_id: int, user_id: str = "dad", status: str = "owned"):
    with get_db_cursor(commit=True) as cur:
        # Issue #747 ステップ3: user_inventory.user_id に quest_users への外部キーが
        # 付いたため、所有者を先に作る(本番では必ず存在するユーザー)。
        cur.execute(
            "INSERT OR IGNORE INTO quest_users (user_id, name, level, exp, gold) VALUES (?, ?, 1, 0, 0)",
            (user_id, user_id),
        )
        cur.execute(
            "INSERT INTO user_inventory (user_id, reward_id, status, purchased_at) VALUES (?, ?, ?, ?)",
            (user_id, reward_id, status, get_now_iso()),
        )


class TestConfirmOrAbortSafetyGuard:
    """対話的な確認プロンプト・空マスタガードの単体テスト(DBアクセスなし)。"""

    def test_raises_when_quest_master_is_empty_without_flag(self):
        with pytest.raises(sync_strict.SyncAborted):
            sync_strict.confirm_or_abort(
                master_quest_ids=[], master_reward_ids=[1, 2],
                allow_empty_master=False, assume_yes=True,
            )

    def test_raises_when_reward_master_is_empty_without_flag(self):
        with pytest.raises(sync_strict.SyncAborted):
            sync_strict.confirm_or_abort(
                master_quest_ids=[1, 2], master_reward_ids=[],
                allow_empty_master=False, assume_yes=True,
            )

    def test_allows_empty_master_when_flag_is_set(self):
        # 例外を送出しないこと。
        sync_strict.confirm_or_abort(
            master_quest_ids=[], master_reward_ids=[],
            allow_empty_master=True, assume_yes=True,
        )

    def test_skips_prompt_when_assume_yes(self):
        calls = []

        def input_should_not_be_called(prompt):
            calls.append(prompt)
            return "y"

        sync_strict.confirm_or_abort(
            master_quest_ids=[1], master_reward_ids=[1],
            allow_empty_master=False, assume_yes=True,
            input_func=input_should_not_be_called,
        )
        assert calls == []

    def test_aborts_when_user_declines_prompt(self):
        with pytest.raises(sync_strict.SyncAborted):
            sync_strict.confirm_or_abort(
                master_quest_ids=[1], master_reward_ids=[1],
                allow_empty_master=False, assume_yes=False,
                input_func=lambda prompt: "n",
            )

    def test_proceeds_when_user_confirms_prompt(self):
        # 例外を送出しないこと。
        sync_strict.confirm_or_abort(
            master_quest_ids=[1], master_reward_ids=[1],
            allow_empty_master=False, assume_yes=False,
            input_func=lambda prompt: "y",
        )


class TestRunSyncDryRun:
    """dry-runモードではDBが一切変更されないことの回帰テスト。"""

    def test_dry_run_does_not_delete_or_upsert_anything(self, isolated_db, monkeypatch):
        _seed_quest_master_row()
        _seed_reward_master_row()
        _patch_master(monkeypatch)

        # dry-runは確認プロンプトなしで実行できる(何も変更しないため)。
        sync_strict.run_sync(dry_run=True, assume_yes=False)

        with get_db_cursor() as cur:
            quest_count = cur.execute("SELECT COUNT(*) as c FROM quest_master").fetchone()["c"]
            reward_count = cur.execute("SELECT COUNT(*) as c FROM reward_master").fetchone()["c"]
        assert quest_count == 1, "dry-run should not delete the stale quest row"
        assert reward_count == 1, "dry-run should not delete the stale reward row"


class TestRunSyncDestructiveDeleteIsGated:
    """マスタに無い行のDELETEが、確認/安全ガードを経由しないと実行されないことの回帰テスト。"""

    def test_empty_master_without_flag_leaves_database_untouched(self, isolated_db, monkeypatch):
        _seed_quest_master_row()
        _seed_reward_master_row()
        _patch_master(monkeypatch)

        with pytest.raises(sync_strict.SyncAborted):
            sync_strict.run_sync(dry_run=False, assume_yes=True, allow_empty_master=False)

        with get_db_cursor() as cur:
            quest_count = cur.execute("SELECT COUNT(*) as c FROM quest_master").fetchone()["c"]
            reward_count = cur.execute("SELECT COUNT(*) as c FROM reward_master").fetchone()["c"]
        assert quest_count == 1, "aborted sync must not delete anything"
        assert reward_count == 1, "aborted sync must not delete anything"

    def test_declined_confirmation_leaves_database_untouched(self, isolated_db, monkeypatch):
        _seed_quest_master_row()
        _patch_master(
            monkeypatch,
            quests=[{"id": 1, "title": "Kept Quest", "type": "daily", "target": "all", "exp": 1, "gold": 1}],
        )

        with pytest.raises(sync_strict.SyncAborted):
            sync_strict.run_sync(
                dry_run=False, assume_yes=False, allow_empty_master=True,
                input_func=lambda prompt: "n",
            )

        with get_db_cursor() as cur:
            quest_count = cur.execute("SELECT COUNT(*) as c FROM quest_master WHERE quest_id = 9999").fetchone()["c"]
        assert quest_count == 1, "declining the confirmation prompt must not delete the stale row"

    def test_confirmed_sync_deletes_stale_rows_and_upserts_master(self, isolated_db, monkeypatch):
        _seed_quest_master_row(quest_id=9999, title="Stale Quest")
        _patch_master(
            monkeypatch,
            quests=[{"id": 1, "title": "Kept Quest", "type": "daily", "target": "all", "exp": 1, "gold": 1}],
        )

        sync_strict.run_sync(dry_run=False, assume_yes=True, allow_empty_master=True)

        with get_db_cursor() as cur:
            stale = cur.execute("SELECT COUNT(*) as c FROM quest_master WHERE quest_id = 9999").fetchone()["c"]
            kept = cur.execute("SELECT title FROM quest_master WHERE quest_id = 1").fetchone()
        assert stale == 0, "confirmed sync should still delete rows not present in the master data"
        assert kept["title"] == "Kept Quest"


class TestSyncQuestsResetPeriod:
    """
    #100: sync_quests() の INSERT 列に reset_period が無く、quest_master.reset_period の
    DB列デフォルト('weekly_monday'。current_schema.sql/migrations/0002由来でALTER TABLEでは
    変更不能)がそのまま入ってしまい、is_within_reset_period() が扱えない値のため
    周期内多重完了ガードが機能しなくなる不具合(0005で一度修正済み)の回帰テスト。
    """

    def test_new_quest_gets_daily_reset_period_not_db_column_default(self, isolated_db, monkeypatch):
        _patch_master(
            monkeypatch,
            quests=[{"id": 1, "title": "New Quest", "type": "daily", "target": "all", "exp": 1, "gold": 1}],
        )

        sync_strict.run_sync(dry_run=False, assume_yes=True, allow_empty_master=True)

        with get_db_cursor() as cur:
            reset_period = cur.execute(
                "SELECT reset_period FROM quest_master WHERE quest_id = 1"
            ).fetchone()["reset_period"]
        assert reset_period == "daily"

    def test_reupserted_existing_quest_is_corrected_to_daily(self, isolated_db, monkeypatch):
        """既に不正値('weekly_monday')になっている既存行も、再UPSERT時に補正されること。"""
        with get_db_cursor(commit=True) as cur:
            cur.execute(
                "INSERT INTO quest_master (quest_id, title, quest_type, exp_gain, gold_gain, reset_period) "
                "VALUES (1, 'Old Quest', 'daily', 1, 1, 'weekly_monday')"
            )

        _patch_master(
            monkeypatch,
            quests=[{"id": 1, "title": "New Quest", "type": "daily", "target": "all", "exp": 1, "gold": 1}],
        )

        sync_strict.run_sync(dry_run=False, assume_yes=True, allow_empty_master=True)

        with get_db_cursor() as cur:
            reset_period = cur.execute(
                "SELECT reset_period FROM quest_master WHERE quest_id = 1"
            ).fetchone()["reset_period"]
        assert reset_period == "daily"


class TestSyncQuestsFullColumnSync:
    """Issue #164の回帰テスト: sync_quests() のINSERT/UPDATE対象が10列のみで、
    start_time/end_time/start_date/end_date/occurrence_chance/pre_requisite_quest_id
    が欠落しており、services/quest_service.py の sync_master_data() (全16列)と
    同等の完全同期になっていなかった。時間帯限定クエストが sync_strict 経由だと
    終日扱いになってしまう不具合。"""

    def test_new_quest_time_window_and_period_columns_are_synced(self, isolated_db, monkeypatch):
        _patch_master(monkeypatch, quests=[{
            "id": 1, "title": "朝ミッション", "type": "daily", "target": "all",
            "exp": 1, "gold": 1,
            "start_time": "06:00", "end_time": "09:30",
            "start_date": "2026-01-01", "end_date": "2026-12-31",
            "chance": 0.5,
            "pre_requisite_quest_id": 42,
        }])

        sync_strict.run_sync(dry_run=False, assume_yes=True, allow_empty_master=True)

        with get_db_cursor() as cur:
            row = cur.execute(
                "SELECT start_time, end_time, start_date, end_date, occurrence_chance, "
                "pre_requisite_quest_id FROM quest_master WHERE quest_id = 1"
            ).fetchone()
        assert row["start_time"] == "06:00"
        assert row["end_time"] == "09:30"
        assert row["start_date"] == "2026-01-01"
        assert row["end_date"] == "2026-12-31"
        assert row["occurrence_chance"] == 0.5
        assert row["pre_requisite_quest_id"] == 42

    def test_existing_quest_time_window_is_updated_not_left_stale(self, isolated_db, monkeypatch):
        """既存行のstart_time/end_timeが変更された場合、再UPSERT時に反映されること
        (欠落列だったため、以前は永久にDB側の古い値のまま反映されなかった)。"""
        with get_db_cursor(commit=True) as cur:
            cur.execute(
                "INSERT INTO quest_master (quest_id, title, quest_type, exp_gain, gold_gain, "
                "start_time, end_time) VALUES (1, 'Old Quest', 'daily', 1, 1, '05:00', '06:00')"
            )

        _patch_master(monkeypatch, quests=[{
            "id": 1, "title": "New Quest", "type": "daily", "target": "all",
            "exp": 1, "gold": 1, "start_time": "06:00", "end_time": "09:30",
        }])

        sync_strict.run_sync(dry_run=False, assume_yes=True, allow_empty_master=True)

        with get_db_cursor() as cur:
            row = cur.execute(
                "SELECT start_time, end_time FROM quest_master WHERE quest_id = 1"
            ).fetchone()
        assert row["start_time"] == "06:00"
        assert row["end_time"] == "09:30"

    def test_quest_without_time_window_keys_syncs_as_null(self, isolated_db, monkeypatch):
        """start_time/end_time等のキーを持たないクエストは、NULL(終日扱い)としてそのまま
        同期されること(occurrence_chanceのみデフォルト1.0)。"""
        _patch_master(
            monkeypatch,
            quests=[{"id": 1, "title": "終日クエスト", "type": "daily", "target": "all", "exp": 1, "gold": 1}],
        )

        sync_strict.run_sync(dry_run=False, assume_yes=True, allow_empty_master=True)

        with get_db_cursor() as cur:
            row = cur.execute(
                "SELECT start_time, end_time, start_date, end_date, occurrence_chance, "
                "pre_requisite_quest_id FROM quest_master WHERE quest_id = 1"
            ).fetchone()
        assert row["start_time"] is None
        assert row["end_time"] is None
        assert row["start_date"] is None
        assert row["end_date"] is None
        assert row["occurrence_chance"] == 1.0
        assert row["pre_requisite_quest_id"] is None


class TestSyncRewardsSkipsDeleteWhenReferencedByUserInventory:
    """Issue #165の回帰テスト: sync_rewards() が無条件で
    DELETE FROM reward_master WHERE reward_id NOT IN (...) を実行しており、
    PRAGMA foreign_keys=ON下でuser_inventoryにFK参照が残る報酬(所持実績あり)を
    quest_data.REWARDSから削除した状態で実行すると、DELETE自体がIntegrityErrorで
    失敗しrun_sync全体がexit 1していた。services/quest_service.pyのsync_master_data()
    側ではM-1-2として既に対策済み(参照が残っている報酬は削除をスキップ)だった。"""

    def test_referenced_reward_delete_does_not_raise_and_sync_completes(self, isolated_db, monkeypatch):
        _seed_reward_master_row(reward_id=8888, title="Stale Reward")
        _seed_user_inventory_row(reward_id=8888)

        _patch_master(monkeypatch)

        # 修正前はここでsqlite3.IntegrityErrorが送出され、run_sync全体が失敗していた。
        sync_strict.run_sync(dry_run=False, assume_yes=True, allow_empty_master=True)

    def test_referenced_reward_row_is_kept_but_unreferenced_stale_reward_is_deleted(
        self, isolated_db, monkeypatch
    ):
        _seed_reward_master_row(reward_id=8888, title="Referenced Stale Reward")
        _seed_reward_master_row(reward_id=7777, title="Unreferenced Stale Reward")
        _seed_user_inventory_row(reward_id=8888)

        _patch_master(monkeypatch)

        sync_strict.run_sync(dry_run=False, assume_yes=True, allow_empty_master=True)

        with get_db_cursor() as cur:
            referenced = cur.execute(
                "SELECT COUNT(*) as c FROM reward_master WHERE reward_id = 8888"
            ).fetchone()["c"]
            unreferenced = cur.execute(
                "SELECT COUNT(*) as c FROM reward_master WHERE reward_id = 7777"
            ).fetchone()["c"]
        assert referenced == 1, "user_inventoryに参照が残る報酬はマスタ削除をスキップすべき"
        assert unreferenced == 0, "参照の無い報酬は通常通り削除されるべき"


class TestSyncRewardsWritesDescriptionColumn:
    """Issue #165の回帰テスト: sync_rewards() がレガシー列 desc のみを書き込み、
    アプリが実際に読む description 列(InventoryService.get_user_inventoryの
    `rm.description as desc`。services/quest_service.py:848)を更新していなかった。
    sync_strict経由で登録・更新された報酬は所持済みアイテム一覧で説明が
    空表示になってしまう不具合。"""

    def test_new_reward_description_column_is_populated(self, isolated_db, monkeypatch):
        _patch_master(
            monkeypatch,
            rewards=[{"id": 1, "title": "New Reward", "desc": "とても良い報酬です"}],
        )

        sync_strict.run_sync(dry_run=False, assume_yes=True, allow_empty_master=True)

        with get_db_cursor() as cur:
            row = cur.execute(
                "SELECT desc, description FROM reward_master WHERE reward_id = 1"
            ).fetchone()
        assert row["desc"] == "とても良い報酬です"
        assert row["description"] == "とても良い報酬です"

    def test_existing_reward_description_column_is_updated_not_left_stale(self, isolated_db, monkeypatch):
        with get_db_cursor(commit=True) as cur:
            cur.execute(
                "INSERT INTO reward_master (reward_id, title, cost_gold, desc, description) "
                "VALUES (1, 'Old Reward', 100, '古い説明', '古い説明')"
            )

        _patch_master(
            monkeypatch,
            rewards=[{"id": 1, "title": "New Reward", "desc": "新しい説明"}],
        )

        sync_strict.run_sync(dry_run=False, assume_yes=True, allow_empty_master=True)

        with get_db_cursor() as cur:
            row = cur.execute(
                "SELECT desc, description FROM reward_master WHERE reward_id = 1"
            ).fetchone()
        assert row["desc"] == "新しい説明"
        assert row["description"] == "新しい説明"


class TestMasterSyncSqlIsSharedWithGameSystem:
    """Issue #664: quest_master/reward_master への UPSERT は
    `services/quest/master_sync_sql.py` に一本化した。

    以前は sync_strict.py と services/quest/game_system.py に別々のSQLがあり、
    列リストが食い違う事故が #100(reset_period 欠落)・#164(時間帯/期間/出現率/
    前提クエスト欠落)・#165(description 欠落)と3度起きていた。ここでは
    「両経路が同じSQLを使っていること」と「同じマスタ入力から同じ行になること」
    を固定する。
    """

    def test_the_cli_no_longer_has_its_own_sync_implementation(self):
        """Issue #664: sync_strict.py 側の重複実装(独自SQL・DELETE・UPSERTループ)が
        復活していないこと。CLI に残ってよいのは引数解析と安全ガードだけ。"""
        from services.quest import game_system as gs
        from services.quest import master_sync_sql as msql

        assert gs.QUEST_UPSERT_SQL is msql.QUEST_UPSERT_SQL
        assert gs.REWARD_UPSERT_SQL is msql.REWARD_UPSERT_SQL

        for removed in ("QUEST_UPSERT_SQL", "REWARD_UPSERT_SQL", "sync_quests", "sync_rewards"):
            assert not hasattr(sync_strict, removed), (
                f"sync_strict.{removed} が復活しています。マスタ同期の実体は "
                "GameSystem.sync_master_data(strict=True) の1箇所だけに置くこと"
            )
        # CLI は DB に触らない(接続もカーソル実行も持たない)。
        assert not hasattr(sync_strict, "get_db_cursor")
        source = pathlib.Path(sync_strict.__file__).read_text(encoding="utf-8")
        code = "\n".join(
            line for line in source.splitlines() if not line.lstrip().startswith(("#", "-"))
        )
        assert "cur.execute" not in code, "SQL の実行が CLI 側に再び書かれています"

    def test_quest_param_builder_order_matches_the_sql_column_list(self):
        """値タプルの並びが SQL の列リストとずれていないこと(並べ替え事故の防止)。"""
        from services.quest import master_sync_sql as msql

        params = msql.quest_upsert_params(
            quest_id=1, title="t", description="d", quest_type="daily", target_user="all",
            exp_gain=10, gold_gain=5, icon_key="📝", day_of_week="1",
            start_date="2026-01-01", end_date="2026-12-31", occurrence_chance=0.5,
            start_time="07:00", end_time="09:00", pre_requisite_quest_id=2, reset_period="daily",
        )
        assert params == (
            1, "t", "d", "daily", "all",
            10, 5, "📝", "1",
            "2026-01-01", "2026-12-31", 0.5,
            "07:00", "09:00", 2, "daily",
        )
        assert msql.QUEST_UPSERT_SQL.count("?") == len(params)

    def test_reward_param_builder_writes_description_to_the_legacy_desc_column_too(self):
        from services.quest import master_sync_sql as msql

        params = msql.reward_upsert_params(
            reward_id=1, title="t", category="small", cost_gold=100,
            icon_key="🎁", description="説明", target="all",
        )
        assert params == (1, "t", "small", 100, "🎁", "説明", "説明", "all")
        assert msql.REWARD_UPSERT_SQL.count("?") == len(params)

    def test_both_paths_produce_the_same_quest_row(self, isolated_db, monkeypatch):
        """同じマスタ1件に対して、sync_strict と sync_master_data が同じ行を書くこと。"""
        from services import quest_service as qs

        quest = {
            "id": 4242, "title": "共有SQLの検証", "type": "daily", "target": "son",
            "exp": 11, "gold": 22, "icon": "🧪", "days": "1",
            "desc": "説明テキスト", "start_time": "07:00", "end_time": "09:00",
            "start_date": "2026-01-01", "end_date": "2026-12-31",
            "chance": 0.5, "pre_requisite_quest_id": None,
        }
        columns = (
            "quest_id, title, description, quest_type, target_user, exp_gain, gold_gain, "
            "icon_key, day_of_week, start_date, end_date, occurrence_chance, "
            "start_time, end_time, pre_requisite_quest_id, reset_period"
        )

        _patch_master(monkeypatch, quests=[quest])
        sync_strict.run_sync(assume_yes=True, allow_empty_master=True)
        with get_db_cursor() as cur:
            strict_row = tuple(cur.execute(
                f"SELECT {columns} FROM quest_master WHERE quest_id = ?", (quest["id"],)
            ).fetchone())

        with get_db_cursor(commit=True) as cur:
            cur.execute("DELETE FROM quest_master WHERE quest_id = ?", (quest["id"],))

        qs.game_system.sync_master_data()
        with get_db_cursor() as cur:
            service_row = tuple(cur.execute(
                f"SELECT {columns} FROM quest_master WHERE quest_id = ?", (quest["id"],)
            ).fetchone())

        assert strict_row == service_row, (
            "sync_strict.py と GameSystem.sync_master_data で書き込まれる行が異なります "
            f"(strict={strict_row}, service={service_row})"
        )


class TestStrictFlagPreservesLegacySyncStrictBehaviour:
    """Issue #664: `sync_strict.py` の同期実体を `sync_master_data(strict=True)` に
    統合するにあたり、**旧 sync_strict.py 固有の挙動**をここで固定する。

    上の既存テスト群は CLI(`sync_strict.run_sync`)経由で結果を見ているが、
    ここでは `sync_master_data` を直接呼び、`strict` の有無で何が変わるのかを
    1つずつ対にして示す。統合で失われやすいのは「strict だけが持っていた側」である。
    """

    def test_empty_master_deletes_all_quests_only_in_strict_mode(self, isolated_db, monkeypatch):
        """マスタが空のとき: strict は全削除、非strictは #242 の安全弁で削除をスキップ。"""
        from services import quest_service as qs

        _seed_quest_master_row(quest_id=9999)
        _patch_master(monkeypatch)

        qs.game_system.sync_master_data()
        with get_db_cursor() as cur:
            assert cur.execute("SELECT COUNT(*) as c FROM quest_master").fetchone()["c"] == 1, (
                "strict=False はマスタが空でも quest_master を消してはいけない(#242)"
            )

        qs.game_system.sync_master_data(strict=True)
        with get_db_cursor() as cur:
            assert cur.execute("SELECT COUNT(*) as c FROM quest_master").fetchone()["c"] == 0, (
                "strict=True はマスタが空なら全削除する(旧 sync_strict.py の挙動)"
            )

    def test_strict_mode_does_not_touch_quest_users(self, isolated_db, monkeypatch):
        """旧 sync_strict.py は quest_users を一切同期しなかった。CLIの対象範囲を広げない。"""
        from services import quest_service as qs

        users = [{
            "user_id": "dad", "name": "まさひろ", "job_class": "会社員",
            "level": 1, "exp": 0, "gold": 0, "avatar": "⚔️", "role": "role_adult",
        }]
        _patch_master(monkeypatch, users=users, quests=[], rewards=[])

        qs.game_system.sync_master_data(strict=True)
        with get_db_cursor() as cur:
            assert cur.execute("SELECT COUNT(*) as c FROM quest_users").fetchone()["c"] == 0

        qs.game_system.sync_master_data()
        with get_db_cursor() as cur:
            assert cur.execute("SELECT COUNT(*) as c FROM quest_users").fetchone()["c"] == 1, (
                "strict=False(POST /api/quest/seed 経路)は従来どおりユーザーも同期する"
            )

    def test_dry_run_writes_nothing_even_in_strict_mode(self, isolated_db, monkeypatch):
        from services import quest_service as qs

        _seed_quest_master_row(quest_id=9999)
        _seed_reward_master_row(reward_id=8888)
        _patch_master(
            monkeypatch,
            quests=[{"id": 1, "title": "New Quest", "type": "daily", "target": "all",
                     "exp": 1, "gold": 1, "icon": "📝"}],
        )

        result = qs.game_system.sync_master_data(strict=True, dry_run=True)

        assert result["status"] == "dry-run"
        with get_db_cursor() as cur:
            assert cur.execute("SELECT COUNT(*) as c FROM quest_master").fetchone()["c"] == 1, (
                "dry-run は削除もUPSERTもしてはいけない"
            )
            assert cur.execute("SELECT COUNT(*) as c FROM reward_master").fetchone()["c"] == 1

    def test_strict_mode_keeps_the_legacy_defaults_for_missing_keys(self, isolated_db, monkeypatch):
        """旧 sync_strict.py は生dictを直接UPSERTしており、`type`/`icon`/`category`/
        `cost_gold`/`icon_key`/`desc` が無いエントリも既定値で通していた。検証を
        `MasterQuest`/`MasterReward` に一本化したあともCLIの受理範囲を狭めないこと。"""
        from services import quest_service as qs

        _patch_master(
            monkeypatch,
            quests=[{"id": 1, "title": "キー欠損クエスト", "exp": 1, "gold": 1}],
            rewards=[{"id": 1, "title": "キー欠損報酬"}],
        )

        qs.game_system.sync_master_data(strict=True)

        with get_db_cursor() as cur:
            quest = cur.execute(
                "SELECT quest_type, target_user, icon_key, occurrence_chance, reset_period "
                "FROM quest_master WHERE quest_id = 1"
            ).fetchone()
            reward = cur.execute(
                "SELECT category, cost_gold, icon_key, target, desc, description "
                "FROM reward_master WHERE reward_id = 1"
            ).fetchone()

        assert quest["quest_type"] == "daily"
        assert quest["target_user"] == "all"
        assert quest["icon_key"] == "📝"
        assert quest["occurrence_chance"] == 1.0
        assert quest["reset_period"] == "daily"

        assert reward["category"] == "small"
        assert reward["cost_gold"] == 0
        assert reward["icon_key"] == "🎁"
        assert reward["target"] == "all"
        # 旧実装の `r.get('desc', '')` は空文字。MasterReward の既定値(None)ではない。
        assert reward["desc"] == ""
        assert reward["description"] == ""

    def test_strict_mode_accepts_the_legacy_column_name_aliases(self, isolated_db, monkeypatch):
        """旧 sync_strict.py が許容していた別名(`exp_gain`/`gold_gain`/`icon_key`、
        報酬の `cost`/`icon`)も引き続き受け付けること。"""
        from services import quest_service as qs

        _patch_master(
            monkeypatch,
            quests=[{"id": 1, "title": "別名クエスト", "type": "daily",
                     "exp_gain": 7, "gold_gain": 8, "icon_key": "🔧"}],
            rewards=[{"id": 1, "title": "別名報酬", "category": "small",
                      "cost": 55, "icon": "🍰", "desc": "説明"}],
        )

        qs.game_system.sync_master_data(strict=True)

        with get_db_cursor() as cur:
            quest = cur.execute(
                "SELECT exp_gain, gold_gain, icon_key FROM quest_master WHERE quest_id = 1"
            ).fetchone()
            reward = cur.execute(
                "SELECT cost_gold, icon_key FROM reward_master WHERE reward_id = 1"
            ).fetchone()

        assert (quest["exp_gain"], quest["gold_gain"], quest["icon_key"]) == (7, 8, "🔧")
        assert (reward["cost_gold"], reward["icon_key"]) == (55, "🍰")

    def test_strict_mode_still_skips_deleting_rewards_referenced_by_inventory(
        self, isolated_db, monkeypatch
    ):
        """#165 の FK 対策が strict 側にも残っていること(全削除の方針と両立する)。"""
        from services import quest_service as qs

        _seed_reward_master_row(reward_id=8888, title="Referenced")
        _seed_reward_master_row(reward_id=7777, title="Unreferenced")
        _seed_user_inventory_row(reward_id=8888)
        _patch_master(monkeypatch)

        qs.game_system.sync_master_data(strict=True)

        with get_db_cursor() as cur:
            assert cur.execute(
                "SELECT COUNT(*) as c FROM reward_master WHERE reward_id = 8888"
            ).fetchone()["c"] == 1
            assert cur.execute(
                "SELECT COUNT(*) as c FROM reward_master WHERE reward_id = 7777"
            ).fetchone()["c"] == 0

    def test_cli_guard_reads_the_same_master_as_the_sync(self, isolated_db, monkeypatch):
        """安全ガードが数えるマスタと、実際に同期されるマスタが同じ読み込み口である
        こと(別々に読むと「ガードは通ったが別のデータで全削除された」が起こりうる)。"""
        _seed_quest_master_row(quest_id=9999)
        _patch_master(monkeypatch, quests=[], rewards=[{"id": 1, "title": "R", "category": "small",
                                                        "cost_gold": 1, "icon_key": "🎁"}])

        # QUESTS が空なので --allow-empty-master 無しでは拒否される。
        with pytest.raises(sync_strict.SyncAborted):
            sync_strict.run_sync(dry_run=False, assume_yes=True, allow_empty_master=False)

        with get_db_cursor() as cur:
            assert cur.execute("SELECT COUNT(*) as c FROM quest_master").fetchone()["c"] == 1


class TestRunSyncIfStale:
    """Issue #700: デプロイ経路から無人で呼ばれる冪等モード(`--if-stale`)。

    quest_data.py の編集がDBへ反映されず、退役済みクエストが quest_master に残って
    二重報酬になっていた事故への恒久対策。**差分があるときだけ**同期することで、
    DELETE を含む破壊的操作の自動実行頻度を「マスタ定義を編集したデプロイの回数」に
    抑えているため、その冪等判定とマーカー更新の条件をここで固定する。
    """

    @staticmethod
    def _write_sources(base_dir, quest_body="QUESTS = []", routine_body="FLOWS = []"):
        (base_dir / "quest_data.py").write_text(quest_body, encoding="utf-8")
        (base_dir / "routine_data.py").write_text(routine_body, encoding="utf-8")
        (base_dir / "event_data.py").write_text("SEASONAL_EVENTS = []", encoding="utf-8")
        return str(base_dir)

    def test_skips_sync_entirely_when_marker_matches(self, tmp_path, monkeypatch):
        """差分が無ければ sync_master_data を一切呼ばない(DBにも触れない)こと。"""
        base_dir = self._write_sources(tmp_path)
        marker = str(tmp_path / "marker")
        from services.quest import master_sync_marker

        digest = master_sync_marker.compute_master_digest(base_dir)
        master_sync_marker.write_recorded_digest(digest, marker_path=marker)

        calls = []
        monkeypatch.setattr(
            sync_strict.game_system, "sync_master_data",
            lambda **kwargs: calls.append(kwargs),
        )

        assert sync_strict.run_sync_if_stale(base_dir=base_dir, marker_path=marker) == 0
        assert calls == [], "差分が無いのに同期(破壊的操作)を実行してはいけない"

    def test_syncs_and_records_marker_when_sources_changed(self, isolated_db, tmp_path, monkeypatch):
        """差分があれば同期し、成功後にマーカーを現在のダイジェストへ進めること。"""
        base_dir = self._write_sources(tmp_path)
        marker = str(tmp_path / "marker")
        _seed_quest_master_row(quest_id=9999, title="退役済みクエスト")
        _patch_master(
            monkeypatch,
            quests=[{"id": 1, "title": "現役", "type": "daily", "target": "all",
                     "exp": 1, "gold": 1, "icon": "📝"}],
            rewards=[{"id": 1, "title": "報酬", "category": "small", "cost_gold": 1, "icon_key": "🎁"}],
        )

        assert sync_strict.run_sync_if_stale(base_dir=base_dir, marker_path=marker) == 0

        with get_db_cursor() as cur:
            assert cur.execute(
                "SELECT COUNT(*) as c FROM quest_master WHERE quest_id = 9999"
            ).fetchone()["c"] == 0, "退役済みクエストがDBから削除されること"

        from services.quest import master_sync_marker
        assert master_sync_marker.read_recorded_digest(marker) == \
            master_sync_marker.compute_master_digest(base_dir)

        # 2回目は差分が無いのでスキップされる(冪等)。
        calls = []
        monkeypatch.setattr(
            sync_strict.game_system, "sync_master_data",
            lambda **kwargs: calls.append(kwargs),
        )
        assert sync_strict.run_sync_if_stale(base_dir=base_dir, marker_path=marker) == 0
        assert calls == []

    def test_uses_non_strict_mode_and_never_prompts(self, tmp_path, monkeypatch):
        """無人実行では確認プロンプトを出せないため、マスタが空でも quest_master を
        全削除する strict=True ではなく、#242 の安全弁が効く strict=False を使うこと。"""
        base_dir = self._write_sources(tmp_path)
        marker = str(tmp_path / "marker")
        _patch_master(
            monkeypatch,
            quests=[{"id": 1, "title": "現役", "type": "daily", "target": "all",
                     "exp": 1, "gold": 1, "icon": "📝"}],
            rewards=[{"id": 1, "title": "報酬", "category": "small", "cost_gold": 1, "icon_key": "🎁"}],
        )
        monkeypatch.setattr("init_unified_db.init_db", lambda: None)

        calls = []
        monkeypatch.setattr(
            sync_strict.game_system, "sync_master_data",
            lambda **kwargs: calls.append(kwargs),
        )

        def input_must_not_be_called(prompt):  # pragma: no cover - 呼ばれたら失敗させる
            raise AssertionError("無人実行で確認プロンプトを出してはいけない")

        monkeypatch.setattr("builtins.input", input_must_not_be_called)

        assert sync_strict.run_sync_if_stale(base_dir=base_dir, marker_path=marker) == 0
        assert calls == [{"strict": False, "dry_run": False}]

    def test_empty_master_aborts_without_recording_marker(self, tmp_path, monkeypatch):
        """quest_data.py のimportミス等でマスタが空なら、同期せず・マーカーも進めないこと
        (進めてしまうと、次回以降のデプロイで永久に同期されなくなる)。"""
        base_dir = self._write_sources(tmp_path)
        marker = str(tmp_path / "marker")
        _patch_master(monkeypatch)  # QUESTS/REWARDS とも空
        monkeypatch.setattr("init_unified_db.init_db", lambda: None)

        calls = []
        monkeypatch.setattr(
            sync_strict.game_system, "sync_master_data",
            lambda **kwargs: calls.append(kwargs),
        )

        assert sync_strict.run_sync_if_stale(base_dir=base_dir, marker_path=marker) == 1
        assert calls == []
        from services.quest import master_sync_marker
        assert master_sync_marker.read_recorded_digest(marker) is None

    def test_sync_failure_does_not_record_marker(self, tmp_path, monkeypatch):
        """同期が例外で失敗した場合もマーカーを進めず、次回の実行で再試行されること。"""
        base_dir = self._write_sources(tmp_path)
        marker = str(tmp_path / "marker")
        _patch_master(
            monkeypatch,
            quests=[{"id": 1, "title": "現役", "type": "daily", "target": "all",
                     "exp": 1, "gold": 1, "icon": "📝"}],
            rewards=[{"id": 1, "title": "報酬", "category": "small", "cost_gold": 1, "icon_key": "🎁"}],
        )
        monkeypatch.setattr("init_unified_db.init_db", lambda: None)

        def boom(**kwargs):
            raise RuntimeError("database is locked")

        monkeypatch.setattr(sync_strict.game_system, "sync_master_data", boom)

        assert sync_strict.run_sync_if_stale(base_dir=base_dir, marker_path=marker) == 1
        from services.quest import master_sync_marker
        assert master_sync_marker.read_recorded_digest(marker) is None

    def test_unreadable_sources_skip_sync(self, tmp_path, monkeypatch):
        """マスタ定義ソースを読めない(判定不能)ときは同期しないこと。"""
        marker = str(tmp_path / "marker")
        calls = []
        monkeypatch.setattr(
            sync_strict.game_system, "sync_master_data",
            lambda **kwargs: calls.append(kwargs),
        )

        assert sync_strict.run_sync_if_stale(base_dir=str(tmp_path), marker_path=marker) == 1
        assert calls == []

    def test_dry_run_reports_without_recording_marker(self, isolated_db, tmp_path, monkeypatch):
        """--if-stale --dry-run はDBもマーカーも変更しないこと。"""
        base_dir = self._write_sources(tmp_path)
        marker = str(tmp_path / "marker")
        _seed_quest_master_row(quest_id=9999)
        _patch_master(
            monkeypatch,
            quests=[{"id": 1, "title": "現役", "type": "daily", "target": "all",
                     "exp": 1, "gold": 1, "icon": "📝"}],
            rewards=[{"id": 1, "title": "報酬", "category": "small", "cost_gold": 1, "icon_key": "🎁"}],
        )

        assert sync_strict.run_sync_if_stale(
            dry_run=True, base_dir=base_dir, marker_path=marker
        ) == 0

        with get_db_cursor() as cur:
            assert cur.execute(
                "SELECT COUNT(*) as c FROM quest_master WHERE quest_id = 9999"
            ).fetchone()["c"] == 1
        from services.quest import master_sync_marker
        assert master_sync_marker.read_recorded_digest(marker) is None


class TestCliArguments:
    def test_if_stale_flag_is_parsed(self):
        args = sync_strict.build_arg_parser().parse_args(["--if-stale"])
        assert args.if_stale is True
        assert sync_strict.build_arg_parser().parse_args([]).if_stale is False

    def test_main_dispatches_if_stale_to_the_idempotent_path(self, monkeypatch):
        """`--if-stale` は従来の run_sync(strict=True・確認プロンプト付き)へ
        流れず、冪等モードへ分岐すること。"""
        calls = []
        monkeypatch.setattr(sync_strict, "run_sync_if_stale", lambda **kw: calls.append(kw) or 0)
        monkeypatch.setattr(
            sync_strict, "run_sync",
            lambda **kw: (_ for _ in ()).throw(AssertionError("run_sync が直接呼ばれた")),
        )

        with pytest.raises(SystemExit) as exc:
            sync_strict.main(["--if-stale"])
        assert exc.value.code == 0
        assert calls == [{"dry_run": False}]
