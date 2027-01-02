# MY_HOME_SYSTEM/services/quest/gear_service.py
"""子どもの遊び(歯車・ぬいぐるみ)の可否の判定と、とくべつガチャ・大人のおみやげガチャ。

智矢は「はぐるまで あそぶ」(family-quest/public/gear/)、涼花は「ぬいぐるみの おへや」
(family-quest/public/nui/)で、ルールは同じ。ガチャから出るものだけが人ごとに違う。
大人は「おみやげガチャ」(family-quest/public/omiyage/)だけで、遊ぶ時間の条件は無い。

遊んだ時間・コイン・コインのガチャで出たギアは端末の localStorage に人ごとに保存され、
サーバーは「いま遊べるか」と「1日に何秒遊べるか」だけを決める。DBに保存するのは
引いたガチャの中身と、ガチャに使ったメダルの記録だけ。減らすのは「ちいさなメダル」
(quest_users.medal_count)だけで、ゴールド・券・経験値には一切触らない。
"""
import datetime
import json
import math
import random
from collections import Counter
from typing import Any

import config
from core.database import get_db_cursor
from core.jp_holidays import is_offday
from core.logger import setup_logging
from fastapi import HTTPException
from routine_data import get_flow_set
from services.quest.locks import JST, _get_user_balance_lock
from services.routine_service import routine_service, to_routine_now

logger = setup_logging("quest_service")

# とくべつガチャの中身。public/gear/index.html の STYLES(r:4)の id と揃えること
# (tests/test_gear_service.py が一致を検証する)。
SPECIAL_GEAR_KINDS = (
    "pizza", "suika", "donut", "earth", "snow", "sunf",
    "train", "egg", "record", "mikan", "ball", "candy",
    "patrol", "fireeng", "shovel", "rocket", "moon", "saturn",
    "dino", "kabuto", "kuwagata", "kame", "tako", "lion",
    "sushi", "burger", "hotcake", "tokei", "compass", "pinwheel",
    "ambulance", "bus", "dump", "plane", "heli", "loco",
    "ship", "bicycle", "shark", "whale", "crab", "penguin",
    "panda", "tiger", "frog", "ladybug", "dragonfly", "owl",
    "ramen", "curry", "icecream", "cake", "onigiri", "apple",
    "ferris", "fan", "koma", "tire", "roulette", "darts",
)
# 涼花のガチャの中身(ぬいぐるみと服)。public/nui/index.html の GACHA と揃えること(同上)。
PLUSH_KINDS = (
    "neko", "inu", "panda", "hiyoko", "zou",
    "crown", "ichigo", "hana", "hoshi", "muffler", "hane",
    "risu", "hitsuji", "penguin", "koala", "kitsune", "hamster", "buta", "lion", "unicorn",
    "mizuiro", "kimono", "pajama", "overall", "raincoat",
    "mugiwara", "beret", "pearl", "bowtie", "randoseru", "cape",
    "shirokuma", "tora", "kaeru", "saru", "ushi", "uma", "kirin",
    "kaba", "koarikui", "azarashi", "harinezumi", "dragon", "niji", "shiro",
    "sailor", "apron", "santa", "check", "sweater", "tiara", "nekomimi",
    "santahat", "cook", "katyusha", "witch", "lei", "suzu", "scarf",
    "chou", "rucksack",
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
# 起きてから出発までと、帰ってから寝るまでのすごろく(routine_data.py)。
AM_FLOW_KEY = "am"
PM_FLOW_KEY = "pm"
# 昼の1回を引けるようになるステップ。
SPECIAL_GEAR_STEP_KEY = "homework"
# 大人が引けるようになるステップ。その日に出ないもの(パパの休日の「お仕事」)は飛ばし、次を見る。
SOUVENIR_STEP_KEYS_BY_USER = {"dad": ("work", "living_reset"), "mom": ("cook_dinner",)}
# 夜のチェックリストのほかに、終わっていないと遊べないステップ(その人のすごろくにあるものだけ見る)。
PLAY_REQUIRED_STEP_KEYS = (SPECIAL_GEAR_STEP_KEY, "piano")
# その日に引き忘れても、この日数のあいだは引ける。
SPECIAL_GEAR_KEEP_DAYS = 7
# 引いた記録。同じ日(もとになった日)の1回目・2回目・3回目の順。
DRAW_TABLES = ("gear_special_draws", "gear_second_draws", "gear_third_draws")
# ちいさなメダル1枚でガチャ1回。1人が1日に使える枚数(要件確認済み、2027-01-02)。
MEDAL_DRAWS_PER_DAY = 3
_ALL_DRAWS_SQL = " UNION ALL ".join(
    f"SELECT earned_date, kind, drawn_at FROM {table} WHERE user_id = :user_id" for table in DRAW_TABLES  # nosec B608
)


def _is_checklist_done(user_id: str, flow_key: str, statuses: dict[str, str]) -> bool:
    """朝または夜の、順番の無い項目が全部終わったか。その日に出ない項目は、最初から済みになっている。"""
    steps = get_flow_set(user_id, None)[flow_key]["steps"]
    return all(statuses.get(step["key"]) == "done" for step in steps if step["checklist"])


def _count_earned_draws(
    user_id: str, statuses: dict[str, str], skipped_keys: list[str], has_night_draw: bool
) -> int:
    """その日の昼と夜に、ガチャを何回引けるところまで終えたか(0〜2)。

    昼の1回は決まったステップ(子どもは「宿題」)。その日に出ないなら無い。夜の1回は、夜の
    チェックリストが全部終わったとき。昼のやり残しは見ない(要件確認済み、2026-12-30)。
    夜の1回を始める前の日(`has_night_draw` が偽)は、宿題が出ない日だけ、遊べるところまで終えたら1回。
    """
    candidates = SOUVENIR_STEP_KEYS_BY_USER.get(user_id, (SPECIAL_GEAR_STEP_KEY,))
    day_key = next((key for key in candidates if key not in skipped_keys), None)
    day_draw = day_key is not None and statuses.get(day_key) == "done"
    night_draw = _is_checklist_done(user_id, PM_FLOW_KEY, statuses)
    if not has_night_draw:
        if day_key or user_id in SOUVENIR_STEP_KEYS_BY_USER:
            return int(day_draw)
        steps = get_flow_set(user_id, None)[PM_FLOW_KEY]["steps"]
        return int(night_draw and all(
            statuses.get(step["key"]) == "done" for step in steps if step["key"] in PLAY_REQUIRED_STEP_KEYS
        ))
    return int(day_draw) + int(night_draw)


def _drawn_dates(cur, user_id: str) -> list[str]:
    """これまでに引いた分の、もとになった日(同じ日に何回も引いたら、その数だけ並ぶ)。"""
    return [row["earned_date"] for row in cur.execute(_ALL_DRAWS_SQL, {"user_id": user_id}).fetchall()]


def _undrawn_dates(cur, user_id: str, now: datetime.datetime) -> list[str]:
    """まだ引いていない分の日(古い順。同じ日に何回分も残っていれば、その数だけ並ぶ)。

    朝の1回は、朝のチェックリストを締切(7:50、休日は12:00)までに全部終えた日だけ
    (要件確認済み、2026-12-31)。回数の差で数えるので、引いた後にチェックを外して付け直しても増えない。
    """
    since = (now.date() - datetime.timedelta(days=SPECIAL_GEAR_KEEP_DAYS - 1)).isoformat()
    rows = cur.execute(
        "SELECT flow_key, progress_date, steps_status, skipped_keys, has_night_draw, has_morning_draw "
        "FROM routine_progress WHERE user_id = ? AND progress_date BETWEEN ? AND ? ORDER BY progress_date",
        (user_id, since, now.date().isoformat()),
    ).fetchall()
    earned: Counter[str] = Counter()
    for row in rows:
        statuses = json.loads(row["steps_status"])
        if row["flow_key"] == AM_FLOW_KEY:
            earned[row["progress_date"]] += int(
                bool(row["has_morning_draw"]) and _is_checklist_done(user_id, AM_FLOW_KEY, statuses)
            )
        elif row["flow_key"] == PM_FLOW_KEY:
            earned[row["progress_date"]] += _count_earned_draws(
                user_id, statuses, json.loads(row["skipped_keys"]), bool(row["has_night_draw"])
            )
    drawn = Counter(_drawn_dates(cur, user_id))
    return [date for date, count in earned.items() for _ in range(count - drawn[date])]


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
        f"{_ALL_DRAWS_SQL} UNION ALL SELECT exchanged_date, kind, drawn_at FROM gear_medal_draws "  # nosec B608
        "WHERE user_id = :user_id AND kind IS NOT NULL ORDER BY drawn_at",
        {"user_id": user_id},
    ).fetchall()
    return [row["kind"] for row in rows]


def _undrawn_medal_ids(cur, user_id: str) -> list[int]:
    """メダルを使って、まだ引いていない分の記録(古い順)。"""
    rows = cur.execute(
        "SELECT id FROM gear_medal_draws WHERE user_id = ? AND kind IS NULL ORDER BY id", (user_id,)
    ).fetchall()
    return [row["id"] for row in rows]


def _medal_draws_left_today(cur, user_id: str, now: datetime.datetime) -> int:
    """今日あと何枚、ガチャにメダルを使えるか(持っている枚数は見ない)。"""
    used = cur.execute(
        "SELECT COUNT(*) AS c FROM gear_medal_draws WHERE user_id = ? AND exchanged_date = ?",
        (user_id, now.date().isoformat()),
    ).fetchone()["c"]
    return max(0, MEDAL_DRAWS_PER_DAY - used)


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


def _seconds_until_play_end(now: datetime.datetime) -> int:
    """今日の遊べる終わりの時刻(21時)まであと何秒か。過ぎていれば0。"""
    end = datetime.datetime.combine(now.date(), config.GEAR_PLAY_END, tzinfo=now.tzinfo)
    return max(0, math.ceil((end - now).total_seconds()))


def draw_special_gear(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:
    """ガチャを1回引く。はずれは無く、全部そろうまで同じものは出ない。

    期限のあるすごろくの分から先に使い、無くなったらメダルを使った分を引く。
    """
    drawn_at = now or datetime.datetime.now(JST)
    now = to_routine_now(drawn_at)
    with _get_user_balance_lock(user_id):
        with get_db_cursor(commit=True) as cur:
            owned = _owned_special_kinds(cur, user_id)
            remaining = [kind for kind in _special_kinds_for(user_id) if kind not in owned]
            dates = _undrawn_dates(cur, user_id, now)
            medal_ids = _undrawn_medal_ids(cur, user_id)
            if not remaining or not (dates or medal_ids):
                raise HTTPException(status_code=409, detail="いまは ガチャを ひけません")
            kind = _choose_kind(remaining)
            if dates:
                table = DRAW_TABLES[_drawn_dates(cur, user_id).count(dates[0])]
                cur.execute(
                    f"INSERT INTO {table} (user_id, earned_date, kind, drawn_at) VALUES (?, ?, ?, ?)",  # nosec B608
                    (user_id, dates[0], kind, drawn_at.isoformat()),
                )
            else:
                cur.execute(
                    "UPDATE gear_medal_draws SET kind = ?, drawn_at = ? WHERE id = ?",
                    (kind, drawn_at.isoformat(), medal_ids[0]),
                )
                medal_ids = medal_ids[1:]
            if remaining == [kind] and medal_ids:
                _refund_unused_medal_draws(cur, user_id, medal_ids, drawn_at)
    return {"kind": kind}


def _refund_unused_medal_draws(cur, user_id: str, medal_ids: list[int], now: datetime.datetime) -> None:
    """全部そろったのに、メダルを使ってまだ引いていない分が残ったら、そのメダルを返す。

    メダルを使ったあと、引く前に宿題などの分が増えると、そちらが先に使われて最後の1つを取る。
    そのままだと、メダルの分は二度と引けず、メダルも戻らない。
    """
    placeholders = ",".join("?" * len(medal_ids))
    cur.execute(
        f"DELETE FROM gear_medal_draws WHERE id IN ({placeholders}) AND kind IS NULL",  # nosec B608
        medal_ids,
    )
    cur.execute(
        "UPDATE quest_users SET medal_count = COALESCE(medal_count, 0) + ?, updated_at = ? WHERE user_id = ?",
        (len(medal_ids), now.isoformat(), user_id),
    )
    logger.info(f"Medal Draws Refunded (collection complete): User={user_id} Count={len(medal_ids)}")


def exchange_medal_for_draw(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:
    """ちいさなメダルを1枚使い、ガチャを1回引けるようにする。使った後の状態を返す。

    引ける分が残っているあいだは使えない。先にそれを引いてもらうためと、二度押しや
    通信の再送で2枚減らさないため。
    """
    exchanged_at = now or datetime.datetime.now(JST)
    now = to_routine_now(exchanged_at)
    with _get_user_balance_lock(user_id):
        with get_db_cursor(commit=True) as cur:
            user = cur.execute("SELECT medal_count FROM quest_users WHERE user_id = ?", (user_id,)).fetchone()
            if not user:
                raise HTTPException(status_code=404, detail="User not found")
            owned = _owned_special_kinds(cur, user_id)
            if all(kind in owned for kind in _special_kinds_for(user_id)):
                raise HTTPException(status_code=409, detail="ガチャは ぜんぶ あつまっています")
            if _undrawn_dates(cur, user_id, now) or _undrawn_medal_ids(cur, user_id):
                raise HTTPException(status_code=409, detail="さきに のこっている ガチャを ひいてね")
            if _medal_draws_left_today(cur, user_id, now) <= 0:
                raise HTTPException(
                    status_code=409, detail=f"メダルで ひけるのは 1日{MEDAL_DRAWS_PER_DAY}かいまでです"
                )
            if (user["medal_count"] or 0) < 1:
                raise HTTPException(status_code=409, detail="ちいさなメダルが たりません")
            cur.execute(
                "UPDATE quest_users SET medal_count = medal_count - 1, updated_at = ? WHERE user_id = ?",
                (exchanged_at.isoformat(), user_id),
            )
            cur.execute(
                "INSERT INTO gear_medal_draws (user_id, exchanged_date, exchanged_at) VALUES (?, ?, ?)",
                (user_id, now.date().isoformat(), exchanged_at.isoformat()),
            )
    logger.info(f"Medal Exchanged For Draw: User={user_id}")
    return get_gear_state(user_id, exchanged_at)


def get_gear_state(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:
    """いま遊べるかと、今日の持ち時間、とくべつガチャの状態を返す。

    遊べるのは、その日の宿題(智矢はピアノの練習も)と夜のすごろくが全部終わってから
    (要件確認済み、2026-12-30)。遊べるのは21時まで(同、2026-12-31・2027-01-01)。
    ガチャは時刻に関係なく別枠で、朝の準備が全部終わったとき、
    宿題が終わったとき、夜のチェックリストが全部終わったときに1回ずつ引ける。
    大人は遊ぶ時間が無く、集めたおみやげをいつでも見られるので、can_play は常に True。
    """
    # 持ち時間の区切りもすごろくの1日に合わせる。0時で区切ると、夜更かしした日に次の日の分まで遊べてしまう。
    now = to_routine_now(now or datetime.datetime.now(JST))
    with get_db_cursor() as cur:
        owned = _owned_special_kinds(cur, user_id)
        remaining = sum(kind not in owned for kind in _special_kinds_for(user_id))
        special_draws_left = min(
            remaining, len(_undrawn_dates(cur, user_id, now)) + len(_undrawn_medal_ids(cur, user_id))
        )
        medal_draws_left_today = _medal_draws_left_today(cur, user_id, now) if remaining else None
    return {
        "date": now.strftime("%Y-%m-%d"),
        "can_play": user_id in SOUVENIR_STEP_KEYS_BY_USER or (
            now.time() < config.GEAR_PLAY_END and _is_night_routine_cleared(user_id, now)
        ),
        "daily_limit_seconds": (
            config.GEAR_DAILY_LIMIT_SECONDS_OFFDAY
            if is_offday(now)
            else config.GEAR_DAILY_LIMIT_SECONDS_WEEKDAY
        ),
        # 残り時間の表示を、21時までの時間より長くしないため。大人には終わりの時刻が無い。
        "seconds_until_play_end": None if user_id in SOUVENIR_STEP_KEYS_BY_USER else _seconds_until_play_end(now),
        "special_draws_left": special_draws_left,
        "special_kinds": owned,
        "medal_draws_left_today": medal_draws_left_today,
    }
