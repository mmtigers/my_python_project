# MY_HOME_SYSTEM/monitors/dashboard_push_monitor.py
"""ダッシュボードの「確認が必要なこと」が新しく出たら、アプリ(Web Push)で知らせる。

判定はホーム上部のサマリーと同じ(`home_status_service.collect_home_alerts`)。赤のカード・
停止中のアプリ・家の状態に関わる定期チェックだけで、黄・灰は通知しない。

- 同じ項目は、出続けている間は1回だけ通知する。値の文言(「3時間」等)が変わっても同じ項目とみなす。
- 消えてから `RESOLVE_AFTER_SEC` 以上たった項目は、次に出たときにまた通知する
  (赤と緑を行き来するだけで何度も鳴らないようにする)。
- 通知を1台も登録していないときは何もしない。1台にも送れなければ、次の回に送り直す。
"""
import os
import sys
import time

# プロジェクトルートへのパス解決
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from core import state_file
from core.logger import setup_logging
from services import home_status_service, web_push_service

logger = setup_logging("dashboard_push")

RESOLVE_AFTER_SEC: int = 3600
_STATE_FILE: str = os.path.join(config.BASE_DIR, "dashboard_push_state.json")
_HEALTH_PREFIX = "定期チェック: "


def alert_items(alerts) -> dict[str, tuple[str, str | None]]:
    """サマリーの項目を {通知の重複を判定するキー: (本文, 行き先)} にする。"""
    items: dict[str, tuple[str, str | None]] = {}
    for alert in alerts:
        if alert.text.startswith(_HEALTH_PREFIX):
            # 定期チェックは1件にまとまっているので、異常の種類ごとに分ける。
            for label in alert.text[len(_HEALTH_PREFIX):].split("・"):
                items[f"health:{label}"] = (f"定期チェック: {label}", alert.href)
        else:
            title = alert.text.split(": ", 1)[0]
            items[f"{title}|{alert.href}"] = (alert.text, alert.href)
    return items


def run(now: float | None = None) -> int:
    """1回分の確認と通知。通知した項目の数を返す。"""
    if not config.DASHBOARD_ENABLED or not web_push_service.list_subscriptions():
        return 0
    now = time.time() if now is None else now
    dashboard_path = f"{config.DASHBOARD_BASE_PATH}/"
    cards, _ = home_status_service.collect_status_cards()
    _, alerts = home_status_service.collect_home_alerts(cards, dashboard_path=dashboard_path)
    items = alert_items(alerts)

    saved = state_file.read_json(_STATE_FILE, default={})
    notified = {
        key: seen for key, seen in (saved if isinstance(saved, dict) else {}).items()
        if key in items or now - seen < RESOLVE_AFTER_SEC
    }
    new_keys = [key for key in items if key not in notified]
    for key in items:
        if key in notified:
            notified[key] = now

    sent = 0
    if new_keys:
        href = items[new_keys[0]][1] if len(new_keys) == 1 else None
        if web_push_service.send_notification(
            "⚠️ おうちで確認が必要です",
            "\n".join(items[key][0] for key in new_keys),
            href or dashboard_path,
        ):
            sent = len(new_keys)
            notified.update({key: now for key in new_keys})
            logger.info(f"アプリに通知しました({sent}件)")

    state_file.write_json_atomic(_STATE_FILE, notified)
    return sent


if __name__ == "__main__":
    run()
