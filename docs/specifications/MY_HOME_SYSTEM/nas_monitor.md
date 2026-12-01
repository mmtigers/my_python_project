## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `nas_monitor.py` |
| 言語 | Python |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |
| 解析基準コミット | `dbbfc81` |

## 関連ドキュメント

* [nas_utils.md](./nas_utils.md) - 類似目的の別モジュール(本ファイルはNAS死活監視・リテンション削除を担当、`nas_utils.py`は他モジュール向けのNASフォールバック管理ユーティリティを提供する役割分担と推測される)
* [config.md](./config.md) - `NAS_IP`, 各保持日数等の設定値を提供
* [database.md](./database.md) - `save_log_generic`の実体
* [notification_service.md](./notification_service.md) - `send_push`の実体
* [utils.md](./utils.md) - `get_now_iso`の実体。Issue #592で追加された`get_now_jst`（8時判定のJST基準化に使用）の実体でもある
* [analysis_service.md](./analysis_service.md) - `save_to_db`が書き込む`nas_records`テーブルを`load_nas_status`で読み、ダッシュボードのNASステータスカード・NAS状態パネルへ供給する読み手側(Issue #168)

## 2. ファイルの概要

* **（Issue #651 の横展開）** `check_ping` の `subprocess.run` に `timeout=self.timeout + 5` を付与し、`TimeoutExpired` は warning ログを出して「疎通しない」(`False`)として扱う。`ping -c 1 -W <timeout>` の `-W` は ping 自身の応答待ちしか縛らないため、ping プロセス自体が固まると監視ループが戻らなくなる。

* NASの死活監視（Ping疎通確認、マウント確認、書き込み権限確認）、ディスク使用量の取得、障害時のフォールバックへの自動切替検知、およびNAS復旧時のフォールバックデータ自動同期と通知を行う。
* あわせて、NVR録画・カメラスナップショット・DBバックアップといった保持期間を超えたファイルを定期的（レポート時刻）に自動削除するリテンションクリーンアップ機能を持つ。

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `errno`（Issue #450で追加） | 標準ライブラリ | `_cleanup_empty_dirs`で`os.rmdir`失敗時の`OSError.errno`が`errno.ENOTEMPTY`(ディレクトリが空でない、想定内)かどうかを判定するため | 根拠: `import errno` (行番号: 1 / 抜粋: "import errno") |
| `os` | 標準ライブラリ | ファイルパス操作、存在確認、削除など | 根拠: `import os` (行番号: 2 / 抜粋: "import os") |
| `shutil` | 標準ライブラリ | ディスク使用量の取得 | 根拠: `import shutil` (行番号: 4 / 抜粋: "import shutil") |
| `subprocess` | 標準ライブラリ | pingおよびrsyncコマンドの実行 | 根拠: `import subprocess` (行番号: 6 / 抜粋: "import subprocess") |
| `sys` | 標準ライブラリ | モジュール検索パスへの親ディレクトリ追加 | 根拠: `import sys` (行番号: 7 / 抜粋: "import sys") |
| `time` | 標準ライブラリ | 保持期間の基準時刻（カットオフ）の計算 | 根拠: `import time` (行番号: 9 / 抜粋: "import time") |
| `Dict, Optional, Any, Tuple` | 標準ライブラリ(typing) | 型アノテーション | 根拠: `from typing import Dict, Optional, Any, Tuple` (行番号: 10 / 抜粋: "from typing import Dict...") |
| `config` | 自作モジュール | NASのIP、マウント先、LINE ID、保持期間などの設定値取得 | 根拠: `import config` (行番号: 15 / 抜粋: "import config") |
| `setup_logging` | 自作モジュール | ロガーの初期化と取得 | 根拠: `setup_logging` (行番号: 18 / 抜粋: "from core.logger import setup...") |
| `save_log_generic` | 自作モジュール | データベースへのログ保存 | 根拠: `save_log_generic` (行番号: 19 / 抜粋: "from core.database import sav...") |
| `get_now_iso`, `retry_with_backoff`（Issue #292） | 自作モジュール | 現在時刻のISOフォーマット取得、NAS I/O向けExponential Backoffリトライ | 根拠: `get_now_iso`, `retry_with_backoff` (行番号: 20 / 抜粋: "from core.utils import get_now_iso, retry_with_backoff, get_now_jst") |
| `get_now_jst`（Issue #592で追加） | 自作モジュール | JSTの現在時刻(aware `datetime`)の取得。以前は`from datetime import datetime`で`datetime.now()`（ホストOSのタイムゾーン設定に依存するnaive時刻）を直接使っており、この「8時以降」判定はJSTの8時を意図していたため、ホストがJST以外の設定だと意図しない実時刻で判定されてしまう問題があった。本関数への置き換えに伴い`from datetime import datetime`のimportは不要になり削除された | 根拠: `from core.utils import get_now_iso, retry_with_backoff, get_now_jst` (行番号: 20 / 抜粋: "from core.utils import get_now_iso, retry_with_backoff, get_now_jst")、`now = get_now_jst()` (行番号: 605〜607 / 抜粋: "# Issue #592: 「8時以降」判定はJSTの8時を意図しており、ホストOSのタイムゾーン\n        # 設定に依存するnaiveなdatetime.now()ではなく明示的にJSTの現在時刻を使う。\n        now = get_now_jst()") |
| `send_push` | 自作モジュール | プッシュ通知の送信 | 根拠: `send_push` (行番号: 22 / 抜粋: "from services.notification...") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `config`の各設定値 | 具体的な設定値や型、スキーマ（NAS_IP、保持日数、バックアップ/録画ディレクトリ等）が不明 | 根拠: `config` (行番号: 15 / 抜粋: "import config") |
| `setup_logging` | ログの出力先、フォーマット等の詳細が不明 | 根拠: `setup_logging` (行番号: 18 / 抜粋: "from core.logger import setup...") |
| `save_log_generic` | データベースの接続情報やテーブルスキーマの詳細が不明 | 根拠: `save_log_generic` (行番号: 19 / 抜粋: "from core.database import sav...") |
| `get_now_iso` | タイムゾーンや出力される正確な文字列フォーマットが不明 | 根拠: `get_now_iso` (行番号: 20 / 抜粋: "from core.utils import get_no...") |
| `send_push` | 実際の送信先仕様（`target`引数と各種チャンネルの関連）が不明 | 根拠: `send_push` (行番号: 22 / 抜粋: "from services.notification...") |
| 外部コマンド`ping` | 実行環境に依存するためコマンドの正確な挙動が不明 | 根拠: `subprocess.run` (行番号: 54〜59 / 抜粋: "cmd = ["ping", "-c", "1"...]") |
| 外部コマンド`rsync` | 実行環境に依存するためコマンドの正確な挙動が不明 | 根拠: `subprocess.run` (行番号: 92〜99 / 抜粋: "cmd = [") |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### クラス `NasMonitor`

* **役割**: NASの状態監視、ディスク使用量確認、障害復旧時の自動切り戻し処理、および保持期間超過ファイルの自動削除をまとめたクラス。
* 根拠: `class NasMonitor:` (行番号: 46〜658 / 抜粋: "class NasMonitor:")



### 関数 `__init__`

* **役割**: クラス内の設定値（IP、パス、タイムアウト時間、書き込みチェックのリトライ回数、ステータス保存ファイルなど）を`config`等から初期化する。
* 根拠: `def __init__(self) -> None:` (行番号: 49〜71 / 抜粋: "def __init__(self) -> None:")


* **引数/リクエスト**: なし
* 根拠: `def __init__(self) -> None:` (行番号: 49 / 抜粋: "def __init__(self) -> None:")


* **戻り値/レスポンス**: `None`
* 根拠: `def __init__(self) -> None:` (行番号: 49 / 抜粋: "def __init__(self) -> None:")


* **副作用**: クラスのインスタンス変数の定義。`self.write_check_retries`は`config.NAS_WRITE_CHECK_RETRIES`（未設定時デフォルト3）から`check_write_permission`のリトライ回数として初期化される。
* 根拠: `self.ip: str = getattr(config, "NAS_IP", "")` (行番号: 48〜52 / 抜粋: "self.ip: str = getattr(co...")、`self.write_check_retries: int = getattr(config, "NAS_WRITE_CHECK_RETRIES", 3)` (行番号: 62 / 抜粋: "self.write_check_retries: int = getattr(config, \"NAS_WRITE_CHECK_RETRIES\", 3)")


* **エラーハンドリング**: なし
* 根拠: 関数内の処理全体 (行番号: 49〜71 / 抜粋: "def __init__(self) -> None:")



### 関数 `_load_state`

* **役割**: 前回の監視状態（正常/異常）をJSONファイルから読み込む。存在しない場合は正常として扱う。
* 根拠: `def _load_state(self) -> Dict[str, bool]:` (行番号: 73〜91 / 抜粋: "def _load_state(self) -> Di...")


* **引数/リクエスト**: なし
* 根拠: `def _load_state(self) -> Dict[str, Any]:` (行番号: 73 / 抜粋: "def _load_state(self) -> Dict[str, Any]:")


* **戻り値/レスポンス**: `Dict[str, Any]`（状態辞書。ファイルが無い初回は`{"is_healthy": True}`、破損時は`{"is_healthy": False}`）
* 根拠: (参照: NasMonitor._load_state / 抜粋: "return {\"is_healthy\": True}  # 初回(ファイル無し)は正常とみなす", "return {\"is_healthy\": False}", "return state")


* **副作用**: ローカルファイルの読み込み(**#661** で`core/state_file.read_json`(flock + tmp + `os.replace`の共通実装)へ一本化)。
* 根拠: (参照: NasMonitor._load_state / 抜粋: "state = state_file.read_json(self.state_file, default=sentinel)")


* **エラーハンドリング**: 本メソッドに`try`/`except`は無い。`state_file.read_json`が破損時に返す番兵(`sentinel`)か、辞書でない値を受け取った場合はエラーログを出して異常継続扱いの値を返す。
* 根拠: (参照: NasMonitor._load_state / 抜粋: "if state is sentinel or not isinstance(state, dict):\n            logger.error(\"State load error (異常継続扱いにフォールバック)\")")
* **（Issue #653 で変更）** ファイルが存在するのに JSON として読めない(書き込み途中の電源断等で破損)場合は、以前の「正常(`is_healthy: True`)」ではなく `{"is_healthy": False}`(異常継続扱い)を返す。障害中に状態が壊れると「障害中だった」事実が失われ、復旧時の `sync_fallback_data` がスキップされていたため。ファイルが無い初回のみ正常とみなす。

### 関数 `_save_state`

* **役割**: 現在の監視状態をJSONファイルとして保存する。
* 根拠: `def _save_state(self, state: Dict[str, Any]) -> None:` (行番号: 93〜102 / 抜粋: "def _save_state(self, state: Dict[str, Any]) -> None:")


* **引数/リクエスト**: `state`: `Dict[str, Any]`
* 根拠: (参照: NasMonitor._save_state / 抜粋: "def _save_state(self, state: Dict[str, Any]) -> None:")


* **戻り値/レスポンス**: `None`
* 根拠: `-> None:` (参照: _save_state / 抜粋: "-> None:")


* **副作用**: ローカルファイルへの書き込み(**#661** で`core/state_file.write_json_atomic`へ一本化)。
* 根拠: (参照: NasMonitor._save_state / 抜粋: "if not state_file.write_json_atomic(self.state_file, state):")


* **エラーハンドリング**: 本メソッドに`try`/`except`は無い。`state_file.write_json_atomic`が失敗(`False`)を返した場合にエラーログを出力する。
* 根拠: (参照: NasMonitor._save_state / 抜粋: "logger.error(\"State save error\")")
* **（Issue #653 で変更）** 素の `open('w')` ではなく、`<state_file>.tmp.<pid>` に書き切って `fsync` したうえで `os.replace` で原子的に差し替える(`switchbot_power_monitor._save_persisted_states` と同方式)。失敗時は一時ファイルを削除する。`tests/test_nas_monitor.py::TestNasMonitorStateFileRobustness` が破損時フォールバックと原子的書き込みを固定する。

### 関数 `check_ping`

* **役割**: `ping`コマンドを実行し、NASへのネットワーク疎通を確認する。
* 根拠: `def check_ping(self) -> bool:` (行番号: 104〜132 / 抜粋: "def check_ping(self) -> boo...")


* **引数/リクエスト**: なし
* 根拠: `def check_ping(self) -> bool:` (行番号: 104 / 抜粋: "def check_ping(self) -> boo...")


* **戻り値/レスポンス**: `bool`（成功時True）
* 根拠: `return res.returncode == 0` (行番号: 126 / 抜粋: "return res.returncode == 0")


* **副作用**: 外部プロセス(`ping`コマンド)の実行。
* 根拠: `subprocess.run(cmd, ...)` (参照: check_ping / 抜粋: "res = subprocess.run(")


* **エラーハンドリング**: `Exception`を捕捉し、エラーログ出力後`False`を返す。
* 根拠: `except Exception as e:` (参照: check_ping / 抜粋: "except Exception as e:")



### 関数 `check_mount`

* **役割**: マウントポイントがシステム上に存在し、かつ正しくマウントされているか判定する。
* 根拠: `def check_mount(self) -> bool:` (行番号: 134〜138 / 抜粋: "def check_mount(self) -> bo...")


* **引数/リクエスト**: なし
* 根拠: `def check_mount(self) -> bool:` (行番号: 134 / 抜粋: "def check_mount(self) -> bo...")


* **戻り値/レスポンス**: `bool`（マウントされていればTrue）
* 根拠: `return os.path.ismount(self.mount_point)` (行番号: 138 / 抜粋: "return os.path.ismount(self...")


* **副作用**: なし
* 根拠: 関数内の処理全体 (行番号: 134〜138 / 抜粋: "def check_mount(self) -> bo...")


* **エラーハンドリング**: なし
* 根拠: 関数内の処理全体 (行番号: 134〜138 / 抜粋: "def check_mount(self) -> bo...")



### 関数 `check_write_permission`

* **役割**: NASのマウント先(`self.mount_point`直下の`.write_test.<pid>.<ns>`、試行ごとに一意なファイル名)に対し、別プロセス(`sys.executable -c`)でopen/write/close/removeを実行して書き込み権限を確認する。CIFSマウントのストールで本体プロセスが巻き込まれてハングしないよう、サブプロセスをタイムアウト付きで待ち受ける。タイムアウト発生時は最大`self.write_check_retries`回(総試行回数)までExponential Backoff（`2 ** attempt`秒、0-indexed、上限なし）で再試行する。**Issue #292**で、リトライループの機構自体を共通ユーティリティ`core.utils.retry_with_backoff`(`config.py`の`verify_and_initialize_storage`と共用)に委譲するようリファクタリングされたが、`write_check_retries`が「総試行回数」を意味する既存の属性名との整合を保つため、`retry_with_backoff`へは`max_retries=self.write_check_retries - 1`(初回を含まない追加リトライ回数)を渡している。リトライ対象は`subprocess.TimeoutExpired`のみで、`CalledProcessError`/`OSError`は従来どおりリトライしない(挙動そのものは変更していない純粋なリファクタリング)。
* 根拠: `def check_write_permission(self) -> bool:` (行番号: 149〜219 / 抜粋: "def check_write_permission(self) -> bool:")、`retry_with_backoff(...)`呼び出し (参照: check_write_permission / 抜粋: "retry_with_backoff(\n                _attempt,\n                max_retries=self.write_check_retries - 1,\n                retryable_exceptions=(subprocess.TimeoutExpired,),")


* **引数/リクエスト**: なし
* 根拠: `def check_write_permission(self) -> bool:` (行番号: 149 / 抜粋: "def check_write_permission(self) -> bool:")


* **戻り値/レスポンス**: `bool`（書き込み・削除成功時True。全リトライを使い切ってタイムアウトした場合、または`CalledProcessError`/`OSError`発生時はFalse）
* 根拠: `return True` (行番号: 149)、`return False` (行番号: 162, 165) / 抜粋: "return True"


* **副作用**: サブプロセス(`sys.executable -c <script>`)の起動によるテストファイルの作成・削除。タイムアウト時は`retry_with_backoff`内の`time.sleep`によるリトライ待機(`_on_retry`コールバック経由で警告ログも出力)。最終リトライでもタイムアウトした場合は診断のため`self.check_ping()`・`self.check_mount()`を追加で実行する。
* 根拠: `subprocess.run([sys.executable, "-c", script, test_file], timeout=self.timeout, check=True, capture_output=True)` (`_attempt`内、行番号: 121〜128)、`_on_retry`コールバック定義 (行番号: 130〜135)、`diag_ping_ok = self.check_ping()` / `diag_mount_ok = self.check_mount() if diag_ping_ok else False` (行番号: 155〜156)


* **エラーハンドリング**: `retry_with_backoff`が`subprocess.TimeoutExpired`のみをリトライ対象として実行し、全リトライ失敗時は最後の`TimeoutExpired`を再送出する。呼び出し元の`except subprocess.TimeoutExpired:`でこれを捕捉し、`self.check_ping()`/`self.check_mount()`の結果を添えてエラーログを出力し`False`を返す。`subprocess.CalledProcessError`または`OSError`は`retry_with_backoff`の`retryable_exceptions`に含まれないため即座に伝播し、呼び出し元の`except (subprocess.CalledProcessError, OSError) as e:`でリトライせずエラーログ出力後`False`を返す（この経路ではping/mount診断ログは出力されない）。
* 根拠: `except subprocess.TimeoutExpired:` (行番号: 150〜162)、`except (subprocess.CalledProcessError, OSError) as e:` (行番号: 163〜165)



### 関数 `sync_fallback_data`

* **役割**: フォールバックディレクトリ(`self.fallback_dir`)配下の`assets`サブディレクトリのみを対象に、`rsync`コマンドを利用してNAS側の`self.nas_project_root`配下`assets`(=`NAS_PROJECT_ROOT/assets`。通常のNAS疎通時に`config.ASSETS_DIR`が指すパスと同一)へ同期・移動し、空ディレクトリを削除の上、復旧通知を送信する。`fallback_dir`直下には`last_memory_alert.txt`(`memory_monitor.py`)・`last_tv_lock.txt`(`tv_lock_monitor.py`)など、本来ローカル専用でNASに属さない他モニターの状態ファイルも同居しているため、同期対象を`assets`サブディレクトリに明示的に限定し、これらを巻き込んで移動・削除しないようにしている。
* 根拠: `def sync_fallback_data(self) -> None:` (行番号: 221〜262 / 抜粋: "def sync_fallback_data(self...")、`fallback_assets_dir = os.path.join(self.fallback_dir, "assets")` (行番号: 165)、`nas_assets_dir = os.path.join(self.nas_project_root, "assets")` (行番号: 170)


* **引数/リクエスト**: なし
* 根拠: `def sync_fallback_data(self) -> None:` (行番号: 221 / 抜粋: "def sync_fallback_data(self...")


* **戻り値/レスポンス**: `None`
* 根拠: `-> None:` (参照: sync_fallback_data / 抜粋: "-> None:")


* **副作用**: 外部プロセス(`rsync`コマンド)の実行、元ファイル(`fallback_dir/assets`配下のみ)の削除、外部APIによるプッシュ通知送信。
* 根拠: `subprocess.run(cmd, ...)` および `send_push(...)` (行番号: 223, 228〜231 / 抜粋: "res = subprocess.run(cmd...")


* **エラーハンドリング**: 同期失敗時(`returncode != 0`)のエラーログ出力。`rsync`が120秒でタイムアウトした場合(`subprocess.TimeoutExpired`)専用のエラーログ出力。および想定外の`Exception`を捕捉してのエラーログ出力。
* 根拠: `if res.returncode == 0:` の `else:` ブロック (行番号: 194〜195)、`except subprocess.TimeoutExpired:` (行番号: 196〜197)、`except Exception as e:` (行番号: 198〜199)



### 関数 `_cleanup_empty_dirs`

* **役割**: 指定されたディレクトリ配下の空ディレクトリを再帰的に削除する。
* 根拠: `def _cleanup_empty_dirs(self, path: str) -> None:` (行番号: 264〜276 / 抜粋: "def _cleanup_empty_dirs(sel...")


* **引数/リクエスト**: `path`: `str`
* 根拠: `path: str` (行番号: 264 / 抜粋: "path: str")


* **戻り値/レスポンス**: `None`
* 根拠: `-> None:` (参照: _cleanup_empty_dirs / 抜粋: "-> None:")


* **副作用**: ディレクトリの削除（ファイルシステム操作）。失敗時（`ENOTEMPTY`以外）は`logger.warning`によるログ出力。
* 根拠: `os.rmdir(dir_path)` (行番号: 270 / 抜粋: "os.rmdir(dir_path)")


* **エラーハンドリング**: **（Issue #450 で修正）** 以前は`OSError`を捕捉し`pass`することで、空でないディレクトリの削除失敗（想定内のENOTEMPTY）だけでなく、権限エラー等それ以外のOSErrorも種別を問わず一律で握りつぶしていた。現在は捕捉した`OSError`の`e.errno`を調べ、`errno.ENOTEMPTY`(ディレクトリが空でない、想定内のケース)のみ無視し、それ以外は`logger.warning(f"空ディレクトリの削除に失敗しました: {dir_path}: {e}")`でログに残す。
* 根拠: `except OSError as e:` (参照: _cleanup_empty_dirs / 抜粋: "except OSError as e:\n                    # #450: 「ディレクトリが空でない」は無視してよい想定内のケースだが、\n                    # 権限エラー等それ以外のOSErrorは種別を問わず握りつぶしていたため\n                    # 気づけなかった。ENOTEMPTY以外はログに残す。\n                    if e.errno != errno.ENOTEMPTY:\n                        logger.warning(f\"空ディレクトリの削除に失敗しました: {dir_path}: {e}\")")



### 関数 `get_disk_usage`

* **役割**: マウントポイントのディスク容量（全体、使用量、空き容量をGB単位）と使用率を計算する。
* 根拠: `def get_disk_usage(self) -> Optional[Dict[str, float]]:` (行番号: 278〜310 / 抜粋: "def get_disk_usage(self) ->...")


* **引数/リクエスト**: なし
* 根拠: `def get_disk_usage(self) -> Optional[Dict[str, float]]:` (行番号: 278 / 抜粋: "def get_disk_usage(self) ->...")


* **戻り値/レスポンス**: `Optional[Dict[str, float]]`（容量情報を含む辞書、失敗時はNone）
* 根拠: `return {...}` または `return None` (行番号: 133〜138, 141 / 抜粋: "return { "total_gb": ...}")


* **副作用**: なし
* 根拠: 関数内の処理全体 (行番号: 278〜310 / 抜粋: "def get_disk_usage(self) ->...")


* **エラーハンドリング**: `Exception`を捕捉し、エラーログ出力後`None`を返す。
* 根拠: `except Exception as e:` (参照: get_disk_usage / 抜粋: "except Exception as e:")



### 関数 `cleanup_old_files`

* **役割**: 指定ディレクトリ配下を再帰的に走査し、保持日数（`retention_days`）を超えたファイルを削除し、削除件数と解放容量(GB)を返す。`extensions`が`None`の場合は拡張子で絞り込まず、ディレクトリ内の全ファイルを削除対象にする(Issue #191で追加。単一種類の成果物専用であることが保証されているディレクトリ向け)。
* 根拠: `def cleanup_old_files(self, directory: str, retention_days: int, extensions: Optional[Tuple[str, ...]]) -> Dict[str, Any]:` とdocstring (行番号: 312〜370 / 抜粋: "extensions が None の場合は拡張子で絞り込まず")


* **引数/リクエスト**: `directory` (`str`), `retention_days` (`int`), `extensions` (`Optional[Tuple[str, ...]]`。`None`可)
* 根拠: 定義部 (行番号: 312〜370 / 抜粋: "def cleanup_old_files(")


* **戻り値/レスポンス**: `Dict[str, Any]`（`{"deleted_count": int, "freed_gb": float}`。`directory`が未指定またはディレクトリでない場合は空の集計値を返す）
* 根拠: `return result` (行番号: 237, 257 / 抜粋: "return result")


* **副作用**: 保持期間を超えたファイルの削除（ファイルシステム操作）。
* 根拠: `os.remove(path)` (参照: cleanup_old_files / 抜粋: "os.remove(path)")


* **エラーハンドリング**: ファイルの`mtime`/`size`取得や削除時に発生した`OSError`を個別に捕捉し、警告ログを出力してそのファイルをスキップする（処理全体は継続）。
* 根拠: `except OSError as e:` (参照: cleanup_old_files / 抜粋: "logger.warning(f"Cleanup skip...")



### 関数 `run_retention_cleanup`

* **（Issue #537 で修正）** 削除対象に「スナップショット(ローカル退避)」= `config.FALLBACK_ROOT/assets/snapshots`(`RECORDING_RETENTION_DAYS`、`.jpg`/`.jpeg`)を追加した。`camera_monitor` は起動時に NAS が落ちていると退避先に書き続け、`sync_fallback_data` は「異常→正常」遷移時にしか rsync しないため、それ以降の退避ファイルは誰にも掃除されず SD カードに蓄積していた。
* 根拠: (参照: run_retention_cleanup / 抜粋: "(\"スナップショット(ローカル退避)\",\n             os.path.join(getattr(config, \"FALLBACK_ROOT\", \"\"), \"assets\", \"snapshots\"),")

* **役割**: NVR録画・カメラスナップショット・タイムラプス動画・DBバックアップの4種類のディレクトリそれぞれについて、設定された保持日数を超えたファイルを`cleanup_old_files`経由で削除し、1件以上削除があった場合はまとめて通知を送信する。タイムラプス動画の削除対象パスは以前`config.ASSETS_DIR/timelapse`(NAS側)を指しており、実際の生成先(`monitors/smart_timelapse_generator.py`の`setup_directories`)であるローカルの`config.BASE_DIR/assets/timelapse`と食い違っていたため、誰も書かないNAS側ディレクトリを掃除し、誰も掃除しないローカルディレクトリにファイルが無限蓄積していた(Issue #171)。生成先と同じローカルパスに修正済み。DBバックアップ対象は以前拡張子`.db`のみに限定していたが、`DB_BACKUPS_DIR`は`services/backup_service.py`のDBダンプ(`.db`)と`_backup_config_files`によるDB以外の設定ファイルコピー(`config.py`/`.env`/`devices.json`。拡張子は`.py`/なし/`.json`)の両方の出力専用ディレクトリであるため、`.db`限定では設定ファイルのバックアップコピーが一切削除されず無限蓄積していた(Issue #191)。`DB_BACKUPS_DIR`はバックアップ専用ディレクトリであることを踏まえ、`extensions=None`(拡張子で絞り込まず全ファイル対象)に修正した。
* **（Issue #1155 で追加）最新世代の安全弁**: 「DBバックアップ」対象だけは `cleanup_old_files(..., keep_newest=DB_BACKUP_KEEP_MIN_GENERATIONS)`(7)で呼ぶ。`cleanup_old_files` は `keep_newest` が正なら、ファイル名から日時(`_BACKUP_TIMESTAMP_RE` = `_YYYYMMDD_HHMMSS`)を除いた種類ごと(`home_system_*.db`・`devices_*.json`・`config_*.py` 等)に、更新時刻の新しい順に7件を保持日数に関係なく残す。以前は mtime が `DB_BACKUP_RETENTION_DAYS`(30日)より古いファイルを件数に関係なく消していたため、バックアップが30日以上止まったまま気づかないと NAS 上のバックアップが全部消ええた。毎日1世代ずつ増える通常時は保持期間の方が長いので挙動は変わらない。他の対象(録画等)は `keep_newest=0`(従来どおり)。
**（#1168 から移植）** 残す世代数は実行時に `config.DB_BACKUP_KEEP_LATEST`(環境変数 `DB_BACKUP_KEEP_LATEST`、既定7、0 で安全弁を無効)を読む。`DB_BACKUP_KEEP_MIN_GENERATIONS` は `config` に値が無いときの既定値。
* 根拠: `DB_BACKUP_KEEP_MIN_GENERATIONS: int = 7` (参照: DB_BACKUP_KEEP_MIN_GENERATIONS)

  **Issue #733 (AUDIT-003)**: ここまでの削除対象はすべて「ファイル」で、SQLite の「行」を消す経路はリポジトリ内に1つも存在しなかった。同じ1日1回のタイミングで `_run_db_row_retention` を呼び、`services/db_retention_service.py` による行の保持期間削除も行う。既定(`config.DB_ROW_RETENTION_ENABLED=false`)はドライランで、削除予定件数を数えて通知に載せるだけで1行も消さない。
* 根拠: `def run_retention_cleanup(self) -> None:` (行番号: 372〜448 / 抜粋: "def run_retention_cleanup(sel...")
* **（Issue #359 で追加）** 削除対象に「録画VODキャッシュ」（`BASE_DIR/data/hls_streams/vod`、拡張子 `.ts`/`.m3u8`/`.txt`、保持日数 `config.HLS_VOD_RETENTION_DAYS`＝既定3日）を追加。`services/camera_service.py` の `generate_record_playlist` が生成するセグメントは1日分で数GB規模だが、以前はどこにも削除経路が無くローカル(SDカード)に無制限に蓄積していた。
* **（Issue #1091 で変更）** 録画VODの生成処理（ffmpeg による HLS(.ts) 化）は廃止され、このディレクトリに置かれるのは `services/record_playlist_service.py` の録画索引（`index_<日付>.json`）だけになった。削除対象の拡張子に `.json` を加え、旧方式の残り（`.ts`/`.m3u8`/`.txt`）と索引を同じ保持期間で削除する（索引は消えても次の閲覧時に作り直される）。
* 根拠: `getattr(config, "HLS_VOD_RETENTION_DAYS", 3), (".ts", ".m3u8", ".txt", ".json")),`
* 根拠: `("タイムラプス動画", os.path.join(getattr(config, "BASE_DIR", ""), "assets", "timelapse"), ...)` (行番号: 266〜273)
* 根拠: `("DBバックアップ", getattr(config, "DB_BACKUPS_DIR", None), ..., None)` とコメント (参照: run_retention_cleanup / 抜粋: "拡張子は .db に限らない")


* **引数/リクエスト**: なし
* 根拠: `def run_retention_cleanup(self) -> None:` (行番号: 372 / 抜粋: "def run_retention_cleanup(sel...")


* **戻り値/レスポンス**: `float`(NAS 配下で削除した合計 GB)
* 根拠: `-> float:` (参照: run_retention_cleanup / 抜粋: "-> float:")


* **副作用**: `cleanup_old_files`経由のファイル削除、`_run_db_row_retention` 経由の**SQLite の行の削除（`config.DB_ROW_RETENTION_ENABLED=true` のときのみ。既定はドライラン）**、および削除件数が1件以上あった場合の外部APIへのプッシュ通知送信。
* 根拠: `result = self.cleanup_old_files(...)` (行番号: 350), `send_push(...)` (行番号: 365〜368)


* **エラーハンドリング**: なし（対象ディレクトリが未設定(`falsy`)の場合は`continue`でその対象をスキップするのみ）。
* 根拠: `if not directory: continue` (参照: run_retention_cleanup / 抜粋: "if not directory:\n continue")



### 関数 `_run_db_row_retention` (Issue #733 で追加)

* **役割**: `services/db_retention_service.run_db_retention()` を呼び、通知に載せる行を `format_summary_lines()` で組み立てて返す。`run_retention_cleanup` の末尾から呼ばれ、ファイル削除の集計行と同じ箇条書きに連結される。
* 根拠: `def _run_db_row_retention(self) -> list[str]:` (行番号: 498 / 抜粋: "def _run_db_row_retention(")

* **引数/リクエスト**: なし
* 根拠: `def _run_db_row_retention(self) -> list[str]:` (行番号: 498)

* **戻り値/レスポンス**: `list[str]`（通知に追記する行。ドライランで削除予定が0件なら空リスト＝通知に何も足さない）
* 根拠: `def _run_db_row_retention(self) -> list[str]:` (行番号: 498)

* **副作用**: `config.DB_ROW_RETENTION_ENABLED` が `True` かつ直近のバックアップが確認できた場合のみ、SQLite の行を削除する（不可逆）。既定は `False` で1行も削除しない。
* 根拠: `def _run_db_row_retention(self) -> list[str]:` (行番号: 498)

* **エラーハンドリング**: `sqlite3.Error` と `OSError` を捕捉して `logger.error` を出し空リストを返す。捕捉をこの2種に絞っているのは、この経路で現実に起きるのが「DB のロック・破損」と「バックアップ先(NAS)が見えない」だからで、それ以外の例外はバグとして呼び出し元へ伝播させる。DB 側の失敗でファイル削除の集計通知まで道連れにしないための構造。
* 根拠: `def _run_db_row_retention(self) -> list[str]:` (行番号: 498)

### 関数 `_run_cleanup_and_verify` / `_alert_capacity_while_unhealthy` (2026-12-01 の満杯障害で追加)

* **`_run_cleanup_and_verify(before)`**: `run_retention_cleanup`(戻り値は NAS 配下で削除した GB)を実行して使用量を取り直す。削除量が `CLEANUP_VERIFY_MIN_GB`(5GB)以上なのに使用量の減少がその `CLEANUP_VERIFY_MIN_RATIO`(0.5)未満なら、ごみ箱(trashbox)の確認を促す通知を `error` チャンネルへ送る。戻り値は削除後の使用量(取得失敗時は削除前の値)。
* **`_alert_capacity_while_unhealthy(usage, state)`**: 書き込みチェック失敗中でも、使用率が `NAS_FULL_ALERT_PERCENT`(90%)超なら `error` チャンネルへ1日1回通知する(`last_full_alert_date` を共有)。

### 関数 `save_to_db`

* **役割**: NASの監視結果（Ping、マウント状態）とディスク使用率をデータベースに保存する。`config.SQLITE_TABLE_SENSOR`(=`device_records`)への書き込みに加えて、`config.SQLITE_TABLE_NAS`(=`nas_records`)へも書き込む(Issue #168)。以前は`device_records`にしか書き込んでおらず、ダッシュボードのNASステータスカード(`views/dashboard/summary.py`の`get_nas_status_simple`)・NAS状態パネル(`views/dashboard/log_tab.py`)が読む`analysis_service.load_nas_status`は`nas_records`テーブルを対象にしているため、これらの表示が常に「データなし」のままだった。`nas_records`側のスキーマ(`status_ping`/`status_mount`列は文字列`'OK'`/`'NG'`)に合わせ、bool引数`ping_ok`/`mount_ok`をそれぞれ`"OK"`/`"NG"`の文字列へ変換して書き込む。`usage`が`None`(NAS到達不能時)の場合、`total_gb`/`used_gb`/`free_gb`列には`None`を書き込む(`percent`列は`device_records`向けと同じく`usage`が`None`のとき`0`を使う既存のロジックをそのまま流用する)。
* 根拠: `def save_to_db(self, ping_ok: bool, mount_ok: bool, usage: Optional[Dict[str, float]]) -> None:` (行番号: 515〜553 / 抜粋: "def save_to_db(self, ping_...")
* 根拠: `save_log_generic(\n            getattr(config, "SQLITE_TABLE_NAS", "nas_records"),\n            ["timestamp", "device_name", "ip_address", "status_ping", "status_mount",\n             "total_gb", "used_gb", "free_gb", "percent"],\n            (\n                get_now_iso(),\n                self.device_name,\n                self.ip,\n                "OK" if ping_ok else "NG",\n                "OK" if mount_ok else "NG",\n                usage['total_gb'] if usage else None,\n                usage['used_gb'] if usage else None,\n                usage['free_gb'] if usage else None,\n                percent\n            )\n        )` (行番号: 306〜321)


* **引数/リクエスト**: `ping_ok: bool`, `mount_ok: bool`, `usage: Optional[Dict[str, float]]`
* 根拠: 定義部 (行番号: 515 / 抜粋: "def save_to_db(self, ping_...")


* **戻り値/レスポンス**: `None`
* 根拠: `-> None:` (参照: save_to_db / 抜粋: "-> None:")


* **副作用**: 外部ファイル(`core.database`)の関数呼び出しによるデータベース書き込み(`device_records`・`nas_records`の2テーブルへ、それぞれ独立した`save_log_generic`呼び出しで書き込む)。
* 根拠: `save_log_generic(...)` (行番号: 287〜298, 306〜321)


* **エラーハンドリング**: なし
* 根拠: 関数内の処理全体 (行番号: 515〜553 / 抜粋: "def save_to_db(self, ping_...")



### 関数 `run`

* **（2026-09-06 品質監査で修正）** 日次レポート(`is_report_time`)の判定を `now.hour == 8` の一致から「`now.hour >= 8` かつ状態ファイルの `last_report_date` が今日でない」に変更し、送信後に `last_report_date` を `_save_state` で保存する(Issue #388 で保持期間削除側に施したのと同じ修正。scheduler の実行間隔のずれで 7:5x → 9:0x になった日はレポートが丸ごと飛んでいた)。`today_str` の算出は両判定より前に移動した。
* 根拠: (行番号: 612, 653〜654 / 抜粋: "is_report_time = now.hour >= 8 and previous_state.get(\"last_report_date\") != today_str", "if is_report_time:\n            previous_state[\"last_report_date\"] = today_str")
* **（Issue #592で修正）** 上記「8時以降」判定に使う現在時刻(`now`)の取得方法自体を、ホストOSのタイムゾーン設定に依存するnaiveな`datetime.now()`から`core.utils.get_now_jst()`（Issue #592で追加、"Asia/Tokyo"のaware `datetime`を返す）に置き換えた。「8時以降」判定はJSTの8時を意図しているため、ホストがJST以外の設定だと本来と異なる実時刻で日次レポート・保持期間クリーンアップの両方が判定されてしまう問題があった（Issue #382/#293と同じ不具合クラス）。この変更に伴い`from datetime import datetime`のimportは不要になり削除された。回帰テストの`TestNasMonitorDailyReportOncePerDay`クラスは、`freeze_time(...)`の引数をJST時刻の文字列からUTC相当の文字列に変更した（freezegunは素の文字列をUTCとして解釈するため。例: `freeze_time("2026-09-06 09:05:00")`は元々JST 9:05のつもりだったが実際にはUTC 9:05=JST 18:05と解釈されており、修正前から気づかれずにいたテスト側のバグだった。修正後は`freeze_time("2026-09-06 00:05:00")  # JST 09:05`のようにUTC時刻を明示する）。
* 根拠: `now = get_now_jst()` (行番号: 605〜607 / 抜粋: "# Issue #592: 「8時以降」判定はJSTの8時を意図しており、ホストOSのタイムゾーン\n        # 設定に依存するnaiveなdatetime.now()ではなく明示的にJSTの現在時刻を使う。\n        now = get_now_jst()")

* **役割**: Ping、マウント、書き込み権限の確認を順に実行し、状態変化（正常⇔異常）の判定と保存、DBへの記録を必ず行う。異常継続中はここで処理を終了し、正常時はさらに保持期間超過ファイルの自動削除（レポート時刻のみ）と、状況（容量不足・定時）に応じた通知を統括する。
* 根拠: `def run(self) -> None:` (行番号: 555〜658 / 抜粋: "def run(self) -> None:")
* **（Issue #388 で修正）** 保持期間クリーンアップの「1日1回」判定を `now.hour == 8` から「`now.hour >= 8` かつ状態ファイルの `last_cleanup_date` が今日でない」に変更し、実行後に `last_cleanup_date` を保存する。scheduler の実行間隔は毎回 3600〜3610s と少しずつ後ろにずれるため、7:59 台の次が 9:00 台になる日は 8 時台の実行が無く、その日の削除がまるごとスキップされていた。あわせて健全性遷移時の `_save_state` は `previous_state` を丸ごと保存し、`last_cleanup_date` を消さないようにした。
* 根拠: `today_str = now.strftime("%Y-%m-%d")` (行番号: 417〜418)、`previous_state["is_healthy"] = False` (行番号: 383〜389)、`previous_state["is_healthy"] = True` (行番号: 392〜397)


* **引数/リクエスト**: なし
* 根拠: `def run(self) -> None:` (行番号: 555 / 抜粋: "def run(self) -> None:")


* **戻り値/レスポンス**: `None`
* 根拠: `-> None:` (参照: run / 抜粋: "-> None:")


* **副作用**: `save_to_db`呼び出し（毎回）、`send_push`呼び出し（異常検知時・容量不足時・定時レポート時）、`sync_fallback_data`呼び出し（復旧検知時）、`run_retention_cleanup`呼び出し（レポート時刻のみ、ファイル削除を伴う）、および`_save_state`によるステート保存。
* 根拠: `self.save_to_db(...)` (行番号: 462), `send_push(...)` (行番号: 446, 512〜515), `self.sync_fallback_data()` (行番号: 456), `self.run_retention_cleanup()` (行番号: 491)


* **エラーハンドリング**: 異常継続時はDB記録後に早期リターンし、以降のレポート・クリーンアップ処理には到達しない。ディスク使用量取得に失敗した場合（`usage`が`None`）も早期リターンする。
* 根拠: `if not is_currently_healthy: return` (行番号: 404〜405) および `if not usage: return` (行番号: 410〜411)



> **2026-12-01 の変更(以下の記述より優先)**: `run` はマウントされていれば異常中も使用量を取得して記録し、容量警告を出す。`get_disk_usage` は別スレッドで `timeout` 秒だけ待つ。使用量が取得できないときの `percent` は 0 ではなく NULL。使用率95%(`NAS_CRITICAL_PERCENT`)以上の警告は `report` ではなく `error` チャンネルへ送る。保持期間削除は `_run_cleanup_and_verify` 経由で呼ぶ。

## 5. 処理フロー図

```mermaid
flowchart TD
    Start([Start]) --> Ping{Pingは成功?}

    Ping -- Yes --> Mount{Mount確認成功?}
    Ping -- No --> Eval[is_currently_healthy = False]

    Mount -- Yes --> Write{Write権限あり?}
    Mount -- No --> Eval

    Write -- Yes --> Healthy[is_currently_healthy = True]
    Write -- No --> Eval

    Eval --> LoadState
    Healthy --> LoadState

    LoadState[前回状態の読込 : _load_state] --> CheckTransition1

    CheckTransition1{正常 -> 異常?}
    CheckTransition1 -- Yes --> SaveErr[状態保存: False]
    SaveErr --> PushErr[外部：エラー通知送信]
    PushErr --> GetUsage

    CheckTransition1 -- No --> CheckTransition2{異常 -> 正常?}
    CheckTransition2 -- Yes --> Sync[外部：データ同期 sync_fallback_data]
    Sync --> SaveOK[状態保存: True]
    SaveOK --> GetUsage
    CheckTransition2 -- No --> GetUsage

    GetUsage{現在正常?}
    GetUsage -- Yes --> CalcUsage[ディスク使用量取得]
    GetUsage -- No --> CalcUsageNull[使用量 = Null]

    CalcUsage --> SaveDB
    CalcUsageNull --> SaveDB

    SaveDB[DBへ状態保存: save_to_db] --> CheckStatus{現在正常?}

    CheckStatus -- No --> End([End])
    CheckStatus -- Yes --> UsageExist{使用量取得成功?}

    UsageExist -- No --> End
    UsageExist -- Yes --> CalcFlags[使用率>90%判定 & レポート時刻(8時)判定]

    CalcFlags --> ReportTimeCheck{レポート時刻?}
    ReportTimeCheck -- Yes --> RunRetention[保持期間超過ファイルの自動削除\nrun_retention_cleanup]
    ReportTimeCheck -- No --> CheckNotify
    RunRetention --> CheckNotify

    CheckNotify{使用率>90% OR レポート時刻?}
    CheckNotify -- Yes --> PushNotify[外部：状態通知送信]
    CheckNotify -- No --> End

    PushNotify --> End

```

## 6. 依存関係図

```mermaid
flowchart TD
    subgraph SubNasMonitor["nas_monitor.py"]
        NasMonitor["NasMonitor"]
    end

    subgraph SubExternal["外部要素・標準モジュール"]
        config["config モジュール"]
        db["core.database.save_log_generic"]
        logger["core.logger.setup_logging"]
        utils["core.utils.get_now_iso"]
        utilsJst["core.utils.get_now_jst (Issue #592)"]
        push["services.notification_service.send_push"]
        pingCmd["OS Command: ping"]
        rsyncCmd["OS Command: rsync"]
        stateFile["Local File: nas_monitor_state.json"]
        retentionDirs["ファイルシステム: NVR録画/スナップショット/DBバックアップ ディレクトリ"]
    end

    NasMonitor --> config
    NasMonitor --> db
    NasMonitor --> logger
    NasMonitor --> utils
    NasMonitor --> utilsJst
    NasMonitor --> push
    NasMonitor --> pingCmd
    NasMonitor --> rsyncCmd
    NasMonitor --> stateFile
    NasMonitor --> retentionDirs

```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 | 根拠 |
| --- | --- | --- | --- |
| 高 | `config.py` | NASのIP、マウントポイント、LINE ID、NVR録画/スナップショット/DBバックアップの各保持日数・ディレクトリなどの初期設定値全体を把握するため。 | 根拠: `getattr(config, "NAS_IP", ...)` (行番号: 52 / 抜粋: "getattr(config, "NAS_IP"...")、`getattr(config, "NVR_RECORD_DIR", ...)` (行番号: 173〜178) |
| 中 | `services/notification_service.py` | `target="discord"`が内部でどのように処理・分岐されているか特定するため。 | 根拠: `send_push(...)` (参照: run / 抜粋: "target="discord", channel=channel") |
| 中 | `core/database.py` | 引数で渡しているデータが実際にどのような型やテーブル構造で保存されているか確認するため。 | 根拠: `save_log_generic(...)` (参照: NasMonitor.save_to_db / 抜粋: "save_log_generic(") |

## 8. 保守上の注意点

* **（2026-12-01 の障害で追加）** NAS の共有のごみ箱が有効だと、保持期間削除は空きを増やさず `trashbox` に溜まる(Issue #902 の再発)。根本の対策は NAS 管理画面でごみ箱を無効にすることで、本スクリプトの検知はその設定が戻った場合の保険。削除直後の空き容量の反映が NAS 側で遅れる場合に誤検知しうるかは、実機では未確認。
* **（Issue #1042で追加）生存ログ（heartbeat）**: 正常時に何も出さないため、ログからは「動いていない」のか「正常で無音」なのか区別できなかった。実行の最後に `core.heartbeat.log_daily_heartbeat("nas_monitor", logger)` を呼び、1日1回だけ INFO で `💓 [heartbeat] ... は稼働中です` を出す（詳細は [heartbeat.md](./heartbeat.md)）。`__main__` で `monitor.run()` が例外なく戻ったときだけ出る(例外で落ちれば出ない)。
* **（Issue #902で追加）** 容量不足警告(使用率90%超)は、状態ファイルの `last_full_alert_date` が今日でないときだけ送り、送信後に今日の日付を保存する(1日1回)。以前は使用率が高止まりしている間、実行のたび(約1時間おき)に同じ警告が届いていた。日次レポートの時刻に容量不足と重なった場合は1通にまとめ、`last_report_date` と `last_full_alert_date` の両方を保存する。使用率が90%以下に戻れば `last_full_alert_date` は参照されず、再び超えた日にまた1回届く。
* **[2026-09 チャンネル再設計]** 容量不足警告・定期稼働レポート(512〜515行目)は、以前`channel = "error" if is_full else "report"`の条件分岐でどちらか一方へ送っていたが、いずれの場合も運用者向けチャンネル(`channel="report"`)へ統合された。NAS障害検知(446〜449行目)は変更なく即時対応チャンネル(`channel="error"`)のままだが、直前の`logger.error(...)`(439〜444行目)に`extra={"skip_discord": True}`を新たに付け、catch-all経由での二重通知(同じ障害が2チャンネルに別々に届く事態)を避けている。
* `sync_fallback_data`関数内における`rsync --remove-source-files`の実行は、転送完了後に転送元のファイル群を削除する副作用を持つ。加えて`timeout=120`が設定されており、NASマウントが応答不能になった場合は`subprocess.TimeoutExpired`として専用のエラーログが出力される。
* `sync_fallback_data`の同期先は以前`self.mount_point`(=`config.NAS_MOUNT_POINT`直下、例`/mnt/nas/`)を直接指定しており、アプリが実際に読み書きする`NAS_PROJECT_ROOT`(=`NAS_MOUNT_POINT/home_system`)の1階層下に配置されないため退避データが参照されない場所へ移動されてしまい、さらに同期元も`self.fallback_dir`全体だったため`last_memory_alert.txt`(`memory_monitor.py`)・`last_tv_lock.txt`(`tv_lock_monitor.py`)などローカル専用の状態ファイルまで巻き込んで移動・削除していた(Issue #162)。修正により、`__init__`で新設された`self.nas_project_root`(=`getattr(config, "NAS_PROJECT_ROOT", ...)`、31〜33行目)配下の`assets`を同期先に、`self.fallback_dir`配下の`assets`サブディレクトリのみを同期元に限定している(165, 170行目)。
* **[修正済み] `_cleanup_empty_dirs`のOSError握りつぶし（Issue #450）**: 以前は`os.rmdir`実行時の`OSError`が全て`pass`されており、ディレクトリが空でない（`ENOTEMPTY`、想定内）以外の予期せぬ権限エラー等も種別を問わず握りつぶされていた。現在は`e.errno`が`errno.ENOTEMPTY`の場合のみ無視し、それ以外は`logger.warning`でログに残すよう修正された。
* `cleanup_old_files`はファイルの`mtime`（更新日時）のみで削除対象を判定するため、意図的にタイムスタンプが古いまま保持したいファイルも保持日数を超えていれば削除対象となる点に注意が必要。
* `run_retention_cleanup`は`is_report_time`（毎日8時台）にのみ実行されるため、1日1回しか実行機会がない。8時台にスクリプトが実行されなかった場合、その日はクリーンアップがスキップされる。
* **（Issue #592で修正）** 上記「8時台」判定の基準となる現在時刻(`now`)の取得を、ホストOSのタイムゾーン設定に依存するnaiveな`datetime.now()`から、"Asia/Tokyo"のaware `datetime`を返す`core.utils.get_now_jst()`（[utils.md](./utils.md)参照）に置き換えた(417行目)。Issue #592自体は元々`monitors/camera_monitor.py`(#382)と`services/quest_service.py`(#293)の2件の既存修正がタイムゾーン非依存かどうかを検証する調査だったが（結論: 両方とも元からタイムゾーン非依存で問題なし）、その追加調査で本ファイルの「8時以降」判定を含む別の4箇所が実際にホスト依存のnaive時刻を使っていたことが判明し、本ファイルはその修正対象の1つとなった。`from datetime import datetime`のimportは不要になり削除された。回帰テストの`TestNasMonitorDailyReportOncePerDay`は`freeze_time(...)`の引数をJST時刻からUTC相当の文字列に変更し(freezegunは素の文字列をUTCとして解釈するため)、`test_review_2026_09_04_server_fixes.py::test_cleanup_runs_once_per_day_regardless_of_exact_hour`は偽の`datetime`クラスを`monitors.nas_monitor.datetime`へ代入するパッチから`monkeypatch.setattr("monitors.nas_monitor.get_now_jst", lambda: fake_now["value"])`（可変dictホルダー）へ変更された。
* `run_retention_cleanup`の「DBバックアップ」対象は以前拡張子`.db`のみに限定していたが、同じ`DB_BACKUPS_DIR`には`services/backup_service.py`の`_backup_config_files`がコピーする設定ファイルのバックアップ(`config.py`/`.env`/`devices.json`。`.env`はコピー時に拡張子なしのファイル名になる)も置かれるため、`.db`限定では設定ファイルのバックアップコピーが一切削除対象にならず無限蓄積していた(Issue #191)。`DB_BACKUPS_DIR`がバックアップ専用ディレクトリであることを踏まえ、`extensions=None`(拡張子で絞り込まず全ファイル対象)に修正した。`cleanup_old_files`の`extensions`引数はこれに合わせて`Optional[Tuple[str, ...]]`となり、`None`の場合は拡張子チェックをスキップする。
* `run`関数内において、`check_ping`、`check_mount`、`check_write_permission`はショートサーキット評価のように実装されており、前段が`False`の場合は後段は実行されず即座に`False`が代入される。
* `run`関数内において、`save_to_db`は正常・異常を問わず毎回呼び出されるが、`is_currently_healthy`が`False`の場合はそこで早期リターンし、以降のリテンションクリーンアップおよびレポート通知ロジックには到達しない。
* `__init__`の`self.fallback_dir`は以前存在しない属性名`FALLBACK_DIR`を参照しており常に`getattr`のデフォルト値へフォールバックしていたが、`config.FALLBACK_ROOT`(実属性名)を参照するよう修正された(28行目)。ただし`config.FALLBACK_ROOT`の実際の値(`BASE_DIR/temp_fallback`)と`getattr`のフォールバック文字列(`"/tmp/temp_fallback"`)は異なるパスである点に注意。
* `save_to_db`が`device_records`テーブルへ書き込むNAS使用率は、以前は電池残量用に後付けされた`battery_level`列へ誤って流用されていたが、マイグレーション`migrations/0006_add_device_records_nas_usage_percent.sql`で新設された専用列`nas_usage_percent`へ書き込み先が切り替えられた(205行目)。過去に`battery_level`へ書き込まれた行はマイグレーション対象外でそのまま残る。
* `save_to_db`は以前`device_records`テーブルにしか書き込んでおらず、`nas_records`テーブル(`config.SQLITE_TABLE_NAS`)を読むダッシュボードのNASステータスカード・NAS状態パネルは常に「データなし」だった(Issue #168、`analysis_service.load_nas_status`参照)。修正後は`nas_records`へも独立した`save_log_generic`呼び出しで書き込む。`device_records`側の書き込みは、この修正時点で他にこの行を読む本番コードが見当たらなかったため、削除はせずそのまま残してある(両テーブルへ同じ監視結果を重複して記録する構成になった)。
* **（Issue #292でリトライループ機構を一元化・ポリシー自体は非対称のまま維持）** `check_write_permission`と`config.py`の`verify_and_initialize_storage`は、Exponential Backoffの「ループ機構」自体を共通ユーティリティ`core.utils.retry_with_backoff`に集約した(`docs/reports/MY_HOME_SYSTEM/NAS_TIMEOUT_INVESTIGATION_2026-08-24.md` §4.3/§7.2で提案されていた対応)。ただし、リトライ対象の例外集合という「ポリシー」自体はあえて変更していない: `check_write_permission`は依然として`subprocess.TimeoutExpired`のみをリトライ対象(`retryable_exceptions=(subprocess.TimeoutExpired,)`)とし、`subprocess.CalledProcessError`や`OSError`(例: マウント未確立直後のENOENTでサブプロセス側の`open()`が失敗し非ゼロ終了コードになるケース)は引き続きリトライされず即座に`False`を返す。一方`verify_and_initialize_storage`は`(OSError, PermissionError, IOError)`を包括的にリトライ対象としており、この非対称性自体は解消していない。これはリトライ対象例外を広げる変更が実際のNASマウント無しでは安全性を検証できないため(このクラウド実行環境ではNASマウント自体を検証できない)、デッドコード/重複コードの除去にとどめ、ポリシー自体の変更は意図的に見送った判断である。ポリシーを揃えるかどうかは実機での挙動確認後にユーザーと相談の上判断すべき別課題として残す。
* Issue #289で`send_push`のシグネチャが再設計され、`target="discord"`のみの呼び出しに`user_id`(LINE宛先)引数が不要になった。これに伴い本ファイルの4箇所の`send_push`呼び出しからは、以前存在した第1引数`config.LINE_USER_ID`(target="discord"であるにも関わらずLINE宛先を渡していた不整合)が撤去されている。

## 9. 不明事項一覧

| 項目 | 理由 | 必要なファイル |
| --- | --- | --- |
| 設定値の初期値と定義内容 | `config`モジュール内の変数（`NAS_IP`、`NVR_RECORD_DIR`、`ASSETS_DIR`、`DB_BACKUPS_DIR`、各保持日数等）が外部に依存しているため | `config.py` |
| DBのカラムの型定義 | `save_log_generic`がブラックボックスであり、`percent`や`mount_ok`がどう保存されるか不明なため | `core/database.py` |
| ISO時刻のタイムゾーン | `get_now_iso`の戻り値のタイムゾーンの扱いが不明なため | `core/utils.py` |

## 相互参照による補足情報

| 元の不明事項 | 判明した内容 | 参照元ドキュメント |
| --- | --- | --- |
| プッシュ通知先の仕様 | `MY_HOME_SYSTEM/services/notification_service.py`の`send_push(messages, *, target="both", channel="notify", user_id=None, image_data=None, filename="snapshot.jpg")`(178〜225行目、Issue #289でシグネチャ再設計)を直接確認した。`target`引数は`"discord"`/`"line"`/`"both"`のいずれかを取り、`"discord"`または`"both"`の場合のみ`_send_discord_webhook`が呼ばれて`channel`引数(error/report/ddd/notify。2026-09チャンネル再設計で`ddd`を追加)に応じたDiscord Webhook URLへ送信される。`user_id`はLINE送信(`target`が`"line"`または`"both"`のとき)にのみ使用され、省略時は`config.LINE_USER_ID`にフォールバックする。本ファイル(`nas_monitor.py`)は`target="discord"`のみで呼び出す4箇所(228, 365, 446, 512行目)いずれも`user_id`を渡していないことを確認した(Issue #289で、以前渡していた`config.LINE_USER_ID`は撤去済み)。 | 直接ソース確認: `MY_HOME_SYSTEM/services/notification_service.py:178-225`（参考: `MY_HOME_SYSTEM/monitors/nas_monitor.py:228, 365, 446, 512`） |
| DBのカラムの型定義 | `MY_HOME_SYSTEM/core/database.py`の`save_log_generic(table, columns_list, values_list)`(77〜96行目)を直接確認した。テーブル名・カラムリスト・値タプルから`INSERT INTO {table} ({columns}) VALUES ({placeholders})`を動的に構築する汎用関数であり、カラムの型自体は本関数には定義がない。本ファイル(`nas_monitor.py`)の`save_to_db`(332〜346行目)は`config.SQLITE_TABLE_SENSOR`（実体`"device_records"`、`config.py`276行目）へ`["timestamp", "device_name", "device_id", "device_type", "contact_state", "nas_usage_percent"]`列でINSERTしており(337行目)、`mount_ok`は独立した列ではなく`contact_state`列に`"mounted"`/`"unmounted"`という文字列として、`percent`（NAS使用率）は`nas_usage_percent`列に格納する設計であることを確認した。型は`MY_HOME_SYSTEM/current_schema.sql`の`CREATE TABLE device_records`で、`timestamp DATETIME NOT NULL`・`device_name TEXT`・`device_id TEXT`・`device_type TEXT`・`contact_state TEXT`・`nas_usage_percent REAL`と定義されている。以前は`battery_level`列（電池残量用に後付けされた列。**現在のスキーマには存在しない**）へ`percent`を誤って流用していたが、`MY_HOME_SYSTEM/migrations/0006_add_device_records_nas_usage_percent.sql`が`ALTER TABLE device_records ADD COLUMN nas_usage_percent REAL;`を実行して専用カラムを新設し、本ファイルの書き込み先も併せて切り替えられたことで、この列の混同は解消された。当該マイグレーションのコメント(2〜4行目)には「monitors/nas_monitor.py がNASのディスク使用率(%)を、電池残量用に後付けされた battery_level カラムへ誤って流用していたため、専用カラムを新設して分離する」「過去に battery_level へ書き込まれた行はそのまま残し、以後の書き込み先のみ切り替える」と明記されている（**旧版が`battery_level`の追加元として挙げていた`MY_HOME_SYSTEM/old/db_fix.py`は`old/`ディレクトリごと削除済みで、ベースライン`migrations/0000_baseline_schema.sql`の`device_records`にも`battery_level`は含まれないため、この列は現在のスキーマ定義のどこにも存在しない**。実機DBに残っている場合は過去の一回限りスクリプトの痕跡である）。 | 直接ソース確認: `MY_HOME_SYSTEM/core/database.py:77-96`, `MY_HOME_SYSTEM/monitors/nas_monitor.py:332-346`, `MY_HOME_SYSTEM/config.py:276`, `MY_HOME_SYSTEM/current_schema.sql`, `MY_HOME_SYSTEM/migrations/0000_baseline_schema.sql:90-105`, `MY_HOME_SYSTEM/migrations/0006_add_device_records_nas_usage_percent.sql:1-5`（参考: [database.md](./database.md)） |
| ISO時刻のタイムゾーン | `MY_HOME_SYSTEM/core/utils.py`12〜13行目を直接確認した。`get_now_iso() -> str`は`return datetime.datetime.now(pytz.timezone("Asia/Tokyo")).isoformat()`という1行の実装であり、`pytz`ライブラリで明示的に"Asia/Tokyo"タイムゾーンを付与した現在時刻をISO 8601形式（オフセット付き、例: `2026-08-22T12:34:56.789012+09:00`）の文字列として返すことを確認した。 | 直接ソース確認: `MY_HOME_SYSTEM/core/utils.py:12-13` |
| 設定値の初期値と定義内容 | `MY_HOME_SYSTEM/monitors/nas_monitor.py`を直接確認したところ、本ファイルは`config`の値を`getattr(config, "属性名", デフォルト値)`で参照している(26〜29, 173〜178行目)。対応する`config.py`側の実体を直接確認した: `NAS_IP: str = os.getenv("NAS_IP", "")`(Issue #663 で実環境の IP を既定値から外した。未設定なら `check_ping()` が疎通確認をスキップして True を返し、マウント/書き込みの判定に委ねる — ここで False を返すと「アドレスを知らない」だけで NAS 障害と判定してフォールバックへ退避してしまうため)、`NAS_CHECK_TIMEOUT: int = 5`(409行目、ハードコード)、`NVR_RECORD_DIR: str = os.path.join(NAS_MOUNT_POINT, "home_system", "nvr_recordings")`(436行目)、`RECORDING_RETENTION_DAYS: int = int(os.getenv("RECORDING_RETENTION_DAYS", "30"))`(442行目)、`DB_BACKUP_RETENTION_DAYS: int = int(os.getenv("DB_BACKUP_RETENTION_DAYS", "30"))`(444行目)、`DB_BACKUPS_DIR: str = os.path.join(NAS_PROJECT_ROOT, "db_backups")`(445行目)、`ASSETS_DIR`は224〜227行目で`ensure_safe_path_with_backoff(os.path.join(NAS_PROJECT_ROOT, "assets"), "assets")`(NAS到達不能時はローカルの`temp_fallback/assets`へフェイルソフト)。以前は`nas_monitor.py`28行目が存在しない属性名`FALLBACK_DIR`を参照しており常にデフォルト値へフォールバックしていたが、修正コミット(`fix quest data and config bugs`)により現在は`getattr(config, "FALLBACK_ROOT", "/tmp/temp_fallback")`(28行目)に変更され、`config.py`に実在する属性`FALLBACK_ROOT: str = os.path.join(BASE_DIR, "temp_fallback")`(213行目)を正しく参照するようになったことを確認した。ただし`config.FALLBACK_ROOT`の値(`BASE_DIR/temp_fallback`)と`getattr`のフォールバック文字列(`"/tmp/temp_fallback"`)は異なるパスであるため、両者が一致するとは限らない点は変わらず残る。 | 直接ソース確認: `MY_HOME_SYSTEM/config.py:213, 408-409, 436, 442-445`, `MY_HOME_SYSTEM/monitors/nas_monitor.py:26-29, 173-178`（`FALLBACK_ROOT`属性への参照に修正済みであることを確認） |

## 10. 自己検証結果

* [x] 推測・外部ファイルの仕様を一切含んでいない
* [x] 全関数・全クラス・全コンポーネントを列挙した
* [x] 全てのインポート要素を列挙した
* [x] すべての仕様説明に「根拠（行番号・抜粋）」を明記した
* [x] 根拠漏れが0件である
* [x] Mermaid構文にエラーの原因となる記号（エスケープ漏れ）がない
* [x] 不明事項を漏れなく列挙した

完了
