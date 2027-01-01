# MY_HOME_SYSTEM/tests/test_nightly_update.py
"""tools/nightly_update.py(毎晩0時の自動更新と、失敗時に元へ戻す処理)のテスト。

git と SQLite は一時フォルダの本物を使い、サーバー・systemctl・通知だけを差し替える。
"""
import os
import sqlite3
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest
import requests

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import config
from services import system_maintenance_service as maintenance
from tools import nightly_update as nu


def _git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com",
         "-c", "commit.gpgsign=false", *args],
        check=True, capture_output=True, text=True,
    ).stdout.strip()


def _commit(repo, path, text):
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", path)
    return _git(repo, "rev-parse", "HEAD")


class _Res:
    def __init__(self, status_code=200, body=None):
        self.status_code = status_code
        self._body = body if body is not None else {}

    def json(self):
        return self._body


class World:
    """偽のサーバー。`behavior[コミット]` で、その版で起動したときの様子を決める。"""

    OK = {"state": "ok", "text": "起動後チェック: OK"}

    def __init__(self, tmp_path):
        self.origin, self.repo, self.db = tmp_path / "origin", tmp_path / "pi", tmp_path / "home.db"
        self.origin.mkdir()
        _git(self.origin, "init", "-b", "master")
        self.before = _commit(self.origin, "MY_HOME_SYSTEM/a.py", "v1")
        subprocess.run(["git", "clone", "-q", str(self.origin), str(self.repo)], check=True)
        with sqlite3.connect(self.db) as conn:
            conn.execute("CREATE TABLE schema_migrations (version TEXT PRIMARY KEY)")
            conn.execute("INSERT INTO schema_migrations VALUES ('0000.sql')")
        self.running = self.before
        self.started_at = time.time() - 1000
        self.behavior = {}
        self.restarts = []
        self.pushes = []
        self.triggers = 0
        self.trigger_status = "started"
        self.run_deploy = True
        self.offline = False
        self.clock = 0.0

    def head(self):
        return _git(self.repo, "rev-parse", "HEAD")

    def now(self):
        return self.behavior.get(self.running, {})

    def boot(self, **_kwargs):
        self.restarts.append(_kwargs)
        self.running = self.head()
        self.started_at = time.time() + 0.01
        time.sleep(0.02)
        migrate = self.now().get("migrate")
        if migrate:
            with sqlite3.connect(self.db) as conn:
                conn.execute(migrate)
        return True, "ok"

    def post(self, url, timeout):
        assert url.endswith("/api/system/deploy/nightly")
        self.triggers += 1
        if self.offline:
            raise requests.exceptions.ConnectionError()
        if self.trigger_status == "running":
            return _Res(body={"status": "running", "run_id": 9})
        maintenance._write_deploy_state({**maintenance._read_deploy_state(), "run_id": 1, "phase": "running"})
        if self.run_deploy:
            maintenance._run_deploy(1, nightly=True)
        return _Res(body={"status": "started", "run_id": 1})

    def get(self, url, timeout):
        now = self.now()
        if self.offline or now.get("down"):
            raise requests.exceptions.ConnectionError()
        if url.endswith("/health"):
            return _Res(now.get("health", 200))
        if url.endswith("/post-start-check"):
            return _Res(body={**now.get("check", self.OK), "started_at": self.started_at})
        if url.endswith("/api/quest/data"):
            return _Res(now.get("quest", 200))
        return _Res()

    def texts(self, channel):
        return [t for t, c in self.pushes if c == channel]


@pytest.fixture
def world(tmp_path, monkeypatch):
    w = World(tmp_path)
    monkeypatch.setattr(maintenance, "REPO_ROOT", str(w.repo))
    monkeypatch.setattr(maintenance, "DEPLOY_STATE_FILE", str(tmp_path / "deploy.json"))
    monkeypatch.setattr(maintenance, "_deploy_running", False)
    monkeypatch.setattr(nu, "STATE_FILE", str(tmp_path / "nightly.json"))
    monkeypatch.setattr(config, "SQLITE_DB_PATH", str(w.db))

    def restart(**kwargs):
        w.boot(**kwargs)
        if not kwargs:  # 更新側の再起動は、正常ならプロセスごと入れ替わって戻らない
            raise _Killed()
        return True, "ok"

    class _Killed(Exception):
        pass

    monkeypatch.setattr(maintenance, "restart_home_system", restart)
    # 実機ではプロセスが消えるため、その後の「失敗として確定」は起きない
    finish = maintenance._finish
    monkeypatch.setattr(maintenance, "_finish",
                        lambda *a, **k: None if isinstance(sys.exc_info()[1], _Killed) else finish(*a, **k))

    def push(messages, *, target, channel):
        assert target == "discord"
        w.pushes.append((messages[0]["text"], channel))
        return True
    monkeypatch.setattr(nu, "send_push", push)
    monkeypatch.setattr(maintenance, "send_push", lambda *a, **k: pytest.fail("夜間はサーバー側から通知しない"))
    monkeypatch.setattr(nu.requests, "post", w.post)
    monkeypatch.setattr(nu.requests, "get", w.get)
    w.service = ("active", 0)
    monkeypatch.setattr(nu, "_service_status", lambda: w.now().get("service", w.service))
    monkeypatch.setattr(nu.subprocess, "run", _run_without_sudo(subprocess.run))
    monkeypatch.setattr(nu, "time", SimpleNamespace(
        time=time.time, monotonic=lambda: w.clock, sleep=lambda s: setattr(w, "clock", w.clock + s)))
    return w


def _run_without_sudo(real):
    def run(cmd, **kwargs):
        if cmd[0] == "sudo":
            return subprocess.CompletedProcess(cmd, 0)
        return real(cmd, **kwargs)
    return run


class TestUpdate:
    def test_updates_and_reports_once(self, world):
        new = _commit(world.origin, "MY_HOME_SYSTEM/a.py", "v2")
        assert nu.main() == 0
        assert world.head() == new and world.running == new
        assert len(world.restarts) == 1
        assert world.pushes == [(world.pushes[0][0], "report")]
        assert "OK" in world.pushes[0][0]

    def test_up_to_date_is_silent(self, world):
        assert nu.main() == 0
        assert world.restarts == [] and world.pushes == []

    def test_docs_only_is_pulled_without_restart(self, world):
        new = _commit(world.origin, "docs/手順.md", "x")
        assert nu.main() == 0
        assert world.head() == new and world.restarts == []
        assert "再起動はしていません" in world.texts("report")[0]

    def test_file_moved_into_docs_still_restarts(self, world):
        (world.origin / "docs").mkdir()
        _git(world.origin, "mv", "MY_HOME_SYSTEM/a.py", "docs/a.py")
        _git(world.origin, "commit", "-m", "move")
        assert nu.main() == 0
        assert len(world.restarts) == 1

    def test_camera_only_problem_is_reported_but_not_rolled_back(self, world):
        new = _commit(world.origin, "MY_HOME_SYSTEM/a.py", "v2")
        world.behavior[new] = {"check": {"state": "ng", "text": "一部NG(玄関カメラが未接続)"}}
        assert nu.main() == 0
        assert world.head() == new
        assert "玄関カメラが未接続" in world.texts("error")[0]
        assert world.clock >= nu.SETTLE_SEC, "すぐ直ることがあるので、しばらく待ってから知らせる"

    def test_manual_update_in_progress_is_left_alone(self, world):
        world.trigger_status = "running"
        assert nu.main() == 0
        assert world.pushes == [] and world.restarts == []


class TestNotUpdated:
    def test_local_change_conflict_keeps_change_and_does_not_restart(self, world):
        _commit(world.origin, "MY_HOME_SYSTEM/a.py", "v2")
        local = world.repo / "MY_HOME_SYSTEM" / "a.py"
        local.write_text("手元の変更", encoding="utf-8")
        assert nu.main() == 1
        assert local.read_text(encoding="utf-8") == "手元の変更"
        assert world.head() == world.before and world.restarts == []
        assert "取り込めませんでした" in world.texts("error")[0]

    def test_server_down_does_not_touch_repository(self, world):
        _commit(world.origin, "MY_HOME_SYSTEM/a.py", "v2")
        world.offline = True
        assert nu.main() == 1
        assert world.triggers == nu.TRIGGER_ATTEMPTS
        assert world.head() == world.before and world.restarts == []

    def test_unreadable_db_stops_before_updating(self, world, monkeypatch):
        monkeypatch.setattr(config, "SQLITE_DB_PATH", str(world.db) + ".missing")
        assert nu.main() == 1
        assert world.triggers == 0

    def test_ingest_timeout_without_new_commit_does_not_restart(self, world):
        world.run_deploy = False
        assert nu.main() == 1
        assert world.restarts == []
        text = world.texts("error")[0]
        assert "結果を確認できませんでした" in text and "今の版のまま" not in text

    def test_waits_longer_than_the_server_can_take(self, world, monkeypatch):
        """サーバー側の結果が必ず先に決まること(Issue #1358)。

        先に見切ると、その後に再起動が走っても、動作確認も元に戻す処理も行われない。
        """
        _commit(world.origin, "docs/a.md", "x")  # git の呼び出しが最も多い経路(差分の確認まで進む)
        limits = []
        real = maintenance._git
        monkeypatch.setattr(maintenance, "_git", lambda *a, timeout: limits.append(timeout) or real(*a, timeout=timeout))
        maintenance._run_deploy(1, nightly=True)
        assert limits.count(maintenance.GIT_PULL_TIMEOUT_SEC) == 2
        assert nu.INGEST_TIMEOUT_SEC > sum(limits) + nu.POLL_INTERVAL_SEC

    def test_unexpected_exception_is_reported(self, world, monkeypatch):
        def boom():
            raise ValueError("x")
        monkeypatch.setattr(nu, "_trigger", boom)
        assert nu.main() == 1
        assert "途中で止まりました" in world.texts("error")[0]


BROKEN = {
    "起動しない": {"down": True},
    "systemdが諦めた": {"down": True, "service": ("failed", 5)},
    "DBの更新に失敗(適用なし)": {"health": 503},
    "画面のデータが返らない": {"quest": 500},
    "Schedulerが停止": {"check": {"state": "ng", "text": "Schedulerが停止", "stopped_children": ["scheduler"]}},
}


class TestRollback:
    @pytest.mark.parametrize("name", BROKEN)
    def test_broken_version_is_rolled_back(self, world, name):
        bad = _commit(world.origin, "MY_HOME_SYSTEM/a.py", "v2")
        world.behavior[bad] = BROKEN[name]
        assert nu.main() == 1
        assert world.head() == world.before and world.running == world.before
        assert world.restarts == [{}, {"wait": False, "kind": "rollback"}]
        assert len(world.pushes) == 1 and "元の版に戻しました" in world.texts("error")[0]
        # ダッシュボードにも失敗として残る(起動したサーバーが成功と確定させない)
        result = maintenance.get_deploy_state()["last_result"]
        assert result["success"] is False and "元の版" in result["message"]

    def test_crash_loop_is_detected_before_timeout(self, world, monkeypatch):
        bad = _commit(world.origin, "MY_HOME_SYSTEM/a.py", "v2")
        world.behavior[bad] = {"down": True}
        count = iter(range(7, 100))
        monkeypatch.setattr(nu, "_service_status",
                            lambda: ("activating", next(count)) if world.running == bad else ("active", 0))
        assert nu.main() == 1
        assert world.head() == world.before
        assert "繰り返しています" in world.texts("error")[0]
        assert world.clock < nu.VERIFY_TIMEOUT_SEC / 2

    def test_same_version_is_skipped_until_master_moves(self, world):
        bad = _commit(world.origin, "MY_HOME_SYSTEM/a.py", "v2")
        world.behavior[bad] = {"quest": 500}
        nu.main()
        world.pushes.clear()
        world.triggers = 0
        assert nu.main() == 0
        assert world.triggers == 0 and world.pushes == []

        fixed = _commit(world.origin, "MY_HOME_SYSTEM/a.py", "v3")
        assert nu.main() == 0
        assert world.head() == fixed

    @pytest.mark.parametrize("sql", [
        "INSERT INTO schema_migrations VALUES ('0001.sql')",
        "CREATE TABLE half_applied (id INTEGER)",  # 途中で失敗し、記録が残らなかった場合
    ])
    def test_db_changed_is_not_rolled_back(self, world, sql):
        bad = _commit(world.origin, "MY_HOME_SYSTEM/a.py", "v2")
        world.behavior[bad] = {"health": 503, "migrate": sql}
        assert nu.main() == 1
        assert world.head() == bad and len(world.restarts) == 1
        assert "DBの構造" in world.texts("error")[0]

    def test_gives_up_when_old_version_does_not_work_either(self, world):
        bad = _commit(world.origin, "MY_HOME_SYSTEM/a.py", "v2")
        world.behavior[bad] = {"quest": 500}
        world.behavior[world.before] = {"quest": 500}
        assert nu.main() == 1
        assert world.head() == world.before and len(world.restarts) == 2
        assert "まだ正常に動いていません" in world.texts("error")[0]

    def test_local_change_is_kept_when_rolling_back(self, world):
        local = world.repo / "memo.txt"
        local.write_text("手元のメモ", encoding="utf-8")
        bad = _commit(world.origin, "MY_HOME_SYSTEM/a.py", "v2")
        world.behavior[bad] = {"quest": 500}
        nu.main()
        assert world.head() == world.before
        assert local.read_text(encoding="utf-8") == "手元のメモ"

    def test_restart_command_failure_is_rolled_back_quickly(self, world, monkeypatch):
        _commit(world.origin, "MY_HOME_SYSTEM/a.py", "v2")

        def restart(**kwargs):
            return world.boot(**kwargs) if kwargs else (False, "sudo が使えません")
        monkeypatch.setattr(maintenance, "restart_home_system", restart)
        assert nu.main() == 1
        assert world.head() == world.before
        assert "sudo が使えません" in world.texts("error")[0]

    def test_other_update_started_is_left_alone(self, world):
        new = _commit(world.origin, "MY_HOME_SYSTEM/a.py", "v2")
        _git(world.repo, "pull", "-q")
        maintenance._write_deploy_state({**maintenance._read_deploy_state(), "run_id": 2})
        assert nu.roll_back(1, world.before, nu.db_fingerprint(), "x") == 1
        assert world.head() == new and world.restarts == []


class TestRestartForRollback:
    @pytest.mark.parametrize("active,reset_rc,waits", [("failed", 1, True), ("failed", 0, False), ("active", 1, False)])
    def test_waits_only_when_start_limit_cannot_be_cleared(self, world, monkeypatch, active, reset_rc, waits):
        monkeypatch.setattr(nu, "_service_status", lambda: (active, 0))
        monkeypatch.setattr(nu.subprocess, "run", lambda cmd, **k: subprocess.CompletedProcess(cmd, reset_rc))
        monkeypatch.setattr(maintenance, "restart_home_system", lambda **k: (True, "ok"))
        assert nu._restart_for_rollback() == (True, "ok")
        assert (world.clock >= nu.START_LIMIT_WAIT_SEC) is waits


class TestServiceStatus:
    @pytest.mark.parametrize("stdout,expected", [
        ("NRestarts=3\nActiveState=activating\n", ("activating", 3)),
        ("ActiveState=active\n", ("active", 0)),
        ("", ("", 0)),
    ])
    def test_parses_systemctl_show(self, monkeypatch, stdout, expected):
        monkeypatch.setattr(nu.subprocess, "run", lambda cmd, **k: subprocess.CompletedProcess(cmd, 0, stdout))
        assert nu._service_status() == expected

    def test_missing_systemctl_is_not_a_failure(self, monkeypatch):
        def missing(*a, **k):
            raise FileNotFoundError()
        monkeypatch.setattr(nu.subprocess, "run", missing)
        assert nu._service_status() == ("", 0)


class TestServer:
    def test_nightly_endpoint_takes_no_parameters(self, api_client, monkeypatch):
        seen = []
        monkeypatch.setattr(maintenance, "trigger_deploy_async", lambda *a, **k: seen.append((a, k)) or True)
        monkeypatch.setattr(maintenance, "get_deploy_state", lambda: {"run_id": 4})
        res = api_client.post("/api/system/deploy/nightly?branch=evil", json={"branch": "evil"})
        assert res.json() == {"status": "started", "run_id": 4}
        assert seen == [((), {"nightly": True})]

    def test_post_start_check_returns_process_start_time(self, api_client):
        body = api_client.get("/api/system/post-start-check").json()
        assert body["started_at"] == maintenance._PROCESS_STARTED_AT
        assert body["state"] in ("pending", "ok", "ng")

    def test_boot_reason_of_nightly_update_and_rollback(self, tmp_path, monkeypatch):
        from services import system_info_service as info
        monkeypatch.setattr(maintenance, "DEPLOY_STATE_FILE", str(tmp_path / "d.json"))
        monkeypatch.setattr(maintenance, "RESTART_MARKER_FILE", str(tmp_path / "m.json"))
        monkeypatch.setattr(maintenance.subprocess, "run", lambda *a, **k: None)
        maintenance._write_deploy_state({
            "phase": maintenance.PHASE_RESTARTING, "restart_requested_at": time.time() - 1, "nightly": True})
        assert info._determine_boot_reason(time.time()) == info.REASON_NIGHTLY
        maintenance._write_deploy_state({"phase": maintenance.PHASE_DONE})
        maintenance.restart_home_system(wait=False, kind="rollback")
        assert info._determine_boot_reason(time.time() + 1) == info.REASON_ROLLBACK
