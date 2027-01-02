# MY_HOME_SYSTEM/tests/test_note_backup_service.py
"""services/note_backup_service.py と tools/backup_note_supabase.py のテスト (AsaNote#700)。

`age`・`pg_dump`・`psql` は、PATH の先頭に置いた偽物のスクリプトに差し替える。
"""
import datetime
import importlib
import json
import os
import sys

import pytest

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import config
from monitors import health_watch
from services import note_backup_service as svc

cli = importlib.import_module("tools.backup_note_supabase")

SECRET = "p@ss/word"
DB_URL = "postgresql://postgres.ref:p%40ss%2Fword@db.example.com:5432/postgres"
NOW = datetime.datetime(2027, 1, 10, 4, 30)
# 偽の age は、暗号化の代わりに先頭へ印を付けて書くだけ
FAKE_AGE = '#!/bin/sh\n[ "$1" = "-r" ] && [ "$3" = "-o" ] || exit 2\n{ echo "ENC:$2"; cat; } > "$4"\n'
FAKE_PG_DUMP = '#!/bin/sh\necho "args:$*"\necho "-- PostgreSQL database dump complete"\n'


@pytest.fixture
def env(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()

    def command(name, body):
        path = bin_dir / name
        path.write_text(body, encoding="utf-8")
        path.chmod(0o755)

    command("age", FAKE_AGE)
    command("pg_dump", FAKE_PG_DUMP)
    command("psql", "#!/bin/sh\nexit 0\n")
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    for key in ("NOTE", "OYA"):
        for item in ("DB_URL", "API_URL", "SERVICE_KEY"):
            monkeypatch.setattr(config, f"{key}_BACKUP_{item}", "")
    monkeypatch.setattr(config, "NOTE_BACKUP_DB_URL", DB_URL)
    monkeypatch.setattr(config, "NOTE_BACKUP_API_URL", "https://x.example.com/")
    monkeypatch.setattr(config, "NOTE_BACKUP_SERVICE_KEY", "service-key")
    monkeypatch.setattr(config, "NOTE_BACKUP_AGE_RECIPIENT", "age1test")
    monkeypatch.setattr(config, "NOTE_BACKUP_RETENTION_DAYS", 60)
    monkeypatch.setattr(config, "NOTE_BACKUP_KEEP_LATEST", 2)
    monkeypatch.setattr(config, "NOTE_BACKUPS_DIR", str(tmp_path / "out"))
    monkeypatch.setattr(svc.os.path, "ismount", lambda p: True)
    monkeypatch.setattr(svc, "get_now_jst", lambda: NOW)
    env.command = command
    env.root = tmp_path / "out" / "note"
    return env


def photo(name="fam/a.jpg", version="v1", size="3"):
    return {"bucket": "yume-photos", "name": name, "version": version, "size": size}


def files(root):
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file())


class TestSettings:
    def test_unset_means_nothing_to_do(self, env, monkeypatch, capsys):
        for item in ("DB_URL", "API_URL", "SERVICE_KEY"):
            monkeypatch.setattr(config, f"NOTE_BACKUP_{item}", "")
        assert svc.load_projects() == []
        assert cli.main() == 0
        assert "何もしませんでした" in capsys.readouterr().out

    def test_partial_settings_fail(self, env, monkeypatch, capsys):
        monkeypatch.setattr(config, "NOTE_BACKUP_SERVICE_KEY", "")
        assert cli.main() == 1
        assert "一部が空" in capsys.readouterr().err

    def test_secret_key_is_rejected_as_recipient(self, env, monkeypatch):
        monkeypatch.setattr(config, "NOTE_BACKUP_AGE_RECIPIENT", "AGE-SECRET-KEY-1X")
        with pytest.raises(svc.NoteBackupError) as e:
            svc.load_projects()
        assert "AGE-SECRET-KEY" not in str(e.value)

    def test_secrets_are_not_in_repr(self, env):
        text = repr(svc.load_projects())
        assert "p%40ss" not in text and "service-key" not in text

    def test_pg_env_decodes_password_and_requires_tls(self):
        result = svc.pg_env(DB_URL)
        assert (result["PGPASSWORD"], result["PGUSER"]) == (SECRET, "postgres.ref")
        assert result["PGSSLMODE"] == "require"

    def test_bad_url_does_not_leak(self):
        with pytest.raises(svc.NoteBackupError) as e:
            svc.pg_env("user:hunter2@host")
        assert "hunter2" not in str(e.value)

    def test_not_mounted_fails(self, env, monkeypatch):
        monkeypatch.setattr(svc.os.path, "ismount", lambda p: False)
        assert cli.main() == 1
        assert not env.root.exists()


class TestDb:
    def test_writes_one_encrypted_generation(self, env):
        (outcome,) = svc.perform_backup()
        assert outcome.ok
        assert files(env.root) == [
            f"db/20270110_043000/{n}.sql.age" for n in ("auth-data", "public-data", "schema")
        ]
        data = (env.root / "db/20270110_043000/public-data.sql.age").read_text()
        assert data.startswith("ENC:age1test\nSET session_replication_role = replica;")
        assert data.endswith("RESET ALL;\n")
        assert "word" not in data  # 接続文字列が引数に出ていない

    @pytest.mark.parametrize("body", [
        "#!/bin/sh\necho partial\n",
        "#!/bin/sh\necho '-- PostgreSQL database dump complete'\necho 'server version mismatch' >&2\nexit 1\n",
    ])
    def test_incomplete_dump_leaves_nothing(self, env, body):
        env.command("pg_dump", body)
        (outcome,) = svc.perform_backup()
        assert not outcome.ok and "pg_dump" in outcome.error
        assert files(env.root) == []
        assert svc.db_generations(env.root) == []

    def test_age_failure_leaves_nothing(self, env):
        env.command("age", "#!/bin/sh\nexit 1\n")
        (outcome,) = svc.perform_backup()
        assert "age" in outcome.error
        assert files(env.root) == []

    def test_one_project_failure_does_not_stop_the_other(self, env, monkeypatch):
        monkeypatch.setattr(config, "OYA_BACKUP_DB_URL", "broken")
        monkeypatch.setattr(config, "OYA_BACKUP_API_URL", "https://y.example.com")
        monkeypatch.setattr(config, "OYA_BACKUP_SERVICE_KEY", "k")
        note, oya = svc.perform_backup()
        assert note.ok and not oya.ok


class TestPhotos:
    @pytest.fixture(autouse=True)
    def _http(self, env, monkeypatch):
        self.calls, self.day, self.monkeypatch = [], 0, monkeypatch
        self.body, self.status = b"abc", 200

        def get(url, headers, timeout):
            self.calls.append(url)
            return type("R", (), {"status_code": self.status, "content": self.body})()

        monkeypatch.setattr(svc.requests, "get", get)
        self.env = env

    def run(self, *photos):
        lines = "\n".join(json.dumps(p) for p in photos)
        self.env.command("psql", f"#!/bin/sh\ncat <<'X'\n{lines}\nX\n")
        self.day += 1  # 世代の名前は日時なので、1回ごとに1日進める
        now = NOW + datetime.timedelta(days=self.day)
        self.monkeypatch.setattr(svc, "get_now_jst", lambda: now)
        (outcome,) = svc.perform_backup()
        return outcome

    def stored(self):
        return [f for f in files(self.env.root) if f.startswith("photos/")]

    def test_only_new_photos_are_downloaded(self):
        assert self.run(photo()).photos_added == 1
        assert self.run(photo(), photo("fam/b c.jpg")).photos_added == 1
        assert self.calls == [
            "https://x.example.com/storage/v1/object/yume-photos/fam/a.jpg",
            "https://x.example.com/storage/v1/object/yume-photos/fam/b%20c.jpg",
        ]
        assert len(self.stored()) == 2

    def test_overwritten_photo_is_kept_as_another_version(self):
        self.run(photo())
        self.run(photo(version="v2"))
        assert len(self.stored()) == 2

    @pytest.mark.parametrize("attr,value", [("body", b"ab"), ("status", 404)])
    def test_bad_response_is_a_failure(self, attr, value):
        setattr(self, attr, value)
        outcome = self.run(photo())
        assert outcome.photos_failed == 1 and not outcome.ok
        assert outcome.db_dir and self.stored() == []

    def test_path_traversal_is_refused(self):
        assert self.run(photo("../../x.jpg")).photos_failed == 1
        assert self.stored() == []

    def test_deleted_photo_is_pruned_after_retention(self):
        self.run(photo(), photo("fam/gone.jpg"))
        old = svc.time.time() - 61 * 86400
        for f in self.stored():
            os.utime(self.env.root / f, (old, old))
        # 失敗があった日は消さない
        self.status = 500
        self.run(photo(), photo("fam/new.jpg"))
        assert len(self.stored()) == 2
        self.status = 200
        assert self.run(photo()).pruned == 1
        assert ["a.jpg" in f for f in self.stored()] == [True]

    def test_empty_list_never_prunes_photos(self):
        self.run(photo())
        old = svc.time.time() - 61 * 86400
        for f in self.stored():
            os.utime(self.env.root / f, (old, old))
        self.run()
        assert len(self.stored()) == 1


class TestPruneDbAndStale:
    def make(self, env, *stamps):
        for s in stamps:
            (env.root / "db" / s).mkdir(parents=True)

    def test_keeps_latest_even_if_old(self, env):
        self.make(env, "20260101_043000", "20260102_043000", "20260103_043000", "memo")
        assert svc.prune(env.root, NOW, True) == 1
        assert sorted(p.name for p in (env.root / "db").iterdir()) == ["20260102_043000", "20260103_043000", "memo"]

    def test_stale(self, env):
        assert svc.stale_projects(30) == ["note"]
        self.make(env, "20270108_043000", "20270110_043000.part")
        assert svc.stale_projects(30) == ["note"]
        self.make(env, "20270109_043000")
        assert svc.stale_projects(30) == []

    def test_health_watch_reports(self, env, monkeypatch):
        assert "note" in (health_watch.check_note_backup_stale() or "")
        self.make(env, "20270110_043000")
        assert health_watch.check_note_backup_stale() is None
        monkeypatch.setattr(config, "NOTE_BACKUP_API_URL", "")
        assert "設定に誤り" in (health_watch.check_note_backup_stale() or "")
        monkeypatch.setattr(health_watch.os.path, "ismount", lambda p: False)
        assert health_watch.check_note_backup_stale() is None
        assert "note_backup" in health_watch.INVESTIGATE_NOTIFY_ONLY_KEYS


def test_cli_reports_failure(env, capsys):
    env.command("psql", "#!/bin/sh\necho 'permission denied' >&2\nexit 1\n")
    assert cli.main() == 1
    out = capsys.readouterr().out
    assert "❌ note" in out and "permission denied" in out
