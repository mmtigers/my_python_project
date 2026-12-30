"""services/quest_service.py から分割(Issue #550)。"""
import datetime
import math
from typing import Any, Dict, Tuple

from fastapi import HTTPException

from core.jp_holidays import is_offday
from core.utils import get_now_iso
from core.database import get_db_cursor
import config
from core import sound_manager
from services import notification_service, switchbot_service
from services.routine_service import routine_service
from services.quest.locks import (
    ITEM_USE_TITLE_PREFIX,
    JST,
    _get_item_use_lock,
    _get_youtube_cooldown_remaining_seconds,
    _is_youtube_cooldown_enforced,
    _is_youtube_daily_limit_enforced,
    can_extend_youtube_limit_now,
    get_youtube_daily_limit_minutes,
    get_youtube_daily_limit_with_extensions,
    get_youtube_reward_duration_minutes,
    get_youtube_used_minutes_today,
)


def _is_within_youtube_nap_block(now: datetime.datetime | None = None) -> bool:
    """お昼寝の時間帯(config.YOUTUBE_NAP_BLOCK_START〜END)かどうかを返す。

    涼花・智矢とも共通で、自由時間ゲート・自宅保育の適用除外(下記)とは別軸で
    常に適用する制限のため、フローの状態を一切見ない単純な壁時計判定にしている。
    ただし休日(土日・祝日・家の休み。core.jp_holidays.is_offday)は適用しない
    (要件確認済み、2026-10-31: 休日の昼はお昼寝に限らず自由に過ごすため)。
    """
    if now is None:
        now = datetime.datetime.now(JST)
    if is_offday(now):
        return False
    t = now.time()
    return config.YOUTUBE_NAP_BLOCK_START <= t < config.YOUTUBE_NAP_BLOCK_END


def _is_user_in_youtube_free_time(user_id: str, now: datetime.datetime | None = None) -> bool:
    """YouTube系ごほうび券を使える「自由時間」かどうかを返す。

    お昼寝の時間帯は誰であっても常にFalse。それ以外は、涼花のように今年度
    登校しない(自宅保育、config.YOUTUBE_HOME_CARE_USER_IDS)ユーザーは
    is_user_currently_in_free_time が前提とする「登校/下校」に当てはまらないため
    このゲート自体を適用せずTrueとする(2026-09-24: 平日07:50〜14:00がずっと
    「自由時間ではない」扱いに固定され、券が一律使えなくなっていたことの修正)。
    それ以外のユーザーは従来どおりルーティンフローの状態に従う。
    """
    if _is_within_youtube_nap_block(now):
        return False
    if user_id in config.YOUTUBE_HOME_CARE_USER_IDS:
        return True
    return routine_service.is_user_currently_in_free_time(user_id, now=now)


def _check_tv_block_for_ticket(duration_minutes: int) -> None:
    """夜(20:00以降)と休日のテレビ禁止時間帯に、YouTube系券を使えないようにする。

    禁止中、または券の終了予定(いま+視聴分数)が次の禁止開始を超える場合は429。
    ちょうど禁止開始に終わる券は許可する。
    """
    state = switchbot_service.get_youtube_block_state()
    if state["is_blocked"]:
        until = state["blocked_until"]
        raise HTTPException(
            429,
            f"いまはテレビがおやすみの時間だよ。{until}からつかえるよ" if until
            else "いまはテレビがおやすみの時間だよ。また明日つかおうね",
        )
    seconds_until = state["seconds_until_next_block"]
    if seconds_until is not None and duration_minutes * 60 > seconds_until:
        raise HTTPException(
            429,
            f"{state['next_block_starts_at']}からテレビがおやすみだから、"
            f"この{duration_minutes}分の券はいまはつかえません",
        )


def _build_announcement(starts_on) -> dict[str, Any]:
    """施行日の予告バナー(family-quest側)に渡す情報を組み立てる。

    クールダウンと日次上限で同じ形(starts_on / days_remaining)を返すため共通化する。
    """
    days_remaining = (starts_on - datetime.datetime.now(JST).date()).days
    return {
        "starts_on": starts_on.isoformat(),
        "days_remaining": max(0, days_remaining),
    }


class InventoryService:
    def get_user_inventory(self, user_id: str) -> Dict[str, Any]:
        # YouTube等の時間消費型ごほうびは自由時間中しか使えない(要件確認済み、2026-09-23)。
        # フロントエンド(InventoryList.tsx)がタップ前にロック表示できるよう、実際の
        # 使用可否判定(_use_item_locked)と同じ判定(_is_user_in_youtube_free_time)から渡す。
        is_in_free_time = _is_user_in_youtube_free_time(user_id)
        # お昼寝中はフロント側で「自由時間になったら」ではなく終了時刻を案内できるよう、
        # 終了時刻("HH:MM")を渡す(お昼寝中でなければNone)。
        nap_block_ends_at = (
            config.YOUTUBE_NAP_BLOCK_END.strftime("%H:%M") if _is_within_youtube_nap_block() else None
        )

        with get_db_cursor() as cur:
            sql = """
                SELECT ui.id, ui.reward_id, ui.status, ui.purchased_at, ui.used_at,
                       rm.title, rm.description as desc, rm.icon_key as icon, rm.category
                FROM user_inventory ui
                JOIN reward_master rm ON ui.reward_id = rm.reward_id
                WHERE ui.user_id = ? AND ui.status = 'owned'
                ORDER BY ui.purchased_at DESC
            """
            rows = cur.execute(sql, (user_id,)).fetchall()
            items = []
            for row in rows:
                item = dict(row)
                # フロントエンド(InventoryList.tsx)がYouTube系ごほうび券のクールダウン
                # UIを出し分けられるよう、判定ロジックはconfig側に集約したままフラグだけ渡す。
                item['is_youtube_reward'] = item['reward_id'] in config.YOUTUBE_REWARD_IDS
                # 券1枚あたりの視聴分数。フロントエンドは「1日の残り分数に収まらない券」を
                # タップ前に使えない表示にするためにこれを使う(タップしてから429で
                # 断られるより、最初から分かっているほうが子どもには親切)。
                item['youtube_duration_minutes'] = (
                    get_youtube_reward_duration_minutes(item['reward_id'])
                    if item['is_youtube_reward']
                    else None
                )
                items.append(item)

            cooldown_enforced = _is_youtube_cooldown_enforced()
            youtube_cooldown_remaining_seconds = (
                _get_youtube_cooldown_remaining_seconds(cur, user_id) if cooldown_enforced else 0
            )

            # 猶予期間中(cooldown_enforced=False)は、実際に制限が始まる日を予告する情報を
            # 返す。フロントエンド(InventoryList.tsx)はこれを見て告知バナーを表示する。
            # 施行開始後・クールダウン対象IDが未設定の場合はNone。
            youtube_cooldown_announcement = None
            if not cooldown_enforced and config.YOUTUBE_REWARD_IDS:
                youtube_cooldown_announcement = _build_announcement(
                    config.YOUTUBE_REWARD_COOLDOWN_ENFORCE_FROM
                )

            # 1日の合計視聴分数。上限そのものは施行前でも返す(「今日はあと何分」の
            # 表示は猶予期間中から出して慣れてもらうため)。使用を拒否するかどうかだけが
            # 施行日で変わる。上限なし設定(0以下)のときは limit が None になる。
            youtube_daily_limit_minutes = (
                get_youtube_daily_limit_minutes() if config.YOUTUBE_REWARD_IDS else None
            )
            youtube_daily_used_minutes = 0
            youtube_extension = None
            if youtube_daily_limit_minutes is not None:
                youtube_daily_used_minutes = get_youtube_used_minutes_today(cur, user_id)
                # 上限を使い切った後にやった(承認済みの)プリントぶんを上乗せした実効上限に
                # 差し替える。フロントは延長後の値をそのまま「きょうの上限」として表示する。
                youtube_daily_limit_minutes, granted = get_youtube_daily_limit_with_extensions(
                    cur, user_id, youtube_daily_limit_minutes
                )
                if config.YOUTUBE_EXTENSION_QUEST_IDS and config.YOUTUBE_EXTENSION_MINUTES_PER_QUEST > 0:
                    youtube_extension = {
                        "minutes_per_quest": config.YOUTUBE_EXTENSION_MINUTES_PER_QUEST,
                        "granted_count": granted,
                        "max_per_day": config.YOUTUBE_EXTENSION_MAX_PER_DAY,
                        # 「今プリントを1枚やれば延びる」状態か(family-questの案内用)
                        "can_extend_now": can_extend_youtube_limit_now(
                            youtube_daily_used_minutes, youtube_daily_limit_minutes, granted
                        ),
                    }

            youtube_daily_limit_announcement = None
            if (
                not _is_youtube_daily_limit_enforced()
                and youtube_daily_limit_minutes is not None
            ):
                youtube_daily_limit_announcement = _build_announcement(
                    config.YOUTUBE_DAILY_LIMIT_ENFORCE_FROM
                )

        return {
            "items": items,
            # 休日のテレビ禁止時間帯の予告用(平日・ロック無し環境はNone)
            "tv_block": switchbot_service.get_tv_block_state(),
            # 券を使えない時間帯(平日も20時以降は使えない)。予告の帯は出さず、券のロックにだけ使う。
            "youtube_block": switchbot_service.get_youtube_block_state(),
            "youtube_cooldown_remaining_seconds": youtube_cooldown_remaining_seconds,
            "youtube_cooldown_announcement": youtube_cooldown_announcement,
            "youtube_daily_limit_minutes": youtube_daily_limit_minutes,
            "youtube_daily_used_minutes": youtube_daily_used_minutes,
            "youtube_daily_limit_announcement": youtube_daily_limit_announcement,
            "youtube_extension": youtube_extension,
            "is_in_free_time": is_in_free_time,
            "nap_block_ends_at": nap_block_ends_at,
        }

    def use_item(self, user_id: str, inventory_id: int) -> Dict[str, str]:
        # Issue #544: ユーザー単位ロックの保持範囲はDB更新(コミット)までに限定する。
        # 以前は _use_item_locked の末尾で同期の LINE push(最大15秒)まで実行していたため、
        # LINE が遅い/タイムアウトした場合に同一ユーザーの次の use_item がその往復の間
        # 直列化されていた。外部副作用はロック解放後に行う。
        with _get_item_use_lock(user_id):
            result, msg = self._use_item_locked(user_id, inventory_id)

        # 外部副作用(LINE送信・効果音)はコミット後・ロック解放後に実行する。以前はトランザクション
        # 内でLINE APIの往復を待っていたため、その間SQLiteの書き込みロックを保持し続け、
        # 他のwriterが "database is locked" 待ちになっていた(Q-L7)。
        notification_service.send_push(
            user_id=config.LINE_USER_ID,
            messages=[{"type": "text", "text": msg}]
        )
        sound_manager.play("quest_clear")

        return result

    def _use_item_locked(self, user_id: str, inventory_id: int) -> Tuple[Dict[str, str], str]:
        """
        アイテムを使用し、即座に消費を確定する(親の承認は不要)。
        戻り値は (APIレスポンス, 通知メッセージ)。通知の送信は呼び出し側(use_item)が
        ロック解放後に行う(#544)。
        """
        with get_db_cursor(commit=True) as cur:
            sql = """
                SELECT ui.*, rm.title, qu.name as user_name
                FROM user_inventory ui
                JOIN reward_master rm ON ui.reward_id = rm.reward_id
                JOIN quest_users qu ON ui.user_id = qu.user_id
                WHERE ui.id = ?
            """
            item = cur.execute(sql, (inventory_id,)).fetchone()

            if not item:
                raise HTTPException(404, "Item not found")
            if item['user_id'] != user_id:
                raise HTTPException(403, "Not your item")
            if item['status'] != 'owned':
                raise HTTPException(400, "Cannot use this item")

            # 目の負担を防ぐためのYouTube系ごほうび券の2つの制限。いずれも
            # ENFORCE_FROM(施行日)を迎えるまでは実際には拒否しない(いきなり制限が
            # かかると子どもが困惑するため、事前に予告バナーのみ表示する)。
            if item['reward_id'] in config.YOUTUBE_REWARD_IDS:
                self._check_youtube_ticket_restrictions(cur, user_id, item['reward_id'])

            now_iso = get_now_iso()

            # #369: SELECT→Python判定→無条件UPDATE では、WALで読み取りがブロックされない
            # ため連打された2リクエストが両方 'owned' を読み、両方が消費処理・履歴INSERT・
            # 通知を実行していた(二重使用)。status='owned' を条件に含めた条件付きUPDATEに
            # し、rowcount==0(先行リクエストが既に消費済み)なら400で拒否する。
            cur.execute("""
                UPDATE user_inventory
                SET status = 'consumed', used_at = ?
                WHERE id = ? AND status = 'owned'
            """, (now_iso, inventory_id))
            if cur.rowcount == 0:
                raise HTTPException(400, "Cannot use this item")

            log_title = f"{ITEM_USE_TITLE_PREFIX}{item['title']}"
            cur.execute("""
                INSERT INTO quest_history (user_id, quest_id, quest_title, exp_earned, gold_earned, completed_at, status)
                VALUES (?, 0, ?, 0, 0, ?, 'approved')
            """, (item['user_id'], log_title, now_iso))

            msg = f"🎒 {item['user_name']}が「{item['title']}」を使用しました。"

        return {"status": "consumed", "message": "つかいました！"}, msg

    def _check_youtube_ticket_restrictions(self, cur: Any, user_id: str, reward_id: Any) -> None:
        """YouTube系ごほうび券を今使ってよいかを判定し、使えなければ HTTPException(429) を送出する。

        判定順は 夜 → 自由時間 → テレビ禁止時間帯 → 1日の上限 → クールダウン。券は消費しない。
        """
        # 夜は、やることを終えていても使えない。「自由時間になってから」と案内しないよう先に見る。
        if switchbot_service.is_night():
            raise HTTPException(429, f"{switchbot_service.NIGHT_START_HOUR}時をすぎたから、YouTubeはおしまい。また明日つかおうね")

        # 0. 自由時間中でなければ使用不可(要件確認済み、2026-09-23: YouTube等の
        #    時間消費型ごほうびは自由時間中のみ使える)。他の2つの制限と異なり
        #    施行日による猶予期間は設けない(新規要件のため最初から有効)。
        #    お昼寝の時間帯(config.YOUTUBE_NAP_BLOCK_START〜END、要件確認済み、
        #    2026-09-24)は誰であっても常に対象。それ以外は自宅保育の子
        #    (config.YOUTUBE_HOME_CARE_USER_IDS)を除きルーティンフローの
        #    自由時間判定に従う(_is_user_in_youtube_free_time参照)。
        if not _is_user_in_youtube_free_time(user_id):
            if _is_within_youtube_nap_block():
                raise HTTPException(429, "今はお昼寝の時間だからYouTubeはお休みしてね")
            raise HTTPException(429, "YouTubeは自由時間になってから見てね")

        # 0'. 休日のテレビ禁止時間帯に入る/跨ぐ券は使えない(券を使った後に
        #     プラグを切られて怒られるのを防ぐ)。券は消費されない。
        _check_tv_block_for_ticket(get_youtube_reward_duration_minutes(reward_id))

        # 1. 1日の合計視聴分数の上限(_check_youtube_daily_limit)。
        self._check_youtube_daily_limit(cur, user_id, reward_id)

        # 2. 連続使用を防ぐクールダウン(券の視聴分数 + 休憩15分)。
        if _is_youtube_cooldown_enforced():
            cooldown_remaining = _get_youtube_cooldown_remaining_seconds(cur, user_id)
            if cooldown_remaining > 0:
                remaining_minutes = math.ceil(cooldown_remaining / 60)
                raise HTTPException(
                    429,
                    f"YouTubeのごほうび券は、目を休めるためあと{remaining_minutes}分ほど使えません",
                )

    def _check_youtube_daily_limit(self, cur: Any, user_id: str, reward_id: Any) -> None:
        """1日の合計視聴分数の上限を超える券なら、次の行動を示す文面で HTTPException(429) を送出する。"""
        # クールダウンより先に判定するのは、「もう少し待てば使える」より
        # 「今日はここまで」のほうが子どもにとって行動が決まるメッセージになるため。
        if _is_youtube_daily_limit_enforced():
            daily_limit = get_youtube_daily_limit_minutes()
            if daily_limit is not None:
                used_minutes = get_youtube_used_minutes_today(cur, user_id)
                # 使い切った後にやった(承認済みの)プリントぶんを上乗せした実効上限
                daily_limit, granted = get_youtube_daily_limit_with_extensions(
                    cur, user_id, daily_limit
                )
                this_ticket_minutes = get_youtube_reward_duration_minutes(reward_id)
                if used_minutes + this_ticket_minutes > daily_limit:
                    remaining_today = max(0, daily_limit - used_minutes)
                    if remaining_today <= 0:
                        detail = f"今日のYouTubeは{daily_limit}分までです。"
                        # まだ延長できるなら、諦めさせるのではなく次の行動を示す
                        if can_extend_youtube_limit_now(used_minutes, daily_limit, granted):
                            detail += (
                                f"プリントを1枚やると{config.YOUTUBE_EXTENSION_MINUTES_PER_QUEST}分ふえるよ"
                            )
                        else:
                            detail += "また明日つかおうね"
                    else:
                        detail = (
                            f"今日のYouTubeはあと{remaining_today}分だけなので、"
                            f"この{this_ticket_minutes}分の券は使えません"
                        )
                    raise HTTPException(429, detail)


# アイテム使用は承認フローを介さず即時確定する、Family Quest内で唯一
# GameSystem(quest/user/shop_service)の合成に含まれないシングルトン。
inventory_service = InventoryService()
