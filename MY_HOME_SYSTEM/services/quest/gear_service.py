# MY_HOME_SYSTEM/services/quest/gear_service.py
"""子どもの遊び(歯車・ぬいぐるみ)の可否の判定と、とくべつガチャ。

智矢は「はぐるまで あそぶ」(family-quest/public/gear/)、涼花は「ぬいぐるみの おへや」
(family-quest/public/nui/)で、ルールは同じ。ガチャから出るものだけが人ごとに違う。

遊んだ時間・コイン・コインのガチャで出たギアは端末の localStorage に人ごとに保存され、
サーバーは「いま遊べるか」と「1日に何秒遊べるか」だけを決める。DBに保存するのは
とくべつガチャ(すごろくの「宿題」が終わった日に1回)で引いたものだけで、
ゴールド・券・経験値には一切触らない。
"""
import datetime
import json
import random
from typing import Any

import config
from core.database import get_db_cursor
from core.jp_holidays import is_offday
from fastapi import HTTPException
from services.quest.locks import JST, _get_user_balance_lock
from services.routine_service import routine_service

# とくべつガチャの中身。public/gear/index.html の STYLES(r:4)の id と揃えること
# (tests/test_gear_service.py が一致を検証する)。
SPECIAL_GEAR_KINDS = (
    "pizza", "suika", "donut", "earth", "snow", "sunf",
    "train", "egg", "record", "mikan", "ball", "candy",
)
# 涼花のガチャの中身(ぬいぐるみと服)。public/nui/index.html の GACHA と揃えること(同上)。
PLUSH_KINDS = (
    "neko", "inu", "panda", "hiyoko", "zou",
    "crown", "ichigo", "hana", "hoshi", "muffler", "hane",
)
# ここに無い人は SPECIAL_GEAR_KINDS。
SPECIAL_KINDS_BY_USER = {"daughter": PLUSH_KINDS}
# 帰ってから寝るまでのすごろく(routine_data.py)。
PM_FLOW_KEY = "pm"
# とくべつガチャを引けるようになるステップ。
SPECIAL_GEAR_STEP_KEY = "homework"
# 夜のチェックリストのほかに、終わっていないと遊べないステップ(その人のすごろくにあるものだけ見る)。
PLAY_REQUIRED_STEP_KEYS = (SPECIAL_GEAR_STEP_KEY, "piano")
# 宿題をした日に引き忘れても、この日数のあいだは引ける。
SPECIAL_GEAR_KEEP_DAYS = 7


def _undrawn_homework_dates(cur, user_id: str, now: datetime.datetime) -> list[str]:
    """「宿題」が終わっていて、まだ引いていない日(古い順)。

    連休の繰り越しで最初から done になっていた日(skipped_keys)は、その日に宿題を
    していないので数えない。
    """
    since = (now.date() - datetime.timedelta(days=SPECIAL_GEAR_KEEP_DAYS - 1)).isoformat()
    rows = cur.execute(
        "SELECT progress_date, steps_status, skipped_keys FROM routine_progress "
        "WHERE user_id = ? AND flow_key = ? AND progress_date BETWEEN ? AND ? "
        "AND progress_date NOT IN (SELECT earned_date FROM gear_special_draws WHERE user_id = ?) "
        "ORDER BY progress_date",
        (user_id, PM_FLOW_KEY, since, now.date().isoformat(), user_id),
    ).fetchall()
    return [
        row["progress_date"]
        for row in rows
        if json.loads(row["steps_status"]).get(SPECIAL_GEAR_STEP_KEY) == "done"
        and SPECIAL_GEAR_STEP_KEY not in json.loads(row["skipped_keys"])
    ]


def _special_kinds_for(user_id: str) -> tuple[str, ...]:
    return SPECIAL_KINDS_BY_USER.get(user_id, SPECIAL_GEAR_KINDS)


def _owned_special_kinds(cur, user_id: str) -> list[str]:
    rows = cur.execute(
        "SELECT kind FROM gear_special_draws WHERE user_id = ? ORDER BY id", (user_id,)
    ).fetchall()
    return [row["kind"] for row in rows]


def _is_night_routine_cleared(user_id: str, now: datetime.datetime) -> bool:
    """宿題(智矢はピアノの練習も)と、夜のチェックリストが全部終わっているか。

    宿題とピアノは締切を過ぎてから終えてもよい。繰り越しで最初から済みの日も終わった扱いにする。

    最後の「就寝」は布団に入るときに押すものなので、終わっていなくてもよい。
    """
    flow = routine_service.get_today_state(user_id, now)["flows"].get(PM_FLOW_KEY, {})
    required = [
        step
        for step in flow.get("steps", [])
        if step["is_checklist"] or step["key"] in PLAY_REQUIRED_STEP_KEYS
    ]
    return bool(required) and all(step["status"] == "done" for step in required)


def draw_special_gear(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:
    """とくべつガチャを1回引く。はずれは無く、全部そろうまで同じものは出ない。"""
    if now is None:
        now = datetime.datetime.now(JST)
    with _get_user_balance_lock(user_id):
        with get_db_cursor(commit=True) as cur:
            owned = _owned_special_kinds(cur, user_id)
            remaining = [kind for kind in _special_kinds_for(user_id) if kind not in owned]
            dates = _undrawn_homework_dates(cur, user_id, now)
            if not remaining or not dates:
                raise HTTPException(status_code=409, detail="いまは とくべつガチャを ひけません")
            kind = random.choice(remaining)  # nosec B311
            cur.execute(
                "INSERT INTO gear_special_draws (user_id, earned_date, kind, drawn_at) VALUES (?, ?, ?, ?)",
                (user_id, dates[0], kind, now.isoformat()),
            )
    return {"kind": kind}


def get_gear_state(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:
    """いま遊べるかと、今日の持ち時間、とくべつガチャの状態を返す。

    遊べるのは、その日の宿題(智矢はピアノの練習も)と夜のすごろくが全部終わってから
    (要件確認済み、2026-12-30)。とくべつガチャは別枠で、宿題が終わればその場で引ける。
    """
    if now is None:
        now = datetime.datetime.now(JST)
    with get_db_cursor() as cur:
        owned = _owned_special_kinds(cur, user_id)
        remaining = sum(kind not in owned for kind in _special_kinds_for(user_id))
        special_draws_left = min(remaining, len(_undrawn_homework_dates(cur, user_id, now)))
    return {
        "date": now.strftime("%Y-%m-%d"),
        "can_play": _is_night_routine_cleared(user_id, now),
        "daily_limit_seconds": (
            config.GEAR_DAILY_LIMIT_SECONDS_OFFDAY
            if is_offday(now)
            else config.GEAR_DAILY_LIMIT_SECONDS_WEEKDAY
        ),
        "special_draws_left": special_draws_left,
        "special_kinds": owned,
    }
