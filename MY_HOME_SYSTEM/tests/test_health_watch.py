# MY_HOME_SYSTEM/tests/test_health_watch.py
"""
monitors/health_watch.py の層2フック発火(_fire_investigate_hook、Issue #339)のテスト。

層1のチェック関数群(systemctl/journalctl/free等の実コマンド依存)はここでは
モックし、フック発火のガード条件(未設定・実行不能・通知抑制との連動)と
fire-and-forget起動の内容(引数・標準入力・detach)のみを検証する。
実際のclaude -p呼び出し(scripts/claude_investigate.sh)は実機依存のためテスト対象外。
"""
import datetime
import json
import os
import stat
import subprocess
import sys
import time
from unittest.mock import MagicMock, patch

import pytest

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import config
import monitors.health_watch as health_watch


def _stub_every_check(monkeypatch):
    """run_checks が呼ぶ check_* を全部「異常なし」に差し替える。

    Issue #837: 各テストが差し替えるチェックを名前で列挙していたため、後から増えた
    check_repo_behind_upstream(本物の git fetch)や check_recording_stalled が漏れていた。
    実行したチェックアウトが origin/master より遅れた瞬間(並行して PR がマージされた等)に
    「異常あり」となり、全件実行で稀に落ちていた。各テストはこの後で見たいチェックだけを上書きする。
    """
    for name in dir(health_watch):
        if name.startswith("check_") and callable(getattr(health_watch, name)):
            monkeypatch.setattr(health_watch, name, lambda *args, **kwargs: None)



@pytest.fixture(autouse=True)
def _isolate_result_state_file(monkeypatch, tmp_path):
    """`run_checks` はダッシュボード表示用の結果ファイルを書く。実際の LOG_DIR を汚さないよう一時ファイルへ向ける。"""
    monkeypatch.setattr(health_watch, "_result_state_path", lambda: str(tmp_path / ".health_watch_last_result"))

class TestFireInvestigateHook:
    def test_noop_when_hook_unset(self, monkeypatch):
        """既定(未設定)では何も起動しない = 従来挙動と完全に同一であること。"""
        monkeypatch.setattr(config, "HEALTH_WATCH_INVESTIGATE_HOOK", None, raising=False)
        with patch.object(health_watch.subprocess, "Popen") as popen:
            health_watch._fire_investigate_hook(["異常A"], datetime.datetime.now())
        popen.assert_not_called()

    def test_noop_with_error_log_when_hook_not_executable(self, tmp_path, monkeypatch):
        """パスが存在しない/実行権限がない場合はエラーログのみで起動しないこと。"""
        monkeypatch.setattr(
            config, "HEALTH_WATCH_INVESTIGATE_HOOK", str(tmp_path / "missing.sh"), raising=False
        )
        fake_logger = MagicMock()
        monkeypatch.setattr(health_watch, "logger", fake_logger)
        with patch.object(health_watch.subprocess, "Popen") as popen:
            health_watch._fire_investigate_hook(["異常A"], datetime.datetime.now())
        popen.assert_not_called()
        assert fake_logger.error.called

    def test_hook_launched_detached_with_summary_on_stdin(self, tmp_path, monkeypatch):
        hook = tmp_path / "hook.sh"
        hook.write_text("#!/bin/sh\ncat > /dev/null\n", encoding="utf-8")
        hook.chmod(hook.stat().st_mode | stat.S_IXUSR)
        monkeypatch.setattr(config, "HEALTH_WATCH_INVESTIGATE_HOOK", str(hook), raising=False)
        monkeypatch.setattr(config, "LOG_DIR", str(tmp_path), raising=False)

        fake_proc = MagicMock(pid=12345)
        with patch.object(health_watch.subprocess, "Popen", return_value=fake_proc) as popen:
            health_watch._fire_investigate_hook(
                ["ディスク使用率が 95.0% です", "NAS がマウントされていません"],
                datetime.datetime(2026, 1, 1, 12, 0, 0),
            )

        popen.assert_called_once()
        assert popen.call_args.args[0] == [str(hook)]
        # fire-and-forget: 層1終了後もフックが生きるようdetachされていること
        assert popen.call_args.kwargs["start_new_session"] is True
        # 異常サマリが標準入力へ書き込まれ、closeされていること(script側はcatで受ける)
        written = fake_proc.stdin.write.call_args.args[0].decode("utf-8")
        assert "ディスク使用率が 95.0% です" in written
        assert "NAS がマウントされていません" in written
        assert "2026-01-01T12:00:00" in written
        fake_proc.stdin.close.assert_called_once()

    def test_popen_failure_is_swallowed_with_error_log(self, tmp_path, monkeypatch):
        """フック起動の失敗が層1本体(検知・通知)を巻き込まないこと。"""
        hook = tmp_path / "hook.sh"
        hook.write_text("#!/bin/sh\n", encoding="utf-8")
        hook.chmod(hook.stat().st_mode | stat.S_IXUSR)
        monkeypatch.setattr(config, "HEALTH_WATCH_INVESTIGATE_HOOK", str(hook), raising=False)
        monkeypatch.setattr(config, "LOG_DIR", str(tmp_path), raising=False)
        fake_logger = MagicMock()
        monkeypatch.setattr(health_watch, "logger", fake_logger)

        with patch.object(
            health_watch.subprocess, "Popen", side_effect=OSError("spawn failed")
        ):
            # 例外が外へ漏れないこと
            health_watch._fire_investigate_hook(["異常A"], datetime.datetime.now())
        assert fake_logger.error.called


class TestInvestigateHookDedup:
    """Issue #1030: 同一の異常シグネチャでは、再通知(6時間ごと)のたびに調査フックを
    再起動しない。2026-10-23 に同一原因で 05:10 / 11:10 の2回起動していた。"""

    def _setup(self, tmp_path, monkeypatch):
        hook = tmp_path / "hook.sh"
        hook.write_text("#!/bin/sh\ncat > /dev/null\n", encoding="utf-8")
        hook.chmod(hook.stat().st_mode | stat.S_IXUSR)
        monkeypatch.setattr(config, "HEALTH_WATCH_INVESTIGATE_HOOK", str(hook), raising=False)
        monkeypatch.setattr(config, "LOG_DIR", str(tmp_path), raising=False)

    def _fire(self, anomalies, now):
        fake_proc = MagicMock(pid=1)
        with patch.object(health_watch.subprocess, "Popen", return_value=fake_proc) as popen:
            health_watch._fire_investigate_hook(anomalies, now)
        return popen

    def test_same_signature_within_cooldown_is_not_relaunched(self, tmp_path, monkeypatch):
        self._setup(tmp_path, monkeypatch)
        t0 = datetime.datetime(2026, 10, 23, 5, 10)
        first = self._fire(["アプリログにエラーがあります:\nnewface.log: 15件 (例: 2026-10-23 05:00:01 boom)"], t0)
        # 6時間後(再通知のタイミング)。件数と時刻だけが違う同じ異常
        second = self._fire(
            ["アプリログにエラーがあります:\nnewface.log: 21件 (例: 2026-10-23 11:00:02 boom)"],
            t0 + datetime.timedelta(hours=6),
        )
        assert first.call_count == 1
        assert second.call_count == 0

    def test_relaunched_after_cooldown(self, tmp_path, monkeypatch):
        self._setup(tmp_path, monkeypatch)
        t0 = datetime.datetime(2026, 10, 23, 5, 10)
        self._fire(["異常A"], t0)
        later = self._fire(
            ["異常A"],
            t0 + datetime.timedelta(seconds=health_watch.INVESTIGATE_COOLDOWN_SEC + 1),
        )
        assert later.call_count == 1

    def test_different_signature_is_launched(self, tmp_path, monkeypatch):
        self._setup(tmp_path, monkeypatch)
        t0 = datetime.datetime(2026, 10, 23, 5, 10)
        self._fire(["異常A"], t0)
        other = self._fire(["異常B"], t0 + datetime.timedelta(hours=1))
        assert other.call_count == 1

    def test_launch_failure_is_not_recorded_so_next_run_retries(self, tmp_path, monkeypatch):
        self._setup(tmp_path, monkeypatch)
        t0 = datetime.datetime(2026, 10, 23, 5, 10)
        with patch.object(health_watch.subprocess, "Popen", side_effect=OSError("spawn failed")):
            health_watch._fire_investigate_hook(["異常A"], t0)
        retry = self._fire(["異常A"], t0 + datetime.timedelta(minutes=5))
        assert retry.call_count == 1

    def test_corrupt_state_file_falls_back_to_launching(self, tmp_path, monkeypatch):
        self._setup(tmp_path, monkeypatch)
        (tmp_path / health_watch.INVESTIGATE_STATE_FILENAME).write_text("{broken", encoding="utf-8")
        popen = self._fire(["異常A"], datetime.datetime(2026, 10, 23, 5, 10))
        assert popen.call_count == 1


class TestCheckAppLogs:
    """check_app_logs のIssue #339層2調査で発覚した誤検知バグの回帰テスト。

    pip_install.log のように行に一切タイムスタンプが無いファイルは、
    LogAnalyzer._analyze_file 内で effective_dt が常に None になり、
    start_date によるフィルタが効かないため、ファイルの中身が更新されて
    いなくても毎回無条件に「新規エラー」として再カウントされてしまっていた。
    """

    def test_ignores_stale_file_with_no_timestamped_lines(self, tmp_path, monkeypatch):
        monkeypatch.setattr(config, "LOG_DIR", str(tmp_path))
        stale_log = tmp_path / "pip_install.log"
        stale_log.write_text(
            "ERROR: pip's dependency resolver does not currently take into account...\n"
        )
        # 「前回チェック以降」より古い更新日時にする(=中身は更新されていない)
        old_time = (datetime.datetime.now() - datetime.timedelta(hours=1)).timestamp()
        os.utime(stale_log, (old_time, old_time))

        since = datetime.datetime.now() - datetime.timedelta(minutes=30)
        result = health_watch.check_app_logs(since)

        assert result is None

    def test_still_detects_error_in_recently_updated_file_without_timestamps(self, tmp_path, monkeypatch):
        monkeypatch.setattr(config, "LOG_DIR", str(tmp_path))
        recent_log = tmp_path / "pip_install.log"
        recent_log.write_text("ERROR: something just failed\n")
        # ファイル自体は since より新しく更新されている
        recent_time = datetime.datetime.now().timestamp()
        os.utime(recent_log, (recent_time, recent_time))

        since = datetime.datetime.now() - datetime.timedelta(minutes=30)
        result = health_watch.check_app_logs(since)

        assert result is not None
        assert "pip_install.log" in result


class TestRunChecksHookGating:
    """run_checks内でのフック発火が通知抑制(_should_notify)と連動していること。"""

    def _patch_checks(self, monkeypatch, tmp_path, anomaly: bool):
        # 実コマンド依存のチェック群を決定的な結果に差し替える
        _stub_every_check(monkeypatch)
        monkeypatch.setattr(
            health_watch, "check_service_active",
            (lambda: "home_system.service が active ではありません") if anomaly else (lambda: None),
        )
        # 状態ファイルをテスト用ディレクトリへ隔離
        monkeypatch.setattr(health_watch, "MARKER_FILE", str(tmp_path / "marker"))
        monkeypatch.setattr(health_watch, "NOTIFY_STATE_FILE", str(tmp_path / "state"))
        monkeypatch.setattr(health_watch, "send_push", MagicMock(return_value=True))

    def test_hook_fires_on_new_anomaly_and_not_while_suppressed(self, tmp_path, monkeypatch):
        self._patch_checks(monkeypatch, tmp_path, anomaly=True)
        fire = MagicMock()
        monkeypatch.setattr(health_watch, "_fire_investigate_hook", fire)

        health_watch.run_checks()
        assert fire.call_count == 1  # 新規異常セット → 発火

        health_watch.run_checks()
        assert fire.call_count == 1  # 同一異常の継続 → 通知抑制と同様に発火しない

    def test_hook_not_fired_when_only_notify_only_anomalies(self, tmp_path, monkeypatch):
        """#1074: 遅れ・ドリフト類(repo_behind 等)だけなら通知は出すが層2は起動しない。"""
        self._patch_checks(monkeypatch, tmp_path, anomaly=False)
        monkeypatch.setattr(health_watch, "check_repo_behind_upstream", lambda: "実機のコードが 1 コミット遅れています")
        fire = MagicMock()
        monkeypatch.setattr(health_watch, "_fire_investigate_hook", fire)

        health_watch.run_checks()

        health_watch.send_push.assert_called_once()  # 通知は従来どおり
        fire.assert_not_called()

    def test_hook_receives_only_investigable_anomalies_when_mixed(self, tmp_path, monkeypatch):
        """#1074: 対象外と対象が混在する場合は、調査側へ渡すのは対象の異常だけ(通知は全部載る)。"""
        self._patch_checks(monkeypatch, tmp_path, anomaly=True)  # service は対象
        monkeypatch.setattr(health_watch, "check_repo_behind_upstream", lambda: "実機のコードが 1 コミット遅れています")
        fire = MagicMock()
        monkeypatch.setattr(health_watch, "_fire_investigate_hook", fire)

        health_watch.run_checks()

        fire.assert_called_once()
        passed = fire.call_args.args[0]
        assert passed == ["home_system.service が active ではありません"]
        pushed = health_watch.send_push.call_args.args[0][0]["text"]
        assert "遅れています" in pushed and "active ではありません" in pushed

    def test_every_notify_only_key_is_a_real_check_key(self):
        """#1074: キー名の typo で「対象外にしたつもりが起動する」を防ぐ。run_checks の checks に実在すること。"""
        import inspect
        source = inspect.getsource(health_watch.run_checks)
        for key in health_watch.INVESTIGATE_NOTIFY_ONLY_KEYS:
            assert f'("{key}",' in source, key

    def test_hook_does_not_fire_without_anomaly(self, tmp_path, monkeypatch):
        self._patch_checks(monkeypatch, tmp_path, anomaly=False)
        fire = MagicMock()
        monkeypatch.setattr(health_watch, "_fire_investigate_hook", fire)

        assert health_watch.run_checks() == 0
        fire.assert_not_called()


class TestCheckAppLogsIgnoresInvestigationHookOutput:
    """層2フック(claude_investigate.sh)の出力先 claude_investigate.log には調査結果として
    "ERROR"/"Traceback" 等の語が常に含まれる。これを check_app_logs が読むと、翌回の
    チェックで新規エラー扱い→再発報→フック再起動→さらに出力、の自己増殖ループになる。"""

    def test_claude_investigate_log_is_excluded(self, tmp_path, monkeypatch):
        monkeypatch.setattr(config, "LOG_DIR", str(tmp_path))
        hook_log = tmp_path / "claude_investigate.log"
        hook_log.write_text(
            f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} [INFO] hook: 調査結果\n"
            "Traceback (most recent call last):\n"
            "RuntimeError: ERROR found in home_system.log\n"
        )
        since = datetime.datetime.now() - datetime.timedelta(minutes=30)
        assert health_watch.check_app_logs(since) is None

    def test_other_logs_are_still_checked(self, tmp_path, monkeypatch):
        monkeypatch.setattr(config, "LOG_DIR", str(tmp_path))
        (tmp_path / "home_system.log").write_text(
            f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} [ERROR] quest_router: boom\n"
        )
        since = datetime.datetime.now() - datetime.timedelta(minutes=30)
        result = health_watch.check_app_logs(since)
        assert result is not None and "home_system.log" in result


class TestCheckDeployConfigDrift:
    """check_deploy_config_drift(チェック8: 実機構成ドリフト検知)のテスト。

    crontab -l / 実機側ファイル(/etc/...)は tmp_path 上の疑似ファイルと
    subprocess.run のモックで代替し、コメント・空行の無視、差分・未導入・未登録の
    報告、異常なし時の None を検証する。
    """

    REPO_CRONTAB = (
        "# ラズパイ一次ヘルスチェック\n"
        "10 * * * * /home/masahiro/develop/MY_HOME_SYSTEM/run_task.sh monitors/health_watch.py\n"
        "\n"
        "0 4 * * * /home/masahiro/develop/MY_HOME_SYSTEM/run_task.sh services/backup_service.py\n"
    )
    REPO_UNIT = "[Unit]\nDescription=My Home System Server\n\n[Service]\nExecStart=/x/start_all.sh\n"

    def _setup_repo(self, tmp_path, monkeypatch, crontab=None, unit=None, logrotate="/x/logs/*.log {\n  daily\n}\n"):
        repo_cron = tmp_path / "repo" / "deploy" / "cron" / "crontab"
        repo_cron.parent.mkdir(parents=True)
        repo_cron.write_text(crontab if crontab is not None else self.REPO_CRONTAB, encoding="utf-8")
        systemd_dir = tmp_path / "repo" / "MY_HOME_SYSTEM" / "deploy" / "systemd"
        systemd_dir.mkdir(parents=True)
        (systemd_dir / "home_system.service").write_text(unit if unit is not None else self.REPO_UNIT, encoding="utf-8")
        (systemd_dir / "README.md").write_text("# README\n", encoding="utf-8")
        logrotate_dir = tmp_path / "repo" / "MY_HOME_SYSTEM" / "deploy" / "logrotate"
        logrotate_dir.mkdir(parents=True)
        (logrotate_dir / "home_system").write_text(logrotate, encoding="utf-8")
        (logrotate_dir / "README.md").write_text("# README\n", encoding="utf-8")

        host_systemd = tmp_path / "host" / "systemd"
        host_logrotate = tmp_path / "host" / "logrotate.d"
        host_systemd.mkdir(parents=True)
        host_logrotate.mkdir(parents=True)

        monkeypatch.setattr(health_watch, "TRACKED_CRONTAB", str(repo_cron))
        monkeypatch.setattr(health_watch, "TRACKED_CONFIG_DIRS", [
            (str(systemd_dir), "*.service", str(host_systemd)),
            (str(logrotate_dir), "*", str(host_logrotate)),
        ])
        return host_systemd, host_logrotate

    @staticmethod
    def _mock_crontab(monkeypatch, stdout, returncode=0, stderr=""):
        def fake_run(cmd, **kwargs):
            assert cmd == ["crontab", "-l"]
            return MagicMock(returncode=returncode, stdout=stdout, stderr=stderr)
        monkeypatch.setattr(health_watch.subprocess, "run", fake_run)

    def test_no_drift_ignores_comments_and_blank_lines(self, tmp_path, monkeypatch):
        host_systemd, host_logrotate = self._setup_repo(tmp_path, monkeypatch)
        # crontab -e で付くヘッダ・コメント違い・空行の有無は差分とみなさない
        self._mock_crontab(monkeypatch,
            "# DO NOT EDIT THIS FILE - edit the master and reinstall.\n"
            "# (crontab installed on Mon Sep  7 10:00:00 2026)\n"
            "10 * * * * /home/masahiro/develop/MY_HOME_SYSTEM/run_task.sh monitors/health_watch.py\n"
            "0 4 * * * /home/masahiro/develop/MY_HOME_SYSTEM/run_task.sh services/backup_service.py   \n")
        (host_systemd / "home_system.service").write_text(
            "# installed 2026-09\n" + self.REPO_UNIT, encoding="utf-8")
        (host_logrotate / "home_system").write_text("/x/logs/*.log {\n  daily\n}\n", encoding="utf-8")

        assert health_watch.check_deploy_config_drift() is None

    def test_reports_crontab_job_difference(self, tmp_path, monkeypatch):
        host_systemd, host_logrotate = self._setup_repo(tmp_path, monkeypatch)
        self._mock_crontab(monkeypatch,
            "10 * * * * /home/masahiro/develop/MY_HOME_SYSTEM/run_task.sh monitors/health_watch.py\n"
            "0 5 * * * /home/masahiro/develop/MY_HOME_SYSTEM/run_task.sh services/backup_service.py\n")
        (host_systemd / "home_system.service").write_text(self.REPO_UNIT, encoding="utf-8")
        (host_logrotate / "home_system").write_text("/x/logs/*.log {\n  daily\n}\n", encoding="utf-8")

        result = health_watch.check_deploy_config_drift()

        assert result is not None
        assert "crontab: 差分 2行" in result
        assert "-0 4 * * *" in result and "+0 5 * * *" in result
        assert "home_system.service" not in result

    def test_reports_crontab_not_registered(self, tmp_path, monkeypatch):
        host_systemd, host_logrotate = self._setup_repo(tmp_path, monkeypatch)
        self._mock_crontab(monkeypatch, "", returncode=1, stderr="no crontab for masahiro\n")
        (host_systemd / "home_system.service").write_text(self.REPO_UNIT, encoding="utf-8")
        (host_logrotate / "home_system").write_text("/x/logs/*.log {\n  daily\n}\n", encoding="utf-8")

        result = health_watch.check_deploy_config_drift()

        assert result is not None
        assert "crontab: 実機に未登録です (no crontab for masahiro)" in result

    def test_reports_missing_and_differing_host_files(self, tmp_path, monkeypatch):
        host_systemd, host_logrotate = self._setup_repo(tmp_path, monkeypatch)
        self._mock_crontab(monkeypatch, self.REPO_CRONTAB)
        # systemd ユニットは未導入、logrotate は内容が異なる
        (host_logrotate / "home_system").write_text("/x/logs/*.log {\n  weekly\n}\n", encoding="utf-8")

        result = health_watch.check_deploy_config_drift()

        assert result is not None
        assert f"{host_systemd / 'home_system.service'}: 実機に未導入です" in result
        assert f"{host_logrotate / 'home_system'}: 差分 2行" in result
        # README は導入対象ではないため未導入として報告しない
        assert "README.md" not in result
        assert "crontab" not in result.replace("実機構成がリポジトリ", "")

    def test_diff_summary_is_truncated(self, tmp_path, monkeypatch):
        many_jobs = "".join(f"{i} * * * * /bin/job{i}\n" for i in range(10))
        host_systemd, host_logrotate = self._setup_repo(tmp_path, monkeypatch, crontab=many_jobs)
        self._mock_crontab(monkeypatch, "")  # 実機は空(登録はある)
        (host_systemd / "home_system.service").write_text(self.REPO_UNIT, encoding="utf-8")
        (host_logrotate / "home_system").write_text("/x/logs/*.log {\n  daily\n}\n", encoding="utf-8")

        result = health_watch.check_deploy_config_drift()

        assert "crontab: 差分 10行" in result
        assert "ほか7行" in result

    def test_skips_when_repo_crontab_absent(self, tmp_path, monkeypatch):
        """リポジトリ側に crontab が無い環境ではチェックを失敗させず、比較対象外にする。"""
        host_systemd, host_logrotate = self._setup_repo(tmp_path, monkeypatch)
        monkeypatch.setattr(health_watch, "TRACKED_CRONTAB", str(tmp_path / "missing"))
        monkeypatch.setattr(health_watch.subprocess, "run",
                            MagicMock(side_effect=AssertionError("crontab -l を呼んではいけない")))
        (host_systemd / "home_system.service").write_text(self.REPO_UNIT, encoding="utf-8")
        (host_logrotate / "home_system").write_text("/x/logs/*.log {\n  daily\n}\n", encoding="utf-8")

        assert health_watch.check_deploy_config_drift() is None

    def test_run_checks_includes_deploy_config_check(self, tmp_path, monkeypatch):
        """run_checks のチェック一覧に組み込まれ、異常時は通知本文に含まれること。"""
        _stub_every_check(monkeypatch)
        monkeypatch.setattr(config, "LOG_DIR", str(tmp_path))
        monkeypatch.setattr(health_watch, "MARKER_FILE", str(tmp_path / "marker"))
        monkeypatch.setattr(health_watch, "NOTIFY_STATE_FILE", str(tmp_path / "state"))
        for name in ("check_service_active", "check_api_responsive", "check_disk_usage", "check_memory_usage", "check_nas_mount"):
            monkeypatch.setattr(health_watch, name, lambda: None)
        monkeypatch.setattr(health_watch, "check_journal_errors", lambda since: None)
        monkeypatch.setattr(health_watch, "check_app_logs", lambda since: None)
        monkeypatch.setattr(health_watch, "check_deploy_config_drift",
                            lambda: "実機構成がリポジトリ(deploy/)と一致しません:\n  - crontab: 差分 1行 (x)")
        monkeypatch.setattr(config, "HEALTH_WATCH_INVESTIGATE_HOOK", None, raising=False)
        sent = []
        monkeypatch.setattr(health_watch, "send_push", lambda msgs, **kw: sent.append(msgs) or True)

        assert health_watch.run_checks() == 0
        assert sent and "crontab: 差分 1行" in sent[0][0]["text"]


class TestHealthWatchMainLock:
    """Issue #651: 毎時 cron 起動の多重起動防止(flock LOCK_NB)と、外部コマンドの timeout。"""

    def test_main_runs_checks_when_lock_is_free(self, tmp_path, monkeypatch):
        monkeypatch.setattr(health_watch, "LOCK_FILE", str(tmp_path / "hw.lock"))
        monkeypatch.setattr(health_watch, "run_checks", lambda: 0)
        assert health_watch.main() == 0

    def test_main_skips_when_previous_run_still_holds_lock(self, tmp_path, monkeypatch):
        import fcntl

        lock_path = tmp_path / "hw.lock"
        monkeypatch.setattr(health_watch, "LOCK_FILE", str(lock_path))
        called = []
        monkeypatch.setattr(health_watch, "run_checks", lambda: called.append(True) or 0)

        holder = os.open(str(lock_path), os.O_RDWR | os.O_CREAT, 0o644)
        try:
            fcntl.flock(holder, fcntl.LOCK_EX | fcntl.LOCK_NB)
            assert health_watch.main() == 0  # 前回実行中はスキップ(異常ではない)
            assert called == []
        finally:
            os.close(holder)

        # ロック解放後は実行される
        assert health_watch.main() == 0
        assert called == [True]

    def test_external_commands_have_timeout(self, monkeypatch):
        seen = []

        def fake_run(cmd, **kwargs):
            seen.append((cmd[0], kwargs.get("timeout")))
            return health_watch.subprocess.CompletedProcess(cmd, returncode=0, stdout="active\nMem: 1 1 1 1 1 1\n", stderr="")

        monkeypatch.setattr(health_watch.subprocess, "run", fake_run)
        health_watch.check_service_active()
        health_watch.check_journal_errors(datetime.datetime(2026, 9, 16, 0, 0, 0))
        try:
            health_watch.check_memory_usage()
        except Exception:
            pass  # 出力の解析はこのテストの対象外
        assert seen, "subprocess.run が呼ばれていない"
        assert all(timeout == health_watch.SUBPROCESS_TIMEOUT_SEC for _, timeout in seen), seen


class TestQuestMasterDrift:
    """Issue #700 チェック9: quest_data.QUESTS と実機DBの quest_master の乖離検知。

    2026-09-19の棚卸しで、退役済みクエスト6件が quest_master に残って移設先の
    すごろくステップ報酬と二重取得になっていた(かつコードにある id=1023 は
    DB未登録で遊べていなかった)。**検知のみで自動修正はしない**ことも含めて固定する。
    """

    @staticmethod
    def _patch_master_quests(monkeypatch, ids):
        fake = type("FakeQuestData", (), {"QUESTS": [{"id": i} for i in ids]})
        monkeypatch.setattr(health_watch, "quest_data", fake)

    @staticmethod
    def _seed_quest_master(quest_ids):
        from core.database import get_db_cursor

        with get_db_cursor(commit=True) as cur:
            for quest_id in quest_ids:
                cur.execute(
                    "INSERT INTO quest_master (quest_id, title, quest_type, exp_gain, gold_gain)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (quest_id, f"クエスト{quest_id}", "daily", 10, 5),
                )

    def test_returns_none_when_master_and_db_match(self, isolated_db, monkeypatch):
        self._patch_master_quests(monkeypatch, [1, 2, 3])
        self._seed_quest_master([1, 2, 3])
        assert health_watch.check_quest_master_drift() is None

    def test_reports_retired_quests_left_in_db(self, isolated_db, monkeypatch):
        self._patch_master_quests(monkeypatch, [1])
        self._seed_quest_master([1, 1100, 1105])

        result = health_watch.check_quest_master_drift()
        assert result is not None
        assert "2件" in result
        assert "1100" in result and "1105" in result

    def test_reports_quests_missing_from_db(self, isolated_db, monkeypatch):
        self._patch_master_quests(monkeypatch, [1, 1023])
        self._seed_quest_master([1])

        result = health_watch.check_quest_master_drift()
        assert result is not None
        assert "1023" in result
        assert "未登録" in result

    def test_reports_both_directions_at_once(self, isolated_db, monkeypatch):
        self._patch_master_quests(monkeypatch, [1, 1023])
        self._seed_quest_master([1, 1100])

        result = health_watch.check_quest_master_drift()
        assert result is not None
        assert "1100" in result and "1023" in result

    def test_empty_master_is_reported_without_listing_every_id(self, isolated_db, monkeypatch):
        """quest_data.py の読み込み失敗を「全件が退役済み」と誤報しないこと。"""
        self._patch_master_quests(monkeypatch, [])
        self._seed_quest_master([1, 2, 3])

        result = health_watch.check_quest_master_drift()
        assert result is not None
        assert "quest_data.QUESTS が空" in result

    def test_long_id_lists_are_truncated(self, isolated_db, monkeypatch):
        stale = list(range(100, 100 + health_watch.QUEST_ID_LIST_LIMIT + 3))
        self._patch_master_quests(monkeypatch, [1])
        self._seed_quest_master([1] + stale)

        result = health_watch.check_quest_master_drift()
        assert result is not None
        assert "ほか3件" in result

    def test_check_does_not_modify_the_database(self, isolated_db, monkeypatch):
        """検知のみ = 同期(DELETE/UPSERT)は行わないこと。書き込みはDB側(mode=ro)も拒否する。"""
        from core.database import get_db_cursor

        self._patch_master_quests(monkeypatch, [1])
        self._seed_quest_master([1, 9999])

        health_watch.check_quest_master_drift()

        with get_db_cursor() as cur:
            rows = {r["quest_id"] for r in cur.execute("SELECT quest_id FROM quest_master")}
        assert rows == {1, 9999}

    def test_missing_table_is_skipped_not_reported_as_anomaly(self, tmp_path, monkeypatch):
        """DB/テーブルがまだ無い環境では、毎時の異常通知にせずスキップすること。"""
        self._patch_master_quests(monkeypatch, [1])
        empty_db = tmp_path / "empty.db"
        empty_db.touch()
        monkeypatch.setattr(config, "SQLITE_DB_PATH", str(empty_db))

        assert health_watch.check_quest_master_drift() is None

    def test_drift_is_registered_as_a_health_check(self, monkeypatch, tmp_path):
        """run_checks のチェック一覧に組み込まれ、既存の通知経路へ載ること。"""
        _stub_every_check(monkeypatch)
        for name in (
            "check_service_active", "check_api_responsive", "check_disk_usage", "check_memory_usage",
            "check_nas_mount", "check_deploy_config_drift",
        ):
            monkeypatch.setattr(health_watch, name, lambda: None)
        monkeypatch.setattr(health_watch, "check_journal_errors", lambda since: None)
        monkeypatch.setattr(health_watch, "check_app_logs", lambda since: None)
        monkeypatch.setattr(
            health_watch, "check_quest_master_drift", lambda: "quest_master が一致しません"
        )
        monkeypatch.setattr(
            health_watch, "_read_marker",
            lambda: datetime.datetime.fromisoformat("2026-09-19T09:00:00"),
        )
        monkeypatch.setattr(health_watch, "_write_marker", lambda dt: None)
        monkeypatch.setattr(health_watch, "_should_notify", lambda keys, now, *a: True)
        monkeypatch.setattr(health_watch, "_fire_investigate_hook", lambda anomalies, now: None)

        sent = []

        def fake_send_push(messages, target=None, channel=None):
            sent.append((messages, target, channel))
            return True

        monkeypatch.setattr(health_watch, "send_push", fake_send_push)

        assert health_watch.run_checks() == 0
        assert sent, "異常が通知されていない"
        assert "quest_master が一致しません" in sent[0][0][0]["text"]
        assert (sent[0][1], sent[0][2]) == ("discord", "error")


class TestJournalStdioErrors:
    """2026-09-19: サービスの標準出力/標準エラー経由のエラーを journal から検知する。

    home_system.service を Type=simple(Issue #646)へ移行した後、未捕捉例外の
    トレースバックや basicConfig のままのライブラリログは journal にしか残らなくなった。
    journald はこれらを priority info で記録するため、従来の `-p err..emerg` では
    一切拾えていなかった(実機で `ERROR:zeep...` と `Traceback` が info で残っていた)。
    """

    SINCE = datetime.datetime.fromisoformat("2026-09-19T14:00:00")

    def _fake_journal(self, monkeypatch, *, err_priority="", stdio=""):
        calls = []

        def fake_run(cmd, **kwargs):
            calls.append(cmd)
            out = err_priority if "-p" in cmd else stdio
            return health_watch.subprocess.CompletedProcess(cmd, returncode=0, stdout=out, stderr="")

        monkeypatch.setattr(health_watch.subprocess, "run", fake_run)
        return calls

    def test_traceback_and_library_error_on_stderr_are_detected(self, monkeypatch):
        self._fake_journal(monkeypatch, stdio=(
            "INFO:     127.0.0.1:0 - \"GET /health HTTP/1.1\" 200 OK\n"
            "ERROR:zeep.xsd.types.simple:Error during xml -> python translation\n"
            "Traceback (most recent call last):\n"
            "  File \"/x/camera_monitor.py\", line 10, in <module>\n"
            "RuntimeError: boom\n"
        ))
        result = health_watch.check_journal_errors(self.SINCE)
        assert result is not None
        assert "標準出力/標準エラー" in result
        assert "RuntimeError: boom" in result

    def test_core_logger_lines_are_left_to_check_app_logs(self, monkeypatch):
        # core.logger の書式の行は logs/*.log にも出るため、journal 側では数えない(二重計上防止)
        self._fake_journal(monkeypatch, stdio=(
            "2026-09-19 14:10:00 [ERROR] newface_monitor: Failed to load data\n"
            "2026-09-19 14:10:01 [WARNING] camera: PullMessages failed: Unknown error\n"
        ))
        assert health_watch.check_journal_errors(self.SINCE) is None

    def test_warnings_and_access_logs_are_not_errors(self, monkeypatch):
        self._fake_journal(monkeypatch, stdio=(
            "INFO:     127.0.0.1:0 - \"GET /api/quest/data HTTP/1.1\" 200 OK\n"
            "WARNING:  Invalid HTTP request received.\n"
            "/x/site-packages/y.py:1: DeprecationWarning: something\n"
        ))
        assert health_watch.check_journal_errors(self.SINCE) is None

    def test_systemd_err_priority_is_still_reported(self, monkeypatch):
        self._fake_journal(monkeypatch, err_priority=(
            "Sep 19 14:05:00 raspberrypi systemd[1]: home_system.service: Main process exited, "
            "code=exited, status=1/FAILURE\n"
        ))
        result = health_watch.check_journal_errors(self.SINCE)
        assert result is not None and "err 以上" in result

    def test_both_queries_use_the_same_since_and_timeout(self, monkeypatch):
        calls = self._fake_journal(monkeypatch)
        assert health_watch.check_journal_errors(self.SINCE) is None
        assert len(calls) == 2
        for cmd in calls:
            assert cmd[cmd.index("--since") + 1] == "2026-09-19 14:00:00"
            assert cmd[cmd.index("-u") + 1] == health_watch.WATCH_SERVICE_NAME


class TestCheckApiResponsive:
    """Issue #735 (AUDIT-005): チェック2(HTTPプローブ)。

    systemctl / pgrep ベースの監視では見分けられない「プロセスは生きているが
    全APIが500」を検知するため、health_watch から実際にHTTPを投げる。
    """

    def _responses(self, monkeypatch, handler):
        monkeypatch.setattr(config, "HEALTH_WATCH_PROBE_BASE_URL", "http://127.0.0.1:8000", raising=False)
        monkeypatch.setattr(config, "HEALTH_WATCH_PROBE_TIMEOUT_SEC", 1, raising=False)
        monkeypatch.setattr(config, "HEALTH_WATCH_PROBE_DB_TIMEOUT_SEC", 1, raising=False)
        monkeypatch.setattr(health_watch.requests, "get", handler)

    def test_returns_none_when_both_probes_return_200(self, monkeypatch):
        called = []

        def fake_get(url, timeout=None):
            called.append((url, timeout))
            return MagicMock(status_code=200, text="{}")

        self._responses(monkeypatch, fake_get)
        assert health_watch.check_api_responsive() is None
        assert [url for url, _ in called] == [
            "http://127.0.0.1:8000/health",
            "http://127.0.0.1:8000/api/quest/data",
        ]

    def test_detects_503_readiness_from_health(self, monkeypatch):
        """マイグレーション失敗時に /health が返す 503 を異常として拾うこと。"""
        def fake_get(url, timeout=None):
            return MagicMock(status_code=503, text='{"status": "unhealthy", "reason": "migration_failed"}')

        self._responses(monkeypatch, fake_get)
        result = health_watch.check_api_responsive()
        assert result is not None
        assert "/health" in result and "503" in result and "migration_failed" in result

    def test_detects_db_path_failure_even_when_health_is_ok(self, monkeypatch):
        """/health は DB を触らないため、DB まで到達する経路も別に確認すること。"""
        def fake_get(url, timeout=None):
            if url.endswith("/health"):
                return MagicMock(status_code=200, text="{}")
            return MagicMock(status_code=500, text="Internal Server Error")

        self._responses(monkeypatch, fake_get)
        result = health_watch.check_api_responsive()
        assert result is not None
        assert "/api/quest/data" in result and "500" in result

    def test_connection_error_is_reported_not_raised(self, monkeypatch):
        """接続不能(サーバー停止・ポート未 listen)は例外ではなく異常文字列で返すこと
        (例外にすると run_checks が internal_errors 扱いにして通知本文へ載らない)。"""
        def fake_get(url, timeout=None):
            raise health_watch.requests.exceptions.ConnectionError("refused")

        self._responses(monkeypatch, fake_get)
        result = health_watch.check_api_responsive()
        assert result is not None
        assert "ConnectionError" in result

    def test_registered_in_run_checks(self, monkeypatch, tmp_path):
        """run_checks のチェック一覧に組み込まれ、既存の通知経路へ載ること。"""
        _stub_every_check(monkeypatch)
        for name in (
            "check_service_active", "check_disk_usage", "check_memory_usage",
            "check_nas_mount", "check_deploy_config_drift", "check_quest_master_drift",
            "check_recording_stalled",
        ):
            monkeypatch.setattr(health_watch, name, lambda: None)
        monkeypatch.setattr(health_watch, "check_journal_errors", lambda since: None)
        monkeypatch.setattr(health_watch, "check_app_logs", lambda since: None)
        monkeypatch.setattr(
            health_watch, "check_api_responsive", lambda: "GET /health が 503 を返しました"
        )
        monkeypatch.setattr(health_watch, "MARKER_FILE", str(tmp_path / "marker"))
        monkeypatch.setattr(health_watch, "NOTIFY_STATE_FILE", str(tmp_path / "state"))
        monkeypatch.setattr(health_watch, "_should_notify", lambda keys, now, *a: True)
        monkeypatch.setattr(health_watch, "_fire_investigate_hook", lambda anomalies, now: None)

        sent = []
        monkeypatch.setattr(
            health_watch, "send_push", lambda messages, **kw: sent.append(messages) or True
        )

        assert health_watch.run_checks() == 0
        assert sent, "異常が通知されていない"
        assert "GET /health が 503 を返しました" in sent[0][0]["text"]


class TestCheckRecordingStalled:
    """常時録画の停止検知(チェック10)。録画ファイル名の時刻で判定する。"""

    NOW = "2026-09-19 21:00:00+09:00"

    def _setup(self, tmp_path, monkeypatch, cameras):
        monkeypatch.setattr(config, "NVR_RECORD_DIR", str(tmp_path))
        monkeypatch.setattr(config, "CAMERAS", cameras)
        monkeypatch.setattr(health_watch.os.path, "ismount", lambda path: True)
        for cam in cameras:
            (tmp_path / (cam.get("nas_folder") or cam["name"])).mkdir()

    def _touch(self, tmp_path, folder, name):
        (tmp_path / folder / name).write_bytes(b"")

    def test_recent_segments_are_healthy(self, tmp_path, monkeypatch):
        from freezegun import freeze_time
        self._setup(tmp_path, monkeypatch, [
            {"name": "玄関", "nas_folder": "entrance"},
            {"name": "庭", "nas_folder": "garden"},
        ])
        self._touch(tmp_path, "entrance", "20260919_205104.mp4")
        self._touch(tmp_path, "garden", "20260919_204330.mp4")
        with freeze_time(self.NOW):
            assert health_watch.check_recording_stalled() is None

    def test_reports_camera_whose_latest_segment_is_old(self, tmp_path, monkeypatch):
        from freezegun import freeze_time
        self._setup(tmp_path, monkeypatch, [
            {"name": "玄関", "nas_folder": "entrance"},
            {"name": "庭", "nas_folder": "garden"},
        ])
        self._touch(tmp_path, "entrance", "20260919_205104.mp4")
        self._touch(tmp_path, "garden", "20260919_180000.mp4")
        self._touch(tmp_path, "garden", "20260919_174000.mp4")
        with freeze_time(self.NOW):
            result = health_watch.check_recording_stalled()
        assert result is not None
        assert "庭(garden)" in result and "09/19 18:00" in result and "180分前" in result
        assert "玄関" not in result

    def test_unreadable_nas_is_not_reported_as_stalled(self, tmp_path, monkeypatch):
        """Issue #1194: NAS が応答せず一覧が読めないのを「録画ファイルがありません」にしない。"""
        self._setup(tmp_path, monkeypatch, [
            {"name": "玄関", "nas_folder": "entrance"},
            {"name": "庭", "nas_folder": "garden"},
        ])

        def _raise(path):
            raise OSError(112, "Host is down")

        monkeypatch.setattr(health_watch.recording_status_service.os, "listdir", _raise)
        result = health_watch.check_recording_stalled()
        assert result is not None
        assert "確認できません" in result and "玄関(entrance)、庭(garden)" in result
        assert "止まっている可能性" not in result and "ありません" not in result

    def test_reports_camera_without_any_recent_file(self, tmp_path, monkeypatch):
        from freezegun import freeze_time
        self._setup(tmp_path, monkeypatch, [{"name": "駐車場", "nas_folder": "parking"}])
        self._touch(tmp_path, "parking", "20260915_120000.mp4")
        with freeze_time(self.NOW):
            result = health_watch.check_recording_stalled()
        assert result is not None and "駐車場(parking)" in result and "ありません" in result

    def test_reports_flapping_camera_with_many_short_segments(self, tmp_path, monkeypatch):
        """Issue #894: 接続が断続的に切れ、短いセグメントが大量に作られる状態を検知する。"""
        from freezegun import freeze_time
        self._setup(tmp_path, monkeypatch, [
            {"name": "玄関", "nas_folder": "entrance"},
            {"name": "駐車場", "nas_folder": "parking"},
        ])
        for i in range(12):  # 正常: 10分ごと(120分で12本)
            self._touch(tmp_path, "entrance", f"20260919_{19 + (i * 10 + 5) // 60:02d}{(i * 10 + 5) % 60:02d}00.mp4")
        for i in range(20):  # フラッピング: 6分ごと
            m = 1 + i * 6
            self._touch(tmp_path, "parking", f"20260919_{19 + m // 60:02d}{m % 60:02d}00.mp4")
        with freeze_time(self.NOW):
            result = health_watch.check_recording_stalled()
        assert result is not None
        assert "駐車場(parking)" in result and "20本に分割" in result
        assert "玄関" not in result

    def test_previous_day_file_counts_just_after_midnight(self, tmp_path, monkeypatch):
        from freezegun import freeze_time
        self._setup(tmp_path, monkeypatch, [{"name": "玄関", "nas_folder": "entrance"}])
        self._touch(tmp_path, "entrance", "20260919_235500.mp4")
        with freeze_time("2026-09-20 00:05:00+09:00"):
            assert health_watch.check_recording_stalled() is None

    def test_falls_back_to_name_and_skips_disabled_camera(self, tmp_path, monkeypatch):
        from freezegun import freeze_time
        self._setup(tmp_path, monkeypatch, [
            {"name": "entrance"},
            {"name": "retired", "enabled": False},
        ])
        self._touch(tmp_path, "entrance", "20260919_205104.mp4")
        with freeze_time(self.NOW):
            assert health_watch.check_recording_stalled() is None

    def test_skipped_when_nas_not_mounted(self, tmp_path, monkeypatch):
        self._setup(tmp_path, monkeypatch, [{"name": "玄関", "nas_folder": "entrance"}])
        monkeypatch.setattr(health_watch.os.path, "ismount", lambda path: False)
        assert health_watch.check_recording_stalled() is None

    def test_registered_as_a_health_check(self, monkeypatch):
        """run_checks のチェック一覧に 'recording' として組み込まれていること。"""
        for name in (
            "check_service_active", "check_disk_usage", "check_memory_usage",
            "check_nas_mount", "check_deploy_config_drift", "check_quest_master_drift",
            "check_api_responsive", "check_orphaned_rows", "check_repo_behind_upstream",
            "check_service_running_stale_code", "check_python_version_drift",
        ):
            monkeypatch.setattr(health_watch, name, lambda: None)
        monkeypatch.setattr(health_watch, "check_journal_errors", lambda since: None)
        monkeypatch.setattr(health_watch, "check_app_logs", lambda since: None)
        monkeypatch.setattr(health_watch, "check_recording_stalled", lambda: "常時録画が止まっている可能性があります")
        monkeypatch.setattr(
            health_watch, "_read_marker",
            lambda: datetime.datetime.fromisoformat("2026-09-19T09:00:00"),
        )
        monkeypatch.setattr(health_watch, "_write_marker", lambda dt: None)
        keys_seen = []
        monkeypatch.setattr(health_watch, "_should_notify", lambda keys, now, *a: keys_seen.extend(keys) or True)
        monkeypatch.setattr(health_watch, "_fire_investigate_hook", lambda anomalies, now: None)
        sent = []
        monkeypatch.setattr(
            health_watch, "send_push",
            lambda messages, target=None, channel=None: sent.append(messages) or True,
        )

        health_watch.run_checks()

        assert keys_seen == ["recording"]
        assert "常時録画が止まっている" in sent[0][0]["text"]


class TestCheckRepoBehindUpstream:
    """チェック12: 実機のチェックアウトが upstream より遅れていないか (Issue #783)。

    実際に git を叩くとネットワーク・リポジトリ状態に依存するため、
    `_git` ヘルパを差し替えて各サブコマンドの応答を組み立てる。
    """

    @staticmethod
    def _fake_git(responses):
        """サブコマンド名 -> CompletedProcess を返す _git の代用を作る。"""
        def _run(*args, timeout=None):
            key = args[0]
            if key == "diff" and "diff" not in responses:
                # 差分を取れない場合は安全側(通知する)に倒す仕様なので、未指定は失敗扱いにする
                return subprocess.CompletedProcess(args=["git"], returncode=1, stdout="", stderr="")
            result = responses[key]
            if isinstance(result, Exception):
                raise result
            return result
        return _run

    @staticmethod
    def _ok(stdout=""):
        return subprocess.CompletedProcess(args=["git"], returncode=0, stdout=stdout, stderr="")

    @staticmethod
    def _ng(stderr="error"):
        return subprocess.CompletedProcess(args=["git"], returncode=1, stdout="", stderr=stderr)

    def test_reports_when_behind(self, monkeypatch):
        """遅れているときは件数・コミット・復旧手順を含むメッセージを返す。"""
        monkeypatch.setattr(health_watch, "_git", self._fake_git({
            "rev-parse": self._ok("master\n"),
            "fetch": self._ok(),
            "rev-list": self._ok("5\n"),
            "log": self._ok("aaaaaaa 修正A\nbbbbbbb 修正B\nccccccc 修正C\n"),
        }))
        msg = health_watch.check_repo_behind_upstream()
        assert msg is not None
        assert "origin/master より 5 コミット遅れています" in msg
        assert "修正A" in msg
        # 表示上限(DIFF_LINES_LIMIT)を超えた分は畳んで件数だけ示す
        assert "ほか2件" in msg
        assert "systemctl restart home_system.service" in msg

    def test_ignored_when_only_ci_and_docs_changed(self, monkeypatch):
        """遅れたコミットが .github/ と docs/ だけなら実機に影響しないので異常にしない。"""
        monkeypatch.setattr(health_watch, "_git", self._fake_git({
            "rev-parse": self._ok("master\n"),
            "fetch": self._ok(),
            "rev-list": self._ok("1\n"),
            "diff": self._ok(".github/workflows/test.yml\ndocs/specifications/x.md\n"),
        }))
        assert health_watch.check_repo_behind_upstream() is None

    def test_reported_when_runtime_file_also_changed(self, monkeypatch):
        monkeypatch.setattr(health_watch, "_git", self._fake_git({
            "rev-parse": self._ok("master\n"),
            "fetch": self._ok(),
            "rev-list": self._ok("2\n"),
            "diff": self._ok(".github/workflows/test.yml\nMY_HOME_SYSTEM/config.py\n"),
            "log": self._ok("aaaaaaa 修正A\n"),
        }))
        assert health_watch.check_repo_behind_upstream() is not None

    def test_returns_none_when_up_to_date(self, monkeypatch):
        monkeypatch.setattr(health_watch, "_git", self._fake_git({
            "rev-parse": self._ok("master\n"),
            "fetch": self._ok(),
            "rev-list": self._ok("0\n"),
        }))
        assert health_watch.check_repo_behind_upstream() is None

    def test_skipped_when_branch_unknown(self, monkeypatch):
        """現在のブランチを取れないとき(git の異常等)は異常にしない。"""
        monkeypatch.setattr(health_watch, "_git", self._fake_git({"rev-parse": self._ng()}))
        assert health_watch.check_repo_behind_upstream() is None

    def test_reports_when_on_work_branch_without_touching_network(self, monkeypatch):
        """master 以外(作業用ブランチ)を向いていれば、追跡先の有無・ネットワークに依らず通知する。"""
        monkeypatch.setattr(health_watch, "_git", self._fake_git({
            "rev-parse": self._ok("docs/discord-audit-recheck-997\n"),
        }))  # fetch 等が呼ばれると KeyError になる
        msg = health_watch.check_repo_behind_upstream()
        assert msg is not None
        assert "master ではなく 'docs/discord-audit-recheck-997'" in msg
        assert "git checkout master" in msg

    def test_reports_when_detached_head(self, monkeypatch):
        monkeypatch.setattr(health_watch, "_git", self._fake_git({"rev-parse": self._ok("HEAD\n")}))
        msg = health_watch.check_repo_behind_upstream()
        assert msg is not None and "detached HEAD" in msg

    def test_skipped_when_fetch_fails(self, monkeypatch):
        """ネットワーク不通では異常にしない(毎時cronで鳴り続けるのを避ける)。"""
        monkeypatch.setattr(health_watch, "_git", self._fake_git({
            "rev-parse": self._ok("master\n"),
            "fetch": self._ng("Could not resolve host: github.com"),
        }))
        assert health_watch.check_repo_behind_upstream() is None

    def test_skipped_when_fetch_times_out(self, monkeypatch):
        """fetch のタイムアウトは例外を投げずスキップする。"""
        monkeypatch.setattr(health_watch, "_git", self._fake_git({
            "rev-parse": self._ok("master\n"),
            "fetch": subprocess.TimeoutExpired(cmd="git fetch", timeout=20),
        }))
        assert health_watch.check_repo_behind_upstream() is None

    def test_skipped_when_count_is_not_a_number(self, monkeypatch):
        monkeypatch.setattr(health_watch, "_git", self._fake_git({
            "rev-parse": self._ok("master\n"),
            "fetch": self._ok(),
            "rev-list": self._ok("not-a-number\n"),
        }))
        assert health_watch.check_repo_behind_upstream() is None

    def test_registered_as_a_health_check(self, monkeypatch):
        """run_checks のチェック一覧に 'repo_behind' として組み込まれていること。"""
        for name in (
            "check_service_active", "check_disk_usage", "check_memory_usage",
            "check_nas_mount", "check_deploy_config_drift", "check_quest_master_drift",
            "check_api_responsive", "check_recording_stalled", "check_orphaned_rows",
            "check_service_running_stale_code", "check_python_version_drift",
        ):
            monkeypatch.setattr(health_watch, name, lambda: None)
        monkeypatch.setattr(health_watch, "check_journal_errors", lambda since: None)
        monkeypatch.setattr(health_watch, "check_app_logs", lambda since: None)
        monkeypatch.setattr(
            health_watch, "check_repo_behind_upstream",
            lambda: "実機のコードが origin/master より 5 コミット遅れています",
        )
        monkeypatch.setattr(
            health_watch, "_read_marker",
            lambda: datetime.datetime.fromisoformat("2026-09-20T09:00:00"),
        )
        monkeypatch.setattr(health_watch, "_write_marker", lambda dt: None)
        keys_seen = []
        monkeypatch.setattr(health_watch, "_should_notify", lambda keys, now, *a: keys_seen.extend(keys) or True)
        monkeypatch.setattr(health_watch, "_fire_investigate_hook", lambda anomalies, now: None)
        sent = []
        monkeypatch.setattr(
            health_watch, "send_push",
            lambda messages, target=None, channel=None: sent.append(messages) or True,
        )

        health_watch.run_checks()

        assert keys_seen == ["repo_behind"]
        assert "コミット遅れています" in sent[0][0]["text"]


class TestPingDeadmanSwitch:
    """層3(Issue #775): 外部デッドマンスイッチへのハートビート送信。"""

    def test_noop_when_url_unset(self, monkeypatch):
        monkeypatch.setattr(config, "HEALTH_WATCH_DEADMAN_PING_URL", "", raising=False)
        with patch.object(health_watch.requests, "get") as get:
            health_watch._ping_deadman_switch(ok=True)
        get.assert_not_called()

    def test_pings_plain_url_on_success(self, monkeypatch):
        monkeypatch.setattr(
            config, "HEALTH_WATCH_DEADMAN_PING_URL", "https://hc-ping.com/abc123", raising=False
        )
        monkeypatch.setattr(config, "HEALTH_WATCH_DEADMAN_PING_TIMEOUT_SEC", 7, raising=False)
        with patch.object(health_watch.requests, "get") as get:
            health_watch._ping_deadman_switch(ok=True)
        get.assert_called_once_with("https://hc-ping.com/abc123", timeout=7)

    def test_pings_fail_suffix_when_not_ok(self, monkeypatch):
        monkeypatch.setattr(
            config, "HEALTH_WATCH_DEADMAN_PING_URL", "https://hc-ping.com/abc123", raising=False
        )
        with patch.object(health_watch.requests, "get") as get:
            health_watch._ping_deadman_switch(ok=False)
        get.assert_called_once_with("https://hc-ping.com/abc123/fail", timeout=10)

    def test_network_failure_is_swallowed_with_warning_log(self, monkeypatch):
        """外部サービスへ到達できなくても例外を外へ漏らさないこと
        (health_watch自体の異常検知・通知フロー・終了コードを巻き込まない)。"""
        monkeypatch.setattr(
            config, "HEALTH_WATCH_DEADMAN_PING_URL", "https://hc-ping.com/abc123", raising=False
        )
        fake_logger = MagicMock()
        monkeypatch.setattr(health_watch, "logger", fake_logger)
        with patch.object(
            health_watch.requests, "get",
            side_effect=health_watch.requests.exceptions.ConnectionError("unreachable"),
        ):
            health_watch._ping_deadman_switch(ok=True)  # 例外が外へ漏れないこと
        assert fake_logger.warning.called

    def test_run_checks_pings_success_even_with_anomalies(self, tmp_path, monkeypatch):
        """アプリ側の異常検知(anomalies)はDiscord通知が担う別の信号のため、
        internal_errorsが無ければcron完走の成功ping(ok=True)を送ること。"""
        _stub_every_check(monkeypatch)
        monkeypatch.setattr(
            health_watch, "check_service_active",
            lambda: "home_system.service が active ではありません",
        )
        monkeypatch.setattr(health_watch, "MARKER_FILE", str(tmp_path / "marker"))
        monkeypatch.setattr(health_watch, "NOTIFY_STATE_FILE", str(tmp_path / "state"))
        monkeypatch.setattr(health_watch, "send_push", MagicMock(return_value=True))
        monkeypatch.setattr(health_watch, "_fire_investigate_hook", MagicMock())

        ping = MagicMock()
        monkeypatch.setattr(health_watch, "_ping_deadman_switch", ping)

        health_watch.run_checks()

        ping.assert_called_once_with(ok=True)

    def test_run_checks_pings_failure_when_a_check_raises(self, tmp_path, monkeypatch):
        """チェック関数自体が例外を送出した(internal_errors)場合はok=Falseで送ること。"""
        _stub_every_check(monkeypatch)

        def _boom():
            raise RuntimeError("boom")

        monkeypatch.setattr(health_watch, "check_service_active", _boom)
        monkeypatch.setattr(health_watch, "MARKER_FILE", str(tmp_path / "marker"))
        monkeypatch.setattr(health_watch, "NOTIFY_STATE_FILE", str(tmp_path / "state"))
        monkeypatch.setattr(health_watch, "send_push", MagicMock(return_value=True))

        ping = MagicMock()
        monkeypatch.setattr(health_watch, "_ping_deadman_switch", ping)

        health_watch.run_checks()

        ping.assert_called_once_with(ok=False)


class TestCheckServiceRunningStaleCode:
    """チェック13: 稼働中プロセスが起動後に更新されたコードを読み込めていないか。

    2026-10-08「土日の宿題」が木曜にも表示された事故(#905 のマージ後にサービスが
    再起動されず旧コードのまま稼働)の再発防止。systemctl / ps / git は差し替える。
    """

    START = datetime.datetime(2026, 10, 4, 19, 49, 32, tzinfo=health_watch.JST)

    @staticmethod
    def _repo(tmp_path, monkeypatch, files):
        """files: {相対パス: mtime(datetime)} を tmp_path に作り、_git の ls-files を差し替える。"""
        for rel, mtime in files.items():
            path = tmp_path / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x = 1\n", encoding="utf-8")
            ts = mtime.timestamp()
            os.utime(path, (ts, ts))
        monkeypatch.setattr(health_watch, "REPO_ROOT", str(tmp_path))
        listed = "\0".join(files) + "\0"
        monkeypatch.setattr(
            health_watch, "_git",
            lambda *a, **k: subprocess.CompletedProcess(args=["git"], returncode=0, stdout=listed, stderr=""),
        )

    def _started(self, monkeypatch, started):
        monkeypatch.setattr(health_watch, "_service_process_start_time", lambda now: started)

    def test_reports_files_updated_after_process_start(self, tmp_path, monkeypatch):
        self._repo(tmp_path, monkeypatch, {
            "MY_HOME_SYSTEM/services/quest/quest_service.py": datetime.datetime(2026, 10, 5, 18, 28, tzinfo=health_watch.JST),
            "MY_HOME_SYSTEM/config.py": datetime.datetime(2026, 10, 1, 9, 0, tzinfo=health_watch.JST),
        })
        self._started(monkeypatch, self.START)
        msg = health_watch.check_service_running_stale_code()
        assert msg is not None
        assert "古いコードで稼働中" in msg
        assert "quest_service.py" in msg
        assert "config.py" not in msg  # 起動前に更新済みのファイルは載せない
        assert "10/04 19:49" in msg
        assert "systemctl restart home_system.service" in msg

    def test_returns_none_when_all_files_older_than_start(self, tmp_path, monkeypatch):
        self._repo(tmp_path, monkeypatch, {"MY_HOME_SYSTEM/config.py": datetime.datetime(2026, 10, 1, 9, 0, tzinfo=health_watch.JST)})
        self._started(monkeypatch, self.START)
        assert health_watch.check_service_running_stale_code() is None

    def test_grace_period_absorbs_edits_right_around_start(self, tmp_path, monkeypatch):
        just_after = self.START + datetime.timedelta(seconds=health_watch.STALE_CODE_GRACE_SEC - 1)
        self._repo(tmp_path, monkeypatch, {"MY_HOME_SYSTEM/config.py": just_after})
        self._started(monkeypatch, self.START)
        assert health_watch.check_service_running_stale_code() is None

    def test_folds_files_beyond_the_display_limit(self, tmp_path, monkeypatch):
        later = datetime.datetime(2026, 10, 6, 12, 0, tzinfo=health_watch.JST)
        names = [f"MY_HOME_SYSTEM/m{i}.py" for i in range(health_watch.STALE_CODE_FILE_LIMIT + 2)]
        self._repo(tmp_path, monkeypatch, {n: later for n in names})
        self._started(monkeypatch, self.START)
        assert "ほか2件" in health_watch.check_service_running_stale_code()

    def test_skipped_while_dashboard_deploy_in_progress(self, tmp_path, monkeypatch):
        """更新(取り込み→再起動)の最中は、取り込み済み・未再起動の一瞬を異常にしない(2026-10-31 15:10)。"""
        later = datetime.datetime(2026, 10, 6, 12, 0, tzinfo=health_watch.JST)
        self._repo(tmp_path, monkeypatch, {"MY_HOME_SYSTEM/config.py": later})
        self._started(monkeypatch, self.START)
        state = tmp_path / "deploy_state.json"
        state.write_text('{"phase": "running"}', encoding="utf-8")
        monkeypatch.setattr(health_watch, "DEPLOY_STATE_FILE", str(state))
        assert health_watch.check_service_running_stale_code() is None

    def test_stale_deploy_state_does_not_suppress_detection(self, tmp_path, monkeypatch):
        """中断で取り残された古い「実行中」状態では、検知を止めない。"""
        later = datetime.datetime(2026, 10, 6, 12, 0, tzinfo=health_watch.JST)
        self._repo(tmp_path, monkeypatch, {"MY_HOME_SYSTEM/config.py": later})
        self._started(monkeypatch, self.START)
        state = tmp_path / "deploy_state.json"
        state.write_text('{"phase": "restarting"}', encoding="utf-8")
        old = datetime.datetime.now().timestamp() - health_watch.DEPLOY_IN_PROGRESS_MAX_AGE_SEC - 10
        os.utime(state, (old, old))
        monkeypatch.setattr(health_watch, "DEPLOY_STATE_FILE", str(state))
        assert health_watch.check_service_running_stale_code() is not None

    def test_skipped_when_process_start_unknown(self, monkeypatch):
        """サービスが止まっている等で起動時刻が取れない場合は異常にしない(inactive はチェック1の担当)。"""
        self._started(monkeypatch, None)
        monkeypatch.setattr(health_watch, "_git", lambda *a, **k: pytest.fail("git を呼んではいけない"))
        assert health_watch.check_service_running_stale_code() is None

    def test_skipped_when_git_ls_files_fails(self, monkeypatch):
        self._started(monkeypatch, self.START)
        monkeypatch.setattr(
            health_watch, "_git",
            lambda *a, **k: subprocess.CompletedProcess(args=["git"], returncode=1, stdout="", stderr="not a git repo"),
        )
        assert health_watch.check_service_running_stale_code() is None

    def test_process_start_time_derived_from_etimes(self, monkeypatch):
        calls = iter([
            subprocess.CompletedProcess(args=["systemctl"], returncode=0, stdout="1234\n", stderr=""),
            subprocess.CompletedProcess(args=["ps"], returncode=0, stdout="  3600\n", stderr=""),
        ])
        monkeypatch.setattr(health_watch.subprocess, "run", lambda *a, **k: next(calls))
        now = datetime.datetime(2026, 10, 8, 21, 0, 0, tzinfo=health_watch.JST)
        assert health_watch._service_process_start_time(now) == datetime.datetime(2026, 10, 8, 20, 0, 0, tzinfo=health_watch.JST)

    @pytest.mark.parametrize("pid_out", ["0\n", "\n", "abc\n"])
    def test_process_start_time_none_without_main_pid(self, monkeypatch, pid_out):
        monkeypatch.setattr(
            health_watch.subprocess, "run",
            lambda *a, **k: subprocess.CompletedProcess(args=["systemctl"], returncode=0, stdout=pid_out, stderr=""),
        )
        assert health_watch._service_process_start_time(datetime.datetime.now(health_watch.JST)) is None

    def test_registered_as_a_health_check(self, monkeypatch):
        _stub_every_check(monkeypatch)
        monkeypatch.setattr(health_watch, "check_service_running_stale_code", lambda: "古いコードで稼働中")
        monkeypatch.setattr(
            health_watch, "_read_marker",
            lambda: datetime.datetime.fromisoformat("2026-10-08T09:00:00"),
        )
        monkeypatch.setattr(health_watch, "_write_marker", lambda dt: None)
        keys_seen = []
        monkeypatch.setattr(health_watch, "_should_notify", lambda keys, now, *a: keys_seen.extend(keys) or True)
        monkeypatch.setattr(health_watch, "_fire_investigate_hook", lambda anomalies, now: None)
        monkeypatch.setattr(health_watch, "_ping_deadman_switch", lambda ok: None)
        monkeypatch.setattr(health_watch, "send_push", lambda messages, target=None, channel=None: True)

        health_watch.run_checks()

        assert keys_seen == ["stale_code"]


class TestCheckPythonVersionDrift:
    """チェック14 (Issue #1033): 実機の Python 版が .python-version(=CIの版)とずれていないか。

    実機の .venv が 3.13 だったのに .python-version / CI は 3.11 で、CI が通らない版の
    挙動差を見逃していた。"""

    def _version_file(self, tmp_path, monkeypatch, text):
        path = tmp_path / ".python-version"
        if text is not None:
            path.write_text(text, encoding="utf-8")
        monkeypatch.setattr(health_watch, "PYTHON_VERSION_FILE", str(path))

    def test_none_when_versions_match(self, tmp_path, monkeypatch):
        self._version_file(tmp_path, monkeypatch, "3.11\n")
        assert health_watch.check_python_version_drift(running=(3, 11)) is None

    def test_patch_version_in_file_is_ignored(self, tmp_path, monkeypatch):
        self._version_file(tmp_path, monkeypatch, "3.11.9\n")
        assert health_watch.check_python_version_drift(running=(3, 11)) is None

    def test_reports_mismatch_with_both_remedies(self, tmp_path, monkeypatch):
        self._version_file(tmp_path, monkeypatch, "3.11\n")
        msg = health_watch.check_python_version_drift(running=(3, 13))
        assert msg is not None
        assert "3.13" in msg and "3.11" in msg
        # どちらに揃えるかは運用判断なので、両方の選択肢を案内する
        assert "作り直す" in msg and "揃える" in msg

    @pytest.mark.parametrize("text", [None, "", "not-a-version\n"])
    def test_skipped_when_file_missing_or_unparseable(self, tmp_path, monkeypatch, text):
        self._version_file(tmp_path, monkeypatch, text)
        assert health_watch.check_python_version_drift(running=(3, 13)) is None

    def test_defaults_to_the_running_interpreter(self, tmp_path, monkeypatch):
        v = health_watch.sys.version_info
        self._version_file(tmp_path, monkeypatch, f"{v.major}.{v.minor}\n")
        assert health_watch.check_python_version_drift() is None

    def test_repo_python_version_file_is_parseable(self):
        """リポジトリの .python-version が実在し、本チェックが解析できる形であること。"""
        assert os.path.isfile(health_watch.PYTHON_VERSION_FILE)
        assert health_watch._read_expected_python_version() is not None

    def test_registered_as_a_health_check(self, monkeypatch):
        _stub_every_check(monkeypatch)
        monkeypatch.setattr(health_watch, "check_python_version_drift", lambda: "版がずれています")
        monkeypatch.setattr(
            health_watch, "_read_marker",
            lambda: datetime.datetime.fromisoformat("2026-10-24T09:00:00"),
        )
        monkeypatch.setattr(health_watch, "_write_marker", lambda dt: None)
        keys_seen = []
        monkeypatch.setattr(health_watch, "_should_notify", lambda keys, now, *a: keys_seen.extend(keys) or True)
        monkeypatch.setattr(health_watch, "_fire_investigate_hook", lambda anomalies, now: None)
        monkeypatch.setattr(health_watch, "_ping_deadman_switch", lambda ok: None)
        monkeypatch.setattr(health_watch, "send_push", lambda messages, target=None, channel=None: True)

        health_watch.run_checks()

        assert keys_seen == ["python_version"]


class TestRecordingUnitDiagnosis:
    """Issue #1173: 分割の通知に、再起動回数と journal の失敗の種類ごとの件数を付ける。"""

    @staticmethod
    def _fake_run(nrestarts="3384", journal="", fail=None):
        calls = []

        def _run(cmd, **kwargs):
            calls.append((cmd, kwargs))
            if fail and cmd[0] == fail:
                raise subprocess.TimeoutExpired(cmd, kwargs.get("timeout"))
            if cmd[0] == "systemctl":
                return subprocess.CompletedProcess(cmd, 0, stdout=nrestarts + "\n", stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout=journal, stderr="")

        return _run, calls

    def test_summarizes_restarts_and_main_failure(self, monkeypatch):
        journal = "\n".join(
            ["ffmpeg: [tcp @ 0x1] Connection to tcp://192.0.2.1:554 failed: Connection refused"] * 5
            + ["nvr-parking.service: Deactivated successfully."] * 2
            + ["ffmpeg: Connection timed out"]
        )
        fake, calls = self._fake_run(journal=journal)
        monkeypatch.setattr(health_watch.subprocess, "run", fake)

        text = health_watch._recording_unit_diagnosis("parking")

        assert "nvr-parking.service" in text
        assert "再起動3384回" in text
        assert "主にRTSP閉塞" in text
        assert "RTSP閉塞 5件・経路断 1件・配信終了 2件" in text
        assert "rtsp://" not in text and "192.0.2.1" not in text
        assert all(kw.get("timeout") == health_watch.SUBPROCESS_TIMEOUT_SEC for _, kw in calls)

    def test_deactivated_dominant(self, monkeypatch):
        fake, _ = self._fake_run(journal="x: Deactivated successfully.\n" * 3)
        monkeypatch.setattr(health_watch.subprocess, "run", fake)
        assert "主に配信終了" in health_watch._recording_unit_diagnosis("parking")

    def test_failure_to_query_does_not_raise(self, monkeypatch):
        fake, _ = self._fake_run(fail="journalctl")
        monkeypatch.setattr(health_watch.subprocess, "run", fake)
        text = health_watch._recording_unit_diagnosis("parking")
        assert "再起動3384回" in text and "主に" not in text

        def _boom(cmd, **kwargs):
            raise FileNotFoundError(cmd[0])

        monkeypatch.setattr(health_watch.subprocess, "run", _boom)
        assert health_watch._recording_unit_diagnosis("parking") == ""

    def test_flapping_notice_contains_diagnosis(self, tmp_path, monkeypatch):
        from freezegun import freeze_time
        monkeypatch.setattr(config, "NVR_RECORD_DIR", str(tmp_path))
        monkeypatch.setattr(config, "CAMERAS", [{"name": "駐車場", "nas_folder": "parking"}])
        monkeypatch.setattr(health_watch.os.path, "ismount", lambda path: True)
        (tmp_path / "parking").mkdir()
        for i in range(20):
            m = 1 + i * 6
            (tmp_path / "parking" / f"20260919_{19 + m // 60:02d}{m % 60:02d}00.mp4").write_bytes(b"")
        fake, _ = self._fake_run(journal="Connection refused\n")
        monkeypatch.setattr(health_watch.subprocess, "run", fake)
        with freeze_time("2026-09-19 21:00:00+09:00"):
            result = health_watch.check_recording_stalled()
        assert "20本に分割" in result and "主にRTSP閉塞" in result


class TestNotifyFingerprintIncludesSummary:
    """Issue #1154: 同じキーのまま中身が変わったら、6時間を待たずに再通知する。"""

    @pytest.fixture(autouse=True)
    def _state(self, tmp_path, monkeypatch):
        monkeypatch.setattr(health_watch, "NOTIFY_STATE_FILE", str(tmp_path / "state"))

    NOW = datetime.datetime(2026, 11, 25, 9, 0, 0)

    def test_more_cameras_in_same_key_renotifies(self):
        one = ["常時録画が止まっている可能性があります:\n庭(garden): 最新の録画が 11/25 08:00 開始(60分前)"]
        three = [one[0] + "\n玄関(entrance): …\n駐車場(parking): …"]
        assert health_watch._should_notify(["recording"], self.NOW, one) is True
        assert health_watch._should_notify(["recording"], self.NOW, three) is True

    def test_changing_numbers_do_not_renotify(self):
        a = ["ディスク使用率が 91.2% です (閾値 90%)"]
        b = ["ディスク使用率が 93.5% です (閾値 90%)"]
        assert health_watch._should_notify(["disk"], self.NOW, a) is True
        assert health_watch._should_notify(["disk"], self.NOW + datetime.timedelta(hours=1), b) is False

    def test_log_excerpt_keys_compare_by_key_only(self):
        a = ["アプリログにエラーがあります:\nhome_system.log: 3件 (例: foo failed)"]
        b = ["アプリログにエラーがあります:\nhome_system.log: 5件 (例: bar exploded)"]
        assert health_watch._should_notify(["app_logs"], self.NOW, a) is True
        assert health_watch._should_notify(["app_logs"], self.NOW + datetime.timedelta(hours=1), b) is False

    def test_notify_only_keys_log_info_not_warning(self, monkeypatch):
        warnings, infos = [], []
        monkeypatch.setattr(health_watch.logger, "warning", lambda m, *a, **k: warnings.append(m))
        monkeypatch.setattr(health_watch.logger, "info", lambda m, *a, **k: infos.append(m))
        monkeypatch.setattr(health_watch, "_should_notify", lambda keys, now, *a: False)
        monkeypatch.setattr(health_watch, "_write_result_state", lambda *a: None)
        monkeypatch.setattr(health_watch, "_write_marker", lambda now: None)
        monkeypatch.setattr(health_watch, "_ping_deadman_switch", lambda ok: None)
        monkeypatch.setattr(health_watch, "_read_marker", lambda: self.NOW)
        for name in dir(health_watch):
            if name.startswith("check_"):
                monkeypatch.setattr(health_watch, name, lambda *a, **k: None)
        monkeypatch.setattr(health_watch, "check_repo_behind_upstream", lambda: "origin/master より3件遅れています")

        health_watch.run_checks()

        assert not any("異常検知" in str(m) for m in warnings)
        assert any("異常検知(遅れ・ドリフトのみ)" in str(m) for m in infos)


class TestUsageBandInFingerprint:
    """#1154: ディスク・メモリは使用率の5%刻みの帯が上がったら、6時間を待たずに再通知する。"""

    @pytest.fixture(autouse=True)
    def _state(self, tmp_path, monkeypatch):
        monkeypatch.setattr(health_watch, "NOTIFY_STATE_FILE", str(tmp_path / "state"))

    NOW = datetime.datetime(2026, 11, 28, 9, 0, 0)

    @pytest.mark.parametrize("key, label", [("disk", "ディスク"), ("memory", "メモリ")])
    def test_band_increase_renotifies(self, key, label):
        later = self.NOW + datetime.timedelta(hours=1)
        assert health_watch._should_notify([key], self.NOW, [f"{label}使用率が 91.2% です (閾値 90%)"]) is True
        assert health_watch._should_notify([key], later, [f"{label}使用率が 94.9% です (閾値 90%)"]) is False
        assert health_watch._should_notify([key], later, [f"{label}使用率が 96.0% です (閾値 90%)"]) is True

    def test_band_is_only_for_usage_keys(self):
        assert "band=" not in health_watch._anomaly_summary("recording", "x 95% y")
        assert health_watch._anomaly_summary("disk", "ディスク使用率が 97.5% です").endswith("|band=95")


class TestCheckTvUngracefulCut:
    """チェック15: テレビを消せたか確認できないままTVプラグを切ったことの検知。

    点灯したまま100Vを断つと、休日13:59のプラグONで通電が戻った瞬間にテレビが
    オンへ復帰する(「休日の14時にテレビが勝手につく」)。記録を書くのは
    `services/switchbot_service.turn_off_tv_gracefully` 側。
    """

    @pytest.fixture(autouse=True)
    def _state(self, tmp_path, monkeypatch):
        self.path = tmp_path / "last_tv_ungraceful_cut.json"
        monkeypatch.setattr(config, "TV_UNGRACEFUL_CUT_FILE", str(self.path), raising=False)
        monkeypatch.setattr(config, "TV_PLUG_DEVICE_ID", "plug-1", raising=False)

    def _write(self, data):
        self.path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def test_none_when_the_plug_is_not_used(self, monkeypatch):
        monkeypatch.setattr(config, "TV_PLUG_DEVICE_ID", None, raising=False)
        self._write({"at": "2026-12-12T12:00:00+09:00", "reason": "remote_not_configured", "detail": "x"})
        assert health_watch.check_tv_ungraceful_cut() is None

    def test_none_without_a_record(self):
        assert health_watch.check_tv_ungraceful_cut() is None

    def test_none_when_the_tv_was_turned_off_before_the_cut(self):
        self._write({"at": "2026-12-12T12:00:00+09:00", "reason": None, "detail": "", "watts": 0.4})
        assert health_watch.check_tv_ungraceful_cut() is None

    def test_reports_the_recorded_reason_with_the_time(self):
        self._write({
            "at": "2026-12-12T12:00:31+09:00",
            "reason": "remote_not_configured",
            "detail": "テレビのリモコン設定(Nature Remo)が入っていないため、テレビがついたままプラグを切りました",
            "watts": 142.0,
        })
        result = health_watch.check_tv_ungraceful_cut()
        assert "12/12 12:00" in result
        assert "リモコン設定(Nature Remo)" in result
        assert "13:59" in result  # 復電でオンに戻る旨の案内

    def test_reports_without_the_time_when_it_is_broken(self):
        self._write({"at": "not-a-time", "reason": "power_did_not_drop", "detail": "電力が下がりません"})
        result = health_watch.check_tv_ungraceful_cut()
        assert "電力が下がりません" in result

    def test_falls_back_to_the_reason_key_without_a_detail(self):
        self._write({"at": "2026-12-12T12:00:00+09:00", "reason": "power_unavailable"})
        assert "power_unavailable" in health_watch.check_tv_ungraceful_cut()

    def test_a_corrupt_record_is_not_reported(self):
        self.path.write_text("{ broken", encoding="utf-8")
        assert health_watch.check_tv_ungraceful_cut() is None

    def test_is_registered_as_a_notify_only_check(self):
        """原因が記録に書かれているので、層2の自動調査フックは起こさない。"""
        assert "tv_lock" in health_watch.INVESTIGATE_NOTIFY_ONLY_KEYS

    def test_run_checks_includes_it(self, monkeypatch):
        _stub_every_check(monkeypatch)
        monkeypatch.setattr(health_watch, "NOTIFY_STATE_FILE", str(self.path.parent / "notify"))
        monkeypatch.setattr(
            health_watch, "check_tv_ungraceful_cut", lambda: "テレビを消せたか確認できないままプラグを切りました"
        )
        sent = []
        monkeypatch.setattr(health_watch, "send_push", lambda msgs, **kw: sent.append(msgs) or True)

        health_watch.run_checks()

        assert any("テレビを消せたか確認できない" in m[0]["text"] for m in sent)


class TestCheckBackupStale:
    """DBバックアップの停止検知(チェック16)。毎日のバックアップが動いていないことを知らせる。"""

    @pytest.fixture(autouse=True)
    def _setup(self, monkeypatch, tmp_path):
        self.dir = tmp_path / "db_backups"
        self.dir.mkdir()
        monkeypatch.setattr(config, "DB_BACKUPS_DIR", str(self.dir))
        monkeypatch.setattr(health_watch.os.path, "ismount", lambda path: True)

    def _backup(self, name, hours_ago):
        path = self.dir / name
        path.write_bytes(b"")
        at = time.time() - hours_ago * 3600
        os.utime(path, (at, at))

    def test_daily_backup_is_healthy(self):
        """04:00 の次の実行の直前(24時間前)でも異常にしない。"""
        self._backup("home_system_20261230_040000.db", 24)
        assert health_watch.check_backup_stale() is None

    def test_reports_when_the_latest_backup_is_old(self):
        self._backup("home_system_20261228_040000.db", 80)
        self._backup("home_system_20261229_040000.db", 56)
        result = health_watch.check_backup_stale()
        assert result is not None
        assert "home_system_20261229_040000.db" in result and "56.0 時間前" in result

    def test_reports_when_there_is_no_db_backup(self):
        """設定ファイルのバックアップだけがあっても、DBのバックアップとは数えない。"""
        self._backup("config_20261230_040000.py", 1)
        assert "ありません" in (health_watch.check_backup_stale() or "")

    def test_unmounted_or_unresponsive_nas_is_left_to_the_nas_checks(self, monkeypatch):
        def _raise(path):
            raise OSError(112, "Host is down")

        with monkeypatch.context() as m:
            m.setattr(health_watch.db_retention_service.os, "listdir", _raise)
            assert health_watch.check_backup_stale() is None
        monkeypatch.setattr(health_watch.os.path, "ismount", lambda path: False)
        assert health_watch.check_backup_stale() is None

    def test_same_stop_keeps_the_same_fingerprint(self):
        """止まっている間、経過時間が増えるだけで毎時再通知にならないこと。"""
        self._backup("home_system_20261229_040000.db", 56)
        first = health_watch._anomaly_summary("backup", health_watch.check_backup_stale())
        self._backup("home_system_20261229_040000.db", 57)
        assert health_watch._anomaly_summary("backup", health_watch.check_backup_stale()) == first

    def test_is_registered_as_a_notify_only_check(self, monkeypatch, tmp_path):
        assert "backup" in health_watch.INVESTIGATE_NOTIFY_ONLY_KEYS
        _stub_every_check(monkeypatch)
        monkeypatch.setattr(health_watch, "check_backup_stale", lambda: "DBバックアップが作られていない")
        monkeypatch.setattr(health_watch, "NOTIFY_STATE_FILE", str(tmp_path / "notify"))
        monkeypatch.setattr(health_watch, "MARKER_FILE", str(tmp_path / "marker"))
        sent = []
        monkeypatch.setattr(health_watch, "send_push", lambda msgs, **kw: sent.append(msgs) or True)
        health_watch.run_checks()
        assert any("DBバックアップが作られていない" in m[0]["text"] for m in sent)


class TestCheckInvestigateFailing:
    """層2(自動調査)の停止検知(チェック17。Issue #1338)。"""

    NOW = datetime.datetime(2026, 12, 31, 12, 0, 0)

    @pytest.fixture(autouse=True)
    def _setup(self, monkeypatch, tmp_path):
        self.dir = tmp_path
        monkeypatch.setattr(config, "LOG_DIR", str(tmp_path), raising=False)
        monkeypatch.setattr(config, "HEALTH_WATCH_INVESTIGATE_HOOK", "/path/to/hook.sh", raising=False)

    def _ts(self, hours_ago):
        return int((self.NOW - datetime.timedelta(hours=hours_ago)).timestamp())

    def _result(self, hours_ago, failures):
        (self.dir / health_watch.INVESTIGATE_RESULT_FILENAME).write_text(json.dumps({
            "finished_at": self._ts(hours_ago), "exit_code": 127 if failures else 0, "consecutive_failures": failures,
        }), encoding="utf-8")

    def _launch(self, hours_ago):
        (self.dir / health_watch.INVESTIGATE_LAUNCH_FILENAME).write_text(
            json.dumps({"launched_at": self._ts(hours_ago)}), encoding="utf-8")

    def _check(self):
        return health_watch.check_investigate_failing(self.NOW)

    def test_silent_without_records_or_with_broken_ones(self):
        assert self._check() is None
        for name in (health_watch.INVESTIGATE_RESULT_FILENAME, health_watch.INVESTIGATE_LAUNCH_FILENAME):
            (self.dir / name).write_text("[1]", encoding="utf-8")
        assert self._check() is None

    def test_silent_when_the_hook_is_not_used(self, monkeypatch):
        self._result(1, failures=5)
        monkeypatch.setattr(config, "HEALTH_WATCH_INVESTIGATE_HOOK", None, raising=False)
        assert self._check() is None

    @pytest.mark.parametrize("failures, reported", [(0, False), (1, False), (2, True), (14, True)])
    def test_reports_only_repeated_failures(self, failures, reported):
        self._launch(3.1)
        self._result(3, failures)
        result = self._check()
        assert (result is not None) is reported
        if result:
            assert f"{failures} 回続けて失敗" in result and "exit=127" in result

    def test_old_failures_are_not_reported_forever(self):
        """次の異常が起きるまで層2は動かず成功で解消できないため、1日で区切ること。"""
        self._result(25, failures=3)
        assert self._check() is None

    @pytest.mark.parametrize("hours_ago, reported", [(0.5, False), (3, True), (25, False)])
    def test_reports_a_launch_without_a_result(self, hours_ago, reported):
        self._result(48, failures=0)
        self._launch(hours_ago)
        assert ("終わった記録がありません" in (self._check() or "")) is reported

    def test_more_failures_keep_the_same_fingerprint(self):
        self._result(1, failures=2)
        first = health_watch._anomaly_summary("investigate", self._check())
        self._result(1, failures=3)
        assert health_watch._anomaly_summary("investigate", self._check()) == first

    def test_launching_the_hook_records_the_time(self, monkeypatch):
        hook = self.dir / "hook.sh"
        hook.write_text("#!/bin/sh\n", encoding="utf-8")
        hook.chmod(0o755)
        monkeypatch.setattr(config, "HEALTH_WATCH_INVESTIGATE_HOOK", str(hook), raising=False)
        with patch.object(health_watch.subprocess, "Popen", return_value=MagicMock(pid=1)):
            health_watch._fire_investigate_hook(["異常A"], self.NOW - datetime.timedelta(hours=3))
        assert "終わった記録がありません" in (self._check() or "")

    def test_does_not_launch_the_investigation_of_itself(self, monkeypatch):
        """層2が壊れているときに層2へ調べさせない。通知は出す。"""
        assert "investigate" in health_watch.INVESTIGATE_NOTIFY_ONLY_KEYS
        _stub_every_check(monkeypatch)
        monkeypatch.setattr(health_watch, "check_investigate_failing", lambda now: "自動調査が失敗")
        monkeypatch.setattr(health_watch, "NOTIFY_STATE_FILE", str(self.dir / "notify"))
        monkeypatch.setattr(health_watch, "MARKER_FILE", str(self.dir / "marker"))
        send, fire = MagicMock(return_value=True), MagicMock()
        monkeypatch.setattr(health_watch, "send_push", send)
        monkeypatch.setattr(health_watch, "_fire_investigate_hook", fire)
        health_watch.run_checks()
        assert "自動調査が失敗" in send.call_args.args[0][0]["text"]
        fire.assert_not_called()


class TestEveryCheckHasADashboardLabel:
    """run_checks が実行する全チェックが、ダッシュボードに出す日本語名を持っていること。

    `services/home_status_service.HEALTH_CHECK_LABELS` に無いキーは、システムページに
    `tv_lock` のような内部名のまま出てしまう。チェックを足したときの付け忘れを固定する。
    """

    def test_all_check_keys_have_labels(self, monkeypatch, tmp_path):
        from services import home_status_service

        for name in dir(health_watch):
            if name.startswith("check_") and callable(getattr(health_watch, name)):
                monkeypatch.setattr(health_watch, name, lambda *a, **k: "異常")
        monkeypatch.setattr(health_watch, "NOTIFY_STATE_FILE", str(tmp_path / "notify"))
        monkeypatch.setattr(health_watch, "MARKER_FILE", str(tmp_path / "marker"))
        monkeypatch.setattr(health_watch, "send_push", lambda *a, **k: True)
        monkeypatch.setattr(health_watch, "_fire_investigate_hook", lambda *a, **k: None)
        captured: list[str] = []
        monkeypatch.setattr(
            health_watch, "_write_result_state", lambda keys, anomalies: captured.extend(keys)
        )

        health_watch.run_checks()

        assert captured, "チェックが1つも実行されていない(テストの前提が壊れている)"
        assert [k for k in captured if k not in home_status_service.HEALTH_CHECK_LABELS] == []
