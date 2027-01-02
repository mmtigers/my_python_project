## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `monitors/health_watch.py` |
| 言語 | Python |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |
| 解析基準コミット | `0e15b41` (+ Issue #735 のチェック2追加、+ Issue #700 のチェック追加、+ 常時録画停止検知のチェック追加、+ 前記3件の統合によるチェック番号の振り直し、+ Issue #747 のチェック11(参照整合性)追加、+ Issue #783 のチェック12(実機チェックアウトの遅れ検知)追加、+ Issue #1033 のチェック14(Python版の不一致検知)追加、+ Issue #775 の層3(外部デッドマンスイッチ)追加、+ チェック13(稼働コードの鮮度=再起動漏れ検知)追加) |

## 関連ドキュメント

* [config.md](./config.md) - `LOG_DIR`, `NAS_MOUNT_POINT`の設定値を提供
* [logger.md](./logger.md) - `setup_logging`の実体
* [notification_service.md](./notification_service.md) - `send_push`の実体
* [log_analyzer.md](./log_analyzer.md) - ログ走査に流用する`LogAnalyzer`クラスの実体
* [server_watchdog.md](./server_watchdog.md) - 同種のサービス監視（ただし`home_system.service`と同一プロセスツリー内で稼働）との棲み分けはdocstring参照
* [unified_server.md](./unified_server.md) - **（Issue #735 で追加）** チェック2のHTTPプローブが叩く`GET /health`（readiness。マイグレーション失敗時は503）と`GET /api/quest/data`の実体
* [quest_data.md](./quest_data.md) - **（Issue #700 で追加）** チェック9が比較するマスタ定義（`QUESTS`）の定義元
* [database.md](./database.md) - **（Issue #700 で追加）** チェック9が使う読み取り専用接続`get_ro_connection`の実体
* [sync_strict.md](./sync_strict.md) - **（Issue #700 で追加）** 乖離の「修正」側。検知(本ファイル)と同期(`sync_strict.py --if-stale`)は責務を分けている
* [quest_master_sync_marker.md](./quest_master_sync_marker.md) - **（Issue #700 で追加）** 同期側の冪等判定。本ファイルはマーカーを見ずDBとコードを直接比較する
* [switchbot_service.md](./switchbot_service.md) - チェック15が読む`config.TV_UNGRACEFUL_CUT_FILE`の書き手（`turn_off_tv_gracefully`／`_record_tv_cut_outcome`）
* [tv_lock_monitor.md](./tv_lock_monitor.md) - チェック15が検知する事象の影響先（13:59スロットのプラグ`turnOn`でテレビがオンへ復帰する）
* [db_retention_service.md](./db_retention_service.md) - チェック16が使う`recent_backup`の実体
* [note_backup_service.md](./note_backup_service.md) - チェック18が使う`stale_projects`の実体
* [backup_service.md](./backup_service.md) - チェック16が見張るバックアップの作り手
* 運用設計: `docs/runbooks/raspi_claude_log_monitoring.md`（層1としての位置づけ・cron登録・死活監視との組み合わせ）

## 2. ファイルの概要

ラズパイの一次ヘルスチェックを行うcron想定のスクリプト。`home_system.service`の稼働状態、**unified_serverがHTTPに応答し、DBまで到達する経路も200を返すか(チェック2・Issue #735)**、journalctlのエラーログ、アプリログのERROR行、ディスク/メモリ使用率、NASマウント、実機構成(crontab/systemd/logrotate)とリポジトリ`deploy/`配下の一致(チェック8・構成ドリフト検知)、`quest_data.QUESTS`と実機DBの`quest_master`の一致(チェック9・マスタデータのドリフト検知)、カメラごとの常時録画(NVR)が止まっていないか(チェック10)、参照整合性が破れていないか(チェック11・Issue #747)、**実機のチェックアウトが upstream より遅れていないか(チェック12・Issue #783)**、**稼働中のサーバープロセスが起動後に更新されたコードを読み込めていないか(チェック13・再起動漏れの検知)**、**TVプラグを切るときにテレビを消せたか確認できていたか(チェック15)**、**DBバックアップが毎日作られているか(チェック16)** の各項目を決定論的にチェックし、異常があればDiscordのerrorチャンネルへ要約を通知する。前回チェック時刻をマーカーファイルで管理してログ走査の重複を防ぎ、同一の異常セットが継続する間は再通知を6時間抑制する。自動復旧(systemctl restart等)は行わない。**Issue #339(層2)**: `config.HEALTH_WATCH_INVESTIGATE_HOOK`にスクリプトパスが設定されている場合のみ、通知と同じ抑制の内側で自動調査フック(`scripts/claude_investigate.sh`)を`_fire_investigate_hook()`によりfire-and-forget起動する。未設定(既定)なら従来どおり検知・通知のみ。**Issue #775(層3)**: `run_checks`が完走するたびに(anomaliesの有無を問わず)`_ping_deadman_switch()`が`config.HEALTH_WATCH_DEADMAN_PING_URL`(healthchecks.io等)へハートビートを送る。Pi自体の電源断・SDカード故障・ネットワーク断・systemdごと巻き込むハングでcron自体が動かなくなると、通知を出す主体そのものが止まり上記チェックのDiscord通知が一切届かなくなる。この「静かに死ぬ」経路を、外部サービス側のハートビート途絶検知(通知経路はDiscordに依存しない)で塞ぐ。未設定(既定)なら送信しない。**Issue #735 / AUDIT-005(チェック2)**: 既存のチェック1(`systemctl is-active`)も`server_watchdog`(`systemctl` + `pgrep`)も「プロセスが生きているか」しか見ておらず、マイグレーション失敗・DB破損・SQLiteの恒久ロック・イベントループ停止のような「プロセスは生存しているが全APIが500」という状態をどの監視も検知できなかった。本スクリプトはcron駆動でサーバーのプロセスツリーから完全に独立した唯一の監視であるため、ここに`check_api_responsive`によるHTTPプローブを追加した。**常時録画停止検知(チェック10)**: 録画は`nvr-*.service`のffmpegが担うが、2026-08〜09にparkingカメラが計12日ほど再起動ループしていても誰にも通知されなかった。カメラごとの録画フォルダの最新セグメント(ファイル名の時刻、CIFSではmtimeが書き込み中は進まないため)が`RECORDING_STALE_SEC`(30分)より古ければ異常とする。**Issue #700(チェック10)**: `quest_data.py`から退役させたクエストが実機の`quest_master`に残り続け、移設先(「きょうのすごろく」のステップ報酬)と二重報酬になっていた事故を受け、コードとDBの乖離を検知する項目を追加した。**検知のみで自動修正はしない**（同期の実行は`sync_strict.py --if-stale`の責務）。
* 根拠: モジュールdocstring (行番号: 9〜23 / 抜粋: "9. 実機構成(crontab / systemdユニット / logrotate設定)がリポジトリの deploy/ 配下と\n     一致しているか(構成ドリフト検知。", "10. `quest_data.QUESTS` と実機DBの `quest_master` が一致しているか")
* 根拠: モジュールdocstring (行番号: 41 / 抜粋: "層2(Issue #339): config.HEALTH_WATCH_INVESTIGATE_HOOK にスクリプトパスが\n設定されている場合のみ、通知と同じ抑制の内側で自動調査フック")

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `datetime` | 標準 | マーカー時刻の読み書き・経過時間計算 | 根拠: [インポート宣言] (行番号: 55 / 抜粋: "import datetime") |
| `difflib` | 標準 | 構成ファイル差分の要約(`unified_diff`) | 根拠: [インポート宣言] (行番号: 56 / 抜粋: "import difflib") |
| `glob` | 標準 | `logs/*.log`・`deploy/systemd/*.service`等のパターンマッチング | 根拠: [インポート宣言] (行番号: 58 / 抜粋: "import glob") |
| `hashlib` | 標準 | 異常セットのフィンガープリント生成 | 根拠: [インポート宣言] (行番号: 59 / 抜粋: "import hashlib") |
| `core.state_file`（Issue #661 で `json` の直接importを置き換え） | ローカルモジュール | マーカーファイル・再通知抑制状態ファイルの原子的な読み書き(`read_text`/`write_text_atomic`/`read_json`/`write_json_atomic`) | 根拠: [インポート宣言] (行番号: 75 / 抜粋: "from core import state_file") |
| `os` | 標準 | パス操作・マウント確認 | 根拠: [インポート宣言] (行番号: 60 / 抜粋: "import os") |
| `shutil` | 標準 | ディスク使用量取得 | 根拠: [インポート宣言] (行番号: 62 / 抜粋: "import shutil") |
| `sqlite3` | 標準 | **（Issue #700 で追加）** チェック9でDB/テーブル不在・一時的なロックを`OperationalError`として識別する | 根拠: [インポート宣言] (行番号: 63 / 抜粋: "import sqlite3") |
| `subprocess` | 標準 | `systemctl`/`journalctl`/`free`の実行 | 根拠: [インポート宣言] (行番号: 64 / 抜粋: "import subprocess") |
| `services.db_retention_service` | 自作 | **（チェック16で追加）** 最新バックアップの古さの判定(`recent_backup`) | 根拠: [インポート宣言] (行番号: 79 / 抜粋: "from services import db_retention_service, recording_status_service") |
| `sys` | 標準 | パス追加・終了コード返却 | 根拠: [インポート宣言] (行番号: 65 / 抜粋: "import sys") |
| `requests` | 外部 | **（Issue #735 で追加）** チェック2のHTTPプローブ | 根拠: [インポート宣言] (行番号: 69 / 抜粋: "import requests") |
| `typing` | 標準 | 型ヒント(`List`, `Optional`, `Tuple`) | 根拠: [インポート宣言] (行番号: 66 / 抜粋: "from typing import List, Optional, Tuple") |
| `config` | 自作 | `LOG_DIR`, `NAS_MOUNT_POINT`の取得 | 根拠: [インポート宣言] (行番号: 73 / 抜粋: "import config") |
| `core.logger` | 自作 | ロガーのセットアップ | 根拠: [インポート宣言] (行番号: 77 / 抜粋: "from core.logger import setup_logging") |
| `services.notification_service` | 自作 | 異常通知の送信 | 根拠: [インポート宣言] (行番号: 80 / 抜粋: "from services.notification_service import send_push") |
| `monitors.log_analyzer` | 自作 | ログ走査ロジックの流用 | 根拠: [インポート宣言] (行番号: 84 / 抜粋: "from monitors.log_analyzer import LogAnalyzer") |
| `quest_data` | 自作 | **（Issue #700 で追加）** チェック9の比較元`QUESTS` | 根拠: [インポート宣言] (行番号: 74 / 抜粋: "import quest_data") |
| `core.database.get_ro_connection` | 自作 | **（Issue #700 で追加）** チェック9の読み取り専用DB接続 | 根拠: [インポート宣言] (行番号: 76 / 抜粋: "from core.database import get_ro_connection") |

なお、インポートに先立ち親ディレクトリを`sys.path`へ追加している（根拠: [パス操作] (行番号: 71 / 抜粋: "sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))")）。

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `config.HEALTH_WATCH_PROBE_BASE_URL` / `..._TIMEOUT_SEC` / `..._DB_TIMEOUT_SEC` | **（Issue #735 で追加）** 外部ファイル(`config.py`・`.env`)で定義されており実値が不明。 | 根拠: [変数参照] (行番号: 300, 302〜303 / 抜粋: "base = config.HEALTH_WATCH_PROBE_BASE_URL.rstrip(\"/\")") |
| `config.HEALTH_WATCH_DEADMAN_PING_URL` / `..._TIMEOUT_SEC` | **（Issue #775 で追加）** 外部ファイル(`config.py`・`.env`)で定義されており実値が不明。既定は空文字(未設定=送信しない)。 | 根拠: [変数参照] (行番号: 763, 768 / 抜粋: "url = config.HEALTH_WATCH_DEADMAN_PING_URL") |
| `config.LOG_DIR` / `config.NAS_MOUNT_POINT` | 外部ファイルで定義されており具体的な値が不明。 | 根拠: [変数参照] (行番号: 45, 47, 114, 158 / 抜粋: "os.path.join(config.LOG_DIR, ...)") |
| `setup_logging` | ロガーの具体的な設定が不明。 | 根拠: [関数呼び出し] (行番号: 38 / 抜粋: 'logger = setup_logging("health_watch")') |
| `send_push` | 送信処理の内部実装・エラー挙動が不明。 | 根拠: [関数呼び出し] (行番号: 225 / 抜粋: 'send_push([{"type": "text", "text": msg}], target="discord", channel="error")') |
| `LogAnalyzer` | 走査キーワード・タイムスタンプ解析の実装詳細は別ファイル。 | 根拠: [クラス利用] (参照: _journal_stdio_errors / 抜粋: "analyzer = LogAnalyzer(days_back=0)") |
| 外部コマンド `systemctl`/`journalctl`/`free`/`crontab` | OS側コマンドの出力仕様に依存。 | 根拠: [外部コマンド実行] (行番号: 100〜103, 112〜119, 184, 243 / 抜粋: 'subprocess.run(["systemctl", "is-active", ...])', 'subprocess.run(["crontab", "-l"], ...)') |
| `quest_data.QUESTS` の内容 | **（Issue #700 で追加）** マスタ定義の実体は別ファイルで、ローカルオーバーレイの有無でも変わりうる。本ファイルは`id`の集合だけを参照する | 根拠: [集合生成] (行番号: 358 / 抜粋: 'master_ids = {q["id"] for q in quest_data.QUESTS}') |
| `core.database.get_ro_connection` | **（Issue #700 で追加）** 接続先(`config.SQLITE_DB_PATH`)・タイムアウトの詳細は`core/database.py`側 | 根拠: [DB読み取り] (参照: check_quest_master_drift / 抜粋: "with get_ro_connection() as conn:") |
| 実機側ファイル `/etc/systemd/system/*.service`・`/etc/logrotate.d/*` | 実機に導入済みの構成ファイル。存在・内容は実行環境に依存。 | 根拠: [定数定義] (行番号: 74〜77 / 抜粋: '(os.path.join(HOME_SYSTEM_DIR, "deploy", "systemd"), "*.service", "/etc/systemd/system")') |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### モジュール定数群

* **役割**: 監視対象サービス名(`WATCH_SERVICE_NAME`)、ディスク/メモリ閾値(90.0%)、マーカーファイルパス(`LOG_DIR/.claude_watch_marker`)、再通知抑制状態ファイルパス(`LOG_DIR/.claude_watch_notify_state`)、再通知間隔(6時間)、初回実行時の遡り時間(1時間)、通知抜粋の最大文字数(400)を定義する。加えてチェック8(構成ドリフト検知)用に、リポジトリルート(`REPO_ROOT`、本ファイルの2階層上)、リポジトリ管理のcrontab(`TRACKED_CRONTAB` = `deploy/cron/crontab`)、(リポジトリ側ディレクトリ, globパターン, 実機側導入先)の組(`TRACKED_CONFIG_DIRS`: `MY_HOME_SYSTEM/deploy/systemd/*.service`→`/etc/systemd/system`、`MY_HOME_SYSTEM/deploy/logrotate/*`→`/etc/logrotate.d`)、比較除外ファイル名(`CONFIG_IGNORE_BASENAMES` = `README.md`)、通知に載せる差分行の上限(`DIFF_LINES_LIMIT` = 3)を定義する。**（Issue #700 で追加）** さらにチェック9用に、通知へ載せる`quest_id`の最大件数(`QUEST_ID_LIST_LIMIT` = 8)を定義する。**（チェック10で追加）** 最新の録画セグメント開始時刻をどれだけ古いと「録画停止」とみなすかの閾値(`RECORDING_STALE_SEC` = 30分)を定義する。**（チェック13で追加）** 稼働中プロセスの起動時刻より何秒新しいソースを「古いコードで稼働中」とみなすかの余裕(`STALE_CODE_GRACE_SEC` = 60秒)と、通知に載せるファイル数の上限(`STALE_CODE_FILE_LIMIT` = 3)を定義する。**（Issue #783 / チェック12で追加）** `git fetch` の待ち時間上限(`GIT_FETCH_TIMEOUT_SEC` = 20秒)を、他の外部コマンド用の`SUBPROCESS_TIMEOUT_SEC`(30秒)とは別に定義する（ネットワークへ出るため短めに切る）。
* 根拠: [変数宣言] (行番号: 49〜62, 64〜81, 91 / 抜粋: 'WATCH_SERVICE_NAME: str = "home_system.service"', 'TRACKED_CRONTAB: str = os.path.join(REPO_ROOT, "deploy", "cron", "crontab")', 'QUEST_ID_LIST_LIMIT: int = 8', 'RECORDING_STALE_SEC: int = 30 * 60' ほか)


* **引数/リクエスト**: 該当なし
* 根拠: [変数宣言] (行番号: 41〜53)


* **戻り値/レスポンス**: 該当なし
* 根拠: [変数宣言] (行番号: 41〜53)


* **副作用**: なし
* 根拠: [変数宣言] (行番号: 41〜53)


* **エラーハンドリング**: なし
* 根拠: [変数宣言] (行番号: 41〜53)



### `_read_marker`

* **役割**: マーカーファイルから前回チェック完了時刻(ISO8601)を読み取る。**（Issue #661で修正）** ファイルの読み取り自体は`core/state_file.py`の`read_text`へ委譲し、返ってきた文字列を`datetime.fromisoformat`でパースする形に整理した。
* 根拠: `def _read_marker() -> datetime.datetime:` (行番号: 345 / 抜粋: "def _read_marker() -> datetime.datetime:")


* **引数/リクエスト**: なし
* 根拠: `def _read_marker() -> datetime.datetime:` (行番号: 345 / 抜粋: "def _read_marker() -> datetime.datetime:")


* **戻り値/レスポンス**: `datetime.datetime`。ファイルが無い/空/ISO8601としてパースできない場合は現在時刻から`DEFAULT_LOOKBACK_SEC`(3600秒)遡った時刻。
* 根拠: [フォールバック] (行番号: 358 / 抜粋: "return datetime.datetime.now() - datetime.timedelta(seconds=DEFAULT_LOOKBACK_SEC)")


* **副作用**: マーカーファイルの読み取り（`state_file.read_text`経由）。
* 根拠: [state_fileへの委譲] (行番号: 352 / 抜粋: "raw = state_file.read_text(MARKER_FILE)")


* **エラーハンドリング**: ファイルI/Oの失敗は`state_file.read_text`側が捕捉して警告ログを出し`None`を返す。本関数は加えて`fromisoformat`の`ValueError`を捕捉し、いずれの場合も既定の遡り時刻を返す。
* 根拠: [例外処理] (参照: _read_marker / 抜粋: "except ValueError:")



### `_write_marker`

* **役割**: チェック開始時刻をISO8601文字列でマーカーファイルへ書き込む。**（Issue #661で修正）** 書き込みは`core/state_file.py`の`write_text_atomic`へ委譲し、一時ファイル + `fsync` + `os.replace`による原子的な差し替えになった（途中で電源断・クラッシュしても不完全な内容が残らない）。
* 根拠: `def _write_marker(dt: datetime.datetime) -> None:` (行番号: 361 / 抜粋: "def _write_marker(dt: datetime.datetime) -> None:")


* **引数/リクエスト**: `dt: datetime.datetime`
* 根拠: `def _write_marker(dt: datetime.datetime) -> None:` (行番号: 361 / 抜粋: "def _write_marker(dt: datetime.datetime) -> None:")


* **戻り値/レスポンス**: `None`
* 根拠: `def _write_marker(dt: datetime.datetime) -> None:` (行番号: 361 / 抜粋: "def _write_marker(dt: datetime.datetime) -> None:")


* **副作用**: マーカーファイルの原子的な差し替え（`state_file.write_text_atomic`経由）。
* 根拠: [state_fileへの委譲] (行番号: 362 / 抜粋: "state_file.write_text_atomic(MARKER_FILE, dt.isoformat())")


* **エラーハンドリング**: 例外は`state_file.write_text_atomic`側が捕捉して警告ログを出し`False`を返すため、本関数からは送出されない（**Issue #661 での変更点**: 以前は書き込みの失敗がそのまま呼び出し元へ伝播していた）。
* 根拠: [state_fileへの委譲] (行番号: 362 / 抜粋: "state_file.write_text_atomic(MARKER_FILE, dt.isoformat())")



### `check_service_active`

* **役割**: `systemctl is-active`で`home_system.service`の稼働状態を確認する。
* 根拠: [関数定義] (行番号: 372〜381 / 抜粋: "def check_service_active() -> Optional[str]:")


* **引数/リクエスト**: なし
* 根拠: [関数定義] (行番号: 70)


* **戻り値/レスポンス**: `Optional[str]`。activeでない場合に状態文字列を含む異常メッセージ、activeなら`None`。標準出力が空の場合は状態を"unknown"として扱う。
* 根拠: [戻り値] (行番号: 76〜79 / 抜粋: 'status = res.stdout.strip() or "unknown"')


* **副作用**: 外部コマンド`systemctl`の実行。
* 根拠: [外部コマンド実行] (行番号: 72〜75 / 抜粋: '["systemctl", "is-active", WATCH_SERVICE_NAME]')


* **エラーハンドリング**: 関数内には無し（`subprocess.run`は`check=False`。例外は`run_checks`側で捕捉される）。
* 根拠: [引数指定] (参照: check_service_active / 抜粋: "capture_output=True, text=True, check=False,")



### `check_api_responsive` (**チェック2: HTTPプローブ、Issue #735 / AUDIT-005 で追加**)

* **役割**: `unified_server`に実際にHTTPリクエストを送り、「プロセスは生きているが機能していない」状態を検知する。`GET /health`（readiness。マイグレーション失敗時は503を返す）と`GET /api/quest/data`（DBまで到達する経路。`/health`はDBを触らないため別に確認する）の2本を順に叩き、いずれかが200以外なら異常とする。
* 根拠: [関数定義] (行番号: 528〜558 / 抜粋: "def check_api_responsive() -> Optional[str]:")、[プローブ定義] (行番号: 301〜304 / 抜粋: '("/health", config.HEALTH_WATCH_PROBE_TIMEOUT_SEC),')


* **引数/リクエスト**: なし
* 根拠: [関数定義] (行番号: 528 / 抜粋: "def check_api_responsive() -> Optional[str]:")


* **戻り値/レスポンス**: `Optional[str]`。2本とも200なら`None`。200以外なら「どのパスが何を返したか」＋レスポンス本文の先頭200文字（改行を空白に置換）を含む異常メッセージ。接続不能・タイムアウト等の`requests.exceptions.RequestException`は例外を送出せず、例外クラス名を含む異常メッセージとして返す。
* 根拠: [戻り値] (行番号: 306〜311 / 抜粋: 'return f"GET {path} が {res.status_code} を返しました: {body}"')


* **副作用**: 外部へのHTTPリクエスト（既定では`http://127.0.0.1:8000`。ループバックのため実質ローカルのみ）。
* 根拠: [HTTP呼び出し] (行番号: 551 / 抜粋: "res = requests.get(f\"{base}{path}\", timeout=timeout)")


* **エラーハンドリング**: `requests.exceptions.RequestException`のみ捕捉し、異常メッセージとして返す（**例外のまま送出しないのは意図的**。`run_checks`は例外を`internal_errors`扱いにして通知本文へ載せないため、サーバー停止という最重要の異常が通知されなくなる）。
* 根拠: [例外処理] (参照: check_api_responsive / 抜粋: "except requests.exceptions.RequestException as e:")



### `check_journal_errors`

* **役割**: `journalctl -u home_system.service` で前回マーカー以降のエラーを確認する。見るのは (1) systemd 自身が `err..emerg` で記録したもの(ユニットの異常終了等)と、(2) サービスの標準出力・標準エラー経由の行のうちエラーと判定されるもの(`_journal_stdio_errors`)の2種類。
* **（2026-09-19 修正）標準出力・標準エラー経由のエラーを見るようにした**: journald はサービスの標準出力・標準エラーの行を priority **info** で記録するため、従来の `-p err..emerg` だけでは一切拾えていなかった。`home_system.service` を `Type=simple`(Issue #646)へ移行して以降、未捕捉例外のトレースバックや basicConfig のままのライブラリログ(`ERROR:zeep...` 等)は journal にしか残らない(以前は `start_all.sh` が `logs/server_boot.log` へリダイレクトしており、`check_app_logs` のキーワード判定で拾えていた。移行後 `server_boot.log` は更新されない)。実機の journal で、移行後に `Traceback` と `ERROR:zeep...` が info で8行残っていたのに、修正前の本チェックは0行だったことを確認している。`_journal_stdio_errors` は `journalctl -o cat -n 2000` の各行を `LogAnalyzer._classify_line` で判定し、`core.logger` の書式(`YYYY-MM-DD HH:MM:SS [LEVEL] ...`)の行は `logs/*.log` 側で `check_app_logs` が見るため二重計上しないよう除外する。`LogAnalyzer.IGNORE_PATTERNS` も適用する。
* 根拠: [関数定義] `def _journal_stdio_errors(since_str: str) -> list[str]:`、[core.logger 書式の除外] `core_logger_line = LogAnalyzer.LEVEL_PATTERNS[0]`(回帰テスト: `tests/test_health_watch.py` の `TestJournalStdioErrors`)
* 根拠: [関数定義] (行番号: 384〜426 / 抜粋: "def check_journal_errors(since: datetime.datetime) -> Optional[str]:")


* **引数/リクエスト**: `since: datetime.datetime`（`--since`に"%Y-%m-%d %H:%M:%S"形式で渡す）
* 根拠: [関数定義] (行番号: 82, 87 / 抜粋: '"--since", since.strftime("%Y-%m-%d %H:%M:%S")')


* **戻り値/レスポンス**: `Optional[str]`。該当行があれば件数と末尾3行の抜粋(最大`SNIPPET_LIMIT`文字)を含むメッセージ、無ければ`None`。"--"で始まる区切り行("-- No entries --"等)は行数に含めない。
* 根拠: [戻り値] (行番号: 92〜99 / 抜粋: 'if ln and not ln.startswith("--")')


* **副作用**: 外部コマンド`journalctl`の実行（最大100行取得）。
* 根拠: [外部コマンド実行] (行番号: 84〜91 / 抜粋: '"-p", "err..emerg", "-n", "100"')


* **エラーハンドリング**: 関数内には無し（例外は`run_checks`側で捕捉される）。
* 根拠: [引数指定] (参照: check_journal_errors / 抜粋: "capture_output=True, text=True, check=False,")



### `check_app_logs`

* **（2026-09-06 品質監査で修正）** `logs/*.log` の走査で `health_watch.log` に加えて `claude_investigate.log`(層2フック `_run_investigation_hook` の出力先)もファイル名で除外する。以前は「`health_watch` を含む行の除外」しか無く、フックの調査結果本文に常在する `ERROR`/`Traceback` 等の語が翌回のチェックで新規エラーとして数えられ、再発報→フック再起動→さらに出力、という自己増殖ループになり得た(本仕様書・runbook では除外済みと記載されていたが未実装だった)。
* 根拠: (参照: check_app_logs / 抜粋: "if os.path.basename(filepath) in (\"health_watch.log\", \"claude_investigate.log\"):\n            continue")

* **役割**: `config.LOG_DIR`配下の`*.log`から前回マーカー以降のエラー行を検出する。キーワード・除外パターン・タイムスタンプ解析は`LogAnalyzer`を流用し、週次の`log_analyzer.py`と判定基準を揃える。エラー(errors > 0)のみを異常とみなし、WARNINGは対象外。
* 根拠: [関数定義] (行番号: 454〜494 / 抜粋: "def check_app_logs(since: datetime.datetime) -> Optional[str]:")


* **引数/リクエスト**: `since: datetime.datetime`（`analyzer.start_date`へ直接代入し「前回マーカー以降」のみを走査対象にする）
* 根拠: [属性代入] (行番号: 462 / 抜粋: "analyzer.start_date = since")


* **戻り値/レスポンス**: `Optional[str]`。エラーのあるファイルがあれば最大5ファイル分のファイル名・件数・最終エラー抜粋(最大120文字)を列挙したメッセージ、無ければ`None`。
* 根拠: [戻り値] (行番号: 134〜142 / 抜粋: 'errors = {f: d for f, d in analyzer.report_data.items() if d["errors"] > 0}')


* **副作用**: `LogAnalyzer._analyze_file`によるログファイル読み取り。自己発火防止のため、(1)インスタンスの`IGNORE_PATTERNS`に"health_watch"を追加し、(2)`health_watch.log`自体は走査対象から除外する。(3) Issue #339層2調査で発覚した誤検知バグの修正として、`LogAnalyzer._is_recent_file`によるmtime足切りを週次の`run_analysis`と同様に適用し、`pip_install.log`のように行に一切タイムスタンプが無く`_analyze_file`側のフィルタが効かないファイルが、中身の更新有無に関わらず毎回無条件に「新規エラー」として再カウントされる状態を防ぐ。
* 根拠: [自己発火対策] (行番号: 118, 120〜121 / 抜粋: 'analyzer.IGNORE_PATTERNS = analyzer.IGNORE_PATTERNS + ["health_watch"]', 'if os.path.basename(filepath) == "health_watch.log":')、[mtime足切り] (参照: check_app_logs / 抜粋: "if not analyzer._is_recent_file(filepath):")


* **エラーハンドリング**: 関数内には無し（例外は`run_checks`側で捕捉される。なお`_analyze_file`自体はファイル単位で例外を握りつぶす実装であることは[log_analyzer.md](./log_analyzer.md)参照）。
* 根拠: [関数定義] (行番号: 107〜142)



### `check_disk_usage`

* **役割**: ルートファイルシステムの使用率を`shutil.disk_usage("/")`で取得し、閾値(90%)超過を判定する。
* 根拠: [関数定義] (行番号: 132〜138 / 抜粋: 'total, used, _free = shutil.disk_usage("/")')


* **引数/リクエスト**: なし
* 根拠: [関数定義] (行番号: 132)


* **戻り値/レスポンス**: `Optional[str]`。使用率が`DISK_THRESHOLD_PERCENT`以上なら使用率を含むメッセージ、未満なら`None`。
* 根拠: [戻り値] (参照: check_disk_usage / 抜粋: "if percent >= DISK_THRESHOLD_PERCENT:")


* **副作用**: なし（読み取りのみ）
* 根拠: [関数定義] (行番号: 132〜138)


* **エラーハンドリング**: 関数内には無し（例外は`run_checks`側で捕捉される）。
* 根拠: [関数定義] (行番号: 132〜138)



### `check_memory_usage`

* **役割**: `free -m`の出力2行目からメモリ使用率(used/total)を計算し、閾値(90%)超過を判定する。
* 根拠: [関数定義] (行番号: 141〜153 / 抜粋: 'res = subprocess.run(["free", "-m"], ...)')


* **引数/リクエスト**: なし
* 根拠: [関数定義] (行番号: 141)


* **戻り値/レスポンス**: `Optional[str]`。使用率が`MEMORY_THRESHOLD_PERCENT`以上ならメッセージ、未満なら`None`。
* 根拠: [戻り値] (参照: check_memory_usage / 抜粋: "if percent >= MEMORY_THRESHOLD_PERCENT:")


* **副作用**: 外部コマンド`free`の実行。
* 根拠: [外部コマンド実行] (行番号: 143 / 抜粋: 'subprocess.run(["free", "-m"], ...)')


* **エラーハンドリング**: 出力が2行未満の場合`RuntimeError`を送出する（`run_checks`側で捕捉される）。
* 根拠: [例外送出] (行番号: 145〜146 / 抜粋: 'raise RuntimeError("free -m の出力を解析できません")')



### `check_nas_mount`

* **役割**: `config.NAS_MOUNT_POINT`がマウントポイントであるかを`os.path.ismount`で確認する。
* 根拠: [関数定義] (参照: check_nas_mount / 抜粋: "if not os.path.ismount(config.NAS_MOUNT_POINT):")


* **引数/リクエスト**: なし
* 根拠: [関数定義] (行番号: 156)


* **戻り値/レスポンス**: `Optional[str]`。マウントされていなければメッセージ、されていれば`None`。
* 根拠: [戻り値] (行番号: 158〜160)


* **副作用**: なし（読み取りのみ）
* 根拠: [関数定義] (行番号: 156〜160)


* **エラーハンドリング**: 関数内には無し（例外は`run_checks`側で捕捉される）。
* 根拠: [関数定義] (行番号: 156〜160)



### `_latest_recording_time` (**チェック10で追加**)

* **(2026-11-12)** 録画ファイル名から開始時刻を読む処理(`_recording_times`)の実装は`services/recording_status_service.recording_times`へ移り、`_recording_times`はそれを呼ぶだけになった(ダッシュボードの「🎥 カメラ」カードが同じ読み方で録画の状態を出すため)。
* 根拠: [関数定義] (行番号: 561 / 抜粋: "def _recording_times(folder: str, now: datetime.datetime) -> list[datetime.datetime]:")

* **役割**: 録画フォルダ内の当日・前日分の`{YYYYMMDD}_*.mp4`を列挙し、ファイル名の新しい順に先頭15文字を`%Y%m%d_%H%M%S`として解釈できた最初のものの時刻(最新セグメントの開始時刻)を返す。CIFS越しに保持期間分を毎回列挙しないよう当日と前日(日付の変わり目用)に絞る。
* 根拠: `def _latest_recording_time(folder: str, now: datetime.datetime) -> datetime.datetime | None:` (行番号: 570)


* **引数/リクエスト**: `folder`(録画フォルダの絶対パス)、`now`(基準時刻。当日・前日の日付算出に使う)
* 根拠: `def _latest_recording_time(folder: str, now: datetime.datetime) -> datetime.datetime | None:` (行番号: 570)


* **戻り値/レスポンス**: `datetime.datetime | None`(JSTのaware datetime。`JST = ZoneInfo("Asia/Tokyo")`を付与)。該当ファイルが無い、または全ファイル名が解釈できなければ`None`。
* 根拠: [戻り値] (抜粋: "return datetime.datetime.strptime(name[:15], \"%Y%m%d_%H%M%S\").replace(tzinfo=JST)", "return None")


* **副作用**: なし（`glob.glob`による読み取りのみ）
* 根拠: [処理] (抜粋: "names.extend(os.path.basename(p) for p in glob.glob(pattern))")


* **エラーハンドリング**: 形式外のファイル名は`ValueError`を捕捉して次の候補へ進む。
* 根拠: [例外処理] (抜粋: "except ValueError:\n            continue")



### `check_recording_stalled` (**チェック10: 常時録画の停止検知で追加**)

* **（Issue #1194 で追加）NAS が応答しない場合の区別**: 録画フォルダの一覧が `OSError` で読めないカメラは「録画が止まっている」に数えず、「NAS の録画フォルダを読めないため、録画の状態を確認できません」として1行にまとめて報告する(CIFS の soft mount は NAS が応答しなくても `ismount` が真のまま)。エラーの文面は通知に載せず警告ログに残す(再通知の抑制のフィンガープリントを安定させるため)。両方あるときは2つのメッセージを改行でつなぐ。
* **（Issue #894/#890 で追加）フラッピング検知**: 直近`RECORDING_FLAP_WINDOW_SEC`(120分)のセグメントが`RECORDING_FLAP_MIN_SEGMENTS`(16本)以上なら「接続が断続的に切れている」として報告する。正常時は120分で12本。2026-10-02のparkingは短いセグメントが大量に作られ続けたため、最新ファイルの古さだけの判定では約13.5時間発報しなかった。時刻の取得は内部ヘルパー`_recording_times`(当日・前日のファイル名時刻を新しい順に返す)に切り出し、`_latest_recording_time`はその先頭を返す。
* **（Issue #1173 で追加）分割通知の補足**: フラッピングを報告する行の下に、`_recording_unit_diagnosis(folder_name)` が録画ユニット `nvr-<フォルダ名>.service` の再起動回数(`systemctl show -p NRestarts --value`、累計)と、直近120分の journal(`journalctl -u … --since -120min -o cat`)から数えた失敗の種類ごとの件数(`RECORDING_FAILURE_PATTERNS`: `Connection refused`=RTSP閉塞 / `Connection timed out`・`No route to host`=経路断 / `Deactivated successfully`=配信終了)と、最も多い種類(「主にRTSP閉塞(…)」)を1行で付ける。以前は通知のたびに journalctl を手で確認していた(#890 の自動調査も毎回同じ作業をしていた)。呼び出しはいずれも `SUBPROCESS_TIMEOUT_SEC` のタイムアウト付きで、取得に失敗した部分は省いて通知そのものは出す。URL・認証情報は件数に畳むので通知に載らない(#893)。
* 根拠: `def _recording_unit_diagnosis(folder_name: str) -> str:` (参照: _recording_unit_diagnosis)
* **役割**: `config.CAMERAS`の有効なカメラごとに、`config.NVR_RECORD_DIR`配下の録画フォルダ(`nas_folder`、無ければ`name`)の最新セグメント開始時刻を`_latest_recording_time`で求め、当日・前日のファイルが無いか、`RECORDING_STALE_SEC`(30分)より古ければ異常として列挙する。録画自体は`nvr-*.service`(systemd)のffmpegが600秒ごとに新しいファイルを作る前提で、カメラに繋がらない間の再試行ループや無応答のまま固まった状態を「新しいセグメントが作られていない」ことで検知する。更新時刻(mtime)ではなくファイル名の時刻を使うのは、このNAS(CIFS)では書き込み中のファイルのmtimeが作成時刻のまま進まないため。
* 根拠: `def check_recording_stalled() -> str | None:` (行番号: 576)


* **引数/リクエスト**: なし
* 根拠: `def check_recording_stalled() -> str | None:` (行番号: 576)


* **戻り値/レスポンス**: `str | None`。基準時刻は`core.utils.get_now_jst()`(実行環境のTZに依存しない)。停止の疑いがあるカメラがあれば`"常時録画が止まっている可能性があります:"`に続けてカメラごとの1行(`{name}({folder}): 最新の録画が MM/DD HH:MM 開始(N分前)`、またはファイル無し)を並べたメッセージ、無ければ`None`。
* 根拠: [戻り値] (抜粋: "return \"常時録画が止まっている可能性があります:\\n\" + \"\\n\".join(stalled)")


* **副作用**: なし（NASの読み取りのみ）
* 根拠: [処理] (抜粋: "latest = _latest_recording_time(os.path.join(config.NVR_RECORD_DIR, folder_name), now)")


* **エラーハンドリング**: NAS未マウント時はチェック7が報告するため判定せず`None`を返す。`enabled`が偽のカメラは対象外。その他の例外は`run_checks`側で捕捉される。
* 根拠: [条件分岐] (抜粋: "if not os.path.ismount(config.NAS_MOUNT_POINT):\n        return None", "if not cam.get(\"enabled\", True):\n            continue")



### `_normalize_config_lines`

* **役割**: 構成ファイルの比較用正規化。各行の行末空白を落とし、空行と`#`始まりのコメント行を除いた行リストを返す(`crontab -e`で付くヘッダや環境依存のコメント差を差分とみなさないため)。
* 根拠: [関数定義] (行番号: 204〜218 / 抜粋: 'if not line or line.lstrip().startswith("#"):')


* **引数/リクエスト**: `text: str`
* 根拠: [関数定義] (行番号: 204)


* **戻り値/レスポンス**: `List[str]`
* 根拠: [戻り値] (行番号: 218)


* **副作用**: なし
* 根拠: [関数定義] (行番号: 204〜218)


* **エラーハンドリング**: なし
* 根拠: [関数定義] (行番号: 204〜218)



### `_config_diff_summary`

* **役割**: リポジトリ側(`expected`)と実機側(`actual`)を`_normalize_config_lines`で正規化して比較し、一致すれば`None`、差分があれば`difflib.unified_diff`(`n=0`)の`+`/`-`行(ヘッダ行`+++`/`---`は除外)を先頭`DIFF_LINES_LIMIT`本まで各80文字で連結した1行要約(`"<label>: 差分 N行 (...; ... ほかM行)"`)を返す。
* 根拠: [関数定義] (行番号: 221〜234 / 抜粋: 'return f"{label}: 差分 {len(changes)}行 ({shown}{more})"')


* **引数/リクエスト**: `label: str`, `expected: str`, `actual: str`
* 根拠: [関数定義] (行番号: 221)


* **戻り値/レスポンス**: `Optional[str]`
* 根拠: [戻り値] (行番号: 226, 234)


* **副作用**: なし
* 根拠: [関数定義] (行番号: 221〜234)


* **エラーハンドリング**: なし
* 根拠: [関数定義] (行番号: 221〜234)



### `_check_crontab_drift`

* **役割**: `TRACKED_CRONTAB`が存在しなければ比較対象外として`None`を返す。存在すれば`crontab -l`を実行し、終了コード非0なら未登録として`"crontab: 実機に未登録です (<stderr/stdoutの先頭行>)"`を、成功時は`_config_diff_summary("crontab", ...)`の結果を返す。
* 根拠: [関数定義] (行番号: 237〜249 / 抜粋: 'res = subprocess.run(["crontab", "-l"], capture_output=True, text=True, check=False)')


* **引数/リクエスト**: なし
* 根拠: [関数定義] (行番号: 237)


* **戻り値/レスポンス**: `Optional[str]`
* 根拠: [戻り値] (行番号: 240, 248, 249)


* **副作用**: `crontab -l`の実行(読み取りのみ)
* 根拠: [外部コマンド実行] (行番号: 243)


* **エラーハンドリング**: `crontab`コマンドの非0終了は「未登録」として異常文字列で報告する。コマンド自体が存在しない場合(`FileNotFoundError`)等の例外は関数内で捕捉せず、`run_checks`側の内部エラー扱いになる。
* 根拠: [分岐] (行番号: 244〜248)



### `_check_host_files_drift`

* **役割**: `TRACKED_CONFIG_DIRS`の各組について、リポジトリ側ディレクトリでglobに一致するファイル(`CONFIG_IGNORE_BASENAMES`を除く)ごとに、実機側ディレクトリの同名ファイルと`_config_diff_summary`で比較する。実機側が無ければ`"<path>: 実機に未導入です"`、読み取れなければ`"<path>: 読み取れません (<例外クラス名>)"`、差分があればその要約を、所見リストとして返す。
* 根拠: [関数定義] (行番号: 252〜275 / 抜粋: 'findings.append(f"{host_path}: 実機に未導入です")')


* **引数/リクエスト**: なし
* 根拠: [関数定義] (行番号: 252)


* **戻り値/レスポンス**: `List[str]`(異常が無ければ空リスト)
* 根拠: [戻り値] (行番号: 275)


* **副作用**: なし(ファイル読み取りのみ)
* 根拠: [関数定義] (行番号: 252〜275)


* **エラーハンドリング**: 実機側ファイルの`FileNotFoundError`は「未導入」、その他の`OSError`は「読み取れません」として所見に変換し、残りのファイルの比較を続行する。リポジトリ側ファイルの読み取り失敗は捕捉しない。
* 根拠: [例外処理] (行番号: 264〜270)



### `check_deploy_config_drift` (**チェック8: 構成ドリフト検知**)

* **役割**: `_check_crontab_drift`と`_check_host_files_drift`の所見をまとめ、1件でもあれば`"実機構成がリポジトリ(deploy/)と一致しません:"`に続けて各所見を箇条書きし、末尾に対処の指針(実機側が正なら`deploy/`へ反映してコミット、リポジトリ側が正なら各READMEの導入手順で再導入)を付けた異常メッセージを返す。無ければ`None`。docstringに、各READMEの「実機を変更したらこのファイルにも反映してコミット」という人手の同期の反映漏れを機械的に検知する目的と、自動での書き戻しは行わない旨が明記されている。
* 根拠: [関数定義] (行番号: 278〜297 / 抜粋: '"実機構成がリポジトリ(deploy/)と一致しません:\\n"')


* **引数/リクエスト**: なし
* 根拠: [関数定義] (行番号: 278)


* **戻り値/レスポンス**: `Optional[str]`
* 根拠: [戻り値] (行番号: 291〜297)


* **副作用**: なし(`crontab -l`の実行とファイル読み取りのみ)
* 根拠: [関数定義] (行番号: 278〜297)


* **エラーハンドリング**: 関数内には無し(下位関数で捕捉されない例外は`run_checks`側で内部エラーとして捕捉される)。
* 根拠: [関数定義] (行番号: 278〜297)



### `_format_quest_ids` (**Issue #700で追加**)

* **役割**: `quest_id`の一覧を通知用の文字列に整形する。先頭`QUEST_ID_LIST_LIMIT`(8)件までをカンマ区切りで並べ、それを超える分は`" ほかN件"`に畳む。
* 根拠: `def _format_quest_ids(quest_ids: list[int]) -> str:` (行番号: 763〜768)


* **引数/リクエスト**: `quest_ids: list[int]`
* 根拠: `def _format_quest_ids(quest_ids: list[int]) -> str:` (行番号: 763)


* **戻り値/レスポンス**: `str`
* 根拠: [戻り値] (行番号: 768 / 抜粋: "return shown")


* **副作用**: なし(純粋関数)
* 根拠: [関数本体] (行番号: 325〜328)


* **エラーハンドリング**: なし
* 根拠: [関数本体] (行番号: 325〜328)



### `check_quest_master_drift` (**チェック9: マスタデータのドリフト検知、Issue #700で追加**)

* **役割**: `quest_data.QUESTS`の`id`集合と、DBの`quest_master.quest_id`集合を比較し、(1)DBにだけある＝退役済みなのに残っているクエスト、(2)コードにだけある＝DBに未登録のクエスト、の双方を異常メッセージとして返す。どちらも無ければ`None`。メッセージ末尾には`sync_strict.py --dry-run`で影響を確認してから同期する旨の指針を付ける。`quest_data.QUESTS`が空の場合は「全件が退役済み」という誤報を避け、マスタ定義の読み込み失敗の可能性として別メッセージを返す。docstringには、**検知のみで自動修正はしない**（同期は`sync_strict.py --if-stale`の責務であり、毎時cronのヘルスチェックから破壊的操作を走らせない）こと、および比較対象を`quest_master`の`quest_id`集合に絞る理由（`reward_master`は`user_inventory`から参照が残る報酬を削除しない正しい挙動があり恒久的な誤検知になる、`routine_data.py`は対応するマスタテーブルを持たない）が明記されている。
* 根拠: `def check_quest_master_drift() -> str | None:` (行番号: 771〜829)


* **引数/リクエスト**: なし
* 根拠: `def check_quest_master_drift() -> str | None:` (行番号: 771)


* **戻り値/レスポンス**: `str | None`(異常メッセージ、正常なら`None`)
* 根拠: [戻り値] (参照: check_quest_master_drift / 抜粋: "return None")


* **副作用**: DBの読み取りのみ(`get_ro_connection`による`mode=ro`接続で、SQLite側が書き込みを拒否する)。
* 根拠: [DB読み取り] (参照: check_quest_master_drift / 抜粋: "with get_ro_connection() as conn:")


* **エラーハンドリング**: `sqlite3.OperationalError`(DBファイル・テーブルの不在、一時的なロック)は警告ログのみでスキップし`None`を返す — 毎時cronで走るため、DB不在の環境で恒久的に失敗し続けるのを避ける方針がdocstringに明記されている。それ以外の例外は`run_checks`側で内部エラーとして捕捉される。
* 根拠: [例外処理] (参照: check_quest_master_drift / 抜粋: "except sqlite3.OperationalError as e:")



### `_ORPHAN_CHECKS_STRICT` / `_ORPHAN_CHECKS_EXPECTED` (**モジュール定数、Issue #747で追加**)

* **役割**: 参照整合性を検査する `(ラベル, SQL)` の組。**2層に分かれているのが本質**で、一方は「起きてはならない不整合」、もう一方は「通常運用の設計どおりに生じる不整合」である。前者だけを通知する。
  * `_ORPHAN_CHECKS_STRICT`（6件）: 親が `quest_users`（`quest_history.user_id` / `reward_history.user_id` / `user_inventory.user_id` / `routine_progress.user_id` / `routine_step_events.user_id`）と自己参照の `quest_history.linked_history_id`。実行コードに `DELETE FROM quest_users` が存在しないため、ここの孤児は手動SQL・将来のスクリプトの事故しかありえない。
  * `_ORPHAN_CHECKS_EXPECTED`（2件）: 親が `quest_master` / `reward_master`（`quest_history.quest_id` / `reward_history.reward_id`）。`GameSystem.sync_master_data` の `DELETE ... WHERE quest_id NOT IN (...)` はクエストを退役させると**設計どおりマスタ行を消して履歴行を残す**（#700 で退役6件を実際に削除している）ため、孤児は想定内。毎時cronで「異常」として報告すると恒久的な誤検知になる。`check_quest_master_drift` が `reward_master` を比較対象から外したのと同じ判断。
* 根拠: `_ORPHAN_CHECKS_STRICT: tuple[tuple[str, str], ...] = (` (行番号: 854 / 抜粋: "_ORPHAN_CHECKS_STRICT: tuple[tuple[str, str], ...] = (")

`quest_id = 0` は `inventory_service` のアイテム使用ログでマスタを参照しない疑似IDのため、`_ORPHAN_CHECKS_EXPECTED` の SQL が `h.quest_id != 0` で除外している。

### `check_orphaned_rows` (**チェック11: 参照整合性の検知、Issue #747で追加**)

* **役割**: `_ORPHAN_CHECKS_STRICT` に1件でも孤児があれば異常メッセージを返し、無ければ `None`。`_ORPHAN_CHECKS_EXPECTED` の件数は**通知せず `logger.info` に残すだけ**にする（FK を張れるか＝Issue #747 のステップ3へ進めるかの判断材料になるため、通知しないが記録は必ず残す）。`PRAGMA foreign_keys=ON` を設定しているのに外部キー宣言が `user_inventory.reward_id` の1つしかなく、「本来DBが防げる不整合」への防御がサービス層の個別の None チェックとして散在している（監査の根本原因 RC-5）。SQLite で FK を追加するにはテーブル再作成が必要なため、まず孤児の実数を測るのが本チェックの役割である。**検知のみで自動修正はしない**（孤児行の削除は不可逆で、子行を消すべきか親を復活させるべきかは中身を見ないと決められない）。
* 根拠: `def check_orphaned_rows() -> str | None:` (行番号: 888 / 抜粋: "def check_orphaned_rows(")

* **引数/リクエスト**: なし
* 根拠: `def check_orphaned_rows() -> str | None:` (行番号: 888)

* **戻り値/レスポンス**: `str | None`（`_ORPHAN_CHECKS_STRICT` に孤児があれば異常メッセージ、無ければ `None`）
* 根拠: `def check_orphaned_rows() -> str | None:` (行番号: 888)

* **副作用**: DBの読み取りのみ（`get_ro_connection` による `mode=ro` 接続）。加えて `_ORPHAN_CHECKS_EXPECTED` の件数を `logger.info` へ出力する。
* 根拠: `def check_orphaned_rows() -> str | None:` (行番号: 888)

* **エラーハンドリング**: `sqlite3.OperationalError`（DBファイル・テーブルの不在、一時的なロック）は警告ログのみでスキップし `None` を返す（`check_quest_master_drift` と同じ方針。毎時cronで走るため、DB不在の環境で恒久的に失敗し続けるのを避ける）。それ以外の例外は `run_checks` 側で内部エラーとして捕捉される。
* 根拠: `def check_orphaned_rows() -> str | None:` (行番号: 888)

### `_git`

* **役割**: リポジトリルート(`REPO_ROOT`)に対して `git` サブコマンドを実行する小さなヘルパ。`check_repo_behind_upstream` からのみ使う。タイムアウトは既定で `SUBPROCESS_TIMEOUT_SEC`、`fetch` のみ呼び出し側が `GIT_FETCH_TIMEOUT_SEC` を渡す。
* 根拠: `def _git(*args: str, timeout: int = SUBPROCESS_TIMEOUT_SEC) -> subprocess.CompletedProcess:` (行番号: 932)

* **引数/リクエスト**: `*args: str`(gitサブコマンドと引数)、`timeout: int`
* 根拠: `def _git(*args: str, timeout: int = SUBPROCESS_TIMEOUT_SEC) -> subprocess.CompletedProcess:` (行番号: 932)

* **戻り値/レスポンス**: `subprocess.CompletedProcess`(`check=False` のため異常終了でも例外にしない)
* 根拠: `def _git(*args: str, timeout: int = SUBPROCESS_TIMEOUT_SEC) -> subprocess.CompletedProcess:` (行番号: 932)

* **副作用**: `git` の実行（`fetch` はネットワークへ出る）。
* 根拠: `def _git(*args: str, timeout: int = SUBPROCESS_TIMEOUT_SEC) -> subprocess.CompletedProcess:` (行番号: 932)

* **エラーハンドリング**: `check=False` のため戻り値の `returncode` を呼び出し側が判定する。タイムアウト時は `subprocess.TimeoutExpired` がそのまま送出され、呼び出し側が捕捉する。
* 根拠: `def _git(*args: str, timeout: int = SUBPROCESS_TIMEOUT_SEC) -> subprocess.CompletedProcess:` (行番号: 932)

### `check_repo_behind_upstream` (**チェック12: 実機チェックアウトの遅れ検知、Issue #783で追加**)

* **役割**: まず現在のブランチを見て、`DEPLOY_BRANCH`(`master`)以外・detached HEAD ならネットワークに触れず「実機が master を向いていない(ダッシュボードの更新ボタンが取り込めない)」旨と `git checkout master` の復旧手順を異常として返す(2026-10-20、実機が削除済みの作業ブランチを向いたままボタンが失敗した事故への対応。追跡先の有無には依存しない)。master のときは `git fetch --prune origin` した上で `HEAD..origin/master`(追跡先 `@{u}` ではなく更新ボタンと同じ比較先)のコミット数を数え、1以上なら「実機のコードがマージ済みの内容より古い」として異常メッセージを返す。2026-09-20 に実機が `origin/master` より5コミット遅れ、マージ済みの録画停止検知(#716)が動かずマイグレーション `0013` も未適用のまま放置されていたことへの対応。既存のどの仕組みもこれを見ていなかった（`deploy.sh --if-stale` は「HEAD に対する `dist` の鮮度」しか見ずHEAD自体が古いと最新と判定する、チェック8は crontab/systemd/logrotate が対象でコードの世代は見ない、`start_all.sh --prepare` は `.venv`/`dist` の鮮度のみ）。**検知のみで自動 pull はしない**（実機の `git pull` は post-merge フックからフロントの再ビルドとマスタ同期を走らせ、反映には `home_system.service` の再起動も要るため、無人で実行してよい操作ではない）。
* 根拠: `def check_repo_behind_upstream() -> str | None:` (行番号: 940)

* **引数/リクエスト**: なし
* 根拠: `def check_repo_behind_upstream() -> str | None:` (行番号: 940)

* **戻り値/レスポンス**: `str | None`（master 以外を向いていればその旨と復旧手順、遅れていれば「N コミット遅れています」＋直近コミット（`DIFF_LINES_LIMIT` 件まで、超過分は「ほかN件」に畳む）＋復旧手順を含むメッセージ、最新または判定不能なら `None`）
* 根拠: `def check_repo_behind_upstream() -> str | None:` (行番号: 940)

* **副作用**: `git fetch` によるネットワークアクセスと、リモート追跡ブランチの更新。ワーキングツリー・HEAD は変更しない。
* 根拠: [fetchの実行] (行番号: 678 / 抜粋: 'fetched = _git("fetch", "--quiet", "--prune", "origin", timeout=GIT_FETCH_TIMEOUT_SEC)')

* **取り込みはしない**: 検知だけを行う。取り込みは、動作確認と失敗時に元へ戻す処理を持つ夜間の自動更新([nightly_update.md](./nightly_update.md))が担う。
* **CI・ドキュメントのみの遅れは異常にしない**: 遅れたコミットの変更ファイル(`git diff --name-only HEAD...origin/master`)が全て `REPO_BEHIND_IGNORABLE_PREFIXES`(`.github/`・`docs/`)配下なら、INFO ログのみで `None` を返す。Dependabot の auto-merge(workflows 更新)のたびに Discord 通知と層2調査が走るのを避けるため(2026-11-01)。差分を取得できないときは安全側(通知する)。
* **エラーハンドリング**: 現在のブランチを取得できない場合、`git fetch` の失敗（ネットワーク不通）、`fetch` のタイムアウト（`subprocess.TimeoutExpired`）、`rev-list` の失敗、コミット数が整数として解釈できない場合は、いずれも「異常」ではなく警告ログのみ残して `None` を返す。毎時cronで走るため、外へ出られない環境で恒久的に鳴り続けるのを避ける（`check_quest_master_drift` と同じ方針）。
* 根拠: `def check_repo_behind_upstream() -> str | None:` (行番号: 940)

### `_service_process_start_time` (**チェック13の補助**)

* **役割**: `home_system.service` のメインプロセスの起動時刻を返す。`systemctl show -p ActiveEnterTimestamp` はタイムゾーン略称付きでパースが環境依存になるため、`systemctl show -p MainPID --value` で PID を取り、`ps -o etimes=`（経過秒）から現在時刻を基準に逆算する。
* 根拠: `def _service_process_start_time(now: datetime.datetime) -> datetime.datetime | None:` (行番号: 1020)

* **引数/リクエスト**: `now: datetime.datetime`（逆算の基準時刻）
* **戻り値/レスポンス**: `datetime.datetime | None`（`MainPID` が取れない・0・非数、`ps` の出力が整数でない場合は `None`）
* **副作用**: `systemctl` と `ps` の実行のみ。
* **エラーハンドリング**: `check=False` で戻り値を判定する。タイムアウト時は `subprocess.TimeoutExpired` が呼び出し側（`run_checks` の内部エラー扱い）へ伝播する。

### `check_service_running_stale_code` (**チェック13: 稼働コードの鮮度=再起動漏れ検知で追加**)

* **役割**: 稼働中のサーバープロセスの起動時刻より後に更新された、リポジトリ管理下のランタイム `MY_HOME_SYSTEM/**/*.py`（`tests/` 除く）があれば「古いコードで稼働中」として異常メッセージを返す。`git pull` は post-merge フックでフロントの再ビルドとマスタ同期しか行わず、Python のサーバープロセスは再起動されないため、DB のマスタだけ新しく実行コードが古い状態が起きる。2026-10-08、#905 のマージ後に再起動されないまま、旧コードが `reset_period='offday_run'` を未知の値として毎日表示し、「土日の宿題」が木曜にも出た事故への対応（チェック12は「チェックアウトが upstream より遅れていないか」を見るだけで、pull 済みなのにプロセスが古い状態は見ていなかった）。判定はファイルの mtime が起動時刻＋`STALE_CODE_GRACE_SEC` を超えているか。ダッシュボードの更新(取り込み→再起動)の実行中は、取り込み済み・未再起動の瞬間を誤検知する(2026-10-31 15:10)ため判定をスキップする。`_deploy_in_progress()` が `DEPLOY_STATE_FILE` の `phase` が `running`/`restarting` かつ更新から `DEPLOY_IN_PROGRESS_MAX_AGE_SEC`(10分)未満のときに真を返す(別プロセスなので状態ファイルを読むだけで、`get_deploy_state()` は使わない)。**検知のみで自動再起動はしない**（ランブックのガードレール。pull 直後は post-merge フックが再起動コマンドを案内する）。
* 根拠: `def check_service_running_stale_code() -> str | None:` (行番号: 1060)

* **引数/リクエスト**: なし
* **戻り値/レスポンス**: `str | None`（古ければ起動時刻・更新されたファイル（`STALE_CODE_FILE_LIMIT` 件まで、超過分は「ほかN件」）・`sudo systemctl restart home_system.service` を含むメッセージ、最新または判定不能なら `None`）
* **副作用**: `systemctl`・`ps`・`git ls-files` の実行と、各ファイルの `stat`。
* **エラーハンドリング**: 起動時刻が取れない（サービス停止中等。inactive はチェック1の担当）、`git ls-files` が失敗した場合は「異常」ではなく `None`（後者は警告ログ付き）。`stat` に失敗したファイルは読み飛ばす。


### `check_python_version_drift` (**チェック14: Python版の不一致検知、Issue #1033で追加**)

* **役割**: 実行中のPythonの major.minor が `MY_HOME_SYSTEM/.python-version`（CIの版）と一致しているかを確認する。実機の `.venv` が 3.13 だったのに `.python-version`・CI は 3.11 で、CI が通らない版の挙動差（削除された非推奨API・依存wheelの差）を検知できないまま、ログを掘って初めて気づいた事象への対応。`run_task.sh` は `MY_HOME_SYSTEM/.venv` のpythonで本スクリプトを起動するため、`sys.version_info` が実機サーバーの版と一致する。ずれていれば、実機の `.venv` を `.python-version` の版で作り直す／`.python-version`・`test.yml`・`CLAUDE.md` を実態に合わせる、の**両方の選択肢**を載せた異常メッセージを返す（どちらに揃えるかは運用判断のため、本チェックは決めない）。patch版の違いは見ない。**検知のみ**（チェック12・13と同じ）。
* 根拠: `def check_python_version_drift(running: Optional[tuple[int, int]] = None) -> Optional[str]:` (行番号: 230)
* **引数/リクエスト**: `running`（テスト用の上書き。省略時は `sys.version_info`）
* **戻り値/レスポンス**: `str | None`（ずれていれば実機の版・期待する版・対処の選択肢を含むメッセージ、一致または判定不能なら `None`）
* **副作用**: `.python-version` の読み込みのみ。
* **エラーハンドリング**: `.python-version` が無い・読めない場合は `None`（判定不能。異常にしない）。内容が `X.Y` で始まらず解析できない場合は警告ログを出して `None`。ヘルパー `_read_expected_python_version` が `(major, minor)` または `None` を返す。

### `check_tv_ungraceful_cut` (**チェック15: テレビを消しそこなったままプラグを切ったことの検知**)

* **役割**: `services/switchbot_service.turn_off_tv_gracefully`が、TVプラグを切る直前に書いた結果（`config.TV_UNGRACEFUL_CUT_FILE`）を読み、テレビを消せたか確認できていなかった場合だけ異常として返す。テレビが点灯したまま100Vを断つと、`monitors/tv_lock_monitor.py`の13:59スロット（休日のみ）がプラグを`turnOn`に戻した瞬間にテレビがオン状態へ復帰する（「休日の14時にテレビが勝手につく」）。異常メッセージには記録された時刻（`%m/%d %H:%M`）・理由の説明文（`detail`、無ければ`reason`キー）・確認すべき環境変数（`TV_NATURE_REMO_LOCATION` / `TV_REMO_SIGNAL_ID` / `TV_REMO_APPLIANCE_ID`）を載せる。**検知のみ**で自動対処はしない（リモコン設定を入れる・プラグの電力取得を直すのは運用判断）。記録は次に消せた時点で`reason`が`None`の正常へ上書きされるため、理由が残っている間だけ未解消とみなす。
* 根拠: `def check_tv_ungraceful_cut() -> Optional[str]:` (行番号: 314)
* **引数/リクエスト**: なし
* **戻り値/レスポンス**: `str | None`（消しそこなっていればメッセージ、そうでなければ `None`）
* **副作用**: 状態ファイルの読み込みのみ（`core.state_file.read_json`）。
* **エラーハンドリング**: `config.TV_PLUG_DEVICE_ID`が未設定（TVプラグを使っていない環境）なら判定せず`None`。記録が無い／dictでない（壊れている）場合も`None`（`read_json`が`default`を返す）。`at`が解析できない場合は時刻を省いたメッセージを返す。

### `check_backup_stale` (**チェック16: DBバックアップの停止検知、2026-12-31 追加**)

* **役割**: 最新のDBバックアップが`BACKUP_STALE_HOURS`（30時間）より古い、または1つも無いときに異常メッセージを返す。`backup_service.perform_backup`は失敗したときしか通知しないため、cronが起動しない等で「動いていない」ことを知らせる唯一の経路になる。判定は行削除の前提条件と同じ`db_retention_service.recent_backup`に任せる。
* 根拠: `def check_backup_stale() -> str | None:` (行番号: 263)
* **引数 / 戻り値**: なし / 正常時・判定しないときは`None`、異常時はメッセージ文字列。
* **判定しない場合**: NASが未マウント（チェック7が報告）、保存先が`OSError`で読めない（NASの無応答はチェック10が報告。WARNINGをログに残す）。
* **通知**: 原因の調べ先が決まっているため`INVESTIGATE_NOTIFY_ONLY_KEYS`に含め、層2（自動調査）は起動しない。ダッシュボードではシステムページだけに出る（`HEALTH_HOME_KEYS`には含めない）。

### `check_note_backup_stale` (**チェック18: ノートシリーズの控えの停止検知、AsaNote#700で追加**)

* **役割**: ノートシリーズ(Supabase)の控えが`BACKUP_STALE_HOURS`（30時間）以上取れていないプロジェクトがあるとき、または`.env`の設定が半端なときに異常メッセージを返す。判定は`note_backup_service.stale_projects`に任せる。
* 根拠: `def check_note_backup_stale() -> str | None:` (参照: check_note_backup_stale)
* **引数 / 戻り値**: なし / 正常時・判定しないときは`None`、異常時はメッセージ文字列。
* **判定しない場合**: NASが未マウント、`.env`が未設定、保存先が`OSError`で読めない（WARNINGをログに残す）。
* **通知**: `INVESTIGATE_NOTIFY_ONLY_KEYS`に含め、層2は起動しない。ダッシュボードではシステムページだけに出る。

### `check_investigate_failing` (**チェック17: 層2の停止検知、Issue #1338で追加**)

* **役割**: 層2（自動調査）が止まっていることに気づくためのチェック。(1) `.claude_investigate_result`（`scripts/claude_investigate.sh`が終わるたびに書く）の連続失敗回数が`INVESTIGATE_FAILURE_THRESHOLD`（2回）以上、または (2) 起動した（`.claude_investigate_launch`。`_fire_investigate_hook`が書く）のに、それより新しい結果が`INVESTIGATE_RESULT_GRACE_SEC`（2時間）を過ぎても無いときに、異常メッセージを返す。1回だけの失敗は、層2自身の通知に任せる。
* 根拠: `def check_investigate_failing(now: datetime.datetime | None = None) -> str | None:` (行番号: 1242)
* **引数 / 戻り値**: `now`（省略時は現在時刻） / 正常時・判定しないときは`None`、異常時はメッセージ文字列。
* **判定しない場合**: フック（`config.HEALTH_WATCH_INVESTIGATE_HOOK`）が未設定、記録が無い・壊れている、最後の出来事から`INVESTIGATE_REPORT_WINDOW_SEC`（24時間）を過ぎた（次の異常が起きるまで層2は動かず、成功で解消できないため、再通知を1日で区切る）。
* **通知**: `INVESTIGATE_NOTIFY_ONLY_KEYS`に含め、層2は起動しない（壊れている層2に調べさせても同じ理由で失敗するため）。ダッシュボードではシステムページだけに出る。

### `_should_notify`

* **役割**: 異常のSHA-256フィンガープリントを前回通知時と比較し、同一の異常が`RENOTIFY_INTERVAL_SEC`(6時間)内に再検知された場合は通知を抑制する。通知する場合は状態ファイルを更新する。
* **（Issue #1154 で変更）キーごとの要約**: 以前はチェック名の組だけを比べていたため、同じキーのまま中身が悪化した場合(録画の止まったカメラが1台→3台、など)を最大6時間見逃しえた。第3引数 `anomalies`(本文。`run_checks` が渡す)があれば、キーごとの要約(`_anomaly_summary`: 本文の数字の連なりを `N` に畳み空白を圧縮したもの)の組でフィンガープリントを作る。値の揺れ(使用率・件数・時刻)では変わらず、対象の増減では変わる。ログの抜粋を本文に含む `journal`/`app_logs`(`FINGERPRINT_KEY_ONLY_KEYS`)は実行のたびに文面が変わるため、従来どおりキー名だけを使う。`anomalies` を省略した呼び出しは従来どおりキーの組だけで比べる。**（#1168 から移植）** `disk`/`memory`(`FINGERPRINT_BAND_KEYS`)は使用率そのものが悪化の指標なので、要約に本文の最初の使用率の `USAGE_BAND_PERCENT`(5%)刻みの帯(`|band=90` 等)を加える。91%→94% では再通知せず、91%→96% のように帯が上がったら6時間を待たずに通知する。反映直後は、記録済みのフィンガープリントと形式が違うため1回だけ再通知されうる。
* 根拠: `def _anomaly_summary(key: str, text: str) -> str:` (参照: _anomaly_summary)
* 根拠: [関数定義] (行番号: 163〜182 / 抜粋: 'fingerprint = hashlib.sha256("|".join(sorted(anomaly_keys)).encode()).hexdigest()')


* **引数/リクエスト**: `anomaly_keys: List[str]`, `now: datetime.datetime`, `anomalies: Optional[List[str]] = None`(Issue #1154 で追加)
* 根拠: [関数定義] (行番号: 163)


* **戻り値/レスポンス**: `bool`（通知すべきならTrue、抑制ならFalse）
* 根拠: [戻り値] (行番号: 850, 1171 / 抜粋: "return False", "return True")


* **副作用**: 通知する判定の場合、状態ファイル(`NOTIFY_STATE_FILE`)へフィンガープリントと通知時刻(JSON)を書き込む。**（Issue #661で修正）** 読み書きはいずれも`core/state_file.py`(`read_json`/`write_json_atomic`)へ委譲し、書き込みは原子的な差し替えになった。
* 根拠: [state_fileへの委譲] (参照: _should_notify / 抜粋: "state_file.write_json_atomic(\n        NOTIFY_STATE_FILE, {\"fingerprint\": fingerprint, \"last_notified\": now.isoformat()}\n    )")


* **エラーハンドリング**: 状態ファイルが読めない・壊れている場合は`state_file.read_json`が`None`を返し、`last_notified`のパースに失敗した場合は`KeyError`/`TypeError`/`ValueError`を捕捉する。いずれも通知する側(True)に倒す（異常の通知を取りこぼすより重複通知の方が安全側）。
* 根拠: [例外処理] (参照: _should_notify / 抜粋: "except (KeyError, TypeError, ValueError):")



### `RESULT_STATE_FILENAME` / `_result_state_path` / `_write_result_state` (**ダッシュボード表示用、2026-11-12 追加**)

* **役割**: 今回の検知結果を`{config.LOG_DIR}/.health_watch_last_result`(JSON)へ書く。以前は結果がDiscordにしか出ず、ダッシュボードからは録画停止・NAS未マウント等が分からなかった。読む側は`services/home_status_service.read_health_result`(システムページの「🩺 定期チェック」と、ホームのサマリー)。内容は`checked_at`(JSTのaware ISO形式)、`anomalies`(`{"key", "text"}`の配列。`text`は`RESULT_TEXT_MAX_CHARS`=300文字で切る)、`history`(異常の組=チェック名の集合が前回から変わったときだけ先頭に1件足す。最大`RESULT_HISTORY_MAX`=20件。解消時は空の組が入る)。
* 根拠: [関数定義] (行番号: 1188 / 抜粋: "def _write_result_state(anomaly_keys: List[str], anomalies: List[str]) -> None:")、[関数定義] (行番号: 1184 / 抜粋: "def _result_state_path() -> str:")


* **引数/リクエスト**: `anomaly_keys: List[str]`、`anomalies: List[str]`(同じ順)
* **戻り値/レスポンス**: `None`
* **副作用**: 状態ファイルの読み書き(`core.state_file`)
* **エラーハンドリング**: すべての例外を捕捉して警告ログのみ(検知・通知を巻き込まない)。`run_checks`は全チェックの実行後・通知判定の前にこれを呼ぶ(通知の抑制中でも画面は最新になる)。


### `_ping_deadman_switch` (**チェック外・層3、Issue #775で追加**)

* **役割**: 外部デッドマンスイッチ(healthchecks.io等)へハートビートを送る。`config.HEALTH_WATCH_DEADMAN_PING_URL`が未設定(空文字)なら即return(既定・完全no-op)。設定済みなら、引数`ok`が`True`ならURLへそのまま、`False`ならURL末尾に`/fail`を付けてGETリクエストを送る(healthchecks.ioの規約に沿った形式)。
* 根拠: `def _ping_deadman_switch(ok: bool) -> None:` (行番号: 1216 / 抜粋: "def _ping_deadman_switch(ok: bool) -> None:")


* **引数/リクエスト**: `ok: bool`。`run_checks`からは`internal_errors`(チェック関数自体が例外を送出したか)の有無で呼び分けられ、anomalies(検知した異常メッセージ)の有無では変わらない。
* 根拠: `def _ping_deadman_switch(ok: bool) -> None:` (行番号: 1216)、[呼び出し] (行番号: 1477 / 抜粋: "_ping_deadman_switch(ok=not internal_errors)")


* **戻り値/レスポンス**: `None`
* 根拠: `def _ping_deadman_switch(ok: bool) -> None:` (行番号: 1216)


* **副作用**: 外部へのHTTPリクエスト(`config.HEALTH_WATCH_DEADMAN_PING_URL`宛、タイムアウト`config.HEALTH_WATCH_DEADMAN_PING_TIMEOUT_SEC`)。失敗時はロガーへの警告記録。
* 根拠: [HTTP呼び出し] (行番号: 1237 / 抜粋: "requests.get(target, timeout=config.HEALTH_WATCH_DEADMAN_PING_TIMEOUT_SEC)")


* **エラーハンドリング**: `requests.exceptions.RequestException`を捕捉し、`logger.warning`のみで例外を外へ伝播させない(ping自体の失敗を`run_checks`の異常検知・通知フロー・終了コードに混ぜ込まないため)。
* 根拠: [例外処理] (参照: _ping_deadman_switch / 抜粋: "except requests.exceptions.RequestException as e:\n        logger.warning(f\"⚠️ デッドマンスイッチへのハートビート送信に失敗しました: {e}\")")



### `_fire_investigate_hook` (**Issue #339で追加**)

* **役割**: 層2(自動調査)フックの発火。`config.HEALTH_WATCH_INVESTIGATE_HOOK`が未設定なら即return(既定・完全no-op)。設定済みならパスの存在と実行権限を確認し、異常サマリ(検知時刻+各異常の箇条書き)を標準入力で渡してフックスクリプトをfire-and-forgetのサブプロセスとして起動する(完了を待たない。毎時cronの層1を長時間ブロックしないため)。`run_checks`内の`_should_notify`通過後にのみ呼ばれるため、同一異常セット継続中の再発火は通知と同じ6時間間隔に収まる。
* **（Issue #1030で追加）重複起動の抑止**: 再通知は6時間ごとに起きるため、同一原因が続く間は通知のたびにフックが再起動し、同じ結論の調査が1日に何度も走っていた（2026-10-23の05:10と11:10）。異常サマリの正規化シグネチャ（`_investigate_signature`: 数字の連なりを`N`に畳み空白を圧縮してソートしたハッシュ。件数・時刻が違っても同一扱い）を`config.LOG_DIR/.claude_watch_investigate_state`（`INVESTIGATE_STATE_FILENAME`）に記録し、`INVESTIGATE_COOLDOWN_SEC`（24時間）以内に起動済みのシグネチャではフックを再起動しない（通知自体は従来どおり送る）。記録はフック起動に成功したときだけ行い（失敗は次回再試行）、期限切れエントリは記録時に掃除する。状態ファイルが壊れている・読めない場合は`_should_notify`と同じく起動する側に倒す。調査結果（「起票不要」等）の記録は非同期のフックスクリプト側の責務で、本変更の対象外。
* **（Issue #1074で追加）層2の起動条件（異常の種類で絞る）**: 通知を通過した異常のうち、`INVESTIGATE_NOTIFY_ONLY_KEYS`（`repo_behind`・`stale_code`・`deploy_config`・`python_version`・`tv_lock`・`backup`・`note_backup`・`investigate`。いずれも原因が自明で、`git pull`・再起動・設定の反映・環境の作り直し・記録された理由への対処で解消する類）は**通知だけ**で層2を起動しない。2026-10-31〜11-01 の3回の起動（`app_logs`・`stale_code`・`repo_behind`）は、いずれも原因が自明か実害のない異常で、調査しても結論が出ないのに `claude -p`（上限 $2）が走っていた。`run_checks` が `_fire_investigate_hook` へ渡すのは**対象の異常だけ**で（対象外と対象が混在する場合も、調査側の入力とシグネチャから対象外の分は除く）、全部が対象外なら起動せず INFO ログを残す。通知（Discord）の本文は従来どおり全部の異常を載せる。対象外にするキーは `run_checks` の `checks` に実在するキーでなければならず、`test_every_notify_only_key_is_a_real_check_key` が typo を検知する。どの異常を対象外にするかは運用判断なので、変えるときはこの定数だけを直す。
* **（Issue #1338で追加）起動時刻の記録**: 起動に成功したら`.claude_investigate_launch`へ時刻（epoch秒）を書く。チェック17が「起動したのに終わっていない」を見つけるために使う。
* 根拠: [関数定義] (行番号: 1323〜1387 / 抜粋: "def _fire_investigate_hook(anomalies: List[str], now: datetime.datetime) -> None:")


* **引数/リクエスト**: `anomalies: List[str]`（各チェックの異常メッセージ）、`now: datetime.datetime`（検知時刻）
* 根拠: [関数定義] (行番号: 190)


* **戻り値/レスポンス**: `None`
* 根拠: [関数定義] (行番号: 190)


* **副作用**: `subprocess.Popen`によるフックスクリプトの起動（`start_new_session=True`でdetachし、層1プロセス終了後も生存させる）、フックの標準出力/標準エラーの`logs/claude_investigate.log`への追記リダイレクト（`check_app_logs` は `claude_investigate.log` をファイル名で除外するため自己発火しない。**（2026-09-06 品質監査で修正）** 以前は除外が未実装だった）、標準入力への異常サマリ書き込みとclose、ロガーへの記録。
* 根拠: [Popen呼び出し] (行番号: 532〜543 / 抜粋: "proc = subprocess.Popen(\n                [hook],\n                stdin=subprocess.PIPE,", "start_new_session=True")
* **（Issue #761 / AUDIT-032 で追加）** 標準入力へ書き込む直前に`assert proc.stdin is not None`を置いている。`Popen`に`stdin=subprocess.PIPE`を指定しているため`None`にはならないが、`Popen`の引数を変えたときに「`'write' is not a known attribute of 'None'`」で落ちるより、その前提を実行可能な形で表明しておく。


* **エラーハンドリング**: フックパスが存在しない/実行権限がない場合はエラーログのみで起動しない。起動時の例外（`Popen`失敗等）も捕捉してエラーログのみとし、層1本体（検知・通知・マーカー更新）を巻き込まない。
* 根拠: [ガード/例外処理] (行番号: 1343, 913〜914 / 抜粋: "if not (os.path.isfile(hook) and os.access(hook, os.X_OK)):", "except Exception as e:\n        logger.error(f\"調査フックの起動に失敗しました: {e}\")")



### `run_checks`

* **役割**: 18個のチェック関数(`service`/`api`（Issue #735で追加）/`journal`/`app_logs`/`disk`/`memory`/`nas`/`recording`（常時録画停止検知で追加）/`deploy_config`/`quest_master`/`orphaned_rows`（Issue #747）/`repo_behind`（Issue #783）/`stale_code`（再起動漏れの検知）/`python_version`（Issue #1033、Python版の不一致検知）/`tv_lock`（テレビを消しそこなったままプラグを切ったことの検知）/`backup`（DBバックアップの停止検知）/`investigate`（Issue #1338、層2の停止検知）)を順に実行し、異常があれば`send_push`でDiscordのerrorチャンネルへ要約を通知し、通知抑制を通過した場合は層2フック(`_fire_investigate_hook`)も発火し、マーカーを更新し、**（Issue #775で追加）** 層3の外部デッドマンスイッチへハートビートを送って(`_ping_deadman_switch`)プロセスの終了コードを返すエントリーポイント。
* 根拠: [関数定義] (行番号: 1390 / 抜粋: "def run_checks() -> int:")、[チェック一覧] (行番号: 825〜838 / 抜粋: '("api", check_api_responsive),', '("recording", check_recording_stalled),', '("quest_master", check_quest_master_drift),', '("orphaned_rows", check_orphaned_rows),', '("repo_behind", check_repo_behind_upstream),')、[フック発火] (行番号: 1156〜1167 / 抜粋: "# 層2フックは通知の成否に関わらず発火する(通知障害時こそ調査が必要)。", "                _fire_investigate_hook(investigable, now)")、[ハートビート送信] (行番号: 1475〜1477 / 抜粋: "# 層3(Issue #775): 完走したことを外部デッドマンスイッチへ知らせる。\n    # anomaliesの有無は問わない(それは既にDiscord通知が担う別の信号)。\n    _ping_deadman_switch(ok=not internal_errors)")
* **（Issue #1154 で変更）** 異常がすべて通知専用キー(`INVESTIGATE_NOTIFY_ONLY_KEYS`: 遅れ・ドリフト類)のときは「異常検知(遅れ・ドリフトのみ)」を INFO で出す(以前は常に WARNING で、`repo_behind` が続くと毎時 WARNING が積まれ log_analyzer の件数を増やしていた)。それ以外は従来どおり WARNING。`_should_notify` には本文(`anomalies`)も渡す。


* **引数/リクエスト**: なし
* 根拠: [関数定義] (行番号: 232)


* **戻り値/レスポンス**: `int`（終了コード）。正常時および異常検知して通知に成功/抑制した場合は0。通知送信に失敗した場合、またはチェック自体が例外を出した場合は1。
* 根拠: [戻り値] (行番号: 263, 274, 281〜282, 286 / 抜粋: "exit_code = 0", "exit_code = 1", "return exit_code")


* **副作用**: (1)各チェック関数の実行、(2)異常時の`send_push`呼び出し(`target="discord"`, `channel="error"`)、(3)通知抑制を通過した場合の層2フック発火(`_fire_investigate_hook`。通知の**成否に関わらず**呼ばれる — 通知障害時こそ調査が必要なため)、(4)マーカーファイルの更新（通知の成否に関わらず実行し、同じログ行の重複検知を防ぐ）、(5)**（Issue #775で追加）** 層3の外部デッドマンスイッチへのハートビート送信(`_ping_deadman_switch(ok=not internal_errors)`。マーカー更新後・`return`前、`anomalies`の有無に関わらず実行)、(6)ロガーへの記録。
* 根拠: [関数呼び出し] (行番号: 865, 869, 879, 882 / 抜粋: 'send_push([{"type": "text", "text": msg}], target="discord", channel="error")', "_fire_investigate_hook(anomalies, now)", "_write_marker(now)", "_ping_deadman_switch(ok=not internal_errors)")


* **エラーハンドリング**: 各チェックの例外は個別に捕捉してエラーログに記録し、`internal_errors`へ追加して残りのチェックを続行する（異常通知自体には含めない。run_task.shがERROR行を記録し週次のlog_analyzerが拾う想定がコメントに記載）。通知送信失敗時はエラーログを出力し終了コード1にする。**（Issue #775で追加）** `_ping_deadman_switch`自体の送信失敗はその内部でWARNINGログに握り潰され、`run_checks`側の終了コードには影響しない。
* 根拠: [例外処理] (参照: run_checks / 抜粋: "except Exception as e:")、[送信失敗処理] (行番号: 865〜867 / 抜粋: 'logger.error("異常通知の送信に失敗しました")')



### `__main__` ブロック

* **役割**: スクリプト直接実行時に`main`を呼び、その戻り値を終了コードとしてプロセスを終了する。**(Issue #651)** `main`は`flock(LOCK_NB)`で多重起動を防いでから`run_checks`を実行し、ロックが取れない(前回がまだ実行中)ときは警告ログを出して`0`を返す。
* 根拠: [エントリーポイント] (行番号: 1500〜1501 / 抜粋: "if __name__ == \"__main__\":\n    sys.exit(main())")、[多重起動防止] (参照: main / 抜粋: "fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)")


* **引数/リクエスト**: なし
* 根拠: [エントリーポイント] (行番号: 1004〜1005)


* **戻り値/レスポンス**: プロセス終了コード
* 根拠: [エントリーポイント] (行番号: 1005)


* **副作用**: `run_checks`の実行
* 根拠: [エントリーポイント] (行番号: 1005)


* **エラーハンドリング**: なし
* 根拠: [エントリーポイント] (行番号: 1004〜1005)



## 5. 処理フロー図

```mermaid
flowchart TD
    Start([Start: run_checks]) --> ReadMarker["_read_marker で前回時刻を取得<br/>(無ければ1時間前)"]
    ReadMarker --> Loop["10チェックを順に実行<br/>service / api / journal / app_logs / disk / memory / nas / recording / deploy_config / quest_master"]
    Loop --> CheckErr{"チェックが例外?"}
    CheckErr -- Yes --> LogInternal["logger.error + internal_errorsに追加<br/>残りのチェックは続行"]
    CheckErr -- No --> HasResult{"異常メッセージあり?"}
    HasResult -- Yes --> Collect["anomalies / anomaly_keys に追加"]
    HasResult -- No --> NextCheck["次のチェックへ"]
    LogInternal --> NextCheck
    Collect --> NextCheck
    NextCheck --> AllDone{"全チェック完了?"}
    AllDone -- No --> Loop
    AllDone -- Yes --> AnyAnomaly{"anomalies あり?"}
    AnyAnomaly -- No --> LogOk["logger.info('異常なし')"]
    AnyAnomaly -- Yes --> ShouldNotify{"_should_notify?<br/>(同一異常セットは6時間抑制)"}
    ShouldNotify -- No --> LogSuppress["logger.info('再通知を抑制')"]
    ShouldNotify -- Yes --> Notify["send_push(target='discord', channel='error')"]
    Notify --> NotifyOk{"送信成功?"}
    NotifyOk -- No --> ExitErr["exit_code = 1"]
    NotifyOk -- Yes --> WriteMarker
    LogOk --> WriteMarker
    LogSuppress --> WriteMarker
    ExitErr --> WriteMarker
    WriteMarker["_write_marker(now)<br/>※通知の成否に関わらず更新"] --> Ping["_ping_deadman_switch(ok=not internal_errors)<br/>(層3・Issue #775。anomaliesの有無は問わない)"]
    Ping --> InternalCheck{"internal_errors あり?"}
    InternalCheck -- Yes --> ExitOne["exit_code = 1"]
    InternalCheck -- No --> End([return exit_code])
    ExitOne --> End
```

## 6. 依存関係図

```mermaid
graph TD
    subgraph "monitors/health_watch.py"
        run_checks
        check_service_active
        check_api_responsive
        check_journal_errors
        check_app_logs
        check_disk_usage
        check_memory_usage
        check_nas_mount
        check_recording_stalled
        _latest_recording_time
        check_deploy_config_drift
        check_quest_master_drift
        _format_quest_ids
        _check_crontab_drift
        _check_host_files_drift
        _config_diff_summary
        _normalize_config_lines
        _read_marker
        _write_marker
        _should_notify
        _ping_deadman_switch
    end

    subgraph "外部モジュール / コマンド"
        config
        setup_logging["core.logger.setup_logging"]
        send_push["services.notification_service.send_push"]
        LogAnalyzer["monitors.log_analyzer.LogAnalyzer"]
        requests_lib["requests (HTTPクライアント)"]
        unified_server_http["unified_server (GET /health, GET /api/quest/data)"]
        deadman_service["外部デッドマンスイッチ (healthchecks.io等)"]
        systemctl["systemctl (外部コマンド)"]
        journalctl["journalctl (外部コマンド)"]
        free["free (外部コマンド)"]
        crontab["crontab -l (外部コマンド)"]
        deploy_repo["deploy/cron/crontab<br/>MY_HOME_SYSTEM/deploy/systemd/*.service<br/>MY_HOME_SYSTEM/deploy/logrotate/*"]
        deploy_host["/etc/systemd/system/*.service<br/>/etc/logrotate.d/*"]
        quest_data["quest_data.py (QUESTS)"]
        get_ro_connection["core.database.get_ro_connection"]
        quest_master[("quest_master (SQLite, 読み取り専用)")]
    end

    run_checks --> check_service_active
    run_checks --> check_api_responsive
    check_api_responsive --> requests_lib
    check_api_responsive --> config
    requests_lib --> unified_server_http
    run_checks --> check_journal_errors
    run_checks --> check_app_logs
    run_checks --> check_disk_usage
    run_checks --> check_memory_usage
    run_checks --> check_nas_mount
    run_checks --> check_backup_stale
    check_backup_stale --> recent_backup
    run_checks --> check_investigate_failing
    run_checks --> check_recording_stalled
    check_recording_stalled --> _latest_recording_time
    check_recording_stalled --> config
    run_checks --> check_deploy_config_drift
    run_checks --> check_quest_master_drift
    run_checks --> check_orphaned_rows
    check_orphaned_rows --> get_ro_connection
    check_orphaned_rows --> _ORPHAN_CHECKS
    run_checks --> check_repo_behind_upstream
    check_repo_behind_upstream --> _git
    run_checks --> check_service_running_stale_code
    check_service_running_stale_code --> _service_process_start_time
    check_service_running_stale_code --> _git
    check_quest_master_drift --> quest_data
    check_quest_master_drift --> get_ro_connection
    get_ro_connection --> quest_master
    check_quest_master_drift --> _format_quest_ids
    check_deploy_config_drift --> _check_crontab_drift
    check_deploy_config_drift --> _check_host_files_drift
    _check_crontab_drift --> crontab
    _check_crontab_drift --> deploy_repo
    _check_crontab_drift --> _config_diff_summary
    _check_host_files_drift --> deploy_repo
    _check_host_files_drift --> deploy_host
    _check_host_files_drift --> _config_diff_summary
    _config_diff_summary --> _normalize_config_lines
    run_checks --> _read_marker
    run_checks --> _write_marker
    run_checks --> _should_notify
    run_checks --> send_push
    run_checks --> _ping_deadman_switch
    _ping_deadman_switch --> requests_lib
    _ping_deadman_switch --> config
    requests_lib --> deadman_service

    check_service_active --> systemctl
    check_journal_errors --> journalctl
    check_memory_usage --> free
    check_app_logs --> LogAnalyzer
    check_app_logs --> config
    check_nas_mount --> config
    _read_marker --> config
    _write_marker --> config
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 | 根拠 |
| --- | --- | --- | --- |
| 高 | `monitors/log_analyzer.py` | 流用している`LogAnalyzer`のキーワード・除外パターン・タイムスタンプ解析仕様が本スクリプトの検知精度を決めるため。 | 根拠: `LogAnalyzer`のインポートと流用 (行番号: 36, 109〜118) |
| 中 | `services/notification_service.py` | 異常通知の実際の送信経路（Discord errorチャンネル）を確認するため。 | 根拠: `send_push`の呼び出し (行番号: 225) |
| 中 | `monitors/server_watchdog.py` | 同種のサービス監視との棲み分け（プロセスツリーの違い）を確認するため。 | 根拠: モジュールdocstringの記述 (行番号: 5〜7) |
| 中 | `sync_strict.py` | **（Issue #700 で追加）** チェック9が検知した乖離を解消する側。`--if-stale`がデプロイ経路から自動実行される。 | 根拠: メッセージ内の案内 (行番号: 828 / 抜粋: "→ MY_HOME_SYSTEM で `python sync_strict.py --dry-run` で影響を確認のうえ同期してください") |

## 8. 保守上の注意点

* `check_app_logs`は`LogAnalyzer`のプライベートメソッド`_analyze_file`/`_is_recent_file`とインスタンス属性`start_date`/`IGNORE_PATTERNS`の上書きに依存している。`log_analyzer.py`側のリファクタリング時は本ファイルへの影響を確認すること（根拠: 行番号: 115, 118, 130）。
* 自己発火防止が2段になっている: (1)`IGNORE_PATTERNS`への"health_watch"追加（`core.logger`が全ロガーの出力を共通の`home_system.log`にも書くため、通知失敗時の自身のERRORログが翌回の検知対象になるのを防ぐ）、(2)`health_watch.log`自体のスキップ（`run_task.sh`が書き込むタイムスタンプ無しERROR行対策）。どちらか片方だけでは不十分（根拠: 行番号: 111〜117のコメント）。
* マーカーは通知の成否に関わらず更新されるため、通知に失敗したログエラーは次回以降再検知されない。通知失敗自体は終了コード1として`run_task.sh`のログに残り、週次の`log_analyzer.py`レポートで回収される設計（根拠: 行番号: 207〜208, 236〜237のコメント）。
* ディスク/メモリ閾値・再通知間隔はモジュール定数としてハードコードされている（環境変数化されていない）（根拠: 行番号: 41〜53）。
* cron登録・死活監視（層3(a)の外部デッドマンスイッチ・層3(b)のCloudflare Tunnelアラート）との組み合わせは `docs/runbooks/raspi_claude_log_monitoring.md` に運用手順として記載されている。
* **（Issue #775で追加）層3のハートビート(`_ping_deadman_switch`)は「cronが完走したか」だけを示す信号**で、チェックの異常検知(anomalies)の有無とは独立している。異常があっても`internal_errors`が無ければ成功ping(`ok=True`)を送る — これはDiscord通知が既に異常の有無を担っているため意図的な設計であり、「pingが成功=すべて正常」という意味ではない。`internal_errors`(チェック関数自体の例外)がある場合のみ`/fail`付きで送る。`HEALTH_WATCH_DEADMAN_PING_URL`が未設定(既定・空文字)ならこの関数は完全no-op（根拠: 行番号: 747〜770のdocstringと実装）。
* **（Issue #775で追加）ping自体の送信失敗は`run_checks`の終了コード・通知フローに一切影響しない**（`_ping_deadman_switch`内でWARNINGログのみに握り潰す）。「Pi自体が完全に停止した」場合はそもそもこの関数自体が呼ばれず、外部サービス側がハートビートの途絶（Grace期間超過）で検知する設計であるため、ping送信コード側で失敗をリトライ・エスカレーションする必要はない（根拠: 行番号: 767〜770）。
* **チェック8(構成ドリフト検知)の導入先パスはハードコード**: `TRACKED_CONFIG_DIRS`の実機側ディレクトリ(`/etc/systemd/system`、`/etc/logrotate.d`)は各READMEの導入手順と一致させる前提であり、導入先を変えたら両方を更新すること。比較はコメント・空行を除いた内容のみで、ファイルの権限・所有者や`systemctl enable`状態は見ない。差分は同一異常セットの継続として6時間ごとに再通知され続けるため、意図的に実機だけ変えた場合も`deploy/`へ反映すること（根拠: 行番号: 64〜81, 278〜297）。
* **層2フック（Issue #339）は`.env`の`HEALTH_WATCH_INVESTIGATE_HOOK`が未設定なら完全no-op**であり、実機のClaude Code CLI・ghセットアップとフラグ確認（runbookの有効化手順）が済むまで設定しないこと。フックの実体は`scripts/claude_investigate.sh`（[scripts_claude_investigate.md](./scripts_claude_investigate.md)）で、多重起動防止（flock）・タイムアウト・許可ツール制限はスクリプト側が持つ（根拠: 行番号: 190〜230）。
* **（Issue #651 で変更）** 外部コマンド(`systemctl is-active` / `journalctl` / `free -m` / `crontab -l`)の `subprocess.run` に `timeout=SUBPROCESS_TIMEOUT_SEC`(30秒)を付与した。あわせてエントリポイントを `main()` にまとめ、`LOCK_FILE`(`<BASE_DIR>/.health_watch.lock`)の `fcntl.flock(LOCK_EX | LOCK_NB)` で多重起動を防ぐ(取れなければ「前回がまだ実行中」として warning のみで 0 終了)。以前は systemd/journald が応答しない状況で無限待ちになり、毎時 cron の次回起動と重なって二重に通知・マーカー更新する余地があった。`tests/test_health_watch.py::TestHealthWatchMainLock` が固定する。
* **（Issue #700 で追加）チェック9は検知専用**。乖離を見つけても`sync_master_data()`は呼ばない（毎時cronから`DELETE ... NOT IN`を含む破壊的操作を走らせないため）。同期はデプロイ経路(`deploy/git-hooks/post-merge`・`start_all.sh` Phase 2.5)から`sync_strict.py --if-stale`が行う。**この検知が鳴り続ける場合は、同期側が動いていない（マーカーが進んでいるのにDBが古い等）ことを疑うこと。**
* **（Issue #700 で追加）チェック9の比較対象は`quest_master`だけ**。`reward_master`は`user_inventory`から参照が残る報酬の削除を意図的にスキップするため、マスタから消えた報酬行が正常に残りうる（差分として報告すると恒久的な誤検知になる）。`routine_data.py`は対応するマスタテーブルを持たないため比較できない。
* **（Issue #700 で追加）** チェック9はDBファイル・テーブルが無い環境や一時的なロックでは`sqlite3.OperationalError`を警告ログにとどめてスキップする（異常として毎時通知しない）。回帰テストは`tests/test_health_watch.py::TestQuestMasterDrift`。

* **（チェック10で追加）チェック10は録画を止めた原因までは特定しない**。カメラ側の停止・ネットワーク断・`nvr-*.service`のffmpegの固まり・NASの書き込み失敗のいずれでも「新しいセグメントが作られていない」として同じ形で報告される。録画ユニット(`/etc/systemd/system/nvr-*.service`)はリポジトリ管理外で、`segment_time`(600秒)を変えた場合は`RECORDING_STALE_SEC`も見直すこと。短時間だけ接続できては切れる再起動ループ(細切れファイルが量産される状態)は最新ファイルが新しいため検知しない。回帰テストは`tests/test_health_watch.py::TestCheckRecordingStalled`。

## 9. 不明事項一覧

| 項目 | 理由 | 必要なファイル |
| --- | --- | --- |
| `LogAnalyzer`の走査仕様の詳細 | キーワード一覧・タイムスタンプ解析形式は本ファイルからは不明。 | `monitors/log_analyzer.py` |
| `config.LOG_DIR`/`config.NAS_MOUNT_POINT`の実値 | 外部定義のため不明。 | `config.py` / `.env` |
| `setup_logging`が返すロガーの出力先 | 外部定義のため不明。 | `core/logger.py` |

## 相互参照による補足情報

| 元の不明事項 | 判明した内容 | 参照元ドキュメント |
| --- | --- | --- |
| `LogAnalyzer`の走査仕様 | `ERROR_KEYWORDS`は`["ERROR", "CRITICAL", "Traceback", "Exception", "Failed password"]`、`IGNORE_PATTERNS`には"log_analyzer"自身の除外等が含まれる。タイムスタンプはISO形式(`YYYY-MM-DD HH:MM:SS`)とSyslog形式(`Mmm DD HH:MM:SS`)の2種に対応。 | [log_analyzer.md](./log_analyzer.md) および直接ソース確認: `MY_HOME_SYSTEM/monitors/log_analyzer.py:18-38, 61-92` |
| `setup_logging`の出力先 | コンソール、`config.LOG_DIR/home_system.log`への`WatchedFileHandler`(ローテーションは logrotate 側。**（2026-09-06 品質監査で修正）** 以前は`TimedRotatingFileHandler`と記述していたが `core/logger.py` 行番号 196 は `WatchedFileHandler`)、およびERRORレベル以上のDiscordハンドラの3種（`notification_service.md`の相互参照補足と同一）。全ロガーが共通の`home_system.log`へも書くことが、本ファイルの自己発火対策(1)の背景である。 | [notification_service.md](./notification_service.md) 相互参照補足 |

## 10. 自己検証結果

* [x] 完了: 推測・外部ファイルの仕様を一切含んでいない（外部仕様は相互参照補足に分離）
* [x] 完了: 全関数・全クラス・全コンポーネントを列挙した
* [x] 完了: 全てのインポート要素を列挙した
* [x] 完了: すべての仕様説明に「根拠（行番号・抜粋）」を明記した
* [x] 完了: 根拠漏れが0件である
* [x] 完了: Mermaid構文にエラーの原因となる記号（エスケープ漏れ）がない
* [x] 完了: 不明事項を漏れなく列挙した
