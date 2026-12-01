import errno
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
from typing import Dict, Optional, Any, Tuple

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# 自作モジュール
import config
from core import state_file
from core.heartbeat import log_daily_heartbeat
from core.logger import setup_logging
from core.database import save_log_generic
from core.utils import get_now_iso, retry_with_backoff, get_now_jst
from services import db_retention_service
from services.notification_service import send_push

# Issue #1155: DBバックアップの保持期間削除で、種類ごとに年数に関係なく残す最新の世代数の既定値。
# 実際の値は config.DB_BACKUP_KEEP_LATEST(環境変数で変更可、0 で無効)を実行時に読む。
# バックアップが DB_BACKUP_RETENTION_DAYS 以上止まったまま気づかないと、NAS 上の
# バックアップが全部消えてしまうのを防ぐ安全弁。通常時(毎日1世代)は保持期間の方が長いので効かない。
DB_BACKUP_KEEP_MIN_GENERATIONS: int = 7
# バックアップのファイル名に入る日時(`home_system_20261124_040000.db` / `devices_20261124_040000.json`)。
# これを除いた名前を「種類」とみなし、種類ごとに最新の世代を数える。
_BACKUP_TIMESTAMP_RE = re.compile(r"_\d{8}_\d{6}")

# 容量不足警告を出す使用率(超えたら1日1回)
NAS_FULL_ALERT_PERCENT: float = 90.0
# この使用率以上は定期レポート用の report ではなく error チャンネルへ送る
NAS_CRITICAL_PERCENT: float = 95.0
# 2026-12-01 の満杯障害: NAS の共有でごみ箱が有効だと、削除したファイルは trashbox へ
# 移るだけで空きが増えない(Issue #902 の再発)。NAS 上でこのGB以上を削除したのに、
# 使用量の減りが削除量のこの割合に満たなければ警告する。
CLEANUP_VERIFY_MIN_GB: float = 5.0
CLEANUP_VERIFY_MIN_RATIO: float = 0.5

# ロガー設定
logger = setup_logging("nas_monitor")

class NasMonitor:
    """NASの状態監視、ディスク使用量の確認、および障害復旧時の自動切り戻しを行うクラス"""
    
    def __init__(self) -> None:
        # Issue #663: 既定値の重複(config.py と同じ IP をここにも書く)を排した。
        # 未設定なら空文字で、check_ping() が疎通確認をスキップする。
        self.ip: str = getattr(config, "NAS_IP", "")
        self.mount_point: str = getattr(config, "NAS_MOUNT_POINT", "/mnt/nas")
        # NAS_PROJECT_ROOT は mount_point 配下のアプリ専用ディレクトリ(home_system)。
        # ASSETS_DIR 等はNAS未マウント時にフォールバックパスへ動的に切り替わるため、
        # 同期先には(現在値に依存しない)固定のNAS_PROJECT_ROOTを使う。
        self.nas_project_root: str = getattr(
            config, "NAS_PROJECT_ROOT", os.path.join(self.mount_point, "home_system")
        )
        self.fallback_dir: str = getattr(config, "FALLBACK_ROOT", "/tmp/temp_fallback")
        self.timeout: int = getattr(config, "NAS_CHECK_TIMEOUT", 5)
        self.write_check_retries: int = getattr(config, "NAS_WRITE_CHECK_RETRIES", 3)
        self.device_name: str = "BUFFALO LS720D"
        # /tmp はコンテナ/プロセス再起動で消える環境があり、そこに状態を置くと
        # 再起動のたびにヘルス状態がデフォルト(正常)へリセットされてしまう
        # (実際は障害中でも「正常」とみなされ、真の復旧時にフォールバック同期が
        # 行われなくなる)。永続化のためBASE_DIR配下のdataディレクトリに置く。
        self.state_file: str = os.path.join(
            getattr(config, "BASE_DIR", os.path.dirname(os.path.abspath(__file__))),
            "data", "nas_monitor_state.json"
        )

    def _load_state(self) -> Dict[str, Any]:
        """前回の監視状態をファイルから読み込む。

        Issue #653: ファイルが存在するのに読めない/JSONとして壊れている場合は、電源断等で
        書き込み途中のまま残った可能性が高い。以前はこの場合も「正常」にフォールバックしており、
        NAS 障害中に状態が壊れると「障害中だった」事実が失われて、復旧時のフォールバック同期
        (sync_fallback_data)がスキップされていた。破損時は安全側(異常継続扱い)に倒す。
        ファイルが無い(初回)場合だけ正常とみなす。
        """
        if not os.path.exists(self.state_file):
            return {"is_healthy": True}  # 初回(ファイル無し)は正常とみなす
        # #661: 読み書きは core/state_file.py(flock + tmp + os.replace)へ一本化した。
        # 破損時は sentinel を返すので、ここで異常継続側に倒す。
        sentinel = object()
        state = state_file.read_json(self.state_file, default=sentinel)
        if state is sentinel or not isinstance(state, dict):
            logger.error("State load error (異常継続扱いにフォールバック)")
            return {"is_healthy": False}
        return state

    def _save_state(self, state: Dict[str, Any]) -> None:
        """現在の監視状態をファイルへ保存する。

        Issue #653: 素の open('w') は書き込み途中のクラッシュ・電源断で不完全な JSON を残すため、
        一時ファイルに書き切って fsync したうえで os.replace で原子的に差し替える
        (switchbot_power_monitor._save_persisted_states と同じ方式)。
        """
        # #661: 書き込みは core/state_file.write_json_atomic に一本化(同じ tmp+fsync+replace 方式)。
        if not state_file.write_json_atomic(self.state_file, state):
            logger.error("State save error")

    def check_ping(self) -> bool:
        """NASへのPing疎通確認。

        Issue #663: NAS_IP が未設定の場合は ping せず True を返す。この戻り値は
        run() で check_mount()/check_write_permission() を実行するかどうかの
        ゲートになっているため、ここで False を返すと「アドレスを知らない」だけで
        NAS障害と判定され、通知を飛ばしてローカルフォールバックへ退避してしまう。
        マウント状態と書き込みテストが健全性判定の本体なので、そちらに委ねる。
        """
        if not self.ip:
            logger.debug("NAS_IP が未設定のため ping 疎通確認をスキップします(マウント/書き込みで判定)。")
            return True
        try:
            cmd = ["ping", "-c", "1", "-W", str(self.timeout), self.ip]
            # #651: -W は ping 自身の応答待ちしか縛らないため、ping プロセス自体が
            # 固まると呼び出し元(監視ループ)が戻らない。外側にも上限を置く。
            res = subprocess.run(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=self.timeout + 5,
            )
            return res.returncode == 0
        except subprocess.TimeoutExpired:
            logger.warning(f"Ping check timed out ({self.timeout + 5}s): {self.ip}")
            return False
        except Exception as e:
            logger.error(f"Ping check error: {e}")
            return False

    def check_mount(self) -> bool:
        """マウントポイントが正しくマウントされているか確認"""
        if not os.path.exists(self.mount_point):
            return False
        return os.path.ismount(self.mount_point)

    def _write_test_filename(self) -> str:
        """書き込みテスト用のファイル名を毎回一意に生成する。
        固定名を使い回すと、タイムアウトでサブプロセスをkillした際にremove()まで
        到達できずファイルが残留し、CIFS側のオープンハンドルが不整合な状態になる。
        次回以降のチェックが同じファイル名に対してこの不整合の解消待ち(oplock解放待ち)
        で再び時間がかかり、またkillされて残留する…という自己永続的な失敗ループに
        陥ることが実機調査で判明したため、毎回異なる名前を使って回避する。"""
        return f".write_test.{os.getpid()}.{time.time_ns()}"

    def check_write_permission(self) -> bool:
        """NASへの実際の書き込み・削除が可能かテストする。
        CIFSマウントがストールしていると open()/write()/remove() がブロックしたまま
        戻らず監視プロセスごとハングする恐れがあるため、別プロセスでI/Oを実行し
        タイムアウト付きで待ち受ける(タイムアウト時はプロセスをkillして戻る)。

        タイムアウトは、autofsがアイドル中にアンマウントした直後の再トリガーや
        NAS本体のディスクスピンアップにより発生することがあり、これは一過性の
        遅延であって恒久障害とは限らない(ENOENTでリトライ後に成功する
        config_init側の遅延と同種の事象)。そのため単発のタイムアウトで
        即座に「異常」と判定せず、Exponential Backoffで再試行する。

        各試行では毎回異なるファイル名を使う(_write_test_filename())。固定名を
        使い回すと、タイムアウトでサブプロセスをkillした際にremove()まで到達
        できずファイルが残留し、CIFS側のオープンハンドルが不整合な状態になる。
        次の試行(リトライ内・次回実行時のいずれも)が同じファイル名に対して
        この不整合の解消待ち(oplock解放待ち)で再び時間がかかり、またkillされて
        残留する…という自己永続的な失敗ループに陥ることが実機調査で判明した。"""
        script = (
            "import os, sys\n"
            "path = sys.argv[1]\n"
            "with open(path, 'w') as f:\n"
            "    f.write('health_check')\n"
            "os.remove(path)\n"
        )

        def _attempt() -> None:
            test_file = os.path.join(self.mount_point, self._write_test_filename())
            subprocess.run(
                [sys.executable, "-c", script, test_file],
                timeout=self.timeout,
                check=True,
                capture_output=True,
            )

        def _on_retry(attempt: int, delay: float, e: BaseException) -> None:
            logger.warning(
                f"⚠️ [Attempt {attempt + 1}/{self.write_check_retries}] "
                f"Write permission check timed out after {self.timeout}s "
                f"(NAS mount possibly still waking up). Retrying in {delay:.0f}s..."
            )

        try:
            # write_check_retries は「総試行回数」を表す既存の意味を維持するため、
            # retry_with_backoffの max_retries(初回を含まない追加リトライ回数)には
            # -1 したものを渡す。Exponential Backoff (1s, 2s, 4s, ...) は上限なし
            # (config.py側と異なり、CIFSストール解消までどれだけでも待たせたいため)。
            retry_with_backoff(
                _attempt,
                max_retries=self.write_check_retries - 1,
                retryable_exceptions=(subprocess.TimeoutExpired,),
                base_delay=1.0,
                on_retry=_on_retry,
            )
            return True
        except subprocess.TimeoutExpired:
            # 「起床待ちで失敗したのか」「本当に無応答なのか」を切り分けられるよう、
            # 最終失敗時のみ軽量なping/mount確認を添えてログに残す
            # (ping/mountが両方OKなら書き込みI/Oだけが遅い=ディスク起床待ちの可能性が高く、
            # pingすら通らなければネットワーク/NAS本体側の障害を疑う材料になる)。
            diag_ping_ok = self.check_ping()
            diag_mount_ok = self.check_mount() if diag_ping_ok else False
            logger.error(
                f"Write permission check timed out after {self.timeout}s "
                f"x {self.write_check_retries} attempts (NAS mount possibly stalled) "
                f"[diagnostic: ping={diag_ping_ok}, mount={diag_mount_ok}]"
            )
            return False
        except (subprocess.CalledProcessError, OSError) as e:
            logger.error(f"Write permission check error: {e}")
            return False

    def sync_fallback_data(self) -> None:
        """フォールバックディレクトリの assets データをNASへ安全に同期・移動する。

        FALLBACK_ROOT直下には last_memory_alert.txt / last_tv_lock.txt など、
        他モニターがローカル専用の状態管理に使うファイルも同居している。
        同期対象は本来NAS(ASSETS_DIR)に属するデータである assets サブディレクトリに限定し、
        それら無関係な状態ファイルを巻き込んで移動・削除しないようにする。
        """
        fallback_assets_dir = os.path.join(self.fallback_dir, "assets")
        if not os.path.exists(fallback_assets_dir) or not os.listdir(fallback_assets_dir):
            logger.debug("フォールバックディレクトリに同期対象のデータはありません。")
            return

        nas_assets_dir = os.path.join(self.nas_project_root, "assets")
        logger.info(f"Starting fallback data sync from {fallback_assets_dir} to {nas_assets_dir}")

        # rsyncを使用して安全に転送。--remove-source-filesで転送完了したファイルのみ元から削除
        cmd = [
            "rsync", "-av", "--remove-source-files",
            f"{fallback_assets_dir}/",
            f"{nas_assets_dir}/"
        ]

        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            if res.returncode == 0:
                logger.info("✅ NAS restored and fallback data synced.")

                # 通知（復旧および同期完了）
                send_push(
                    [{"type": "text", "text": f"🟢 【NAS復旧】\nNASの復旧と、ローカルからのデータ同期が完了しました。\nPath: {nas_assets_dir}"}],
                    target="discord", channel="report"
                )

                # rsync --remove-source-files は空ディレクトリを残すため、クリーンアップ
                self._cleanup_empty_dirs(fallback_assets_dir)
            else:
                logger.error(f"Sync failed with rsync error: {res.stderr}")
        except subprocess.TimeoutExpired:
            logger.error("Sync process exception: rsync timed out after 120s (NAS mount unresponsive)")
        except Exception as e:
            logger.error(f"Sync process exception: {e}")

    def _cleanup_empty_dirs(self, path: str) -> None:
        """指定パス配下の空ディレクトリを再帰的に削除する"""
        for root, dirs, files in os.walk(path, topdown=False):
            for d in dirs:
                dir_path = os.path.join(root, d)
                try:
                    os.rmdir(dir_path)
                except OSError as e:
                    # #450: 「ディレクトリが空でない」は無視してよい想定内のケースだが、
                    # 権限エラー等それ以外のOSErrorは種別を問わず握りつぶしていたため
                    # 気づけなかった。ENOTEMPTY以外はログに残す。
                    if e.errno != errno.ENOTEMPTY:
                        logger.warning(f"空ディレクトリの削除に失敗しました: {dir_path}: {e}")

    def get_disk_usage(self) -> Optional[Dict[str, float]]:
        """ディスク使用量を取得 (GB単位)

        書き込みチェックに失敗している間も呼ぶため、無応答の CIFS で監視ごと止まらないよう
        別スレッドで取得して `self.timeout` 秒だけ待つ(時間切れは None)。
        """
        outcome: Dict[str, Any] = {}

        def _probe() -> None:
            try:
                outcome["usage"] = shutil.disk_usage(self.mount_point)
            except Exception as e:
                outcome["error"] = e

        probe = threading.Thread(target=_probe, daemon=True)
        probe.start()
        probe.join(self.timeout)
        if probe.is_alive():
            logger.warning(f"Disk usage check timed out ({self.timeout}s): {self.mount_point}")
            return None
        try:
            if "error" in outcome:
                raise outcome["error"]
            total, used, free = outcome["usage"]
            return {
                "total_gb": round(total / (2**30), 2),
                "used_gb": round(used / (2**30), 2),
                "free_gb": round(free / (2**30), 2),
                "percent": round(used / total * 100, 1)
            }
        except Exception as e:
            logger.error(f"Disk usage check error: {e}")
            return None

    def cleanup_old_files(
        self, directory: str, retention_days: int, extensions: Optional[Tuple[str, ...]],
        keep_newest: int = 0,
    ) -> Dict[str, Any]:
        """指定ディレクトリ配下を再帰的に走査し、保持日数を超えたファイルを削除する。

        extensions が None の場合は拡張子で絞り込まず、ディレクトリ内の全ファイルを対象とする
        (ディレクトリ自体がバックアップ専用など、単一種類の成果物しか置かれないことが
        保証されている場合に使う。Issue #191)。

        keep_newest > 0 なら、ファイル名から日時(`_YYYYMMDD_HHMMSS`)を除いた種類ごとに、
        更新時刻の新しい順に keep_newest 件は保持日数に関係なく残す(Issue #1155。
        バックアップが保持日数以上止まったまま気づかないと、全世代が消えるのを防ぐ安全弁)。
        """
        result: Dict[str, Any] = {"deleted_count": 0, "freed_gb": 0.0}

        if not directory or not os.path.isdir(directory):
            return result

        cutoff = time.time() - (retention_days * 86400)
        freed_bytes = 0

        candidates: list[tuple[str, str]] = []
        for root, _dirs, files in os.walk(directory):
            for name in files:
                if extensions is not None and not name.lower().endswith(extensions):
                    continue
                candidates.append((root, name))

        protected: set[str] = set()
        if keep_newest > 0:
            families: Dict[str, list[tuple[float, str]]] = {}
            for root, name in candidates:
                path = os.path.join(root, name)
                try:
                    mtime = os.path.getmtime(path)
                except OSError:
                    continue
                family = os.path.join(root, _BACKUP_TIMESTAMP_RE.sub("", name))
                families.setdefault(family, []).append((mtime, path))
            for items in families.values():
                items.sort(reverse=True)
                protected.update(path for _mtime, path in items[:keep_newest])

        for root, name in candidates:
            path = os.path.join(root, name)
            if path in protected:
                continue
            try:
                if os.path.getmtime(path) < cutoff:
                    size = os.path.getsize(path)
                    os.remove(path)
                    result["deleted_count"] += 1
                    freed_bytes += size
            except OSError as e:
                logger.warning(f"Cleanup skip (error): {path}: {e}")

        result["freed_gb"] = round(freed_bytes / (2**30), 2)
        return result

    def run_retention_cleanup(self) -> float:
        """保持期間を超えたNVR録画・カメラスナップショット・DBバックアップを削除する。

        Returns:
            float: NAS(マウントポイント配下)で削除したファイルの合計サイズ(GB)。
        """
        targets = [
            ("NVR録画", getattr(config, "NVR_RECORD_DIR", None),
             getattr(config, "RECORDING_RETENTION_DAYS", 30), (".mp4",)),
            ("スナップショット", os.path.join(getattr(config, "ASSETS_DIR", ""), "snapshots"),
             getattr(config, "RECORDING_RETENTION_DAYS", 30), (".jpg", ".jpeg")),
            # Issue #537: camera_monitor は起動時に NAS が落ちていると FALLBACK_ROOT/assets/snapshots
            # に書き続け(ASSETS_DIR は import 時に1回だけ解決)、sync_fallback_data は
            # 「異常→正常」遷移時にしか rsync しないため、その後に書かれた退避ファイルは
            # 誰にも掃除されず SD カードに蓄積していた。退避先も同じ保持期間で削除する。
            ("スナップショット(ローカル退避)",
             os.path.join(getattr(config, "FALLBACK_ROOT", ""), "assets", "snapshots"),
             getattr(config, "RECORDING_RETENTION_DAYS", 30), (".jpg", ".jpeg")),
            # タイムラプス動画の生成先(monitors/smart_timelapse_generator.pyの
            # setup_directories)はNAS(config.ASSETS_DIR)ではなくローカルの
            # config.BASE_DIR/assets/timelapse であり、以前はここがNAS側の
            # パスを指していたため、誰も書かないディレクトリを掃除し、誰も
            # 掃除しないローカルディレクトリにファイルが無限蓄積していた
            # (Issue #171)。生成先と同じローカルパスに修正する。
            ("タイムラプス動画", os.path.join(getattr(config, "BASE_DIR", ""), "assets", "timelapse"),
             getattr(config, "RECORDING_RETENTION_DAYS", 30), (".mp4", ".jpg")),
            # DB_BACKUPS_DIR は services/backup_service.py の Phase 2 (DBダンプ)と
            # _backup_config_files (config.BACKUP_FILES 中のDB以外のファイル、例:
            # config.py/.env/devices.json) の両方の出力専用ディレクトリであり、
            # 拡張子は .db に限らない (.env はコピー時に拡張子なしのファイル名になる)。
            # 以前は .db のみを削除対象としていたため、設定ファイルのバックアップ
            # コピーは一切削除されず無限に蓄積していた(Issue #191)。このディレクトリは
            # バックアップ専用でバックアップ以外のファイルが置かれることはないため、
            # 拡張子で絞り込まず全ファイルを対象にする。
            ("DBバックアップ", getattr(config, "DB_BACKUPS_DIR", None),
             getattr(config, "DB_BACKUP_RETENTION_DAYS", 30), None,
             getattr(config, "DB_BACKUP_KEEP_LATEST", DB_BACKUP_KEEP_MIN_GENERATIONS)),
            # #359: 録画VOD用のキャッシュ(BASE_DIR/data/hls_streams/vod/<cam>/)。
            # 以前は services/camera_service.py が ffmpeg で .ts/.m3u8/concat_*.txt
            # (1日分で数GB〜数十GB)をここへ生成しており、どこにも削除経路が無かった。
            # Issue #1091 で生成処理は廃止し、今は services/record_playlist_service.py の
            # 録画索引(index_<日付>.json、小さい)だけが置かれる。旧方式の残りと索引を
            # 短い保持期間で削除する(索引は消えても次の閲覧時に作り直される)。
            ("録画VODキャッシュ",
             os.path.join(getattr(config, "BASE_DIR", ""), "data", "hls_streams", "vod"),
             getattr(config, "HLS_VOD_RETENTION_DAYS", 3), (".ts", ".m3u8", ".txt", ".json")),
        ]

        summary_lines = []
        nas_prefix = os.path.join(self.mount_point, "")
        nas_freed_gb = 0.0
        for label, directory, retention_days, extensions, *rest in targets:
            if not directory:
                continue
            keep_newest = rest[0] if rest else 0
            result = self.cleanup_old_files(directory, retention_days, extensions, keep_newest=keep_newest)
            if directory.startswith(nas_prefix):
                nas_freed_gb += result["freed_gb"]
            if result["deleted_count"] > 0:
                logger.info(
                    f"🗑️ Cleanup {label} ({directory}): "
                    f"removed {result['deleted_count']} files, freed {result['freed_gb']} GB"
                )
                summary_lines.append(f"- {label}: {result['deleted_count']}件 / {result['freed_gb']}GB")

        # Issue #733 (AUDIT-003): ここまでの削除対象はすべて「ファイル」で、
        # SQLite の「行」を消す経路はリポジトリ内に1つも無かった。同じ1日1回の
        # タイミングで行の保持期間削除も行う。既定(DB_ROW_RETENTION_ENABLED=false)は
        # ドライランで、削除予定件数を数えて報告するだけで1行も消さない。
        summary_lines.extend(self._run_db_row_retention())

        if summary_lines:
            send_push(
                [{"type": "text", "text": "🗑️ **古いファイルの自動削除**\n" + "\n".join(summary_lines)}],
                target="discord", channel="report"
            )
        return nas_freed_gb

    def _run_cleanup_and_verify(self, before: Dict[str, float]) -> Dict[str, float]:
        """保持期間削除を実行し、削除したぶん NAS の空きが増えたかを確かめる。

        録画は削除の間も増えるが、削除にかかる時間の増分は削除量に比べて小さい。

        Returns:
            Dict[str, float]: 削除後の使用量(取得できなければ削除前の値)。
        """
        freed_gb = self.run_retention_cleanup() or 0.0
        after = self.get_disk_usage()
        if after is None:
            return before
        decreased_gb = before["used_gb"] - after["used_gb"]
        if freed_gb >= CLEANUP_VERIFY_MIN_GB and decreased_gb < freed_gb * CLEANUP_VERIFY_MIN_RATIO:
            msg = (
                "⚠️ **NASの空きが増えていません**\n"
                f"保持期間削除で {freed_gb:.1f} GB 削除しましたが、使用量の減少は {decreased_gb:.1f} GB です。\n"
                "NASの共有フォルダーのごみ箱(trashbox)が有効になっていないか確認してください。\n"
                f"使用率: {after['percent']:.1f}% (残り {after['free_gb']} GB)"
            )
            logger.warning(msg.replace("\n", " "))
            send_push([{"type": "text", "text": msg}], target="discord", channel="error")
        return after

    def _alert_capacity_while_unhealthy(
        self, usage: Optional[Dict[str, float]], state: Dict[str, Any]
    ) -> None:
        """書き込みチェックに失敗している間も、使用率が高ければ1日1回知らせる。

        満杯になると書き込みチェック自体が通らなくなりうるため、正常時だけの警告では
        原因が容量だと分からない(2026-12-01 の障害)。
        """
        if not usage or usage["percent"] <= NAS_FULL_ALERT_PERCENT:
            return
        today_str = get_now_jst().strftime("%Y-%m-%d")
        if state.get("last_full_alert_date") == today_str:
            return
        msg = (
            "🔴 **容量不足警告(NAS異常中)**\n"
            f"デバイス: {self.device_name}\n"
            "NASへの書き込みに失敗しており、容量不足が原因の可能性があります。\n"
            f"💾 使用率: {usage['percent']:.1f}% (残り {usage['free_gb']} GB)\n"
            "NASの管理画面で使用量とごみ箱を確認してください。"
        )
        send_push([{"type": "text", "text": msg}], target="discord", channel="error")
        state["last_full_alert_date"] = today_str
        self._save_state(state)

    def _run_db_row_retention(self) -> list[str]:
        """SQLite の行の保持期間削除を実行し、通知に載せる行を返す (Issue #733)。

        DB 側の失敗を捕まえているのは、ファイル削除の集計結果(この時点で削除は
        既に済んでいる)の通知まで道連れにしないため。捕捉を sqlite3.Error と OSError に
        絞っているのは、この経路で現実に起きるのが「DB のロック・破損」と
        「バックアップ先(NAS)が見えない」の2種だからで、それ以外の例外は
        バグとして呼び出し元へ伝播させる(握り潰すと気づけない)。
        失敗は logger.error 経由で Discord の error チャンネルへ流れる。
        """
        try:
            outcome = db_retention_service.run_db_retention()
            return db_retention_service.format_summary_lines(outcome)
        except (sqlite3.Error, OSError) as e:
            logger.error(f"❌ DBの行の保持期間削除に失敗しました: {e}")
            return []

    def save_to_db(self, ping_ok: bool, mount_ok: bool, usage: Optional[Dict[str, float]]) -> None:
        """状態をDBに保存"""
        # 取得できなかったときは 0% ではなく NULL(グラフ・カードは欠測として扱う)
        percent = usage['percent'] if usage else None
        save_log_generic(
            config.SQLITE_TABLE_SENSOR,
            ["timestamp", "device_name", "device_id", "device_type", "contact_state", "nas_usage_percent"],
            (
                get_now_iso(),
                "NAS_Monitor",
                self.ip,
                "Server",
                "mounted" if mount_ok else "unmounted",
                percent
            )
        )

        # ダッシュボードのNASステータスカード(views/dashboard/summary.py)・
        # NAS状態パネル(views/dashboard/log_tab.py)は device_records ではなく
        # config.SQLITE_TABLE_NAS(=nas_records)を読むが、以前はこのテーブルへ
        # INSERTする本番コードが存在せず、常に「データなし」表示のままだった
        # (Issue #168)。nas_records のスキーマ(status_ping/status_mount は
        # 'OK'/'NG' の文字列)に合わせて書き込む。
        save_log_generic(
            getattr(config, "SQLITE_TABLE_NAS", "nas_records"),
            ["timestamp", "device_name", "ip_address", "status_ping", "status_mount",
             "total_gb", "used_gb", "free_gb", "percent"],
            (
                get_now_iso(),
                self.device_name,
                self.ip,
                "OK" if ping_ok else "NG",
                "OK" if mount_ok else "NG",
                usage['total_gb'] if usage else None,
                usage['used_gb'] if usage else None,
                usage['free_gb'] if usage else None,
                percent
            )
        )

    def run(self) -> None:
        """NASの状態監視、復旧検知、およびディスク使用量の確認を実行する。"""
        
        ping_ok = self.check_ping()
        mount_ok = self.check_mount() if ping_ok else False
        write_ok = self.check_write_permission() if mount_ok else False
        
        is_currently_healthy = ping_ok and mount_ok and write_ok
        previous_state = self._load_state()
        was_healthy = previous_state.get("is_healthy", True)

        # 1. 状態遷移の検知（正常 -> 異常：フォールバック移行時）
        if not is_currently_healthy and was_healthy:
            # チャンネル再設計(2026-09): 直後にsend_push(channel="error")で同じ内容を
            # 明示送信するため、catch-all側はopt-outする(付けないと#alertsと#operations
            # の両方に同じ障害が別々に届いてしまう)。
            logger.error(
                f"❌ NAS connection lost or write failed. Falling back to local storage. (Ping: {ping_ok}, Mount: {mount_ok}, Write: {write_ok})",
                extra={"skip_discord": True},
            )
            send_push(
                [{"type": "text", "text": f"🚨 【NAS障害】\nNASへのアクセスが失われました。\nローカルフォールバックへ移行します。\nIP: {self.ip}"}],
                target="discord", channel="error"
            )
            previous_state["is_healthy"] = False
            self._save_state(previous_state)

        # 2. 状態遷移の検知（異常 -> 正常：NAS復旧時）
        elif is_currently_healthy and not was_healthy:
            logger.debug("NAS recovery detected. Initiating fallback data sync...")
            self.sync_fallback_data()
            previous_state["is_healthy"] = True
            self._save_state(previous_state)

        # DB記録
        usage = self.get_disk_usage() if mount_ok else None
        self.save_to_db(ping_ok, mount_ok, usage)

        # 異常継続中は容量の警告だけ出して終了（ログ汚染を防ぐ）
        if not is_currently_healthy:
            self._alert_capacity_while_unhealthy(usage, previous_state)
            return

        # 3. 正常継続時の定常チェック
        logger.debug("NAS mount and write permissions are normal.")

        if not usage:
            return

        # 通知判定 (容量不足または定期レポート)
        # Issue #592: 「8時以降」判定はJSTの8時を意図しており、ホストOSのタイムゾーン
        # 設定に依存するnaiveなdatetime.now()ではなく明示的にJSTの現在時刻を使う。
        now = get_now_jst()
        today_str = now.strftime("%Y-%m-%d")
        # 日次レポートも保持期間削除(#388)と同じ理由で「hour == 8」の一致判定ではなく
        # 「今日まだ送っていない かつ 8時以降」で判定する(7:5x → 9:0x とずれた日に
        # レポートが丸ごと飛んでいた)。
        is_report_time = now.hour >= 8 and previous_state.get("last_report_date") != today_str

        # 保持期間を超えた録画・バックアップの自動削除(1日1回)。
        # #388: 以前は「実行時刻の hour == 8」だけで判定していたが、scheduler の実行間隔は
        # 毎回 3600〜3610s と少しずつ後ろにずれるため、7:59 台の次が 9:00 台になる日は
        # 8時台の実行が無く、その日の削除がまるごとスキップされていた。状態ファイルに
        # 最終実行日を持ち、「今日まだ実行していない かつ 8時以降」で判定する。
        if now.hour >= 8 and previous_state.get("last_cleanup_date") != today_str:
            usage = self._run_cleanup_and_verify(usage)
            previous_state["last_cleanup_date"] = today_str
            self._save_state(previous_state)

        is_full = usage['percent'] > NAS_FULL_ALERT_PERCENT

        # 容量不足警告は使用率が高止まりしている間、実行のたび(約1時間おき)に届いて
        # 通知が埋もれるため、1日1回に絞る(Issue #902)。
        is_full_alert_due = is_full and previous_state.get("last_full_alert_date") != today_str

        if not is_full_alert_due and not is_report_time:
            return
        
        status_icon = "🔴" if is_full else "🟢"
        title = "容量不足警告" if is_full else "NAS稼働レポート"
        
        msg = (
            f"{status_icon} **{title}**\n"
            f"デバイス: {self.device_name} ({self.ip})\n"
            f"状態: 正常\n\n"
            f"💾 **ディスク使用率: {usage['percent']:.1f}%**\n"
            f"使用: {usage['used_gb']} GB / 全体: {usage['total_gb']} GB\n"
            f"(残り: {usage['free_gb']} GB)"
        )
        
        # チャンネル再設計(2026-09): 容量不足警告・定期レポートいずれも運用者向け
        # チャンネル(#operations)へ統合(以前は容量不足時のみ#alerts相当へ送っていた)。
        # ただし NAS_CRITICAL_PERCENT 以上は定期レポートに埋もれないよう error へ送る。
        channel = "error" if usage['percent'] >= NAS_CRITICAL_PERCENT else "report"
        send_push(
            [{"type": "text", "text": msg}],
            target="discord", channel=channel
        )
        if is_report_time:
            previous_state["last_report_date"] = today_str
        if is_full:
            previous_state["last_full_alert_date"] = today_str
        if is_report_time or is_full:
            self._save_state(previous_state)

if __name__ == "__main__":
    monitor = NasMonitor()
    monitor.run()
    # 正常時は無音(レポートは Discord のみ)のため、生存確認として1日1回だけ INFO を出す(Issue #1042)
    log_daily_heartbeat("nas_monitor", logger)
