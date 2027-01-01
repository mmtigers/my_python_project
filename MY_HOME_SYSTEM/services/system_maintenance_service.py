# MY_HOME_SYSTEM/services/system_maintenance_service.py
"""システムページ(かんたん表示)の「サービス再起動」「最新に更新して再起動」操作。

#829: 以前はStreamlit版ダッシュボード(`views/dashboard/log_tab.py`)の中に直接
書かれていたが、Streamlit版廃止に伴いシステムページ(`routers/dashboard_router.py`)の
POSTエンドポイントから呼べるサービス関数として独立させた。ロジック自体
(sudo systemctl restart, timeout付き)は変更していない。

「最新に更新して再起動」(`trigger_deploy_async`): スマホのダッシュボードから実機の
`git fetch --prune origin` の後 `git merge --ff-only origin/master` を実行し、新しいコミットが入ったときだけ再起動する。
  現在のブランチの追跡先には依存しない。master 以外を向いている実機は、原因を示して失敗させる(自動 checkout はしない)。
- 取り込みに失敗した場合(手元の変更・fast-forwardできない履歴・ネットワーク断・
  認証失敗等)は**再起動せず**、失敗理由を結果として返す。
- 新しいコミットが無ければ再起動しない(再起動だけしたいときは既存の再起動ボタン)。
- `git merge` は post-merge フック(family-quest の再ビルドとクエストマスタ同期)を
  含むため数分かかりうる。バックアップと同じく、起動したことを即座に返して
  バックグラウンドスレッドで実行し、画面は `get_deploy_state` をポーリングする。
- 再起動でこのプロセス自身が入れ替わるため、結果は状態ファイルへ保存する。
  再起動後の新プロセスが「再起動を要求した時刻より後に起動した」ことを根拠に
  成功へ確定させる(`get_deploy_state`)。
- 実行できるのは origin の最新を fast-forward で取り込む操作だけで、ブランチ・
  コマンド・引数を呼び出し側から受け取らない。認可チェックは無い(`/api/system/*`
  共通の既知の妥協点。CLAUDE.md「アーキテクチャ」参照)ため、実行の都度
  Discordへ記録を残す。
- 毎晩0時の自動更新(`tools/nightly_update.py`)も同じ処理を `nightly=True` で使う。違いは、
  実機の動きに影響しない変更(`NO_RESTART_PREFIXES`)だけなら再起動しないことと、結果の通知を
  呼び出し側に任せること。失敗したときに元へ戻す判断も呼び出し側が行う。
"""
import os
import subprocess
import threading
import time
from typing import Any

import config
from core import state_file
from core.logger import setup_logging
from core.utils import get_now_jst

from services.notification_service import send_push

logger = setup_logging("system_maintenance")

# #651: systemctl 等の外部コマンドが応答しない場合にサーバーを固めないための上限(秒)。
# #886: `systemctl restart` は停止+起動のフルサイクルで実測40秒超かかるため、30秒だと
# 再起動が成功しているのに失敗表示になる。余裕を持って120秒にする。
RESTART_TIMEOUT_SEC: int = 120

# リポジトリルート(MY_HOME_SYSTEM の1つ上。health_watch.REPO_ROOT と同じ求め方)。
REPO_ROOT: str = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
# `git merge`(fast-forward) は post-merge フックの family-quest 再ビルド(npm ci + vite build)を
# 含むためラズパイでは数分かかる。home_system.service の TimeoutStartSec と同じ桁に揃える。
GIT_PULL_TIMEOUT_SEC: int = 900
GIT_QUICK_TIMEOUT_SEC: int = 30
# 実機が追うブランチ。upstream 設定には依存せず、これを明示的に取り込む
DEPLOY_BRANCH: str = "master"
# 失敗時に画面へ載せる git の出力(末尾)の最大文字数
GIT_OUTPUT_TAIL_CHARS: int = 300
# 夜間の自動更新で、これらのフォルダだけの変更なら再起動しない(実機の動きに影響しないため)
NO_RESTART_PREFIXES: tuple[str, ...] = (".github/", "docs/")
# 実行状態の保存先(再起動をまたいで結果を引き継ぐため)
DEPLOY_STATE_FILE: str = os.path.join(config.BASE_DIR, "dashboard_deploy_state.json")

# 「システム再起動」を要求した時刻の記録(起動履歴のきっかけ判定用。
# `system_info_service._determine_boot_reason` が起動時に読む)
RESTART_MARKER_FILE: str = os.path.join(config.BASE_DIR, "dashboard_restart_marker.json")

# このプロセスの起動時刻。再起動を要求した時刻より後なら「再起動後の新プロセス」と判定する。
_PROCESS_STARTED_AT: float = time.time()

# === デプロイ後の起動後チェック(Issue #1158) ===
# 以前は「新しいプロセスが起動した」ことだけでデプロイを成功と判定しており、カメラ監視の接続や
# Scheduler の起動は確かめていなかった(2026-11-24 22:51 の再起動後に玄関カメラの購読が約10分
# 失敗したが、結果は成功のままだった)。起動からこの秒数が経ったら、子プロセスの生存と、
# 有効な全カメラがこのプロセスの起動後に購読まで成功したかを見る。それまでは「確認中」。
POST_START_CHECK_DELAY_SEC: float = 60.0
# camera_monitor が書く「カメラごとの最後の接続成功時刻」(monitors/camera_monitor.CAMERA_STATUS_FILE と同じ)
CAMERA_STATUS_FILE: str = os.path.join(config.BASE_DIR, ".camera_monitor_status.json")
# 子プロセスの生存を返す関数(unified_server の lifespan が登録する。循環 import を避けるため)
_child_status_provider: Any = None


def register_child_status_provider(provider: Any) -> None:
    """`{子プロセス名: 生きているか}` を返す関数を登録する(unified_server が起動時に呼ぶ)。"""
    global _child_status_provider
    _child_status_provider = provider


def post_start_check(now: float | None = None) -> dict[str, Any]:
    """起動後チェックの結果 `{"state": "pending"|"ok"|"ng", "text": str}` を返す(Issue #1158)。

    ここでは判定だけを行う。自動で元に戻すのは夜間の自動更新だけで、`tools/nightly_update.py` が
    担う(手動の更新は結果を画面に出すだけ)。止まっている子プロセスがあるときだけ、その名前を
    `stopped_children` に入れる(カメラの未接続とは扱いが違うため、文言とは別に渡す)。
    """
    now = time.time() if now is None else now
    if now - _PROCESS_STARTED_AT < POST_START_CHECK_DELAY_SEC:
        return {"state": "pending", "text": "起動後チェック: 確認中です(起動から1分後に確認します)"}

    problems: list[str] = []
    stopped: list[str] = []
    try:
        children = _child_status_provider() if _child_status_provider else {}
    except Exception as e:  # noqa: BLE001
        children = {}
        problems.append(f"子プロセスの状態を取得できません({e})")
    labels = {"camera_monitor": "カメラ監視", "scheduler": "Scheduler"}
    for name, alive in sorted(children.items()):
        if not alive:
            stopped.append(name)
            problems.append(f"{labels.get(name, name)}が停止")

    if children.get("camera_monitor", True):
        data = state_file.read_json(CAMERA_STATUS_FILE, default=None)
        connected = data.get("connected_at", {}) if isinstance(data, dict) else {}
        if not isinstance(connected, dict):
            connected = {}
        for cam in getattr(config, "CAMERAS", []) or []:
            if not cam.get("enabled", True):
                continue
            at = connected.get(cam["name"])
            if not isinstance(at, (int, float)) or at < _PROCESS_STARTED_AT:
                problems.append(f"{cam['name']}が未接続")

    if problems:
        result: dict[str, Any] = {"state": "ng", "text": "起動後チェック: 一部NG(" + "・".join(problems) + ")"}
        if stopped:
            result["stopped_children"] = stopped
        return result
    return {"state": "ok", "text": "起動後チェック: OK"}


def get_post_start_status() -> dict[str, Any]:
    """起動後チェックの結果に、このプロセスの起動時刻(`started_at`)を付けて返す。

    夜間の自動更新が、再起動を要求した後に起動したプロセスの結果かどうかを見分けるために使う
    (停止しかけの古いプロセスが応答することがある)。
    """
    return {**post_start_check(), "started_at": _PROCESS_STARTED_AT}


_deploy_lock = threading.Lock()
_deploy_running: bool = False

# #1143: 起動直後の再起動を拒否する猶予(秒)。13分間に5回再起動され、そのたびに
# Scheduler の子タスク・見守りタイマー・カメラ購読が中断された(起動の16秒後に
# 再起動された例もある)。`force` を付ければ明示的に回避できる。
RESTART_MIN_UPTIME_SEC: int = 120

PHASE_RUNNING = "running"        # git 取り込み実行中
PHASE_RESTARTING = "restarting"  # 再起動を要求済み(このプロセスは間もなく入れ替わる)
PHASE_DONE = "done"              # 終了(success で成否)


def get_restart_block_reason(force: bool = False) -> str | None:
    """手動の再起動(`POST /api/system/restart`)を今は受け付けない理由。受け付けるなら `None`。

    #1143: 次の2つを拒否する。
    - 「最新に更新して再起動」の実行中(取り込み・ビルドの途中で再起動すると、
      そちらの結果が「中断」になり、post-merge フックのビルドも途中で止まる)。
      `force` でも回避できない(更新側が完了後に自分で再起動する)。
    - このプロセスの起動から `RESTART_MIN_UPTIME_SEC` 秒以内(連打・連続再起動の防止)。
      `force=True` で明示的に回避できる。

    更新自身が内部で呼ぶ `restart_home_system` には適用しない(ここはHTTP経由の手動操作だけ)。
    """
    with _deploy_lock:
        deploy_running = _deploy_running
    if deploy_running:
        return "「最新に更新して再起動」を実行中です。完了すると自動で再起動します。"
    uptime = time.time() - _PROCESS_STARTED_AT
    if not force and uptime < RESTART_MIN_UPTIME_SEC:
        wait = int(RESTART_MIN_UPTIME_SEC - uptime) + 1
        return (
            f"起動してから{int(uptime)}秒しか経っていません(再起動の連続を防ぐため"
            f"{RESTART_MIN_UPTIME_SEC}秒間は受け付けません)。あと約{wait}秒待つか、"
            "「待たずに再起動」を押してください。"
        )
    return None


def restart_home_system(wait: bool = True, kind: str = "") -> tuple[bool, str]:
    """`home_system` サービスを再起動する。戻り値は (成功したか, メッセージ)。

    `wait=False` は `systemctl restart --no-block`(再起動ジョブを登録した時点で戻る)。
    HTTP リクエストの処理中に呼ぶ `POST /api/system/restart` はこちらを使う。待つ版を
    リクエストの中で呼ぶと、systemd の SIGTERM を受けた uvicorn が「処理中のリクエスト
    (= 停止の完了を待っている systemctl)」の終了を待ち続けてデッドロックし、
    TimeoutStopSec(30秒)後に SIGKILL で落とされていた。lifespan の終了処理が走らず、
    カメラの購読解除(#1161)も子プロセスの停止もされない(2026-11-30 実機)。
    「最新に更新して再起動」はリクエストではなく別スレッドから呼び、戻ってきたら異常と
    判定する作りのため、既定の待つ版のまま使う。

    `kind` は起動履歴の「きっかけ」を見分けるための印(夜間の自動更新が元に戻すときの
    `"rollback"`。`system_info_service._determine_boot_reason` が読む)。
    """
    # 再起動でこのプロセスは入れ替わる。起動履歴に「ダッシュボードからの再起動」と残せるよう、
    # 要求した時刻を先に書いておく(書けなくても再起動自体は続行する)。
    marker: dict[str, Any] = {"requested_at": time.time()}
    if kind:
        marker["kind"] = kind
    state_file.write_json_atomic(RESTART_MARKER_FILE, marker)
    no_block = [] if wait else ["--no-block"]
    try:
        subprocess.run(
            ["sudo", "systemctl", *no_block, "restart", "home_system"],
            check=True,
            timeout=RESTART_TIMEOUT_SEC,
        )
        return True, "再起動コマンドを送信しました"
    except subprocess.TimeoutExpired:
        logger.error(f"サービス再起動が {RESTART_TIMEOUT_SEC} 秒以内に完了しませんでした")
        return False, (
            f"再起動コマンドが {RESTART_TIMEOUT_SEC} 秒以内に完了しませんでした。"
            "systemctl 側の状態を確認してください。"
        )
    except (subprocess.CalledProcessError, OSError) as e:
        logger.error(f"サービス再起動に失敗しました: {e}")
        return False, f"エラー: {e}"



def _read_deploy_state() -> dict[str, Any]:
    saved = state_file.read_json(DEPLOY_STATE_FILE, default=None)
    state: dict[str, Any] = {
        "run_id": 0, "phase": PHASE_DONE, "success": None, "message": "",
        "from": "", "to": "", "restart_requested_at": 0.0, "finished_at": None,
        # Issue #1158: 再起動を伴う更新を、どのプロセス(_PROCESS_STARTED_AT)が成功と確定させたか
        "confirmed_by": 0.0,
        # 夜間の自動更新(tools/nightly_update.py)による実行か
        "nightly": False,
    }
    if isinstance(saved, dict):
        state.update({k: saved[k] for k in state if k in saved})
    return state


def _write_deploy_state(state: dict[str, Any]) -> None:
    state_file.write_json_atomic(DEPLOY_STATE_FILE, state)


def _git(*args: str, timeout: int) -> subprocess.CompletedProcess:
    """リポジトリルートに対して git を実行する。認証の入力待ちでハングさせない。"""
    return subprocess.run(
        ["git", "-C", REPO_ROOT, *args],
        capture_output=True, text=True, check=False, timeout=timeout,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
    )


def _tail(text: str) -> str:
    text = (text or "").strip()
    return text[-GIT_OUTPUT_TAIL_CHARS:]


def _finish(run_id: int, success: bool, message: str, before: str = "", after: str = "") -> None:
    with _deploy_lock:
        _write_deploy_state({
            "run_id": run_id, "phase": PHASE_DONE, "success": success, "message": message,
            "from": before, "to": after, "restart_requested_at": 0.0,
            "finished_at": get_now_jst().isoformat(timespec="seconds"),
        })


def _fetch_and_fast_forward() -> str:
    """origin/DEPLOY_BRANCH を fetch --prune して fast-forward で取り込む。失敗理由(日本語の要約+git出力)を返す。成功なら空文字。

    現在のブランチの追跡先(upstream)には依存しない。実機が作業用ブランチを向いたまま
    リモートブランチが削除された場合(`git pull` の "no such ref was fetched")でも原因を示せる。
    ブランチの自動 checkout はしない(作業中のブランチ・手元の変更を壊さないため)。
    """
    fetch = _git("fetch", "--prune", "origin", timeout=GIT_PULL_TIMEOUT_SEC)
    if fetch.returncode != 0:
        return f"GitHubから最新を取得できませんでした(ネットワーク・認証を確認してください)。\n{_tail(fetch.stderr) or _tail(fetch.stdout)}"

    branch = _git("rev-parse", "--abbrev-ref", "HEAD", timeout=GIT_QUICK_TIMEOUT_SEC).stdout.strip()
    if branch != DEPLOY_BRANCH:
        label = "ブランチを指していません(detached HEAD)" if branch in ("", "HEAD") else f"'{branch}' ブランチを向いています"
        gone = ""
        if branch not in ("", "HEAD"):
            remote = _git("rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{branch}", timeout=GIT_QUICK_TIMEOUT_SEC)
            if remote.returncode != 0:
                gone = f"追跡先のリモートブランチ(origin/{branch})はGitHubから削除されています。"
        return (f"実機のリポジトリが {DEPLOY_BRANCH} ではなく{label}。{gone}"
                f"実機で `git checkout {DEPLOY_BRANCH}` してから、もう一度実行してください。")

    merge = _git("merge", "--ff-only", f"origin/{DEPLOY_BRANCH}", timeout=GIT_PULL_TIMEOUT_SEC)
    if merge.returncode != 0:
        return f"fast-forward で取り込めませんでした(手元の変更・履歴の食い違いを確認してください)。\n{_tail(merge.stderr) or _tail(merge.stdout)}"
    return ""


def _needs_restart(before: str, after: str) -> bool:
    """`before` から `after` までの変更が、再起動しないと反映されないものを含むか。

    変更の一覧を取れないときは再起動する側に倒す。`--no-renames` は、`docs/` へ移したファイルの
    移動元(消えた側)を見落とさないため。`-z` は、日本語のファイル名が引用符つきの表記に
    変わって先頭の一致が外れるのを防ぐため。
    """
    diff = _git("diff", "-z", "--name-only", "--no-renames", before, after, timeout=GIT_QUICK_TIMEOUT_SEC)
    paths = [p for p in diff.stdout.split("\0") if p] if diff.returncode == 0 else []
    return not paths or not all(p.startswith(NO_RESTART_PREFIXES) for p in paths)


def _run_deploy(run_id: int, nightly: bool = False) -> None:
    """`git fetch --prune` + `git merge --ff-only origin/master` → (新しいコミットがあれば)再起動。失敗時は再起動しない。

    `nightly=True`(毎晩0時の自動更新)は、実機の動きに影響しない変更だけなら再起動しない。
    """
    global _deploy_running
    before = after = ""
    try:
        head = _git("rev-parse", "--short", "HEAD", timeout=GIT_QUICK_TIMEOUT_SEC)
        if head.returncode != 0:
            _finish(run_id, False, f"現在のバージョンを取得できませんでした: {_tail(head.stderr)}")
            return
        before = head.stdout.strip()

        try:
            merge_error = _fetch_and_fast_forward()
        except subprocess.TimeoutExpired:
            logger.error(f"git の取り込みが {GIT_PULL_TIMEOUT_SEC} 秒以内に完了しませんでした(再起動はしません)")
            _finish(run_id, False, f"取り込みが {GIT_PULL_TIMEOUT_SEC} 秒以内に終わりませんでした。再起動はしていません。", before)
            return
        if merge_error:
            logger.error(f"最新の取り込みに失敗しました(再起動はしません): {merge_error}")
            _finish(run_id, False, f"取り込みに失敗しました。再起動はしていません。\n{merge_error}", before)
            return

        head = _git("rev-parse", "--short", "HEAD", timeout=GIT_QUICK_TIMEOUT_SEC)
        after = head.stdout.strip() if head.returncode == 0 else ""
        if not after or after == before:
            _finish(run_id, True, f"すでに最新です({before})。再起動はしていません。", before, before)
            return

        count = _git("rev-list", "--count", f"{before}..{after}", timeout=GIT_QUICK_TIMEOUT_SEC)
        n = count.stdout.strip() if count.returncode == 0 else "?"
        summary = f"{n}件のコミットを取り込みました({before} → {after})"
        if nightly and not _needs_restart(before, after):
            logger.info(f"夜間の自動更新: {summary}。再起動が不要な変更だけです")
            _finish(run_id, True, f"{summary}。実機の動きに影響しない変更だけなので、再起動はしていません。", before, after)
            return

        logger.info(f"{'夜間の自動更新' if nightly else 'ダッシュボードから更新'}: {summary}。再起動します")
        if not nightly:  # 夜間は、起動を確かめた後に tools/nightly_update.py が結果を1通で知らせる
            try:
                send_push(
                    [{"type": "text", "text": f"🔄 ダッシュボードから更新して再起動します\n{summary}"}],
                    target="discord", channel="report",
                )
            except Exception as e:  # noqa: BLE001 (記録の送信失敗で更新自体を止めない)
                logger.warning(f"更新の記録通知に失敗しました: {e}")

        with _deploy_lock:
            _write_deploy_state({
                "run_id": run_id, "phase": PHASE_RESTARTING, "success": None, "message": summary,
                "from": before, "to": after, "restart_requested_at": time.time(), "finished_at": None,
                "nightly": nightly,
            })
        # `systemctl restart` はこのプロセス自身を停止させてから戻るため、正常なら
        # この呼び出しは戻らない(プロセスごと入れ替わり、結果は get_deploy_state が
        # 状態ファイルから確定させる)。戻ってきた場合は異常なので、実行中のまま
        # 画面が待ち続けないよう、失敗として確定させる。
        ok, msg = restart_home_system()
        if ok:
            _finish(run_id, False, f"{summary}。再起動を要求しましたが、サービスが入れ替わりませんでした。実機の状態を確認してください。", before, after)
        else:
            _finish(run_id, False, f"{summary}が、再起動に失敗しました。{msg}", before, after)
    except Exception as e:  # noqa: BLE001 (スレッド内の例外を握りつぶさず、画面に失敗として返す)
        logger.error(f"更新の処理で予期しない例外: {e}")
        _finish(run_id, False, f"予期しないエラー: {e}", before, after)
    finally:
        with _deploy_lock:
            _deploy_running = False


def trigger_deploy_async(nightly: bool = False) -> bool:
    """「最新に更新して再起動」をバックグラウンドスレッドで起動する。

    `nightly` は毎晩0時の自動更新から呼ぶときだけ True にする(`_run_deploy` 参照)。
    実行中にもう一度呼ばれた場合は二重に起動せず `False` を返す(起動したら `True`)。
    """
    global _deploy_running
    with _deploy_lock:
        if _deploy_running:
            return False
        _deploy_running = True
        run_id = _read_deploy_state()["run_id"] + 1
        _write_deploy_state({
            "run_id": run_id, "phase": PHASE_RUNNING, "success": None, "message": "",
            "from": "", "to": "", "restart_requested_at": 0.0, "finished_at": None,
        })
    kwargs = {"nightly": True} if nightly else {}
    threading.Thread(target=_run_deploy, args=(run_id,), kwargs=kwargs, daemon=True).start()
    return True


def get_deploy_state() -> dict[str, Any]:
    """実行中か(`running`)・最後に起動した実行のID(`run_id`)・直近の結果(`last_result`)。

    再起動後の新プロセスでは、保存された状態が「再起動を要求済み」で、かつこのプロセスが
    その要求より後に起動していれば成功へ確定させる。プロセスが入れ替わったのに
    「実行中」のまま残っている状態(取り込み中にサービスが再起動された等)は中断扱いにする。
    """
    with _deploy_lock:
        state = _read_deploy_state()
        running_here = _deploy_running
        phase = state["phase"]
        if phase == PHASE_RESTARTING and _PROCESS_STARTED_AT > float(state["restart_requested_at"]):
            state.update(
                phase=PHASE_DONE, success=True,
                message=f"更新して再起動しました({state['from']} → {state['to']})",
                finished_at=get_now_jst().isoformat(timespec="seconds"),
                confirmed_by=_PROCESS_STARTED_AT,
            )
            _write_deploy_state(state)
        elif phase in (PHASE_RUNNING, PHASE_RESTARTING) and not running_here:
            state.update(
                phase=PHASE_DONE, success=False,
                message="更新の途中でサービスが再起動されたため、結果を確認できませんでした。",
                finished_at=get_now_jst().isoformat(timespec="seconds"),
            )
            _write_deploy_state(state)

    done = state["phase"] == PHASE_DONE
    last_result: dict[str, Any] | None = None
    if done and state["run_id"]:
        last_result = {
            "run_id": state["run_id"], "success": bool(state["success"]),
            "message": state["message"], "finished_at": state["finished_at"],
        }
        # Issue #1158: このプロセスが確定させた「更新して再起動」だけ、起動後チェックを付ける
        if state["success"] and float(state.get("confirmed_by") or 0.0) == _PROCESS_STARTED_AT:
            last_result["post_check"] = post_start_check()
    return {
        "running": not done,
        "run_id": state["run_id"],
        "last_result": last_result,
    }
