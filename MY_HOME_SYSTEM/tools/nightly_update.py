#!/usr/bin/env python3
"""毎晩0時に master の最新を取り込み、起動に失敗したら元の版へ戻す(cron から `run_task.sh` 経由)。

取り込みと再起動はサーバーの `POST /api/system/deploy/nightly` に任せる(ダッシュボードの
「最新に更新して再起動」と同じ処理)。ここでは結果を見届け、通知し、失敗したときに元へ戻す。
サーバーが起動しなくなっても戻せるよう、判断はサーバーの外にあるこのスクリプトが行う。

決めごと(2027-01 にユーザーと確認済み):

- 元に戻すのは、サーバーが起動しない・DBの更新に失敗した・主要な画面のデータが返らない・
  カメラ監視か Scheduler が止まっているとき。**カメラの未接続だけなら戻さず通知する**
  (更新と関係なく起きうるため)。
- 更新でDBの構造が1つでも変わっていたら、**自動では戻さず**緊急の通知を出す。古いコードが新しい
  DBで正しく動く保証がなく、DBを控えに戻すと更新後の記録が消えるため。
- 戻した版は覚えておき、master に新しいコミットが入るまで自動更新を休む。
- 戻した後も動かなければ、そこで止めて緊急の通知を出す(さらに古い版へは戻らない)。
- 手動の更新には手を出さない。手動の更新が実行中ならその夜は見送る。

DBは読むだけで、書き換えない(並行制御は unified_server の単一プロセスが前提のため)。

終了コード: 正常・更新なし・見送りは0、失敗(元に戻せた場合も含む)は1。
"""
import os
import sqlite3
import subprocess
import sys
import time
from dataclasses import dataclass
from typing import Any, Optional

import requests

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import config
from core import state_file
from core.database import get_ro_connection
from core.logger import get_logger
from services import system_maintenance_service as maintenance
from services.notification_service import send_push

logger = get_logger("nightly_update")

SERVICE_NAME: str = "home_system.service"
# 失敗して元に戻した版(コミット)を覚えておくファイル
STATE_FILE: str = os.path.join(config.BASE_DIR, "nightly_update_state.json")

POLL_INTERVAL_SEC: float = 10.0
API_TIMEOUT_SEC: int = 15
SYSTEMCTL_TIMEOUT_SEC: int = 30
# サーバーに接続できないとき、更新の依頼をやり直す回数(間隔は POLL_INTERVAL_SEC)
TRIGGER_ATTEMPTS: int = 6
# 取り込み(git fetch + merge。画面の再ビルドを含む)を待つ上限。サーバー側の上限2回分に、短い git の
# 分の余裕を足す。サーバー側の最長より短いと、見切った後に再起動が走り、動作確認も元に戻す処理も
# 行われない(Issue #1358)
INGEST_TIMEOUT_SEC: float = maintenance.GIT_PULL_TIMEOUT_SEC * 2 + 300
# 再起動から動作を確かめ終えるまでの上限。home_system.service の TimeoutStartSec(900秒)に余裕を足す
VERIFY_TIMEOUT_SEC: float = 1020.0
# サーバーが応答し始めてから、問題(子プロセスの停止・カメラの未接続等)が直るのを待つ時間
SETTLE_SEC: float = 180.0
# 確認の間に systemd がこの回数以上サーバーを起動し直していたら、起動に失敗しているとみなす
CRASH_RESTARTS: int = 2
# 起動回数の上限(home_system.service の StartLimitIntervalSec=300)が解けるのを待つ時間
START_LIMIT_WAIT_SEC: float = 310.0


@dataclass
class Verdict:
    """動作確認の結果。`warning` は、動いてはいるが知らせたいこと(カメラの未接続等)。"""

    ok: bool
    reason: str = ""
    warning: str = ""


def _notify(text: str, channel: str) -> None:
    try:
        sent = send_push([{"type": "text", "text": text}], target="discord", channel=channel)
    except Exception as e:  # noqa: BLE001 (通知の失敗で、元に戻す処理を止めない)
        logger.warning("夜間の自動更新の通知で例外が起きました: %s", type(e).__name__)
        return
    if not sent:
        logger.warning("夜間の自動更新の通知を送れませんでした")


def _fail(text: str) -> int:
    """失敗を記録し、即時対応のチャンネルへ知らせて、終了コード1を返す。"""
    logger.warning(text)
    _notify(text, "error")
    return 1


def _head() -> str:
    """現在のコミット(完全なハッシュ)。取れなければ空文字。"""
    res = maintenance._git("rev-parse", "HEAD", timeout=maintenance.GIT_QUICK_TIMEOUT_SEC)
    return res.stdout.strip() if res.returncode == 0 else ""


def _get(path: str, timeout: int = API_TIMEOUT_SEC) -> Optional[requests.Response]:
    """サーバーへ GET する。届かなければ None。"""
    try:
        return requests.get(f"{config.HEALTH_WATCH_PROBE_BASE_URL.rstrip('/')}{path}", timeout=timeout)
    except requests.RequestException:
        return None


def _json(res: Optional[requests.Response]) -> dict[str, Any]:
    if res is None or res.status_code != 200:
        return {}
    try:
        body = res.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def db_fingerprint() -> Optional[tuple[Any, ...]]:
    """DBの構造と適用済みマイグレーションの一覧。読めなければ None。

    適用済みの一覧だけでなく構造も比べるのは、途中で失敗したマイグレーションが、記録を残さず
    列や表だけを変えていることがあるため。
    """
    try:
        with get_ro_connection() as conn:
            schema = tuple(
                tuple(row) for row in conn.execute(
                    "SELECT type, name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type, name"
                )
            )
            versions = tuple(row[0] for row in conn.execute("SELECT version FROM schema_migrations ORDER BY version"))
    except sqlite3.Error as e:
        logger.warning("DBの状態を読めませんでした: %s", e)
        return None
    return schema, versions


def _should_skip_known_bad() -> bool:
    """前回元に戻した版から master が進んでいなければ True(更新しない)。"""
    saved = state_file.read_json(STATE_FILE, default=None)
    bad = saved.get("bad_commit") if isinstance(saved, dict) else None
    if not bad:
        return False
    ref = f"origin/{maintenance.DEPLOY_BRANCH}"
    fetched = maintenance._git("fetch", "--quiet", "--prune", "origin", timeout=maintenance.GIT_PULL_TIMEOUT_SEC)
    if fetched.returncode != 0:
        raise RuntimeError("GitHubから最新を取得できませんでした")
    remote = maintenance._git("rev-parse", ref, timeout=maintenance.GIT_QUICK_TIMEOUT_SEC)
    return remote.returncode == 0 and remote.stdout.strip() == bad


def _trigger() -> tuple[str, int]:
    """サーバーに更新を依頼する。戻り値は (started/running、失敗なら空文字, 実行ID)。"""
    url = f"{config.HEALTH_WATCH_PROBE_BASE_URL.rstrip('/')}/api/system/deploy/nightly"
    for attempt in range(TRIGGER_ATTEMPTS):
        if attempt:
            time.sleep(POLL_INTERVAL_SEC)
        try:
            res = requests.post(url, timeout=API_TIMEOUT_SEC)
        except requests.exceptions.ConnectionError:
            continue
        except requests.RequestException as e:
            logger.warning("更新の依頼に失敗しました: %s", type(e).__name__)
            return "", 0
        body = _json(res)
        if body.get("status") not in ("started", "running"):
            logger.warning("更新の依頼が受け付けられませんでした: HTTP %s", res.status_code)
            return "", 0
        return str(body["status"]), int(body.get("run_id") or 0)
    logger.warning("サーバーに接続できません")
    return "", 0


def _deploy_state() -> dict[str, Any]:
    """更新の状態。サーバーが止まっていても読めるよう、状態ファイルを直接読む。

    先に状態のAPIを呼ぶのは、再起動後の新しいプロセスに結果を確定させるため(応答は使わない)。
    """
    _get("/api/system/deploy/status")
    return maintenance._read_deploy_state()


def wait_for_ingest(run_id: int) -> dict[str, Any]:
    """取り込みが終わる(再起動に進む・完了する)まで待ち、そのときの状態を返す。"""
    deadline = time.monotonic() + INGEST_TIMEOUT_SEC
    while True:
        state = _deploy_state()
        if state["run_id"] != run_id or state["phase"] != maintenance.PHASE_RUNNING:
            return state
        if time.monotonic() >= deadline:
            return {**state, "phase": maintenance.PHASE_DONE, "success": False,
                    "message": "取り込みが時間内に終わりませんでした。", "timed_out": True}
        time.sleep(POLL_INTERVAL_SEC)


def _service_status() -> tuple[str, int]:
    """(systemd から見た状態, 自動で起動し直した回数)。取れなければ ("", 0)。"""
    try:
        res = subprocess.run(
            ["systemctl", "show", SERVICE_NAME, "--property=ActiveState,NRestarts"],
            capture_output=True, text=True, check=False, timeout=SYSTEMCTL_TIMEOUT_SEC,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "", 0
    props = dict(line.split("=", 1) for line in res.stdout.splitlines() if "=" in line)
    restarts = props.get("NRestarts", "")
    return props.get("ActiveState", ""), int(restarts) if restarts.isdigit() else 0


def _probe(since: float) -> tuple[str, str]:
    """今の状態を1回だけ調べる。戻り値は (種類, 説明)。

    種類: "wait"(まだ判断できない)/"broken"(待っても直らない)/"problem"(直るかもしれない問題)
    /"warning"(戻さなくてよい問題)/"ok"
    """
    health = _get("/health", timeout=config.HEALTH_WATCH_PROBE_TIMEOUT_SEC)
    if health is None:
        return "wait", "サーバーが応答しません"
    check = _json(_get("/api/system/post-start-check"))
    if not check:
        return "problem", "起動後チェックの結果を取得できません"
    if float(check.get("started_at") or 0.0) <= since:
        return "wait", "サーバーが新しいプロセスに入れ替わりません"
    if health.status_code == 503:
        return "broken", "DBの更新に失敗しています"
    if health.status_code != 200:
        return "problem", f"サーバーの状態確認がエラーを返します(HTTP {health.status_code})"
    data = _get("/api/quest/data", timeout=config.HEALTH_WATCH_PROBE_DB_TIMEOUT_SEC)
    if data is None or data.status_code != 200:
        return "problem", "ファミクエのデータが返りません" + (f"(HTTP {data.status_code})" if data is not None else "")
    if check.get("state") == "pending":
        return "wait", "起動後チェックが終わりません"
    if check.get("stopped_children"):
        return "problem", str(check.get("text"))
    if check.get("state") != "ok":
        return "warning", str(check.get("text"))
    return "ok", ""


def verify_server(since: float, updating: bool = False) -> Verdict:
    """`since` より後に起動したサーバーが正しく動いているかを、動くか見切りをつけるまで確かめる。

    `updating=True`(更新直後の確認)では、サーバーが「再起動に失敗した」と記録したらすぐ失敗にする。
    """
    deadline = time.monotonic() + VERIFY_TIMEOUT_SEC
    settle_deadline: Optional[float] = None
    base_restarts: Optional[int] = None
    while True:
        time.sleep(POLL_INTERVAL_SEC)
        active, restarts = _service_status()
        # 回数は手動の再起動で0に戻ることがあるため、確認中の最小値からの増え方で見る
        base_restarts = restarts if base_restarts is None else min(base_restarts, restarts)
        if active == "failed":
            return Verdict(False, "サーバーが起動に失敗しました")
        if restarts - base_restarts >= CRASH_RESTARTS:
            return Verdict(False, "サーバーが起動と異常終了を繰り返しています")
        if updating:
            state = maintenance._read_deploy_state()
            if state["phase"] == maintenance.PHASE_DONE and not state["success"]:
                return Verdict(False, str(state["message"]))

        kind, detail = _probe(since)
        now = time.monotonic()
        if kind == "ok":
            return Verdict(True)
        if kind == "broken":
            return Verdict(False, detail)
        if kind in ("problem", "warning"):
            settle_deadline = now + SETTLE_SEC if settle_deadline is None else settle_deadline
            if now >= settle_deadline:
                return Verdict(True, warning=detail) if kind == "warning" else Verdict(False, detail)
        if now >= deadline:
            return Verdict(False, detail)


def _record_rollback(run_id: int, before: str, after: str, reason: str) -> None:
    """ダッシュボードの更新結果を「失敗して元に戻した」にする。

    書かないと、元に戻した後に起動したサーバーが「更新に成功した」と確定させてしまう。
    """
    maintenance._write_deploy_state({
        **maintenance._read_deploy_state(),
        "run_id": run_id, "phase": maintenance.PHASE_DONE, "success": False,
        "message": f"夜間の自動更新に失敗したため、元の版({before[:7]})に戻しました。理由: {reason}",
        "from": before[:7], "to": after[:7], "restart_requested_at": 0.0, "confirmed_by": 0.0,
        "finished_at": maintenance.get_now_jst().isoformat(timespec="seconds"),
    })


def _restart_for_rollback() -> tuple[bool, str]:
    """元に戻した版でサーバーを起動し直す。"""
    active, _ = _service_status()
    try:
        # 起動に失敗し続けた後は、記録を消さないと systemd が再起動を断ることがある
        reset_ok = subprocess.run(
            ["sudo", "-n", "systemctl", "reset-failed", "home_system"],
            capture_output=True, check=False, timeout=SYSTEMCTL_TIMEOUT_SEC,
        ).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        reset_ok = False
    if active == "failed" and not reset_ok:
        logger.warning("起動失敗の記録を消せないため、起動回数の制限が解けるまで待ちます")
        time.sleep(START_LIMIT_WAIT_SEC)
    return maintenance.restart_home_system(wait=False, kind="rollback")


def roll_back(run_id: int, before: str, db_before: tuple[Any, ...], reason: str) -> int:
    """元の版(`before`)へ戻して起動し直し、結果を通知する。終了コードを返す(常に1)。"""
    head = f"🚨 夜間の自動更新に失敗しました\n理由: {reason}\n"
    after = _head()
    manual = "実機で状態を確認してください(手順: docs/runbooks/nightly_update.md)。"

    state = maintenance._read_deploy_state()
    if state["run_id"] != run_id:
        return _fail(f"{head}別の更新が始まっていたため、元には戻していません。{manual}")

    db_after = db_fingerprint()
    if db_after != db_before:
        why = "DBの状態を読めない" if db_after is None else "DBの構造がこの更新で変わっている"
        return _fail(f"{head}{why}ため、自動では元に戻していません。サーバーが止まったままの可能性があります。{manual}")

    branch = maintenance._git("rev-parse", "--abbrev-ref", "HEAD", timeout=maintenance.GIT_QUICK_TIMEOUT_SEC)
    ancestor = maintenance._git("merge-base", "--is-ancestor", before, "HEAD", timeout=maintenance.GIT_QUICK_TIMEOUT_SEC)
    if not after or branch.stdout.strip() != maintenance.DEPLOY_BRANCH or ancestor.returncode != 0:
        return _fail(f"{head}リポジトリの状態が想定と違うため、元に戻していません。{manual}")

    # 戻す途中で電源が落ちても同じ版を取り込み直さないよう、先に覚えておく
    if not state_file.write_json_atomic(STATE_FILE, {"bad_commit": after, "reason": reason}):
        logger.warning("戻した版を記録できませんでした(次の夜に同じ版を取り込み直す可能性があります)")

    # --keep は、手元の変更とぶつかるときは何も変えずに失敗する(手元の変更を消さない)
    reset = maintenance._git("reset", "--keep", before, timeout=maintenance.GIT_PULL_TIMEOUT_SEC)
    if reset.returncode != 0:
        return _fail(f"{head}元の版に戻せませんでした: {maintenance._tail(reset.stderr)}\n{manual}")
    _record_rollback(run_id, before, after, reason)

    # 画面・ライブラリ・クエスト定義は、起動前の処理(start_all.sh --prepare)が古い版に揃える
    since = time.time()
    ok, message = _restart_for_rollback()
    if not ok:
        return _fail(f"{head}元の版({before[:7]})に戻しましたが、再起動できませんでした。{message}\n{manual}")
    verdict = verify_server(since)
    if not verdict.ok:
        return _fail(f"{head}元の版({before[:7]})に戻しましたが、まだ正常に動いていません: {verdict.reason}\n{manual}")
    if db_fingerprint() != db_before:
        return _fail(f"{head}元の版({before[:7]})に戻しましたが、DBの構造が更新前と違います。{manual}")
    text = (
        f"⏪ 夜間の自動更新に失敗したため、元の版に戻しました({after[:7]} → {before[:7]})\n理由: {reason}\n"
        "今は元の版で動いています。master に新しいコミットが入るまで、自動更新は休みます。"
    )
    return _fail(text + (f"\n⚠️ {verdict.warning}" if verdict.warning else ""))


def run() -> int:
    if _should_skip_known_bad():
        logger.info("前回元に戻した版から master が進んでいないため、更新しません")
        return 0

    before = _head()
    db_before = db_fingerprint()
    if not before or db_before is None:
        return _fail("⚠️ 夜間の自動更新を中止しました。更新前の状態(コミット・DB)を確認できません。")

    status, run_id = _trigger()
    if not status:
        return _fail("⚠️ 夜間の自動更新を始められませんでした。サーバーが応答しているか確認してください。")
    if status == "running":
        logger.info("手動の更新が実行中のため、今夜の自動更新は見送ります")
        return 0

    state = wait_for_ingest(run_id)
    if state["run_id"] != run_id:
        return _fail("⚠️ 夜間の自動更新の途中で別の更新が始まったため、結果を確認できませんでした。")

    if state["phase"] == maintenance.PHASE_DONE and not state["success"]:
        if _head() == before:
            if state.get("timed_out"):  # サーバー側がまだ動いているかもしれず、版は言い切れない
                return _fail(
                    "⚠️ 夜間の自動更新の結果を確認できませんでした。取り込みが時間内に終わっていません。\n"
                    "ダッシュボードの「システム」で、今の版と更新の結果を確認してください。"
                )
            return _fail(f"⚠️ 夜間の自動更新で取り込めませんでした(今の版のまま動いています)\n{state['message']}")
        return roll_back(run_id, before, db_before, str(state["message"]))

    after = _head()
    if after == before:
        logger.info("すでに最新です(%s)", before[:7])
        return 0

    # 再起動した更新には、要求した時刻が残る(再起動が不要だった更新は0)
    requested_at = float(state["restart_requested_at"] or 0.0)
    if not requested_at:
        logger.info(state["message"])
        _notify(f"🌙 夜間の自動更新\n{state['message']}", "report")
        return 0

    verdict = verify_server(requested_at, updating=True)
    if not verdict.ok:
        return roll_back(run_id, before, db_before, verdict.reason)
    _deploy_state()  # 新しいプロセスに「更新に成功した」と確定させる
    text = f"🌙 夜間の自動更新が終わりました({before[:7]} → {after[:7]})"
    logger.info(text)
    if verdict.warning:
        _notify(f"{text}\n⚠️ サーバーは動いていますが、確認が必要です\n{verdict.warning}", "error")
    else:
        _notify(f"{text}\n再起動後の確認: OK", "report")
    return 0


def main() -> int:
    try:
        return run()
    except Exception as e:  # noqa: BLE001 (無人実行のため、どんな失敗も必ず知らせる)
        logger.exception("夜間の自動更新で予期しない例外が起きました")
        return _fail(f"🚨 夜間の自動更新が途中で止まりました: {type(e).__name__}: {e}\n実機で状態を確認してください。")


if __name__ == "__main__":
    sys.exit(main())
