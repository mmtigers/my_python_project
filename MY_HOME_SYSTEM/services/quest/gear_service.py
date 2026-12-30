# MY_HOME_SYSTEM/services/quest/gear_service.py
"""子どもの遊び(歯車・ぬいぐるみ)の可否の判定と、とくべつガチャ・大人のおみやげガチャ。

智矢は「はぐるまで あそぶ」(family-quest/public/gear/)、涼花は「ぬいぐるみの おへや」
(family-quest/public/nui/)で、ルールは同じ。ガチャから出るものだけが人ごとに違う。
大人は「おみやげガチャ」(family-quest/public/omiyage/)だけで、遊ぶ時間の条件は無い。

遊んだ時間・コイン・コインのガチャで出たギアは端末の localStorage に人ごとに保存され、
サーバーは「いま遊べるか」と「1日に何秒遊べるか」だけを決める。DBに保存するのは
1日2回まで(すごろくの決まったステップと、夜の全部)引けるガチャの中身だけで、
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
from routine_data import get_flow_set
from services.quest.locks import JST, _get_user_balance_lock
from services.routine_service import routine_service, to_routine_now

# とくべつガチャの中身。public/gear/index.html の STYLES(r:4)の id と揃えること
# (tests/test_gear_service.py が一致を検証する)。
SPECIAL_GEAR_KINDS = (
    "pizza", "suika", "donut", "earth", "snow", "sunf",
    "train", "egg", "record", "mikan", "ball", "candy",
    "patrol", "fireeng", "shovel", "rocket", "moon", "saturn",
    "dino", "kabuto", "kuwagata", "kame", "tako", "lion",
    "sushi", "burger", "hotcake", "tokei", "compass", "pinwheel",
)
# 涼花のガチャの中身(ぬいぐるみと服)。public/nui/index.html の GACHA と揃えること(同上)。
PLUSH_KINDS = (
    "neko", "inu", "panda", "hiyoko", "zou",
    "crown", "ichigo", "hana", "hoshi", "muffler", "hane",
    "risu", "hitsuji", "penguin", "koala", "kitsune", "hamster", "buta", "lion", "unicorn",
    "mizuiro", "kimono", "pajama", "overall", "raincoat",
    "mugiwara", "beret", "pearl", "bowtie", "randoseru", "cape",
)
# 大人のおみやげガチャ。47都道府県×3種類で、id は「都道府県番号2けた+レア度」(例: "01n")。
# 名前・絵・説明は public/omiyage/index.html だけが持つ。
# 値は出やすさの重み(n=ノーマル、r=レア、s=スーパーレア)。
SOUVENIR_RARITY_WEIGHTS = {"n": 70, "r": 25, "s": 5}
SOUVENIR_KINDS = tuple(
    f"{prefecture:02d}{rarity}" for prefecture in range(1, 48) for rarity in SOUVENIR_RARITY_WEIGHTS
)
# ここに無い人は SPECIAL_GEAR_KINDS。
SPECIAL_KINDS_BY_USER = {"daughter": PLUSH_KINDS, "dad": SOUVENIR_KINDS, "mom": SOUVENIR_KINDS}
# 帰ってから寝るまでのすごろく(routine_data.py)。
PM_FLOW_KEY = "pm"
# 昼の1回を引けるようになるステップ。
SPECIAL_GEAR_STEP_KEY = "homework"
# 大人が引けるようになるステップ。その日に出ないもの(パパの休日の「お仕事」)は飛ばし、次を見る。
SOUVENIR_STEP_KEYS_BY_USER = {"dad": ("work", "living_reset"), "mom": ("cook_dinner",)}
# 夜のチェックリストのほかに、終わっていないと遊べないステップ(その人のすごろくにあるものだけ見る)。
PLAY_REQUIRED_STEP_KEYS = (SPECIAL_GEAR_STEP_KEY, "piano")
# その日に引き忘れても、この日数のあいだは引ける。
SPECIAL_GEAR_KEEP_DAYS = 7


def _count_earned_draws(
    user_id: str, statuses: dict[str, str], skipped_keys: list[str], has_night_draw: bool
) -> int:
    """その日に、ガチャを何回引けるところまで終えたか(0〜2)。

    昼の1回は決まったステップ(子どもは「宿題」)。その日に出ないなら無い。夜の1回は、夜の
    チェックリストが全部終わったとき。昼のやり残しは見ない(要件確認済み、2026-12-30)。
    夜の1回を始める前の日(`has_night_draw` が偽)は、宿題が出ない日だけ、遊べるところまで終えたら1回。
    """
    candidates = SOUVENIR_STEP_KEYS_BY_USER.get(user_id, (SPECIAL_GEAR_STEP_KEY,))
    day_key = next((key for key in candidates if key not in skipped_keys), None)
    day_draw = day_key is not None and statuses.get(day_key) == "done"
    steps = get_flow_set(user_id, None)[PM_FLOW_KEY]["steps"]
    required = [step["key"] for step in steps if step["checklist"]]
    if not has_night_draw:
        if day_key or user_id in SOUVENIR_STEP_KEYS_BY_USER:
            return int(day_draw)
        required += [step["key"] for step in steps if step["key"] in PLAY_REQUIRED_STEP_KEYS]
    return int(day_draw) + all(statuses.get(key) == "done" for key in required)


def _drawn_dates(cur, user_id: str) -> list[str]:
    """これまでに引いた分の、もとになった日(2回引いた日は2つ並ぶ)。"""
    rows = cur.execute(
        "SELECT earned_date FROM gear_special_draws WHERE user_id = ? "
        "UNION ALL SELECT earned_date FROM gear_second_draws WHERE user_id = ?",
        (user_id, user_id),
    ).fetchall()
    return [row["earned_date"] for row in rows]


def _undrawn_dates(cur, user_id: str, now: datetime.datetime) -> list[str]:
    """まだ引いていない分の日(古い順。2回分残っている日は2つ並ぶ)。

    回数の差で数えるので、引いた後にチェックを外して付け直しても増えない。
    """
    since = (now.date() - datetime.timedelta(days=SPECIAL_GEAR_KEEP_DAYS - 1)).isoformat()
    rows = cur.execute(
        "SELECT progress_date, steps_status, skipped_keys, has_night_draw FROM routine_progress "
        "WHERE user_id = ? AND flow_key = ? AND progress_date BETWEEN ? AND ? ORDER BY progress_date",
        (user_id, PM_FLOW_KEY, since, now.date().isoformat()),
    ).fetchall()
    drawn = _drawn_dates(cur, user_id)
    dates: list[str] = []
    for row in rows:
        earned = _count_earned_draws(
            user_id, json.loads(row["steps_status"]), json.loads(row["skipped_keys"]), bool(row["has_night_draw"])
        )
        dates += [row["progress_date"]] * (earned - drawn.count(row["progress_date"]))
    return dates


def _special_kinds_for(user_id: str) -> tuple[str, ...]:
    return SPECIAL_KINDS_BY_USER.get(user_id, SPECIAL_GEAR_KINDS)


def _choose_kind(remaining: list[str]) -> str:
    """残っている中から1つ選ぶ。おみやげは先にレア度を選ぶので、集め具合で出やすさが変わらない。"""
    if remaining[0] not in SOUVENIR_KINDS:
        return random.choice(remaining)  # nosec B311
    rarities = [r for r in SOUVENIR_RARITY_WEIGHTS if any(kind.endswith(r) for kind in remaining)]
    weights = [SOUVENIR_RARITY_WEIGHTS[r] for r in rarities]
    rarity = random.choices(rarities, weights)[0]  # nosec B311
    return random.choice([kind for kind in remaining if kind.endswith(rarity)])  # nosec B311


def _owned_special_kinds(cur, user_id: str) -> list[str]:
    rows = cur.execute(
        "SELECT kind, drawn_at FROM gear_special_draws WHERE user_id = ? "
        "UNION ALL SELECT kind, drawn_at FROM gear_second_draws WHERE user_id = ? ORDER BY drawn_at",
        (user_id, user_id),
    ).fetchall()
    return [row["kind"] for row in rows]


def _is_night_routine_cleared(user_id: str, now: datetime.datetime) -> bool:
    """宿題(智矢はピアノの練習も)と、夜のチェックリストが全部終わっているか。

    宿題とピアノは締切を過ぎてから終えてもよい。繰り越しで最初から済みの日も終わった扱いにする。
    """
    flow = routine_service.get_today_state(user_id, now)["flows"].get(PM_FLOW_KEY, {})
    required = [
        step
        for step in flow.get("steps", [])
        if step["is_checklist"] or step["key"] in PLAY_REQUIRED_STEP_KEYS
    ]
    return bool(required) and all(step["status"] == "done" for step in required)


def draw_special_gear(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:
    """ガチャを1回引く。はずれは無く、全部そろうまで同じものは出ない。"""
    drawn_at = now or datetime.datetime.now(JST)
    now = to_routine_now(drawn_at)
    with _get_user_balance_lock(user_id):
        with get_db_cursor(commit=True) as cur:
            owned = _owned_special_kinds(cur, user_id)
            remaining = [kind for kind in _special_kinds_for(user_id) if kind not in owned]
            dates = _undrawn_dates(cur, user_id, now)
            if not remaining or not dates:
                raise HTTPException(status_code=409, detail="いまは ガチャを ひけません")
            kind = _choose_kind(remaining)
            table = "gear_second_draws" if dates[0] in _drawn_dates(cur, user_id) else "gear_special_draws"
            cur.execute(
                f"INSERT INTO {table} (user_id, earned_date, kind, drawn_at) VALUES (?, ?, ?, ?)",  # nosec B608
                (user_id, dates[0], kind, drawn_at.isoformat()),
            )
    return {"kind": kind}


def get_gear_state(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:
    """いま遊べるかと、今日の持ち時間、とくべつガチャの状態を返す。

    遊べるのは、その日の宿題(智矢はピアノの練習も)と夜のすごろくが全部終わってから
    (要件確認済み、2026-12-30)。ガチャは別枠で、宿題が終わったときと、夜の
    チェックリストが全部終わったときに1回ずつ引ける。
    大人は遊ぶ時間が無く、集めたおみやげをいつでも見られるので、can_play は常に True。
    """
    # 持ち時間の区切りもすごろくの1日に合わせる。0時で区切ると、夜更かしした日に次の日の分まで遊べてしまう。
    now = to_routine_now(now or datetime.datetime.now(JST))
    with get_db_cursor() as cur:
        owned = _owned_special_kinds(cur, user_id)
        remaining = sum(kind not in owned for kind in _special_kinds_for(user_id))
        special_draws_left = min(remaining, len(_undrawn_dates(cur, user_id, now)))
    return {
        "date": now.strftime("%Y-%m-%d"),
        "can_play": user_id in SOUVENIR_STEP_KEYS_BY_USER or _is_night_routine_cleared(user_id, now),
        "daily_limit_seconds": (
            config.GEAR_DAILY_LIMIT_SECONDS_OFFDAY
            if is_offday(now)
            else config.GEAR_DAILY_LIMIT_SECONDS_WEEKDAY
        ),
        "special_draws_left": special_draws_left,
        "special_kinds": owned,
    }
