# MY_HOME_SYSTEM/monitors/health_watch.py
"""ラズパイ一次ヘルスチェック(毎時cron想定)。

docs/runbooks/raspi_claude_log_monitoring.md の「層1: 検知」の実装。
scheduler_boot.py 配下の監視群(server_watchdog等)は home_system.service と
同じプロセスツリーで動くためサービスごと落ちると一緒に停止するが、
本スクリプトはcron駆動でサービスから独立しており、その穴を塞ぐ。

チェック内容(いずれも決定論的でLLMは使わない):
  1. home_system.service が active か
  2. unified_server が HTTP に応答し、DBまで到達する経路も 200 を返すか
     (Issue #735: 「プロセスは生きているが全APIが500」を検知する唯一の経路)
  3. journalctl (home_system.service) に前回マーカー以降の err..emerg 出力があるか
  4. logs/*.log に前回マーカー以降の ERROR/CRITICAL 行があるか
  5. ルートディスク使用率が閾値超過していないか
  6. メモリ使用率が閾値超過していないか
  7. NASがマウントされているか
  8. 実機構成(crontab / systemdユニット / logrotate設定)がリポジトリの deploy/ 配下と
     一致しているか(構成ドリフト検知。各READMEの「実機を変更したらこのファイルにも
     反映してコミットすること」を人手に頼らず機械的に検知する)
  9. `quest_data.QUESTS` と実機DBの `quest_master` が一致しているか
     (マスタデータのドリフト検知。Issue #700)
  10. カメラごとの常時録画(NVR)が止まっていないか(最新の録画ファイルが古すぎないか)
  11. 参照整合性が破れていないか(親が存在しない子行=孤児行。Issue #747)
  12. 実機のチェックアウトが upstream(origin/master)より遅れていないか
      (マージ済みの修正が実機で動いていない状態の検知。Issue #783)
  13. 稼働中のサーバープロセスが、起動後に更新されたコードを読み込めていないか
      (`git pull` 後の再起動漏れの検知)
  14. 実機の Python 版が `.python-version`(CI の版)とずれていないか
      (CI が通らない版の挙動差を見逃さないための検知。Issue #1033)
  15. TVプラグを切るときに、テレビを消せたか確認できていたか
      (点灯したまま100Vを断つと、休日13:59のプラグONで通電が戻った瞬間に
      テレビがオンへ復帰する=「休日の14時にテレビが勝手につく」の検知)
  16. DBバックアップが毎日作られているか(最新のバックアップが古すぎないか)
  17. 層2(自動調査)が続けて失敗していないか、起動したのに終わっていない調査が無いか
      (フックを設定しているときだけ。Issue #1338)

異常があれば notification_service 経由でDiscordのerrorチャンネルへ要約を通知する。
自動復旧(systemctl restart等)は行わない(ランブックのガードレール参照)。

層2(Issue #339): config.HEALTH_WATCH_INVESTIGATE_HOOK にスクリプトパスが
設定されている場合のみ、通知と同じ抑制の内側で自動調査フック
(scripts/claude_investigate.sh)を fire-and-forget 起動する。未設定なら
従来どおり検知・通知のみ。

層3(Issue #775): config.HEALTH_WATCH_DEADMAN_PING_URL が設定されている場合のみ、
本スクリプトの実行完了ごとに外部デッドマンスイッチ(healthchecks.io等)へ
ハートビートを送る(_ping_deadman_switch)。電源断・SDカード故障・ネットワーク断・
systemdごと巻き込むハングでcron自体が動かなくなると、通知を出す主体そのものが
止まるため上記チェック1〜17のDiscord通知では検知できない。外部サービス側で
ハートビートの途絶を検知させることでこの穴を塞ぐ(通知経路はDiscordに依存しない)。
未設定なら従来どおり送信しない。
"""

import datetime
import difflib
import fcntl
import glob
import hashlib
import os
import re
import shutil
import sqlite3
import subprocess
import sys
from typing import List, Optional, Tuple
from zoneinfo import ZoneInfo

import requests

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import config
import quest_data
from core import state_file
from core.database import get_ro_connection
from core.logger import setup_logging
from core.utils import get_now_jst
from services import db_retention_service, note_backup_service, recording_status_service
from services.notification_service import send_push
from services.system_maintenance_service import (
    DEPLOY_BRANCH, DEPLOY_STATE_FILE, PHASE_RESTARTING, PHASE_RUNNING,
)
from monitors.log_analyzer import LogAnalyzer

logger = setup_logging("health_watch")

# === 設定 ===
WATCH_SERVICE_NAME: str = "home_system.service"
DISK_THRESHOLD_PERCENT: float = 90.0
MEMORY_THRESHOLD_PERCENT: float = 90.0
# 前回チェック時刻マーカー(ランブックのマーカーファイル規約)
MARKER_FILE: str = os.path.join(config.LOG_DIR, ".claude_watch_marker")
# 同一内容の異常の再通知抑制状態
NOTIFY_STATE_FILE: str = os.path.join(config.LOG_DIR, ".claude_watch_notify_state")
# 同一の異常セットが継続している場合の再通知間隔(server_watchdogの6時間リマインダーと同思想)
RENOTIFY_INTERVAL_SEC: int = 6 * 3600
# 層2(自動調査)フックを同一の異常シグネチャで再起動しない期間の状態ファイル名(Issue #1030)。
# LOG_DIR は実行時に解決する(テストが config.LOG_DIR を差し替えるため定数にしない)。
INVESTIGATE_STATE_FILENAME: str = ".claude_watch_investigate_state"
# 調査済みの異常シグネチャでフックを再起動しない期間。RENOTIFY_INTERVAL_SEC(6時間)ごとの
# 再通知に連動して、同じ原因の調査が1日に何度も走るのを防ぐ。
INVESTIGATE_COOLDOWN_SEC: int = 24 * 3600
# 層2(自動調査)の対象外にする異常キー(Issue #1074)。通知は従来どおり出すが、原因が自明で
# 調査しても結論が出ない「遅れ・ドリフト」の類は、層2(claude -p、1回あたり上限 $2)を起動しない。
# 2026-10-31〜11-01 に層2が3回起動したが、いずれも実機の遅れ(repo_behind)・更新との競合
# (stale_code)・一過性の1件(app_logs)で、調査しても対処は決まっていた。
#   - repo_behind    : 実機が origin/master より遅れている → git pull で解消する
#   - stale_code     : 稼働中のサーバーが古いコード → 再起動で解消する
#   - deploy_config  : 実機の crontab/systemd/logrotate が deploy/ と食い違う → 反映で解消する
#   - python_version : 実機の Python が .python-version とずれる → 環境の作り直しで解消する
#   - tv_lock        : テレビのリモコン設定・プラグの電力取得の問題 → 記録された理由で解消する
#   - backup         : バックアップが止まっている → cron と logs/backup.log を見て解消する
#   - note_backup    : ノートシリーズの控えが止まっている → cron と logs/backup_note_supabase.log を見る
#   - investigate    : 層2そのものの停止 → 層2に調べさせても同じ理由で失敗する(Issue #1338)
# それ以外(service・api・journal・app_logs・disk・memory・nas・recording・quest_master・
# orphaned_rows)は原因が自明でないため、従来どおり層2の対象にする。
INVESTIGATE_NOTIFY_ONLY_KEYS: frozenset = frozenset(
    {"repo_behind", "stale_code", "deploy_config", "python_version", "tv_lock", "backup", "note_backup", "investigate"}
)
# 層2の停止検知(チェック17。Issue #1338)。過去にトークンの失効(401)と PATH の問題(127)で、
# 層2が失敗し続けているのに気づかない期間があった。起動時刻は本スクリプトが、結果は
# scripts/claude_investigate.sh が書く(時刻はどちらも epoch 秒)。
INVESTIGATE_LAUNCH_FILENAME: str = ".claude_investigate_launch"
INVESTIGATE_RESULT_FILENAME: str = ".claude_investigate_result"
# この回数続けて失敗したら異常とみなす(1回だけの失敗は、層2自身の通知に任せる)
INVESTIGATE_FAILURE_THRESHOLD: int = 2
# 起動からこの時間を過ぎても結果が無ければ、途中で止まったとみなす(層2の上限は既定15分)
INVESTIGATE_RESULT_GRACE_SEC: int = 2 * 3600
# 異常として出し続ける期間。次の異常が起きるまで層2は動かず、成功で解消できないため、
# いつまでも再通知しないよう区切る
INVESTIGATE_REPORT_WINDOW_SEC: int = 24 * 3600
# マーカーが無い初回実行時に遡る時間
DEFAULT_LOOKBACK_SEC: int = 3600
# 通知に載せるログ抜粋の最大文字数
SNIPPET_LIMIT: int = 400

# === 実機構成のドリフト検知 (チェック8) ===
# リポジトリで管理している実機構成と、実機に実際に導入されている内容の対応。
# 導入先パスは各READMEの導入手順(deploy/cron/README.md、
# MY_HOME_SYSTEM/deploy/systemd/README.md、同 logrotate/README.md)と一致させること。
REPO_ROOT: str = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HOME_SYSTEM_DIR: str = os.path.join(REPO_ROOT, "MY_HOME_SYSTEM")
# リポジトリ管理の crontab (crontab -l と突き合わせる)
TRACKED_CRONTAB: str = os.path.join(REPO_ROOT, "deploy", "cron", "crontab")
# (リポジトリ側ディレクトリ, globパターン, 実機側の導入先ディレクトリ)。
# リポジトリ側ディレクトリ内の各ファイルは、実機側の同名ファイルと突き合わせる。
TRACKED_CONFIG_DIRS: List[Tuple[str, str, str]] = [
    (os.path.join(HOME_SYSTEM_DIR, "deploy", "systemd"), "*.service", "/etc/systemd/system"),
    (os.path.join(HOME_SYSTEM_DIR, "deploy", "logrotate"), "*", "/etc/logrotate.d"),
]
# 構成ファイル比較で無視するファイル名(READMEは導入対象ではない)
CONFIG_IGNORE_BASENAMES: Tuple[str, ...] = ("README.md",)
# 通知に載せる差分行(+/-)の最大本数(ファイルごと)
DIFF_LINES_LIMIT: int = 3

# === マスタデータのドリフト検知 (チェック9) ===
# 通知に載せる quest_id の最大件数(これを超えた分は「ほかN件」に畳む)
QUEST_ID_LIST_LIMIT: int = 8

# === 常時録画の停止検知 (チェック10) ===
# 録画は nvr-*.service の ffmpeg が 600 秒ごとに "{YYYYMMDD}_{HHMMSS}.mp4" を新規作成する。
# 最新ファイル名の時刻がこれより古ければ「新しいセグメントが作られていない=録画停止」とみなす
# (分割間隔 10 分 + 再接続の待ち + 毎時実行の余裕)。
# 更新時刻(mtime)ではなくファイル名の時刻を使うのは、この NAS(CIFS)では書き込み中の
# ファイルの mtime が作成時刻のまま進まず、成長中かどうかの判定に使えないため。
RECORDING_STALE_SEC: int = 30 * 60
# Issue #894/#890: カメラへの接続が断続的に切れて再接続を繰り返す(フラッピング)と、短い
# セグメントが次々作られるため「最新ファイルの古さ」だけでは検知できない(2026-10-02 の
# parking は約13.5時間この状態で、チェック10が一度も発報しなかった)。正常時は10分ごとに
# 1本(120分で12〜13本)なので、直近120分のセグメント数がこれ以上なら異常とみなす。
RECORDING_FLAP_WINDOW_SEC: int = 120 * 60
RECORDING_FLAP_MIN_SEGMENTS: int = 16
# Issue #1173: 分割を検知したとき、録画ユニット(nvr-<フォルダ名>.service)の journal から数える
# ffmpeg/systemd の失敗の種類。(表示名, 意味, 照合する文字列)。どれが主かで、カメラ側の
# RTSP の停止・経路の問題・カメラ側の配信終了のどれなのかが通知だけで分かる。
RECORDING_FAILURE_PATTERNS: tuple = (
    ("RTSP閉塞", "Connection refused", ("Connection refused",)),
    ("経路断", "timed out / No route", ("Connection timed out", "No route to host")),
    ("配信終了", "Deactivated successfully", ("Deactivated successfully",)),
)
# 録画ファイル名(ffmpeg -strftime のローカル時刻)の解釈に使うタイムゾーン
JST = ZoneInfo("Asia/Tokyo")

# === 実機チェックアウトの遅れ検知 (チェック12) ===
# Issue #783: 2026-09-20 に実機が origin/master より5コミット遅れており、マージ済みの
# 録画停止検知(#716)が動かず、マイグレーション 0013 も未適用のまま放置されていた。
# 既存の仕組みはどれもこれを見ていない:
#   - deploy.sh --if-stale は「HEAD に対する dist の鮮度」しか見ない(HEAD 自体が古ければ最新と判定)
#   - チェック8(構成ドリフト)は crontab/systemd/logrotate が対象でコードの世代は見ない
#   - start_all.sh --prepare は .venv / dist の鮮度のみ
# fetch はネットワークに出るため、他の外部コマンドより短い上限を別に持つ。
GIT_FETCH_TIMEOUT_SEC: int = 20
# チェック13: 稼働中プロセスの起動時刻よりこの秒数を超えて新しいソースがあれば「古いコードで稼働中」とみなす。
# 起動直前の編集・ps の秒未満の丸めで誤検知しないための余裕。
STALE_CODE_GRACE_SEC: int = 60
# repo_behind で「実機の実行コードに影響しない」とみなすパスの接頭辞。遅れたコミットの変更が
# これらだけなら、Dependabot の auto-merge(.github/workflows の更新)のたびに通知と層2調査が
# 走るのを避けるため異常にしない。
# 更新実行中とみなす状態ファイルの鮮度。これより古い「実行中」は中断の取り残しとして無視する
# (取り残しで stale_code の検知が永久に止まらないようにする)。
DEPLOY_IN_PROGRESS_MAX_AGE_SEC: int = 600
REPO_BEHIND_IGNORABLE_PREFIXES: Tuple[str, ...] = (".github/", "docs/")
# チェック13: 通知に載せる「起動後に更新されたファイル」の最大件数
STALE_CODE_FILE_LIMIT: int = 3


# === Python 版の不一致検知 (チェック14) ===
# Issue #1033: 実機の .venv が Python 3.13 だったのに、.python-version と CI は 3.11 だった。
# CI は 3.11 でしか通らないため、3.13 固有の挙動差(削除された非推奨API・依存wheelの差)を
# 検知できず、ログを掘って初めて気づいた。run_task.sh は MY_HOME_SYSTEM/.venv の python で
# 本スクリプトを起動するため、実行中の sys.version_info が実機サーバーの版と一致する。
PYTHON_VERSION_FILE: str = os.path.join(REPO_ROOT, "MY_HOME_SYSTEM", ".python-version")


def _read_expected_python_version() -> Optional[tuple[int, int]]:
    """`.python-version` の先頭2要素(major, minor)を返す。無い・解析できない場合は None。"""
    try:
        with open(PYTHON_VERSION_FILE, encoding="utf-8") as f:
            raw = f.read().strip()
    except OSError:
        return None
    m = re.match(r"^(\d+)\.(\d+)", raw)
    if not m:
        logger.warning(f"⚠️ {PYTHON_VERSION_FILE} の内容を解析できません: {raw[:40]!r}")
        return None
    return int(m.group(1)), int(m.group(2))


def check_python_version_drift(running: Optional[tuple[int, int]] = None) -> Optional[str]:
    """実行中の Python の major.minor が `.python-version` と一致しているかを確認する。

    **検知のみ**(チェック12・13と同じ。ランブックのガードレール)。どちらに揃えるか
    (実機の .venv を作り直す / `.python-version`・CI・CLAUDE.md を実態に合わせる)は
    運用判断なので、通知文に両方の選択肢を載せる。`.python-version` が無い・解析できない
    場合は「判定できない」としてスキップする。patch 版の違いは見ない。

    Args:
        running: テスト用の上書き。省略時は実行中の `sys.version_info` を使う。
    """
    expected = _read_expected_python_version()
    if expected is None:
        return None
    if running is None:
        running = (sys.version_info.major, sys.version_info.minor)
    if running == expected:
        return None
    return (
        f"実機の Python が {running[0]}.{running[1]} で、.python-version/CI の "
        f"{expected[0]}.{expected[1]} と一致しません(CIが通らない版の挙動差を検知できません):\n"
        f"  → 実機の .venv を {expected[0]}.{expected[1]} で作り直す、または .python-version・"
        f"test.yml・CLAUDE.md を {running[0]}.{running[1]} に揃える"
    )


# === DBバックアップの停止検知 (チェック16) ===
# `backup_service.perform_backup` は「失敗したとき」しか通知しないので、cron が起動しない・
# 途中で固まる等で「動いていないとき」は誰も気づけず、復元が必要になって初めて分かる。
# 毎日 04:00 の1回が抜けたら当日中に知らせる(24時間 + 所要時間と再実行の余裕)。
BACKUP_STALE_HOURS: int = 30


def check_backup_stale() -> str | None:
    """最新のDBバックアップが古すぎないか(毎日のバックアップが止まっていないか)を確認する。

    判定は行削除の前提条件と同じ `db_retention_service.recent_backup` に任せる。
    NAS 未マウント時はチェック7が、NAS が応答しないときはチェック10が報告するため、
    ここでは判定しない。
    """
    if not os.path.ismount(config.NAS_MOUNT_POINT):
        return None
    try:
        ok, detail = db_retention_service.recent_backup(BACKUP_STALE_HOURS)
    except OSError as e:
        logger.warning(f"DBバックアップの保存先を読めません: {e}")
        return None
    if ok:
        return None
    return (
        f"DBバックアップが作られていない可能性があります: {detail}\n"
        "  → `logs/backup.log` と crontab を確認し、ダッシュボードの「今すぐバックアップ」で取り直してください"
    )


# === ノートシリーズの控えの停止検知 (チェック18。AsaNote#700) ===
def check_note_backup_stale() -> str | None:
    """ノートシリーズ(Supabase)の控えが、毎晩取れているかを確認する(.env が未設定なら対象外)。"""
    if not os.path.ismount(config.NAS_MOUNT_POINT):
        return None
    try:
        stale = note_backup_service.stale_projects(BACKUP_STALE_HOURS)
    except note_backup_service.NoteBackupError as e:
        return f"ノートシリーズの控えの設定に誤りがあります: {e}"
    except OSError as e:
        logger.warning(f"ノートシリーズの控えの保存先を読めません: {e}")
        return None
    if not stale:
        return None
    return (
        f"ノートシリーズの控えが {BACKUP_STALE_HOURS} 時間以上取れていません: {', '.join(stale)}\n"
        "  → `logs/backup_note_supabase.log` と crontab を確認してください(docs/runbooks/note_backup.md)"
    )


# === テレビを消しそこなったままプラグを切った検知 (チェック15) ===
# `services/switchbot_service.turn_off_tv_gracefully` が、プラグを切る直前に
# テレビを消せたかどうかを config.TV_UNGRACEFUL_CUT_FILE へ毎回書く。点灯したまま
# 100Vを断つと、休日13:59のプラグONで通電が戻った瞬間にテレビがオンへ復帰するため
# (「休日の14時にテレビが勝手につく」)、消しそこなった事実をここで拾う。
# **検知のみ**(リモコン設定を入れる・プラグの電力取得を直すのは運用判断)。
# 記録は次に消せた時点で正常へ上書きされるので、理由が残っている間は未解消とみなす。


def check_tv_ungraceful_cut() -> Optional[str]:
    """TVプラグを切るときにテレビを消せたか確認できていたかを見る。

    TVプラグ自体を使っていない環境(`config.TV_PLUG_DEVICE_ID` 未設定)では判定しない。
    記録が無い(まだ一度も切っていない)場合もスキップする。
    """
    if not getattr(config, "TV_PLUG_DEVICE_ID", None):
        return None
    state = state_file.read_json(config.TV_UNGRACEFUL_CUT_FILE)
    if not isinstance(state, dict):
        return None
    reason = state.get("reason")
    if not reason:
        return None
    detail = str(state.get("detail") or reason)
    when = ""
    try:
        at = datetime.datetime.fromisoformat(str(state.get("at")))
        when = at.strftime("%m/%d %H:%M")
    except (TypeError, ValueError):
        pass
    head = f"テレビを消せたか確認できないままプラグを切りました({when})" if when else (
        "テレビを消せたか確認できないままプラグを切りました"
    )
    return (
        f"{head}: {detail}\n"
        "  → このまま通電を断つと、休日13:59のプラグONでテレビがオンに戻ります"
        "(.env の TV_NATURE_REMO_LOCATION / TV_REMO_SIGNAL_ID / TV_REMO_APPLIANCE_ID を確認)"
    )


def _read_marker() -> datetime.datetime:
    """前回チェック完了時刻を読む。無ければ既定の遡り時間で補完する。

    Issue #661: 読み書きは core/state_file.py へ寄せた(書き込みは tmp + fsync +
    os.replace の原子的差し替えになる)。ファイル自体が無い/壊れている場合に
    既定の遡り時間へ倒す方針は従来どおり。
    """
    raw = state_file.read_text(MARKER_FILE)
    if raw:
        try:
            return datetime.datetime.fromisoformat(raw)
        except ValueError:
            pass
    return datetime.datetime.now() - datetime.timedelta(seconds=DEFAULT_LOOKBACK_SEC)


def _write_marker(dt: datetime.datetime) -> None:
    state_file.write_text_atomic(MARKER_FILE, dt.isoformat())


# Issue #651: 外部コマンドの待ち時間上限(秒)。systemd/journald が応答しない状況で無限待ちになると、
# 毎時 cron の次回起動と重なって多重起動する(下記 LOCK_FILE と合わせて防ぐ)。
SUBPROCESS_TIMEOUT_SEC: int = 30
# 多重起動防止のロックファイル(cron 起動。他の長時間スクリプトと同じ flock LOCK_NB 方式)
LOCK_FILE: str = os.path.join(config.BASE_DIR, ".health_watch.lock")


def check_service_active() -> Optional[str]:
    """home_system.service の稼働確認。activeでなければ異常。"""
    res = subprocess.run(
        ["systemctl", "is-active", WATCH_SERVICE_NAME],
        capture_output=True, text=True, check=False, timeout=SUBPROCESS_TIMEOUT_SEC,
    )
    status = res.stdout.strip() or "unknown"
    if status != "active":
        return f"{WATCH_SERVICE_NAME} が active ではありません (状態: {status})"
    return None


def check_journal_errors(since: datetime.datetime) -> Optional[str]:
    """journalctlで前回マーカー以降のエラーを確認する。

    次の2種類を見る:

    1. systemd 自身が err..emerg で記録したもの(ユニットの異常終了等)。
    2. サービスの標準出力・標準エラー経由の行。journald はこれらを priority info で
       記録するため 1. の `-p err..emerg` では一切拾えない。2026-09-19 に
       home_system.service を Type=simple(Issue #646)へ移行した後、未捕捉例外の
       トレースバックや basicConfig のままのライブラリログ(`ERROR:zeep...` 等)は
       journal にしか残らなくなった(以前は start_all.sh が logs/server_boot.log へ
       リダイレクトしており、check_app_logs のキーワード判定で拾えていた)。
       ここで内容を見て判定しないと、子プロセス(camera_monitor/scheduler_boot)の
       クラッシュ直前のトレースバック等を層1が検知できない。
       core.logger の書式の行は logs/*.log にも出ていて check_app_logs が判定するので
       二重計上しないよう除外し、それ以外を LogAnalyzer と同じ基準で判定する。
    """
    since_str = since.strftime("%Y-%m-%d %H:%M:%S")
    res = subprocess.run(
        [
            "journalctl", "-u", WATCH_SERVICE_NAME, "--no-pager",
            "--since", since_str,
            "-p", "err..emerg", "-n", "100",
        ],
        capture_output=True, text=True, check=False, timeout=SUBPROCESS_TIMEOUT_SEC,
    )
    lines = [
        ln for ln in res.stdout.strip().splitlines()
        if ln and not ln.startswith("--")  # "-- No entries --" 等の区切り行を除外
    ]

    stdio_errors = _journal_stdio_errors(since_str)

    parts = []
    if lines:
        snippet = "\n".join(lines[-3:])[:SNIPPET_LIMIT]
        parts.append(f"journalctl に err 以上のログが {len(lines)} 行あります:\n{snippet}")
    if stdio_errors:
        snippet = "\n".join(stdio_errors[-3:])[:SNIPPET_LIMIT]
        parts.append(
            f"サービスの標準出力/標準エラー(journal)にエラー行が {len(stdio_errors)} 行あります:\n{snippet}"
        )
    return "\n".join(parts) if parts else None


def _journal_stdio_errors(since_str: str) -> list[str]:
    """journal に残ったサービスの標準出力/標準エラーのうち、エラーと判定される行を返す。"""
    res = subprocess.run(
        [
            "journalctl", "-u", WATCH_SERVICE_NAME, "--no-pager",
            "--since", since_str, "-o", "cat", "-n", "2000",
        ],
        capture_output=True, text=True, check=False, timeout=SUBPROCESS_TIMEOUT_SEC,
    )
    analyzer = LogAnalyzer(days_back=0)
    core_logger_line = LogAnalyzer.LEVEL_PATTERNS[0]
    errors = []
    for ln in res.stdout.splitlines():
        if not ln.strip() or ln.startswith("--"):
            continue
        # core.logger の書式の行は logs/*.log 側で check_app_logs が見る(二重計上しない)
        if core_logger_line.match(ln):
            continue
        if any(ignore in ln for ignore in analyzer.IGNORE_PATTERNS):
            continue
        if analyzer._classify_line(ln) == "error":
            errors.append(ln.strip())
    return errors


def check_app_logs(since: datetime.datetime) -> Optional[str]:
    """logs/*.log の前回マーカー以降の ERROR/CRITICAL 行を確認する。

    キーワード・除外パターン・タイムスタンプ解析は週次の log_analyzer と
    判定基準を揃えるため、LogAnalyzer をそのまま流用する(WARNINGは週次に任せ、
    ここではエラーのみを異常とみなす)。
    """
    analyzer = LogAnalyzer(days_back=0)
    analyzer.start_date = since  # 「過去N日」ではなく前回マーカー以降だけを見る
    # 自分自身のログ行は対象外にする(通知失敗時のERRORログが共通ログファイル
    # home_system.log 経由で翌回の自分のチェックに引っかかる自己発火を防ぐ)
    analyzer.IGNORE_PATTERNS = analyzer.IGNORE_PATTERNS + ["health_watch"]
    for filepath in glob.glob(os.path.join(config.LOG_DIR, "*.log")):
        # run_task.shが書くERROR行(タイムスタンプなし)での自己発火も防ぐ。
        # claude_investigate.log は層2フック(_run_investigation_hook)自身の出力先で、
        # 調査結果の本文に "ERROR"/"Traceback" 等の語が含まれるのが常態のため、これを
        # 読むと翌回のチェックが「新規エラー」として再発報→再度フック起動→さらに出力、
        # という自己増殖ループになる(runbook/コメントは除外済みと記していたが未実装だった)。
        if os.path.basename(filepath) in ("health_watch.log", "claude_investigate.log"):
            continue
        # Issue #339層2調査で発覚: pip_install.log等、行に一切タイムスタンプが
        # 無いファイルは LogAnalyzer._analyze_file 内の effective_dt が常に None に
        # なり、start_date によるフィルタ(121行目)が効かないため、ファイルの中身が
        # 更新されなくても毎回無条件に「新規エラー」として再カウントされてしまう
        # (恒久的な誤検知・再通知抑制期間明けの誤通知)。週次の LogAnalyzer.run_analysis
        # と同じ mtime 足切りをここでも適用し、前回マーカー以降に更新されていない
        # ファイルは解析対象から除外する。
        if not analyzer._is_recent_file(filepath):
            continue
        analyzer._analyze_file(filepath)

    errors = {f: d for f, d in analyzer.report_data.items() if d["errors"] > 0}
    if errors:
        details = []
        for filename, data in list(errors.items())[:5]:
            line = f"{filename}: {data['errors']}件"
            if data.get("last_error"):
                line += f" (例: {data['last_error'][:120]})"
            details.append(line)
        return "アプリログにエラーがあります:\n" + "\n".join(details)
    return None


def check_disk_usage() -> Optional[str]:
    """ルートディスク使用率の閾値チェック(analysis_serviceと同じ取得方法)。"""
    total, used, _free = shutil.disk_usage("/")
    percent = (used / total) * 100
    if percent >= DISK_THRESHOLD_PERCENT:
        return f"ディスク使用率が {percent:.1f}% です (閾値 {DISK_THRESHOLD_PERCENT:.0f}%)"
    return None


def check_memory_usage() -> Optional[str]:
    """メモリ使用率の閾値チェック(analysis_serviceと同じ free -m 方式)。"""
    res = subprocess.run(["free", "-m"], capture_output=True, text=True, check=False, timeout=SUBPROCESS_TIMEOUT_SEC)
    lines = res.stdout.strip().split("\n")
    if len(lines) < 2:
        raise RuntimeError("free -m の出力を解析できません")
    parts = lines[1].split()
    total = int(parts[1])
    used = int(parts[2])
    percent = (used / total) * 100 if total > 0 else 0
    if percent >= MEMORY_THRESHOLD_PERCENT:
        return f"メモリ使用率が {percent:.1f}% です (閾値 {MEMORY_THRESHOLD_PERCENT:.0f}%)"
    return None


def check_nas_mount() -> Optional[str]:
    """NASマウントの確認。"""
    if not os.path.ismount(config.NAS_MOUNT_POINT):
        return f"NAS ({config.NAS_MOUNT_POINT}) がマウントされていません"
    return None


def check_api_responsive() -> Optional[str]:
    """unified_server に実際に HTTP を投げ、「機能している」ことを確認する。

    Issue #735 (AUDIT-005): check_service_active(systemctl is-active)も
    server_watchdog(systemctl + pgrep)も「プロセスが生きているか」しか見ていない。
    マイグレーション失敗(unified_server.py の lifespan が意図的にこの状態を作る)・
    DBファイルの破損や権限異常・SQLite の恒久ロック・イベントループの停止は、いずれも
    「プロセスは生存しているが全APIが500」という状態になり、どの監視も緑を報告していた。

    health_watch は cron 駆動でサーバーのプロセスツリーから完全に独立した唯一の監視
    であるため、ここに HTTP プローブを置くのが最も到達範囲が広い。

    2本叩く:
      - GET /health       … readiness。migration 失敗時は 503 を返す(同 Issue で対応)
      - GET /api/quest/data … DB まで到達する経路(/health は DB を触らないため)
    """
    base = config.HEALTH_WATCH_PROBE_BASE_URL.rstrip("/")
    probes = (
        ("/health", config.HEALTH_WATCH_PROBE_TIMEOUT_SEC),
        ("/api/quest/data", config.HEALTH_WATCH_PROBE_DB_TIMEOUT_SEC),
    )
    for path, timeout in probes:
        try:
            res = requests.get(f"{base}{path}", timeout=timeout)
        except requests.exceptions.RequestException as e:
            return f"GET {path} へのHTTPプローブが失敗しました: {type(e).__name__}: {e}"
        if res.status_code != 200:
            # 本文はそのまま通知に載るため、長すぎる HTML 等を切り詰める
            body = (res.text or "").strip().replace("\n", " ")[:200]
            return f"GET {path} が {res.status_code} を返しました: {body}"
    return None


def _recording_times(folder: str, now: datetime.datetime) -> list[datetime.datetime]:
    """録画フォルダの当日・前日のセグメント開始時刻(ファイル名から、JST)を新しい順に返す。

    実装は `services/recording_status_service.py` にある(ダッシュボードの「🎥 カメラ」カードが
    同じ読み方で録画の状態を出すため、片方だけ直して食い違うのを防ぐ)。
    """
    return recording_status_service.recording_times(folder, now)


def _latest_recording_time(folder: str, now: datetime.datetime) -> datetime.datetime | None:
    """録画フォルダの最新セグメントの開始時刻を返す。無ければNone。"""
    times = _recording_times(folder, now)
    return times[0] if times else None


def check_recording_stalled() -> str | None:
    """カメラごとの常時録画(NVR)が止まっていないかを確認する。

    録画の ffmpeg は systemd が落ちるたびに再起動するが、カメラに繋がらない間の
    再試行ループや、応答の無いまま固まった状態は、systemd からは区別できず
    これまで誰にも通知されなかった(2026-08〜09 に parking で計12日ほど発生)。
    NAS 未マウント時はチェック7が報告するためここでは判定しない。

    Issue #1194: マウント済みでも NAS が応答せずフォルダの一覧が読めないカメラは、
    「録画が止まっている」ではなく「状態を確認できない」として分けて報告する。
    """
    if not os.path.ismount(config.NAS_MOUNT_POINT):
        return None
    now = get_now_jst()
    stalled: list[str] = []
    unreadable: list[str] = []
    for cam in config.CAMERAS:
        if not cam.get("enabled", True):
            continue
        folder_name = cam.get("nas_folder") or cam["name"]
        label = f"{cam['name']}({folder_name})"
        try:
            times = _recording_times(os.path.join(config.NVR_RECORD_DIR, folder_name), now)
        except OSError as e:
            # エラーの文面は毎回変わりうる(再通知の抑制が効かなくなる)ので、通知には載せずログに残す
            logger.warning(f"録画フォルダを読めません ({folder_name}): {e}")
            unreadable.append(label)
            continue
        latest = times[0] if times else None
        recent = sum(1 for t in times if (now - t).total_seconds() <= RECORDING_FLAP_WINDOW_SEC)
        if recent >= RECORDING_FLAP_MIN_SEGMENTS:
            stalled.append(
                f"{label}: 直近{RECORDING_FLAP_WINDOW_SEC // 60}分で録画が{recent}本に分割されています"
                "(接続が断続的に切れている可能性)"
                + _recording_unit_diagnosis(folder_name)
            )
        elif latest is None:
            stalled.append(f"{label}: 今日・昨日の録画ファイルがありません")
        elif (now - latest).total_seconds() > RECORDING_STALE_SEC:
            minutes = int((now - latest).total_seconds() // 60)
            stalled.append(f"{label}: 最新の録画が {latest.strftime('%m/%d %H:%M')} 開始({minutes}分前)")
    messages: list[str] = []
    if unreadable:
        messages.append(
            "NAS の録画フォルダを読めないため、録画の状態を確認できません"
            "(NAS が応答していない可能性): " + "、".join(unreadable)
        )
    if stalled:
        messages.append("常時録画が止まっている可能性があります:\n" + "\n".join(stalled))
    return "\n".join(messages) or None


def _recording_unit_diagnosis(folder_name: str) -> str:
    """録画ユニットの再起動回数と、直近の失敗の種類ごとの件数を1行にする(Issue #1173)。

    以前は分割の通知を受けるたびに journalctl で `nvr-*.service` を手で確認していた
    (#890 の自動調査コメントも毎回同じ作業をしていた)。取得に失敗しても通知そのものは
    出す(空文字を返す)。RTSP の URL・認証情報は件数に畳むので通知に載らない(#893)。
    """
    unit = f"nvr-{folder_name}.service"
    parts: List[str] = []
    try:
        res = subprocess.run(
            ["systemctl", "show", "-p", "NRestarts", "--value", unit],
            capture_output=True, text=True, check=False, timeout=SUBPROCESS_TIMEOUT_SEC,
        )
        restarts = res.stdout.strip()
        if res.returncode == 0 and restarts.isdigit():
            parts.append(f"再起動{restarts}回(累計)")
    except Exception as e:  # noqa: BLE001 - 補足情報なので失敗しても通知は出す
        logger.debug(f"NRestarts の取得に失敗しました ({unit}): {e}")
    try:
        res = subprocess.run(
            ["journalctl", "-u", unit, "--since", f"-{RECORDING_FLAP_WINDOW_SEC // 60}min",
             "--no-pager", "-o", "cat"],
            capture_output=True, text=True, check=False, timeout=SUBPROCESS_TIMEOUT_SEC,
        )
        if res.returncode == 0:
            counts = []
            for name, meaning, needles in RECORDING_FAILURE_PATTERNS:
                n = sum(1 for line in res.stdout.splitlines() if any(x in line for x in needles))
                counts.append((n, name, meaning))
            breakdown = "・".join(f"{name} {n}件" for n, name, _ in counts)
            top = max(counts, key=lambda c: c[0])
            main = f"主に{top[1]}({top[2]})" if top[0] > 0 else "失敗の記録なし"
            parts.append(f"{main}: {breakdown}")
    except Exception as e:  # noqa: BLE001
        logger.debug(f"journal の取得に失敗しました ({unit}): {e}")
    return f"\n    └ {unit}: " + " / ".join(parts) if parts else ""


def _normalize_config_lines(text: str) -> List[str]:
    """構成ファイルの比較用に正規化する。

    行末の空白を落とし、空行とコメント行(#始まり)を除く。crontab -l は
    導入時のファイルをそのまま返すが、crontab -e で編集した場合や環境によって
    先頭にコメントヘッダが付く場合があるため、実行内容(ジョブ行・設定行)だけを
    比較対象にする。
    """
    lines = []
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line or line.lstrip().startswith("#"):
            continue
        lines.append(line)
    return lines


def _config_diff_summary(label: str, expected: str, actual: str) -> Optional[str]:
    """リポジトリ側(expected)と実機側(actual)の正規化後の差分を1行要約にする。差分が無ければNone。"""
    exp_lines = _normalize_config_lines(expected)
    act_lines = _normalize_config_lines(actual)
    if exp_lines == act_lines:
        return None
    changes = [
        ln for ln in difflib.unified_diff(exp_lines, act_lines, lineterm="", n=0)
        if (ln.startswith("+") or ln.startswith("-"))
        and not ln.startswith("+++") and not ln.startswith("---")
    ]
    shown = "; ".join(ln[:80] for ln in changes[:DIFF_LINES_LIMIT])
    more = f" ほか{len(changes) - DIFF_LINES_LIMIT}行" if len(changes) > DIFF_LINES_LIMIT else ""
    return f"{label}: 差分 {len(changes)}行 ({shown}{more})"


def _check_crontab_drift() -> Optional[str]:
    """crontab -l とリポジトリ管理の deploy/cron/crontab の差分を返す。"""
    if not os.path.isfile(TRACKED_CRONTAB):
        return None  # リポジトリ側に無ければ比較対象外(チェックの失敗ではない)
    with open(TRACKED_CRONTAB, "r", encoding="utf-8") as f:
        expected = f.read()
    res = subprocess.run(["crontab", "-l"], capture_output=True, text=True, check=False, timeout=SUBPROCESS_TIMEOUT_SEC)
    if res.returncode != 0:
        # "no crontab for <user>" は未登録。それ以外の失敗も未登録相当として報告する
        detail = (res.stderr or res.stdout).strip().splitlines()
        reason = detail[0][:80] if detail else f"exit {res.returncode}"
        return f"crontab: 実機に未登録です ({reason})"
    return _config_diff_summary("crontab", expected, res.stdout)


def _check_host_files_drift() -> List[str]:
    """systemdユニット・logrotate設定など、リポジトリ管理ファイルと実機側ファイルの差分一覧を返す。"""
    findings: List[str] = []
    for repo_dir, pattern, host_dir in TRACKED_CONFIG_DIRS:
        for repo_path in sorted(glob.glob(os.path.join(repo_dir, pattern))):
            name = os.path.basename(repo_path)
            if name in CONFIG_IGNORE_BASENAMES or not os.path.isfile(repo_path):
                continue
            host_path = os.path.join(host_dir, name)
            with open(repo_path, "r", encoding="utf-8") as f:
                expected = f.read()
            try:
                with open(host_path, "r", encoding="utf-8") as f:
                    actual = f.read()
            except FileNotFoundError:
                findings.append(f"{host_path}: 実機に未導入です")
                continue
            except OSError as e:
                findings.append(f"{host_path}: 読み取れません ({e.__class__.__name__})")
                continue
            summary = _config_diff_summary(host_path, expected, actual)
            if summary:
                findings.append(summary)
    return findings


def check_deploy_config_drift() -> str | None:
    """実機構成(crontab / systemd / logrotate)がリポジトリの deploy/ 配下と一致しているか。

    各READMEは「実機の設定を変更した場合は、このファイルにも反映してコミットすること」
    と人手の同期を前提にしているが、忘れると故障時の復旧手順(リポジトリからの再導入)が
    実機の実態と食い違う。比較はコメント・空行を除いた実行内容のみで行い、
    差分・未導入・未登録があれば異常として報告する(自動で書き戻しはしない)。
    """
    findings: List[str] = []
    crontab_finding = _check_crontab_drift()
    if crontab_finding:
        findings.append(crontab_finding)
    findings.extend(_check_host_files_drift())
    if findings:
        return (
            "実機構成がリポジトリ(deploy/)と一致しません:\n"
            + "\n".join(f"  - {f}" for f in findings)
            + "\n  → 実機側が正なら deploy/ 配下へ反映してコミット、リポジトリ側が正なら各READMEの導入手順で再導入してください"
        )
    return None


def _format_quest_ids(quest_ids: list[int]) -> str:
    """quest_id の一覧を通知用に整形する(多すぎる場合は件数に畳む)。"""
    shown = ", ".join(str(q) for q in quest_ids[:QUEST_ID_LIST_LIMIT])
    if len(quest_ids) > QUEST_ID_LIST_LIMIT:
        shown += f" ほか{len(quest_ids) - QUEST_ID_LIST_LIMIT}件"
    return shown


def check_quest_master_drift() -> str | None:
    """`quest_data.QUESTS` と実機DBの `quest_master` の乖離を検知する(Issue #700)。

    `GameSystem.sync_master_data()` はどのデプロイ経路からも自動実行されず、
    `POST /api/quest/sync_master` か `sync_strict.py` を叩いたときにしか走らない
    設計だった。そのため「`quest_data.py` を編集するPR」をマージして実機に
    `git pull` してもDBは古いままになり、2026-09-19の棚卸しで退役済みクエスト
    6件が `quest_master` に残って二重報酬になっていたことが判明した
    (同時に、コードにある `id=1023` が実機に未登録という逆方向の乖離もあった)。

    **このチェックは検知のみで自動修正はしない**。同期の実行は
    `sync_strict.py --if-stale`(デプロイ経路から自動実行)の責務であり、
    毎時cronのヘルスチェックから破壊的操作を走らせない。

    比較対象を `quest_master` の quest_id 集合だけに絞っているのは:

    - `reward_master` は「`user_inventory` から参照が残っている報酬はマスタから
      消えても削除をスキップする」という正しい挙動があり、退役後も残る行が
      恒常的に存在しうる。差分として報告すると恒久的な誤検知になる。
    - `routine_data.py` は対応するマスタテーブルを持たない定数のため比較対象外。

    DBは読み取り専用接続(`core.database.get_ro_connection`)で開く。DBファイルや
    テーブルがまだ無い環境(初回セットアップ中など)、および一時的なロックでは
    「異常」ではなく「今回は判定できない」として警告ログのみを残しスキップする
    — 毎時cronで走るため、DB不在の環境で恒久的に失敗し続けるのは避ける
    (サービス停止そのものはチェック1・3が検知する)。
    """
    master_ids = {q["id"] for q in quest_data.QUESTS}
    try:
        with get_ro_connection() as conn:
            db_ids = {row["quest_id"] for row in conn.execute("SELECT quest_id FROM quest_master")}
    except sqlite3.OperationalError as e:
        logger.warning(f"⚠️ quest_master を読めないためマスタ同期チェックをスキップします: {e}")
        return None

    if not master_ids:
        # quest_data.py のimportミス等。全件が「DBに残っている」と報告されると
        # ノイズになるうえ、この状態自体が同期してはいけない状態である。
        return "quest_data.QUESTS が空です(マスタ定義の読み込み失敗の可能性)。同期は実行しないでください"

    stale_ids = sorted(db_ids - master_ids)
    missing_ids = sorted(master_ids - db_ids)
    if not stale_ids and not missing_ids:
        return None

    findings: list[str] = []
    if stale_ids:
        findings.append(
            f"退役済みだがDBに残っているクエスト {len(stale_ids)}件: {_format_quest_ids(stale_ids)}"
        )
    if missing_ids:
        findings.append(
            f"コードにあるがDBに未登録のクエスト {len(missing_ids)}件: {_format_quest_ids(missing_ids)}"
        )
    return (
        "quest_master が quest_data.py と一致しません(退役クエストの二重報酬の原因):\n"
        + "\n".join(f"  - {f}" for f in findings)
        + "\n  → MY_HOME_SYSTEM で `python sync_strict.py --dry-run` で影響を確認のうえ同期してください"
    )


# Issue #747 (AUDIT-018): 参照整合性の検査対象。
#
# `PRAGMA foreign_keys=ON` を設定しているのに外部キー宣言は1つ
# (`user_inventory.reward_id`)しかなく、「本来DBが防げる不整合」への防御が
# サービス層の個別の None チェックとして散在している(根本原因 RC-5)。
# FK を足すには SQLite ではテーブル再作成が必要で、その前に「今どれだけ
# 孤児行があるか」を知る必要がある。まず測る。
#
# 2層に分けているのは、**一方が通常運用の設計どおりの結果**だから:
#
# - `_ORPHAN_CHECKS_STRICT`: 親は `quest_users`。`DELETE FROM quest_users` は
#   実行コードのどこにも存在せず(`reset_user_data` はリセットで削除しない)、
#   ここの孤児は手動SQL・将来のスクリプトの事故しかありえない → **異常として通知**。
# - `_ORPHAN_CHECKS_EXPECTED`: 親は `quest_master` / `reward_master`。
#   `sync_master_data` の `DELETE ... WHERE quest_id NOT IN (...)` は
#   クエストを退役させると **設計どおりマスタ行を消し、履歴行は残す**
#   (#700 で退役6件を実際に消している)。これを毎時「異常」として報告すると
#   恒久的な誤検知になる → **件数をログに残すだけで通知しない**。
#   `check_quest_master_drift` が `reward_master` を比較対象から外したのと同じ判断。
#
# `quest_id = 0` はアイテム使用ログ(`inventory_service`)でマスタを参照しない
# 疑似IDのため、孤児判定から除外する。
_ORPHAN_CHECKS_STRICT: tuple[tuple[str, str], ...] = (
    ("quest_history.user_id", """
        SELECT COUNT(*) FROM quest_history h
        LEFT JOIN quest_users u ON h.user_id = u.user_id WHERE u.user_id IS NULL"""),
    ("reward_history.user_id", """
        SELECT COUNT(*) FROM reward_history r
        LEFT JOIN quest_users u ON r.user_id = u.user_id WHERE u.user_id IS NULL"""),
    ("user_inventory.user_id", """
        SELECT COUNT(*) FROM user_inventory i
        LEFT JOIN quest_users u ON i.user_id = u.user_id WHERE u.user_id IS NULL"""),
    ("routine_progress.user_id", """
        SELECT COUNT(*) FROM routine_progress p
        LEFT JOIN quest_users u ON p.user_id = u.user_id WHERE u.user_id IS NULL"""),
    ("routine_step_events.user_id", """
        SELECT COUNT(*) FROM routine_step_events e
        LEFT JOIN quest_users u ON e.user_id = u.user_id WHERE u.user_id IS NULL"""),
    # 自己参照。取消時に張られるリンクで、参照先が消えていれば整合性の破れ。
    ("quest_history.linked_history_id", """
        SELECT COUNT(*) FROM quest_history h
        LEFT JOIN quest_history p ON h.linked_history_id = p.id
        WHERE h.linked_history_id IS NOT NULL AND p.id IS NULL"""),
)

_ORPHAN_CHECKS_EXPECTED: tuple[tuple[str, str], ...] = (
    ("quest_history.quest_id", """
        SELECT COUNT(*) FROM quest_history h
        LEFT JOIN quest_master q ON h.quest_id = q.quest_id
        WHERE q.quest_id IS NULL AND h.quest_id != 0"""),
    ("reward_history.reward_id", """
        SELECT COUNT(*) FROM reward_history r
        LEFT JOIN reward_master m ON r.reward_id = m.reward_id WHERE m.reward_id IS NULL"""),
)


def check_orphaned_rows() -> str | None:
    """親が存在しない子行(孤児行)を検知する (Issue #747 / AUDIT-018)。

    **検知のみで自動修正はしない。** 孤児行の削除は不可逆で、どちらを消すべきか
    (子行か、親を復活させるか)は中身を見ないと決められない。

    DBは読み取り専用接続で開き、DBやテーブルが無い環境・一時的なロックでは
    「異常」ではなく「今回は判定できない」として警告ログのみ残しスキップする
    (`check_quest_master_drift` と同じ方針。毎時cronで走るため、DB不在の環境で
    恒久的に失敗し続けるのは避ける)。
    """
    strict_findings: list[str] = []
    expected_counts: list[str] = []
    try:
        with get_ro_connection() as conn:
            for label, sql in _ORPHAN_CHECKS_STRICT:
                count = conn.execute(sql).fetchone()[0]
                if count:
                    strict_findings.append(f"{label}: {count}行")
            for label, sql in _ORPHAN_CHECKS_EXPECTED:
                count = conn.execute(sql).fetchone()[0]
                expected_counts.append(f"{label}={count}")
    except sqlite3.OperationalError as e:
        logger.warning(f"⚠️ DBを読めないため参照整合性チェックをスキップします: {e}")
        return None

    # 通知しない側も、FK を張れるか(=ステップ3に進めるか)の判断材料として
    # ログには必ず残す。運用者は logs/ を追えば推移が分かる。
    if expected_counts:
        logger.info(
            "参照整合性(マスタ退役により想定内): " + " / ".join(expected_counts)
            + " ※ sync_master_data がマスタ行を消しても履歴は残る設計のため通知しません"
        )

    if not strict_findings:
        return None
    return (
        "参照整合性が破れています(quest_users に存在しないユーザーを参照する行があります):\n"
        + "\n".join(f"  - {f}" for f in strict_findings)
        + "\n  → 通常運用で quest_users の行が消えることはありません。"
        "手動SQL等で親が消えた可能性があります(自動修正はしていません)"
    )


def _git(*args: str, timeout: int = SUBPROCESS_TIMEOUT_SEC) -> subprocess.CompletedProcess:
    """リポジトリルートに対して git を実行する(チェック12用の小さなヘルパ)。"""
    return subprocess.run(
        ["git", "-C", REPO_ROOT, *args],
        capture_output=True, text=True, check=False, timeout=timeout,
    )


def check_repo_behind_upstream() -> str | None:
    """実機のチェックアウトが upstream より遅れていないかを確認する (Issue #783)。

    **検知のみで自動 pull はしない。** 実機の `git pull` は post-merge フックから
    フロントの再ビルドとマスタ同期を走らせ、反映には `home_system.service` の
    再起動も要るため、監視のついでに行う操作ではない。取り込みは、動作確認と
    失敗時に元へ戻す処理を持つ夜間の自動更新(`tools/nightly_update.py`)が担う。

    実機が DEPLOY_BRANCH(master)以外を向いているときは、遅れの判定ではなくその旨を返す。
    比較先は追跡先(`@{u}`)ではなく `origin/<DEPLOY_BRANCH>` で、更新ボタンと同じ。

    ネットワーク不通・git が無い等では「異常」ではなく
    「今回は判定できない」としてスキップする。毎時cronで走るため、外へ出られない
    環境で恒久的に鳴り続けるのを避ける(`check_quest_master_drift` と同じ方針)。
    """
    # 「最新に更新して再起動」は DEPLOY_BRANCH しか取り込まない。作業用ブランチ等を向いたままだと
    # ボタンが失敗し、かつ以降の遅れ判定も意味を成さないため、ネットワークに依らず先に知らせる。
    # (追跡先の有無には依存しない。リモートブランチが削除されていても同じ原因を指せる)
    head_ref = _git("rev-parse", "--abbrev-ref", "HEAD")
    if head_ref.returncode != 0 or not head_ref.stdout.strip():
        logger.warning("⚠️ 現在のブランチを取得できないためチェックアウトの鮮度チェックをスキップします")
        return None
    branch = head_ref.stdout.strip()
    if branch != DEPLOY_BRANCH:
        label = "ブランチを指していません(detached HEAD)" if branch == "HEAD" else f"'{branch}' ブランチを向いています"
        return (
            f"実機のリポジトリが {DEPLOY_BRANCH} ではなく {label}。"
            "ダッシュボードの「最新に更新して再起動」は取り込めず、マージ済みの修正が実機に届きません。\n"
            f"  → 手元の変更を確認し(`git status`)、`git checkout {DEPLOY_BRANCH}` で戻してください"
        )
    ref = f"origin/{DEPLOY_BRANCH}"

    try:
        fetched = _git("fetch", "--quiet", "--prune", "origin", timeout=GIT_FETCH_TIMEOUT_SEC)
    except subprocess.TimeoutExpired:
        logger.warning("⚠️ git fetch がタイムアウトしたためチェックアウトの鮮度チェックをスキップします")
        return None
    if fetched.returncode != 0:
        logger.warning(
            "⚠️ git fetch に失敗したためチェックアウトの鮮度チェックをスキップします: "
            f"{fetched.stderr.strip()[:200]}"
        )
        return None

    counted = _git("rev-list", "--count", f"HEAD..{ref}")
    if counted.returncode != 0:
        logger.warning(f"⚠️ コミット数を数えられませんでした: {counted.stderr.strip()[:200]}")
        return None
    try:
        behind = int(counted.stdout.strip())
    except ValueError:
        logger.warning(f"⚠️ コミット数の解釈に失敗しました: {counted.stdout.strip()[:100]}")
        return None
    if behind <= 0:
        return None

    # 遅れたコミットが CI 設定・ドキュメントだけなら実機の挙動に影響しないので異常にしない。
    # 差分を取得できないときは安全側(通知する)に倒す。
    changed = _git("diff", "--name-only", f"HEAD...{ref}")
    if changed.returncode == 0:
        paths = [p for p in changed.stdout.splitlines() if p.strip()]
        if paths and all(p.startswith(REPO_BEHIND_IGNORABLE_PREFIXES) for p in paths):
            logger.info(
                f"{ref} より {behind} コミット遅れていますが、変更は CI 設定・ドキュメントのみのため異常にしません"
            )
            return None

    subjects = _git("log", "--oneline", "--no-decorate", f"-{DIFF_LINES_LIMIT}", f"HEAD..{ref}")
    lines = [f"  - {line}" for line in subjects.stdout.strip().splitlines()]
    if behind > len(lines):
        lines.append(f"  - ほか{behind - len(lines)}件")
    return (
        f"実機のコードが {ref} より {behind} コミット遅れています"
        "(マージ済みの修正が実機で動いていない可能性があります):\n"
        + "\n".join(lines)
        + "\n  → `git pull --ff-only` 後に `sudo systemctl restart home_system.service`"
        "(マイグレーションは起動時に適用されます)"
    )


def _service_process_start_time(now: datetime.datetime) -> datetime.datetime | None:
    """home_system.service のメインプロセスの起動時刻を返す(判定できなければ None)。

    `systemctl show -p ActiveEnterTimestamp` はタイムゾーン略称付きの文字列で
    パースが環境依存になるため、MainPID を取り `ps -o etimes=`(経過秒)から逆算する。
    """
    shown = subprocess.run(
        ["systemctl", "show", WATCH_SERVICE_NAME, "-p", "MainPID", "--value"],
        capture_output=True, text=True, check=False, timeout=SUBPROCESS_TIMEOUT_SEC,
    )
    pid = shown.stdout.strip()
    if shown.returncode != 0 or not pid.isdigit() or int(pid) <= 0:
        return None
    elapsed = subprocess.run(
        ["ps", "-o", "etimes=", "-p", pid],
        capture_output=True, text=True, check=False, timeout=SUBPROCESS_TIMEOUT_SEC,
    )
    try:
        return now - datetime.timedelta(seconds=int(elapsed.stdout.strip()))
    except ValueError:
        return None


def _deploy_in_progress() -> bool:
    """ダッシュボードの「最新に更新して再起動」が実行中(取り込み中・再起動待ち)か。

    health_watch は unified_server と別プロセスなので `get_deploy_state()`(プロセス内フラグを
    見て状態ファイルを書き換える)は使わず、状態ファイルを読むだけにする。読めない・壊れている
    ときは「実行中ではない」として通常どおり判定する。
    """
    state = state_file.read_json(DEPLOY_STATE_FILE, default=None)
    if not (isinstance(state, dict) and state.get("phase") in (PHASE_RUNNING, PHASE_RESTARTING)):
        return False
    try:
        age = datetime.datetime.now().timestamp() - os.stat(DEPLOY_STATE_FILE).st_mtime
    except OSError:
        return False
    return age < DEPLOY_IN_PROGRESS_MAX_AGE_SEC


def check_service_running_stale_code() -> str | None:
    """稼働中の home_system.service が、起動後に更新されたコードを読み込めていないかを確認する。

    `git pull` はフロントの再ビルドとマスタ同期(post-merge)までしか行わず、Python の
    サーバープロセスは再起動されない。そのため DB のマスタだけ新しく実行コードは古い、
    という食い違いが起きる(2026-10-08「土日の宿題」が木曜にも表示された事故:
    #905 のマージ後に再起動されず、旧コードが `offday_run` を未知の reset_period として
    毎日表示していた)。起動時刻より後に更新されたランタイムの `.py`(tests/ 除く)が
    あれば、そのプロセスは古いコードで動いているとみなす。

    **検知のみで自動再起動はしない**(チェック12と同じ。ランブックのガードレール)。
    サービスが active でない・プロセス時刻や git が取れない場合は「判定できない」として
    スキップする(inactive はチェック1が通知する)。
    """
    # ダッシュボードの更新(git 取り込み→再起動)の最中は、取り込み済みで未再起動の状態が
    # 必ず一瞬できる(2026-10-31 15:10 に誤検知)。再起動すれば解消するので判定しない。
    if _deploy_in_progress():
        logger.info("ダッシュボードの更新を実行中のため稼働コードの鮮度チェックをスキップします")
        return None

    now = datetime.datetime.now(JST)
    started = _service_process_start_time(now)
    if started is None:
        return None

    listed = _git("ls-files", "-z", "--", "MY_HOME_SYSTEM/*.py", ":!MY_HOME_SYSTEM/tests")
    if listed.returncode != 0:
        logger.warning(f"⚠️ git ls-files に失敗したため稼働コードの鮮度チェックをスキップします: {listed.stderr.strip()[:200]}")
        return None

    threshold = started.timestamp() + STALE_CODE_GRACE_SEC
    newer: list[tuple[float, str]] = []
    for rel in filter(None, listed.stdout.split("\0")):
        try:
            mtime = os.stat(os.path.join(REPO_ROOT, rel)).st_mtime
        except OSError:
            continue
        if mtime > threshold:
            newer.append((mtime, rel))
    if not newer:
        return None

    newer.sort(reverse=True)
    lines = [f"  - {rel}" for _, rel in newer[:STALE_CODE_FILE_LIMIT]]
    if len(newer) > len(lines):
        lines.append(f"  - ほか{len(newer) - len(lines)}件")
    return (
        f"{WATCH_SERVICE_NAME} は起動({started.strftime('%m/%d %H:%M')})より後に更新されたコードを"
        "読み込めていません(古いコードで稼働中):\n"
        + "\n".join(lines)
        + "\n  → `sudo systemctl restart home_system.service`"
    )


# Issue #1154: 再通知の抑制で、本文の要約をフィンガープリントに含めない異常キー。
# ログの抜粋(実行のたびに文面が変わる)を本文に含むため、含めると毎時再通知になる。
FINGERPRINT_KEY_ONLY_KEYS: frozenset = frozenset({"journal", "app_logs"})
# 使用率の帯(USAGE_BAND_PERCENT 刻み)をフィンガープリントに含める異常キー
FINGERPRINT_BAND_KEYS: frozenset = frozenset({"disk", "memory"})
USAGE_BAND_PERCENT: int = 5


def _anomaly_summary(key: str, text: str) -> str:
    """フィンガープリント用の異常の要約(Issue #1154)。

    数字の連なり(件数・時刻・使用率)は `N` に畳むため、同じ異常の値の揺れでは変わらず、
    対象の増減(録画が止まったカメラが1台→3台、止まったサービス名など)では変わる。
    """
    if key in FINGERPRINT_KEY_ONLY_KEYS:
        return key
    summary = key + ":" + re.sub(r"\s+", " ", re.sub(r"\d+", "N", text)).strip()
    if key in FINGERPRINT_BAND_KEYS:
        # ディスク・メモリは使用率そのものが悪化の指標なので、5%刻みの帯を含める
        # (91%→93% では再通知せず、91%→96% のように帯が上がったら6時間を待たずに知らせる)
        match = re.search(r"(\d+(?:\.\d+)?)%", text)
        if match:
            band = int(float(match.group(1)) // USAGE_BAND_PERCENT) * USAGE_BAND_PERCENT
            summary += f"|band={band}"
    return summary


def _should_notify(
    anomaly_keys: List[str], now: datetime.datetime, anomalies: Optional[List[str]] = None
) -> bool:
    """同一の異常が継続している間の再通知を抑制する。

    異常が前回通知時と同じなら RENOTIFY_INTERVAL_SEC が経過するまで再通知しない。
    変化したら即座に通知する。Issue #1154: 以前はチェック名の組だけを比べていたため、
    同じキーのまま中身が悪化した場合(録画の止まったカメラが増える等)を最大6時間
    見逃しうった。`anomalies`(本文)を渡すと、キーごとの要約(`_anomaly_summary`)も比べる。
    """
    if anomalies is None:
        items = sorted(anomaly_keys)
    else:
        items = sorted(_anomaly_summary(k, a) for k, a in zip(anomaly_keys, anomalies))
    fingerprint = hashlib.sha256("|".join(items).encode()).hexdigest()
    # Issue #661: 状態ファイルの読み書きは core/state_file.py に集約した。
    # 壊れている/読めない場合に「通知する」側へ倒す方針は従来どおり
    # (異常の通知を取りこぼすより、重複して通知する方が安全側)。
    state = state_file.read_json(NOTIFY_STATE_FILE)
    if isinstance(state, dict) and state.get("fingerprint") == fingerprint:
        try:
            last = datetime.datetime.fromisoformat(state["last_notified"])
            if (now - last).total_seconds() < RENOTIFY_INTERVAL_SEC:
                return False
        except (KeyError, TypeError, ValueError):
            pass

    state_file.write_json_atomic(
        NOTIFY_STATE_FILE, {"fingerprint": fingerprint, "last_notified": now.isoformat()}
    )
    return True


# ダッシュボード(システムページ・ホームのサマリー)に出すための最新結果。Discordを見ない家族にも
# 「録画が止まっている」等が伝わるようにする。読む側は `services/home_status_service.read_health_result`。
# ファイル名は読む側と共有する。LOG_DIR は実行時に解決する(テストが config.LOG_DIR を差し替えるため)。
RESULT_STATE_FILENAME: str = ".health_watch_last_result"
# 画面に出す1件あたりの文字数の上限(ログ行を含む長い本文をそのまま保存しない)。
RESULT_TEXT_MAX_CHARS: int = 300
# 履歴(異常の組が変わった時点)を残す件数。
RESULT_HISTORY_MAX: int = 20


def _result_state_path() -> str:
    return os.path.join(config.LOG_DIR, RESULT_STATE_FILENAME)


def _write_result_state(anomaly_keys: List[str], anomalies: List[str]) -> None:
    """今回の検知結果を状態ファイルへ書く(ダッシュボード表示用)。失敗しても検知・通知は巻き込まない。

    `history` には、異常の組(チェック名の集合)が前回から変わったときだけ1件足す
    (同じ異常が続いている間、毎時同じ行が並ばないようにする。解消したときは空の組が1件入る)。
    時刻はホストのTZ設定に依らないよう JST の aware な ISO 形式で書く(読む側が経過時間を計算するため)。
    """
    try:
        now = get_now_jst()
        path = _result_state_path()
        previous = state_file.read_json(path)
        history = previous.get("history", []) if isinstance(previous, dict) else []
        if not isinstance(history, list):
            history = []
        last_keys = sorted(history[0].get("keys", [])) if history and isinstance(history[0], dict) else []
        if sorted(anomaly_keys) != last_keys:
            history.insert(0, {"at": now.isoformat(), "keys": sorted(anomaly_keys)})
        state_file.write_json_atomic(path, {
            "checked_at": now.isoformat(),
            "anomalies": [
                {"key": key, "text": text[:RESULT_TEXT_MAX_CHARS]} for key, text in zip(anomaly_keys, anomalies)
            ],
            "history": history[:RESULT_HISTORY_MAX],
        })
    except Exception as e:
        logger.warning(f"⚠️ チェック結果の状態ファイルを書けませんでした: {e}")


def _ping_deadman_switch(ok: bool) -> None:
    """層3(Issue #775): 外部デッドマンスイッチへハートビートを送る。

    `config.HEALTH_WATCH_DEADMAN_PING_URL` が未設定なら何もしない(既定)。設定時は
    health_watch自身が完走したことを示すため、チェックの異常検知(anomalies)の
    有無に関わらず `ok=True` で成功pingを送る — 異常の有無は既存のDiscord通知が
    担っており、ここで塞ぎたいのは「cronそのものが動いているか」という別の信号
    (電源断・SDカード故障・ネットワーク断・systemdごと巻き込むハングでcronが
    動かなくなると、通知を出す主体そのものが止まり層1のDiscord通知も届かない)。
    チェック関数自体が例外を送出した(internal_errors)場合のみ `ok=False` とし、
    healthchecks.io の規約に従いURL末尾に `/fail` を付けて送る。

    送信の成否・例外はここで握り潰しWARNINGログのみに留める。「Pi自体の停止検知」は
    外部サービス側がハートビートの途絶で判定する設計のため、ping自体の失敗を
    health_watchの異常検知・通知フロー(exit_code)に混ぜ込まない。
    """
    url = config.HEALTH_WATCH_DEADMAN_PING_URL
    if not url:
        return
    target = url if ok else url.rstrip("/") + "/fail"
    try:
        requests.get(target, timeout=config.HEALTH_WATCH_DEADMAN_PING_TIMEOUT_SEC)
    except requests.exceptions.RequestException as e:
        logger.warning(f"⚠️ デッドマンスイッチへのハートビート送信に失敗しました: {e}")


def check_investigate_failing(now: datetime.datetime | None = None) -> str | None:
    """チェック17: 層2(自動調査)が止まっていないか(Issue #1338)。

    - 続けて失敗している: 結果ファイルの連続失敗回数で見る(認証切れ・CLIが見つからない等)。
    - 起動したのに結果が無い: 結果を書く前に落ちた(フックのパスの誤り・強制終了等)。
    フックを設定していなければ見ない。どちらも最後の出来事から INVESTIGATE_REPORT_WINDOW_SEC
    を過ぎたら出さない。
    """
    if not getattr(config, "HEALTH_WATCH_INVESTIGATE_HOOK", None):
        return None
    now_ts = (now or datetime.datetime.now()).timestamp()

    def _read(filename: str, key: str) -> tuple[dict, int]:
        """状態ファイルの中身と、key の時刻(epoch 秒)。無い・壊れているときは ({}, 0)。"""
        data = state_file.read_json(os.path.join(config.LOG_DIR, filename))
        try:
            return data, int(data[key])
        except (KeyError, TypeError, ValueError):
            return {}, 0

    hint = "logs/claude_investigate.log を確認してください(対処は docs/runbooks/raspi_claude_log_monitoring.md)"
    result, finished_at = _read(INVESTIGATE_RESULT_FILENAME, "finished_at")
    _, launched_at = _read(INVESTIGATE_LAUNCH_FILENAME, "launched_at")

    waited = now_ts - launched_at
    if launched_at > finished_at and INVESTIGATE_RESULT_GRACE_SEC < waited < INVESTIGATE_REPORT_WINDOW_SEC:
        return f"自動調査(層2)を起動しましたが、終わった記録がありません。{hint}"

    failures = result.get("consecutive_failures")
    if (
        isinstance(failures, int)
        and failures >= INVESTIGATE_FAILURE_THRESHOLD
        and now_ts - finished_at < INVESTIGATE_REPORT_WINDOW_SEC
    ):
        return f"自動調査(層2)が {failures} 回続けて失敗しています(exit={result.get('exit_code')})。{hint}"
    return None


def _investigate_signature(anomalies: List[str]) -> str:
    """異常サマリの正規化ハッシュ(Issue #1030)。

    数字の連なり(件数・時刻・使用率・PID等)は実行のたびに変わるため `N` に畳み、
    空白も圧縮してからソートしてハッシュする。検知項目と代表メッセージの文面が
    同じなら、件数や時刻が違っても同一の異常として扱う。
    """
    normalized = sorted(re.sub(r"\s+", " ", re.sub(r"\d+", "N", a)).strip() for a in anomalies)
    return hashlib.sha256("\n".join(normalized).encode("utf-8")).hexdigest()


def _investigated_recently(signature: str, now: datetime.datetime, state_path: str) -> bool:
    """同一シグネチャで INVESTIGATE_COOLDOWN_SEC 以内に調査フックを起動済みか。

    状態ファイルが壊れている/読めない場合は「未調査」とみなして起動する側に倒す
    (調査の取りこぼしより重複起動の方が安全。_should_notify と同じ方針)。
    """
    state = state_file.read_json(state_path)
    if not isinstance(state, dict):
        return False
    try:
        last = datetime.datetime.fromisoformat(state[signature])
    except (KeyError, TypeError, ValueError):
        return False
    return (now - last).total_seconds() < INVESTIGATE_COOLDOWN_SEC


def _record_investigated(signature: str, now: datetime.datetime, state_path: str) -> None:
    """調査フックを起動したシグネチャを記録する。期限切れのエントリはここで掃除する。"""
    state = state_file.read_json(state_path)
    kept = {}
    if isinstance(state, dict):
        for sig, ts in state.items():
            try:
                age = (now - datetime.datetime.fromisoformat(ts)).total_seconds()
            except (TypeError, ValueError):
                continue
            if age < INVESTIGATE_COOLDOWN_SEC:
                kept[sig] = ts
    kept[signature] = now.isoformat()
    state_file.write_json_atomic(state_path, kept)


def _fire_investigate_hook(anomalies: List[str], now: datetime.datetime) -> None:
    """層2(自動調査)フックを発火する(Issue #339)。

    config.HEALTH_WATCH_INVESTIGATE_HOOK が未設定なら何もしない(既定)。
    設定されている場合、異常サマリを標準入力で渡してスクリプトを
    fire-and-forget のサブプロセスとして起動する(完了は待たない。
    調査は数分かかりうるが、毎時cronの層1を長時間ブロックしないため)。
    多重起動防止(flock)・タイムアウト・--max-budget-usd 等のガードレールは
    フックスクリプト側が持つ。本関数は _should_notify と同じ抑制の内側で
    呼ばれるため、同一異常セット継続中の再発火も通知と同じ6時間間隔に収まる。
    フックの起動失敗は層1の検知・通知を巻き込まない(ログのみ)。

    Issue #1030: 再通知は6時間ごとに起きるため、同一原因が続く間は通知のたびに
    フックが再起動し、同じ結論の調査が1日に何度も走っていた。異常サマリの正規化
    シグネチャ単位で INVESTIGATE_COOLDOWN_SEC 以内に起動済みなら再起動しない
    (通知は従来どおり送る)。起動に成功したときだけ記録するので、起動失敗は次回再試行される。
    """
    hook = getattr(config, "HEALTH_WATCH_INVESTIGATE_HOOK", None)
    if not hook:
        return
    if not (os.path.isfile(hook) and os.access(hook, os.X_OK)):
        logger.error(f"調査フックが存在しないか実行権限がありません: {hook}")
        return

    signature = _investigate_signature(anomalies)
    state_path = os.path.join(config.LOG_DIR, INVESTIGATE_STATE_FILENAME)
    if _investigated_recently(signature, now, state_path):
        logger.info("同一の異常シグネチャで調査済みのため調査フックの再起動を抑止しました")
        return

    summary = (
        f"検知時刻: {now.isoformat()}\n"
        + "\n".join(f"・{a}" for a in anomalies)
    )
    try:
        # フックの出力はrun_task.sh経由の自ログではなく専用ファイルへ残す
        # (check_app_logs はこのファイル名を明示的に除外するため自己発火しない)
        out_path = os.path.join(config.LOG_DIR, "claude_investigate.log")
        with open(out_path, "a", encoding="utf-8") as out:
            proc = subprocess.Popen(
                [hook],
                stdin=subprocess.PIPE,
                stdout=out,
                stderr=subprocess.STDOUT,
                start_new_session=True,  # 層1(本プロセス)終了後もフックを生かす
            )
        # Issue #761 (AUDIT-032): stdin=subprocess.PIPE を指定しているため None に
        # ならない。Popen の引数を変えたときに「'write' is not a known attribute of
        # 'None'」で落ちるより、ここで意図を表明しておく。
        assert proc.stdin is not None, "Popen に stdin=subprocess.PIPE を指定している"
        proc.stdin.write(summary.encode("utf-8"))
        proc.stdin.close()
        logger.info(f"調査フックを起動しました (pid={proc.pid}): {hook}")
    except Exception as e:
        logger.error(f"調査フックの起動に失敗しました: {e}")
        return
    # チェック17が「起動したのに終わっていない」を見つけるための記録(失敗しても例外は出ない)
    state_file.write_json_atomic(
        os.path.join(config.LOG_DIR, INVESTIGATE_LAUNCH_FILENAME), {"launched_at": int(now.timestamp())}
    )
    try:
        _record_investigated(signature, now, state_path)
    except Exception as e:
        # 記録できなくても起動済みなので層1は巻き込まない(次回は重複起動しうるだけ)
        logger.error(f"調査フックの起動記録に失敗しました: {e}")


def run_checks() -> int:
    """全チェックを実行し、異常があれば通知する。戻り値はプロセスの終了コード。"""
    now = datetime.datetime.now()
    since = _read_marker()
    logger.info(f"一次ヘルスチェック開始 (前回マーカー: {since.isoformat()})")

    checks = [
        ("service", check_service_active),
        ("api", check_api_responsive),
        ("journal", lambda: check_journal_errors(since)),
        ("app_logs", lambda: check_app_logs(since)),
        ("disk", check_disk_usage),
        ("memory", check_memory_usage),
        ("nas", check_nas_mount),
        ("recording", check_recording_stalled),
        ("deploy_config", check_deploy_config_drift),
        ("quest_master", check_quest_master_drift),
        ("orphaned_rows", check_orphaned_rows),
        ("repo_behind", check_repo_behind_upstream),
        ("stale_code", check_service_running_stale_code),
        ("python_version", check_python_version_drift),
        ("tv_lock", check_tv_ungraceful_cut),
        ("backup", check_backup_stale),
        ("note_backup", check_note_backup_stale),
        ("investigate", lambda: check_investigate_failing(now)),
    ]

    anomalies: List[str] = []
    anomaly_keys: List[str] = []
    internal_errors: List[str] = []
    for key, func in checks:
        try:
            result = func()
        except Exception as e:
            # チェック自体の失敗は異常通知には含めず、ログに残して終了コードで知らせる
            # (run_task.shがERROR行を記録し、週次のlog_analyzerが拾う)
            logger.error(f"チェック実行エラー ({key}): {e}")
            internal_errors.append(key)
            continue
        if result:
            anomalies.append(result)
            anomaly_keys.append(key)

    _write_result_state(anomaly_keys, anomalies)

    exit_code = 0
    if anomalies:
        # Issue #1154: 遅れ・ドリフト類(通知専用キー)だけのときは INFO にする
        # (log_analyzer が数える WARNING を、原因が自明な定常の遅れで増やさない)
        if all(k in INVESTIGATE_NOTIFY_ONLY_KEYS for k in anomaly_keys):
            logger.info(f"異常検知(遅れ・ドリフトのみ): {anomaly_keys}")
        else:
            logger.warning(f"異常検知: {anomaly_keys}")
        if _should_notify(anomaly_keys, now, anomalies):
            msg = (
                f"🚨 **ラズパイ一次チェック異常** ({now.strftime('%m/%d %H:%M')})\n"
                + "\n".join(f"・{a}" for a in anomalies)
                + "\n\n※ 検知のみで自動対処はしていません。状況を確認してください。"
            )
            if not send_push([{"type": "text", "text": msg}], target="discord", channel="error"):
                logger.error("異常通知の送信に失敗しました")
                exit_code = 1
            # 層2フックは通知の成否に関わらず発火する(通知障害時こそ調査が必要)。
            # ただし Issue #1074: 遅れ・ドリフト類(INVESTIGATE_NOTIFY_ONLY_KEYS)は通知だけで、
            # 層2の対象は残りの異常だけにする。混在する場合は調査側へ渡す異常も絞る。
            investigable = [
                a for a, k in zip(anomalies, anomaly_keys)
                if k not in INVESTIGATE_NOTIFY_ONLY_KEYS
            ]
            if investigable:
                _fire_investigate_hook(investigable, now)
            else:
                logger.info(
                    f"異常がすべて層2の対象外(遅れ・ドリフト)のため調査フックは起動しません: {anomaly_keys}"
                )
        else:
            logger.info("同一の異常が継続中のため再通知を抑制しました")
    else:
        logger.info("異常なし")

    if internal_errors:
        exit_code = 1

    # マーカーは通知の成否に関わらず更新する(同じログ行の重複検知を防ぐ)
    _write_marker(now)
    # 層3(Issue #775): 完走したことを外部デッドマンスイッチへ知らせる。
    # anomaliesの有無は問わない(それは既にDiscord通知が担う別の信号)。
    _ping_deadman_switch(ok=not internal_errors)
    return exit_code


def main() -> int:
    """エントリポイント。flock(LOCK_NB)で多重起動を防いでから run_checks() を実行する。

    Issue #651: 以前は多重起動防止が無く、外部コマンド(systemctl/journalctl)の応答待ちで前回の
    実行が残っていると、毎時 cron の次回起動が重なって二重に通知・マーカー更新していた。
    ロックが取れない場合は前回がまだ動いているとみなして 0 で終了する(異常ではない)。
    """
    lock_fd = os.open(LOCK_FILE, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            logger.warning("前回の health_watch がまだ実行中のためスキップします")
            return 0
        return run_checks()
    finally:
        os.close(lock_fd)


if __name__ == "__main__":
    sys.exit(main())
