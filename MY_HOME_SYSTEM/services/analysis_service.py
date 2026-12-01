# MY_HOME_SYSTEM/services/analysis_service.py
import contextlib
import re
import sqlite3
import shutil
import subprocess
from datetime import datetime, timedelta, date
import pytz
from typing import Dict, Optional

import pandas as pd

import config
from core.database import RO_CONNECT_TIMEOUT_SEC
from core.logger import setup_logging

# ロガー設定
logger = setup_logging("analysis_service")

# 表示名の揺らぎ吸収用マッピング
FRIENDLY_NAME_FIXES: Dict[str, str] = {
    "リビング": "高砂のリビング",
    "１Fの洗面所": "高砂の洗面所",
    "居間": "伊丹のリビング",
    "仕事部屋": "伊丹の書斎",
    "人感センサー": "高砂のトイレ(人感)",
}

# ==========================================
# Database Helpers
# ==========================================

def get_ro_db_connection() -> sqlite3.Connection:
    """
    読み取り専用でデータベース接続を取得します。
    Service層内部またはView層でキャッシュする際に使用します。

    #661: タイムアウトは core/database.RO_CONNECT_TIMEOUT_SEC(30秒)に揃える。
    以前は10秒で、バックアップや保持期間削除と重なると "database is locked" になりえた。
    呼び出し元が接続オブジェクト自体をキャッシュするため、ここはコンテキストマネージャ
    (get_ro_connection)ではなく接続を返す形のままにしている。
    """
    return sqlite3.connect(
        f"file:{config.SQLITE_DB_PATH}?mode=ro", uri=True, timeout=RO_CONNECT_TIMEOUT_SEC
    )

# #456: naive/aware混在カラムをベクトル化で処理するため、末尾のtzオフセット
# (+09:00/+0900等)またはZ終端の有無で2群に振り分けるための判定パターン。
_TZ_OFFSET_SUFFIX_PATTERN = re.compile(r"(?:Z|[+-]\d{2}:?\d{2})$")


def _vectorized_parse_timestamps_to_jst(series: pd.Series) -> pd.Series:
    """
    タイムスタンプ文字列の列をJSTのtz-aware列へ変換する。

    M-1-4: オフセット付き(aware)の文字列はそのオフセットを尊重してJSTへ変換し、
    tzinfoが無い(naive)文字列は、保存規約(core.utils.get_now_iso)に合わせて
    「元からJSTで記録されている」とみなしてlocalizeする。この2系統は変換方法
    自体が異なるため、`pd.to_datetime`へ一括で(`utc=True`等)渡すとnaive値を
    誤ってUTCとみなしてしまい9時間ズレが再発する。そのため文字列表現の時点で
    マスク分割し、群ごとに`pd.to_datetime`をベクトル化して適用する
    (#456: 旧実装は`.apply()`で1行ずつ`pd.Timestamp(value)`を呼んでいた)。

    L-L3 (#410): 不正な値は`errors='coerce'`により当該行のみ`pd.NaT`になり、
    他の行の処理は継続される(1行の不正なタイムスタンプでパネル全体が
    空扱いになっていた不具合の再発防止)。
    """
    has_offset = series.astype("string").str.contains(_TZ_OFFSET_SUFFIX_PATTERN, na=False)

    parts = []

    naive_values = series[~has_offset]
    if not naive_values.empty:
        parts.append(pd.to_datetime(naive_values, errors="coerce").dt.tz_localize("Asia/Tokyo"))

    aware_values = series[has_offset]
    if not aware_values.empty:
        parts.append(pd.to_datetime(aware_values, errors="coerce", utc=True).dt.tz_convert("Asia/Tokyo"))

    return pd.concat(parts).sort_index()


def process_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """DataFrameのタイムスタンプを日本時間に変換し、表示名を適用する共通処理"""
    if df.empty or "timestamp" not in df.columns:
        return df

    df = df.copy()

    df["timestamp"] = _vectorized_parse_timestamps_to_jst(df["timestamp"])

    return df

def apply_friendly_names(df: pd.DataFrame) -> pd.DataFrame:
    """デバイスIDから表示名への変換と、特定の名称置換を行う"""
    if df.empty:
        return df

    df = df.copy()

    # 0. カラム名の揺らぎ吸収
    if "device_id" not in df.columns and "camera_id" in df.columns:
        df["device_id"] = df["camera_id"]

    # 1. 必須カラム 'device_id' の存在チェック
    if "device_id" not in df.columns:
        df["friendly_name"] = "Unknown"
        df["location"] = "その他"
        return df

    # 2. Configからデフォルトのマッピングを作成
    id_map = {d["id"]: d.get("name", d["id"]) for d in config.MONITOR_DEVICES}
    loc_map = {d["id"]: d.get("location", "その他") for d in config.MONITOR_DEVICES}

    # 3. DB内の「最新のデバイス名」を取得してマッピングを上書き
    if "device_name" in df.columns and "timestamp" in df.columns:
        try:
            latest_df = df.sort_values("timestamp", ascending=False)
            latest_df = latest_df.drop_duplicates(subset="device_id", keep="first")
            valid_latest = latest_df[latest_df["device_name"].notna() & (latest_df["device_name"] != "")]
            db_latest_map = valid_latest.set_index("device_id")["device_name"].to_dict()
            id_map.update(db_latest_map)
        except Exception as e:
            logger.warning(f"Friendly name mapping update failed: {e}")

    # 4. マッピングの適用
    # map()は1件も一致しないと全NaNのfloat64を返し、pandas 3.1以降はそこへ文字列を
    # fillnaすると非推奨警告(pandas 4でエラー)になるため、objectにそろえてから埋める
    df["friendly_name"] = df["device_id"].map(id_map).astype(object)
    
    # マッピングで見つからなかった場合は device_name -> device_id の順でフォールバック
    if "device_name" in df.columns:
        df["friendly_name"] = df["friendly_name"].fillna(df["device_name"])
    df["friendly_name"] = df["friendly_name"].fillna(df["device_id"])

    # 5. ロケーションの適用
    df["location"] = df["device_id"].map(loc_map).astype(object).fillna("その他")

    # 6. 名称の微調整
    df["friendly_name"] = df["friendly_name"].replace(FRIENDLY_NAME_FIXES)

    return df

def load_data_from_db(query: str, date_column: str = "timestamp", params: tuple | None = None) -> pd.DataFrame:
    """汎用データロード関数。`params`を渡すと`?`プレースホルダにバインドする(値を文字列連結しない)。"""
    conn = None
    try:
        conn = get_ro_db_connection()
        df = pd.read_sql_query(query, conn, params=params)
        
        if date_column in df.columns:
            if date_column != "timestamp":
                df.rename(columns={date_column: "timestamp"}, inplace=True)
            
            df = process_dataframe(df)
            
            if date_column != "timestamp":
                df.rename(columns={"timestamp": date_column}, inplace=True)

        return df
    except Exception as e:
        logger.error(f"Data Load Error (Query: {query[:30]}...): {e}")
        return pd.DataFrame()
    finally:
        if conn:
            conn.close()

# ==========================================
# Data Fetching Methods (Core Logic)
# ==========================================

def load_activity_events(start: date) -> pd.DataFrame:
    """ホームの「動き」ヒートマップ(過去30日)用に、`start`以降の開閉・動体の記録だけを返す。

    `load_sensor_data`は温湿度・電力の5分おきの記録まで結合するため30日分では重い。
    動きの集計(`sensor_state_change_log`・`camera_motion_log`)が見るのは`device_records`の
    `contact_state`/`movement_state`を持つ行だけなので、SQL側でそれらに絞る。
    timestampにはオフセット付きの行も混在しうるため、SQLは前日から粗く絞り(`load_sensor_data`の
    `day`指定と同じ余裕)、JSTの日付はこの戻り値(JST変換済み)を見る側が判定する。
    戻り値は`load_sensor_data`と同じ列(`friendly_name`/`location`付き)。失敗時は空のDataFrame。
    """
    query = """
        SELECT timestamp, device_id, device_name, device_type,
               contact_state, movement_state, brightness_state
        FROM device_records
        WHERE timestamp >= ?
          AND ((contact_state IS NOT NULL AND contact_state != '')
               OR (movement_state IS NOT NULL AND movement_state != ''))
        ORDER BY timestamp DESC
    """
    df = load_data_from_db(query, params=((start - timedelta(days=1)).isoformat(),))
    if df.empty:
        return df
    return apply_friendly_names(df)


def load_hourly_climate(start: date) -> pd.DataFrame:
    """温湿度の「日付×時間(JST)×機器」ごとの平均を返す(ホームの温湿度ヒートマップ用)。

    `start`(その日の0時以降)から現在までの`switchbot_meter_logs`を集計する。時刻は
    JSTオフセット付きで保存されているため、`timestamp`の文字位置で日付(先頭10文字)と
    時(12〜13文字目)をそのまま取れる。湿度は取得できなかったときに0.0%で保存される
    (`nature_remo_monitor.py`)ため、0以下は平均から外す。

    戻り値の列: date(YYYY-MM-DD) / hour(0〜23) / device_id / device_name / temp_avg / hum_avg / n。
    取得に失敗したときは空のDataFrame(`load_data_from_db`が握る)。
    """
    query = f"""
        SELECT substr(timestamp, 1, 10) AS date,
               CAST(substr(timestamp, 12, 2) AS INTEGER) AS hour,
               device_id, device_name,
               AVG(temperature) AS temp_avg,
               AVG(CASE WHEN humidity > 0 THEN humidity END) AS hum_avg,
               COUNT(*) AS n
        FROM {config.SQLITE_TABLE_SWITCHBOT_LOGS}
        WHERE timestamp >= ? AND temperature IS NOT NULL
        GROUP BY date, hour, device_id, device_name
    """
    return load_data_from_db(query, params=(start.isoformat(),))


def load_nas_status() -> Optional[pd.Series]:
    """NASの最新状態を取得"""
    table_name = getattr(config, "SQLITE_TABLE_NAS", "nas_records")
    try:
        # #411 S-L8: `with get_ro_db_connection() as conn:` はsqlite3.Connectionの
        # __exit__がcommit/rollbackのみでcloseしない既知の挙動により、接続がcloseされず
        # リークしていた。contextlib.closingで明示的にcloseする。
        with contextlib.closing(get_ro_db_connection()) as conn:
            cur = conn.cursor()
            cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table_name,))
            if not cur.fetchone():
                return None
            
        query = f"SELECT * FROM {table_name} ORDER BY timestamp DESC LIMIT 1"  # table_nameはconfig由来(上でsqlite_master照合済み)
        df = load_data_from_db(query)
        return df.iloc[0] if not df.empty else None
    except Exception as e:
        logger.error(f"NAS Data Load Error: {e}")
        return None


def load_nas_history(limit: int = 200, days: int | None = None) -> pd.DataFrame:
    """NASの容量履歴を古い順(グラフ描画向き)で返す。

    **(不具合修正で新設)** NASカードをタップしても容量の履歴を見る手段が無かった。
    `nas_monitor.py`が定期的に書き込む`nas_records`(`timestamp`/`percent`/
    `used_gb`/`free_gb`/`total_gb`)から直近`limit`件を取得する。

    **(新機能)** `days`を指定すると、件数ではなく**直近`days`日(JST)の全件**を返す
    (`limit`は無視)。NAS容量グラフの期間切替(7/30/90日)用。timestampは文字列で
    オフセット付きの行も混在しうるため、SQL側は1日の余裕を持たせて粗く絞り、
    正確な期間での絞り込みはJST変換後に行う(`_sensor_range_clause`と同じ方針)。
    """
    table_name = getattr(config, "SQLITE_TABLE_NAS", "nas_records")
    if days is None:
        query = (
            f"SELECT timestamp, percent, used_gb, free_gb, total_gb FROM {table_name} "  # table_nameはconfig由来
            "ORDER BY timestamp DESC LIMIT ?"
        )
        df = load_data_from_db(query, params=(int(limit),))
    else:
        now = datetime.now(pytz.timezone("Asia/Tokyo"))
        lower = (now - timedelta(days=int(days) + 1)).date().isoformat()
        query = (
            f"SELECT timestamp, percent, used_gb, free_gb, total_gb FROM {table_name} "  # table_nameはconfig由来
            "WHERE timestamp >= ? ORDER BY timestamp DESC"
        )
        df = load_data_from_db(query, params=(lower,))
        if not df.empty:
            df = df[df["timestamp"] >= now - timedelta(days=int(days))]
    if df.empty:
        return df
    return df.sort_values("timestamp").reset_index(drop=True)

def _generic_data_tables() -> frozenset[str]:
    """`load_generic_data`が読んでよいテーブル名(`config.SQLITE_TABLE_*`の定数)。
    テーブル名は`?`にバインドできないため、許可リストで照合してから文字列に埋め込む。"""
    return frozenset(
        value for name, value in vars(config).items()
        if name.startswith("SQLITE_TABLE_") and isinstance(value, str) and value.isidentifier()
    )


def load_generic_data(table_name: str, limit: int = 500) -> pd.DataFrame:
    """指定テーブルからデータを取得（汎用）。

    #991 (M-5-4): `table_name`は`config.SQLITE_TABLE_*`に定義されたものだけを受け付ける
    (それ以外は`ValueError`)。`limit`は`?`にバインドする。"""
    if table_name not in _generic_data_tables():
        raise ValueError(f"load_generic_data: 許可されていないテーブル名です: {table_name!r}")
    query = f"SELECT * FROM {table_name} ORDER BY timestamp DESC LIMIT ?"  # 許可リスト照合済み
    return load_data_from_db(query, params=(int(limit),))

def _classify_power_device_type(row) -> str:
    """power_usage の1行を "Nature Remo E Lite"(スマートメーター全体) か "Plug"(個別家電)に分類する。

    #829: device_category(migrations/0020以降、書き込み時点でnature_remo_monitor.py/
    switchbot_power_monitor.pyが明示)を最優先で使う。マイグレーション適用前に書かれた
    古い行はdevice_categoryがNoneなので、その行に限り従来のdevice_name文字列判定
    (Nature Remoアプリのニックネームに"Remo"を含むか)にフォールバックする。
    """
    category = row.get("device_category")
    if category == "smart_meter":
        return "Nature Remo E Lite"
    if category == "plug":
        return "Plug"
    name = row.get("device_name")
    return "Nature Remo E Lite" if name and "Remo" in str(name) else "Plug"


def _sensor_range_clause(limit: int, day: date | None) -> tuple[str, tuple]:
    """`load_sensor_data`の3クエリ共通の「WHERE ... ORDER BY ... LIMIT」部分と、そのバインド値を返す。

    `day`指定時は、その日(JST)の記録を件数制限なしで取る。timestampは文字列で、
    オフセット付き(UTC等)の行も混在しうるため、SQL側では前後1日の余裕を持たせた
    日付文字列で粗く絞り(`day`は`date`型なので`isoformat()`の値は安全)、
    正確なJST日付での絞り込みは`load_sensor_data`がJST変換後に行う。
    """
    if day is None:
        return "ORDER BY timestamp DESC LIMIT ?", (int(limit),)
    lower = (day - timedelta(days=1)).isoformat()
    upper = (day + timedelta(days=2)).isoformat()
    return "WHERE timestamp >= ? AND timestamp < ? ORDER BY timestamp DESC", (lower, upper)


def load_sensor_data(limit: int = 5000, day: date | None = None) -> pd.DataFrame:
    """
    新旧テーブルからセンサーデータを統合して取得する
    Target Tables: device_records, switchbot_meter_logs, power_usage

    `day`を指定すると、`limit`によらず**その日(JST)の記録だけ**を全件返す
    (見守りページのログの日付フィルタ用)。指定しない場合は従来どおり新しい順に
    `limit`件。
    """
    range_clause, range_params = _sensor_range_clause(limit, day)
    # 1. Legacy / Others (開閉センサー等)
    query_legacy = f"""
        SELECT timestamp, device_id, device_name, device_type,
               temperature_celsius, humidity_percent, power_watts,
               contact_state, movement_state, brightness_state
        FROM device_records
        {range_clause}
    """
    df_legacy = load_data_from_db(query_legacy, params=range_params)

    # 2. SwitchBot Meter Logs (New: 温湿度)
    query_meter = f"""
        SELECT timestamp, device_id, device_name, 
               temperature as temperature_celsius, 
               humidity as humidity_percent
        FROM {config.SQLITE_TABLE_SWITCHBOT_LOGS}
        {range_clause}
    """
    df_meter = load_data_from_db(query_meter, params=range_params)
    if not df_meter.empty:
        df_meter["device_type"] = "Meter"

    # 3. Power Usage (New: 電力)
    # #829: device_category(書き込み時点でnature_remo_monitor.py/switchbot_power_monitor.pyが
    # 明示する種別。migrations/0020)があればそれを優先する。無い(マイグレーション適用前に
    # 書かれた古い行)場合だけ、従来のdevice_name文字列判定にフォールバックする
    # (このフォールバック自体がRemoというニックネーム依存で外れうる不具合の原因だったため、
    # 新しい行はdevice_categoryで確実に判定できるようにした)。
    query_power = f"""
        SELECT timestamp, device_id, device_name, device_category,
               wattage as power_watts
        FROM {config.SQLITE_TABLE_POWER_USAGE}
        {range_clause}
    """
    df_power = load_data_from_db(query_power, params=range_params)
    if not df_power.empty:
        df_power["device_type"] = df_power.apply(_classify_power_device_type, axis=1)
        df_power = df_power.drop(columns=["device_category"])

    # --- 統合 ---
    # Issue #491: df_meter/df_powerはdf_legacyが持つ列(contact_state等)の一部を
    # 欠いている。単純にreindexで列を揃えるだけだと、新たに追加された列が
    # 全NaNのfloat64として作られ、df_legacy側の同名列(object dtypeの文字列)と
    # concatする際にdtypeが定まらず、pd.concatがFutureWarning(「空/全NAの列を
    # 除外してdtypeを決定する挙動は将来変更される」)を出していた。列ごとに
    # 想定dtypeを明示してキャストしておくことで、concat側のdtype推測
    # (将来変更される経路)を経由させず、この警告の対象外にする。
    _SENSOR_COLUMN_DTYPES = {
        "timestamp": "object",
        "device_id": "object",
        "device_name": "object",
        "device_type": "object",
        "temperature_celsius": "float64",
        "humidity_percent": "float64",
        "power_watts": "float64",
        "contact_state": "object",
        "movement_state": "object",
        "brightness_state": "object",
    }
    df_list = []
    for df in (df_legacy, df_meter, df_power):
        if not df.empty:
            df_list.append(df.reindex(columns=list(_SENSOR_COLUMN_DTYPES)).astype(_SENSOR_COLUMN_DTYPES))

    if not df_list:
        return pd.DataFrame()

    df_merged = pd.concat(df_list, ignore_index=True)
    
    if "timestamp" in df_merged.columns:
        df_merged["timestamp"] = pd.to_datetime(df_merged["timestamp"])
        df_merged = df_merged.sort_values("timestamp", ascending=False).reset_index(drop=True)

    if day is not None:
        # SQL側は前後1日の余裕を持たせた粗い絞り込みなので、JSTの暦日で正確に絞る。
        if "timestamp" in df_merged.columns:
            df_merged = df_merged[df_merged["timestamp"].dt.date == day].reset_index(drop=True)
        return apply_friendly_names(df_merged)

    return apply_friendly_names(df_merged).head(limit)

# 電気代の単価(円/kWh)。概算なので固定値。環境変数 ELECTRICITY_YEN_PER_KWH で変えられる
# (既定31。config.ELECTRICITY_YEN_PER_KWH)。
ELECTRICITY_YEN_PER_KWH = config.ELECTRICITY_YEN_PER_KWH


def calculate_monthly_cost_cumulative() -> int:
    """今月の電気代概算(月初から今まで)。"""
    now = datetime.now(pytz.timezone("Asia/Tokyo"))
    return _calculate_cost_between(_start_of_month(now), now)


def calculate_daily_cost_series(days: int = 14) -> list[tuple[date, int]]:
    """直近`days`日分(当日を含む)の電気代概算を日ごとに算出する(新しい順、先頭が今日)。

    **(不具合修正)** くらしページの「今月の電気代」カードをタップしても、以前は
    同じカードをもう一度表示するだけで詳細と呼べる情報が無かった。この関数が
    その詳細(直近の日別推移)を提供する。当日分(先頭行)は日が変わるまでの
    途中経過であり、他の日と単純比較すると必ず低く見える点に注意。
    """
    now = datetime.now(pytz.timezone("Asia/Tokyo"))
    results: list[tuple[date, int]] = []
    for offset in range(days):
        day_moment = now - timedelta(days=offset)
        day_start = day_moment.replace(hour=0, minute=0, second=0, microsecond=0)
        day_end = now if offset == 0 else day_start + timedelta(days=1) - timedelta(seconds=1)
        results.append((day_start.date(), _calculate_cost_between(day_start, day_end)))
    return results


def calculate_last_month_cost_same_point() -> int:
    """先月の同じ時点までの電気代概算。

    「今月いくら使ったか」だけでは高いのか安いのか判断できないため、比較対象として
    先月の月初〜「今と同じ日・同じ時刻」までを同じ方法で集計する。

    先月に同じ日が無い場合(3/31 → 2/31)は先月の末日に丸める。
    """
    now = datetime.now(pytz.timezone("Asia/Tokyo"))
    end_of_last_month = _start_of_month(now) - timedelta(seconds=1)
    day = min(now.day, end_of_last_month.day)
    same_point = end_of_last_month.replace(
        day=day, hour=now.hour, minute=now.minute, second=now.second, microsecond=0
    )
    return _calculate_cost_between(_start_of_month(same_point), same_point)


def _start_of_month(moment: datetime) -> datetime:
    # L-L2 (#410): microsecond=0 を指定しないと isoformat() に微秒がそのまま残り
    # (例 "...T00:00:00.123456+09:00")、月初ちょうど0時(微秒無し)のDBレコードが
    # 文字列比較で「月初未満」と判定され集計から漏れる
    # (SQLiteの文字列比較では"+09:00"より"."の方が大きい)。
    return moment.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def load_smart_meter_rows(start: datetime, end: datetime) -> pd.DataFrame:
    """期間内のスマートメーター(住宅全体の消費電力)の記録を、古い順で返す。
    列は`device_id`/`timestamp`(JST)/`power_watts`。電気代の概算(`_calculate_cost_between`)と
    電力分析(`power_analysis_service`)が共通で使う。記録が無ければ空のDataFrame。"""
    start_of_month = start.isoformat()
    end_iso = end.isoformat()

    # 1. 新テーブル (power_usage) から取得
    # #170: power_usageにはスマートメーター(全体消費)と各プラグ(個別家電)が
    # 同居しており、プラグの消費電力はスマートメーターの計測値に既に
    # 含まれる部分集合である。デバイスを絞らず全行を合算するとプラグ分が
    # 二重計上されるため、スマートメーターの行のみに絞る。
    # #829: 以前は device_name に "Remo" を含むかだけで判定していたが、これは
    # Nature Remoアプリでユーザーが設定したニックネーム次第で外れ、ニックネームが
    # "Remo" を含まない環境では本クエリが恒常的に0件になり電気代が0円表示に
    # なっていた(電気代集計にだけこの警告が無く気づけなかった)。書き込み時点で
    # 明示される device_category(migrations/0020以降)を優先し、それが無い
    # (マイグレーション適用前の古い)行だけ従来のdevice_name判定にフォールバックする。
    query = f"""
        SELECT device_id, timestamp, wattage as power_watts
        FROM {config.SQLITE_TABLE_POWER_USAGE}
        WHERE timestamp >= ? AND timestamp <= ?
          AND (
            device_category = 'smart_meter'
            OR (device_category IS NULL AND device_name LIKE '%Remo%')
          )
        ORDER BY timestamp ASC
    """
    df = load_data_from_db(query, params=(start_of_month, end_iso))

    # 2. 新テーブルが空なら旧テーブル (device_records) へフォールバック
    if df.empty:
        query_old = """
            SELECT device_id, timestamp, power_watts FROM device_records
            WHERE device_type = 'Nature Remo E Lite'
              AND timestamp >= ? AND timestamp <= ?
            ORDER BY timestamp ASC
        """
        df = load_data_from_db(query_old, params=(start_of_month, end_iso))
    return df


def _calculate_cost_between(start: datetime, end: datetime) -> int:
    """期間内のスマートメーターの記録から電気代を概算する。"""
    try:
        df = load_smart_meter_rows(start, end)

        if df.empty:
            return 0

        # #170: 複数拠点のスマートメーター等、複数device_idの行が時系列で混在した
        # ままdiff()を取ると、直前行が別デバイスの場合に誤った時間幅(2台のメーターの
        # 記録間隔)が計算に使われる(device_idでのグループ化がない)。device_idごとに
        # グループ化してdiff()を取ってから合算する。
        if "device_id" in df.columns:
            df["time_diff"] = df.groupby("device_id", dropna=False)["timestamp"].diff().dt.total_seconds() / 3600
        else:
            df["time_diff"] = df["timestamp"].diff().dt.total_seconds() / 3600
        df = df.dropna(subset=["time_diff"])
        df = df[df["time_diff"] <= 1.0]

        df["kwh"] = (df["power_watts"] / 1000) * df["time_diff"]
        return int(df["kwh"].sum() * ELECTRICITY_YEN_PER_KWH)
    except Exception as e:
        logger.error(f"Cost Calc Error: {e}")
        return 0


def load_power_rows(device_id: str, start: datetime, end: datetime) -> pd.DataFrame:
    """指定した機器(`power_usage.device_id`)の消費電力の記録を、古い順で返す。
    列は`device_id`/`timestamp`(JST)/`power_watts`。個別家電(テレビのプラグ等)の分析用。
    値は`?`にバインドする。記録が無ければ空のDataFrame。"""
    return load_data_from_db(
        f"SELECT device_id, timestamp, wattage as power_watts FROM {config.SQLITE_TABLE_POWER_USAGE} "
        "WHERE device_id = ? AND timestamp >= ? AND timestamp <= ? ORDER BY timestamp ASC",
        params=(device_id, start.isoformat(), end.isoformat()),
    )


def load_weather_range(start: date, end: date, location: str) -> pd.DataFrame:
    """`start`〜`end`(両端を含む)の日次の気温を返す。列は`date`(`YYYY-MM-DD`)/`min_temp`/`max_temp`/`weather_desc`。
    `weather_history`は`monitors/weather_monitor.py`が書く。記録が無い・読めないときは空のDataFrame。"""
    try:
        conn = get_ro_db_connection()
        try:
            return pd.read_sql_query(
                "SELECT date, min_temp, max_temp, weather_desc FROM weather_history "
                "WHERE location = ? AND date >= ? AND date <= ? ORDER BY date ASC",
                conn, params=(location, start.isoformat(), end.isoformat()),
            )
        finally:
            conn.close()
    except Exception as e:  # noqa: BLE001 (天気が読めなくても電力の分析は続ける)
        logger.error(f"Weather Range Load Error: {e}")
        return pd.DataFrame()


def load_weather_history(days: int = 40, location: str = "伊丹") -> pd.DataFrame:
    # L-L2 (#410): naive datetime.now()はサーバーのローカルタイムゾーン(環境依存)を
    # 使うため、他関数(get_today_date_str等)が前提とするJSTと日付境界がズレうる。
    # JSTで明示的に現在時刻を取得する。
    start_date = (datetime.now(pytz.timezone("Asia/Tokyo")) - timedelta(days=days)).strftime("%Y-%m-%d")
    query = """
        SELECT date, min_temp, max_temp, weather_desc, umbrella_level 
        FROM weather_history 
        WHERE location = ? AND date >= ?
    """
    conn = get_ro_db_connection()
    try:
        df = pd.read_sql_query(query, conn, params=(location, start_date))
        return df
    except Exception as e:
        logger.error(f"Weather Load Error: {e}")
        return pd.DataFrame()
    finally:
        conn.close()

def load_yearly_temperature_stats(year: int, location: str = "伊丹") -> pd.DataFrame:
    """指定年の外気温と室温(伊丹)の日次統計を取得"""
    conn = get_ro_db_connection()
    try:
        start_date = f"{year}-01-01"
        end_date = f"{year}-12-31"

        q_weather = """
            SELECT date, max_temp as out_max, min_temp as out_min
            FROM weather_history
            WHERE location = ? AND date >= ? AND date <= ?
        """
        df_weather = pd.read_sql_query(q_weather, conn, params=(location, start_date, end_date))
        
        # 部屋(`room`)付きの温湿度計(例: 伊丹のWIC)は拠点の室温に混ぜない(ダッシュボードの
        # 室温カードと同じ扱い。混ぜると最高・最低が部屋の違いで広がる)
        itami_ids = [
            d["id"] for d in config.MONITOR_DEVICES
            if d.get("location") == location and not d.get("room")
        ]
        if not itami_ids:
            return df_weather
            
        ids_placeholders = ",".join("?" * len(itami_ids))
        range_params = (start_date, f"{end_date}T23:59:59", *itami_ids)

        q_new = f"""
            SELECT substr(timestamp, 1, 10) as date, MAX(temperature) as in_max, MIN(temperature) as in_min
            FROM {config.SQLITE_TABLE_SWITCHBOT_LOGS}
            WHERE timestamp >= ? AND timestamp <= ?
            AND device_id IN ({ids_placeholders}) AND temperature IS NOT NULL GROUP BY date
        """
        q_old = f"""
            SELECT substr(timestamp, 1, 10) as date, MAX(temperature_celsius) as in_max, MIN(temperature_celsius) as in_min
            FROM device_records
            WHERE timestamp >= ? AND timestamp <= ?
            AND device_id IN ({ids_placeholders}) AND temperature_celsius IS NOT NULL GROUP BY date
        """
        
        df_new = pd.DataFrame()
        try: df_new = pd.read_sql_query(q_new, conn, params=range_params)
        except Exception: pass  # #953: 意図的。新旧どちらかのテーブルが無い環境では片方だけで集計する
            
        df_old = pd.DataFrame()
        try: df_old = pd.read_sql_query(q_old, conn, params=range_params)
        except Exception: pass  # #953: 意図的。上と同じ(旧テーブル不在時)

        if not df_new.empty and not df_old.empty:
            df_sensor = pd.concat([df_new, df_old]).groupby("date").agg({"in_max": "max", "in_min": "min"}).reset_index()
        elif not df_new.empty:
            df_sensor = df_new
        else:
            df_sensor = df_old

        if df_weather.empty and df_sensor.empty:
            return pd.DataFrame()
        if df_weather.empty: df_merged = df_sensor
        elif df_sensor.empty: df_merged = df_weather
        else: df_merged = pd.merge(df_weather, df_sensor, on="date", how="outer")

        return df_merged.sort_values("date")
    except Exception as e:
        logger.error(f"Yearly Temp Load Error: {e}")
        return pd.DataFrame()
    finally:
        conn.close()

# ==========================================
# System Stats & Utils
# ==========================================

def get_disk_usage() -> Optional[Dict[str, float]]:
    """ディスク使用量を取得"""
    try:
        total, used, free = shutil.disk_usage("/")
        return {
            "total_gb": total // (2**30),
            "used_gb": used // (2**30),
            "free_gb": free // (2**30),
            "percent": (used / total) * 100,
        }
    except Exception as e:
        logger.error(f"Disk usage check failed: {e}")
        return None

# Issue #651: ダッシュボードから呼ぶ外部コマンド(free/journalctl)の待ち時間上限(秒)。
# journalctl -n 5000 が応答しない場合にダッシュボードのリクエストを無限に固めない。
SUBPROCESS_TIMEOUT_SEC: int = 30


def get_memory_usage() -> Optional[Dict[str, float]]:
    """メモリ使用状況を取得"""
    try:
        res = subprocess.run(["free", "-m"], capture_output=True, text=True, check=False, timeout=SUBPROCESS_TIMEOUT_SEC)
        lines = res.stdout.strip().split("\n")
        if len(lines) >= 2:
            parts = lines[1].split()
            total = int(parts[1])
            used = int(parts[2])
            available = int(parts[6])
            percent = (used / total) * 100 if total > 0 else 0
            return {
                "total_mb": total,
                "used_mb": used,
                "available_mb": available,
                "percent": percent,
            }
    except Exception as e:
        logger.error(f"Memory check failed: {e}")
    return None

def get_system_logs(lines: int = 50, priority: Optional[str] = None, target_date: Optional[date] = None) -> str:
    """Systemdのログを取得"""
    try:
        cmd = ["journalctl", "-u", "home_system.service", "--no-pager"]
        if target_date:
            since_str = f"{target_date} 00:00:00"
            until_str = f"{target_date} 23:59:59"
            cmd.extend(["--since", since_str, "--until", until_str, "-n", "5000"])
        else:
            cmd.extend(["-n", str(lines)])
        if priority:
            cmd.extend(["-p", priority])

        res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=SUBPROCESS_TIMEOUT_SEC)
        return res.stdout
    except Exception as e:
        return f"ログ取得エラー: {e}"