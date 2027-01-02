"""ノートシリーズ(Supabase)のDBと写真の控えを、暗号化して NAS に置く (AsaNote#700)。

Supabase の無料プランには自動の控えが無く、有料プランでも写真の実体は入らない。
自宅のラズパイから毎晩取ることで、費用をかけずに両方を残す。

## 守ること

- **平文をディスクに書かない。** `pg_dump` の出力も写真も、そのまま `age` へ流して
  暗号化したものだけを書く。NAS の共有は家の端末から読めるため。
- **復号の鍵はラズパイに置かない。** `.env` にあるのは公開鍵(`age1...`)だけで、ラズパイや
  NAS が盗まれても中身は読めない。秘密鍵は所有者がパスワードマネージャに持つ。
- **途中で切れたものを「控え」として残さない。** 一時的な名前で書き、最後まで出たことを
  確かめてから正式な名前に変える。
- 接続文字列・鍵を、コマンドの引数・ログ・例外の文に出さない。

## 置き場所

`<NAS>/home_system/note_backups/<プロジェクト>/`

- `db/<YYYYMMDD_HHMMSS>/{schema,public-data,auth-data}.sql.age` … 1晩に1世代
- `photos/<バケット>/<パス>.<版>.age` … 初めて見た写真だけを足す

写真は、元のアプリで消されてから保持日数が過ぎたら消す。控えにある間は毎晩更新日時を
付け直し、付け直されなくなってからの日数で数える。
"""
from __future__ import annotations

import contextlib
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Generator, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

import requests

import config
from core.logger import setup_logging
from core.utils import get_now_jst

logger = setup_logging("note_backup")

STAMP_FORMAT = "%Y%m%d_%H%M%S"
CHUNK_BYTES = 1024 * 1024
DUMP_TIMEOUT_SEC = 1800
HTTP_TIMEOUT_SEC = 60
# pg_dump が最後まで書いたときだけ、末尾に出る行
DUMP_COMPLETE_MARK = b"PostgreSQL database dump complete"
# 戻すときに、通知のトリガーや外部キーの順番で止まらないようにする(Supabase CLI の db dump と同じ)
DATA_HEADER = b"SET session_replication_role = replica;\n"
DATA_FOOTER = b"\nRESET ALL;\n"

LIST_OBJECTS_SQL = (
    "select json_build_object('bucket', bucket_id, 'name', name, "
    "'version', coalesce(metadata->>'eTag', '') || updated_at::text, 'size', metadata->>'size') "
    "from storage.objects where name not like '%.emptyFolderPlaceholder' order by bucket_id, name"
)


class NoteBackupError(Exception):
    """控えを取れなかった。文に秘密の値を入れないこと(通知に載る)。"""


@dataclass(frozen=True)
class Project:
    name: str
    db_url: str = field(repr=False)
    api_url: str
    service_key: str = field(repr=False)


@dataclass
class Outcome:
    project: str
    db_dir: str = ""
    photos_total: int = 0
    photos_added: int = 0
    photos_failed: int = 0
    pruned: int = 0
    error: str = ""

    @property
    def ok(self) -> bool:
        return not self.error and self.photos_failed == 0


def load_projects() -> list[Project]:
    """`.env` の設定から対象を作る。全部空のものは対象外、一部だけ空なら設定の誤りとして失敗させる。"""
    projects = []
    for name, db_url, api_url, key in (
        ("note", config.NOTE_BACKUP_DB_URL, config.NOTE_BACKUP_API_URL, config.NOTE_BACKUP_SERVICE_KEY),
        ("oya", config.OYA_BACKUP_DB_URL, config.OYA_BACKUP_API_URL, config.OYA_BACKUP_SERVICE_KEY),
    ):
        values = (db_url, api_url, key)
        if not any(values):
            continue
        if not all(values):
            raise NoteBackupError(f"{name}: .env の DB_URL・API_URL・SERVICE_KEY の一部が空です")
        projects.append(Project(name, db_url, api_url.rstrip("/"), key))
    if projects and not config.NOTE_BACKUP_AGE_RECIPIENT.startswith("age1"):
        raise NoteBackupError("NOTE_BACKUP_AGE_RECIPIENT に age の公開鍵(age1...)を入れてください")
    return projects


def pg_env(db_url: str) -> dict[str, str]:
    """接続文字列を libpq の環境変数にする。引数で渡すと、ほかのプロセスから見えるため。"""
    parts = urlsplit(db_url)
    if parts.scheme not in ("postgres", "postgresql") or not parts.hostname:
        raise NoteBackupError("接続文字列の形が正しくありません(postgresql://... を入れてください)")
    env = {k: v for k, v in os.environ.items() if not k.startswith("PG")}
    env.update(
        PGHOST=parts.hostname,
        PGPORT=str(parts.port or 5432),
        PGUSER=unquote(parts.username or ""),
        PGPASSWORD=unquote(parts.password or ""),
        PGDATABASE=unquote(parts.path.lstrip("/")) or "postgres",
        PGSSLMODE="disable" if parts.hostname in ("127.0.0.1", "localhost") else "require",
        PGCONNECT_TIMEOUT="30",
    )
    return env


def _require_command(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise NoteBackupError(f"{name} コマンドが見つかりません(導入は docs/runbooks/note_backup.md)")
    return path


def encrypt_to(dest: Path, chunks: Iterable[bytes]) -> None:
    """chunks を age で暗号化して dest に置く。途中で失敗したら dest は作らない。"""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    proc = subprocess.Popen(  # nosec B603 - 引数は固定のコマンドと設定値だけ
        [_require_command("age"), "-r", config.NOTE_BACKUP_AGE_RECIPIENT, "-o", str(part)],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    assert proc.stdin is not None  # nosec B101 - PIPE を渡しているので必ずある
    try:
        for chunk in chunks:
            proc.stdin.write(chunk)
        proc.stdin.close()
        if proc.wait(timeout=DUMP_TIMEOUT_SEC) != 0:
            raise NoteBackupError("age での暗号化に失敗しました")
        os.replace(part, dest)
    except BaseException as e:
        proc.kill()
        proc.wait()
        with contextlib.suppress(OSError):
            proc.stdin.close()
        part.unlink(missing_ok=True)
        if isinstance(e, BrokenPipeError):
            raise NoteBackupError("age での暗号化に失敗しました(公開鍵か、NAS の空きを確認)") from None
        raise


def dump_chunks(project: Project, args: list[str], data_only: bool) -> Generator[bytes, None, None]:
    """pg_dump の出力を順に返す。最後まで出なかったら例外にする(受け手が控えを捨てる)。"""
    with tempfile.TemporaryFile() as err:
        proc = subprocess.Popen(  # nosec B603 - 引数はこのファイルの固定値だけ
            [_require_command("pg_dump"), "--no-owner", "--no-privileges", *args],
            stdout=subprocess.PIPE, stderr=err, env=pg_env(project.db_url),
        )
        assert proc.stdout is not None  # nosec B101 - PIPE を渡しているので必ずある
        timer = threading.Timer(DUMP_TIMEOUT_SEC, proc.kill)
        timer.start()
        tail = b""
        try:
            if data_only:
                yield DATA_HEADER
            while chunk := proc.stdout.read(CHUNK_BYTES):
                tail = (tail + chunk)[-4096:]
                yield chunk
            if proc.wait() != 0 or DUMP_COMPLETE_MARK not in tail:
                err.seek(0)
                lines = err.read().decode("utf-8", "replace").strip().splitlines()
                raise NoteBackupError(f"pg_dump が失敗しました: {lines[-1][:200] if lines else '出力が途中で切れました'}")
            if data_only:
                yield DATA_FOOTER
        finally:
            timer.cancel()
            proc.kill()
            proc.wait()
            proc.stdout.close()


def backup_db(project: Project, root: Path, now: datetime.datetime) -> Path:
    """DB の1世代を書き出す。3つとも成功したときだけ、日時の名前のフォルダにする。"""
    final = root / "db" / now.strftime(STAMP_FORMAT)
    work = final.with_name(final.name + ".part")
    shutil.rmtree(work, ignore_errors=True)
    try:
        for filename, args, data_only in (
            ("schema.sql.age", ["--schema-only", "--schema=public"], False),
            ("public-data.sql.age", ["--data-only", "--schema=public"], True),
            # ログインの利用者。プロジェクトごと作り直すとき、記録の持ち主をつなぐのに要る
            ("auth-data.sql.age", ["--data-only", "--table=auth.users", "--table=auth.identities"], True),
        ):
            with contextlib.closing(dump_chunks(project, args, data_only)) as chunks:
                encrypt_to(work / filename, chunks)
        os.replace(work, final)
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise
    return final


def list_photos(project: Project) -> list[dict[str, str]]:
    """写真の一覧を DB から読む(Storage の API はフォルダごとにしか一覧を返さないため)。"""
    try:
        result = subprocess.run(  # nosec B603 - 引数はこのファイルの固定値だけ
            [_require_command("psql"), "-X", "-A", "-t", "-v", "ON_ERROR_STOP=1", "-c", LIST_OBJECTS_SQL],
            env=pg_env(project.db_url), capture_output=True, text=True, timeout=300, check=False,
        )
    except subprocess.TimeoutExpired:
        raise NoteBackupError("写真の一覧の読み取りが時間切れになりました") from None
    if result.returncode != 0:
        lines = result.stderr.strip().splitlines()
        raise NoteBackupError(f"写真の一覧を読めません: {lines[-1][:200] if lines else ''}")
    return [json.loads(line) for line in result.stdout.splitlines() if line.strip()]


def photo_path(root: Path, photo: dict[str, str]) -> Path:
    """控えのファイル名。同じパスに上書きされた写真は、別の版として残す。"""
    segments = [photo["bucket"], *photo["name"].split("/")]
    if any(s in ("", ".", "..") for s in segments):
        raise NoteBackupError("写真のパスの形が正しくありません")
    version = hashlib.sha256(photo["version"].encode()).hexdigest()[:12]
    safe = [quote(s, safe="") for s in segments]
    return root.joinpath("photos", *safe[:-1], f"{safe[-1]}.{version}.age")


def download_photo(project: Project, photo: dict[str, str]) -> bytes:
    url = f"{project.api_url}/storage/v1/object/{quote(photo['bucket'], safe='')}/{quote(photo['name'])}"
    headers = {"apikey": project.service_key, "Authorization": f"Bearer {project.service_key}"}
    response = requests.get(url, headers=headers, timeout=HTTP_TIMEOUT_SEC)
    if response.status_code != 200:
        raise NoteBackupError(f"HTTP {response.status_code}")
    size = photo.get("size")
    if size and len(response.content) != int(size):
        raise NoteBackupError("大きさが一覧と合いません")
    return response.content


def backup_photos(project: Project, root: Path, outcome: Outcome) -> None:
    """まだ控えの無い写真だけを足す。1枚の失敗で、残りを止めない。"""
    photos = list_photos(project)
    outcome.photos_total = len(photos)
    for photo in photos:
        try:
            dest = photo_path(root, photo)
            if dest.exists():
                os.utime(dest)
                continue
            encrypt_to(dest, [download_photo(project, photo)])
            outcome.photos_added += 1
        except (NoteBackupError, OSError, ValueError) as e:
            outcome.photos_failed += 1
            # requests の例外の文には URL(写真のパス)が入るので、種類だけを残す
            reason = str(e) if isinstance(e, NoteBackupError) else type(e).__name__
            if outcome.photos_failed <= 5:
                logger.warning("%s: 写真1枚の控えに失敗: %s", project.name, reason)


def db_generations(root: Path) -> list[tuple[datetime.datetime, Path]]:
    """日時の名前のフォルダだけを、新しい順に返す(書きかけの .part は数えない)。"""
    found = []
    base = root / "db"
    for child in base.iterdir() if base.is_dir() else ():
        try:
            stamp = datetime.datetime.strptime(child.name, STAMP_FORMAT)  # noqa: DTZ007
        except ValueError:
            continue
        found.append((stamp, child))
    return sorted(found, reverse=True)


def prune(root: Path, now: datetime.datetime, prune_photos: bool) -> int:
    """保持日数を過ぎたものを消す。DB は、日数に関係なく最新の数世代を残す。"""
    days = config.NOTE_BACKUP_RETENTION_DAYS
    if days <= 0:
        return 0
    removed = 0
    cutoff = now.replace(tzinfo=None) - datetime.timedelta(days=days)
    for stamp, path in db_generations(root)[config.NOTE_BACKUP_KEEP_LATEST:]:
        if stamp < cutoff:
            shutil.rmtree(path)
            removed += 1
    if prune_photos:
        limit = time.time() - days * 86400
        for path in (root / "photos").rglob("*.age"):
            if path.stat().st_mtime < limit:
                path.unlink()
                removed += 1
    return removed


def run_project(project: Project, base: Path, now: datetime.datetime) -> Outcome:
    outcome = Outcome(project.name)
    root = base / project.name
    try:
        outcome.db_dir = str(backup_db(project, root, now))
        backup_photos(project, root, outcome)
        # 一覧が空・一部が失敗した日は、写真を消さない(一覧の取り違えで控えを失わないため)
        outcome.pruned = prune(root, now, outcome.photos_total > 0 and outcome.photos_failed == 0)
    except NoteBackupError as e:
        outcome.error = str(e)
    except OSError as e:
        outcome.error = f"NAS への書き込みなどに失敗しました({type(e).__name__}: {e.strerror})"
    return outcome


def perform_backup() -> list[Outcome]:
    """設定のある全プロジェクトの控えを取る。1つが失敗しても、残りは続ける。"""
    projects = load_projects()
    if not projects:
        return []
    # 未マウントのまま書くと、SD カードの空の /mnt/nas に書いて「成功」してしまう
    if not os.path.ismount(config.NAS_MOUNT_POINT):
        raise NoteBackupError("NAS がマウントされていません")
    now = get_now_jst()
    return [run_project(p, Path(config.NOTE_BACKUPS_DIR), now) for p in projects]


def stale_projects(max_age_hours: int) -> list[str]:
    """DB の控えが古い(または1つも無い)プロジェクトの名前。停止の検知に使う。"""
    limit = get_now_jst().replace(tzinfo=None) - datetime.timedelta(hours=max_age_hours)
    stale = []
    for project in load_projects():
        generations = db_generations(Path(config.NOTE_BACKUPS_DIR) / project.name)
        if not generations or generations[0][0] < limit:
            stale.append(project.name)
    return stale
