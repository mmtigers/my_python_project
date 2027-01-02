# MY_HOME_SYSTEM/routers/escape_game_router.py
"""家族で遊ぶ脱出ゲームの画面と答え合わせAPI。

- `GET {DASHBOARD_BASE_PATH}/escape`: ギアロボの管理たんまつ(`static/escape/index.html`)。
- `GET /api/escape/status`: ゲーム中か(`{"enabled": bool}`)。ファミクエの
  「ギアロボの いろさがし」(`family-quest/public/nazo/index.html`)が最初に確かめる。
- `POST /api/escape/check`: ロックまたはさいごの合言葉の答え合わせ。

`config.ESCAPE_GAME_ENABLED` が false(既定)のあいだは、status 以外は404を返す。
状態は持たず、DB・ファイル・通知には触れない(`services/escape_game_service.py`)。
"""
import os

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import config
from services import escape_game_service

router = APIRouter()

_PAGE_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "escape", "index.html")

# さいごの合言葉を照合するときの lock の値。
FINAL_LOCK_ID = "final"


class EscapeCheckRequest(BaseModel):
    lock: str = Field(..., max_length=20)
    # 長すぎる入力は service 側で不正解にする(ここでは422にせず、画面に「ちがうみたい」を出す)。
    answer: str = Field(..., max_length=200)


def _require_enabled() -> None:
    if not config.ESCAPE_GAME_ENABLED:
        raise HTTPException(status_code=404, detail="脱出ゲームは今はお休み中です")


@router.get(f"{config.DASHBOARD_BASE_PATH}/escape", include_in_schema=False)
def escape_page() -> FileResponse:
    """ギアロボの管理たんまつ。ゲーム中でなければ404(ダッシュボードの案内画面になる)。"""
    _require_enabled()
    return FileResponse(_PAGE_PATH, media_type="text/html", headers={"Cache-Control": "no-cache"})


@router.get("/api/escape/status", tags=["escape"])
def escape_status() -> dict:
    """ゲーム中かどうか。ゲーム外でも404にせず false を返す(ファミクエ側で「おやすみ」を出すため)。"""
    return {"enabled": bool(config.ESCAPE_GAME_ENABLED), "locks": escape_game_service.lock_ids()}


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
