# MY_HOME_SYSTEM/services/switchbot_service.py
import datetime
import threading
import time
import hashlib
import hmac
import base64
import uuid
from typing import Dict, Any, Optional

import requests
import config
# (以前ここにあった `from common import retry_api_call` のコメントは、common.py ごと廃止された。Issue #664)

from core import state_file
from core.jp_holidays import is_offday
from core.logger import setup_logging   # 修正: core.loggerを使用
from core.utils import get_now_jst, retry_with_backoff
from models.switchbot import DeviceStatusResponse
from services import nature_remo_service, notification_service

logger = setup_logging("service.switchbot")

DEVICE_NAME_CACHE: Dict[str, str] = {}
# fetch_device_name_cache() の呼出元がどこにも無く DEVICE_NAME_CACHE が常に空のままだった
# 問題(#411 S-L2)への対応。lifespan からの明示的な事前ロードは行わず、
# get_device_name_by_id() の初回呼出し(＝最初のWebhook受信)時に一度だけ遅延ロードする。
# Issue #533: 以前は bool(_fetch_attempted)で「一度でも試みたら二度と取得しない」だったため、
# 最初の Webhook 到着時に SwitchBot API/DNS が落ちていると(起動直後・ネットワーク瞬断で
# 起きやすい)devices.json に無いデバイスは再起動まで Unknown_<mac> のままだった。
# 最終試行時刻(monotonic)を持ち、DEVICE_NAME_FETCH_RETRY_SEC 経過後に再試行する。
_last_fetch_attempt_at: Optional[float] = None
DEVICE_NAME_FETCH_RETRY_SEC: float = 600.0
# #439: DEVICE_NAME_CACHE/_last_fetch_attempt_at は複数のWebhookリクエストスレッドから
# 並行してアクセスされうる。「キャッシュが空か確認してから_last_fetch_attempt_atを更新する」
# チェックのタイミングが重なると、初回リクエストが集中した際にAPI呼び出しが
# 複数回走ってしまうため、このLockで保護する(APIコール自体はLock外で行う)。
_device_cache_lock = threading.Lock()

def request_switchbot_api(url: str, headers: Dict[str, str], max_retries: int = 4) -> Optional[Dict[str, Any]]:
    """SwitchBot APIへのリクエスト（Exponential Backoff リトライ付き）。

    #661: バックオフのループ自体は `core.utils.retry_with_backoff` に寄せた
    (以前はここに独自ループがあった)。GETは冪等なので再送して安全である。
    コマンド送信の `post_switchbot_api` は「消灯を2回送る」等の二重実行が
    副作用として現れうるため、統合の対象外として単発のままにしてある。

    リトライ対象は接続断・タイムアウトだけで、401等の恒久的なエラーは
    再送しても無駄なので即座に諦める。いずれの失敗も例外を投げずに None を
    返し(Fail-Soft)、システム全体を止めない。ただしAPIの応答が想定外の形
    だった場合(Pydanticの検証エラー)は None に混ぜず呼び出し元へ送出する
    — 「通信できなかった」と区別がつかなくなるため。
    """
    # 最終試行ぶんの警告は on_retry が呼ばれないため、試行回数を自前で数えて
    # 例外ハンドラ側から同じ書式で出す(「何回粘ったか」をログから読むため)。
    attempts = {"n": 0}

    def _fetch() -> Dict[str, Any]:
        attempts["n"] += 1
        response = requests.get(url, headers=headers, timeout=10.0)
        response.raise_for_status()
        # exclude_unset: 呼び出し側は `"temperature" in data` のようにキーの有無で分岐するため、
        # レスポンスに無かったフィールドを None で補わず、従来の dict と同じ形で返す。
        return DeviceStatusResponse(**response.json()).model_dump(exclude_unset=True)

    def _warn_connection_issue(error: BaseException) -> None:
        # ERRORではなくWARNINGとし、Tracebackは出さない
        logger.warning(f"⚠️ SwitchBot API connection issue (Attempt {attempts['n']}/{max_retries}): {error}")

    def _on_retry(_attempt: int, delay: float, error: BaseException) -> None:
        _warn_connection_issue(error)
        logger.debug(f"Retrying in {delay} seconds...")

    try:
        return retry_with_backoff(
            _fetch,
            max_retries=max_retries - 1,  # max_retries は初回を含む総試行回数
            retryable_exceptions=(requests.exceptions.Timeout, requests.exceptions.ConnectionError),
            base_delay=1.0,
            on_retry=_on_retry,
        )
    except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as e:
        _warn_connection_issue(e)
    except requests.exceptions.RequestException as e:
        # 認証エラー(401)などの致命的なものはERRORとして扱う
        logger.error(f"❌ SwitchBot API fatal error: {e}")

    # Fail-Soft: 最終的に失敗した場合は None を返し、システムを止めない
    logger.warning("⚠️ SwitchBot API completely failed after retries. Operating in Fail-Soft mode.")
    return None


def post_switchbot_api(url: str, headers: Dict[str, str], json_data: Dict[str, Any]) -> Dict[str, Any]:
    """SwitchBot APIへのPOSTリクエスト（コマンド動作用。単発・リトライなし）。

    #661: docstring に「リトライ付き」とあったが実装は単発の `requests.post` で、
    リトライを行うのは GET 側の `request_switchbot_api` だけ。コマンド送信は
    「消灯を2回送る」等の二重実行が副作用として現れうるため、単発のままにして
    説明の方を実装に合わせた(リトライを入れる場合は冪等性の検討とセットで行うこと)。
    """
    response = requests.post(url, headers=headers, json=json_data, timeout=10)
    response.raise_for_status()
    # コマンド送信レスポンスは汎用的なJSONが返るため、モデルバリデーションは行わずに返す
    return response.json()

def send_device_command(device_id: str, command: str, parameter: str = "default", command_type: str = "command") -> Optional[Dict[str, Any]]:
    """指定されたデバイスにコマンドを送信する"""
    url = f"{config.SWITCHBOT_API_HOST}/v1.1/devices/{device_id}/commands"
    headers = create_switchbot_auth_headers()
    if not headers:
        return None
        
    payload = {
        "command": command,
        "parameter": parameter,
        "commandType": command_type
    }
    
    try:
        response_data = post_switchbot_api(url, headers, payload)
        return response_data
    except Exception as e:
        logger.error(f"Failed to send command [{command}] to device [ID:{device_id}]: {e}")
        return None

# 休日(土日・祝日・家の休み)にテレビをつけられない時間帯 [開始時, 終了時)。
# 12:00〜14:00(昼の休憩)と20:00以降(夜)。monitors/tv_lock_monitor.py が同じ時刻に
# プラグをオフにし、ここで自動ON(trigger_tv_unlock)も止める。
TV_OFFDAY_BLOCKED_HOURS = ((12, 14), (20, 24))
# 夜のおしまい(この時刻から翌朝まで)。平日も休日も、自動ONはせず、YouTubeの券も使えない
# (要件確認済み、2026-12-30)。大人が自分でつけたテレビは、平日には切らない。
NIGHT_START_HOUR = 20
NIGHT_END_HOUR = 5


def get_tv_power_watts() -> float | None:
    """TVプラグ(Plug Mini)が測っている現在の消費電力(W)を返す。取得できなければNone。

    プラグのステータスは電力を `weight`(Plug Mini)・`power`・`watt` のいずれかで返す
    (monitors/switchbot_power_monitor.py と同じ候補)。
    """
    if not config.TV_PLUG_DEVICE_ID:
        return None
    status = get_device_status(config.TV_PLUG_DEVICE_ID)
    if not status or status.get("statusCode") != 100:
        return None
    body = status.get("body") or {}
    for key in ("weight", "power", "watt"):
        value = body.get(key)
        if value is None:
            continue
        try:
            watts = float(value)
        except (TypeError, ValueError):
            continue
        if watts >= 0:
            return watts
    return None


# 「テレビを消せたか確認できないままプラグを切った」理由と、画面・通知に出す説明。
# キーは config.TV_UNGRACEFUL_CUT_FILE に記録し、monitors/health_watch.py の
# チェック15(check_tv_ungraceful_cut)が説明文の方を使う。
TV_CUT_FAILURE_REASONS: dict[str, str] = {
    "remote_not_configured": (
        "テレビのリモコン設定(Nature Remo)が入っていないため、"
        "テレビがついたままプラグを切りました"
    ),
    "power_unavailable": (
        "プラグの消費電力を取得できず、テレビが消えているか確認できないまま"
        "プラグを切りました"
    ),
    "remote_send_failed": (
        "リモコンの電源信号を送れず、テレビがついたままプラグを切りました"
    ),
    "power_did_not_drop": (
        "リモコンの電源信号を送ったあとも消費電力が下がらず、"
        "テレビが消えたか確認できないままプラグを切りました"
    ),
}


def _record_tv_cut_outcome(reason: str | None, watts: float | None) -> None:
    """プラグを切る直前に「テレビを消せたか」を記録する(health_watch のチェック15が読む)。

    `reason` が None なら消せた(または元から消えていた)ので正常として上書きする。
    記録ファイルを消すのではなく正常で上書きするのは、削除の競合を避けるためと、
    「最後に確認できたのはいつか」を画面に出せるようにするため。
    """
    state_file.write_json_atomic(config.TV_UNGRACEFUL_CUT_FILE, {
        "at": get_now_jst().isoformat(),
        "reason": reason,
        "detail": TV_CUT_FAILURE_REASONS.get(reason or "", ""),
        "watts": watts,
    })


def turn_off_tv_gracefully(sleep=time.sleep) -> dict[str, Any] | None:
    """テレビがついていれば先にリモコンで消してから、TVプラグの電源をOFFにする。

    電源が入ったままプラグで100Vを断つのを避けるため(テレビ内蔵ストレージ・録画への
    負担、および「点灯したまま通電を断つと、休日13:59のプラグONで通電が戻った瞬間に
    テレビがオンへ復帰する」=「休日の14時にテレビが勝手につく」の防止)。
    Nature Remoでテレビを操作できる設定(nature_remo_service.is_tv_remote_configured)
    があり、消費電力が TV_POWER_ON_THRESHOLD_WATTS 以上(=オン状態)のときだけ、
    Nature Remoで電源信号を送り、消費電力が下がるまで最大 TV_GRACEFUL_OFF_WAIT_SECONDS 秒待つ。
    消費電力を取得できない・リモコン未設定・リモコンの送信失敗・待っても下がらない場合も、
    ロックが目的なのでプラグは必ず切る。戻り値は最後のプラグ OFF コマンドの結果。

    消しそこなった(=オンのまま切った可能性がある)ときは、理由を
    `_record_tv_cut_outcome` で記録し、health_watch のチェック15からダッシュボードと
    Discordへ出す。とくに「リモコン未設定」は、以前はログも記録も一切残さず素通り
    していたため、点灯中のテレビを毎回プラグで切っていても気づく手がかりが無かった。

    なお `_tv_still_on_after_recheck` が「下がっていた」と判断してトグルを送らない経路は、
    意図的な安全策(トグルで逆につけてしまうのを避ける)のため記録の対象にしない。
    """
    cut_reason: str | None = None
    threshold = config.TV_POWER_ON_THRESHOLD_WATTS
    # リモコン未設定でも消費電力は読む。「テレビがついたまま切ったのか」を
    # 判断できないと、記録も通知もできないため(以前はこの分岐で一切読まなかった)。
    watts = get_tv_power_watts()
    if not nature_remo_service.is_tv_remote_configured():
        if watts is None:
            logger.warning(
                "📺 TV remote is not configured and the consumption is unavailable; cutting the plug as is."
            )
            cut_reason = "power_unavailable"
        elif watts >= threshold:
            logger.error(
                f"❌ TV remote (Nature Remo) is not configured; cutting the plug while the TV is on ({watts:.1f}W)."
            )
            cut_reason = "remote_not_configured"
        else:
            # テレビが消えていれば、リモコンが無くても実害が無い(記録しない)。
            logger.info(f"📺 TV remote is not configured, but the TV is already off ({watts:.1f}W < {threshold}W).")
    elif watts is None:
        logger.warning("📺 TV consumption unavailable; cutting the plug without the remote.")
        cut_reason = "power_unavailable"
    elif watts < threshold:
        logger.info(f"📺 TV is already off ({watts:.1f}W < {threshold}W).")
    elif not _tv_still_on_after_recheck(threshold, sleep):
        logger.info("📺 TV power dropped on recheck (already turning off); skipping the remote toggle.")
    else:
        logger.info(f"📺 TV is on ({watts:.1f}W >= {threshold}W). Turning it off with the remote first.")
        if not nature_remo_service.send_tv_power():
            logger.error("❌ TV remote power signal failed; cutting the plug anyway.")
            cut_reason = "remote_send_failed"
        else:
            waited = 0
            while waited < config.TV_GRACEFUL_OFF_WAIT_SECONDS:
                sleep(_TV_POWER_POLL_SECONDS)
                waited += _TV_POWER_POLL_SECONDS
                watts = get_tv_power_watts()
                if watts is not None and watts < threshold:
                    logger.info(f"✅ TV turned off by the remote ({watts:.1f}W).")
                    break
            else:
                # WARNING から ERROR へ上げた: これは「テレビがついたまま100Vを断った」
                # 可能性そのもので、休日14時の勝手なオンの直接原因になる。
                logger.error("❌ TV power did not drop after the remote turnOff; cutting the plug anyway.")
                cut_reason = "power_did_not_drop"

    _record_tv_cut_outcome(cut_reason, watts)
    return send_device_command(config.TV_PLUG_DEVICE_ID, "turnOff")


# 消費電力が下がったかを確かめる間隔(秒)
_TV_POWER_POLL_SECONDS = 5


def _tv_still_on_after_recheck(threshold: float, sleep=time.sleep) -> bool:
    """電源信号を送る直前に消費電力を取り直し、まだオン状態ならTrue。

    Nature Remoの電源信号はトグルなので、直前に手で消した・プラグの電力値が遅れている
    だけのテレビへ送ると逆にテレビをつけてしまう。再取得で下がっていた、または
    取得できなかったときはFalse(信号を送らずプラグだけ切る)。
    """
    sleep(_TV_POWER_POLL_SECONDS)
    watts = get_tv_power_watts()
    return watts is not None and watts >= threshold


def is_night(now: datetime.datetime | None = None) -> bool:
    """夜のおしまいの時間(20:00〜翌5:00)かどうかを返す。平日・休日を問わない。"""
    now = now or get_now_jst()
    return now.hour >= NIGHT_START_HOUR or now.hour < NIGHT_END_HOUR


def is_tv_blocked_now(now: datetime.datetime | None = None) -> bool:
    """休日のテレビ禁止時間帯(TV_OFFDAY_BLOCKED_HOURS)かどうかを返す。平日は常にFalse。"""
    now = now or get_now_jst()
    if not is_offday(now):
        return False
    return any(start <= now.hour < end for start, end in TV_OFFDAY_BLOCKED_HOURS)


def get_tv_block_state(now: datetime.datetime | None = None) -> dict[str, Any] | None:
    """休日のテレビ禁止時間帯の状態を返す(ごほうび券の使用可否・family-questの予告表示用)。

    平日、または TV_PLUG_DEVICE_ID 未設定(=ロック自体が無い環境)のときはNone。
    - is_blocked: いま禁止時間帯か
    - blocked_until: 禁止が終わる "HH:MM"。20時以降の枠は翌日まで続くためNone
    - next_block_starts_at / seconds_until_next_block: 次の禁止開始の "HH:MM" と
      そこまでの秒数(禁止中・本日もう禁止が無いときはNone)
    - windows: 本日の禁止枠の一覧(表示用。終了が日付をまたぐ枠の end はNone)
    """
    if not config.TV_PLUG_DEVICE_ID:
        return None
    now = now or get_now_jst()
    if not is_offday(now):
        return None
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    windows: list[dict[str, Any]] = []
    is_blocked = False
    blocked_until: str | None = None
    next_start: datetime.datetime | None = None
    for start, end in TV_OFFDAY_BLOCKED_HOURS:
        start_dt = midnight + datetime.timedelta(hours=start)
        end_dt = midnight + datetime.timedelta(hours=end)
        windows.append({"start": f"{start:02d}:00", "end": None if end >= 24 else f"{end:02d}:00"})
        if start_dt <= now < end_dt:
            is_blocked = True
            blocked_until = None if end >= 24 else f"{end:02d}:00"
        elif now < start_dt and next_start is None:
            next_start = start_dt
    if is_blocked or next_start is None:
        return {
            "is_blocked": is_blocked,
            "blocked_until": blocked_until,
            "next_block_starts_at": None,
            "seconds_until_next_block": None,
            "windows": windows,
        }
    return {
        "is_blocked": False,
        "blocked_until": None,
        "next_block_starts_at": next_start.strftime("%H:%M"),
        "seconds_until_next_block": int((next_start - now).total_seconds()),
        "windows": windows,
    }


def get_youtube_block_state(now: datetime.datetime | None = None) -> dict[str, Any]:
    """YouTubeの券を使えない時間帯の状態を、`get_tv_block_state` と同じ形で返す。

    夜(20:00〜翌5:00)は、平日も、テレビのプラグが未設定でも使えない。昼は休日のテレビ禁止時間帯に従う。
    """
    now = now or get_now_jst()
    windows: list[dict[str, Any]] = [{"start": f"{NIGHT_START_HOUR:02d}:00", "end": None}]
    if is_night(now):
        return {
            "is_blocked": True,
            "blocked_until": None,
            "next_block_starts_at": None,
            "seconds_until_next_block": None,
            "windows": windows,
        }
    tv_state = get_tv_block_state(now)
    if tv_state is not None:
        return tv_state
    night_start = now.replace(hour=NIGHT_START_HOUR, minute=0, second=0, microsecond=0)
    return {
        "is_blocked": False,
        "blocked_until": None,
        "next_block_starts_at": night_start.strftime("%H:%M"),
        "seconds_until_next_block": int((night_start - now).total_seconds()),
        "windows": windows,
    }


# #1057: プラグON後に消費電力を記録するまでの待ち時間(秒、累積ではなく各回の間隔)。
# 自由時間開始の1〜4分後に画面がつく事例で、通電時の自動オンか手動操作かを
# ログの時刻と電力で切り分けられるようにする。
TV_UNLOCK_POWER_LOG_DELAYS_SEC: tuple[int, ...] = (60, 120)


def _log_tv_power_after_unlock(context: str, sleep=None) -> None:
    """プラグONの60秒後・180秒後にTVの消費電力をINFOログへ残す(#1057)。

    リモコン信号は送らない。閾値(TV_POWER_ON_THRESHOLD_WATTS)以上なら
    「画面がついている」判定になるため、待機電力(20〜30W台)と点灯中
    (100W超)のどちらに近いかも含めて記録する。取得失敗でも例外にしない。
    """
    sleep = sleep or time.sleep
    elapsed = 0
    for delay in TV_UNLOCK_POWER_LOG_DELAYS_SEC:
        sleep(delay)
        elapsed += delay
        watts = get_tv_power_watts()
        if watts is None:
            logger.info(f"📺 TV power {elapsed}s after unlock ({context}): unavailable")
        else:
            state = "on" if watts >= config.TV_POWER_ON_THRESHOLD_WATTS else "standby/off"
            logger.info(
                f"📺 TV power {elapsed}s after unlock ({context}): "
                f"{watts:.1f}W (threshold {config.TV_POWER_ON_THRESHOLD_WATTS}W, {state})"
            )


def trigger_tv_unlock(context: str) -> None:
    """TVプラグの電源をONにする(非同期・Fail-Soft)。

    quest_service(クエスト承認時のTVロック解除)・routine_service(朝の準備
    チェックリスト全項目達成時)など、複数の呼び出し元から共有される処理。
    元は services/quest/quest_service.py の QuestService._trigger_tv_unlock
    だったが、routine_service側でも同じ処理が必要になったためこちらへ切り出した。
    呼び出し元は事前に config.TV_PLUG_DEVICE_ID が設定されているか確認すること
    (本関数自体は未設定時のガードを持たない、切り出し前の挙動を踏襲)。
    `context`はログ出力にのみ使う識別用の文字列(例: "quest_id=101")。
    """
    if is_night() or is_tv_blocked_now():
        logger.info(f"📺 TV Unlock skipped (夜、または休日のテレビ禁止時間帯): {context}")
        return

    def unlock_task():
        logger.info(f"📺 Initiating TV Unlock (Turn ON) for {context}")
        try:
            res = send_device_command(config.TV_PLUG_DEVICE_ID, "turnOn")
            if res and res.get("statusCode") == 100:
                logger.info("✅ TV Unlock successful.")
                _log_tv_power_after_unlock(context)
            else:
                raise Exception(f"API returned error: {res}")
        except Exception as e:
            logger.error(f"❌ TV Unlock failed: {e}")
            # Fail-Soft: エラー時は親グループへ通知
            if config.LINE_PARENTS_GROUP_ID:
                msg = "⚠️ テレビの電源ON（自動ロック解除）に失敗しました。お手数ですが、SwitchBotアプリ等から手動でつけてあげてください。"
                notification_service.send_push(
                    user_id=config.LINE_PARENTS_GROUP_ID,
                    messages=[{"type": "text", "text": msg}]
                )

    # APIコールでAPIルーティング（メインスレッド）をブロックしないよう非同期で実行
    t = threading.Thread(target=unlock_task, daemon=True)
    t.start()


def create_switchbot_auth_headers() -> Dict[str, str]:
    """認証ヘッダーを生成する関数"""
    token = config.SWITCHBOT_API_TOKEN
    secret = config.SWITCHBOT_API_SECRET
    
    # 修正: 型安全のため明示的にエンコード
    if not token or not secret:
        logger.warning("SwitchBot Token/Secret is missing in config.")
        return {}

    t = int(round(time.time() * 1000))
    nonce = uuid.uuid4().hex
    string_to_sign = '{}{}{}'.format(token, t, nonce)
    
    secret_bytes = bytes(secret, 'utf-8')
    string_to_sign_bytes = bytes(string_to_sign, 'utf-8')
    
    sign = base64.b64encode(
        hmac.new(secret_bytes, string_to_sign_bytes, digestmod=hashlib.sha256).digest()
    )
    
    return {
        'Authorization': token,
        'sign': str(sign, 'utf-8'),
        't': str(t),
        'nonce': nonce,
        'Content-Type': 'application/json; charset=utf8'
    }

def fetch_device_name_cache() -> bool:
    """全デバイスの名前を取得してメモリに記憶する関数"""
    global DEVICE_NAME_CACHE
    logger.info("SwitchBotデバイスリストを取得中...") # 修正: print -> logger
    
    try:
        url = "https://api.switch-bot.com/v1.1/devices"
        headers = create_switchbot_auth_headers()
        if not headers:
            return False

        res = request_switchbot_api(url, headers)

        # Fail-Soft対応: APIがNoneを返した場合はFalseとして安全に終了
        if not res:
            return False
        
        # statusCodeのチェックは request_switchbot_api 内のPydanticモデルでも行われるが念のため
        if res.get('statusCode') == 100:
            body = res.get('body', {})
            new_names: Dict[str, str] = {}
            # 通常デバイス
            for d in body.get('deviceList', []):
                new_names[d['deviceId']] = d['deviceName']
            # 赤外線デバイス
            for d in body.get('infraredRemoteList', []):
                new_names[d['deviceId']] = d['deviceName']

            with _device_cache_lock:
                DEVICE_NAME_CACHE.update(new_names)
                cache_size = len(DEVICE_NAME_CACHE)
            logger.info(f"✅ {cache_size} 個のデバイス名をキャッシュしました。") # 修正: print -> logger
            return True
        else:
            logger.error(f"SwitchBot API Error: {res}")
            return False

    except Exception as e:
        logger.error(f"デバイスリスト取得失敗: {e}", exc_info=True)
        return False

def get_device_name_by_id(device_id: str) -> Optional[str]:
    """IDから名前を検索する関数。キャッシュが空ならここで一度だけ遅延ロードを試みる。"""
    global _last_fetch_attempt_at
    with _device_cache_lock:
        now = time.monotonic()
        retry_due = (
            _last_fetch_attempt_at is None
            or (now - _last_fetch_attempt_at) >= DEVICE_NAME_FETCH_RETRY_SEC
        )
        should_fetch = not DEVICE_NAME_CACHE and retry_due
        if should_fetch:
            _last_fetch_attempt_at = now
    if should_fetch:
        # APIリクエスト(ネットワークI/O)は_device_cache_lock保持中に行わない
        fetch_device_name_cache()
    with _device_cache_lock:
        return DEVICE_NAME_CACHE.get(device_id, None)

def get_device_status(device_id: str) -> Optional[Dict[str, Any]]:
    """
    指定されたデバイスの最新ステータスを取得する
    """
    url = f"{config.SWITCHBOT_API_HOST}/v1.1/devices/{device_id}/status"
    headers = create_switchbot_auth_headers()
    
    try:
        # request_switchbot_api は既存の関数を使用
        response_data = request_switchbot_api(url, headers)
        return response_data
    except Exception as e:
        logger.error(f"Failed to get device status [ID:{device_id}]: {e}")
        return None