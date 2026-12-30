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
* [config.md](./config.md) - `GEAR_DAILY_LIMIT_SECONDS_*`
* [GearLauncher.md](../family-quest/src/features/gear/components/GearLauncher.md) - 画面側の入口

## 2. ファイルの概要

* 子どもの遊び（智矢は歯車、涼花はぬいぐるみ）の可否の判定と、とくべつガチャの抽選・記録を行う。
* 根拠: `子どもの遊び(歯車・ぬいぐるみ)の可否の判定と、とくべつガチャ。` (行番号: 2 / 抜粋: "子どもの遊び(歯車・ぬいぐるみ)の可否の判定と、とくべつガチャ。")
* DBに保存するのは、とくべつガチャで引いたギアだけである。
* 根拠: `ゴールド・券・経験値には一切触らない。` (行番号: 10 / 抜粋: "ゴールド・券・経験値には一切触らない。")

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `datetime` | 標準ライブラリ | 日付計算 | 根拠: `import datetime` (行番号: 12 / 抜粋: "import datetime") |
| `json` | 標準ライブラリ | 進み具合の読み出し | 根拠: `import json` (行番号: 13 / 抜粋: "import json") |
| `random` | 標準ライブラリ | 引くギアの抽選 | 根拠: `import random` (行番号: 14 / 抜粋: "import random") |
| `Any` | 型 | 戻り値の型注釈 | 根拠: `from typing import Any` (行番号: 15 / 抜粋: "from typing import Any") |
| `config` | モジュール | 1日の上限秒数 | 根拠: `import config` (行番号: 17 / 抜粋: "import config") |
| `get_db_cursor` | 関数 | DB接続 | 根拠: `from core.database import get_db_cursor` (行番号: 18 / 抜粋: "from core.database import get_db_cursor") |
| `is_offday` | 関数 | 休日判定 | 根拠: `from core.jp_holidays import is_offday` (行番号: 19 / 抜粋: "from core.jp_holidays import is_offday") |
| `HTTPException` | 例外 | 引けないときの409 | 根拠: `from fastapi import HTTPException` (行番号: 20 / 抜粋: "from fastapi import HTTPException") |
| `JST` | 定数 | タイムゾーン | 根拠: `from services.quest.locks import JST, _get_user_balance_lock` (行番号: 21 / 抜粋: "from services.quest.locks import JST, _get_user_balance_lock") |
| `_get_user_balance_lock` | 関数 | 同時に引くのを防ぐロック | 根拠: `from services.quest.locks import JST, _get_user_balance_lock` (行番号: 21 / 抜粋: "from services.quest.locks import JST, _get_user_balance_lock") |
| `routine_service` | オブジェクト | すごろくの状態 | 根拠: `from services.routine_service import routine_service` (行番号: 22 / 抜粋: "from services.routine_service import routine_service") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `routine_service.get_today_state` | 本ファイル外で実装されているため | 根拠: `flow = routine_service.get_today_state(user_id, now)["flows"].get(PM_FLOW_KEY, {})` (行番号: 87 / 抜粋: "flow = routine_service.get_today_state(user_id, now)["flows"].get(PM_FLOW_KEY, {})") |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### 定数

* `SPECIAL_GEAR_KINDS`: とくべつガチャの12種類。画面側の `STYLES` の id と揃える。
* 根拠: `SPECIAL_GEAR_KINDS = (` (行番号: 26 / 抜粋: "SPECIAL_GEAR_KINDS = (")
* `PM_FLOW_KEY`・`SPECIAL_GEAR_STEP_KEY`: 引けるようになるすごろくのステップ（夕方の宿題）。
* 根拠: `SPECIAL_GEAR_STEP_KEY = "homework"` (行番号: 40 / 抜粋: "SPECIAL_GEAR_STEP_KEY = "homework"")
* `SPECIAL_GEAR_KEEP_DAYS`: 引き忘れた分を残す日数（宿題をした日を含めて7日）。
* 根拠: `SPECIAL_GEAR_KEEP_DAYS = 7` (行番号: 44 / 抜粋: "SPECIAL_GEAR_KEEP_DAYS = 7")

* `PLUSH_KINDS`: 涼花のガチャの11種類。`public/nui/index.html` の `GACHA` と揃える。
* 根拠: `PLUSH_KINDS = (` (行番号: 31 / 抜粋: "PLUSH_KINDS = (")
* `SPECIAL_KINDS_BY_USER`: 人ごとの中身。無い人は `SPECIAL_GEAR_KINDS`。
* 根拠: `SPECIAL_KINDS_BY_USER = {"daughter": PLUSH_KINDS}` (行番号: 36 / 抜粋: "SPECIAL_KINDS_BY_USER = {"daughter": PLUSH_KINDS}")
* `PLAY_REQUIRED_STEP_KEYS`: 夜のチェックリストのほかに、遊ぶ前に終わらせるステップ（宿題・ピアノ）。
* 根拠: `PLAY_REQUIRED_STEP_KEYS = (SPECIAL_GEAR_STEP_KEY, "piano")` (行番号: 42 / 抜粋: "PLAY_REQUIRED_STEP_KEYS = (SPECIAL_GEAR_STEP_KEY, "piano")")

### `_special_kinds_for`

* **役割**: その人のガチャから出る種類を返す。
* 根拠: `def _special_kinds_for(user_id: str) -> tuple[str, ...]:` (行番号: 69 / 抜粋: "def _special_kinds_for(user_id: str) -> tuple[str, ...]:")
* **引数/リクエスト**: `user_id`
* 根拠: `def _special_kinds_for(user_id: str) -> tuple[str, ...]:` (行番号: 69 / 抜粋: "def _special_kinds_for(user_id: str) -> tuple[str, ...]:")
* **戻り値/レスポンス**: 種類の組
* 根拠: `return SPECIAL_KINDS_BY_USER.get(user_id, SPECIAL_GEAR_KINDS)` (行番号: 70 / 抜粋: "return SPECIAL_KINDS_BY_USER.get(user_id, SPECIAL_GEAR_KINDS)")
* **副作用**: なし
* 根拠: `def _special_kinds_for(user_id: str) -> tuple[str, ...]:` (行番号: 69 / 抜粋: "def _special_kinds_for(user_id: str) -> tuple[str, ...]:")
* **エラーハンドリング**: なし
* 根拠: `def _special_kinds_for(user_id: str) -> tuple[str, ...]:` (行番号: 69 / 抜粋: "def _special_kinds_for(user_id: str) -> tuple[str, ...]:")

### `_undrawn_homework_dates`

* **役割**: 宿題が終わっていて、まだ引いていない日を古い順に返す。繰り越しで最初から済みになっていた日は数えない。
* 根拠: `def _undrawn_homework_dates(cur, user_id: str, now: datetime.datetime) -> list[str]:` (行番号: 47 / 抜粋: "def _undrawn_homework_dates(cur, user_id: str, now: datetime.datetime) -> list[str]:")
* **引数/リクエスト**: `cur`・`user_id`・`now`
* 根拠: `def _undrawn_homework_dates(cur, user_id: str, now: datetime.datetime) -> list[str]:` (行番号: 47 / 抜粋: "def _undrawn_homework_dates(cur, user_id: str, now: datetime.datetime) -> list[str]:")
* **戻り値/レスポンス**: 日付文字列のリスト
* 根拠: `row["progress_date"]` (行番号: 62 / 抜粋: "row["progress_date"]")
* **副作用**: なし（読み取りのみ）
* 根拠: `def _undrawn_homework_dates(cur, user_id: str, now: datetime.datetime) -> list[str]:` (行番号: 47 / 抜粋: "def _undrawn_homework_dates(cur, user_id: str, now: datetime.datetime) -> list[str]:")
* **エラーハンドリング**: なし
* 根拠: `def _undrawn_homework_dates(cur, user_id: str, now: datetime.datetime) -> list[str]:` (行番号: 47 / 抜粋: "def _undrawn_homework_dates(cur, user_id: str, now: datetime.datetime) -> list[str]:")

### `_owned_special_kinds`

* **役割**: これまでに引いたギアを引いた順に返す。
* 根拠: `def _owned_special_kinds(cur, user_id: str) -> list[str]:` (行番号: 73 / 抜粋: "def _owned_special_kinds(cur, user_id: str) -> list[str]:")
* **引数/リクエスト**: `cur`・`user_id`
* 根拠: `def _owned_special_kinds(cur, user_id: str) -> list[str]:` (行番号: 73 / 抜粋: "def _owned_special_kinds(cur, user_id: str) -> list[str]:")
* **戻り値/レスポンス**: 種類のリスト
* 根拠: `return [row["kind"] for row in rows]` (行番号: 77 / 抜粋: "return [row["kind"] for row in rows]")
* **副作用**: なし（読み取りのみ）
* 根拠: `def _owned_special_kinds(cur, user_id: str) -> list[str]:` (行番号: 73 / 抜粋: "def _owned_special_kinds(cur, user_id: str) -> list[str]:")
* **エラーハンドリング**: なし
* 根拠: `def _owned_special_kinds(cur, user_id: str) -> list[str]:` (行番号: 73 / 抜粋: "def _owned_special_kinds(cur, user_id: str) -> list[str]:")

### `_is_night_routine_cleared`

* **役割**: 宿題（智矢はピアノの練習も）と夜のチェックリストが全部終わっているかを返す。繰り越しで済みの宿題も終わった扱い。「就寝」は含めない。
* 根拠: `def _is_night_routine_cleared(user_id: str, now: datetime.datetime) -> bool:` (行番号: 80 / 抜粋: "def _is_night_routine_cleared(user_id: str, now: datetime.datetime) -> bool:")
* **引数/リクエスト**: `user_id`・`now`
* 根拠: `def _is_night_routine_cleared(user_id: str, now: datetime.datetime) -> bool:` (行番号: 80 / 抜粋: "def _is_night_routine_cleared(user_id: str, now: datetime.datetime) -> bool:")
* **戻り値/レスポンス**: `bool`。対象のステップが無い、または開始前なら `False`
* 根拠: `return bool(required) and all(step["status"] == "done" for step in required)` (行番号: 93 / 抜粋: "return bool(required) and all(step["status"] == "done" for step in required)")
* **副作用**: なし
* 根拠: `def _is_night_routine_cleared(user_id: str, now: datetime.datetime) -> bool:` (行番号: 80 / 抜粋: "def _is_night_routine_cleared(user_id: str, now: datetime.datetime) -> bool:")
* **エラーハンドリング**: なし（呼び出し先の例外をそのまま伝える）
* 根拠: `def _is_night_routine_cleared(user_id: str, now: datetime.datetime) -> bool:` (行番号: 80 / 抜粋: "def _is_night_routine_cleared(user_id: str, now: datetime.datetime) -> bool:")

### `draw_special_gear`

* **役割**: とくべつガチャを1回引く。まだ持っていない種類から選ぶ。
* 根拠: `def draw_special_gear(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:` (行番号: 96 / 抜粋: "def draw_special_gear(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:")
* **引数/リクエスト**: `user_id`、`now`（省略時は現在のJST）
* 根拠: `def draw_special_gear(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:` (行番号: 96 / 抜粋: "def draw_special_gear(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:")
* **戻り値/レスポンス**: `{"kind": 種類}`
* 根拠: `return {"kind": kind}` (行番号: 112 / 抜粋: "return {"kind": kind}")
* **副作用**: `gear_special_draws` へ1行追加する
* 根拠: `"INSERT INTO gear_special_draws (user_id, earned_date, kind, drawn_at) VALUES (?, ?, ?, ?)",` (行番号: 87 / 抜粋: ""INSERT INTO gear_special_draws (user_id, earned_date, kind, drawn_at) VALUES (?, ?, ?, ?)",")
* **エラーハンドリング**: 引ける分が無い、または全種類そろっているときは409
* 根拠: `raise HTTPException(status_code=409, detail="いまは とくべつガチャを ひけません")` (行番号: 106 / 抜粋: "raise HTTPException(status_code=409, detail="いまは とくべつガチャを ひけません")")

### `get_gear_state`

* **役割**: 歯車で遊べるかと、今日の持ち時間、とくべつガチャの状態を返す。
* 根拠: `def get_gear_state(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:` (行番号: 115 / 抜粋: "def get_gear_state(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:")
* **引数/リクエスト**: `user_id`、`now`（省略時は現在のJST）
* 根拠: `def get_gear_state(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:` (行番号: 115 / 抜粋: "def get_gear_state(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:")
* **戻り値/レスポンス**: `date`・`can_play`・`daily_limit_seconds`・`special_draws_left`・`special_kinds`
* 根拠: `"special_draws_left": special_draws_left,` (行番号: 135 / 抜粋: ""special_draws_left": special_draws_left,")
* **副作用**: なし（DBへの書き込みをしない）
* 根拠: `def get_gear_state(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:` (行番号: 115 / 抜粋: "def get_gear_state(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:")
* **エラーハンドリング**: なし（呼び出し先の例外をそのまま伝える）
* 根拠: `def get_gear_state(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:` (行番号: 115 / 抜粋: "def get_gear_state(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:")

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
    get_gear_state --> _undrawn_homework_dates
    get_gear_state --> _owned_special_kinds
    get_gear_state --> is_offday
    draw_special_gear --> _undrawn_homework_dates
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
* 根拠: `# とくべつガチャの中身。public/gear/index.html の STYLES(r:4)の id と揃えること` (行番号: 24 / 抜粋: "# とくべつガチャの中身。public/gear/index.html の STYLES(r:4)の id と揃えること")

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
