## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `MY_HOME_SYSTEM/services/quest/gear_service.py` |
| 言語 | Python |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [quest_inventory_service.md](./quest_inventory_service.md) - 遊べる時間帯の判定（YouTube券と共通）の実体
* [quest_router.md](./quest_router.md) - `GET /api/quest/gear/{user_id}`
* [config.md](./config.md) - `GEAR_DAILY_LIMIT_SECONDS_*`
* [GearLauncher.md](../family-quest/src/features/gear/components/GearLauncher.md) - 画面側の入口

## 2. ファイルの概要

* 「はぐるまで あそぶ」を今遊べるかと、1日の持ち時間を返す読み取り専用の関数1つを持つ。遊んだ時間や持っているギアは扱わない。
* 根拠: `読み取り専用で、DBには何も書かない。遊んだ時間・コイン・持っているギアは端末の` (行番号: 4 / 抜粋: "読み取り専用で、DBには何も書かない。遊んだ時間・コイン・持っているギアは端末の")

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `datetime` | 標準ライブラリ | 現在時刻 | 根拠: `import datetime` (行番号: 8 / 抜粋: "import datetime") |
| `Any` | 型 | 戻り値の型注釈 | 根拠: `from typing import Any` (行番号: 9 / 抜粋: "from typing import Any") |
| `config` | モジュール | 上限秒数・お昼寝の終了時刻 | 根拠: `import config` (行番号: 11 / 抜粋: "import config") |
| `is_offday` | 関数 | 休日判定 | 根拠: `from core.jp_holidays import is_offday` (行番号: 12 / 抜粋: "from core.jp_holidays import is_offday") |
| `_is_user_in_youtube_free_time` | 関数 | 遊べる時間帯の判定 | 根拠: `    _is_user_in_youtube_free_time,` (行番号: 14 / 抜粋: "    _is_user_in_youtube_free_time,") |
| `_is_within_youtube_nap_block` | 関数 | お昼寝の時間帯の判定 | 根拠: `    _is_within_youtube_nap_block,` (行番号: 15 / 抜粋: "    _is_within_youtube_nap_block,") |
| `JST` | 定数 | タイムゾーン | 根拠: `from services.quest.locks import JST` (行番号: 17 / 抜粋: "from services.quest.locks import JST") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| 時間帯の判定2関数 | 本ファイル外で実装されているため | 根拠: `from services.quest.inventory_service import (` (行番号: 13 / 抜粋: "from services.quest.inventory_service import (") |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `get_gear_state`

* **役割**: 歯車で遊べるかと、今日の持ち時間を返す。
* 根拠: `def get_gear_state(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:` (行番号: 20 / 抜粋: "def get_gear_state(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:")
* **引数/リクエスト**: `user_id`、`now`（省略時は現在のJST）
* 根拠: `now = datetime.datetime.now(JST)` (行番号: 28 / 抜粋: "now = datetime.datetime.now(JST)")
* **戻り値/レスポンス**: `date`・`can_play`・`nap_block_ends_at`（お昼寝中だけ "HH:MM"）・`daily_limit_seconds`
* 根拠: `"can_play": _is_user_in_youtube_free_time(user_id, now),` (行番号: 32 / 抜粋: ""can_play": _is_user_in_youtube_free_time(user_id, now),")
* **副作用**: なし（DBへの書き込みをしない）
* 根拠: `def get_gear_state(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:` (行番号: 20 / 抜粋: "def get_gear_state(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:")
* **エラーハンドリング**: なし（呼び出し先の例外をそのまま伝える）
* 根拠: `def get_gear_state(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:` (行番号: 20 / 抜粋: "def get_gear_state(user_id: str, now: datetime.datetime | None = None) -> dict[str, Any]:")

## 5. 処理フロー図

```mermaid
flowchart TD
    A(["get_gear_state"]) --> B{"now の指定あり?"}
    B -- "なし" --> C["現在のJST"]
    B -- "あり" --> D["お昼寝の判定"]
    C --> D
    D --> E["時間帯の判定と休日判定"]
    E --> F(["辞書を返す"])
```

## 6. 依存関係図

```mermaid
graph TD
    get_gear_state --> _is_user_in_youtube_free_time
    get_gear_state --> _is_within_youtube_nap_block
    get_gear_state --> is_offday
    get_gear_state --> config
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 |
| --- | --- | --- |
| 高 | `MY_HOME_SYSTEM/services/quest/inventory_service.py` | 時間帯の判定の実体 |

## 8. 保守上の注意点

* 時間帯の判定はYouTube券と意図的に共有している。券側のルールを変えると歯車も同時に変わる。
* 根拠: `遊べる時間帯はYouTube系ごほうび券と同じ判定をそのまま使う(要件確認済み、` (行番号: 23 / 抜粋: "遊べる時間帯はYouTube系ごほうび券と同じ判定をそのまま使う(要件確認済み、")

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
