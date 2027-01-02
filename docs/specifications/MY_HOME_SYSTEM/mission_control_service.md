## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `services/mission_control_service.py` |
| 言語 | Python |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [mission_control_router.md](./mission_control_router.md) - 画面(`/dashboard/mission`)と材料のAPIを提供する呼び出し元
* [weather_history_service.md](./weather_history_service.md) - WMO weather code の日本語化(`describe_weather_code`)を借りる
* [config.md](./config.md) - `FAMILY_SETTINGS["members"]`(係の担当の候補)・`WEATHER_LOCATION_NAME`/`WEATHER_LATITUDE`/`WEATHER_LONGITUDE`(「おうち」の地点)

## 2. ファイルの概要

家族ミッションコントロール(おでかけの前に、係ごとに Go/No-Go を決める画面)の材料を作るモジュール。宇宙管制の Go/No-Go 判定を家族のおでかけに使い、子どもに天気係・持ち物係を任せる。係の定義・行き先の地名検索・出発日の天気の目安だけを持ち、**DB・ファイル・通知には一切触れない**。チェックの進み具合・担当・ミッションの記録は、使う端末のブラウザ(`localStorage`)だけに残る。
* 根拠: `def get_weather(day: date, dest: dict[str, Any] | None = None, today: date | None = None) -> dict[str, Any]:` (行番号: 346)

## 3. 外部依存関係

| 名称 | 種類 | 用途 |
| --- | --- | --- |
| `requests` | 外部ライブラリ | Open-Meteo の予報API(`FORECAST_URL`)と地名検索API(`GEOCODING_URL`)。キー不要 |
| `threading`・`time` | 標準ライブラリ | 取得結果のメモリ内キャッシュ(錠つき) |

## 4. 主要要素の定義

* `Console`(frozen dataclass): `console_id`・`emoji`・`name`(ひらがな中心)・`mission`(この係が見ること)・`items`(最初から入れておくチェック項目)・`for_kids`(子ども向けか)。
* `CONSOLES`: 並び順どおりに `weather`(てんき係)・`bags`(もちもの係)・`health`(げんき係)・`house`(おうち係)・`route`(ルート係)。子どもに任せる2つが先。
* `consoles_payload()`・`members()`・`weather_rules()`: 画面に渡す係の一覧・家族の名前(空白の名前は除く)・天気の目安の基準。
* `search_places(query)`: 空・`MAX_PLACE_QUERY_LEN`(40字)超は `[]`(外部に取りに行かない)。取得失敗は `None`。成功は `parse_places` の結果を1日キャッシュ。 根拠: 行番号 170
* `parse_places(payload)`: `results` を `{name, area, lat, lon}` に。`area` は `admin1`(無ければ国名)。名前が空・座標が数値でない/範囲外の候補は捨て、最大 `MAX_PLACES`(5)件。
* `parse_day(payload, day)`: 予報の `daily` から `day` の `{code, max_c, min_c, pop, wind_ms}` を取り出す。その日が無ければ `None`。欠損・非数値は `None`。
* `judge_day(day)`: 天気係向けの目安。`level` は `go`・`go_with`(持ち物を足して出発)・`hold`(大人と相談)。雷雨・強い雪(`HOLD_WEATHER_CODES`)か最大風速 `HOLD_WIND_MS`(15m/s)以上で `hold`。降水確率 `UMBRELLA_POP`(50%)以上・雪・最高 `HOT_MAX_C`(30℃)以上・最低 `COLD_MIN_C`(3℃)以下で `go_with`(`hold` は上書きしない)。`advice`(子どもが読める文)と `extra_items`(もちもの係に足すもの。重複なし)、`emoji`・`label` を付ける。 根拠: 行番号 257
* `forecast_status(day, today)`: `past`(過ぎた日)・`too_far`(今日を含めて `FORECAST_DAYS`=16日より先)・`ok`。
* `get_weather(day, dest, today)`: 「おうち」(`config.WEATHER_*`)と、`dest`(`{name, lat, lon}`。座標が不正なら無視)があれば「いきさき」の目安を返す。`ok` 以外の日は外部に取りに行かない。取得失敗・その日が応答に無いときは `status: "error"`。同じ地点・日付は30分キャッシュ。

## 5. 保守上の注意点

* 天気の目安は判断の材料で、決めるのは係と大人。基準を変えたら、画面の説明(`weather_rules` から作る)とテスト(`tests/test_mission_control.py`)が追従する。
* 外部通信の失敗は例外にしない(画面に「天気が取れない」と出すため)。
* キャッシュは単一プロセス前提のメモリ内。件数が `_CACHE_MAX_ENTRIES`(200)に達したら一度空にする。
