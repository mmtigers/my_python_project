# MY_HOME_SYSTEM/config.py
"""
アプリケーション設定モジュール。

目次:
    1.  環境・機能フラグ設定
    2.  認証・API設定 (Secrets)
    3.  システム・パス設定
    4.  デバイス・ルール設定
    5.  NAS & Network設定
    6.  動画処理(タイムラプス・NVR録画)設定
    7.  保持期間・クリーンアップ設定
    8.  Sound & Family設定
    9.  メモリ監視設定
    10. TVロック機能設定
    11. Alexaスキル設定
    12. ラズパイ監視(health_watch)設定
    13. NASパスの遅延解決 (Issue #330 PR-B)
    14. Family Quest: YouTubeごほうび券の視聴制限設定
    15. 週次レポート設定
    16. ダッシュボード公開設定
    17. 祝日・休日判定設定
    18. えむふじんブログ監視・LINE通知設定
    20. ログのダウンロード設定
    21. GitHub Actions ワークフローの時刻起動設定
    22. 家族の脱出ゲーム設定
"""
import os
import time
import sys
import json
import math
import logging
from typing import Optional, List, Dict, Any
from urllib.parse import urlparse

from dotenv import load_dotenv
from pydantic import BaseModel, Field, ValidationError

from core.utils import retry_with_backoff

# ==========================================
# Bootstrap Helpers (Logger / Storage)
# ==========================================
# 起動シーケンス初期の段階で循環参照を避けるため、標準のloggingで名前空間を合わせる
logger = logging.getLogger("config_init")

def verify_and_initialize_storage(base_path: str, max_retries: int = 5) -> bool:
    """
    指定されたストレージパスの存在確認、ディレクトリ作成、および書き込み権限のテストを行う。
    NAS等のマウント遅延を考慮し、Exponential Backoffによるリトライを実行する。

    Args:
        base_path (str): 確認対象のベースディレクトリパス
        max_retries (int): 最大リトライ回数。デフォルトは5。

    Returns:
        bool: ストレージの初期化と書き込みテストが成功した場合はTrue、最終的に失敗した場合はFalse。
    """
    # #384: 固定名 ".write_test" だと、scheduler 起動直後に同時に走る複数プロセスが同じ
    # ファイルを open→write→remove して衝突し(片方の os.remove が FileNotFoundError)、
    # 起動のたびにリトライ警告が出る/最悪フォールバックに落ちていた。プロセス固有の名前にする。
    test_file: str = os.path.join(base_path, f".write_test.{os.getpid()}.{time.time_ns()}")

    def _attempt() -> None:
        # 1. ディレクトリの存在確認と作成
        # マウント前の一時的なローカル作成を防ぐため、リトライごとに毎回実行する
        os.makedirs(base_path, exist_ok=True)

        # 2. 書き込み・権限テスト
        # ディレクトリが存在しても、マウント直後の不安定な状態や権限不足をここで検知
        with open(test_file, 'w') as f:
            f.write("test")

        # テストファイルのクリーンアップ
        os.remove(test_file)

    def _on_retry(attempt: int, delay: float, e: BaseException) -> None:
        logger.warning(
            f"⚠️ [Attempt {attempt + 1}/{max_retries}] Failed to access '{base_path}'. "
            f"Retrying in {delay:.0f}s... Reason: {e}"
        )

    try:
        # Exponential Backoff (1s, 2s, 4s, 8s, 16s)
        retry_with_backoff(
            _attempt,
            max_retries=max_retries,
            retryable_exceptions=(OSError, PermissionError, IOError),
            base_delay=1.0,
            max_delay=16.0,
            on_retry=_on_retry,
        )
    except (OSError, PermissionError, IOError) as e:
        logger.error(
            f"🚨 [Critical] Max retries ({max_retries}) reached. "
            f"Failed to access or initialize storage at '{base_path}'. Reason: {e}"
        )
        return False

    return True


def _get_int_env(name: str, default: int) -> int:
    """環境変数を整数として読み込む。未設定/空文字はデフォルト値、非数値は
    警告ログを出してデフォルト値にフォールバックする(#411 S-L6)。

    以前は各所で int(os.getenv(name, "default")) を直書きしており、環境変数に
    誤って空文字や非数値(例: コメント混じりの値)が設定されるとモジュール
    import時に ValueError が送出され、config 全体のロードが失敗していた。
    """
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError:
        logger.warning(f"⚠️ 環境変数 {name}='{raw}' は整数として解釈できません。デフォルト値 {default} を使用します。")
        return default

def _get_float_env(name: str, default: float) -> float:
    """環境変数を実数として読み込む。未設定/空文字はデフォルト値、数値でない値・有限でない値
    (nan/inf)は警告ログを出してデフォルト値にフォールバックする(`_get_int_env`と同じ方針)。"""
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = float(raw)
    except ValueError:
        logger.warning(f"⚠️ 環境変数 {name}='{raw}' は数値として解釈できません。デフォルト値 {default} を使用します。")
        return default
    if not math.isfinite(value):
        logger.warning(f"⚠️ 環境変数 {name}='{raw}' は有限の数値ではありません。デフォルト値 {default} を使用します。")
        return default
    return value

if not logger.handlers:
    handler = logging.StreamHandler(sys.stdout)
    formatter = logging.Formatter('[%(levelname)s] %(name)s: %(message)s')
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)

def ensure_safe_path_with_backoff(
    preferred_path: str,
    fallback_name: str,
    max_retries: int = 5
) -> str:
    """
    NASなどのマウント遅延を考慮してディレクトリを検証し、
    アクセスできない場合はローカルのフォールバックディレクトリを返す。

    Args:
        preferred_path (str): 本来保存したいパス (例: /mnt/nas/home_system/assets)
        fallback_name (str): フォールバック時のディレクトリ名
        max_retries (int): 最大リトライ回数 (デフォルト: 5)

    Returns:
        str: 安全に書き込み可能なパス（成功時は preferred_path、失敗時は fallback_path）
    """
    # 新設した検証・初期化関数に処理を委譲
    is_valid: bool = verify_and_initialize_storage(preferred_path, max_retries)

    if is_valid:
        return preferred_path

    # 最大リトライ回数を超過した場合のフォールバック処理
    base_dir: str = os.path.dirname(os.path.abspath(__file__))
    fallback_root: str = os.path.join(base_dir, "temp_fallback")
    fallback_path: str = os.path.join(fallback_root, fallback_name)

    try:
        os.makedirs(fallback_path, exist_ok=True)
        logger.error(
            f"🚨 【NAS障害・介入要求】\n"
            f"Falling back to local: '{fallback_path}' instead of '{preferred_path}'."
        )
        return fallback_path
    except Exception as fatal_e:
        logger.error(f"❌ [Critical] Failed to create fallback path '{fallback_path}': {fatal_e}")
        # フォールバックディレクトリすら作成できない異常事態のフェイルセーフ
        return preferred_path

# .envファイルのロード
load_dotenv()

# ==========================================
# Type Definitions with Pydantic
# ==========================================
class CameraConfig(BaseModel):
    id: str
    name: str
    nas_folder: Optional[str] = None  # 追加: NASの物理フォルダ名
    location: str
    ip: str
    port: int = 2020
    user: Optional[str] = None
    password: Optional[str] = Field(None, alias="pass")
    rtsp_url: Optional[str] = None
    enabled: bool = True

class NotifySettings(BaseModel):
    power_threshold_watts: Optional[float] = None
    # Issue #1148: 電力の使用開始/終了通知のヒステリシス(任意。未設定なら従来どおり
    # power_threshold_watts をまたいだ瞬間に通知する)。
    #   power_off_threshold_watts: ON の判定中は、この値を下回ったら OFF とみなす
    #     (power_threshold_watts より小さくする。未設定なら power_threshold_watts と同じ)
    #   min_on_sec: ON がこの秒数以上続いたときだけ「使用開始」を通知し、「使用終了」は
    #     使用開始を通知した場合だけ出す(暖房便座のサーモスタットのような短いON/OFFを無視する。
    #     5分ごとのポーリングなので、通知はこの秒数ぶん遅れて出る)
    power_off_threshold_watts: Optional[float] = None
    min_on_sec: Optional[int] = None
    # Discord通知システム調査(2026-09-26)で判明: この値を読んで通知の送信/抑制を
    # 分岐しているコードはリポジトリ内に存在しない(services/sensor_service.py・
    # monitors/switchbot_power_monitor.pyのどちらも参照していない)。devices.jsonで
    # LOG_ONLYに設定しても、動き検知・ドア開閉・電力閾値クロスの通知は現状常に
    # Discordへ送信される。将来この値で通知を抑制する分岐を実装する場合は、この
    # コメントと一緒に更新すること。
    notify_mode: str = "LOG_ONLY"
    target: Optional[str] = None

class DeviceConfig(BaseModel):
    id: str
    type: str
    location: str
    name: str
    # SwitchBotハブ(type に "Hub" を含むもの)の死活監視(monitors/switchbot_hub_monitor.py)が
    # ping する先のIPアドレス。未設定のデバイスは ping 監視の対象外(ラズパイと別LANのハブ等)。
    # ここでは形式を検証しない: 不正値で ValidationError にすると devices.json 全体
    # (カメラ・全デバイス)の読み込みが失敗するため、監視スクリプト側で個別に弾く。
    ip: str | None = None
    # 同じ拠点に温湿度計が複数あるときの部屋名(例: "WIC")。付けると、ダッシュボードの室温カード・
    # ヒートマップでは「拠点名(部屋名)」として拠点とは別に扱う(services/home_status_service.py の
    # CLIMATE_SITES に同じ名前の行が必要。無ければ表示しない)。`location` は拠点名のままにする
    # (ハブ監視など拠点単位の処理はこれまでどおり `location` で動く)。
    room: str | None = None
    notify_settings: NotifySettings = Field(default_factory=NotifySettings)

# ==========================================
# 1. 環境・機能フラグ設定
# ==========================================
# BTスピーカー運用の有効/無効。Falseの間はpost_boot_health_checkのSpeakerチェックが
# BT確認をスキップしサウンドカード確認にフォールバックする。
# 再有効化する場合はTrueにした上で、OS側の `sudo systemctl enable --now bluetooth`
# と起動時自動接続(tools/connect_speaker.sh の定期実行)の整備が必要。
ENABLE_BLUETOOTH: bool = False
# Issue #665: core/logger.setup_logging のログレベル。以前は INFO 固定で DEBUG 化の手段が無かった。
# DEBUG / INFO / WARNING / ERROR / CRITICAL(不正値は INFO にフォールバック)。
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO").strip().upper() or "INFO"
# Anker SoundCore 2 (tools/connect_speaker.sh, tools/keep_alive_anker.sh と同一デバイス)
# Issue #663: 以前は実機の MAC アドレスがデフォルト値としてコミットされていた。個人環境値は .env に置く。
# 未設定なら空文字(post_boot_health_check はスピーカーチェックをスキップする)。
SPEAKER_BLUETOOTH_MAC: str = os.getenv("SPEAKER_BLUETOOTH_MAC", "")
# Issue #665: レスポンスに付与するセキュリティヘッダー(unified_server.security_headers_middleware)。
# 既にエッジ(Cloudflare)側で同じヘッダーを付与している場合はヘッダーが重複しうるため、
# SECURITY_HEADERS_ENABLED=false でオリジン側の付与を止められるようにしてある。
# なお本ミドルウェアは「既に値が入っているヘッダーは上書きしない」実装なので、
# アプリ内の個別レスポンスが明示的に設定した値を壊すことはない。
SECURITY_HEADERS_ENABLED: bool = os.getenv("SECURITY_HEADERS_ENABLED", "true").strip().lower() != "false"
# X-Frame-Options の値。既定は SAMEORIGIN(DENYにすると Echo Show 等からの
# 同一オリジンiframe埋め込みまで壊れるため、既定では同一オリジンを許す)。
# 空文字にするとこのヘッダーだけ付与しない。
SECURITY_HEADER_X_FRAME_OPTIONS: str = os.getenv("SECURITY_HEADER_X_FRAME_OPTIONS", "SAMEORIGIN").strip()
# 別サイトのページから送らせた状態変更の要求(CSRF)を 403 で拒否する
# (unified_server.cross_site_request_guard_middleware)。不具合時の逃げ道として false で止められる。
CROSS_SITE_GUARD_ENABLED: bool = os.getenv("CROSS_SITE_GUARD_ENABLED", "true").strip().lower() != "false"

# ==========================================
# 2. 認証・API設定 (Secrets)
# ==========================================
SWITCHBOT_API_TOKEN: Optional[str] = os.getenv("SWITCHBOT_API_TOKEN")
SWITCHBOT_API_SECRET: Optional[str] = os.getenv("SWITCHBOT_API_SECRET")
SWITCHBOT_API_HOST = "https://api.switch-bot.com"
NATURE_REMO_ACCESS_TOKEN: Optional[str] = os.getenv("NATURE_REMO_ACCESS_TOKEN")
NATURE_REMO_ACCESS_TOKEN_TAKASAGO: Optional[str] = os.getenv("NATURE_REMO_ACCESS_TOKEN_TAKASAGO")

LINE_CHANNEL_ACCESS_TOKEN: Optional[str] = os.getenv("LINE_CHANNEL_ACCESS_TOKEN")
LINE_CHANNEL_SECRET: Optional[str] = os.getenv("LINE_CHANNEL_SECRET")
LINE_USER_ID: Optional[str] = os.getenv("LINE_USER_ID")
LINE_PARENTS_GROUP_ID: str = os.getenv("LINE_PARENTS_GROUP_ID", "")
# LINE Messaging API 呼び出し(reply/push/get_profile 等)の (接続, 読み取り) タイムアウト秒。
# line-bot-sdk v3 は _request_timeout 未指定だと urllib3 に timeout=None(無期限ブロック)を
# 渡すため、api.line.me への TCP がブラックホール化した場合に BackgroundTasks の
# ワーカースレッドが永久に塞がり、anyio のスレッドプール(既定40)が枯渇すると同期 def の
# 全エンドポイント(/api/quest/* 等)まで停止する。Discord/SwitchBot 系は元々タイムアウト付き。
LINE_API_REQUEST_TIMEOUT: tuple = (5.0, 15.0)

# Issue #620: LINE公式アカウントを友だち追加すれば誰でもメッセージを送信できてしまうため、
# 体調・食事記録の書き込み(services/line_service.py の log_child_health/log_food_record)と
# AI経由のDB検索(services/ai_service.py の analyze_text_and_execute。
# ai_service.ALLOWED_SEARCH_TABLES経由で体調・食事・買い物・電力使用量を検索できる)を、
# 認可済みの家族のLINEユーザーID(event.source.user_id、"U"+32桁hex形式)のみに許可する。
# カンマ区切りで複数指定可能。未設定(空)の場合は検証なし(後方互換。認可を有効にするには
# .envで明示的に設定すること)。Issue #648でフェイルクローズ化したSWITCHBOT_WEBHOOK_TOKENとは挙動が異なる。
_authorized_line_user_ids_str: str = os.getenv("AUTHORIZED_LINE_USER_IDS", "")
AUTHORIZED_LINE_USER_IDS: List[str] = [
    uid.strip() for uid in _authorized_line_user_ids_str.split(",") if uid.strip()
]

# SwitchBot WebhookはLINEと異なり署名検証機構がないため、
# 任意で共有シークレットをクエリパラメータ(?token=...)で要求できるようにする。
# 未設定時の挙動は直下のALLOW_UNAUTHENTICATED_SWITCHBOT_WEBHOOKを参照(既定は503で拒否)。
SWITCHBOT_WEBHOOK_TOKEN: Optional[str] = os.getenv("SWITCHBOT_WEBHOOK_TOKEN")
# Issue #648: トークン未設定時の挙動。/webhook/switchbot は ip_restriction_middleware の
# 対象外かつエッジの Cloudflare Access もバイパスする設計(#321/#517)のため、トークンが
# 唯一の防御になる。未設定のまま受け付けると第三者が任意の deviceMac を POST して
# DB書き込み・LINE/Discord通知・SwitchBot API呼び出しを誘発できるため、既定では 503 で
# 拒否する(フェイルクローズ)。実機のトークン設定が済むまでの移行用に、明示的な
# オプトインでのみ従来どおり無検証で受け付ける。
ALLOW_UNAUTHENTICATED_SWITCHBOT_WEBHOOK: bool = (
    os.getenv("ALLOW_UNAUTHENTICATED_SWITCHBOT_WEBHOOK", "false").strip().lower() == "true"
)
# switchbot_webhook_fix.py が SwitchBot/LINE の Webhook URL を再登録する際の公開ベースURL
# (例: https://home.example.com)。#405: 以前はスクリプト側で os.environ.get() を直接読んでいた。
WEBHOOK_BASE_URL: Optional[str] = os.getenv("WEBHOOK_BASE_URL")

# Discord Webhooks
# チャンネル再設計(2026-09): ERROR=即時対応チャンネル(#alerts)、
# REPORT=運用者向け(#operations、定期レポート+軽微エラー)、
# NOTIFY=生活者向け(#home-life、見守り/Family Quest)、
# DDD=DDDコンテンツ収集の日常運用(#ddd_download)。
DISCORD_WEBHOOK_ERROR: Optional[str] = os.getenv("DISCORD_WEBHOOK_ERROR")
DISCORD_WEBHOOK_REPORT: Optional[str] = os.getenv("DISCORD_WEBHOOK_REPORT")
DISCORD_WEBHOOK_NOTIFY: Optional[str] = os.getenv("DISCORD_WEBHOOK_NOTIFY")
DISCORD_WEBHOOK_URL: Optional[str] = DISCORD_WEBHOOK_NOTIFY or os.getenv("DISCORD_WEBHOOK_URL")
# DDD(newface_monitor/batch_download_discord)専用。未設定時は各スクリプトが
# 従来通りDISCORD_WEBHOOK_NOTIFY/DISCORD_WEBHOOK_URLにフォールバックする。
DISCORD_WEBHOOK_DDD: str | None = os.getenv("DISCORD_WEBHOOK_DDD")

# Gemini
GEMINI_API_KEY: Optional[str] = os.getenv("GEMINI_API_KEY")
# Issue #801: 以前は services/ai_service.py に 'gemini-2.0-flash' が直書きされており、
# Google 側の提供終了(2026-09-20 に 404 NOT_FOUND を確認)で **LINE Bot の対話機能が
# 丸ごと停止**した。復旧に PR とデプロイが必要な状態だったため、.env で差し替えられる
# ようにする(次に提供終了したときは .env と再起動だけで戻せる)。
#
# 既定の `gemini-flash-latest` は「常に最新の安定版」を指すエイリアスで、
# 個別バージョンのように提供終了しない。引き換えに、指し先が変わると応答の
# 振る舞いが予告なく変わりうるが、**全停止より軽い**という判断(要件確認済み)。
# 固定したい場合は .env で `GEMINI_MODEL=gemini-3.8-flash` のように明示する。
#
# 設定したモデルが実在するかは post_boot_health_check の check_ai_model が
# 起動時に検査し、起動レポート(Discord)に載せる。
GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-flash-latest").strip() or "gemini-flash-latest"

# ==========================================
# 3. システム・パス設定
# ==========================================
BASE_DIR: str = os.path.dirname(os.path.abspath(__file__))
FALLBACK_ROOT: str = os.path.join(BASE_DIR, "temp_fallback")

# NAS設定
NAS_MOUNT_POINT: str = os.getenv("NAS_MOUNT_POINT", "/mnt/nas")
NAS_PROJECT_ROOT: str = os.path.join(NAS_MOUNT_POINT, "home_system")

# DB & Assets (バックオフ付きの安全なパス取得を適用)
# CI/テストからは環境変数 SQLITE_DB_PATH でDBパスを上書きできるようにする
# (未設定時は従来通りのデフォルトパスを使用)
SQLITE_DB_PATH: str = os.getenv("SQLITE_DB_PATH") or os.path.join(BASE_DIR, "home_system.db")

# ASSETS_DIR はNAS上のパスであり、import時に検証するとNAS障害・マウント遅延時に
# Exponential Backoff(最悪 約31秒)で全importerをブロックしていたため、
# Issue #330 PR-Bで遅延解決(ファイル末尾のモジュール__getattr__)へ移行した。
# 利用側は従来どおり config.ASSETS_DIR で参照できる(初回アクセス時に検証・キャッシュ)。
# Issue #664: LOG_DIR も ASSETS_DIR と同じくここで ensure_safe_path_with_backoff を
# 呼んでおり、ディスクフル・権限異常時には import だけで最大約31秒ブロックしていた
# (Issue #330 PR-B で ASSETS_DIR を遅延化した際の取り残し)。同じモジュール__getattr__
# による遅延解決へ移す(利用側は従来どおり config.LOG_DIR で参照できる)。
_PREFERRED_LOG_DIR: str = os.path.join(BASE_DIR, "logs")
DEVICES_JSON_PATH: str = os.path.join(BASE_DIR, "devices.json")

# --- DBテーブル名定義 ---
SQLITE_TABLE_SENSOR: str = "device_records"
SQLITE_TABLE_SWITCHBOT_LOGS: str = "switchbot_meter_logs"
SQLITE_TABLE_POWER_USAGE: str = "power_usage"
SQLITE_TABLE_DAILY_LOGS: str = "daily_logs"

# Legacy/Specific Tables
SQLITE_TABLE_FOOD: str = "food_records"
SQLITE_TABLE_CHILD: str = "child_health_records"
SQLITE_TABLE_DEFECATION: str = "defecation_records"
# Issue #701 (2026-09-19): 旧 SQLITE_TABLE_AI_REPORT ("ai_report_records") は
# ダッシュボードのAIレポート(セバスチャン)機能ごと退役した。テーブルは履歴として残す。
SQLITE_TABLE_SHOPPING: str = "shopping_records"
SQLITE_TABLE_NAS: str = "nas_records"
SQLITE_TABLE_MFUJIN_NOTIFICATIONS: str = "mfujin_blog_notifications"
# 旧 SQLITE_TABLE_BICYCLE ("bicycle_parking_records") は、ダッシュボードの
# 駐輪場待機数の表示ごと退役した(オーナー判断)。テーブルは履歴として残す。
# 旧 SQLITE_TABLE_CAR ("car_records") は、書き込み経路がリポジトリのどこにも
# 存在せず常に空だった「車(伊丹)」カードごと#829で退役した(駐車場カメラの
# 動体検知に置き換え)。テーブルは履歴として残す。

# Issue #649: 以前は ".env" も含めていたが、全シークレット(SwitchBot/LINE/Discord/Gemini)を
# NAS の db_backups/ へ平文でコピーすることになり、NAS 共有の閲覧権限がそのままシークレットの
# 閲覧権限になっていた。.env はリポジトリ外の秘匿情報として別管理(パスワードマネージャ等)とし、
# バックアップ対象から外す。復元手順は docs/runbooks/db_restore.md を参照。
# Issue #753 (AUDIT-024): family_members.local.json / quest_users.local.json は
# gitignore 対象のローカルオーバーレイで、対象外のままだと復元時に失われていた。
# いずれも存在しない環境がありうるが、_backup_config_files が os.path.exists で
# 確認してスキップするため安全に列挙できる。
BACKUP_FILES: List[str] = [
    SQLITE_DB_PATH,
    "config.py",
    "devices.json",
    "family_members.local.json",
    "quest_users.local.json",
]
# Issue #1036: BACKUP_FILES のうち「無くても起動できる任意オーバーレイ」(config.py /
# quest_data.py が存在すればマージするだけ)。実機に無いのは正常で、不在を毎日WARNINGにすると
# log_analyzer の Warnings 基準線を押し上げて本物の警告を埋もれさせるため、
# バックアップ側は不在時にINFOで済ませる。必須ファイル(config.py 等)の不在は従来どおりWARNING。
BACKUP_OPTIONAL_FILES: List[str] = [
    "family_members.local.json",
    "quest_users.local.json",
]

# デフォルトアセット
DEFAULT_SOUND_SOURCE: str = os.path.join(BASE_DIR, "defaults", "sounds")

# ==========================================
# 4. デバイス・ルール設定
# ==========================================
NOTIFICATION_TARGET: str = os.getenv("NOTIFICATION_TARGET", "discord")

# --- デバイス設定の読み込み (devices.json) ---
CAMERAS: List[Dict[str, Any]] = []
MONITOR_DEVICES: List[Dict[str, Any]] = []

if os.path.exists(DEVICES_JSON_PATH):
    try:
        with open(DEVICES_JSON_PATH, "r", encoding="utf-8") as f:
            _devices_data = json.load(f)
            if "cameras" in _devices_data:
                CAMERAS = [CameraConfig(**c).model_dump(by_alias=True) for c in _devices_data["cameras"]]
            if "monitor_devices" in _devices_data:
                MONITOR_DEVICES = [DeviceConfig(**d).model_dump() for d in _devices_data["monitor_devices"]]
    except ValidationError as ve:
        logger.error(f"❌ devices.json Validation Error: {ve}")
    except Exception as e:
        logger.warning(f"⚠️ devices.json load failed: {e}")
else:
    logger.info(f"ℹ️ devices.json not found at {DEVICES_JSON_PATH}. Running without device config.")

# 動体検知の過剰発火を防ぐためのクールダウン（秒）
# デフォルトは60秒。.envで上書き可能。
MOTION_COOLDOWN_SEC: int = _get_int_env("MOTION_COOLDOWN_SEC", 60)

# ==========================================
# 5. NAS & Network設定
# ==========================================
# Issue #663: 以前は実環境の LAN IP を既定値にしていた(.env.example 冒頭の
# 「個人データを含めない」方針と矛盾していた)。未設定なら空文字とし、
# NAS の疎通確認(ping)はスキップされる — マウント状態と書き込みテストが
# NAS の健全性判定の本体で、ping はその補助的な手掛かりでしかないため、
# 「アドレスが分からないので ping では何も判定できない」を「到達不可」と
# 取り違えて誤ってフォールバックへ退避しないようにする。
NAS_IP: str = os.getenv("NAS_IP", "")
NAS_CHECK_TIMEOUT: int = 5
# 書き込みテストがタイムアウトした際の再試行回数。
# autofsのアイドルアンマウント後の初回アクセスやNAS本体のディスクスピンアップは
# NAS_CHECK_TIMEOUT(5秒)を超えることがあるため、単発のタイムアウトで即座に
# 障害と判定せず、Exponential Backoffで再試行する。
NAS_WRITE_CHECK_RETRIES: int = 3

_default_quest_dir = os.path.join(os.path.dirname(BASE_DIR), "family-quest", "dist")
QUEST_DIST_DIR: str = os.getenv("QUEST_DIST_DIR", _default_quest_dir)

# Issue #663: 既定値は実環境の LAN IP ではなくループバックとする。この URL を使う
# post_boot_health_check.py は unified_server と同じホストで動くため、ループバックの
# 方がむしろ確実に到達する(RESET_GAME_API_BASE_URL と同じ考え方)。LAN 内の他端末から
# のアクセスを想定したホスト指定は .env の FRONTEND_URL で与える。
FRONTEND_URL: str = os.getenv("FRONTEND_URL", "http://127.0.0.1:8000/quest")
# ブラウザが送信する Origin ヘッダーは scheme://host[:port] のみでパスを含まない
# (Starlette の CORSMiddleware は allow_origins との完全一致で比較する)。
# FRONTEND_URL は post_boot_health_check.py 等で実際にHTTPリクエストを送る
# 完全なURL(パス込み)として使われているためパスを保持したままにし、
# CORS_ORIGINSに追加する際だけ scheme+netloc のみを取り出す。
_frontend_origin = "{0.scheme}://{0.netloc}".format(urlparse(FRONTEND_URL))
# M-8-2: 以前はここ(config.py)と unified_server.py の両方に別々のCORS許可
# オリジンリストがあり、実際に使われるのは unified_server.py 側のハードコード
# だけだったため、config.py側やALLOW_ALL_ORIGINS環境変数を変更しても
# CORS設定に一切反映されない「死に設定」になっていた。ここに一本化する。
# Issue #663: 以前は公開ドメイン(Cloudflare Tunnel)と LAN 内の開発サーバーのオリジンがここに直書き
# されていた。個人環境値は .env の CORS_EXTRA_ORIGINS(カンマ区切り)で追加する。
# 例: CORS_EXTRA_ORIGINS=https://home.example.com,http://192.168.0.2:5173
CORS_EXTRA_ORIGINS: List[str] = [
    o.strip() for o in os.getenv("CORS_EXTRA_ORIGINS", "").split(",") if o.strip()
]
CORS_ORIGINS: List[str] = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    _frontend_origin,
    *CORS_EXTRA_ORIGINS,
]
ALLOW_ALL_ORIGINS: bool = os.getenv("ALLOW_ALL_ORIGINS", "False").lower() == "true"
if ALLOW_ALL_ORIGINS:
    CORS_ORIGINS = ["*"]

# Issue #547: reset_game.py が管理者向けリセットAPI(POST /api/quest/admin/reset_user)を
# 呼び出す際のサーバーのベースURL。reset_game.pyはunified_serverと同じホストで実行される
# 前提の対話スクリプトのため、既定値はループバックアドレスとする(FRONTEND_URLはLAN内の
# 他端末からのアクセスを想定したホストのIP指定のため、この用途には流用しない)。
RESET_GAME_API_BASE_URL: str = os.getenv("RESET_GAME_API_BASE_URL", "http://127.0.0.1:8000")

# Issue #738 (AUDIT-008): monitors/routine_deadline_job.py(スケジューラの定期タスク)が
# ルーティンの締切処理API(POST /api/routine/deadlines/process)を呼ぶ際のベースURL。
# スケジューラはunified_serverと同じホストで動くため既定値はループバック
# (RESET_GAME_API_BASE_URL・HEALTH_WATCH_PROBE_BASE_URLと同じ考え方)。
ROUTINE_DEADLINE_API_BASE_URL: str = os.getenv("ROUTINE_DEADLINE_API_BASE_URL", "http://127.0.0.1:8000")
# 締切処理APIのタイムアウト秒。家族4人分のループを1リクエストで処理する。
ROUTINE_DEADLINE_API_TIMEOUT_SEC: int = _get_int_env("ROUTINE_DEADLINE_API_TIMEOUT_SEC", 30)

UPLOAD_DIR: str = os.path.join(BASE_DIR, "uploads")
# M-9-3: /api/quest/upload にファイルサイズ上限が無く、巨大アップロードで
# ディスクを圧迫し得た。アバター画像用途を想定した上限とする。
# M15/Issue #325: フロントエンド(family-quest/src/components/ui/AvatarUploader.tsx の
# MAX_AVATAR_SIZE_BYTES)と同じ5MBに揃えている。変更時は両方を更新すること。
UPLOAD_MAX_FILE_SIZE_MB: int = _get_int_env("UPLOAD_MAX_FILE_SIZE_MB", 5)

# ==========================================
# 6. 動画処理(タイムラプス・NVR録画)設定
# ==========================================
# NVR録画ファイルのベースディレクトリ
NVR_RECORD_DIR: str = os.path.join(NAS_MOUNT_POINT, "home_system", "nvr_recordings")

# タイムラプス生成設定
# (monitors/smart_timelapse_generator.py が
#  getattr(config, "TIMELAPSE_...", デフォルト値) で参照する。以前はここに対応する
#  定数が定義されておらず、常にハードコードされたデフォルト値へフォールバックしていた)
TIMELAPSE_FPS_ANALYZE: int = 1
# Issue #782: 解析デコード・再エンコードで ffmpeg が使うスレッド数の上限。
# 無制限だと Pi 5 の4コアを使い切り、ソフト温度上限(80°C)に達してスロットリングする。
TIMELAPSE_FFMPEG_THREADS: int = 2
TIMELAPSE_WIDTH: int = 320
TIMELAPSE_HEIGHT: int = 180
TIMELAPSE_BG_HISTORY: int = 120
TIMELAPSE_BG_VAR_THRESH: int = 16
TIMELAPSE_MORPH_KERNEL_SIZE: int = 3
TIMELAPSE_MIN_AREA_THRESHOLD: int = 300
TIMELAPSE_ROI_X: int = 0
TIMELAPSE_ROI_Y: int = 0
TIMELAPSE_ROI_W: int = TIMELAPSE_WIDTH
TIMELAPSE_ROI_H: int = TIMELAPSE_HEIGHT
TIMELAPSE_GAP_THRESH: int = 5
TIMELAPSE_BUFFER_SEC: int = 3
TIMELAPSE_SPEEDUP_FACTOR: int = 4
TIMELAPSE_DEBUG_FFMPEG: bool = False
TIMELAPSE_FAST_STREAM_COPY_MODE: bool = False
TIMELAPSE_FONT_FILE: str = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
TIMELAPSE_MAX_FILE_SIZE_MB: int = 22

# ==========================================
# 7. 保持期間・クリーンアップ設定
# ==========================================
# NVR録画・カメラスナップショットの保持日数（これを超えたファイルはnas_monitor.pyが自動削除）
RECORDING_RETENTION_DAYS: int = _get_int_env("RECORDING_RETENTION_DAYS", 30)
# #359: 録画VODのキャッシュ(BASE_DIR/data/hls_streams/vod)の保持日数。
# Issue #1091 以降、ここに置くのは録画索引(index_<日付>.json、1台1日あたり数十〜数百KB)だけで、
# 旧方式(ffmpeg による HLS(.ts) 化)の残りもこの保持期間で消える。
# (Issue #1088 で入れた HLS_VOD_MIN_FREE_GB / HLS_VOD_READRATE / HLS_VOD_CACHE_MAX_GB は、
#  SD カードへ大量に書き込む生成処理そのものを廃止したため削除した)
HLS_VOD_RETENTION_DAYS: int = _get_int_env("HLS_VOD_RETENTION_DAYS", 3)
# DBバックアップの保持日数
DB_BACKUP_RETENTION_DAYS: int = _get_int_env("DB_BACKUP_RETENTION_DAYS", 30)
# Issue #1155: 保持期間の削除でも、種類ごとに年数に関係なく残す最新の世代数(0 で安全弁を無効)。
# バックアップが保持日数以上止まったまま気づかないと NAS 上のバックアップが全部消えるのを防ぐ。
DB_BACKUP_KEEP_LATEST: int = max(0, _get_int_env("DB_BACKUP_KEEP_LATEST", 7))
# 2026-09-19: DBバックアップのオフサイト複製先(rclone のリモートパス。例: "gdrive:お家開発/db_backup_latest")。
# 以前はバックアップが NAS の db_backups/ にしか無く、NAS が故障すると DB 本体とバックアップを
# 同時に失う構成だった。設定すると backup_service が NAS への転送成功後に、その世代を
# "<リモート>/home_system_latest.db" として上書きコピーする(クラウド側は常に最新1世代のみ)。
# 空(既定)なら何もしない。devices.json 等の設定ファイルは接続情報を含みうるため送らない。
DB_BACKUP_OFFSITE_REMOTE: str = os.getenv("DB_BACKUP_OFFSITE_REMOTE", "").strip()
DB_BACKUPS_DIR: str = os.path.join(NAS_PROJECT_ROOT, "db_backups")

# --- ホスト側(/etc)運用設定のバックアップ (Issue #774) ---
# 上記のバックアップ対象(BACKUP_FILES)はすべてリポジトリ配下のファイルで、
# **ホスト側の運用設定が丸ごと対象外**だった。SDカードが飛ぶと DB とアプリは
# 戻せても、常時録画(nvr-*.service)・外部公開(cloudflared)・NASマウント
# (smbcredentials / fstab の CIFS 設定)は手作業で組み直しになる。
#
# 認証情報の扱いは #649(`.env` をバックアップ対象から意図的に外した)と
# #773(RTSP認証情報を `/etc/nvr/*.env` 600 に切り出し、リポジトリには含めない)の
# 判断に揃える: **秘密を含むファイルは中身をコピーせず、復元に必要な
# メタデータ(パス・所有者・パーミッション・sha256)だけを台帳に記録する。**
# NAS 共有は 664 で見えるため、平文の認証情報を置かないのが前提。
HOST_CONFIG_BACKUPS_DIR: str = os.path.join(NAS_PROJECT_ROOT, "host_config_backups")
HOST_CONFIG_BACKUP_RETENTION_DAYS: int = _get_int_env("HOST_CONFIG_BACKUP_RETENTION_DAYS", 90)

# --- SQLite の「行」の保持期間 (Issue #733 / AUDIT-003) ---
# 上の設定はすべて「ファイル」の保持期間で、SQLite の行を削除する設定・コードは
# これまでリポジトリ内に1つも存在しなかった。「無限蓄積」はファイルについては
# #190/#171/#359/#191/#537 と5件も起票・解決されてきた一方、DB の行は1件も無く、
# これが監査の根本原因 RC-2(データのライフサイクルがファイルの観点でしか設計されて
# いない)の直接の証拠になっている。
# なお DB_BACKUP_RETENTION_DAYS は名前に反して「DB バックアップ*ファイル*」の保持日数で、
# 行の保持期間ではない(この紛らわしさ自体が盲点を強化していたと監査は指摘している)。
#
# 既定は False = **ドライラン**。行削除は不可逆なので、既定で消えることは無い。
# 実機で `python tools/db_retention.py --report` を流し、何がどれだけ消えるかを
# 確認してから .env で有効化する運用を想定している。
DB_ROW_RETENTION_ENABLED: bool = (
    os.getenv("DB_ROW_RETENTION_ENABLED", "false").strip().lower() == "true"
)
# センサーの生ログ(device_records / power_usage / switchbot_meter_logs 等)の保持日数。
# 5分間隔で書かれるテーブルがあり、デバイス5台なら年間約50万行/テーブルになる。
DB_ROW_RETENTION_SENSOR_DAYS: int = _get_int_env("DB_ROW_RETENTION_SENSOR_DAYS", 400)
# ルーティンのステップ遷移イベントの保持日数。センサー生ログと分けているのは、
# 消える範囲を1つのつまみで巻き込まないようにするため。
DB_ROW_RETENTION_EVENT_DAYS: int = _get_int_env("DB_ROW_RETENTION_EVENT_DAYS", 400)
# 1回の実行で削除する行数の上限。SQLite の DELETE は書き込みロックを取るため、
# 1晩で一気に消さず複数日に分けて削る(初回の積み残しが大きいときの保険)。
DB_ROW_RETENTION_MAX_ROWS_PER_RUN: int = _get_int_env("DB_ROW_RETENTION_MAX_ROWS_PER_RUN", 50000)
# 1トランザクションあたりの削除行数。小さくするほどロック保持時間が短くなる。
DB_ROW_RETENTION_BATCH_SIZE: int = _get_int_env("DB_ROW_RETENTION_BATCH_SIZE", 2000)
# 直近このH時間以内に成功したDBバックアップが無ければ削除しない(不可逆な操作の前提条件)。
# バックアップは cron で毎日04:00、行削除は nas_monitor が8時以降に1日1回なので、
# 正常系では常に4〜5時間前のバックアップが存在する。既定26時間はその余裕分。
DB_ROW_RETENTION_REQUIRE_BACKUP_WITHIN_HOURS: int = _get_int_env(
    "DB_ROW_RETENTION_REQUIRE_BACKUP_WITHIN_HOURS", 26
)

# 画面タップログ(POST /api/ui-log/events → ui_tap_events)。UX改善のための操作ログで、
# 既定は有効。false にすると受信しても保存せず 202 を返す(クライアントは送信を続けるが
# 失敗扱いにならないため、再送の嵐にならない)。
UI_TAP_LOG_ENABLED: bool = (
    os.getenv("UI_TAP_LOG_ENABLED", "true").strip().lower() != "false"
)
# 1リクエストで受け付けるタップ数の上限(models/ui_log.py のバリデーションに使う)。
UI_TAP_LOG_MAX_BATCH: int = 100

# ==========================================
# 8. Sound & Family設定
# ==========================================
# SOUND_DIR はASSETS_DIR(遅延解決)配下のため、モジュール__getattr__で遅延解決する

SOUND_PLAYER_CMD: str = "mpg123"
SOUND_PLAYER_ARGS: List[str] = ["-o", "pulse"]

SOUND_MAP: Dict[str, str] = {
    "level_up": "level_up.mp3",
    "quest_clear": "quest_clear.mp3",
    "medal_get": "medal_get.mp3",
    "submit": "submit.mp3",
    "approve": "approve.mp3",
}

# 注意: "members" のキー名（実名）は LINE Bot 側のメッセージ文字列マッチング等
# (例: handlers/line_handler.py の `if child in msg_text`) で機能的に使用されているため、
# 安易に匿名化・外部化すると多数の呼び出し箇所を壊すリスクがある。
# そのため名前自体はこのファイルに残しているが、年齢などの個人を特定しうる付加情報は
# family_members.local.json (gitignore対象) から読み込み、tracked source には
# プレースホルダーのみを置くようにしている。
FAMILY_SETTINGS: Dict[str, Any] = {
    "members": ["智矢", "涼花", "将博", "春菜"],
    "styles": {
        "智矢": {"color": "#1E90FF", "age": None, "icon": "👦"},
        "涼花": {"color": "#FF69B4", "age": None, "icon": "👧"},
        "将博": {"color": "#2E8B57", "age": None, "icon": "👨"},
        "春菜": {"color": "#FF8C00", "age": None, "icon": "👩"},
    }
}

# family_members.local.json が存在すれば、年齢等の表示専用データをマージする。
# ファイルが無くても (CI・新規チェックアウト等) 上記プレースホルダーのままアプリは起動できる。
_family_local_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "family_members.local.json")
if os.path.exists(_family_local_path):
    try:
        with open(_family_local_path, "r", encoding="utf-8") as _f:
            _family_local_overrides = json.load(_f)
        for _name, _overrides in _family_local_overrides.items():
            if _name in FAMILY_SETTINGS["styles"] and isinstance(_overrides, dict):
                FAMILY_SETTINGS["styles"][_name].update(_overrides)
    except Exception as _e:
        logger.warning(f"family_members.local.json の読み込みに失敗しました（プレースホルダーで続行します）: {_e}")

# ==========================================
# 9. メモリ監視設定
# ==========================================
# システム全体のメモリ使用率警告閾値 (%)
MEMORY_ALERT_PERCENT: float = 85.0
# MY_HOME_SYSTEM関連プロセスのメモリ上限 (MB)
PROCESS_MEMORY_LIMIT_MB: float = 500.0
# 通知スパム防止のためのクールダウンタイム (秒) - 例: 2時間
MEMORY_ALERT_COOLDOWN_SEC: int = 7200
# 最終通知時刻を記録する一時ファイルパス
MEMORY_ALERT_LAST_NOTIFY_FILE: str = os.path.join(FALLBACK_ROOT, "last_memory_alert.txt")

# ==========================================
# 10. TVロック機能設定
# ==========================================
_tv_unlock_quest_ids_str: str = os.getenv("TV_UNLOCK_QUEST_IDS", "")
TV_UNLOCK_QUEST_IDS: List[int] = []
if _tv_unlock_quest_ids_str:
    try:
        # 数字のみを抽出してint型に変換
        TV_UNLOCK_QUEST_IDS = [int(q.strip()) for q in _tv_unlock_quest_ids_str.split(",") if q.strip().isdigit()]
    except Exception as e:
        logger.warning(f"⚠️ TV_UNLOCK_QUEST_IDS parse error: {e}")

TV_PLUG_DEVICE_ID: Optional[str] = os.getenv("TV_PLUG_DEVICE_ID")

# プラグを切る前にテレビ本体をリモコン(Nature Remo)で消すための設定。
# テレビがNature Remoのどの拠点にあるか(TV_NATURE_REMO_LOCATION: "itami" か "takasago"。
# 対応するアクセストークンは上の NATURE_REMO_ACCESS_TOKEN / NATURE_REMO_ACCESS_TOKEN_TAKASAGO)と、
# 電源の信号ID(TV_REMO_SIGNAL_ID)または家電の種類が「TV」の家電ID(TV_REMO_APPLIANCE_ID)を
# 指定する。どれかが未設定なら、この機能は使わず従来どおりプラグだけを切る。
# テレビがついているかは、プラグ(Plug Mini)が測る消費電力で判断する。
# TV_POWER_ON_THRESHOLD_WATTS 以上ならオン状態とみなす。KJ-55X9500G は画面を消した待機状態でも
# 20〜30W台(実測: 20.3〜30.8W)を使い、点灯中は100W超(実測: 106.7〜184W)なので、既定は両者の
# 中間の60W。待機電力が1W未満のテレビなら、小さい値に下げてもよい。
TV_NATURE_REMO_LOCATION: str = (os.getenv("TV_NATURE_REMO_LOCATION") or "").strip().lower()
TV_REMO_SIGNAL_ID: str | None = (os.getenv("TV_REMO_SIGNAL_ID") or "").strip() or None
TV_REMO_APPLIANCE_ID: str | None = (os.getenv("TV_REMO_APPLIANCE_ID") or "").strip() or None
try:
    TV_POWER_ON_THRESHOLD_WATTS: float = float(os.getenv("TV_POWER_ON_THRESHOLD_WATTS") or "60")
except ValueError:
    logger.warning("⚠️ 環境変数 TV_POWER_ON_THRESHOLD_WATTS は数値として解釈できません。デフォルト値 60 を使用します。")
    TV_POWER_ON_THRESHOLD_WATTS = 60.0
# リモコンで消してから、消費電力が下がるのを待つ最大秒数(超えてもプラグは切る)。
TV_GRACEFUL_OFF_WAIT_SECONDS: int = _get_int_env("TV_GRACEFUL_OFF_WAIT_SECONDS", 45)
# 「テレビを消せたか確認できないままプラグを切った」ことの記録。
# services/switchbot_service.py の turn_off_tv_gracefully が毎回ここへ結果を書き、
# monitors/health_watch.py のチェック15が読んでダッシュボード・Discordへ出す。
# 点灯中のテレビから100Vを断つと、休日13:59のプラグONで通電が戻った瞬間に
# テレビがオンへ復帰する(「休日の14時にテレビが勝手につく」の原因)ため、
# 消しそこなったこと自体に気づけるようにしている。
TV_UNGRACEFUL_CUT_FILE: str = os.path.join(FALLBACK_ROOT, "last_tv_ungraceful_cut.json")

# ==========================================
# 11. Alexaスキル設定
# ==========================================
# Alexa Developer Consoleでスキルを作成すると発行される "amzn1.ask.skill.xxxx" 形式のID。
# 設定すると、routers/alexa_router.py 経由のリクエストの context.System.application.applicationId
# がこの値と一致するかを ask-sdk-core が検証し、他人のスキルからのリクエストを拒否する。
# Issue #1149: 未設定のときは /webhook/alexa を 503 で拒否する(フェイルクローズ)。署名検証だけでは、
# Alexa が署名した要求であれば誰が作ったスキルからでも受け付けてしまい、家族のデータが外に出る
# (このパスは allowed_webhook_paths で外部公開)。SWITCHBOT_WEBHOOK_TOKEN(#648)と同じく、
# 明示的なオプトイン(ALEXA_ALLOW_ANY_SKILL=true)でのみ従来どおり skill ID を検証せずに受け付ける。
ALEXA_SKILL_ID: Optional[str] = os.getenv("ALEXA_SKILL_ID")
ALEXA_ALLOW_ANY_SKILL: bool = os.getenv("ALEXA_ALLOW_ANY_SKILL", "false").strip().lower() == "true"

# ==========================================
# 12. ラズパイ監視(health_watch)設定
# ==========================================
# Issue #339: 層2(異常検知時のClaude自動調査)のフックスクリプトの絶対パス。
# 設定すると monitors/health_watch.py が異常検知時(通知抑制の内側)に
# このスクリプトを異常サマリつきで fire-and-forget 起動する。
# 未設定(既定)なら層1の検知・通知のみで、従来と完全に同じ挙動。
# 想定値: <リポジトリ>/MY_HOME_SYSTEM/scripts/claude_investigate.sh
# (Claude Code CLI・ghの実機セットアップが済むまでは未設定のままにすること。
#  docs/runbooks/raspi_claude_log_monitoring.md の層2セクション参照)
HEALTH_WATCH_INVESTIGATE_HOOK: Optional[str] = os.getenv("HEALTH_WATCH_INVESTIGATE_HOOK")

# Issue #735 (AUDIT-005): health_watch.py の HTTP プローブ(チェック9)が叩く
# unified_server のベースURL。health_watch はサーバーと同じホストの cron で動くため
# 既定はループバックとする(FRONTEND_URL は LAN 内の他端末からのアクセスを想定した
# ホスト指定に .env で上書きされうるため流用しない。RESET_GAME_API_BASE_URL と同じ考え方)。
HEALTH_WATCH_PROBE_BASE_URL: str = os.getenv("HEALTH_WATCH_PROBE_BASE_URL", "http://127.0.0.1:8000")
# プローブのタイムアウト秒。/health は DB を触らない即応エンドポイント、
# /api/quest/data は DB まで到達する経路のため別々に持つ。
HEALTH_WATCH_PROBE_TIMEOUT_SEC: int = _get_int_env("HEALTH_WATCH_PROBE_TIMEOUT_SEC", 10)
HEALTH_WATCH_PROBE_DB_TIMEOUT_SEC: int = _get_int_env("HEALTH_WATCH_PROBE_DB_TIMEOUT_SEC", 20)

# Issue #775: 層3(ラズパイ自体の外部からの死活監視)。health_watch.py がチェックを
# 完走するたびに、healthchecks.io等の外部サービスのping URLへハートビートを送る。
# 電源断・SDカード故障・ネットワーク断・systemdごと巻き込むハングでcronが動かなく
# なると、通知を出す主体そのものが止まるため、層1(check_*)のDiscord通知では検知
# できない。外部サービス側でハートビートの途絶を検知して通知させることで塞ぐ
# (通知経路はDiscordに依存しない。設定はサービス側のダッシュボードで行う)。
# 未設定(既定)なら送信しない。サービス側のPeriod/Graceの目安はdocs/runbooks/
# raspi_claude_log_monitoring.md の層3セクション参照。
HEALTH_WATCH_DEADMAN_PING_URL: str = os.getenv("HEALTH_WATCH_DEADMAN_PING_URL", "")
HEALTH_WATCH_DEADMAN_PING_TIMEOUT_SEC: int = _get_int_env("HEALTH_WATCH_DEADMAN_PING_TIMEOUT_SEC", 10)

# ==========================================
# 13. NASパスの遅延解決 (Issue #330 PR-B)
# ==========================================
# ASSETS_DIR はNAS上のパスであり、以前はモジュールimport時に
# ensure_safe_path_with_backoff(書き込みテスト + Exponential Backoff、最悪 約31秒)を
# 実行していたため、NAS障害・マウント遅延時にconfigをimportするだけの
# テスト・CLIツール・cronスクリプトまで長時間ブロックしていた。
# PEP 562のモジュール__getattr__により「初回アクセス時に検証・作成し、
# 結果をモジュール属性としてキャッシュする」方式へ変更した。
# 利用側の書き方(config.ASSETS_DIR 等)は従来と変わらない。
# サーバー起動時はunified_server.pyのlifespanが prewarm_nas_paths() を呼び、
# 従来どおり起動時点で検証が走る。

# ASSETS_DIR 配下で自動作成するサブディレクトリ
_ASSETS_SUBDIRS_TO_CREATE: List[str] = []

# ASSETS_DIR から派生する遅延解決パス (属性名 -> ASSETS_DIRからの相対パス)
_ASSETS_DERIVED_PATHS: Dict[str, str] = {
    "SOUND_DIR": "sounds",
}


def _resolve_assets_dir() -> str:
    """ASSETS_DIRを検証・解決し、配下の自動作成サブディレクトリも整える。"""
    path = ensure_safe_path_with_backoff(
        os.path.join(NAS_PROJECT_ROOT, "assets"), "assets"
    )
    for sub in _ASSETS_SUBDIRS_TO_CREATE:
        subdir = os.path.join(path, sub)
        try:
            os.makedirs(subdir, exist_ok=True)
        except Exception as e:
            logger.warning(f"⚠️ Warning: Failed to ensure directory existence '{subdir}': {e}")
    return path


def __getattr__(name: str) -> str:
    """検証I/Oを伴うパス定数の遅延解決 (PEP 562)。

    通常の属性解決(モジュールglobals)に失敗した場合のみ呼ばれるため、
    一度解決して globals() に書き込んだ後は本関数を経由しない(=キャッシュ)。
    テストが monkeypatch.setattr/delattr で上書き・再解決させることも可能。

    Issue #664: ASSETS_DIR(NAS上)に加え、LOG_DIR(ローカルの BASE_DIR/logs)も
    ここで解決する。LOG_DIR は NAS 依存ではないが、同じ
    ensure_safe_path_with_backoff を import 時に呼んでいたため、ディスクフル・
    権限異常時に config を import するだけで最大約31秒ブロックしていた。
    """
    if name == "ASSETS_DIR":
        value = _resolve_assets_dir()
    elif name == "LOG_DIR":
        value = ensure_safe_path_with_backoff(_PREFERRED_LOG_DIR, "logs")
    elif name in _ASSETS_DERIVED_PATHS:
        # ASSETS_DIR の解決(必要なら)を経由して派生パスを組み立てる
        assets_dir = globals().get("ASSETS_DIR") or __getattr__("ASSETS_DIR")
        value = os.path.join(assets_dir, _ASSETS_DERIVED_PATHS[name])
    else:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

    globals()[name] = value
    return value


def prewarm_nas_paths() -> None:
    """NAS依存の遅延パスをまとめて解決する(サーバー起動時のプリウォーム用)。

    unified_server.pyのlifespanから呼ばれ、遅延化前と同じく起動時点で
    NASの検証・フォールバック判定を済ませる。失敗してもensure_safe_path_with_backoff
    自体がローカルへフォールバックするため例外は送出しない。
    """
    # Issue #664: LOG_DIR も遅延化したため、ここで一緒に解決しておく
    # (遅延化前と同じく、起動時点で検証・フォールバック判定を済ませる)。
    for name in ("ASSETS_DIR", "LOG_DIR", *_ASSETS_DERIVED_PATHS):
        getattr(sys.modules[__name__], name)
    logger.info("✅ NAS依存パスのプリウォーム完了")

# ==========================================
# 14. Family Quest: YouTubeごほうび券の視聴制限設定
#     (連続使用を防ぐクールダウンと、1日の合計視聴分数の上限)
# ==========================================
# 連続視聴による目の負担を防ぐため、YouTube系のごほうび券(user_inventory経由で
# 使用するreward_master.reward_id)を1枚使用してから次の1枚を使用できるまでの
# クールダウン対象IDを指定する(services/quest_service.py InventoryService.use_item)。
# 10.のTV_UNLOCK_QUEST_IDSと同じ「カンマ区切りの整数」形式。
# 既定値はquest_data.pyのYouTube報酬(10:00/30:00/60:00)の現在のreward_id(10,11,12)。
_youtube_reward_ids_str: str = os.getenv("YOUTUBE_REWARD_IDS", "10,11,12")
YOUTUBE_REWARD_IDS: List[int] = []
if _youtube_reward_ids_str:
    try:
        YOUTUBE_REWARD_IDS = [int(r.strip()) for r in _youtube_reward_ids_str.split(",") if r.strip().isdigit()]
    except Exception as e:
        logger.warning(f"⚠️ YOUTUBE_REWARD_IDS parse error: {e}")

# クールダウンの実際の適用開始日(YYYY-MM-DD、JST基準)。いきなり制限がかかると
# 子どもが困惑するため、この日を迎えるまではクールダウンを実際には強制せず、
# family-quest側で「この日から変わるよ」という予告バナーのみを表示する
# (services/quest_service.py の _is_youtube_cooldown_enforced が判定)。
# 既定値はこの機能を追加した日(2026-09-05)の1週間後。実際にリリースする日程に
# 合わせて調整すること。パース失敗時は安全側(=即時強制)にフォールバックする。
from datetime import date as _date, time as _time_of_day
_youtube_cooldown_enforce_from_str: str = os.getenv("YOUTUBE_REWARD_COOLDOWN_ENFORCE_FROM", "2026-09-12")
try:
    YOUTUBE_REWARD_COOLDOWN_ENFORCE_FROM: _date = _date.fromisoformat(_youtube_cooldown_enforce_from_str)
except Exception as e:
    logger.warning(f"⚠️ YOUTUBE_REWARD_COOLDOWN_ENFORCE_FROM parse error: {e}. 即時強制にフォールバックします。")
    YOUTUBE_REWARD_COOLDOWN_ENFORCE_FROM = _date(2000, 1, 1)

# 各YouTube系ごほうび券が「何分ぶん視聴できる券か」の対応表。
# "reward_id:分数" をカンマ区切りで並べた形式(例: "10:10,11:30,12:60")。
# 既定値はquest_data.pyのYouTube報酬(10:00/30:00/60:00)に対応する。
#
# この表は2つの用途を持つ:
#   1. クールダウンの起点補正。クールダウンは券を「使った瞬間」(used_at)からの
#      経過で計算されるため、視聴時間より短いクールダウンだと長い券ほど休憩が
#      実質ゼロになる(30分券・60分券は見終わった時点で既にクールダウンが明けて
#      いた)。券の長さ + YOUTUBE_REWARD_BREAK_SECONDS を待ち時間にすることで、
#      どの券でも「見終わってから休憩」が成立する。
#   2. 1日の合計視聴分数(YOUTUBE_DAILY_LIMIT_MINUTES_*)の集計。
#
# ここに無いreward_idは長さ0分として扱う(クールダウンは休憩ぶんのみ、日次上限の
# 集計には加算されない)。YOUTUBE_REWARD_IDS に券を足したらこちらも併せて更新すること。
_youtube_reward_durations_str: str = os.getenv("YOUTUBE_REWARD_DURATION_MINUTES", "10:10,11:30,12:60")
YOUTUBE_REWARD_DURATION_MINUTES: dict[int, int] = {}
if _youtube_reward_durations_str:
    for _pair in _youtube_reward_durations_str.split(","):
        _pair = _pair.strip()
        if not _pair:
            continue
        _reward_id_str, _, _minutes_str = _pair.partition(":")
        _reward_id_str, _minutes_str = _reward_id_str.strip(), _minutes_str.strip()
        if _reward_id_str.isdigit() and _minutes_str.isdigit():
            YOUTUBE_REWARD_DURATION_MINUTES[int(_reward_id_str)] = int(_minutes_str)
        else:
            logger.warning(
                f"⚠️ YOUTUBE_REWARD_DURATION_MINUTES の要素 '{_pair}' は "
                "'reward_id:分数' として解釈できません。この要素は無視します。"
            )

# 1日に使えるYouTube系ごほうび券の合計分数の上限(JSTの日付が変わるとリセット)。
# クールダウン(間隔)だけでは「合計何分見たか」は縛れず、ゴールドが続く限り
# 15分おきに何枚でも使えてしまうため、総量はこちらで制限する。
# 平日と休日(土日)で別々に設定できる。0以下を設定すると「上限なし」になる。
YOUTUBE_DAILY_LIMIT_MINUTES_WEEKDAY: int = _get_int_env("YOUTUBE_DAILY_LIMIT_MINUTES_WEEKDAY", 60)
YOUTUBE_DAILY_LIMIT_MINUTES_HOLIDAY: int = _get_int_env("YOUTUBE_DAILY_LIMIT_MINUTES_HOLIDAY", 90)

# 日次上限の実際の適用開始日(YYYY-MM-DD、JST基準)。クールダウンと同じく、
# いきなり制限がかかると子どもが困惑するため、この日を迎えるまでは使用を拒否せず
# family-quest側に予告バナーを表示するだけに留める
# (services/quest/locks.py の _is_youtube_daily_limit_enforced が判定)。
# 既定値は2026-09-23の要件確認により、翌日(2026-09-24)へ前倒しした
# (元は機能追加日(2026-09-20)の1週間後=2026-09-27だった)。実際にリリースする日程に
# 合わせて調整すること。パース失敗時は安全側(=即時強制)にフォールバックする。
# 捕捉するのは ValueError だけ: _date.fromisoformat が不正な日付文字列に対して
# 送出するのはこれであり、それ以外の例外(実装の誤り)まで握り潰さないため。
# すぐ上の YOUTUBE_REWARD_COOLDOWN_ENFORCE_FROM が Exception を捕捉しているのは
# 先に書かれたコードの名残で、意図的な差ではない。
_youtube_daily_limit_enforce_from_str: str = os.getenv("YOUTUBE_DAILY_LIMIT_ENFORCE_FROM", "2026-09-24")
try:
    YOUTUBE_DAILY_LIMIT_ENFORCE_FROM: _date = _date.fromisoformat(_youtube_daily_limit_enforce_from_str)
except ValueError as e:
    logger.warning(f"⚠️ YOUTUBE_DAILY_LIMIT_ENFORCE_FROM parse error: {e}. 即時強制にフォールバックします。")
    YOUTUBE_DAILY_LIMIT_ENFORCE_FROM = _date(2000, 1, 1)

# 日次上限を「使い切ったあとに、追加でプリントをやれば延長できる」ようにするための設定。
# 上限で一律に打ち切るのではなく、もっと見たいなら勉強を1枚足す、という交換にする。
#
# YOUTUBE_EXTENSION_QUEST_IDS は延長の対象になるクエスト(quest_master.quest_id)。
# 既定値は quest_data.py の「プリント」(31/智矢)と「なぞり書きプリント」(307/娘)で、
# どちらも type='infinite'(1日に何度でも報告できる)である。空文字にすると延長機能を
# 無効化できる。
_youtube_extension_quest_ids_str: str = os.getenv("YOUTUBE_EXTENSION_QUEST_IDS", "31,307")
YOUTUBE_EXTENSION_QUEST_IDS: list[int] = []
if _youtube_extension_quest_ids_str:
    try:
        YOUTUBE_EXTENSION_QUEST_IDS = [
            int(q.strip()) for q in _youtube_extension_quest_ids_str.split(",") if q.strip().isdigit()
        ]
    # isdigit() で絞ってから int() しているため実際には送出されないが、
    # 設定のパース失敗で config 全体のロードを落とさないための保険。
    # 他の同種ブロックが Exception を捕捉しているのは先に書かれたコードの名残で、
    # ここでは int() が送出しうる ValueError に絞る。
    except ValueError as e:
        logger.warning(f"⚠️ YOUTUBE_EXTENSION_QUEST_IDS parse error: {e}")

# プリント1枚あたり何分ぶん上限を延ばすか、および1日に何回まで延長できるか。
# 回数に上限を設けるのは、プリントを大量に出せば無制限に見られる状態にしないため。
# どちらも0以下にすると延長機能は無効になる。
# 2026-09-23: 要件確認済みで30分→10分に変更(プリント1枚の延長幅を縮小)。
YOUTUBE_EXTENSION_MINUTES_PER_QUEST: int = _get_int_env("YOUTUBE_EXTENSION_MINUTES_PER_QUEST", 10)
YOUTUBE_EXTENSION_MAX_PER_DAY: int = _get_int_env("YOUTUBE_EXTENSION_MAX_PER_DAY", 2)

# 涼花は今年度は自宅保育(登校しない)のため、is_user_currently_in_free_time
# (登校/下校を前提としたルーティンフロー(routine_data.py)の自由時間判定)の
# 対象外とするユーザーIDの集合(Issue報告、2026-09-24)。このゲートを涼花にも
# 適用すると、平日07:50(登校の締切)〜14:00(下校の開始)の間ずっと「自由時間では
# ない」扱いに固定され、YouTube系ごほうび券が一律使えなくなっていた
# (登校前提の設計と、登校しない実態のミスマッチ)。ここに含まれるユーザーには
# このゲートを適用せず、下記のお昼寝ブロックのみを適用する
# (services/quest/inventory_service.py)。
YOUTUBE_HOME_CARE_USER_IDS: set[str] = {"daughter"}

# お昼寝の時間帯(要件確認済み、2026-09-24)。この間は涼花・智矢とも
# YouTube系ごほうび券を使えない。自由時間ゲート・自宅保育の適用除外(上記)とは
# 別軸の制限で、ルーティンフローの状態に関わらず(休日=土日・祝日・家の休みを除き)常に適用する
# (services/quest/inventory_service.py)。"HH:MM"形式。未設定/空文字はデフォルト値、
# パース失敗時は安全側(=開始・終了が同じ00:00になり実質無効化される)に
# フォールバックする(_get_int_envと同じ「空文字は未設定として扱う」方式。
# Claude Code Reviewの指摘: os.getenv(name, default)だけだと、.env.exampleの
# 空文字プレースホルダーをそのまま.envへコピーした場合にデフォルトへ
# フォールバックせずパース失敗し、お昼寝ブロックが意図せず無効化されていた)。
_youtube_nap_block_start_str: str = os.getenv("YOUTUBE_NAP_BLOCK_START", "").strip() or "13:30"
_youtube_nap_block_end_str: str = os.getenv("YOUTUBE_NAP_BLOCK_END", "").strip() or "15:00"
try:
    YOUTUBE_NAP_BLOCK_START: _time_of_day = _time_of_day.fromisoformat(_youtube_nap_block_start_str)
    YOUTUBE_NAP_BLOCK_END: _time_of_day = _time_of_day.fromisoformat(_youtube_nap_block_end_str)
except ValueError as e:
    logger.warning(f"⚠️ YOUTUBE_NAP_BLOCK_START/END parse error: {e}. お昼寝ブロックを無効化します。")
    YOUTUBE_NAP_BLOCK_START = _time_of_day(0, 0)
    YOUTUBE_NAP_BLOCK_END = _time_of_day(0, 0)

# 「はぐるまで あそぶ」(family-quest/public/gear/)を1日に遊べる合計時間(秒)。
# 平日5分・土日10分(智矢・涼花とも。要件確認済み、2026-12-30・2027-01-01)。土日の判定は、お昼寝ブロックなど
# ほかの休日ルールと同じ core.jp_holidays.is_offday(土日・祝日・家の休み)に揃える。
# 遊べるのは宿題(智矢はピアノも)と夜のすごろくが全部終わってから(services/quest/gear_service.py)。
GEAR_DAILY_LIMIT_SECONDS_WEEKDAY: int = 5 * 60
GEAR_DAILY_LIMIT_SECONDS_OFFDAY: int = 10 * 60
# 歯車とぬいぐるみで遊べるのはこの時刻まで。平日も休日も同じ(要件確認済み、2026-12-31・2027-01-01)。
GEAR_PLAY_END: _time_of_day = _time_of_day(21, 0)

# ==========================================
# 15. 週次レポート設定
# ==========================================
# weekly_analyze_report.py が電力量(kWh)から電気代を概算するときの単価(円/kWh)。
# Issue #663: 以前は weekly_analyze_report.py に直書きされており、コメント自身が
# 「本来はconfig.pyまたは.envから読み込むべき値」と書いていた。電気料金は地域・
# 契約で変わる個人環境値のため、.env で上書きできるようにする。
ELEC_PRICE_PER_KWH: int = _get_int_env("ELEC_PRICE_PER_KWH", 31)


# ==========================================
# 16. ダッシュボード公開設定
# ==========================================
# #829: 以前はStreamlit製の「詳細表示」(dashboard.py)を `unified_server.py` が
# リバースプロキシしていたが、Streamlit版は廃止した。ダッシュボードは
# `routers/dashboard_router.py` がこのサーバー自身の中でHTMLを直接組み立てて返す
# (かんたん表示のみ。詳細表示・表示モード切替UIは廃止)ため、外部プロセスへの
# 中継は無くなった。外部からのアクセス制御は他のパスと同じくエッジの
# Cloudflare Accessに委譲する(Issue #321・2026-09-03決定)。
#
# 重要: このパスは `unified_server.py` の `allowed_webhook_paths` とは逆で、
# **Cloudflare Access側でバイパス設定をしてはいけない**(バイパスすると無認証で
# ダッシュボードが外部公開される)。詳細は
# `docs/runbooks/cloudflare_access_connectivity_check.md` を参照。
DASHBOARD_ENABLED: bool = os.getenv("DASHBOARD_ENABLED", "true").strip().lower() != "false"
# 公開パス。先頭のスラッシュを保証し、末尾のスラッシュは落とす("/dashboard" 形式に正規化)。
DASHBOARD_BASE_PATH: str = "/" + os.getenv("DASHBOARD_BASE_PATH", "dashboard").strip().strip("/")

# アプリの通知(Web Push)。署名鍵は初めて使うときに自動生成する(services/web_push_service.py)。
DASHBOARD_VAPID_KEY_PATH: str = os.getenv("DASHBOARD_VAPID_KEY_PATH") or os.path.join(
    BASE_DIR, "dashboard_vapid_private.pem"
)
# 配信サービスが送信元に連絡するための宛先(mailto: か https:)。
DASHBOARD_PUSH_CONTACT: str = os.getenv("DASHBOARD_PUSH_CONTACT", "mailto:admin@example.com")

# ホーム画面のリンクカードから開く外部サービス。ダッシュボード内に機能・表示は持たず、
# リンクのみを置く方針(#829)。
ASA_NOTE_URL: str = os.getenv("ASA_NOTE_URL", "https://asa-note.vercel.app/")
YORU_NOTE_URL: str = os.getenv("YORU_NOTE_URL", "https://yorunote-mm.vercel.app/")

# 電気代の概算に使う単価(円/kWh)。契約プラン・時間帯別料金・燃料費調整は考慮しない固定値で、
# 「概算」であることを画面にも出している(analysis_service / power_analysis_service が共有する)。
ELECTRICITY_YEN_PER_KWH: float = _get_float_env("ELECTRICITY_YEN_PER_KWH", 31.0)

# 電気代と気温を突き合わせる分析(/dashboard/power)用の天気データの取得地点。
# monitors/weather_monitor.py が Open-Meteo(キー不要の無料API)から日次の気温を取得し、
# weather_history へ `WEATHER_LOCATION_NAME` の地点名で書き込む。既定は伊丹市付近。
WEATHER_LOCATION_NAME: str = (os.getenv("WEATHER_LOCATION_NAME") or "伊丹").strip() or "伊丹"
WEATHER_LATITUDE: float = _get_float_env("WEATHER_LATITUDE", 34.78)
WEATHER_LONGITUDE: float = _get_float_env("WEATHER_LONGITUDE", 135.40)


# ==========================================
# 17. 祝日・休日判定設定
# ==========================================
# 「国民の祝日」そのものは core/jp_holidays.py がローカル計算で判定する(外部の
# 暦ライブラリは入れない)。ここで設定するのは、祝日ではないが家庭の運用上は
# 休日として扱いたい日(年末年始・お盆・学校の振替休業日・家族旅行など)である。
#
# YYYY-MM-DD をカンマ区切りで列挙する(例: "2026-12-29,2026-12-30,2026-12-31")。
# ここに入れた日は、すごろく(ルーティン)・デイリークエストの曜日判定・
# YouTubeごほうび券の日次上限のすべてで土日や祝日と同じ扱いになる。
# 解釈できない要素は警告ログを出して無視する(設定ミスでconfig全体を落とさない)。
#
# 学校の長期休みは、実機の .env を編集できないとき(外出先など)でもデプロイだけで
# 反映できるよう、下の SCHOOL_BREAK_PERIODS にも (初日, 最終日) で書ける。
# どちらに書いた日も同じ「家の休み」になり、終わった期間は残っていても影響しない。
SCHOOL_BREAK_PERIODS: tuple[tuple[_date, _date], ...] = (
    (_date(2026, 12, 30), _date(2027, 1, 7)),  # 2026年度の冬休み
)
# 学校の長期休みでも仕事がある人。長期休みを休日に数えず、土日と祝日だけを休みにする
# (すごろくと、その人だけが対象のクエストに効く。要件確認済み、2026-12-30)。
SCHOOL_BREAK_WORKING_USER_IDS: frozenset[str] = frozenset({"dad"})
_extra_holiday_dates_str: str = os.getenv("EXTRA_HOLIDAY_DATES", "")
_extra_holiday_dates: set = {
    _date.fromordinal(_day)
    for _first, _last in SCHOOL_BREAK_PERIODS
    for _day in range(_first.toordinal(), _last.toordinal() + 1)
}
for _raw_date in _extra_holiday_dates_str.split(","):
    _raw_date = _raw_date.strip()
    if not _raw_date:
        continue
    try:
        _extra_holiday_dates.add(_date.fromisoformat(_raw_date))
    except ValueError:
        logger.warning(
            f"⚠️ EXTRA_HOLIDAY_DATES の要素 '{_raw_date}' は YYYY-MM-DD として "
            "解釈できません。この要素は無視します。"
        )
EXTRA_HOLIDAY_DATES: frozenset = frozenset(_extra_holiday_dates)

# ==========================================
# 18. えむふじんブログ監視・LINE通知設定
# ==========================================
# monitors/mfujin_blog_monitor.py が「コミックエッセイ えむふじんがあらわれた」
# (https://mfujin.blog.jp/) の最新記事を巡回し、漫画記事と判定できた場合のみ
# 本文中の漫画画像をLINEへ通知する個人用機能。HTML解析の実装は
# services/mfujin_blog_service.py に集約する。
MFUJIN_BLOG_ENABLED: bool = os.getenv("MFUJIN_BLOG_ENABLED", "true").strip().lower() != "false"
MFUJIN_BLOG_TOP_URL: str = os.getenv("MFUJIN_BLOG_TOP_URL", "https://mfujin.blog.jp/").strip()
# 同じ livedoor blog(blog.jp)系のテンプレートで、えむふじんと同様に巡回・通知する追加サイト。
# "表示名=URL" のカンマ区切り(表示名は通知カード・エラー通知に出る)。空文字で追加なし。
_mfujin_extra_sites_str: str = os.getenv(
    "MFUJIN_BLOG_EXTRA_SITES",
    "howawand=https://howawand.blog.jp/,yashiroazuki=https://yashiroazuki.blog.jp/",
)
MFUJIN_BLOG_EXTRA_SITES: list[tuple[str, str]] = [
    (label.strip(), url.strip())
    for label, _, url in (item.partition("=") for item in _mfujin_extra_sites_str.split(","))
    if label.strip() and url.strip()
]
# 巡回対象の全サイト [(表示名, トップURL), ...]。先頭が従来のえむふじん。
MFUJIN_BLOG_SITES: list[tuple[str, str]] = [("えむふじん", MFUJIN_BLOG_TOP_URL), *MFUJIN_BLOG_EXTRA_SITES]
# 通知先を既存の LINE_USER_ID と分けたい場合のみ設定する(未設定なら LINE_USER_ID を使う)。
MFUJIN_BLOG_LINE_USER_ID: str = os.getenv("MFUJIN_BLOG_LINE_USER_ID", "").strip() or LINE_USER_ID
# 「漫画記事」とみなさない除外カテゴリ(カンマ区切り、完全一致)。2026-09にサイドバーの
# カテゴリ一覧で実在を確認した値を既定値にしている。サイト側でカテゴリが増減した場合は
# ここを更新するだけでよい(コード変更不要)。
_mfujin_excluded_categories_str: str = os.getenv(
    "MFUJIN_BLOG_EXCLUDED_CATEGORIES",
    "PR記事,お知らせ,自己紹介と連絡先,記事紹介,おまとめ,再掲載,公式紹介記事",
)
MFUJIN_BLOG_EXCLUDED_CATEGORIES: list[str] = [
    c.strip() for c in _mfujin_excluded_categories_str.split(",") if c.strip()
]
# 抽出した本編漫画画像がこの枚数未満なら送信しない(0枚を含む。PR記事等の除外カテゴリに
# 該当しないのに0枚だった場合は、HTML構造が変わった疑いとして誤送信せずエラー通知する)。
MFUJIN_BLOG_MIN_IMAGE_COUNT: int = _get_int_env("MFUJIN_BLOG_MIN_IMAGE_COUNT", 1)
MFUJIN_BLOG_REQUEST_TIMEOUT_SEC: int = _get_int_env("MFUJIN_BLOG_REQUEST_TIMEOUT_SEC", 20)
# 画像1枚あたりの検証(HEADリクエスト)で許容する上限サイズ。超過分は送信対象から除外する。
MFUJIN_BLOG_IMAGE_MAX_SIZE_MB: int = _get_int_env("MFUJIN_BLOG_IMAGE_MAX_SIZE_MB", 10)
# LINE送信の試行回数の上限。失敗(status='failed')した記事は次回の巡回で再送するが、
# この回数に達しても送れなかった記事は status='failed_permanent' にして再送をやめる
# (リクエスト不正の400のように再試行しても直らない失敗で、巡回のたびにERROR・Discord
# 通知を繰り返さないため。Issue #1087)。巡回は1日2回なので既定3回=約1.5日。
MFUJIN_BLOG_MAX_SEND_ATTEMPTS: int = _get_int_env("MFUJIN_BLOG_MAX_SEND_ATTEMPTS", 3)

# ==========================================
# 20. ログのダウンロード設定
# ==========================================
# ダッシュボードのシステムページから logs/*.log をスマホへダウンロードするための設定
# (services/log_download_service.py)。1ファイルあたりの返却サイズ上限で、超えた場合は
# 末尾側だけを返す。
LOG_DOWNLOAD_MAX_MB: int = _get_int_env("LOG_DOWNLOAD_MAX_MB", 10)
# 複数選択でまとめてダウンロードするときの合計サイズ上限。超える選択は 413 で拒否する
# (Raspberry Piのメモリ上で連結するため、無制限にしない)。
LOG_DOWNLOAD_MAX_TOTAL_MB: int = _get_int_env("LOG_DOWNLOAD_MAX_TOTAL_MB", 30)

# ==========================================
# 21. GitHub Actions ワークフローの時刻起動設定
# ==========================================
# GitHub Actions の schedule(cron)は混雑時に数時間遅れることがある(実測で2〜3時間)。
# 時刻どおりに動かしたいワークフローを、ラズパイの cron から workflow_dispatch で起動する
# (tools/github_workflow_dispatch.py)。起動先のリポジトリ・ワークフローは個人環境値なので
# .env にだけ置き、このリポジトリには書かない。
# トークンは Fine-grained token で、対象リポジトリの Actions: Read and write のみを付ける。
GITHUB_DISPATCH_TOKEN: Optional[str] = os.getenv("GITHUB_DISPATCH_TOKEN")
# "owner/repo" 形式
GITHUB_DISPATCH_REPO: str = os.getenv("GITHUB_DISPATCH_REPO", "").strip()
# ワークフローのファイル名(例: "post.yml")
GITHUB_DISPATCH_WORKFLOW: str = os.getenv("GITHUB_DISPATCH_WORKFLOW", "").strip()
GITHUB_DISPATCH_REF: str = os.getenv("GITHUB_DISPATCH_REF", "main").strip() or "main"
GITHUB_DISPATCH_TIMEOUT_SEC: int = _get_int_env("GITHUB_DISPATCH_TIMEOUT_SEC", 20)

# ==========================================
# 22. 家族の脱出ゲーム設定
# ==========================================
# 家族で遊ぶ脱出ゲーム「ギアロボの研究所から脱出せよ」(routers/escape_game_router.py)を
# 常に開いておくか。ふだんはダッシュボードの「管理者向け」→「脱出ゲーム」のスイッチで
# 入れ切りする(再起動不要。入れてから escape_game_service.SWITCH_HOURS 時間で自動で閉じる)ので、
# ここは false のままでよい。true にするとスイッチでは切れなくなる。閉じている間は
# 管理たんまつ(`/dashboard/escape`)も答え合わせAPIも404になり、ファミクエの
# 「ギアロボの いろさがし」(/quest/nazo/index.html)は「おやすみ」を出す。
# 答え合わせはDB・通知に触れないので、開いたままでも家族の記録は変わらない。
ESCAPE_GAME_ENABLED: bool = os.getenv("ESCAPE_GAME_ENABLED", "false").strip().lower() == "true"

# ==========================================
# ノートシリーズ(Supabase)の控えの設定 (AsaNote#700)
# ==========================================
# tools/backup_note_supabase.py が毎晩、DB と写真を暗号化して NAS に置く。3つとも空なら対象外。
# 設定のしかたと戻し方は docs/runbooks/note_backup.md。
# NOTE_* は共有プロジェクト(10アプリ)、OYA_* はおやノート専用のプロジェクト。
NOTE_BACKUP_DB_URL: str = os.getenv("NOTE_BACKUP_DB_URL", "").strip()
NOTE_BACKUP_API_URL: str = os.getenv("NOTE_BACKUP_API_URL", "").strip()
NOTE_BACKUP_SERVICE_KEY: str = os.getenv("NOTE_BACKUP_SERVICE_KEY", "").strip()
OYA_BACKUP_DB_URL: str = os.getenv("OYA_BACKUP_DB_URL", "").strip()
OYA_BACKUP_API_URL: str = os.getenv("OYA_BACKUP_API_URL", "").strip()
OYA_BACKUP_SERVICE_KEY: str = os.getenv("OYA_BACKUP_SERVICE_KEY", "").strip()
# age の公開鍵(age1...)。復号用の秘密鍵は、ラズパイにも NAS にも置かない
NOTE_BACKUP_AGE_RECIPIENT: str = os.getenv("NOTE_BACKUP_AGE_RECIPIENT", "").strip()
NOTE_BACKUP_RETENTION_DAYS: int = _get_int_env("NOTE_BACKUP_RETENTION_DAYS", 60)
NOTE_BACKUP_KEEP_LATEST: int = max(1, _get_int_env("NOTE_BACKUP_KEEP_LATEST", 7))
NOTE_BACKUPS_DIR: str = os.path.join(NAS_PROJECT_ROOT, "note_backups")
