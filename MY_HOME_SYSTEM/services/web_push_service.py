# MY_HOME_SYSTEM/services/web_push_service.py
"""ダッシュボードのアプリ通知(Web Push)。

端末の登録の保存と、登録した端末への送信を担う。画面側は `static/dashboard/push.js`
(登録)と `static/dashboard/sw.js`(受信して表示)、何を通知するかは
`monitors/dashboard_push_monitor.py` が決める。

署名鍵(VAPID)は初めて使うときに `config.DASHBOARD_VAPID_KEY_PATH` へ自動生成する。
鍵を作り直すと登録済みの端末には届かなくなる(端末側で通知をオンにし直せば直る)ため、
バックアップ対象にはしていない。
"""
import base64
import json
import os
from typing import Any
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid02
from pywebpush import WebPushException, webpush

import config
from core.database import get_db_cursor
from core.logger import get_logger
from core.utils import get_now_iso

logger = get_logger("web_push")

# 送り先として受け付ける配信サービスのホスト。登録内容はブラウザから届く値で、サーバーは
# その URL へ POST するため、任意の URL(LAN内の機器など)を登録できないようにする。
_PUSH_HOSTS = ("fcm.googleapis.com", "updates.push.services.mozilla.com")
_PUSH_HOST_SUFFIXES = (".push.apple.com", ".notify.windows.com")
# 家族の端末の台数に対して十分な上限。超えたら古い登録から捨てる。
MAX_SUBSCRIPTIONS = 20
# 端末が圏外のとき、配信サービスが保持する秒数。半日たった異常通知は届けない。
_TTL_SEC = 12 * 3600
_TIMEOUT_SEC = 10


def is_allowed_endpoint(endpoint: str) -> bool:
    try:
        parts = urlsplit(endpoint)
        port = parts.port
    except ValueError:
        return False
    host = parts.hostname or ""
    if parts.scheme != "https" or port not in (None, 443) or "@" in parts.netloc or "\\" in endpoint:
        return False
    return host in _PUSH_HOSTS or host.endswith(_PUSH_HOST_SUFFIXES)


def _load_vapid() -> Vapid02:
    path = config.DASHBOARD_VAPID_KEY_PATH
    if not os.path.exists(path):
        key = Vapid02()
        key.generate_keys()
        tmp = f"{path}.tmp.{os.getpid()}"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(key.private_pem())
        try:
            # 既にあれば上書きしない(サーバーと監視スクリプトが同時に作っても鍵は1つになる)。
            os.link(tmp, path)
            logger.info("通知の署名鍵を作成しました")
        except FileExistsError:
            pass
        finally:
            os.remove(tmp)
    return Vapid02.from_file(path)


def public_key() -> str:
    """ブラウザの `pushManager.subscribe` に渡す公開鍵(base64url)。"""
    key = _load_vapid().public_key
    assert key is not None, "鍵ファイルから読んだ署名鍵には公開鍵がある"
    raw = key.public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def save_subscription(endpoint: str, p256dh: str, auth: str) -> None:
    with get_db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT OR REPLACE INTO dashboard_push_subscriptions (endpoint, p256dh, auth, created_at) "
            "VALUES (?, ?, ?, ?)",
            (endpoint, p256dh, auth, get_now_iso()),
        )
        cur.execute(
            "DELETE FROM dashboard_push_subscriptions WHERE endpoint NOT IN "
            "(SELECT endpoint FROM dashboard_push_subscriptions ORDER BY created_at DESC, rowid DESC LIMIT ?)",
            (MAX_SUBSCRIPTIONS,),
        )


def delete_subscription(endpoint: str) -> None:
    with get_db_cursor(commit=True) as cur:
        cur.execute("DELETE FROM dashboard_push_subscriptions WHERE endpoint = ?", (endpoint,))


def list_subscriptions() -> list[dict[str, Any]]:
    with get_db_cursor() as cur:
        cur.execute("SELECT endpoint, p256dh, auth FROM dashboard_push_subscriptions")
        return [dict(row) for row in cur.fetchall()]


def _send_one(subscription: dict[str, Any], payload: str, vapid: Vapid02) -> bool:
    try:
        webpush(
            subscription_info={
                "endpoint": subscription["endpoint"],
                "keys": {"p256dh": subscription["p256dh"], "auth": subscription["auth"]},
            },
            data=payload,
            vapid_private_key=vapid,
            # webpush が aud・exp を書き足すので、毎回新しい辞書を渡す。
            vapid_claims={"sub": config.DASHBOARD_PUSH_CONTACT},
            ttl=_TTL_SEC,
            # 省電力中の Android にもすぐ届くようにする。
            headers={"Urgency": "high"},
            timeout=_TIMEOUT_SEC,
        )
        return True
    except WebPushException as e:
        status = getattr(e.response, "status_code", None)
        if status in (404, 410):
            delete_subscription(subscription["endpoint"])
            logger.info("無効になった通知の登録を削除しました")
        else:
            # 例外の文字列には endpoint が入りうるので出さない。
            logger.warning(f"通知を送れませんでした(HTTP {status})")
    except Exception as e:  # noqa: BLE001 (1台の失敗で残りの端末への送信を止めない)
        logger.warning(f"通知を送れませんでした: {type(e).__name__}")
    return False


def send_notification(title: str, body: str, url: str, *, endpoint: str | None = None) -> int:
    """登録した端末(`endpoint` を渡せばその1台)へ送り、送れた台数を返す。"""
    subscriptions = list_subscriptions()
    if endpoint is not None:
        subscriptions = [s for s in subscriptions if s["endpoint"] == endpoint]
    if not subscriptions:
        return 0
    vapid = _load_vapid()
    payload = json.dumps({"title": title, "body": body, "url": url}, ensure_ascii=False)
    return sum(_send_one(s, payload, vapid) for s in subscriptions)
