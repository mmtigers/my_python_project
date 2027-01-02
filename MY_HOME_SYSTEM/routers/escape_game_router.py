# MY_HOME_SYSTEM/routers/escape_game_router.py
"""家族で遊ぶ脱出ゲームの画面と答え合わせAPI。

- `GET {DASHBOARD_BASE_PATH}/escape`: ギアロボの管理たんまつ(`static/escape/index.html`)。
- `GET /api/escape/status`: ゲーム中か(`{"enabled": bool}`)。ファミクエの
  「ギアロボの いろさがし」(`family-quest/public/nazo/index.html`)が最初に確かめる。
- `POST /api/escape/check`: ロックまたはさいごの合言葉の答え合わせ。
- `GET {DASHBOARD_BASE_PATH}/escape/switch`: スマホで入れ切りするスイッチの画面
  (ダッシュボードの「管理者向け」から開く。ゲーム外でも開ける)。
- `GET`・`POST /api/escape/switch`: スイッチの状態と入れ切り(再起動は要らない)。

ゲームを開いていない間は、status・スイッチ以外は404を返す(開く条件は
`escape_game_service.is_enabled`)。DB・通知には触れない(`services/escape_game_service.py`)。
外からの到達はダッシュボードと同じくエッジの Cloudflare Access が守る(バイパスに入れない)。
"""
import os

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import config
from services import escape_game_service

router = APIRouter()

_STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "escape")
_PAGE_PATH = os.path.join(_STATIC_DIR, "index.html")
_SWITCH_PAGE_PATH = os.path.join(_STATIC_DIR, "switch.html")

# さいごの合言葉を照合するときの lock の値。
FINAL_LOCK_ID = "final"


class EscapeCheckRequest(BaseModel):
    lock: str = Field(..., max_length=20)
    # 長すぎる入力は service 側で不正解にする(ここでは422にせず、画面に「ちがうみたい」を出す)。
    answer: str = Field(..., max_length=200)


class EscapeSwitchRequest(BaseModel):
    on: bool


def _switch_body(state: escape_game_service.SwitchState) -> dict:
    return {
        "enabled": state.enabled,
        "by_env": state.by_env,
        "until": state.until,
        "hours": escape_game_service.SWITCH_HOURS,
    }


def _require_enabled() -> None:
    if not escape_game_service.is_enabled():
        raise HTTPException(status_code=404, detail="脱出ゲームは今はお休み中です")


@router.get(f"{config.DASHBOARD_BASE_PATH}/escape", include_in_schema=False)
def escape_page() -> FileResponse:
    """ギアロボの管理たんまつ。ゲーム中でなければ404(ダッシュボードの案内画面になる)。"""
    _require_enabled()
    return FileResponse(_PAGE_PATH, media_type="text/html", headers={"Cache-Control": "no-cache"})


@router.get("/api/escape/status", tags=["escape"])
def escape_status() -> dict:
    """ゲーム中かどうか。ゲーム外でも404にせず false を返す(ファミクエ側で「おやすみ」を出すため)。"""
    return {"enabled": escape_game_service.is_enabled(), "locks": escape_game_service.lock_ids()}


@router.get(f"{config.DASHBOARD_BASE_PATH}/escape/switch", include_in_schema=False)
def escape_switch_page() -> FileResponse:
    """スマホで脱出ゲームを入れ切りする画面。"""
    return FileResponse(_SWITCH_PAGE_PATH, media_type="text/html", headers={"Cache-Control": "no-cache"})


@router.get("/api/escape/switch", tags=["escape"])
def escape_switch_state() -> dict:
    return _switch_body(escape_game_service.get_switch_state())


@router.post("/api/escape/switch", tags=["escape"])
def escape_switch_set(body: EscapeSwitchRequest) -> dict:
    """スイッチを入れる(SWITCH_HOURS 時間で自動で閉じる)/切る。書けなければ500。"""
    saved, state = escape_game_service.set_switch(body.on)
    if not saved:
        raise HTTPException(status_code=500, detail="スイッチの状態を保存できませんでした")
    return _switch_body(state)


@router.post("/api/escape/check", tags=["escape"])
def escape_check(body: EscapeCheckRequest) -> dict:
    """答え合わせ。正解ならロックのかけら(番号と言葉)を返す。何も記録しない。"""
    _require_enabled()
    if body.lock == FINAL_LOCK_ID:
        return {"ok": escape_game_service.check_final(body.answer)}
    result = escape_game_service.check_lock(body.lock, body.answer)
    if result is None:
        raise HTTPException(status_code=404, detail="そのロックはありません")
    if not result.ok:
        return {"ok": False}
    return {"ok": True, "piece_no": result.piece_no, "piece": result.piece}
