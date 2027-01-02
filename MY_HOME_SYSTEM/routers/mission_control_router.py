# MY_HOME_SYSTEM/routers/mission_control_router.py
"""家族ミッションコントロール(おでかけ前の Go/No-Go)の画面と材料のAPI。

- `GET {DASHBOARD_BASE_PATH}/mission`: 管制の画面(`static/mission/index.html`)。くらしページから入る。
- `GET /api/mission/setup`: 係の並びと最初のチェック項目・家族の名前・天気の目安の基準。
- `GET /api/mission/places?q=`: 行き先の地名検索(候補の緯度・経度)。
- `GET /api/mission/weather?date=&lat=&lon=&name=`: 出発日の「おうち」と「いきさき」の天気の目安。

どれも読むだけで、DB・ファイル・通知には触れない(`services/mission_control_service.py`)。
チェックや判定の記録は、使う端末のブラウザ(localStorage)だけに残る。
"""
import os
from datetime import date

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

import config
from services import mission_control_service

router = APIRouter()

_PAGE_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "mission", "index.html")


@router.get(f"{config.DASHBOARD_BASE_PATH}/mission", include_in_schema=False)
def mission_page() -> FileResponse:
    """管制の画面。中身はブラウザ側で動き、材料は下のAPIから取る。"""
    return FileResponse(_PAGE_PATH, media_type="text/html", headers={"Cache-Control": "no-cache"})


@router.get("/api/mission/setup", tags=["mission"])
def mission_setup() -> dict:
    """係の並び・最初のチェック項目・家族の名前・天気の目安の基準。"""
    return {
        "consoles": mission_control_service.consoles_payload(),
        "members": mission_control_service.members(),
        "home_name": config.WEATHER_LOCATION_NAME,
        "weather_rules": mission_control_service.weather_rules(),
        "dashboard_path": config.DASHBOARD_BASE_PATH,
    }


@router.get("/api/mission/places", tags=["mission"])
def mission_places(q: str = Query("", max_length=mission_control_service.MAX_PLACE_QUERY_LEN)) -> dict:
    """行き先の候補。取得に失敗したら502(画面に「探せませんでした」を出す)。"""
    places = mission_control_service.search_places(q)
    if places is None:
        raise HTTPException(status_code=502, detail="地名を探せませんでした。少しあとでもう一度試してください")
    return {"places": places}


@router.get("/api/mission/weather", tags=["mission"])
def mission_weather(
    day: date = Query(..., alias="date"),
    lat: float | None = Query(None, ge=-90, le=90),
    lon: float | None = Query(None, ge=-180, le=180),
    name: str = Query("", max_length=mission_control_service.MAX_PLACE_QUERY_LEN),
) -> dict:
    """出発日の天気の目安。行き先(lat・lon)が無ければ「おうち」だけ。"""
    dest = {"name": name, "lat": lat, "lon": lon} if lat is not None and lon is not None else None
    return mission_control_service.get_weather(day, dest)
