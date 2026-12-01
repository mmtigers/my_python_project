# MY_HOME_SYSTEM/tests/test_nas_monitor.py
import unittest
import pytest
import sys
import os
import subprocess
import threading
import time
import tempfile
import shutil
from unittest.mock import patch

# プロジェクトルートにパスを通す
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from core.database import get_db_cursor
import config
from monitors.nas_monitor import NasMonitor
import monitors.nas_monitor as nas_monitor_module


class TestNasMonitorCleanup(unittest.TestCase):

    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        self.monitor = NasMonitor()

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _make_file(self, name: str, age_days: int) -> str:
        path = os.path.join(self.tmp_dir, name)
        with open(path, "w") as f:
            f.write("dummy")
        old_time = time.time() - (age_days * 86400)
        os.utime(path, (old_time, old_time))
        return path

    def test_deletes_only_files_older_than_retention(self):
        old_file = self._make_file("old.mp4", age_days=40)
        new_file = self._make_file("new.mp4", age_days=5)

        result = self.monitor.cleanup_old_files(self.tmp_dir, retention_days=30, extensions=(".mp4",))

        self.assertEqual(result["deleted_count"], 1)
        self.assertFalse(os.path.exists(old_file))
        self.assertTrue(os.path.exists(new_file))

    def test_missing_directory_returns_empty_result(self):
        missing_dir = os.path.join(self.tmp_dir, "does_not_exist")

        result = self.monitor.cleanup_old_files(missing_dir, retention_days=30, extensions=(".mp4",))

        self.assertEqual(result, {"deleted_count": 0, "freed_gb": 0.0})

    def test_extension_filter_skips_other_files(self):
        old_other = self._make_file("old.txt", age_days=40)

        result = self.monitor.cleanup_old_files(self.tmp_dir, retention_days=30, extensions=(".mp4",))

        self.assertEqual(result["deleted_count"], 0)
        self.assertTrue(os.path.exists(old_other))

    def test_keep_newest_survives_even_when_all_are_old(self):
        """Issue #1155: 全ファイルが保持期間より古くても、種類ごとの最新N件は残す。"""
        dbs = [self._make_file(f"home_system_202610{d:02d}_040000.db", age_days=60 - d) for d in range(1, 11)]
        cfgs = [self._make_file(f"devices_202610{d:02d}_040000.json", age_days=60 - d) for d in range(1, 11)]

        result = self.monitor.cleanup_old_files(self.tmp_dir, retention_days=30, extensions=None, keep_newest=7)

        self.assertEqual(result["deleted_count"], 6)  # 種類ごとに 10-7=3 件
        self.assertEqual([os.path.exists(p) for p in dbs], [False] * 3 + [True] * 7)
        self.assertEqual([os.path.exists(p) for p in cfgs], [False] * 3 + [True] * 7)

    def test_keep_newest_does_not_change_normal_retention(self):
        """通常時(新しい世代が7件以上ある)は、保持期間どおりに削除される。"""
        old = [self._make_file(f"home_system_202609{d:02d}_040000.db", age_days=40 + d) for d in range(1, 4)]
        new = [self._make_file(f"home_system_202611{d:02d}_040000.db", age_days=d) for d in range(1, 9)]

        result = self.monitor.cleanup_old_files(self.tmp_dir, retention_days=30, extensions=None, keep_newest=7)

        self.assertEqual(result["deleted_count"], 3)
        self.assertFalse(any(os.path.exists(p) for p in old))
        self.assertTrue(all(os.path.exists(p) for p in new))

    def test_keep_latest_comes_from_config_and_zero_disables(self):
        """#1155: 残す世代数は config.DB_BACKUP_KEEP_LATEST(環境変数)で変えられ、0 なら安全弁なし。"""
        seen = []
        stub = (lambda d, days, ext, keep_newest=0: seen.append((d, keep_newest))
                or {"deleted_count": 0, "freed_gb": 0.0})
        for value in (3, 0):
            seen.clear()
            with patch.object(config, "DB_BACKUPS_DIR", self.tmp_dir, create=True), \
                 patch.object(config, "DB_BACKUP_KEEP_LATEST", value, create=True), \
                 patch.object(self.monitor, "cleanup_old_files", side_effect=stub), \
                 patch.object(self.monitor, "_run_db_row_retention", return_value=[]):
                self.monitor.run_retention_cleanup()
            self.assertIn((self.tmp_dir, value), seen)

    def test_db_backups_target_keeps_newest_generations(self):
        seen = []
        with patch.object(config, "DB_BACKUPS_DIR", self.tmp_dir, create=True), \
             patch.object(self.monitor, "cleanup_old_files",
                          side_effect=lambda d, days, ext, keep_newest=0: seen.append((d, keep_newest))
                          or {"deleted_count": 0, "freed_gb": 0.0}), \
             patch.object(self.monitor, "_run_db_row_retention", return_value=[]):
            self.monitor.run_retention_cleanup()
        self.assertIn((self.tmp_dir, nas_monitor_module.DB_BACKUP_KEEP_MIN_GENERATIONS), seen)


class TestNasMonitorStatePersistence(unittest.TestCase):
    """M-4-6の回帰テスト(状態ファイルの/tmp配置分のみ):
    状態ファイルが/tmp配下にあると、プロセス/コンテナ再起動(/tmpがtmpfs等で
    消える環境)のたびにヘルス状態が既定値のTrueへ戻ってしまい、実際には
    NAS障害中でも「正常」とみなされ、真の復旧時にフォールバックデータの
    同期が行われなくなる。"""

    def test_state_file_is_not_under_tmp(self):
        # Issue #952: 以前は実際の BASE_DIR(=チェックアウト先)のまま検査しており、
        # リポジトリ自体を /tmp 配下に置くと失敗した。意図は「状態ファイルが固定の
        # /tmp ではなく BASE_DIR 配下(永続領域)に置かれること」なので、BASE_DIR を
        # /tmp 以外のパスに固定して検証する(コンストラクタはパスを組み立てるだけで
        # ディレクトリには触れないため、実在しないパスでよい)。
        base_dir = "/srv/home_system_test_base"
        with patch.object(config, "BASE_DIR", base_dir):
            monitor = NasMonitor()
        self.assertTrue(
            monitor.state_file.startswith(base_dir + os.sep),
            "状態ファイルは BASE_DIR 配下(永続領域)に置く"
        )
        self.assertFalse(
            monitor.state_file.startswith("/tmp"),
            "状態ファイルが/tmpにあると再起動でヘルス状態がリセットされる"
        )

    def test_state_round_trips_across_new_instances(self):
        """プロセス再起動を模して、新しいNasMonitorインスタンスでも
        直前に保存した状態を読み込めること。"""
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(config, "BASE_DIR", tmp):
                m1 = NasMonitor()
                m1._save_state({"is_healthy": False})

                m2 = NasMonitor()
                self.assertEqual(m2._load_state(), {"is_healthy": False})


class TestNasMonitorRetentionTargets(unittest.TestCase):
    """M-4-4の回帰テスト: assets/timelapse配下の生成物が保持期間クリーンアップの
    対象に含まれておらず無限に蓄積してしまう不具合。"""

    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        self.monitor = NasMonitor()

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _make_file(self, path: str, age_days: int) -> str:
        with open(path, "w") as f:
            f.write("dummy")
        old_time = time.time() - (age_days * 86400)
        os.utime(path, (old_time, old_time))
        return path

    def test_old_timelapse_outputs_are_cleaned_up(self):
        """タイムラプス動画の実際の生成先(monitors/smart_timelapse_generator.pyの
        setup_directories)はNAS(config.ASSETS_DIR)ではなくローカルの
        config.BASE_DIR/assets/timelapse であるため、リテンション対象も
        同じローカルパスを見る必要がある(Issue #171)。"""
        timelapse_dir = os.path.join(self.tmp_dir, "assets", "timelapse")
        os.makedirs(timelapse_dir, exist_ok=True)
        old_summary = self._make_file(
            os.path.join(timelapse_dir, "20250101_summary.mp4"), age_days=40
        )
        old_part = self._make_file(
            os.path.join(timelapse_dir, "20250101_summary_part_001.mp4"), age_days=40
        )
        new_summary = self._make_file(
            os.path.join(timelapse_dir, "20260101_summary.mp4"), age_days=5
        )

        with patch.object(config, "BASE_DIR", self.tmp_dir), \
             patch.object(self.monitor, "cleanup_old_files", wraps=self.monitor.cleanup_old_files) as spy, \
             patch("monitors.nas_monitor.send_push"):
            self.monitor.run_retention_cleanup()

        # cleanup_old_filesが timelapse ディレクトリに対しても呼ばれていること
        called_dirs = [call.args[0] for call in spy.call_args_list]
        self.assertIn(timelapse_dir, called_dirs)

        self.assertFalse(os.path.exists(old_summary))
        self.assertFalse(os.path.exists(old_part))
        self.assertTrue(os.path.exists(new_summary))

    def test_old_config_file_backups_are_cleaned_up(self):
        """Issue #191の回帰テスト: services/backup_service.py の _backup_config_files が
        config.BACKUP_FILES 中のDB以外のファイル(config.py, .env, devices.json)を
        DB_BACKUPS_DIR へ拡張子付き/なしでコピーするが、以前のリテンションは
        DBバックアップ対象の拡張子を ".db" のみに限定していたため、設定ファイルの
        バックアップコピーは一切削除されず無限蓄積していた。"""
        db_backups_dir = os.path.join(self.tmp_dir, "db_backups")
        os.makedirs(db_backups_dir, exist_ok=True)
        old_db = self._make_file(os.path.join(db_backups_dir, "home_system_20250101_000000.db"), age_days=40)
        old_config = self._make_file(os.path.join(db_backups_dir, "config_20250101_000000.py"), age_days=40)
        old_devices = self._make_file(os.path.join(db_backups_dir, "devices_20250101_000000.json"), age_days=40)
        # Path(".env").stem == ".env", Path(".env").suffix == "" のため
        # 実際のコピー結果は拡張子なしのファイル名になる
        old_env = self._make_file(os.path.join(db_backups_dir, ".env_20250101_000000"), age_days=40)
        new_db = self._make_file(os.path.join(db_backups_dir, "home_system_20260101_000000.db"), age_days=5)
        # Issue #1155: 種類ごとに最新 DB_BACKUP_KEEP_MIN_GENERATIONS 件は年数に関係なく残るため、
        # 古い世代が削除対象になるよう、各種類に新しい世代を十分に置く(毎日バックアップが続いている通常時)。
        for day in range(1, nas_monitor_module.DB_BACKUP_KEEP_MIN_GENERATIONS + 1):
            for stem, suffix in (("home_system", ".db"), ("config", ".py"), ("devices", ".json"), (".env", "")):
                self._make_file(os.path.join(db_backups_dir, f"{stem}_202611{day:02d}_000000{suffix}"), age_days=day)

        with patch.object(config, "DB_BACKUPS_DIR", db_backups_dir), \
             patch("monitors.nas_monitor.send_push"):
            self.monitor.run_retention_cleanup()

        self.assertFalse(os.path.exists(old_db))
        self.assertFalse(os.path.exists(old_config))
        self.assertFalse(os.path.exists(old_devices))
        self.assertFalse(os.path.exists(old_env))
        self.assertTrue(os.path.exists(new_db))


class TestNasMonitorFallbackSync(unittest.TestCase):
    """Issue #162 の回帰テスト: sync_fallback_dataの同期先がmount_point直下になっており、
    本来の NAS_PROJECT_ROOT/assets ではなく誤った場所へ移動されていた不具合。
    また、同期対象を assets サブディレクトリに限定せず fallback_dir 全体を対象と
    していたため、last_memory_alert.txt 等の無関係なローカル状態ファイルまで
    巻き込んで移動・削除されていた不具合。"""

    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        self.mount_point = os.path.join(self.tmp_dir, "mnt_nas")
        self.fallback_dir = os.path.join(self.tmp_dir, "temp_fallback")
        self.nas_project_root = os.path.join(self.mount_point, "home_system")
        os.makedirs(self.mount_point, exist_ok=True)
        os.makedirs(self.fallback_dir, exist_ok=True)

        with patch.object(config, "NAS_MOUNT_POINT", self.mount_point), \
             patch.object(config, "FALLBACK_ROOT", self.fallback_dir), \
             patch.object(config, "NAS_PROJECT_ROOT", self.nas_project_root):
            self.monitor = NasMonitor()

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_sync_targets_nas_project_root_assets_not_mount_root(self):
        assets_dir = os.path.join(self.fallback_dir, "assets")
        os.makedirs(assets_dir, exist_ok=True)
        with open(os.path.join(assets_dir, "snapshot.jpg"), "w") as f:
            f.write("dummy")

        with patch("monitors.nas_monitor.subprocess.run") as mock_run, \
             patch("monitors.nas_monitor.send_push"):
            mock_run.return_value = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")
            self.monitor.sync_fallback_data()

        cmd = mock_run.call_args.args[0]
        src, dst = cmd[-2], cmd[-1]
        expected_dst = os.path.join(self.nas_project_root, "assets") + "/"
        self.assertEqual(src, assets_dir + "/")
        self.assertEqual(dst, expected_dst)

    def test_sync_does_not_touch_unrelated_fallback_state_files(self):
        assets_dir = os.path.join(self.fallback_dir, "assets")
        os.makedirs(assets_dir, exist_ok=True)
        with open(os.path.join(assets_dir, "snapshot.jpg"), "w") as f:
            f.write("dummy")

        unrelated_state_file = os.path.join(self.fallback_dir, "last_memory_alert.txt")
        with open(unrelated_state_file, "w") as f:
            f.write("2026-08-30T00:00:00")

        with patch("monitors.nas_monitor.subprocess.run") as mock_run, \
             patch("monitors.nas_monitor.send_push"):
            mock_run.return_value = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")
            self.monitor.sync_fallback_data()

        # rsyncの対象パスが assets サブディレクトリに限定され、
        # fallback_dir直下の無関係な状態ファイルを含んでいないこと
        cmd = mock_run.call_args.args[0]
        src = cmd[-2]
        self.assertEqual(src, assets_dir + "/")
        self.assertTrue(os.path.exists(unrelated_state_file), "無関係な状態ファイルは移動・削除されないこと")

    def test_sync_skipped_when_only_unrelated_state_files_exist(self):
        """assetsサブディレクトリが存在しない(=同期すべきNASデータがない)場合は、
        fallback_dir直下の状態ファイルの有無に関わらず同期処理自体を行わないこと。"""
        with open(os.path.join(self.fallback_dir, "last_tv_lock.txt"), "w") as f:
            f.write("2026-08-30")

        with patch("monitors.nas_monitor.subprocess.run") as mock_run, \
             patch("monitors.nas_monitor.send_push"):
            self.monitor.sync_fallback_data()

        mock_run.assert_not_called()


class TestNasMonitorWritePermissionTimeout(unittest.TestCase):
    """M-4-6残り: check_write_permission()の書き込みI/O(open/write/remove)に
    タイムアウトが無く、CIFSマウントがストールした場合にkillできず監視プロセス
    ごとハングしてしまう不具合。実CIFS/NAS環境の代わりに、名前付きパイプ(FIFO)を
    書き込み対象ファイルとして使い、open()がリーダー不在でブロックし続ける
    状況を再現する。"""

    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_check_write_permission_times_out_instead_of_hanging(self):
        monitor = NasMonitor()
        monitor.mount_point = self.tmp_dir
        # C-L2 (Issue #414): タイムアウト自体の動作(FIFOでブロックしたサブプロセスが
        # killされて戻る)を検証したいだけなので、待ち時間は最小にする
        monitor.timeout = 0.2
        monitor.write_check_retries = 2  # リトライ待機を短縮してテストを高速化
        # 各試行は本来ファイル名を毎回変えるが(自己永続的な失敗ループ回避のため)、
        # このテストは「同じ箇所が全リトライを通じて塞がり続けるケース」を
        # 検証したいので、あえて固定名に差し替える。
        fixed_name = ".write_test_fixed_for_test"
        monitor._write_test_filename = lambda: fixed_name
        fifo_path = os.path.join(self.tmp_dir, fixed_name)
        os.mkfifo(fifo_path)

        result = {}

        def run():
            # retry_with_backoff の Exponential Backoff 待機(1s, 2s, ...)はスキップする
            with patch("core.utils.time.sleep"):
                result["value"] = monitor.check_write_permission()

        t = threading.Thread(target=run, daemon=True)
        start = time.monotonic()
        t.start()
        t.join(timeout=10)
        elapsed = time.monotonic() - start

        self.assertFalse(
            t.is_alive(),
            "check_write_permission()がNASストール(FIFOブロック)でハングした"
        )
        self.assertLess(elapsed, 10, "タイムアウトが機能せず長時間ブロックした")
        self.assertEqual(result.get("value"), False)

    def test_check_write_permission_recovers_after_transient_timeout(self):
        """一過性のストール(autofsの再トリガー遅延やNASのディスクスピンアップ想定)は
        単発のタイムアウトで即座に異常とせず、リトライで復旧を検知できること。"""
        monitor = NasMonitor()
        monitor.mount_point = self.tmp_dir
        monitor.timeout = 0.2  # C-L2 (Issue #414): 待ち時間は最小にする
        monitor.write_check_retries = 3
        fixed_name = ".write_test_fixed_for_test"
        monitor._write_test_filename = lambda: fixed_name
        fifo_path = os.path.join(self.tmp_dir, fixed_name)
        os.mkfifo(fifo_path)

        # 1回目の試行(timeout=0.2s)が確実にタイムアウトした後にストールを解消する。
        # Backoff待機は下で patch するので time.sleep ではなく Event.wait で待つ。
        stall_cleared = threading.Event()

        def clear_stall_after_delay():
            stall_cleared.wait(0.4)
            os.remove(fifo_path)

        threading.Thread(target=clear_stall_after_delay, daemon=True).start()

        start = time.monotonic()
        with patch("core.utils.time.sleep"):
            result = monitor.check_write_permission()
        elapsed = time.monotonic() - start

        self.assertTrue(
            result,
            "一過性のストールが解消した後は書き込みチェックが成功として扱われるべき"
        )
        self.assertLess(elapsed, 10)

    def test_final_timeout_logs_ping_and_mount_diagnostic(self):
        """リトライを使い切って異常確定する際、起床待ちか本当に無応答かを
        切り分けられるよう、ping/mountの結果がログに残ること。"""
        monitor = NasMonitor()
        monitor.mount_point = self.tmp_dir
        monitor.timeout = 0.2  # C-L2 (Issue #414): 待ち時間は最小にする
        monitor.write_check_retries = 1
        fixed_name = ".write_test_fixed_for_test"
        monitor._write_test_filename = lambda: fixed_name
        fifo_path = os.path.join(self.tmp_dir, fixed_name)
        os.mkfifo(fifo_path)

        with patch.object(monitor, "check_ping", return_value=True) as mock_ping, \
             patch.object(monitor, "check_mount", return_value=True) as mock_mount, \
             self.assertLogs("nas_monitor", level="ERROR") as cm:
            result = monitor.check_write_permission()

        self.assertFalse(result)
        mock_ping.assert_called_once()
        mock_mount.assert_called_once()
        self.assertTrue(
            any("ping=True, mount=True" in message for message in cm.output),
            f"診断結果がログに含まれていない: {cm.output}"
        )


class TestNasMonitorWriteTestFilenameUniqueness(unittest.TestCase):
    """本番調査(2026-08-23)で判明した不具合の回帰テスト:
    固定ファイル名だと、タイムアウトでkillされた際の残留ファイル/CIFSハンドル
    不整合が原因で、以降のチェックが毎回同じ理由で失敗し続けるループに陥っていた。
    呼び出しごとに異なるファイル名を使うことでこれを回避する。"""

    def test_filename_differs_between_calls(self):
        monitor = NasMonitor()
        name1 = monitor._write_test_filename()
        name2 = monitor._write_test_filename()
        self.assertNotEqual(name1, name2)

    def test_write_permission_check_does_not_reuse_stale_file(self):
        tmp_dir = tempfile.mkdtemp()
        try:
            monitor = NasMonitor()
            monitor.mount_point = tmp_dir
            # 過去に(タイムアウトでkillされて)取り残された残留ファイルを再現
            stale_path = os.path.join(tmp_dir, ".write_test.99999.123")
            with open(stale_path, "w") as f:
                f.write("")

            self.assertTrue(monitor.check_write_permission())
            # 残留ファイルには触れず、そのまま残っているはず
            self.assertTrue(os.path.exists(stale_path))
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    def test_each_retry_attempt_uses_a_different_filename(self):
        """リトライ機構(write_check_retries)と一意ファイル名は組み合わさって
        初めて効果がある。同一呼び出し内の各試行が同じファイル名を使い回すと、
        1回目のkillで残った不整合を2回目以降も踏み続け、結局リトライしても
        毎回失敗し続けてしまうため、試行ごとにファイル名が変わることを確認する。"""
        tmp_dir = tempfile.mkdtemp()
        try:
            monitor = NasMonitor()
            monitor.mount_point = tmp_dir
            monitor.timeout = 1
            monitor.write_check_retries = 3
            used_paths = []

            def spy_run(cmd, **kwargs):
                # 最終失敗時の診断用ping呼び出し等、書き込みテスト以外のsubprocess.run
                # 呼び出しも同じモックを通るため、書き込みテストの呼び出しだけを対象にする。
                if cmd[0] == sys.executable:
                    used_paths.append(cmd[-1])
                raise subprocess.TimeoutExpired(cmd, kwargs.get("timeout"))

            # C-L2 (Issue #414): Backoff 待機(1s, 2s)はスキップする
            with patch("monitors.nas_monitor.subprocess.run", side_effect=spy_run), \
                 patch("core.utils.time.sleep"):
                monitor.check_write_permission()

            self.assertEqual(len(used_paths), monitor.write_check_retries)
            self.assertEqual(len(set(used_paths)), len(used_paths))
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)


class TestNasMonitorSaveToDbWritesNasRecords:
    """Issue #168の回帰テスト: save_to_dbは以前device_recordsにしか書き込んで
    おらず、ダッシュボードのNASステータスカード(views/dashboard/summary.py)・
    NAS状態パネル(views/dashboard/log_tab.py)が読むconfig.SQLITE_TABLE_NAS
    (=nas_records)には何も書き込まれず、常に「データなし」表示のままだった。"""

    def test_healthy_state_is_recorded_in_nas_records(self, isolated_db):
        monitor = NasMonitor()
        usage = {"total_gb": 100.0, "used_gb": 40.0, "free_gb": 60.0, "percent": 40.0}

        monitor.save_to_db(ping_ok=True, mount_ok=True, usage=usage)

        with get_db_cursor() as cur:
            row = cur.execute(
                "SELECT * FROM nas_records ORDER BY id DESC LIMIT 1"
            ).fetchone()

        assert row is not None, "nas_recordsに何も書き込まれていない"
        # views/dashboard/summary.py・log_tab.pyはstatus_ping/status_mountを
        # 文字列 'OK' と直接比較するため、真偽値ではなくこの文字列である必要がある。
        assert row["status_ping"] == "OK"
        assert row["status_mount"] == "OK"
        assert row["total_gb"] == 100.0
        assert row["used_gb"] == 40.0
        assert row["free_gb"] == 60.0
        assert row["percent"] == 40.0

    def test_unhealthy_state_is_recorded_as_ng(self, isolated_db):
        monitor = NasMonitor()

        monitor.save_to_db(ping_ok=False, mount_ok=False, usage=None)

        with get_db_cursor() as cur:
            row = cur.execute(
                "SELECT * FROM nas_records ORDER BY id DESC LIMIT 1"
            ).fetchone()

        assert row is not None
        assert row["status_ping"] == "NG"
        assert row["status_mount"] == "NG"

    def test_device_records_write_is_unaffected(self, isolated_db):
        """既存のdevice_records書き込み(他のNAS使用率グラフ等が依存する可能性が
        あるため)は、nas_records書き込みの追加によって壊れていないこと。"""
        monitor = NasMonitor()
        usage = {"total_gb": 100.0, "used_gb": 40.0, "free_gb": 60.0, "percent": 40.0}

        monitor.save_to_db(ping_ok=True, mount_ok=True, usage=usage)

        with get_db_cursor() as cur:
            row = cur.execute(
                "SELECT * FROM device_records WHERE device_name='NAS_Monitor' ORDER BY id DESC LIMIT 1"
            ).fetchone()

        assert row is not None
        assert row["contact_state"] == "mounted"
        assert row["nas_usage_percent"] == 40.0


if __name__ == "__main__":
    unittest.main()


class TestNasMonitorDailyReportOncePerDay:
    """日次レポートは「hour == 8」の一致判定だと、scheduler の実行間隔(3600〜3610s)の
    ずれで 7:5x → 9:0x になった日に丸ごと飛んでいた(#388 で保持期間削除側だけ修正済み)。
    「今日まだ送っていない かつ 8時以降」で判定し、送信後に last_report_date を保存すること。

    Issue #592: この「8時」はJSTの8時を意図しており、monitors/nas_monitor.py は
    core.utils.get_now_jst() で明示的にJST時刻を取得するようになった。
    freeze_time() はタイムゾーン指定の無い文字列をUTCとして解釈するため、
    以下の各テストはJSTでの意図した時刻から9時間引いたUTC時刻を指定している
    (例: JST 09:05 を意図する場合は freeze_time("... 00:05:00"))。"""

    def _make_monitor(self, monkeypatch, state):
        monitor = NasMonitor()
        monkeypatch.setattr(monitor, "check_ping", lambda: True)
        monkeypatch.setattr(monitor, "check_mount", lambda: True)
        monkeypatch.setattr(monitor, "check_write_permission", lambda: True)
        monkeypatch.setattr(monitor, "get_disk_usage", lambda: {"percent": 50.0, "used_gb": 1, "total_gb": 2, "free_gb": 1})
        monkeypatch.setattr(monitor, "save_to_db", lambda *a, **k: None)
        monkeypatch.setattr(monitor, "run_retention_cleanup", lambda: None)
        monkeypatch.setattr(monitor, "_load_state", lambda: state)
        monkeypatch.setattr(monitor, "_save_state", lambda s: state.update(s))
        return monitor

    def test_report_is_sent_at_9am_when_8am_run_was_skipped(self, monkeypatch):
        from freezegun import freeze_time
        import monitors.nas_monitor as nm
        state = {"is_healthy": True}
        sent = []
        monkeypatch.setattr(nm, "send_push", lambda *a, **k: sent.append(k.get("channel")))
        with freeze_time("2026-09-06 00:05:00"):  # JST 09:05
            self._make_monitor(monkeypatch, state).run()
        assert sent == ["report"]
        assert state["last_report_date"] == "2026-09-06"

    def test_report_is_not_sent_twice_on_the_same_day(self, monkeypatch):
        from freezegun import freeze_time
        import monitors.nas_monitor as nm
        state = {"is_healthy": True, "last_report_date": "2026-09-06", "last_cleanup_date": "2026-09-06"}
        sent = []
        monkeypatch.setattr(nm, "send_push", lambda *a, **k: sent.append(k.get("channel")))
        with freeze_time("2026-09-06 03:05:00"):  # JST 12:05
            self._make_monitor(monkeypatch, state).run()
        assert sent == []

    def test_report_is_not_sent_before_8am(self, monkeypatch):
        from freezegun import freeze_time
        import monitors.nas_monitor as nm
        state = {"is_healthy": True}
        sent = []
        monkeypatch.setattr(nm, "send_push", lambda *a, **k: sent.append(k.get("channel")))
        with freeze_time("2026-09-05 22:55:00"):  # JST 09/06 07:55
            self._make_monitor(monkeypatch, state).run()
        assert sent == []
        assert "last_report_date" not in state


class TestNasFullAlertOncePerDay:
    """Issue #902: 容量不足警告は使用率が90%超の間、1日1回だけ送る(実行のたびには送らない)。"""

    def _make_monitor(self, monkeypatch, state, percent=93.0):
        monitor = NasMonitor()
        monkeypatch.setattr(monitor, "check_ping", lambda: True)
        monkeypatch.setattr(monitor, "check_mount", lambda: True)
        monkeypatch.setattr(monitor, "check_write_permission", lambda: True)
        monkeypatch.setattr(monitor, "get_disk_usage", lambda: {"percent": percent, "used_gb": 1, "total_gb": 2, "free_gb": 1})
        monkeypatch.setattr(monitor, "save_to_db", lambda *a, **k: None)
        monkeypatch.setattr(monitor, "run_retention_cleanup", lambda: None)
        monkeypatch.setattr(monitor, "_load_state", lambda: state)
        monkeypatch.setattr(monitor, "_save_state", lambda s: state.update(s))
        return monitor

    def _run_at(self, monkeypatch, state, utc_time, percent=93.0):
        import monitors.nas_monitor as nm
        from freezegun import freeze_time
        sent = []
        monkeypatch.setattr(nm, "send_push", lambda msgs, **k: sent.append(msgs[0]["text"]))
        with freeze_time(utc_time):
            self._make_monitor(monkeypatch, state, percent).run()
        return sent

    def test_full_alert_is_sent_once_then_suppressed_for_the_day(self, monkeypatch):
        state = {"is_healthy": True, "last_report_date": "2026-09-06"}
        first = self._run_at(monkeypatch, state, "2026-09-06 03:05:00")  # JST 12:05
        second = self._run_at(monkeypatch, state, "2026-09-06 04:05:00")  # JST 13:05
        assert len(first) == 1 and "容量不足警告" in first[0]
        assert state["last_full_alert_date"] == "2026-09-06"
        assert second == []

    def test_full_alert_is_sent_again_the_next_day(self, monkeypatch):
        state = {"is_healthy": True, "last_report_date": "2026-09-07", "last_full_alert_date": "2026-09-06"}
        sent = self._run_at(monkeypatch, state, "2026-09-07 03:05:00")  # JST 9/7 12:05
        assert len(sent) == 1 and "容量不足警告" in sent[0]
        assert state["last_full_alert_date"] == "2026-09-07"

    def test_daily_report_while_full_is_one_message_and_marks_both(self, monkeypatch):
        state = {"is_healthy": True}
        sent = self._run_at(monkeypatch, state, "2026-09-06 00:05:00")  # JST 09:05
        assert len(sent) == 1 and "容量不足警告" in sent[0]
        assert state["last_report_date"] == "2026-09-06"
        assert state["last_full_alert_date"] == "2026-09-06"

    def test_no_full_alert_below_threshold(self, monkeypatch):
        state = {"is_healthy": True, "last_report_date": "2026-09-06"}
        sent = self._run_at(monkeypatch, state, "2026-09-06 03:05:00", percent=80.0)
        assert sent == []
        assert "last_full_alert_date" not in state


class TestFallbackSnapshotsAreCleanedUp:
    """Issue #537: NAS 障害時の退避先 FALLBACK_ROOT/assets/snapshots も保持期間削除の対象にする。"""

    def test_fallback_snapshot_dir_is_a_retention_target(self, tmp_path, monkeypatch):
        monkeypatch.setattr(config, "FALLBACK_ROOT", str(tmp_path / "fb"))
        monitor = NasMonitor()
        seen = []
        monkeypatch.setattr(monitor, "cleanup_old_files", lambda d, days, ext, keep_newest=0: seen.append((d, ext)) or {"deleted_count": 0, "freed_gb": 0.0})
        monitor.run_retention_cleanup()
        assert (str(tmp_path / "fb" / "assets" / "snapshots"), (".jpg", ".jpeg")) in seen


class TestNasMonitorStateFileRobustness(unittest.TestCase):
    """Issue #653: 状態ファイルの原子的な書き込みと、破損時の安全側フォールバック。"""

    def test_corrupted_state_file_falls_back_to_unhealthy(self):
        """書き込み途中(電源断等)で壊れた JSON が残っていた場合、「正常」ではなく
        「異常継続」扱いにする(障害中だった事実を失って復旧同期をスキップしない)。"""
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(config, "BASE_DIR", tmp):
                monitor = NasMonitor()
                os.makedirs(os.path.dirname(monitor.state_file), exist_ok=True)
                with open(monitor.state_file, "w", encoding="utf-8") as f:
                    f.write('{"is_healthy": fal')  # 途中で切れた JSON
                self.assertEqual(monitor._load_state(), {"is_healthy": False})

    def test_missing_state_file_is_treated_as_healthy(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(config, "BASE_DIR", tmp):
                self.assertEqual(NasMonitor()._load_state(), {"is_healthy": True})

    def test_save_state_writes_atomically_and_leaves_no_temp_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(config, "BASE_DIR", tmp):
                monitor = NasMonitor()
                monitor._save_state({"is_healthy": False, "last_cleanup_date": "2026-09-16"})
                state_dir = os.path.dirname(monitor.state_file)
                self.assertEqual(sorted(os.listdir(state_dir)), ["nas_monitor_state.json"])
                self.assertEqual(
                    monitor._load_state(), {"is_healthy": False, "last_cleanup_date": "2026-09-16"}
                )


_FULL_USAGE = {"percent": 100.0, "used_gb": 5554.0, "total_gb": 5554.0, "free_gb": 0.0}


def _stub_monitor(monkeypatch, state, usages, write_ok=True, freed_gb=0.0):
    """run() の外部依存を差し替えたモニターと、送信した (本文, チャンネル) の記録を返す。"""
    import monitors.nas_monitor as nm

    monitor = NasMonitor()
    remaining = list(usages)
    sent, saved = [], []
    monkeypatch.setattr(monitor, "check_ping", lambda: True)
    monkeypatch.setattr(monitor, "check_mount", lambda: True)
    monkeypatch.setattr(monitor, "check_write_permission", lambda: write_ok)
    monkeypatch.setattr(monitor, "get_disk_usage", lambda: remaining.pop(0) if len(remaining) > 1 else remaining[0])
    monkeypatch.setattr(monitor, "save_to_db", lambda ping, mount, usage: saved.append(usage))
    monkeypatch.setattr(monitor, "run_retention_cleanup", lambda: freed_gb)
    monkeypatch.setattr(monitor, "_load_state", lambda: state)
    monkeypatch.setattr(monitor, "_save_state", lambda s: state.update(s))
    monkeypatch.setattr(nm, "send_push", lambda msgs, **k: sent.append((msgs[0]["text"], k.get("channel"))))
    return monitor, sent, saved


class TestNasCapacityPrevention:
    """2026-12-01 の NAS 満杯障害の再発防止(Issue #902 の再発)。"""

    def test_full_alert_is_sent_once_while_write_check_fails(self, monkeypatch):
        state = {"is_healthy": False}
        monitor, sent, saved = _stub_monitor(monkeypatch, state, [_FULL_USAGE], write_ok=False)

        monitor.run()
        monitor.run()

        assert [channel for _text, channel in sent] == ["error"]
        assert "容量不足警告" in sent[0][0]
        assert saved == [_FULL_USAGE, _FULL_USAGE]

    def test_warns_when_cleanup_does_not_free_space(self, monkeypatch):
        from freezegun import freeze_time
        state = {"is_healthy": True, "last_report_date": "2026-09-06"}
        usage = {"percent": 50.0, "used_gb": 2700.0, "total_gb": 5554.0, "free_gb": 2854.0}
        monitor, sent, _saved = _stub_monitor(monkeypatch, state, [usage, usage], freed_gb=60.0)

        with freeze_time("2026-09-06 00:05:00"):
            monitor.run()

        assert len(sent) == 1 and "空きが増えていません" in sent[0][0]
        assert sent[0][1] == "error"

    def test_no_warning_when_cleanup_frees_space(self, monkeypatch):
        from freezegun import freeze_time
        state = {"is_healthy": True, "last_report_date": "2026-09-06"}
        before = {"percent": 50.0, "used_gb": 2700.0, "total_gb": 5554.0, "free_gb": 2854.0}
        after = {"percent": 49.0, "used_gb": 2642.0, "total_gb": 5554.0, "free_gb": 2912.0}
        monitor, sent, _saved = _stub_monitor(monkeypatch, state, [before, after], freed_gb=60.0)

        with freeze_time("2026-09-06 00:05:00"):
            monitor.run()

        assert sent == []

    @pytest.mark.parametrize("percent,channel", [(93.0, "report"), (95.0, "error")])
    def test_critical_usage_goes_to_error_channel(self, monkeypatch, percent, channel):
        state = {"is_healthy": True, "last_cleanup_date": "2999-01-01"}
        usage = dict(_FULL_USAGE, percent=percent)
        monitor, sent, _saved = _stub_monitor(monkeypatch, state, [usage])
        monkeypatch.setattr("monitors.nas_monitor.get_now_jst", lambda: __import__("datetime").datetime(2999, 1, 1, 9, 0))

        monitor.run()

        assert [c for _text, c in sent] == [channel]

    def test_only_nas_deletions_are_counted(self, monkeypatch, tmp_path):
        monitor = NasMonitor()
        monitor.mount_point = str(tmp_path / "nas")
        monkeypatch.setattr(config, "NVR_RECORD_DIR", str(tmp_path / "nas" / "nvr"), raising=False)
        monkeypatch.setattr(config, "DB_BACKUPS_DIR", None, raising=False)
        monkeypatch.setattr(config, "BASE_DIR", str(tmp_path / "local"), raising=False)
        monkeypatch.setattr(config, "FALLBACK_ROOT", str(tmp_path / "fallback"), raising=False)
        monkeypatch.setattr(config, "ASSETS_DIR", str(tmp_path / "local_assets"), raising=False)
        monkeypatch.setattr(monitor, "cleanup_old_files",
                            lambda *a, **k: {"deleted_count": 1, "freed_gb": 7.0})
        monkeypatch.setattr(monitor, "_run_db_row_retention", lambda: [])
        monkeypatch.setattr("monitors.nas_monitor.send_push", lambda *a, **k: None)

        assert monitor.run_retention_cleanup() == 7.0

    def test_unknown_usage_is_recorded_as_null(self, isolated_db):
        NasMonitor().save_to_db(ping_ok=True, mount_ok=True, usage=None)

        with get_db_cursor() as cur:
            row = cur.execute("SELECT percent FROM nas_records ORDER BY id DESC LIMIT 1").fetchone()

        assert row["percent"] is None

    def test_hanging_disk_usage_returns_none(self, monkeypatch):
        release = threading.Event()
        monitor = NasMonitor()
        monitor.timeout = 0.1
        monkeypatch.setattr("monitors.nas_monitor.shutil.disk_usage", lambda _p: release.wait(5))

        try:
            assert monitor.get_disk_usage() is None
        finally:
            release.set()

