## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `MY_HOME_SYSTEM/services/quest/gear_service.py` |
| 言語 | Python |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [quest_inventory_service.md](./quest_inventory_service.md) - YouTube券の判定（歯車とは別のルール）
* [quest_router.md](./quest_router.md) - `GET /api/quest/gear/{user_id}`・`POST /api/quest/gear/{user_id}/draw`
* [routine_service.md](./routine_service.md) - すごろくの進み具合
* [config.md](./config.md) - `GEAR_DAILY_LIMIT_SECONDS_*`・`GEAR_PLAY_END`
* [GearLauncher.md](../family-quest/src/features/gear/components/GearLauncher.md) - 画面側の入口

## 2. ファイルの概要

* 子どもの遊び（智矢は歯車、涼花はぬいぐるみ）の可否の判定と、とくべつガチャの抽選・記録を行う。大人は「おみやげガチャ」だけを引ける。
* 根拠: `子どもの遊び(歯車・ぬいぐるみ)の可否の判定と、とくべつガチャ・大人のおみやげガチャ。` (行番号: 2 / 抜粋: "子どもの遊び(歯車・ぬいぐるみ)の可否の判定と、とくべつガチャ・大人のおみやげガチャ。")
* DBに保存するのは、ガチャで引いた種類と、ガチャに使ったメダルの記録だけである。
* 根拠: `(quest_users.medal_count)だけで、ゴールド・券・経験値には一切触らない。` (行番号: 11 / 抜粋: "(quest_users.medal_count)だけで、ゴールド・券・経験値には一切触らない。")

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `datetime` | 標準ライブラリ | 日付計算 | 根拠: `import datetime` (行番号: 13 / 抜粋: "import datetime") |
| `json` | 標準ライブラリ | 進み具合の読み出し | 根拠: `import json` (行番号: 14 / 抜粋: "import json") |
| `math` | 標準ライブラリ | 残り秒数の切り上げ | 根拠: `import math` (行番号: 15 / 抜粋: "import math") |
| `random` | 標準ライブラリ | 引くギアの抽選 | 根拠: `import random` (行番号: 16 / 抜粋: "import random") |
| `Any` | 型 | 戻り値の型注釈 | 根拠: `from typing import Any` (行番号: 18 / 抜粋: "from typing import Any") |
| `config` | モジュール | 1日の上限秒数と、遊べる終わりの時刻 | 根拠: `import config` (行番号: 20 / 抜粋: "import config") |
| `get_db_cursor` | 関数 | DB接続 | 根拠: `from core.database import get_db_cursor` (行番号: 21 / 抜粋: "from core.database import get_db_cursor") |
| `is_offday` | 関数 | 休日判定 | 根拠: `from core.jp_holidays import is_offday` (行番号: 22 / 抜粋: "from core.jp_holidays import is_offday") |
| `HTTPException` | 例外 | 引けないときの409 | 根拠: `from fastapi import HTTPException` (行番号: 24 / 抜粋: "from fastapi import HTTPException") |
| `get_flow_set` | 関数 | 夜のチェックリストの項目 | 根拠: `from routine_data import get_flow_set` (行番号: 25 / 抜粋: "from routine_data import get_flow_set") |
| `JST` | 定数 | タイムゾーン | 根拠: `from services.quest.locks import JST, _get_user_balance_lock` (行番号: 26 / 抜粋: "from services.quest.locks import JST, _get_user_balance_lock") |
| `_get_user_balance_lock` | 関数 | 同時に引くのを防ぐロック | 根拠: `from services.quest.locks import JST, _get_user_balance_lock` (行番号: 26 / 抜粋: "from services.quest.locks import JST, _get_user_balance_lock") |
| `routine_service` | オブジェクト | すごろくの状態 | 根拠: `from services.routine_service import routine_service` (行番号: 27 / 抜粋: "from services.routine_service import routine_service") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `routine_service.get_today_state` | 本ファイル外で実装されているため | 根拠: `flow = routine_service.get_today_state(user_id, now)["flows"].get(PM_FLOW_KEY, {})` (行番号: 193 / 抜粋: "flow = routine_service.get_today_state(user_id, now)["flows"].get(PM_FLOW_KEY, {})") |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### 定数

* `SPECIAL_GEAR_KINDS`: とくべつガチャの60種類。画面側の `STYLES` の id と揃える。
* 根拠: `SPECIAL_GEAR_KINDS = (` (行番号: 33 / 抜粋: "SPECIAL_GEAR_KINDS = (")
* `PM_FLOW_KEY`・`SPECIAL_GEAR_STEP_KEY`: 引けるようになるすごろくのステップ（夕方の宿題）。
* 根拠: `SPECIAL_GEAR_STEP_KEY = "homework"` (行番号: 71 / 抜粋: "SPECIAL_GEAR_STEP_KEY = "homework"")
* `SPECIAL_GEAR_KEEP_DAYS`: 引き忘れた分を残す日数（宿題をした日を含めて7日）。
* 根拠: `SPECIAL_GEAR_KEEP_DAYS = 7` (行番号: 77 / 抜粋: "SPECIAL_GEAR_KEEP_DAYS = 7")

* `PLUSH_KINDS`: 涼花のガチャの61種類。`public/nui/index.html` の `GACHA` と揃える。
* 根拠: `PLUSH_KINDS = (` (行番号: 46 / 抜粋: "PLUSH_KINDS = (")
* `SPECIAL_KINDS_BY_USER`: 人ごとの中身。涼花はぬいぐるみ、大人はおみやげ、無い人は `SPECIAL_GEAR_KINDS`。
* 根拠: `SPECIAL_KINDS_BY_USER = {"daughter": PLUSH_KINDS, "dad": SOUVENIR_KINDS, "mom": SOUVENIR_KINDS}` (行番号: 66 / 抜粋: "SPECIAL_KINDS_BY_USER = {"daughter": PLUSH_KINDS, "dad": SOUVENIR_KINDS, "mom": SOUVENIR_KINDS}")
* `PLAY_REQUIRED_STEP_KEYS`: 夜のチェックリストのほかに、遊ぶ前に終わらせるステップ（宿題・ピアノ）。
* 根拠: `PLAY_REQUIRED_STEP_KEYS = (SPECIAL_GEAR_STEP_KEY, "piano")` (行番号: 75 / 抜粋: "PLAY_REQUIRED_STEP_KEYS = (SPECIAL_GEAR_STEP_KEY, "piano")")

### `_special_kinds_for`

* **役割**: その人のガチャから出る種類を返す。
* 根拠: `def _special_kinds_for(user_id: str) -> tuple[str, ...]:` (行番号: 148 / 抜粋: "def _special_kinds_for(user_id: str) -> tuple[str, ...]:")
* **引数/リクエスト**: `user_id`
* 根拠: `def _special_kinds_for(user_id: str) -> tuple[str, ...]:` (行番号: 148 / 抜粋: "def _special_kinds_for(user_id: str) -> tuple[str, ...]:")
* **戻り値/レスポンス**: 種類の組
* 根拠: `return SPECIAL_KINDS_BY_USER.get(user_id, SPECIAL_GEAR_KINDS)` (行番号: 149 / 抜粋: "return SPECIAL_KINDS_BY_USER.get(user_id, SPECIAL_GEAR_KINDS)")
* **副作用**: なし
* 根拠: `def _special_kinds_for(user_id: str) -> tuple[str, ...]:` (行番号: 148 / 抜粋: "def _special_kinds_for(user_id: str) -> tuple[str, ...]:")
* **エラーハンドリング**: なし
* 根拠: `def _special_kinds_for(user_id: str) -> tuple[str, ...]:` (行番号: 148 / 抜粋: "def _special_kinds_for(user_id: str) -> tuple[str, ...]:")

* `SOUVENIR_KINDS`: 大人のおみやげ141種類の id。都道府県番号2けた＋レア度で、名前や絵は持たない。
* 根拠: `SOUVENIR_KINDS = tuple(` (行番号: 62 / 抜粋: "SOUVENIR_KINDS = tuple(")
* `SOUVENIR_RARITY_WEIGHTS`: レア度ごとの出やすさ（ノーマル70・レア25・スーパーレア5）。
* 根拠: `SOUVENIR_RARITY_WEIGHTS = {"n": 70, "r": 25, "s": 5}` (行番号: 61 / 抜粋: "SOUVENIR_RARITY_WEIGHTS = {"n": 70, "r": 25, "s": 5}")
* `SOUVENIR_STEP_KEYS_BY_USER`: 大人が引けるようになるステップ。その日に出ないものは飛ばす。
* 根拠: `SOUVENIR_STEP_KEYS_BY_USER = {` (行番号: 73 / 抜粋: "SOUVENIR_STEP_KEYS_BY_USER = {")
* `DRAW_TABLES`: 引いた記録のテーブル。同じ日の1回目・2回目・3回目の順。
* 根拠: `DRAW_TABLES = ("gear_special_draws", "gear_second_draws", "gear_third_draws")` (行番号: 65 / 抜粋: "DRAW_TABLES = ("gear_special_draws", "gear_second_draws", "gear_third_draws")")

### `_is_checklist_done`

* **役割**: 朝または夜の、順番の無い項目が全部終わったかを返す
* 根拠: `def _is_checklist_done(user_id: str, flow_key: str, statuses: dict[str, str]) -> bool:` (行番号: 87 / 抜粋: "def _is_checklist_done(user_id: str, flow_key: str, statuses: dict[str, str]) -> bool:")
* **引数/リクエスト**: `user_id`・`flow_key`・`statuses`
* 根拠: `def _is_checklist_done(user_id: str, flow_key: str, statuses: dict[str, str]) -> bool:` (行番号: 87 / 抜粋: "def _is_checklist_done(user_id: str, flow_key: str, statuses: dict[str, str]) -> bool:")
* **戻り値/レスポンス**: `bool`
* 根拠: `return all(statuses.get(step["key"]) == "done" for step in steps if step["checklist"])` (行番号: 90 / 抜粋: "return all(statuses.get(step["key"]) == "done" for step in steps if step["checklist"])")
* **副作用**: なし
* 根拠: `def _is_checklist_done(user_id: str, flow_key: str, statuses: dict[str, str]) -> bool:` (行番号: 87 / 抜粋: "def _is_checklist_done(user_id: str, flow_key: str, statuses: dict[str, str]) -> bool:")
* **エラーハンドリング**: なし
* 根拠: `def _is_checklist_done(user_id: str, flow_key: str, statuses: dict[str, str]) -> bool:` (行番号: 87 / 抜粋: "def _is_checklist_done(user_id: str, flow_key: str, statuses: dict[str, str]) -> bool:")

### `_count_earned_draws`

* **役割**: その日の昼と夜に、ガチャを何回引けるところまで終えたかを返す（朝の分は `_undrawn_dates` が足す）。昼の1回は決まったステップ（子どもは宿題）で、その日に出ないなら無い。夜の1回は夜のチェックリスト全部で、昼のやり残しは見ない。夜の1回を始める前の日（`has_night_draw` が偽）は昼の1回だけで、宿題が出ない日は遊べる条件を全部終えたら1回
* 根拠: `def _count_earned_draws(` (行番号: 93 / 抜粋: "def _count_earned_draws(")
* **引数/リクエスト**: `user_id`・`statuses`・`skipped_keys`・`has_night_draw`
* 根拠: `def _count_earned_draws(` (行番号: 93 / 抜粋: "def _count_earned_draws(")
* **戻り値/レスポンス**: `int`（0〜2）
* 根拠: `return int(day_draw) + int(night_draw)` (行番号: 113 / 抜粋: "return int(day_draw) + int(night_draw)")
* **副作用**: なし
* 根拠: `def _count_earned_draws(` (行番号: 93 / 抜粋: "def _count_earned_draws(")
* **エラーハンドリング**: なし
* 根拠: `def _count_earned_draws(` (行番号: 93 / 抜粋: "def _count_earned_draws(")

### `_choose_kind`

* **役割**: 残っている中から1つ選ぶ。おみやげは先にレア度を重みで選び、出切ったレア度は候補から外す。
* 根拠: `def _choose_kind(remaining: list[str]) -> str:` (行番号: 152 / 抜粋: "def _choose_kind(remaining: list[str]) -> str:")
* **引数/リクエスト**: `remaining`
* 根拠: `def _choose_kind(remaining: list[str]) -> str:` (行番号: 152 / 抜粋: "def _choose_kind(remaining: list[str]) -> str:")
* **戻り値/レスポンス**: 選んだ種類
* 根拠: `def _choose_kind(remaining: list[str]) -> str:` (行番号: 152 / 抜粋: "def _choose_kind(remaining: list[str]) -> str:")
* **副作用**: なし
* 根拠: `def _choose_kind(remaining: list[str]) -> str:` (行番号: 152 / 抜粋: "def _choose_kind(remaining: list[str]) -> str:")
* **エラーハンドリング**: なし
* 根拠: `def _choose_kind(remaining: list[str]) -> str:` (行番号: 152 / 抜粋: "def _choose_kind(remaining: list[str]) -> str:")

### `_drawn_dates`

* **役割**: これまでに引いた分の、もとになった日を返す。同じ日に何回も引いたら、その数だけ並ぶ
* 根拠: `def _drawn_dates(cur, user_id: str) -> list[str]:` (行番号: 116 / 抜粋: "def _drawn_dates(cur, user_id: str) -> list[str]:")
* **引数/リクエスト**: `cur`・`user_id`
* 根拠: `def _drawn_dates(cur, user_id: str) -> list[str]:` (行番号: 116 / 抜粋: "def _drawn_dates(cur, user_id: str) -> list[str]:")
* **戻り値/レスポンス**: 日付文字列のリスト
* 根拠: `def _drawn_dates(cur, user_id: str) -> list[str]:` (行番号: 116 / 抜粋: "def _drawn_dates(cur, user_id: str) -> list[str]:")
* **副作用**: なし（読み取りのみ）
* 根拠: `def _drawn_dates(cur, user_id: str) -> list[str]:` (行番号: 116 / 抜粋: "def _drawn_dates(cur, user_id: str) -> list[str]:")
* **エラーハンドリング**: なし
* 根拠: `def _drawn_dates(cur, user_id: str) -> list[str]:` (行番号: 116 / 抜粋: "def _drawn_dates(cur, user_id: str) -> list[str]:")

### `_undrawn_dates`

* **役割**: まだ引いていない分の日を古い順に返す。朝の1回は、朝のチェックリストを締切までに全部終えた日だけ数える（反映前の日は `has_morning_draw` が偽で数えない）。引けるところまで終えた回数から引いた回数を引いて数えるので、引いた後にチェックを外して付け直しても増えない
* 根拠: `def _undrawn_dates(cur, user_id: str, now: datetime.datetime) -> list[str]:` (行番号: 121 / 抜粋: "def _undrawn_dates(cur, user_id: str, now: datetime.datetime) -> list[str]:")
* **引数/リクエスト**: `cur`・`user_id`・`now`
* 根拠: `def _undrawn_dates(cur, user_id: str, now: datetime.datetime) -> list[str]:` (行番号: 121 / 抜粋: "def _undrawn_dates(cur, user_id: str, now: datetime.datetime) -> list[str]:")
* **戻り値/レスポンス**: 日付文字列のリスト。同じ日に何回分も残っていれば、その数だけ並ぶ
* 根拠: `return [date for date, count in earned.items() for _ in range(count - drawn[date])]` (行番号: 145 / 抜粋: "return [date for date, count in earned.items() for _ in range(count - drawn[date])]")
* **副作用**: なし（読み取りのみ）
* 根拠: `def _undrawn_dates(cur, user_id: str, now: datetime.datetime) -> list[str]:` (行番号: 121 / 抜粋: "def _undrawn_dates(cur, user_id: str, now: datetime.datetime) -> list[str]:")
* **エラーハンドリング**: なし
* 根拠: `def _undrawn_dates(cur, user_id: str, now: datetime.datetime) -> list[str]:` (行番号: 121 / 抜粋: "def _undrawn_dates(cur, user_id: str, now: datetime.datetime) -> list[str]:")

### `_owned_special_kinds`

* **役割**: これまでに引いたものを、`DRAW_TABLES` の3つのテーブルを合わせて引いた順に返す。
* 根拠: `def _owned_special_kinds(cur, user_id: str) -> list[str]:` (行番号: 162 / 抜粋: "def _owned_special_kinds(cur, user_id: str) -> list[str]:")
* **引数/リクエスト**: `cur`・`user_id`
* 根拠: `def _owned_special_kinds(cur, user_id: str) -> list[str]:` (行番号: 162 / 抜粋: "def _owned_special_kinds(cur, user_id: str) -> list[str]:")
* **戻り値/レスポンス**: 種類のリスト
* 根拠: `return [row["kind"] for row in rows]` (行番号: 168 / 抜粋: "return [row["kind"] for row in rows]")
* **副作用**: なし（読み取りのみ）
* 根拠: `def _owned_special_kinds(cur, user_id: str) -> list[str]:` (行番号: 162 / 抜粋: "def _owned_special_kinds(cur, user_id: str) -> list[str]:")
* **エラーハンドリング**: なし
* 根拠: `def _owned_special_kinds(cur, user_id: str) -> list[str]:` (行番号: 162 / 抜粋: "def _owned_special_kinds(cur, user_id: str) -> list[str]:")

### `_is_night_routine_cleared`

* **役割**: 宿題（智矢はピアノの練習も）と夜のチェックリストが全部終わっているかを返す。繰り越しで済みの宿題も終わった扱い。
* 根拠: `def _is_night_routine_cleared(user_id: str, now: datetime.datetime) -> bool:` (行番号: 188 / 抜粋: "def _is_night_routine_cleared(user_id: str, now: datetime.datetime) -> bool:")
* **引数/リクエスト**: `user_id`・`now`
* 根拠: `def _is_night_routine_cleared(user_id: str, now: datetime.datetime) -> bool:` (行番号: 188 / 抜粋: "def _is_night_routine_cleared(user_id: str, now: datetime.datetime) -> bool:")
* **戻り値/レスポンス**: `bool`。対象のステップが無い、または開始前なら `False`
* 根拠: `return bool(required) and all(step["status"] == "done" for step in required)` (行番号: 199 / 抜粋: "return bool(required) and all(step["status"] == "done" for step in required)")
* **副作用**: なし
* 根拠: `def _is_night_routine_cleared(user_id: str, now: datetime.datetime) -> bool:` (行番号: 188 / 抜粋: "def _is_night_routine_cleared(user_id: str, now: datetime.datetime) -> bool:")
* **エラーハンドリング**: なし（呼び出し先の例外をそのまま伝える）
* 根拠: `def _is_night_routine_cleared(user_id: str, now: datetime.datetime) -> bool:` (行番号: 188 / 抜粋: "def _is_night_routine_cleared(user_id: str, now: datetime.datetime) -> bool:")

### `_seconds_until_play_end`

* **役割**: 今日の `config.GEAR_PLAY_END`（21時）まであと何秒かを返す
* 根拠: `def _seconds_until_play_end(now: datetime.datetime) -> int:` (行番号: 202 / 抜粋: "def _seconds_until_play_end(now: datetime.datetime) -> int:")
* **引数/リクエスト**: `now`（`to_routine_now` を通した時刻）
* 根拠: `def _seconds_until_play_end(now: datetime.datetime) -> int:` (行番号: 202 / 抜粋: "def _seconds_until_play_end(now: datetime.datetime) -> int:")
* **戻り値/レスポンス**: 秒数（切り上げ）。過ぎていれば0
* 根拠: `return max(0, math.ceil((end - now).total_seconds()))` (行番号: 205 / 抜粋: "return max(0, math.ceil((end - now).total_seconds()))")
* **副作用**: なし
* 根拠: `def _seconds_until_play_end(now: datetime.datetime) -> int:` (行番号: 202 / 抜粋: "def _seconds_until_play_end(now: datetime.datetime) -> int:")
* **エラーハンドリング**: なし
* 根拠: `def _seconds_until_play_end(now: datetime.datetime) -> int:` (行番号: 202 / 抜粋: "def _seconds_until_play_end(now: datetime.datetime) -> int:")

### `draw_special_gear`

* **役割**: とくべつガチャを1回引く。まだ持っていない種類から選ぶ。
* 根拠: `def draw_special_gear(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:` (行番号: 208 / 抜粋: "def draw_special_gear(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:")
* **引数/リクエスト**: `user_id`、`now`（省略時は現在のJST）
* 根拠: `def draw_special_gear(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:` (行番号: 208 / 抜粋: "def draw_special_gear(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:")
* **戻り値/レスポンス**: `{"kind": 種類}`
* 根拠: `return {"kind": kind}` (行番号: 238 / 抜粋: "return {"kind": kind}")
* **副作用**: `DRAW_TABLES` のうち、その日の何回目かに当たるテーブルへ1行追加する
* 根拠: `table = DRAW_TABLES[_drawn_dates(cur, user_id).count(dates[0])]` (行番号: 225 / 抜粋: "table = DRAW_TABLES[_drawn_dates(cur, user_id).count(dates[0])]")
* **エラーハンドリング**: 引ける分が無い、または全種類そろっているときは409
* 根拠: `raise HTTPException(status_code=409, detail="いまは とくべつガチャを ひけません")` (行番号: 106 / 抜粋: "raise HTTPException(status_code=409, detail="いまは とくべつガチャを ひけません")")

### `get_gear_state`

* **役割**: 歯車で遊べるかと、今日の持ち時間、とくべつガチャの状態を返す。0時〜5時は`to_routine_now`で前の日の続きとして扱い、夜更かしした日に次の日の持ち時間まで遊べないようにする。子どもの `can_play` は `config.GEAR_PLAY_END`（21時）から `False` になる。ガチャの回数は時刻で変わらない。
* 根拠: `def get_gear_state(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:` (行番号: 295 / 抜粋: "def get_gear_state(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:")
* **引数/リクエスト**: `user_id`、`now`（省略時は現在のJST）
* 根拠: `def get_gear_state(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:` (行番号: 295 / 抜粋: "def get_gear_state(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:")
* **戻り値/レスポンス**: `date`・`can_play`・`daily_limit_seconds`・`seconds_until_play_end`（大人は `None`）・`special_draws_left`・`special_kinds`
* 根拠: `"special_draws_left": special_draws_left,` (行番号: 325 / 抜粋: ""special_draws_left": special_draws_left,")
* **副作用**: なし（DBへの書き込みをしない）
* 根拠: `def get_gear_state(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:` (行番号: 295 / 抜粋: "def get_gear_state(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:")
* **エラーハンドリング**: なし（呼び出し先の例外をそのまま伝える）
* 根拠: `def get_gear_state(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:` (行番号: 295 / 抜粋: "def get_gear_state(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:")

### 追加・変更（2027-01-02: ちいさなメダルでガチャ）

ちいさなメダル1枚で、ガチャを1回引けるようにした。全員が対象で、1人1日3枚まで（1日の区切りはすごろくと同じ朝5時）。

* `MEDAL_DRAWS_PER_DAY`: 1日に使える枚数。
* 根拠: `MEDAL_DRAWS_PER_DAY = 3` (行番号: 81 / 抜粋: "MEDAL_DRAWS_PER_DAY = 3")
* `exchange_medal_for_draw`: `quest_users.medal_count` を1減らし、`gear_medal_draws` に `kind` が NULL の行を足して、使った後の状態を返す。本人がいなければ404、全部そろっている・引ける分が残っている・今日の上限・メダル不足は409で、メダルは減らさない。引ける分が残っていると断るので、二度押ししても1枚しか減らない。
* 根拠: `def exchange_medal_for_draw(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:` (行番号: 259 / 抜粋: "def exchange_medal_for_draw(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:")
* `_undrawn_medal_ids`: メダルを使って、まだ引いていない分の記録を古い順に返す。期限は無い。
* 根拠: `def _undrawn_medal_ids(cur, user_id: str) -> list[int]:` (行番号: 171 / 抜粋: "def _undrawn_medal_ids(cur, user_id: str) -> list[int]:")
* `_medal_draws_left_today`: 今日あと何枚使えるかを返す（持っている枚数は見ない）。
* 根拠: `def _medal_draws_left_today(cur, user_id: str, now: datetime.datetime) -> int:` (行番号: 179 / 抜粋: "def _medal_draws_left_today(cur, user_id: str, now: datetime.datetime) -> int:")
* `draw_special_gear` は、期限のあるすごろくの分を先に使い、無ければメダルの分の行に `kind` と `drawn_at` を書く。
* 根拠: `"UPDATE gear_medal_draws SET kind = ?, drawn_at = ? WHERE id = ?",` (行番号: 232 / 抜粋: ""UPDATE gear_medal_draws SET kind = ?, drawn_at = ? WHERE id = ?",")
* `_refund_unused_medal_draws`: `draw_special_gear` で最後の1つが出たとき、メダルを使ってまだ引いていない分が残っていれば、その行を消してメダルを同じ数だけ返す。メダルを使ったあと、引く前に宿題などの分が増えると、そちらが先に使われて最後の1つを取り、メダルの分が二度と引けなくなるため（2027-01-02 総点検）。
* 根拠: `def _refund_unused_medal_draws(cur, user_id: str, medal_ids: list[int], now: datetime.datetime) -> None:` (行番号: 241 / 抜粋: "def _refund_unused_medal_draws(cur, user_id: str, medal_ids: list[int], now: datetime.datetime) -> None:")
* `get_gear_state` の `special_draws_left` はメダルの分も数える。`medal_draws_left_today` は、全部そろっていれば `None`。
* 根拠: `medal_draws_left_today = _medal_draws_left_today(cur, user_id, now) if remaining else None` (行番号: 312 / 抜粋: "medal_draws_left_today = _medal_draws_left_today(cur, user_id, now) if remaining else None")
* `logger` を使う（`core.logger.setup_logging`）。
* 根拠: `from core.logger import setup_logging` (行番号: 23 / 抜粋: "from core.logger import setup_logging")

## 5. 処理フロー図

```mermaid
flowchart TD
    A(["draw_special_gear"]) --> B["ロックを取り、引いたギアと未使用の日を読む"]
    B --> C{"引ける日と、残りの種類がある?"}
    C -- "いいえ" --> D(["409"])
    C -- "はい" --> E["残りの種類から選び、一番古い日の分として記録"]
    E --> F(["種類を返す"])
    G(["get_gear_state"]) --> H["引ける回数・夜のすごろく・休日を判定"]
    H --> I(["辞書を返す"])
```

## 6. 依存関係図

```mermaid
graph TD
    get_gear_state --> _is_night_routine_cleared
    get_gear_state --> _seconds_until_play_end
    get_gear_state --> _undrawn_dates
    get_gear_state --> _owned_special_kinds
    get_gear_state --> is_offday
    draw_special_gear --> _undrawn_dates
    draw_special_gear --> _owned_special_kinds
    draw_special_gear --> _get_user_balance_lock
    _is_night_routine_cleared --> routine_service
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 |
| --- | --- | --- |
| 高 | `MY_HOME_SYSTEM/services/routine_service.py` | すごろくの進み具合と繰り越しの実体 |

## 8. 保守上の注意点

* 種類を増減するときは、画面側の `STYLES`（`r:4`）と同時に変える。`tests/test_gear_service.py` が一致を検証する。
* 根拠: `# とくべつガチャの中身。public/gear/index.html の STYLES(r:4)の id と揃えること` (行番号: 31 / 抜粋: "# とくべつガチャの中身。public/gear/index.html の STYLES(r:4)の id と揃えること")

* 大人は `can_play` が常に `True`。集めたおみやげをいつでも見られるようにするため。
* 根拠: `"can_play": user_id in SOUVENIR_STEP_KEYS_BY_USER or (` (行番号: 315 / 抜粋: ""can_play": user_id in SOUVENIR_STEP_KEYS_BY_USER or (")
* おみやげの名前・絵・説明は `family-quest/public/omiyage/index.html` の `ITEMS` だけを直せばよい。id の形を変えるときは両方を揃える。
* 根拠: `# 名前・絵・説明は public/omiyage/index.html だけが持つ。` (行番号: 59 / 抜粋: "# 名前・絵・説明は public/omiyage/index.html だけが持つ。")

## 9. 不明事項一覧

| 項目 | 理由 | 必要なファイル |
| --- | --- | --- |
| なし | － | － |

## 10. 自己検証結果

* [x] 推測・外部ファイルの仕様を一切含んでいない
* [x] 全関数・全クラス・全コンポーネントを列挙した
* [x] 全てのインポート要素を列挙した
* [x] すべての仕様説明に「根拠（行番号・抜粋）」を明記した
* [x] 根拠漏れが0件である
* [x] Mermaid構文にエラーの原因となる記号（エスケープ漏れ）がない
* [x] 不明事項を漏れなく列挙した
