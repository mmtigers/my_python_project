## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `event_data.py` |
| 言語 | Python |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |
| 解析基準コミット | 新規作成(2027-01-02、季節イベントの期間限定クエスト) |

## 関連ドキュメント

* [quest_data.md](./quest_data.md) - `QUESTS.extend(event_data.build_event_quests())`で本ファイルのクエストを`QUESTS`の末尾に足す呼び出し元
* [quest_quest_service.md](./quest_quest_service.md) - `_is_quest_currently_active`が`'MM-DD'`の期間を「毎年のその期間」として判定し、`is_within_reset_period`の`'monthly'`が1イベント1回を保証する
* [quest_master_sync_marker.md](./quest_master_sync_marker.md) - `MASTER_SOURCE_FILENAMES`に本ファイルを含め、変わったら`sync_strict.py --if-stale`で同期させる
* [quest.md](./quest.md) - 組み立てたクエストを検証する`MasterQuest`

## 2. ファイルの概要

ファミクエの季節イベント(期間限定クエスト)の年間カレンダーを持つ定数モジュールで、アイデア「自動運営されるファミクエ」の最初の版である。毎月ひとつ季節のイベントが自動で始まり、期間が過ぎると自動で消える。イベントの期間は毎年くり返す`'MM-DD'`で持つため、だれかが毎月クエストを書き足さなくても、年や月が変わるたびに同期し直す必要もない。

各イベントは、智矢(`son`)・涼花(`daughter`)・ふたりいっしょ(`siblings`)の3つまでのクエストを持つ。`build_event_quests()`が`quest_data.QUESTS`と同じ形の辞書(`type='limited'`・`reset_period='monthly'`)に組み立てる。`reset_period='monthly'`で1イベント1回にしているため、期間は1つの月の中に収める決まりがある。

アイデアの「実現の障壁」だった「報酬が膨らむ」ことへの備えとして、1クエストのゴールドの上限(`EVENT_QUEST_GOLD_MAX`)と、1人が1回のイベントで得るゴールドの上限(`EVENT_GOLD_BUDGET_PER_CHILD`、`siblings`の分は2人ともに数える)を持つ。決まりを破るイベントは`build_event_quests()`が丸ごと外してERRORログを出し、ほかのクエストの同期は止めない。
根拠: [モジュールdocstring] (行番号: 1-32 / 抜粋: "毎月ひとつ季節のイベントが自動で始まり、期間が過ぎると自動で消える。")

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `logging` | 標準 | 外したイベントのERRORログ | 根拠: [インポート宣言] (行番号: 36 / 抜粋: "import logging") |
| `typing` | 標準 | 型ヒントと`TypedDict` | 根拠: [インポート宣言] (行番号: 37 / 抜粋: "from typing import Any, Dict, List, Optional, TypedDict") |

### ブラックボックスとなる外部要素

該当なし(標準ライブラリのみに依存する)。

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `EVENT_QUEST_ID_BASE` / `EVENT_QUEST_GOLD_MAX` / `EVENT_GOLD_BUDGET_PER_CHILD`

* **役割**: クエストIDの起点(8000)、1クエストのゴールドの上限(150)、1人が1回のイベントで得るゴールドの上限(250)。IDは`EVENT_QUEST_ID_BASE + イベント番号 * 10 + 枠`(枠: 1=son、2=daughter、3=siblings)で決まり、年をまたいでも変わらない。
* 根拠: `EVENT_QUEST_ID_BASE = 8000` (行番号: 42) / `EVENT_QUEST_GOLD_MAX = 150` (行番号: 45) / `EVENT_GOLD_BUDGET_PER_CHILD = 250` (行番号: 46)

### `_SLOTS` / `_BUDGET_SHARES`

* **役割**: 枠ごとのIDの末尾と`target_user`、および予算に数える子ども。`siblings`はどちらかが報告すると2人とも報酬を受け取るため、`son`と`daughter`の両方に数える。
* 根拠: `_SLOTS = {` (行番号: 49) / `_BUDGET_SHARES = {` (行番号: 55)

### `EventQuest` / `SeasonalEvent`

* **役割**: 1クエスト(`title`・`desc`・`icon`・`exp`・`gold`)と、1イベント(`no`・`name`・`icon`・`start`・`end`と各枠のクエスト)の型。`no`はクエストIDの元になるため、決めたら変えない。
* 根拠: `class EventQuest(TypedDict):` (行番号: 62) / `class SeasonalEvent(TypedDict, total=False):` (行番号: 70)

### `SEASONAL_EVENTS`

* **役割**: 1月〜12月の12イベント(おしょうがつ・せつぶん・ひなまつり・はるのおさんぽ・こどもの日・つゆ・たなばた・なつやすみ・おつきみ・ハロウィン・あきのたからさがし・おおそうじとクリスマス)。どのクエストもゴールド100・経験値50で、1人が1回のイベントで得るゴールドは200(自分の分100 + ふたりいっしょの分100)。涼花にも出る言葉はひらがなにしている。
* 根拠: `SEASONAL_EVENTS: List[SeasonalEvent] = [` (行番号: 88)

### `_parse_mmdd(value)`

* **役割**: `'MM-DD'`を`(月, 日)`にする。形が違う、またはありえない日付なら`None`。2月29日は毎年は来ないため受け付けない。
* 根拠: `def _parse_mmdd(value: Any) -> Optional[tuple[int, int]]:` (行番号: 164)

### `validate_event(event)`

* **役割**: 1イベントが決まり(番号が1〜99、期間が`'MM-DD'`で1つの月に収まる、ゴールドが上限以内、`title`と`icon`がある、1人分の合計が予算以内、クエストが1つ以上)を守っているかを調べ、守れていない点を文の一覧で返す。空なら問題なし。
* 根拠: `def validate_event(event: SeasonalEvent) -> List[str]:` (行番号: 181)

### `build_event_quests(events=None)`

* **役割**: イベントの一覧(省略時は`SEASONAL_EVENTS`)から、`quest_data.QUESTS`と同じ形のクエストの一覧を作る。決まりを破るイベントと、番号が重なる2つ目以降のイベントは丸ごと外してERRORログを出す。各クエストは`type='limited'`・`category='event'`・`reset_period='monthly'`・`start_date`/`end_date`にイベントの`'MM-DD'`を持ち、説明文の頭にイベントのアイコンと名前が付く。
* **副作用**: 外したイベントがあればERRORログ。
* **エラーハンドリング**: 例外は出さない(ほかのクエストの同期を止めないため)。
* 根拠: `def build_event_quests(events: Optional[List[SeasonalEvent]] = None) -> List[Dict[str, Any]]:` (行番号: 223)

## 5. 処理フロー図

```mermaid
flowchart TD
    A["SEASONAL_EVENTS"] --> B["build_event_quests"]
    B --> C{"validate_event と番号の重なり"}
    C -- "問題あり" --> D["イベントを外してERRORログ"]
    C -- "問題なし" --> E["枠ごとに limited クエストを作る"]
    E --> F["quest_data.QUESTS の末尾に足す"]
    F --> G["sync_master_data で quest_master へ"]
    G --> H["_is_quest_currently_active が MM-DD の期間だけ出す"]
```

## 8. 保守上の注意点

* イベントの`no`と枠はクエストIDになる。変えると別のクエストとして同期され、前のIDは`quest_master`から消える(`quest_history`は残る)。
* 期間を月をまたがせると、`reset_period='monthly'`のため後ろの月でもう一度完了できてしまう。`validate_event`とテストがこれを止める。
* 報酬の上限を上げるときは、`tests/test_event_data.py`のYouTube 60分券との比較も見直す。

## 10. 自己検証結果

* [x] 完了: 推測・外部ファイルの仕様を一切含んでいない
* [x] 完了: 全関数・全クラス・全コンポーネントを列挙した
* [x] 完了: 全てのインポート要素を列挙した
* [x] 完了: すべての仕様説明に「根拠（行番号・抜粋）」を明記した
* [x] 完了: 根拠漏れが0件である
* [x] 完了: Mermaid構文にエラーの原因となる記号（エスケープ漏れ）がない
* [x] 完了: 不明事項を漏れなく列挙した
