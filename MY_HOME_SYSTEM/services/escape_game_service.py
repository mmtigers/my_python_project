# MY_HOME_SYSTEM/services/escape_game_service.py
"""家族で遊ぶ脱出ゲーム「ギアロボの研究所から脱出せよ」の答え合わせ(読み取りも書き込みもしない)。

ゲームを開けるのは、次のどちらかのときだけ(`is_enabled`)。どちらでもなければ
`routers/escape_game_router.py` が画面・答え合わせAPIともに404を返す。

- スマホのスイッチ(ダッシュボードの「管理者向け」→「脱出ゲーム」)で入れてから
  `SWITCH_HOURS` 時間以内。入れた時刻の期限を `STATE_FILE` に書くだけで、再起動は要らない。
  消し忘れても期限で自動的に閉じる。
- `config.ESCAPE_GAME_ENABLED` が true(`.env`。スイッチでは切れない)。

答え合わせはDB・通知には一切触れない(家族のクエストやゴールドの記録は変わらない)。
書くのはスイッチの期限のファイルだけ。進み具合は遊ぶ端末のブラウザ(localStorage)だけに残る。

答えは、印刷物(問題のカード)と組で決めてある。問題を差し替えるときは、印刷物と
`LOCKS`・`FINAL_ANSWER` を一緒に直すこと。
"""
from __future__ import annotations

import os
import re
import time
import unicodedata
from dataclasses import dataclass

import config
from core import state_file

# スマホのスイッチの期限を書くファイル(gitignore 済み。バックアップの対象にはしない一時的な状態)。
STATE_FILE: str = os.path.join(config.BASE_DIR, "escape_game_state.json")
# スイッチを入れてから自動で閉じるまでの時間。
SWITCH_HOURS = 6

# 答えとして受け付ける長さの上限(これより長い入力は照合せずに不正解にする)。
MAX_ANSWER_LEN = 40

# 空白・中黒・長音以外の区切り記号は無視する(「まわれ、まわれ」も「まわれまわれ」と同じに扱う)。
_IGNORED_CHARS_RE = re.compile(r"[\s、。,.・!！?？「」『』〜~ー-]")


@dataclass(frozen=True)
class Lock:
    """ロック1つ分。answers は正規化(normalize_answer)したあとの文字列で持つ。"""

    lock_id: str
    title: str
    answers: tuple[str, ...]
    # 解除したときに見せる「さいごの合言葉」のかけら(番号つき)。
    piece_no: int
    piece: str


LOCKS: dict[str, Lock] = {
    lock.lock_id: lock
    for lock in (
        # 涼花: ファミクエの「ギアロボの いろさがし」で4色を見つけると、合言葉が出る。
        Lock("color", "いろのロック", ("ぴかぴか",), 2, "まわれ"),
        # 智矢: 暗号盤で「ほめあろ」を3つ戻す(内側の「あ」を外側の「え」に合わせる)。
        Lock("cipher", "あんごうのロック", ("ひまわり",), 1, "まわれ"),
        # 大人: 4色のカードの裏の数字を、手がかりの順(緑・赤・黄・青)に並べる。
        Lock("logic", "ぶひんだなのロック", ("3815",), 3, "ぎんの"),
        # 大人と智矢: 歯車の回る向きと回数から、矢印がさす文字を3つ集める。
        Lock("gear", "はぐるまのロック", ("くるま",), 4, "はぐるま"),
    )
}

# 4つのかけらを番号の順に並べた、さいごの合言葉。
FINAL_ANSWER = "まわれまわれぎんのはぐるま"


def normalize_answer(text: str) -> str:
    """入力のゆれ(全角/半角・カタカナ/ひらがな・空白・句読点)をならして比べられる形にする。"""
    if not isinstance(text, str):
        return ""
    value = unicodedata.normalize("NFKC", text).strip().lower()
    value = _IGNORED_CHARS_RE.sub("", value)
    # カタカナ(ァ〜ヶ)をひらがなへ。
    return "".join(chr(ord(ch) - 0x60) if "ァ" <= ch <= "ヶ" else ch for ch in value)


@dataclass(frozen=True)
class CheckResult:
    ok: bool
    piece_no: int | None = None
    piece: str | None = None


def check_lock(lock_id: str, answer: str) -> CheckResult | None:
    """ロックの答えを確かめる。ロックが無ければ None(呼び出し側で404にする)。"""
    lock = LOCKS.get(lock_id)
    if lock is None:
        return None
    if not isinstance(answer, str) or len(answer) > MAX_ANSWER_LEN:
        return CheckResult(ok=False)
    if normalize_answer(answer) in lock.answers:
        return CheckResult(ok=True, piece_no=lock.piece_no, piece=lock.piece)
    return CheckResult(ok=False)


def check_final(answer: str) -> bool:
    """さいごの合言葉を確かめる。"""
    if not isinstance(answer, str) or len(answer) > MAX_ANSWER_LEN:
        return False
    return normalize_answer(answer) == FINAL_ANSWER


def lock_ids() -> list[str]:
    """画面に並べる順(かけらの番号ではなく、遊ぶ流れの順)。"""
    return list(LOCKS.keys())


@dataclass(frozen=True)
class SwitchState:
    enabled: bool
    # .env の ESCAPE_GAME_ENABLED=true で開いている(スイッチでは切れない)。
    by_env: bool
    # スイッチで開いているときの期限(UNIX時刻)。開いていなければ None。
    until: float | None


def _switch_until() -> float:
    data = state_file.read_json(STATE_FILE, default={})
    try:
        return float(data.get("enabled_until", 0)) if isinstance(data, dict) else 0.0
    except (TypeError, ValueError):
        return 0.0


def get_switch_state(now: float | None = None) -> SwitchState:
    """いまゲームを開いているか。壊れた・無いファイルは「閉じている」とみなす。"""
    now = time.time() if now is None else now
    by_env = bool(config.ESCAPE_GAME_ENABLED)
    until = _switch_until()
    by_switch = until > now
    return SwitchState(enabled=by_env or by_switch, by_env=by_env, until=until if by_switch else None)


def is_enabled(now: float | None = None) -> bool:
    return get_switch_state(now).enabled


def set_switch(on: bool, now: float | None = None) -> tuple[bool, SwitchState]:
    """スイッチを入れる(今から `SWITCH_HOURS` 時間)/切る。書けたかと、書いたあとの状態を返す。"""
    now = time.time() if now is None else now
    until = now + SWITCH_HOURS * 3600 if on else 0
    saved = state_file.write_json_atomic(STATE_FILE, {"enabled_until": until})
    return saved, get_switch_state(now)
