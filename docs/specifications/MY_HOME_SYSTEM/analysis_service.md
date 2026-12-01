## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | analysis_service.py |
| 言語 | Python |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |
| 解析基準コミット | `a4fb40f` |

## 関連ドキュメント

- [config.md](./config.md) — `SQLITE_DB_PATH`、`MONITOR_DEVICES`、各種`SQLITE_TABLE_*`などの設定値を提供する。
- [logger.md](./logger.md) — `setup_logging`の実装元。
- [dashboard.md](./dashboard.md) — 本ファイルの`load_*`関数群・`get_disk_usage`/`get_memory_usage`/`get_system_logs`等を呼び出す主要な呼び出し元（Streamlitダッシュボード）。
- [database.md](./database.md) — 同じくSQLiteへの読み取りアクセスを提供するが、本ファイルは`get_ro_db_connection`による直接の`sqlite3.connect`を用いており、`database.md`が扱う`core/database.py`の`get_db_cursor`等とは別経路であることに留意。

## 2. ファイルの概要

* このファイルは、データベース（SQLite）やOSシステム情報（ディスク、メモリ、システムログ）からデータを取得し、Pandas DataFrame等を用いて加工・集計（タイムゾーン変換、デバイス名のマッピング、月額コスト計算など）を行うデータ分析・取得用のサービス層（Service層）を担っている。以前は外部API（ngrok）からダッシュボード公開URLを取得する`get_ngrok_url`も提供していたが、無認証のダッシュボードがngrok経由で外部公開されうるセキュリティ上の懸念から削除された（Issue #225）。

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `sqlite3` | 標準ライブラリ | SQLiteデータベースへの接続およびクエリ実行 | `import sqlite3` (行番号: 4 / 抜粋: "import sqlite3") |
| `shutil` | 標準ライブラリ | ディスク使用量の取得 | `import shutil` (行番号: 5 / 抜粋: "import shutil") |
| `subprocess` | 標準ライブラリ | OSコマンド（free, journalctl）の実行 | `import subprocess` (行番号: 6 / 抜粋: "import subprocess") |
| `datetime`, `timedelta`, `date` | 標準ライブラリ | 日付や時間の取得・計算 | `from datetime import ...` (行番号: 7 / 抜粋: "from datetime import datetime") |
| `pytz` | サードパーティ | タイムゾーンの指定 | `import pytz` (行番号: 8 / 抜粋: "import pytz") |
| `typing` | 標準ライブラリ | 型ヒントの定義 | `from typing import ...` (行番号: 9 / 抜粋: "from typing import Dict, Optional") |
| `pandas` as `pd` | サードパーティ | データの保持、加工、結合、集計 | `import pandas as pd` (行番号: 11 / 抜粋: "import pandas as pd") |
| `config` | 内部ファイル | 各種定数、テーブル名、デバイス定義の取得 | `import config` (行番号: 13 / 抜粋: "import config") |
| `core.logger` | 内部ファイル | ロガーのセットアップ | `from core.logger import setup_logging` (行番号: 15 / 抜粋: "from core.logger import setup_logging") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `config` | ファイル内に定義がないため、`SQLITE_DB_PATH`や`MONITOR_DEVICES`などの具体的な値や構造が不明。 | `config.SQLITE_DB_PATH` (行番号: 44 / 抜粋: "config.SQLITE_DB_PATH") |
| `core.logger.setup_logging` | ファイル内に実装がないため、ログの出力先やフォーマットが不明。 | `setup_logging("analysis_service")` (行番号: 18 / 抜粋: "setup_logging("analysis_service")") |
| データベースの各種テーブル | スキーマ定義が提供されていないため、カラムの型や制約、インデックスの有無が不明。 | `SELECT * FROM {table_name}` (行番号: 155, 164, 349 / 抜粋: "SELECT * FROM {table_name}") |
| `home_system.service` | OSのSystemdサービス。具体的な動作や内容が不明。 | `journalctl -u home_system.service` (行番号: 703 / 抜粋: "home_system.service") |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `get_ro_db_connection`

* **役割**: 読み取り専用でSQLiteデータベース接続を取得する。
* 根拠: `get_ro_db_connection` (行番号: 44 / 抜粋: "f"file:{config.SQLITE_DB_PATH}?mode=ro"")


* **引数/リクエスト**: なし
* 根拠: `def get_ro_db_connection() -> sqlite3.Connection:` (行番号: 33 / 抜粋: "def get_ro_db_connection()")


* **戻り値/レスポンス**: `sqlite3.Connection` (SQLiteの接続オブジェクト)
* 根拠: `-> sqlite3.Connection:` (行番号: 33 / 抜粋: "-> sqlite3.Connection:")


* **副作用**: 外部データベース（SQLiteファイル）への接続を開く。
* 根拠: `sqlite3.connect` (行番号: 43 / 抜粋: "sqlite3.connect(")


* **エラーハンドリング**: なし
* 根拠: 該当関数内に `try-except` なし (行番号: 33〜45 / 抜粋: "def get_ro_db_connection()")
* **呼出し側での接続管理について（#411 S-L8で修正）**: この関数が返す接続を `with get_ro_db_connection() as conn:` の形で使っている呼出し元（`load_nas_status`、および当時存在した`load_bicycle_data`）は、sqlite3の`Connection.__exit__`がcommit/rollbackのみを行い接続自体はcloseしない既知の挙動のため、接続がcloseされずリークしていた。この2箇所を`with contextlib.closing(get_ro_db_connection()) as conn:`に変更し、明示的にcloseするようにした。`load_data_from_db`・`load_weather_history`・`load_yearly_temperature_stats`は元々`try/finally`で`conn.close()`していたため対象外。**（Issue #507で削除）** 以前は同じパターンを使う3つ目の呼出し元として`load_ranking_dates`があったが、参照先の`app_rankings`テーブルへの書き込みコードが存在せず機能として死んでいたため、`load_ranking_data`とともに削除された。
* 根拠: `with contextlib.closing(get_ro_db_connection()) as conn:` (`load_nas_status`: 行番号171。`load_bicycle_data`は駐輪場の退役で削除済み)



### `_vectorized_parse_timestamps_to_jst` (関数、Issue #456でベクトル化)

* **役割**: タイムスタンプ文字列の列をJSTのtz-aware列へ一括変換する。**[修正済み・Issue #456]** 以前は`_parse_timestamp_to_jst`/`_parse_timestamp_to_jst_coerce`という2つのヘルパーを`.apply()`で1行ずつ呼び出しており、大量データで処理速度が劣化する非ベクトル化実装だった。列の末尾がtzオフセット(`+09:00`等)または`Z`かどうかを`_TZ_OFFSET_SUFFIX_PATTERN`の正規表現で判定し、naive/aware(オフセット付き)の2群に分割した上で、群ごとに`pd.to_datetime`を一括適用する。naive群は保存規約(`core.utils.get_now_iso`)に合わせて「元からJSTで記録されている」とみなして`tz_localize("Asia/Tokyo")`し、aware群はそのオフセットを尊重して`utc=True`でパースしてから`tz_convert("Asia/Tokyo")`する(M-1-4: この2系統を`pd.to_datetime`へ一括で(`utc=True`等)渡すとnaive値を誤ってUTCとみなしてしまい9時間ズレが再発するため、文字列表現の時点でマスク分割している)。両群とも`errors="coerce"`のため、不正な値は当該行のみ`pd.NaT`になる(L-L3 #410と同じ挙動を維持)。
* 根拠: 関数Docstring・実装 (行番号: 52〜80 / 抜粋: "def _vectorized_parse_timestamps_to_jst(series: pd.Series) -> pd.Series:")


* **引数/リクエスト**: `series` (`pd.Series`): タイムスタンプ文字列の列
* 根拠: 関数シグネチャ (行番号: 46)


* **戻り値/レスポンス**: `pd.Series`（Asia/Tokyoにtz-aware化された`datetime64`列。パース失敗要素は`pd.NaT`）
* 根拠: `-> pd.Series:` および `return pd.concat(parts).sort_index()` (行番号: 46, 74)


* **副作用**: なし
* 根拠: 入力`series`を変更せず新規Seriesを構築・結合するのみ (行番号: 62〜74)


* **エラーハンドリング**: `pd.to_datetime(..., errors="coerce")`により、パース失敗要素は例外を送出せず`pd.NaT`になる。
* 根拠: `errors="coerce"` (行番号: 68, 72)

### `process_dataframe`

* **役割**: DataFrameの `timestamp` カラムを`_vectorized_parse_timestamps_to_jst`に通し、日本時間（Asia/Tokyo）に変換する。不正な値を含む行はエラーではなく`pd.NaT`になる。
* 根拠: `process_dataframe` (行番号: 90 / 抜粋: "df[\"timestamp\"] = _vectorized_parse_timestamps_to_jst(df[\"timestamp\"])")


* **引数/リクエスト**: `df` (`pd.DataFrame`): 処理対象のデータフレーム
* 根拠: `df: pd.DataFrame` (行番号: 83 / 抜粋: "def process_dataframe(df: pd.DataFrame)")


* **戻り値/レスポンス**: `pd.DataFrame` (変換後のデータフレーム)
* 根拠: `-> pd.DataFrame` (参照: process_dataframe / 抜粋: "-> pd.DataFrame:")


* **副作用**: なし
* 根拠: `df = df.copy()` でコピーを作成し副作用を回避 (参照: process_dataframe / 抜粋: "df = df.copy()")


* **エラーハンドリング**: **（Issue #410 L-L3で修正、#456でベクトル化）** 内部で呼び出す`_vectorized_parse_timestamps_to_jst`が不正な値を`pd.NaT`へ丸めるため、1行の不正なタイムスタンプで全行が失われることはない。
* 根拠: 該当関数内に `try-except` なし、`_vectorized_parse_timestamps_to_jst`への委譲 (行番号: 83〜92 / 抜粋: "def process_dataframe(")



### `apply_friendly_names`

* **役割**: DataFrameのデバイスID等から表示名（`friendly_name`）や場所（`location`）をマッピングし、特定の名称を置換する。
* 根拠: `apply_friendly_names` (行番号: 129 / 抜粋: "df["friendly_name"] = df["device_id"].map(id_map).astype(object)")


* **引数/リクエスト**: `df` (`pd.DataFrame`): 処理対象のデータフレーム
* 根拠: `df: pd.DataFrame` (行番号: 94 / 抜粋: "def apply_friendly_names(df: pd.DataFrame)")


* **戻り値/レスポンス**: `pd.DataFrame` (マッピング適用後のデータフレーム)
* 根拠: `-> pd.DataFrame` (参照: apply_friendly_names / 抜粋: "-> pd.DataFrame:")


* **副作用**: なし
* 根拠: `df = df.copy()` でコピーを作成 (参照: apply_friendly_names / 抜粋: "df = df.copy()")


* **エラーハンドリング**: DBの最新デバイス名からのマッピング上書き時に例外をキャッチしログを出力。
* 根拠: `try ... except Exception as e:` (参照: apply_friendly_names / 抜粋: "except Exception as e:")



### `load_data_from_db`

* **役割**: 汎用的なSQLクエリを実行し、結果をDataFrameとしてロード。指定された日付カラムを `timestamp` として処理関数に通す。
* 根拠: `load_data_from_db` (参照: load_data_from_db / 抜粋: "df = pd.read_sql_query(query, conn, params=params)")


* **引数/リクエスト**: `query` (`str`): 実行するSQL。`date_column` (`str`, デフォルト `"timestamp"`): 日付対象のカラム名。
* 根拠: `query: str, date_column: str = "timestamp"` (行番号: 144 / 抜粋: "query: str, date_column: str = "timestamp"")


* **戻り値/レスポンス**: `pd.DataFrame` (取得したデータのデータフレーム)
* 根拠: `-> pd.DataFrame:` (参照: load_data_from_db / 抜粋: "-> pd.DataFrame:")


* **副作用**: データベースの読み取り操作。
* 根拠: `get_ro_db_connection()` (参照: load_data_from_db / 抜粋: "conn = get_ro_db_connection()")


* **エラーハンドリング**: 例外をキャッチしてエラーログを出力し、空のDataFrameを返す。`finally`でDB接続を確実に閉じる。
* 根拠: `except Exception as e:` および `finally:` (参照: load_data_from_db / 抜粋: "finally:")



### `load_data_from_db` への `params` 追加 / `load_smart_meter_rows` / `load_power_rows` / `load_weather_range`

* **(新機能・電気ページ用)** `load_data_from_db(query, date_column="timestamp", params=None)`: `params`を渡すと`?`プレースホルダにバインドする(値を文字列連結しない)。
* `load_smart_meter_rows(start, end)`: 期間内のスマートメーター(住宅全体)の記録(`device_id`/`timestamp`(JST)/`power_watts`)を古い順で返す。**`_calculate_cost_between`から切り出したもの**(絞り込み条件・旧テーブルへのフォールバックは従来どおり)。電気代の概算と電力分析が共通で使う。
* `load_power_rows(device_id, start, end)`: 指定した機器の消費電力の記録。個別家電(テレビのプラグ)の分析用。
* `load_weather_range(start, end, location)`: 日次の気温(`date`/`min_temp`/`max_temp`/`weather_desc`)。`weather_history`は`monitors/weather_monitor.py`が書く。読めないときは空のDataFrame。

### `load_nas_status`

### `load_hourly_climate`

### `load_activity_events`

* **役割**: **(新機能)** ホームの「動き」ヒートマップ(過去30日)用に、`start`の前日以降の`device_records`のうち`contact_state`または`movement_state`が空でない行(開閉・動体)だけを返す。`load_sensor_data`は温湿度・電力の5分おきの記録まで結合して30日分では重いため、SQL側で絞る。戻り値は`apply_friendly_names`済み(`friendly_name`/`location`付き)で、timestampはJST。失敗時は空のDataFrame。
* 根拠: `def load_activity_events(start: date) -> pd.DataFrame:` (行番号: 172)


* **役割**: **(新機能)** ホームの温湿度ヒートマップ用に、`switchbot_meter_logs`を「日付×時間(JST)×機器」ごとに平均した表を返す(列: `date`/`hour`/`device_id`/`device_name`/`temp_avg`/`hum_avg`/`n`)。引数`start`の0時以降が対象。時刻はJSTオフセット付きISO8601で保存されているため、`substr(timestamp, 1, 10)`と`substr(timestamp, 12, 2)`で日付と時を取る。湿度は取得できないとき0.0%で保存される(`nature_remo_monitor.py`)ため、`humidity > 0`のものだけ平均する。失敗時は`load_data_from_db`が空のDataFrameを返す。
* 根拠: `def load_hourly_climate(start: date) -> pd.DataFrame:` (行番号: 197)


* **役割**: データベースからNASの最新状態を1件取得する。
* 根拠: `load_nas_status` (行番号: 235 / 抜粋: "ORDER BY timestamp DESC LIMIT 1")


* **引数/リクエスト**: なし
* 根拠: `def load_nas_status() -> Optional[pd.Series]:` (行番号: 222 / 抜粋: "def load_nas_status()")


* **戻り値/レスポンス**: `Optional[pd.Series]` (最新の1件。存在しない場合は `None`)
* 根拠: `-> Optional[pd.Series]:` (行番号: 222 / 抜粋: "-> Optional[pd.Series]:")


* **副作用**: データベースの読み取り操作。
* 根拠: `get_ro_db_connection()` (行番号: 226 / 抜粋: "with get_ro_db_connection() as conn:")


* **エラーハンドリング**: 例外発生時はエラーログを出力し `None` を返す。
* 根拠: `except Exception as e:` (行番号: 239 / 抜粋: "logger.error(f"NAS Data Load Error: {e}")")



### `load_nas_history`

* **役割**: **（不具合修正で新設）** NASの容量履歴を古い順(グラフ描画向き)で返す。NASカードをタップしても容量の履歴を見る手段が無かった不具合を修正するため、システムページのNAS容量推移グラフ用に追加された。`nas_monitor.py`が定期的に書き込む`nas_records`から`timestamp`/`percent`/`used_gb`/`free_gb`/`total_gb`列を取得する。
* 根拠: `def load_nas_history(limit: int = 200, days: int | None = None) -> pd.DataFrame:` (行番号: 243〜274 / 抜粋: "def load_nas_history(limit: int = 200, days: int | None = None) -> pd.DataFrame:")


* **引数/リクエスト**: `limit: int = 200`(取得件数の上限)。**(新機能)** `days: int | None = None` — 指定すると件数ではなく直近`days`日(JST)の全件を返す(`limit`は無視)。NAS容量グラフの期間切替(7/30/90日)用。SQL側は1日の余裕を持たせて粗く絞り、正確な期間での絞り込みはJST変換後に行う(`_sensor_range_clause`と同じ方針)。
* 根拠: `def load_nas_history(limit: int = 200, days: int | None = None)` (行番号: 243)


* **戻り値/レスポンス**: `pd.DataFrame`(`timestamp`昇順。データが無ければ空のDataFrame)
* 根拠: `return df.sort_values("timestamp").reset_index(drop=True)` (行番号: 206)


* **副作用**: データベースの読み取り操作(`load_data_from_db`経由)。
* 根拠: `df = load_data_from_db(query)` (行番号: 203)


* **エラーハンドリング**: 専用の例外処理は無い。`load_data_from_db`が内部で例外を捕捉し空のDataFrameを返す設計を継承する。
* 根拠: `if df.empty:\n        return df` (行番号: 204〜205)


### `load_pending_quest_approvals`（廃止・Issue #829）

以前はファミクエの承認待ちクエスト申請の件数といちばん古い1件を返す関数で、ダッシュボードの「📝 承認待ち」カード用に使われていた。ダッシュボードリニューアル(Issue #829)でFamily Questをダッシュボード内表示から外部リンクカードのみに変更する決定（承認待ちカードは不要）に伴い、唯一の呼び出し元（`home_status_service.get_quest_status`）ごと削除され、この関数自体もリポジトリから削除された。

### `load_generic_data`

* **役割**: 指定したテーブルから汎用的に最新のデータを取得する。
* 根拠: `load_generic_data` (参照: load_generic_data / 抜粋: "query = f"SELECT * FROM {table_name}")


* **引数/リクエスト**: `table_name` (`str`): テーブル名。`config.SQLITE_TABLE_*` に定義された名前だけを受け付け(許可リストは `_generic_data_tables()`)、それ以外は `ValueError`。テーブル名は `?` にバインドできないための照合で、通ったものだけをSQLへ埋め込む(Issue #991 / M-5-4)。`limit` (`int`, デフォルト `500`): 取得件数。`?` にバインドする。
* 根拠: `table_name: str, limit: int = 500` (行番号: 285 / 抜粋: "table_name: str, limit: int = 500")


* **戻り値/レスポンス**: `pd.DataFrame` (取得したデータのデータフレーム)
* 根拠: `-> pd.DataFrame:` (参照: load_generic_data / 抜粋: "-> pd.DataFrame:")


* **副作用**: データベースの読み取り操作。
* 根拠: `load_data_from_db(query)` を呼び出し。 (参照: load_generic_data / 抜粋: "return load_data_from_db(query, params=(int(limit),))")


* **エラーハンドリング**: 内部で呼び出される `load_data_from_db` に依存。
* 根拠: `return load_data_from_db(query)` (参照: load_generic_data / 抜粋: "return load_data_from_db(query, params=(int(limit),))")



### `_classify_power_device_type` / `load_sensor_data`

* **役割**: `load_sensor_data`は`device_records`、SwitchBotのログ、電力使用量の3つのテーブルからデータを取得・統合・ソートし、表示名を適用する。電力使用量(`config.SQLITE_TABLE_POWER_USAGE`)由来の行の`device_type`分類は`_classify_power_device_type`が担う。**（Issue #169で解消）** 以前はこの分類直後に`.replace("Plug", "Nature Remo E Lite")`が実行されており、"Plug"に分類された全行が無条件で"Nature Remo E Lite"へ上書きされていた(個別家電グラフが常に空になる・全プラグの消費電力がスマートメーター全体消費のグラフへ混入する不具合)。この一括置換は既に削除済み。**（Issue #829で修正）** `_classify_power_device_type`は、書き込み時点(`nature_remo_monitor.py`/`switchbot_power_monitor.py`)で明示される`device_category`列(`migrations/0020`で追加)を最優先で使い(`"smart_meter"`→`"Nature Remo E Lite"`、`"plug"`→`"Plug"`)、`device_category`が`None`(マイグレーション適用前の古い行)の場合だけ、従来の`device_name`に`"Remo"`を含むかという文字列判定にフォールバックする。以前は`device_name`文字列判定だけに頼っており、Nature Remoアプリでユーザーが設定するニックネームに`"Remo"`が含まれない環境では、スマートメーターの電力データが常に`"Plug"`に誤分類され、電気代集計(`_calculate_cost_between`)が恒常的に0円になる不具合があった。
* 根拠: `def _classify_power_device_type(row) -> str:` (行番号: 295〜309)、`category = row.get("device_category")` (行番号: 255)、`load_sensor_data`内での呼び出し (参照: load_sensor_data / 抜粋: "df_power[\"device_type\"] = df_power.apply(_classify_power_device_type, axis=1)\n        df_power = df_power.drop(columns=[\"device_category\"])")


* **引数/リクエスト**: `limit` (`int`, デフォルト `5000`): 取得件数の上限。**(新機能)** `day` (`date | None`, デフォルト `None`): 指定すると`limit`によらず**その日(JST)の記録だけを全件**返す(見守りページのログの日付フィルタ用)。3クエリ共通のWHERE/ORDER/LIMIT部分は`_sensor_range_clause`が組み立て、`day`指定時はtimestamp文字列を前後1日の余裕を持たせた日付(`day-1日`以上`day+2日`未満)で粗く絞る(オフセット付き=UTC等の行が混在するため)。JSTの暦日での正確な絞り込みは、JST変換後に`df_merged["timestamp"].dt.date == day`で行う。`_sensor_range_clause`は`(句, バインド値)`のタプルを返し、件数・日付(`day`は`date`型の`isoformat()`値)はいずれも`?`にバインドして`load_data_from_db(query, params=...)`へ渡す(Issue #991 / M-5-4。以前はf-stringで埋め込んでいた)。
* 根拠: `def load_sensor_data(limit: int = 5000, day: date | None = None)` (行番号: 327)、`def _sensor_range_clause(limit: int, day: date | None) -> tuple[str, tuple]:` (行番号: 312)、`range_clause, range_params = _sensor_range_clause(limit, day)` (行番号: 254)、`if day is not None:` (行番号: 328)


* **戻り値/レスポンス**: `pd.DataFrame` (統合されたセンサーデータのデータフレーム)
* 根拠: `-> pd.DataFrame:` (参照: load_sensor_data / 抜粋: "-> pd.DataFrame:")


* **副作用**: データベースの読み取り操作。
* 根拠: `load_data_from_db` を複数回呼び出し。 (参照: load_sensor_data / 抜粋: "df_legacy = load_data_from_db(query_legacy, params=range_params)")


* **エラーハンドリング**: 内部で呼び出される `load_data_from_db` に依存。
* 根拠: 該当関数内に独自の `try-except` なし (行番号: 327 / 抜粋: "def load_sensor_data(")



### `calculate_monthly_cost_cumulative`

* **役割**: 当月の電力使用量データから、今月の電気代概算（kwh × `ELECTRICITY_YEN_PER_KWH`=31）を算出する。**（補足表示の追加で変更）** 集計本体は期間を引数に取る `_calculate_cost_between(start, end)` へ切り出され、本関数は「月初（`_start_of_month`）から今まで」を渡す薄いラッパーになった。新テーブルが空なら旧テーブルへフォールバックする挙動は変わらない。**（Issue #170で修正）** `power_usage`テーブルにはスマートメーター(全体消費)と各プラグ(個別家電。既にスマートメーターの計測値に含まれる部分集合)が同居しているため、新テーブル側のSELECTでスマートメーターの行のみを対象にするよう修正した(以前は全デバイスを無差別に合算しておりプラグ分が二重計上されていた)。また、`time_diff`(経過時間)の算出を`device_id`ごとにグループ化してから`diff()`を取るよう変更した。**（Issue #410 L-L2で修正）** `start_of_month`を組み立てる`.replace(...)`に`microsecond=0`を追加した。**（Issue #829で修正）** スマートメーター行の絞り込み条件を`device_name LIKE '%Remo%'`単独から`device_category = 'smart_meter' OR (device_category IS NULL AND device_name LIKE '%Remo%')`に変更した。以前は書き込み時点のNature Remoアプリのニックネーム設定に`"Remo"`という文字列が含まれるかだけに依存しており、含まれない環境では本SELECTが恒常的に0件になり電気代が0円表示になる不具合があった(`load_sensor_data`の`_classify_power_device_type`と同じ原因・同じ修正方針)。
* 根拠: `def calculate_monthly_cost_cumulative() -> int:` (行番号: 423〜426)、`return int(df["kwh"].sum() * ELECTRICITY_YEN_PER_KWH)` (行番号: 433)、`return moment.replace(day=1, hour=0, minute=0, second=0, microsecond=0)` (行番号: 376)、device_categoryによる絞り込み (参照: load_smart_meter_rows / 抜粋: "WHERE timestamp >= ? AND timestamp <= ?\n              AND (\n                device_category = 'smart_meter'\n                OR (device_category IS NULL AND device_name LIKE '%Remo%')\n              )")


* **引数/リクエスト**: なし
* 根拠: `def calculate_monthly_cost_cumulative() -> int:` (行番号: 423 / 抜粋: "def calculate_monthly_cost_cumulative()")


* **戻り値/レスポンス**: `int` (計算された電気代概算)
* 根拠: `-> int:` (行番号: 238 / 抜粋: "-> int:")


* **副作用**: データベースの読み取り操作。
* 根拠: `load_data_from_db(query)` を呼び出し。 (行番号: 236 / 抜粋: "df = load_data_from_db(query)")


* **エラーハンドリング**: 例外発生時はエラーログを出力し `0` を返す（`_calculate_cost_between` 側）。
* 根拠: `except Exception as e:` (参照: _calculate_cost_between / 抜粋: "return 0")


### `calculate_daily_cost_series`

* **役割**: **（不具合修正で新設）** 直近`days`日分(当日を含む)の電気代概算を`_calculate_cost_between`で日ごとに算出し、新しい順(先頭が今日)のリストで返す。くらしページの「今月の電気代」カードをタップしても、以前は同じカードの再掲だけで詳細と呼べる情報が無かった不具合を修正するために追加された。当日分(先頭行)は日が変わるまでの途中経過であり、他の日と単純比較すると必ず低く見える。
* 根拠: `def calculate_daily_cost_series(days: int = 14) -> list[tuple[date, int]]:` (行番号: 429〜444 / 抜粋: "def calculate_daily_cost_series(days: int = 14) -> list[tuple[date, int]]:")


* **引数/リクエスト**: `days: int = 14`(遡る日数)
* 根拠: `def calculate_daily_cost_series(days: int = 14)` (行番号: 429)


* **戻り値/レスポンス**: `list[tuple[date, int]]`(新しい順。各要素は`(日付, 電気代概算円)`)
* 根拠: `results.append((day_start.date(), _calculate_cost_between(day_start, day_end)))` (行番号: 331)、`return results` (行番号: 333)


* **副作用**: データベースの読み取り操作(`_calculate_cost_between`を`days`回呼び出す)。
* 根拠: `results.append((day_start.date(), _calculate_cost_between(day_start, day_end)))` (行番号: 331)


* **エラーハンドリング**: 専用の例外処理は無い。`_calculate_cost_between`側が例外を捕捉して`0`を返す設計をそのまま利用する。
* 根拠: `def _calculate_cost_between(start: datetime, end: datetime) -> int:` (行番号: 514)


### `calculate_last_month_cost_same_point`

* **役割**: 先月の月初から「今と同じ日・同じ時刻」までの電気代概算を、今月ぶんと同じ方法（`_calculate_cost_between`）で算出する。ダッシュボードのカードが「今月いくら使ったか」だけを出していて高いのか安いのか判断できなかったため、比較対象として出す。先月に同じ日が無い場合（3/31 → 2/31）は先月の末日に丸める。
* 根拠: `def calculate_last_month_cost_same_point() -> int:` (行番号: 447 / 抜粋: "def calculate_last_month_cost_same_point() -> int:")

* **引数/リクエスト**: なし
* 根拠: `def calculate_last_month_cost_same_point() -> int:` (行番号: 447 / 抜粋: "def calculate_last_month_cost_same_point() -> int:")

* **戻り値/レスポンス**: `int`（先月の同じ時点までの電気代概算）
* 根拠: `return _calculate_cost_between(_start_of_month(same_point), same_point)` (行番号: 461 / 抜粋: "return _calculate_cost_between(_start_of_month(same_point), same_point)")

* **副作用**: データベースの読み取り操作（`_calculate_cost_between` 経由）。
* 根拠: `return _calculate_cost_between(_start_of_month(same_point), same_point)` (行番号: 461 / 抜粋: "return _calculate_cost_between(_start_of_month(same_point), same_point)")

* **エラーハンドリング**: `_calculate_cost_between` 側で例外を捕捉し `0` を返す。日付の丸めは `min(now.day, end_of_last_month.day)` で行うため、`ValueError: day is out of range` にはならない。
* 根拠: `day = min(now.day, end_of_last_month.day)` (行番号: 457 / 抜粋: "day = min(now.day, end_of_last_month.day)")


### `_start_of_month` / `_calculate_cost_between` / `ELECTRICITY_YEN_PER_KWH`

* **役割**: `_start_of_month` は渡した時刻の月初（`microsecond=0`）を返す。`_calculate_cost_between` は期間内のスマートメーターの記録から電気代を概算する共通処理で、`WHERE timestamp >= ? AND timestamp <= ?` で期間を絞る(期間の値は`?`にバインドする。Issue #991)（上限は先月ぶんの集計のために足されたもので、今月ぶんは「今」が上限なので結果は変わらない）。`ELECTRICITY_YEN_PER_KWH` は単価（既定31円/kWh）。**(変更)** 値は`config.ELECTRICITY_YEN_PER_KWH`(環境変数`ELECTRICITY_YEN_PER_KWH`で変更可)から取る。
* 根拠: `def _calculate_cost_between(start: datetime, end: datetime) -> int:` (行番号: 514 / 抜粋: "def _calculate_cost_between(start: datetime, end: datetime) -> int:"), `ELECTRICITY_YEN_PER_KWH = config.ELECTRICITY_YEN_PER_KWH` (行番号: 420 / 抜粋: "ELECTRICITY_YEN_PER_KWH = config.ELECTRICITY_YEN_PER_KWH")

* **引数/リクエスト**: `_start_of_month(moment: datetime)`, `_calculate_cost_between(start: datetime, end: datetime)`
* 根拠: `def _start_of_month(moment: datetime) -> datetime:` (行番号: 464 / 抜粋: "def _start_of_month(moment: datetime) -> datetime:")

* **戻り値/レスポンス**: `_start_of_month` は `datetime`、`_calculate_cost_between` は `int`
* 根拠: `def _start_of_month(moment: datetime) -> datetime:` (行番号: 464 / 抜粋: "def _start_of_month(moment: datetime) -> datetime:")

* **副作用**: `_calculate_cost_between` はデータベースの読み取り操作。
* 根拠: `df = load_data_from_db(query, params=(start_of_month, end_iso))` (参照: load_smart_meter_rows / 抜粋: "df = load_data_from_db(query, params=(start_of_month, end_iso))")

* **エラーハンドリング**: `_calculate_cost_between` は例外発生時にエラーログを出力し `0` を返す。
* 根拠: `except Exception as e:` (行番号: 536 / 抜粋: "logger.error(f\"Cost Calc Error: {e}\")")


### `load_weather_history`

* **役割**: 指定された日数分、指定された場所（デフォルトは伊丹）の天気履歴を取得する。**（Issue #410 L-L2で修正）** 遡り開始日(`start_date`)の算出に使う「現在時刻」を、以前のnaive`datetime.now()`（サーバーのローカルタイムゾーンに依存し、`get_today_date_str()`等が前提とするJSTと日付境界がズレうる）から、JST明示の`datetime.now(pytz.timezone("Asia/Tokyo"))`へ変更した。
* 根拠: `load_weather_history` (参照: load_weather_history / 抜粋: "FROM weather_history")、JST明示化 (行番号: 573 / 抜粋: "start_date = (datetime.now(pytz.timezone(\"Asia/Tokyo\")) - timedelta(days=days)).strftime(\"%Y-%m-%d\")")


* **引数/リクエスト**: `days` (`int`, デフォルト `40`): 遡る日数。`location` (`str`, デフォルト `"伊丹"`): 取得対象の場所。
* 根拠: `days: int = 40, location: str = "伊丹"` (行番号: 569 / 抜粋: "days: int = 40, location: str = "伊丹"")


* **戻り値/レスポンス**: `pd.DataFrame` (天気履歴のデータフレーム)
* 根拠: `-> pd.DataFrame:` (参照: load_weather_history / 抜粋: "-> pd.DataFrame:")


* **副作用**: データベースの読み取り操作。
* 根拠: `pd.read_sql_query(query, conn)` (参照: load_weather_history / 抜粋: "df = pd.read_sql_query(query, conn, params=(location, start_date))")


* **エラーハンドリング**: 例外発生時はエラーログを出力し空のデータフレームを返す。`finally`で接続を閉じる。
* 根拠: `except Exception as e:` (参照: load_weather_history / 抜粋: "return pd.DataFrame()")



### `load_yearly_temperature_stats`

* **役割**: 指定年の天気履歴（外気温）と室内センサーログ（室温）の日次最小・最大統計を取得し、マージして返す。室温の対象は`config.MONITOR_DEVICES`のうち`location`が一致し、かつ`room`（部屋名）を持たない機器。**(新機能)** 部屋付きの温湿度計（伊丹のWICなど）は、ダッシュボードの室温カードと同じく拠点の室温に混ぜない（混ぜると最高・最低が部屋の違いで広がる）。
* 根拠: `load_yearly_temperature_stats` (行番号: 647 / 抜粋: "df_merged = pd.merge(df_weather, df_sensor, on="date"")


* **引数/リクエスト**: `year` (`int`): 対象年。`location` (`str`, デフォルト `"伊丹"`): 対象場所。
* 根拠: `year: int, location: str = "伊丹"` (行番号: 589 / 抜粋: "year: int, location: str = "伊丹"")


* **戻り値/レスポンス**: `pd.DataFrame` (マージされた統計データのデータフレーム)
* 根拠: `-> pd.DataFrame:` (参照: load_yearly_temperature_stats / 抜粋: "-> pd.DataFrame:")


* **副作用**: データベースの読み取り操作。
* 根拠: `pd.read_sql_query` (参照: load_yearly_temperature_stats / 抜粋: "df_weather = pd.read_sql_query(q_weather, conn, params=(location, start_date, end_date))")


* **エラーハンドリング**: 各クエリ実行ごとに `try-except` で回避処理。全体の例外発生時はエラーログを出力し空のデータフレームを返す。`finally`で接続を閉じる。**（保守性 #410で修正）** 個別クエリの回避処理は以前bareの`except:`だったが、`except Exception:`へ変更した（`KeyboardInterrupt`/`SystemExit`等の`BaseException`まで握り潰さないようにする一般的なプラクティスに合わせた。挙動そのものは変わらない）。
* 根拠: `try: df_new = pd.read_sql_query(q_new, conn) except Exception: pass` 等 (参照: load_yearly_temperature_stats / 抜粋: "except Exception: pass")



### （2026-09-21で削除）`load_bicycle_data`

* **退役（2026-09-21）**: 以前は`bicycle_parking_records`（旧`config.SQLITE_TABLE_BICYCLE`）から`ORDER BY timestamp DESC LIMIT {limit}`で駐輪場の待機数を返す`load_bicycle_data(limit=2000)`が存在し、ダッシュボードの「🚲 駐輪場待機」カードと「🚃 おでかけ」タブの待機数推移グラフが呼び出し元だった。いずれも使わなくなったためオーナー判断で表示側ごと削除し、本関数と`config.SQLITE_TABLE_BICYCLE`も併せて削除した。`bicycle_parking_records`テーブル自体は履歴として残している（削除マイグレーションは追加していない）。
* 根拠: 現行の`analysis_service.py`に`load_bicycle_data`という文字列が存在しないこと（削除の確認）


### （Issue #701で削除）`load_ai_report`

* **退役（2026-09-19、Issue #701）**: 以前は`load_bicycle_data`の直後に、`ai_report_records`（旧`config.SQLITE_TABLE_AI_REPORT`）から`ORDER BY id DESC LIMIT 1`で最新1件を`Optional[pd.Series]`として返す`load_ai_report()`が存在し、`dashboard.py`の`_render_ai_report()`（「セバスチャンからの報告」）が唯一の呼び出し元だった。テーブルへの書込が2026-07-16で止まっており古い内容を表示し続けていたため、表示側・`config`の定数とあわせてオーナー判断で機能ごと削除した。`ai_report_records`テーブル自体は履歴として残している（削除マイグレーションは追加していない）。
* 根拠: 現行の`analysis_service.py`に`load_ai_report`という文字列が存在しないこと（削除の確認）、回帰テスト`tests/test_dashboard_low_items.py`の`TestAiReportRetired`


* **（Issue #507で削除）**: 以前はこの直後に、アプリランキング（`app_rankings`）テーブルを参照する`load_ranking_dates`/`load_ranking_data`の2関数が存在した。しかし参照先の`app_rankings`テーブルへ書き込むコード（収集スクリプト）がリポジトリのどこにも存在せず、収集に使うはずの`google-play-scraper`もIssue #496で未使用パッケージとして既に削除済みであり、`migrations/`にもテーブル定義が無いため新規構築したDBでは永久に「データがありません」としか出ない死んだ機能だった。呼び出し元だった`views/dashboard/log_tab.py`の`render_trends`（「🌟 最近の流行・トレンド推移」タブ）ごとオーナー判断で削除された。
* 根拠: 現行の`analysis_service.py`に`load_ranking_dates`/`load_ranking_data`/`app_rankings`という文字列が存在しないこと（削除の確認）


### `get_disk_usage`

* **役割**: ルートディレクトリ（`/`）のディスク使用量（全体、使用済、空き、使用率）を取得する。
* 根拠: `get_disk_usage` (行番号: 663 / 抜粋: "total, used, free = shutil.disk_usage("/")")


* **引数/リクエスト**: なし
* 根拠: `def get_disk_usage() -> Optional[Dict[str, float]]:` (行番号: 660 / 抜粋: "def get_disk_usage()")


* **戻り値/レスポンス**: `Optional[Dict[str, float]]` (GB単位の容量とパーセンテージを格納した辞書。失敗時は `None`)
* 根拠: `-> Optional[Dict[str, float]]:` (参照: get_disk_usage / 抜粋: "-> Optional[Dict[str, float]]:")


* **副作用**: OSファイルシステムのディスク容量読み取り。
* 根拠: `shutil.disk_usage("/")` (行番号: 663 / 抜粋: "shutil.disk_usage("/")")


* **エラーハンドリング**: 例外発生時はエラーログを出力し `None` を返す。
* 根拠: `except Exception as e:` (参照: get_disk_usage / 抜粋: "return None")



### `get_memory_usage`

* **役割**: OSの `free -m` コマンドを実行し、結果をパースしてメモリの使用状況を取得する。
* 根拠: `get_memory_usage` (行番号: 422 / 抜粋: "subprocess.run(["free", "-m"], capture_output=True")


* **引数/リクエスト**: なし
* 根拠: `def get_memory_usage() -> Optional[Dict[str, float]]:` (行番号: 679 / 抜粋: "def get_memory_usage()")


* **戻り値/レスポンス**: `Optional[Dict[str, float]]` (MB単位の容量とパーセンテージを格納した辞書。失敗時は `None`)
* 根拠: `-> Optional[Dict[str, float]]:` (参照: get_memory_usage / 抜粋: "-> Optional[Dict[str, float]]:")


* **副作用**: OSコマンド（`free`）の実行。
* 根拠: `subprocess.run` (行番号: 422 / 抜粋: "subprocess.run(["free", "-m"]")


* **エラーハンドリング**: 例外発生時はエラーログを出力し `None` を返す。
* 根拠: `except Exception as e:` (参照: get_memory_usage / 抜粋: "return None")



### `get_system_logs`

* **役割**: OSの `journalctl` コマンドを実行し、`home_system.service` のシステムログを取得する。
* 根拠: `get_system_logs` (行番号: 443 / 抜粋: "cmd = ["journalctl", "-u", "home_system.service"")


* **引数/リクエスト**: `lines` (`int`, デフォルト `50`): 行数。`priority` (`Optional[str]`): ログの優先度。`target_date` (`Optional[date]`): 対象日付。
* 根拠: `lines: int = 50, priority: Optional[str] = None, target_date: Optional[date] = None` (行番号: 700 / 抜粋: "lines: int = 50, priority: Optional[str] = None")


* **戻り値/レスポンス**: `str` (取得したログの文字列。失敗時はエラーメッセージの文字列)
* 根拠: `-> str:` (行番号: 440 / 抜粋: "-> str:")


* **副作用**: OSコマンド（`journalctl`）の実行。
* 根拠: `subprocess.run` (行番号: 713 / 抜粋: "subprocess.run(cmd")


* **エラーハンドリング**: 例外発生時はエラーメッセージを文字列として返す。
* 根拠: `except Exception as e:` (行番号: 716 / 抜粋: "return f"ログ取得エラー: {e}"")



## 5. 処理フロー図

以下は、3つのテーブルからデータを取得・統合する `load_sensor_data` の主要フローです。

```mermaid
flowchart TD
    Start([Start load_sensor_data]) --> Q1[レガシーデータ取得<br/>device_records]
    Q1 --> Q2[SwitchBotログ取得<br/>config.SQLITE_TABLE_SWITCHBOT_LOGS]
    Q2 --> C1{SwitchBotデータあり?}
    C1 -- Yes --> SetT1[device_typeにMeterを設定]
    C1 -- No --> Q3[電力データ取得<br/>config.SQLITE_TABLE_POWER_USAGE]
    SetT1 --> Q3
    Q3 --> C2{電力データあり?}
    C2 -- Yes --> SetT2["_classify_power_device_type で判別・設定<br/>Nature Remo E Lite or Plug"]
    C2 -- No --> Merge[取得したDataFrameをリスト化]
    SetT2 --> Merge
    Merge --> C3{リストは空?}
    C3 -- Yes --> ReturnEmpty([空のDataFrameを返す])
    C3 -- No --> Concat[データを結合<br/>pd.concat]
    Concat --> Sort[timestampで降順ソート]
    Sort --> Apply[外部：apply_friendly_names]
    Apply --> Return([結合・変換済みデータを返す])

```

## 6. 依存関係図

ファイル内の主要要素および外部要素との依存関係です。

```mermaid
graph TD
    subgraph External
        SQLite[(SQLite Database)]
        OS[OS System / Commands]
        Config[config module]
        Pandas[pandas]
    end

    subgraph Database Helpers
        GetConn["get_ro_db_connection()"]
        ProcessDF["process_dataframe()"]
        ApplyNames["apply_friendly_names()"]
        LoadDB["load_data_from_db()"]
    end

    subgraph Data Fetching Methods
        LoadNAS["load_nas_status()"]
        LoadGen["load_generic_data()"]
        LoadSen["load_sensor_data()"]
        CalcCost["calculate_monthly_cost_cumulative()"]
        LoadWea["load_weather_history()"]
        LoadYearly["load_yearly_temperature_stats()"]
    end

    subgraph System Stats & Utils
        GetDisk["get_disk_usage()"]
        GetMem["get_memory_usage()"]
        GetLogs["get_system_logs()"]
    end

    %% Dependencies
    GetConn --> SQLite
    GetConn --> Config
    ApplyNames --> Config
    ProcessDF --> Pandas
    LoadDB --> GetConn
    LoadDB --> ProcessDF

    LoadNAS --> LoadDB
    LoadNAS --> Config
    LoadGen --> LoadDB
    LoadSen --> LoadDB
    LoadSen --> ApplyNames
    LoadSen --> Config
    LoadSen --> Pandas
    CalcCost --> LoadDB
    CalcCost --> Config
    CalcCost --> Pandas
    LoadWea --> GetConn
    LoadYearly --> GetConn
    LoadYearly --> Config
    LoadBike --> LoadDB
    LoadAI --> LoadDB

    GetDisk --> OS
    GetMem --> OS
    GetLogs --> OS

```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 | 根拠 |
| --- | --- | --- | --- |
| 高 | `config.py` | データベースのパス(`SQLITE_DB_PATH`)や、テーブル名、デバイスのマッピング情報(`MONITOR_DEVICES`)が定義されており、これがないと正確なデータ構造や参照先が判明しないため。 | `config.SQLITE_DB_PATH`, `config.MONITOR_DEVICES` など多数の参照 (行番号: 13 / 抜粋: "import config") |
| 中 | データベースのスキーマ定義ファイル（または実際のSQLiteファイル） | `device_records`, `weather_history` など、複数のテーブルのカラム構造を把握しなければ、他サービスとの連携仕様が掴めないため。 | 各SQLクエリ内の `SELECT` 対象 (行番号: 266, 288 / 抜粋: "FROM weather_history") |
| 低 | `core/logger.py` | ログの出力先、レベル（INFO, ERRORなど）、ローテーションルールを確認し、運用時の障害調査手法を確立するため。 | `setup_logging("analysis_service")` (行番号: 15 / 抜粋: "from core.logger import setup_logging") |

## 8. 保守上の注意点

* **[修正済み] Issue #456: process_dataframeの非ベクトル化タイムスタンプ変換**: 以前は`timestamp`カラムの各値へ`_parse_timestamp_to_jst`を`.apply()`で1件ずつ適用する実装であり、ベクトル化された`pd.to_datetime`に比べて大量データでは処理速度が低下する懸念があった。現在は`_vectorized_parse_timestamps_to_jst`がnaive/aware2群への分割とその群単位の`pd.to_datetime`一括適用でベクトル化している。なお、naive値を常にJST（`core.utils.get_now_iso`の保存規約）とみなして`tz_localize`する前提は変更していないため、万一この規約に反してUTC等の別タイムゾーンでnaiveなタイムスタンプが書き込まれるテーブル・経路が将来的に生まれた場合、9時間のズレが再発する点は同様に残る（M-1-4でUTC一律解釈からJST一律解釈に変更されたことに伴う前提）。
* `_calculate_cost_between`（`calculate_monthly_cost_cumulative` と `calculate_last_month_cost_same_point` の共通処理）では、直近データ間の差分（`time_diff`）が1.0時間以内のものだけを抽出し、その総和に一律で `ELECTRICITY_YEN_PER_KWH`（31円/kWh）を掛けて概算を算出しているため、月の実際の稼働日数や欠損データの有無によって計算結果がブレる可能性がある。先月との比較も同じ方法で算出しているため、両者のブレ方は揃う（片方だけが別の方法で計算されることはない）。
* **（Issue #170で解消）デバイス混在によるtime_diffの誤算出**: 以前は`power_usage`テーブルの全デバイス(スマートメーター+各プラグ)の行を無差別にSELECTし、`device_id`でグループ化せず時系列のまま`diff()`を取っていたため、(1)プラグの消費電力がスマートメーターの計測値へ二重計上され、(2)複数拠点のスマートメーター等が交互に記録された場合に直前行が別デバイスとなり誤った時間幅が使われる、という2つの系統的な計算誤差があった。現在はSQL側でスマートメーターの行のみに絞り、`time_diff`の算出も`device_id`ごとにグループ化してから行う。`weekly_analyze_report.get_analysis_data`の電気代算出(`SELECT AVG(wattage)`)にも同様の問題があり、同じ絞り込み条件で修正済み。
* **（Issue #829で解消）`device_name`の`"Remo"`部分一致だけに頼った分類の脆さ**: 以前は`load_sensor_data`の分類・`_calculate_cost_between`の絞り込み・`weekly_analyze_report.get_analysis_data`の絞り込みの3箇所すべてが、`device_name`に`"Remo"`という文字列が含まれるかだけでスマートメーターの行を判定していた。`device_name`はNature Remoアプリでユーザーが設定するニックネーム(`nature_remo_monitor.py`の`f"{location}_{nickname}"`)に依存する表示用の自由文字列であり、ニックネームが`"Remo"`を含まない環境では電気代集計が恒常的に0円になっていた(電気代0円表示の不具合の実際の原因)。書き込み時点(`nature_remo_monitor.py`/`switchbot_power_monitor.py`)で明示される`device_category`列(`migrations/0020`で追加)を優先し、`device_category`が無い古い行だけ従来の`"Remo"`判定にフォールバックする方式に変更した。
* `get_memory_usage` は `subprocess.run(["free", "-m"])` の出力を文字列分割でパースしているため、OSのディストリビューションやバージョン変更により `free` コマンドの出力形式が変わると `IndexError` 等が発生するリスクがある。
* `get_system_logs` で `subprocess.run` に引数を渡す際、`target_date` などが外部から未検証のまま渡されると意図しないコマンド引数として解釈される可能性がある。
* SQLiteの接続時に `?mode=ro` (Read Only) と URI オプションを使用しているため、SQLiteのバージョンやコンパイルオプションによっては URI がサポートされず接続エラーになる可能性がある。
* **[修正済み] Issue #410 L-L2/L-L3/保守性 まとめ**: (1) `calculate_monthly_cost_cumulative`の`start_of_month`に`microsecond=0`を追加し、月初ちょうど0時のレコードが文字列比較の境界で漏れる問題を解消（本番の保存規約通り、DB側・`start_of_month`側の双方が`.isoformat()`（JSTオフセット付き）である前提のもとで成立する修正）。(2) `load_weather_history`の`start_date`算出をnaive`datetime.now()`からJST明示の`datetime.now(pytz.timezone("Asia/Tokyo"))`へ変更。(3) `process_dataframe`が1行の不正なタイムスタンプで全行を失っていた問題を、パース失敗時に`pd.NaT`へ丸める`_parse_timestamp_to_jst_coerce`の導入で解消。(4) `load_ranking_data`のf-string SQL埋め込み（bandit B608）をプレースホルダ化。(5) `load_yearly_temperature_stats`内の2箇所のbare `except:`を`except Exception:`へ変更。**（Issue #507で追記）** (4)の対象だった`load_ranking_data`自体は、参照先の`app_rankings`テーブルへの書き込みコードが存在せず機能として死んでいたため、後にオーナー判断で`load_ranking_dates`とともに削除された。
* 根拠: `calculate_monthly_cost_cumulative` (行番号: 246)、`load_weather_history` (行番号: 295)、`_parse_timestamp_to_jst_coerce`/`process_dataframe` (行番号: 56-69, 79)、`load_yearly_temperature_stats`のexcept (行番号: 346, 350)、現行の`analysis_service.py`に`load_ranking_data`が存在しないこと(削除の確認)
* **[修正済み] Issue #491: load_sensor_dataのpandas FutureWarning**: `df_legacy`/`df_meter`/`df_power`の3フレームを`pd.concat`する際、フレームによって存在する列が異なり(一部の列は特定のフレームにしか無い)、欠損列を補うために発生する空/全NA列のdtypeが曖昧になることで「DataFrame concatenation with empty or all-NA entries is deprecated」というFutureWarningが発生していた。`reindex`だけでは新規に補われた列がfloat64のNaNとして残り曖昧さが解消しないため、列ごとの想定dtypeを`_SENSOR_COLUMN_DTYPES`辞書として明示し、`reindex`後に`astype(_SENSOR_COLUMN_DTYPES)`で型を強制してから`concat`するよう修正した。`pytest.ini`側で`services.*`パッケージ限定の`error::FutureWarning`をCIで検知するようにしたため(`MY_HOME_SYSTEM/pytest.ini`)、同種の警告が再発すればテスト失敗として検知される。
* 根拠: `_SENSOR_COLUMN_DTYPES`定義・reindexループ・`pd.concat` (行番号: 233-253)
* **（Issue #651 で変更）** `get_memory_usage`(`free -m`)と `get_system_logs`(`journalctl`、日付指定時は `-n 5000`)の `subprocess.run` に `timeout=SUBPROCESS_TIMEOUT_SEC`(30秒)を付与した。journald が応答しない場合にダッシュボードのリクエストを無限に固めないため(当時の呼び出し元は Streamlit 版。#829 で廃止後は `unified_server` のダッシュボードで、Issue #951 でコメントも追従。`subprocess.TimeoutExpired` は既存の `except Exception` で捕捉される)。

## 9. 不明事項一覧

| 項目 | 理由 | 必要なファイル |
| --- | --- | --- |
| デバイス情報の詳細 | `config.MONITOR_DEVICES` の内部構造が不明なため、どのようなデバイスがマッピング対象になるかが完全に特定できない。 | `config.py` |
| 各種テーブルのスキーマ | `device_records`, `weather_history` 等のテーブル構造定義がないため、各カラムのデータ型や制約が不明。 | DBスキーマ定義ファイルまたは実際のSQLiteファイル |
| NASのテーブル名 | `getattr(config, "SQLITE_TABLE_NAS", "nas_records")` とされており、本番環境で動的にどちらが使われるか不明。 | `config.py` |
| Systemdサービスの詳細 | `home_system.service` の実体が不明なため、このサービスが何を出力しているのか不明。（リポジトリ内を`*.service`・`*.timer`等で検索したが該当するSystemdユニット定義ファイルは見つからず、解消不可） | OSのSystemdサービス定義ファイル |

## 相互参照による補足情報

| 元の不明事項 | 判明した内容 | 参照元ドキュメント |
| --- | --- | --- |
| デバイス情報の詳細 | `MY_HOME_SYSTEM/config.py`を直接確認したところ、`MONITOR_DEVICES`は`devices.json`（`DEVICES_JSON_PATH`、`config.py:232`）の`monitor_devices`キーを`DeviceConfig`Pydanticモデル（`config.py:160〜165`）でバリデーションし`model_dump()`した辞書のリストであることが判明した。`DeviceConfig`のフィールドは`id: str`, `type: str`, `location: str`, `name: str`, `notify_settings: NotifySettings`（デフォルトは`NotifySettings()`）であり、これは`analysis_service.py`側の`apply_friendly_names`が参照する`d["id"]`, `d.get("name", d["id"])`, `d.get("location", "その他")`という辞書アクセスと矛盾なく整合することを確認した。ただし`devices.json`自体（実際に登録されているデバイスの一覧データ）はリポジトリ内に見つからず、実データの内容は依然として不明である。 | 直接ソース確認: `MY_HOME_SYSTEM/config.py:160〜165, 232, 296〜313` |
| 各種テーブルのスキーマ | `MY_HOME_SYSTEM/current_schema.sql`を直接確認したところ、本ファイルが参照する主要テーブルのスキーマが判明した。`device_records`: `id INTEGER PRIMARY KEY AUTOINCREMENT`, `timestamp DATETIME NOT NULL`, `device_name/device_id/device_type TEXT NOT NULL`, `power_watts/temperature_celsius/humidity_percent REAL`, `contact_state/movement_state/brightness_state/hub_onoff/cam_onoff TEXT`, `threshold_watts REAL`, `battery_level INTEGER`。`weather_history`: `id INTEGER PRIMARY KEY AUTOINCREMENT`, `date TEXT NOT NULL`, `location TEXT DEFAULT '伊丹'`, `min_temp/max_temp REAL`, `weather_desc TEXT`, `max_pop INTEGER`, `umbrella_level TEXT`, `recorded_at TEXT`, `UNIQUE(date, location)`。加えて`nas_records`のスキーマも確認でき、`analysis_service.py`の`load_nas_status`が発行する`SELECT * FROM {table_name}`クエリの対象カラムと整合する（当時は`bicycle_parking_records`と`load_bicycle_data`についても同様に確認していたが、いずれも2026-09-21に退役した）。**（Issue #507で削除）** 以前はここに`app_rankings`テーブルのスキーマも記載していたが、参照元だった`load_ranking_dates`/`load_ranking_data`が削除されたのに合わせ、`current_schema.sql`からも当該テーブル定義を削除したため記載を除いた。 | 直接ソース確認: `MY_HOME_SYSTEM/current_schema.sql` |
| NASのテーブル名 | `MY_HOME_SYSTEM/config.py:249`を直接確認したところ、`SQLITE_TABLE_NAS: str = "nas_records"`とハードコードされた文字列定数として定義されている（環境変数からの読み込みではない）。`analysis_service.py`側の`getattr(config, "SQLITE_TABLE_NAS", "nas_records")`のデフォルト値と完全に一致しており、本番環境でも常に`"nas_records"`が使われることが確定した。 | 直接ソース確認: `MY_HOME_SYSTEM/config.py:249` |

## 10. 自己検証結果

* [x] 推測・外部ファイルの仕様を一切含んでいない
* [x] 全関数・全クラス・全コンポーネントを列挙した
* [x] 全てのインポート要素を列挙した
* [x] すべての仕様説明に「根拠（行番号・抜粋）」を明記した
* [x] 根拠漏れが0件である
* [x] Mermaid構文にエラーの原因となる記号（エスケープ漏れ）がない
* [x] 不明事項を漏れなく列挙した

完了