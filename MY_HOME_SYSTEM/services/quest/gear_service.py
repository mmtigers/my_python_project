# MY_HOME_SYSTEM/services/quest/gear_service.py
"""「はぐるまで あそぶ」(family-quest/public/gear/)を今遊べるかどうかの判定。

読み取り専用で、DBには何も書かない。遊んだ時間・コイン・持っているギアは端末の
localStorage に人ごとに保存され、サーバーは「遊べる時間帯か」と「1日に何秒遊べるか」
だけを決める。
"""
import datetime
from typing import Any

import config
from core.jp_holidays import is_offday
from services.quest.inventory_service import (
    _is_user_in_youtube_free_time,
    _is_within_youtube_nap_block,
)
from services.quest.locks import JST


def get_gear_state(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:
    """歯車で遊べるかと、今日の持ち時間を返す。

    遊べる時間帯はYouTube系ごほうび券と同じ判定をそのまま使う(要件確認済み、
    2026-12-30: 智矢は自由時間だけ、涼花は平日のお昼寝時間以外)。別に書き起こすと、
    「券は使えるのに歯車は遊べない」のような食い違いが生まれるため。
    """
    if now is None:
        now = datetime.datetime.now(JST)
    in_nap_block = _is_within_youtube_nap_block(now)
    return {
        "date": now.strftime("%Y-%m-%d"),
        "can_play": _is_user_in_youtube_free_time(user_id, now),
        "nap_block_ends_at": config.YOUTUBE_NAP_BLOCK_END.strftime("%H:%M") if in_nap_block else None,
        "daily_limit_seconds": (
            config.GEAR_DAILY_LIMIT_SECONDS_OFFDAY
            if is_offday(now)
            else config.GEAR_DAILY_LIMIT_SECONDS_WEEKDAY
        ),
    }
