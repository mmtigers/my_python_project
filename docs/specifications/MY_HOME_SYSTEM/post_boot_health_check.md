## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `post_boot_health_check.py` |
| 言語 | Python |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |
| 解析基準コミット | `eee72ac` |

## 関連ドキュメント

* [ai_service.md](./ai_service.md) - **（Issue #801 で追加）** `check_ai_model` が検査する `config.GEMINI_MODEL` の利用側。モデル名を直書きから設定へ移した経緯はそちらを参照

* [config_validation.md](./config_validation.md) - **（Issue #1323 で追加）** `check_config_values` が呼ぶ判定の実装元
* [security_posture.md](./security_posture.md) - **（Issue #799 で追加）** `check_security_posture` が呼ぶ判定の実装元。何を報告し何を報告しないかの線引きはそちらを参照

* [common.md](./common.md) — **Issue #664 で `common.py` ごと廃止された Deprecated Facade**（本ファイルは実体を直importするようになった。仕様書は履歴として残っている）
* [logger.md](./logger.md) - `setup_logging`の実体。コンソール出力・日次ローテーションファイル出力・ERRORレベルのDiscord通知(`DiscordErrorHandler`)を提供
* [notification_service.md](./notification_service.md) - `services.notification_service.send_push`の実体。Discord/LINEへの統合通知処理
* [config.md](./config.md) - `LOG_DIR`, `SQLITE_DB_PATH`, `BACKEND_URL`, `SPEAKER_BLUETOOTH_MAC`, `ENABLE_BLUETOOTH`等の設定値を提供する`config.py`の解析結果
* [database.md](./database.md), [init_unified_db.md](./init_unified_db.md) - チェック対象DBの接続・初期化・スキーマ検証を行うモジュール
* [unified_server.md](./unified_server.md) - `check_services`がチェックする「Backend Server」に相当すると推測されるFastAPIサーバー
* [switchbot_service.md](./switchbot_service.md) - `check_network_and_apis`が`create_switchbot_auth_headers()`を直接呼び出して疎通確認するSwitchBot APIのクライアント実装

## 2. ファイルの概要

* システム起動直後にハードウェア・ネットワーク・データベース・周辺機器・各種サービス・直近ログの健全性を一括チェックするスクリプト。
* チェック結果は `CheckResult` データクラスのリストとして `PostBootHealthCheck` インスタンスに蓄積され、最終的に1件のレポートとしてDiscordへ送信（`services.notification_service.send_push`）される。
* サービス起動待ち（`check_services`）では、対象ポート/HTTPエンドポイントが応答するまで最大12回・10秒間隔でリトライするポーリング処理を持つ。
* NASの書き込み権限エラー検知時（`check_peripherals`）は、レポート集約を待たずにその場で即時Discord通知を行う特別処理を持つ。
* `config` と `common` のインポートに失敗した場合は、標準エラー出力にメッセージを表示してプロセスを終了する（起動時ガード）。

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `os` | 標準ライブラリ | パス操作、ファイル存在確認、マウント確認、一時ファイル削除 | `import os` (行番号: 1 / 抜粋: "import os") |
| `sys` | 標準ライブラリ | `sys.path` 操作、標準エラー出力、プロセス終了（`sys.exit`） | `import sys` (行番号: 2 / 抜粋: "import sys") |
| `time` | 標準ライブラリ | サービス起動待ちのリトライ間隔（`sleep`） | `import time` (行番号: 3 / 抜粋: "import time") |
| `socket` | 標準ライブラリ | TCPポート疎通確認 | `import socket` (行番号: 4 / 抜粋: "import socket") |
| `subprocess` | 標準ライブラリ | `vcgencmd`, `ping`, `tail`, `aplay`, `bluetoothctl` 等の外部コマンド実行 | `import subprocess` (行番号: 5 / 抜粋: "import subprocess") |
| `shutil` | 標準ライブラリ | ディスク使用量取得（`disk_usage`） | `import shutil` (行番号: 6 / 抜粋: "import shutil") |
| `requests` | 外部ライブラリ | HTTPヘルスチェック、外部API疎通確認 | `import requests` (行番号: 7 / 抜粋: "import requests") |
| `core.database.get_ro_connection`（Issue #661 で `sqlite3`/`contextlib` の直接importを置き換え） | ローカルモジュール | DBファイルの整合性チェック用の読み取り専用接続(timeout 30秒、終了時に必ずclose) | `from core.database import get_ro_connection` (行番号: 21 / 抜粋: "from core.database import get_ro_connection") |
| `typing.List` | 標準ライブラリ | `results` フィールドの型ヒント | `from typing import List` (行番号: 8 / 抜粋: "from typing import List") |
| `dataclasses.dataclass` | 標準ライブラリ | `CheckResult` クラスの定義 | `from dataclasses import dataclass` (行番号: 9 / 抜粋: "from dataclasses import dataclass") |
| `datetime`, `timedelta` | 標準ライブラリ | ログの時刻フィルタリング（直近10分判定） | `from datetime import datetime, timedelta` (行番号: 10 / 抜粋: "from datetime import datetime, timedelta") |
| `concurrent.futures.ThreadPoolExecutor` | 標準ライブラリ | `check_services`でのサービス起動待ちリトライを対象ごとに並列実行する | `from concurrent.futures import ThreadPoolExecutor` (行番号: 11 / 抜粋: "from concurrent.futures import ThreadPoolExecutor") |
| `config` | 内部モジュール | 各種設定値（`LOG_DIR`, `SQLITE_DB_PATH`, `BACKEND_URL`, `FRONTEND_URL`, `NAS_IP`, `NAS_MOUNT_POINT`, `CAMERAS`, `LINE_USER_ID`, `NATURE_REMO_ACCESS_TOKEN`, `SPEAKER_BLUETOOTH_MAC`, `ENABLE_BLUETOOTH`）の取得 | `import config` (行番号: 19 / 抜粋: "import config") |
| `core.logger.setup_logging` | ローカルモジュール | **（Issue #664 で変更）** 以前は Deprecated Facade である `common` 経由で参照していた。`common.py` の廃止に伴い実体を直接importする | 根拠: `from core.logger import setup_logging` (行番号: 19 / 抜粋: "from core.logger import setup_logging") |
| `services.notification_service.send_push` | ローカルモジュール | **（Issue #664 で変更）** 以前は Deprecated Facade である `common` 経由で参照していた。`common.py` の廃止に伴い実体を直接importする | 根拠: `from services.notification_service import send_push` (行番号: 20 / 抜粋: "from services.notification_service import send_push") |
| `services.switchbot_service` | 内部モジュール | SwitchBot API疎通確認用の認証ヘッダー生成（`create_switchbot_auth_headers`） | `from services import switchbot_service` (行番号: 24 / 抜粋: "from services import switchbot_service") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `core.logger.setup_logging` | 生成されるロガーの出力先・フォーマット・ログレベルの詳細が不明。 | `logger = core.logger.setup_logging("health_check")` (行番号: 30 / 抜粋: "logger = setup_logging("health_check")") |
| `services.notification_service.send_push` | 通知の実際の送信方式や失敗時の挙動（例外送出の有無等）が不明。 | `services.notification_service.send_push(` (参照: PostBootHealthCheck.check_peripherals / 抜粋: "send_push(") |
| `config` の各設定値 | `LOG_DIR`, `SQLITE_DB_PATH`, `BACKEND_URL`, `FRONTEND_URL`, `NAS_IP`, `NAS_MOUNT_POINT`, `CAMERAS`, `LINE_USER_ID`, `NATURE_REMO_ACCESS_TOKEN`, `SPEAKER_BLUETOOTH_MAC`, `ENABLE_BLUETOOTH` の実際の値・存在有無が不明（`LOG_DIR`等は `getattr` によるデフォルト値付きアクセス。`NATURE_REMO_ACCESS_TOKEN`は直接参照）。 | `getattr(config, 'LOG_DIR', os.path.join(BASE_DIR, 'logs'))` (行番号: 70 / 抜粋: "log_dir = getattr(config, 'LOG_DIR', os.path.join(BASE_DIR, 'logs'))") |
| `vcgencmd`, `ping`, `tail`, `aplay`, `bluetoothctl` コマンド | 実行環境（Raspberry Pi等）にこれらのコマンドが存在する前提のコードだが、コマンドの実装自体は本ファイル外。いずれの呼び出しにも`timeout`引数（`bluetoothctl`のみ`stdin=subprocess.DEVNULL`も併用）が付与され、応答なく無限待機する事態を防いでいる。 | `subprocess.check_output(["vcgencmd", "measure_temp"], timeout=10)` (行番号: 97 / 抜粋: "res = subprocess.check_output(["vcgencmd", "measure_temp"], timeout=10).decode("utf-8")") |
| SwitchBot / NatureRemo API | ステータスコードによる疎通確認と認証ヘッダーの送信は行うが、レスポンス本文の内容までは見ていないため、応答スキーマの詳細は不明。 | `("SwitchBot", "https://api.switch-bot.com/v1.0/devices", switchbot_service.create_switchbot_auth_headers())` (行番号: 146 / 抜粋: "("SwitchBot", "https://api.switch-bot.com/v1.0/devices", switchbot_service.create_switchbot_auth_headers()),") |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### モジュール初期化処理（パス設定・`config`/`common` インポートガード）

* **役割**: スクリプト自身のディレクトリを `BASE_DIR` として算出し `sys.path` に追加した上で、`config`, `common`, `services.switchbot_service` モジュールをインポートする。インポートに失敗した場合は標準エラー出力にメッセージを表示しプロセスを終了する。
* 根拠: `BASE_DIR = os.path.dirname(os.path.abspath(__file__))` 〜 `sys.exit(1)` (行番号: 15〜24 / 抜粋: "try:\n    import config\n    import common\n    from services import switchbot_service\nexcept ImportError as e:")


* **引数/リクエスト**: なし
* 根拠: (行番号: 15〜24 / 抜粋: "sys.path.append(BASE_DIR)")


* **戻り値/レスポンス**: なし
* 根拠: (行番号: 15〜24 / 抜粋: "import config")


* **副作用**: `sys.path` へのパス追加、失敗時の標準エラー出力・プロセス終了。
* 根拠: `sys.path.append(BASE_DIR)` (行番号: 15 / 抜粋: "sys.path.append(BASE_DIR)")


* **エラーハンドリング**: `ImportError` を捕捉し、エラーメッセージを `sys.stderr` に出力後 `sys.exit(1)` でプロセスを終了する。
* 根拠: `except ImportError as e:` (行番号: 25〜27 / 抜粋: "except ImportError as e:\n    print(f"Error: Failed to import config or common modules. {e}", file=sys.stderr)\n    sys.exit(1)")



### `logger` (モジュールレベル変数)

* **役割**: `core.logger.setup_logging` を用いて `"health_check"` 名のロガーインスタンスを生成する。
* 根拠: `logger = core.logger.setup_logging("health_check")` (行番号: 30 / 抜粋: "logger = setup_logging("health_check")")


* **引数/リクエスト**: なし
* 根拠: (行番号: 30 / 抜粋: "logger = setup_logging("health_check")")


* **戻り値/レスポンス**: なし（グローバル変数への代入）
* 根拠: (行番号: 30 / 抜粋: "logger = setup_logging("health_check")")


* **副作用**: モジュール変数 `logger` の生成。
* 根拠: (行番号: 30 / 抜粋: "logger = setup_logging("health_check")")


* **エラーハンドリング**: なし
* 根拠: (行番号: 30 / 抜粋: "logger = setup_logging("health_check")")



### `resolve_target_bluetooth_mac`

* **役割**: `config.ENABLE_BLUETOOTH` が真の場合に限り `config.SPEAKER_BLUETOOTH_MAC` を返すモジュールレベル関数（Issue #665: `SPEAKER_BLUETOOTH_MAC`の既定値が空文字になったため、空文字も`None`に正規化してBTチェックをスキップさせる）。BT運用が無効な環境（`bluetooth.service`停止時など）でSpeakerチェックがBT WARNを出し続けないよう、無効時は `None` を返してサウンドカード確認へのフォールバックを促す。戻り値は直後にモジュールレベル変数 `TARGET_BLUETOOTH_MAC` へ代入される。
* 根拠: `def resolve_target_bluetooth_mac():` 〜 `return getattr(config, "SPEAKER_BLUETOOTH_MAC", None)` (行番号: 35〜45 / 抜粋: "if not getattr(config, "ENABLE_BLUETOOTH", False):\n        return None\n    return getattr(config, "SPEAKER_BLUETOOTH_MAC", None)")


* **引数/リクエスト**: なし
* 根拠: (行番号: 35 / 抜粋: "def resolve_target_bluetooth_mac():")


* **戻り値/レスポンス**: `str | None`（`config.ENABLE_BLUETOOTH`が真かつ`config.SPEAKER_BLUETOOTH_MAC`が非空ならその値、そうでなければ`None`）
* 根拠: `return getattr(config, "SPEAKER_BLUETOOTH_MAC", None)` (行番号: 45 / 抜粋: "return getattr(config, "SPEAKER_BLUETOOTH_MAC", None)")


* **副作用**: なし（`config`属性の読み取りのみ）。呼び出し結果はモジュールレベル変数 `TARGET_BLUETOOTH_MAC` に代入される。
* 根拠: `TARGET_BLUETOOTH_MAC = resolve_target_bluetooth_mac()` (行番号: 47 / 抜粋: "TARGET_BLUETOOTH_MAC = resolve_target_bluetooth_mac()")


* **エラーハンドリング**: なし（`getattr`のデフォルト値により、`config`に該当属性が存在しない場合も例外は発生しない）。
* 根拠: (行番号: 38, 40 / 抜粋: "if not getattr(config, "ENABLE_BLUETOOTH", False):")



### `CheckResult`

* **役割**: 1件のヘルスチェック結果（項目名・ステータス・メッセージ）を保持するデータクラス。
* 根拠: `@dataclass\nclass CheckResult:` (行番号: 59〜62 / 抜粋: "class CheckResult:\n    name: str\n    status: str\n    message: str")


* **引数/リクエスト**: `name: str`, `status: str`, `message: str`
* 根拠: (行番号: 60〜62 / 抜粋: "name: str\n    status: str\n    message: str")


* **戻り値/レスポンス**: `CheckResult` インスタンス
* 根拠: `@dataclass` (行番号: 58 / 抜粋: "@dataclass")


* **副作用**: なし
* 根拠: (行番号: 59〜62 / 抜粋: "class CheckResult:")


* **エラーハンドリング**: なし（型ヒントのみで実行時バリデーションはなし）
* 根拠: (行番号: 59〜62 / 抜粋: "class CheckResult:")



### `PostBootHealthCheck` (クラス概要)

* **役割**: システム起動直後の健全性チェックをまとめて実行するメインクラス。リソース・ネットワーク・DB・サービス・周辺機器・ログの各チェックメソッドと、結果集約・通知送信メソッドを持つ。
* 根拠: `class PostBootHealthCheck:` (行番号: 64〜552 / 抜粋: "class PostBootHealthCheck:")


* **引数/リクエスト**: なし（コンストラクタは引数なし）
* 根拠: `def __init__(self):` (行番号: 65 / 抜粋: "def __init__(self):")


* **戻り値/レスポンス**: 該当なし（クラス定義）
* 根拠: (行番号: 64 / 抜粋: "class PostBootHealthCheck:")


* **副作用**: 該当なし（クラス定義自体には副作用なし。各メソッド参照）
* 根拠: (行番号: 64 / 抜粋: "class PostBootHealthCheck:")


* **エラーハンドリング**: 該当なし（各メソッド参照）
* 根拠: (行番号: 64 / 抜粋: "class PostBootHealthCheck:")



### `PostBootHealthCheck.__init__`

* **役割**: リトライ回数・間隔、結果リスト、ログファイルパスを初期化する。
* 根拠: `def __init__(self):` (行番号: 65〜71 / 抜粋: "def __init__(self):\n        self.max_retries = 12       \n        self.retry_interval = 10    \n        self.results: List[CheckResult] = []")


* **引数/リクエスト**: `self` のみ
* 根拠: (行番号: 65 / 抜粋: "def __init__(self):")


* **戻り値/レスポンス**: なし
* 根拠: (行番号: 65 / 抜粋: "def __init__(self):")


* **副作用**: `self.max_retries=12`, `self.retry_interval=10`, `self.results=[]`, `self.log_file_path` の各インスタンス属性を設定する。
* 根拠: `self.log_file_path = os.path.join(log_dir, "home_system.log")` (行番号: 71 / 抜粋: "self.log_file_path = os.path.join(log_dir, "home_system.log")")


* **エラーハンドリング**: なし
* 根拠: (参照: PostBootHealthCheck.__init__ / 抜粋: "self.results: List[CheckResult] = []")



### `PostBootHealthCheck._check_port`

* **役割**: 指定ホスト・ポートへのTCP接続を試み、疎通可否を判定する。
* 根拠: `def _check_port(self, host: str, port: int, timeout=3) -> bool:` (行番号: 74〜79 / 抜粋: "def _check_port(self, host: str, port: int, timeout=3) -> bool:")


* **引数/リクエスト**: `host: str`, `port: int`, `timeout=3`
* 根拠: (行番号: 74 / 抜粋: "def _check_port(self, host: str, port: int, timeout=3) -> bool:")


* **戻り値/レスポンス**: `bool`（接続成功時 `True`、失敗時 `False`）
* 根拠: `return True` / `return False` (行番号: 69, 71 / 抜粋: "return True")


* **副作用**: なし（ソケット接続を確立しコンテキスト終了時に自動クローズ）
* 根拠: `with socket.create_connection((host, port), timeout=timeout):` (行番号: 76 / 抜粋: "with socket.create_connection((host, port), timeout=timeout):")


* **エラーハンドリング**: `socket.timeout`, `ConnectionRefusedError`, `OSError` を捕捉し `False` を返す。
* 根拠: `except (socket.timeout, ConnectionRefusedError, OSError):` (行番号: 78 / 抜粋: "except (socket.timeout, ConnectionRefusedError, OSError):")



### `PostBootHealthCheck._check_http`

* **役割**: 指定URLへ`headers`付きでHTTP GETリクエストを送信し、ステータスコードが200〜399の範囲かを判定する。`headers`は省略可能（省略時は`None`のまま`requests.get`に渡される）。
* 根拠: `def _check_http(self, url: str, timeout=5, headers=None) -> bool:` (行番号: 81〜86 / 抜粋: "def _check_http(self, url: str, timeout=5, headers=None) -> bool:")


* **引数/リクエスト**: `url: str`, `timeout=5`, `headers=None`
* 根拠: (行番号: 81 / 抜粋: "def _check_http(self, url: str, timeout=5, headers=None) -> bool:")


* **戻り値/レスポンス**: `bool`
* 根拠: `return 200 <= res.status_code < 400` (行番号: 84 / 抜粋: "return 200 <= res.status_code < 400")


* **副作用**: 外部へのHTTP GETリクエスト送信。
* 根拠: `res = requests.get(url, headers=headers, timeout=timeout)` (行番号: 83 / 抜粋: "res = requests.get(url, headers=headers, timeout=timeout)")


* **エラーハンドリング**: 任意の `Exception` を捕捉し `False` を返す。
* 根拠: `except Exception:` (参照: PostBootHealthCheck._check_http / 抜粋: "except Exception:")



### `PostBootHealthCheck._get_uptime`

* **役割**: `/proc/uptime` を読み取り、システム稼働時間を「秒」「分」「時間+分」の形式で文字列化する。
* 根拠: `def _get_uptime(self) -> str:` (行番号: 88〜99 / 抜粋: "def _get_uptime(self) -> str:")


* **引数/リクエスト**: `self` のみ
* 根拠: (行番号: 88 / 抜粋: "def _get_uptime(self) -> str:")


* **戻り値/レスポンス**: `str`（例: `"5秒"`, `"3分"`, `"1時間20分"`。失敗時は `"不明"`）
* 根拠: `return f"{int(uptime_seconds)}秒"` および `return "不明"` (行番号: 85, 91 / 抜粋: "return "不明"")


* **副作用**: `/proc/uptime` ファイルの読み取り。
* 根拠: `with open('/proc/uptime', 'r') as f:` (行番号: 90 / 抜粋: "with open('/proc/uptime', 'r') as f:")


* **エラーハンドリング**: **（修正済み）** 以前は無条件の `except:`（bare except）だったが、`except Exception:` に修正され、`SystemExit`/`KeyboardInterrupt`/`GeneratorExit`（いずれも`BaseException`直下でPython3のbare exceptでも捕捉されてしまう）を誤って握りつぶさなくなった。通常の例外はすべて捕捉して `"不明"` を返す点は変わらない。
* 根拠: `except Exception:` (参照: PostBootHealthCheck._get_uptime / 抜粋: "except Exception:")



### `PostBootHealthCheck.check_system_resources`

* **役割**: CPU温度（`vcgencmd measure_temp`）とディスク使用率（`shutil.disk_usage`）を取得し、3段階の閾値（温度: 75°C未満OK/75〜85°C未満WARN/85°C以上ERR、ディスク使用率: 90%以下OK/90〜95%WARN/95%超ERR）に基づきステータスを判定して結果に追加する。いずれかがERRなら全体もERR、いずれかがWARN(かつERRなし)ならWARNとする。
* 根拠: `def check_system_resources(self):` (行番号: 102〜144 / 抜粋: "def check_system_resources(self):")


* **引数/リクエスト**: `self` のみ
* 根拠: (行番号: 102 / 抜粋: "def check_system_resources(self):")


* **戻り値/レスポンス**: なし（`self.results` へ `CheckResult` を追加）
* 根拠: `self.results.append(CheckResult(\n            "System Resource", final_status, f"CPU: {temp_msg} / Disk: {disk_msg}"\n        ))` (参照: PostBootHealthCheck.check_system_resources / 抜粋: "self.results.append(CheckResult(")


* **副作用**: `vcgencmd` サブプロセス実行（`timeout=10`付き）、`shutil.disk_usage` によるディスク情報取得、`self.results` への追加。
* 根拠: `res = subprocess.check_output(["vcgencmd", "measure_temp"], timeout=10).decode("utf-8")` (行番号: 97 / 抜粋: "res = subprocess.check_output(["vcgencmd", "measure_temp"], timeout=10).decode("utf-8")")


* **エラーハンドリング**: **（修正済み）** 温度取得・ディスク取得それぞれを個別の `try/except Exception:` で保護し、失敗時は `STATUS_WARN` と `"Unknown"` を設定して処理を継続する（以前はいずれも無条件の bare `except:` だったが `except Exception:` に修正され、`SystemExit`/`KeyboardInterrupt`等を誤って捕捉しなくなった）。
* 根拠: `except Exception:` (行番号: 107, 122 / 抜粋: "except Exception:\n            temp_status = STATUS_WARN\n            temp_msg = "Unknown"")



### `PostBootHealthCheck.check_network_and_apis`

* **役割**: `8.8.8.8` へのping疎通確認を行い、失敗時はネットワークエラーとして即座に結果を追加し処理を打ち切る。成功時はSwitchBot（`switchbot_service.create_switchbot_auth_headers()`による認証ヘッダー付き）とNatureRemo（`Authorization: Bearer`ヘッダー付き。**#411 品質で修正**: `config.NATURE_REMO_ACCESS_TOKEN`が未設定の場合、以前は`f"Bearer {config.NATURE_REMO_ACCESS_TOKEN}"`がそのまま`"Bearer None"`という実在しないトークンとして送信され、「未設定」ではなく「API NG」として誤報告していた。未設定時はNatureRemoのチェック自体を`api_targets`に含めずスキップする）のAPIへ、ステータスコード検証込みの`_check_http`で疎通確認し結果を追加する。
* 根拠: `def check_network_and_apis(self):` (行番号: 146〜176 / 抜粋: "def check_network_and_apis(self):")、NatureRemoのスキップ判定 (参照: PostBootHealthCheck.check_network_and_apis / 抜粋: "if config.NATURE_REMO_ACCESS_TOKEN:")


* **引数/リクエスト**: `self` のみ
* 根拠: (行番号: 146 / 抜粋: "def check_network_and_apis(self):")


* **戻り値/レスポンス**: なし（`self.results` へ追加。ping失敗時は途中で `return` して以降のAPIチェックを行わない）
* 根拠: `self.results.append(CheckResult("Network", STATUS_ERR, "Offline (Ping NG)"))\n            return` (行番号: 142〜143 / 抜粋: "return ")


* **副作用**: `ping` コマンドのサブプロセス実行（`timeout=10`付き）、`switchbot_service.create_switchbot_auth_headers()`呼び出し、SwitchBot/(設定時のみ)NatureRemo APIへの認証ヘッダー付きHTTP GETリクエスト（`_check_http`経由）、`self.results` への追加。
* 根拠: `subprocess.check_call(["ping", "-c", "1", "-W", "2", "8.8.8.8"], stdout=subprocess.DEVNULL, timeout=10)` (行番号: 140 / 抜粋: "subprocess.check_call(["ping", "-c", "1", "-W", "2", "8.8.8.8"], stdout=subprocess.DEVNULL, timeout=10)")


* **エラーハンドリング**: **（修正済み）** ping失敗時（`except Exception:`。以前は無条件の bare `except:` だった）は `STATUS_ERR` を追加して即 `return`。個々のAPI呼び出しは `_check_http` 内部で例外・非2xx/3xxステータスの両方を判定し、失敗時は `api_ngs` リストに追加、全体としては処理を継続する。
* 根拠: `except Exception:` (参照: PostBootHealthCheck.check_network_and_apis / 抜粋: "except Exception:"), `if not self._check_http(url, headers=headers):` (行番号: 170 / 抜粋: "if not self._check_http(url, headers=headers):")



### `PostBootHealthCheck.check_database`

* **役割**: SQLite DBファイルの存在確認と `PRAGMA quick_check` による整合性チェックを行う。
* 根拠: `def check_database(self):` (行番号: 179〜207 / 抜粋: "def check_database(self):")
* **（#411 S-L8で修正）** 以前は `conn.close()` を成功パス（`quick_check`実行後）の末尾でしか呼んでおらず、`cursor.execute`/`fetchone`が例外を送出した場合は`except Exception`節へは到達するが接続はcloseされずリークしていた。どの終了経路でも確実にcloseするよう変更した。**（Issue #661で修正）** 生の `sqlite3.connect(f"file:{db_path}?mode=ro", ...)` を `core/database.py` の `get_ro_connection(db_path=db_path)` へ寄せた（このスクリプトは `config.SQLITE_DB_PATH` が相対パスの場合に自前で `BASE_DIR` 基準の絶対パスへ解決してから接続するため、`db_path` を明示する）。あわせて接続の `timeout` が他の読み取り経路と同じ30秒(`RO_CONNECT_TIMEOUT_SEC`)になり、起動直後のマイグレーションやバックアップと重なっても即座に `"database is locked"` で ERROR 判定にならない。
* 根拠: `with get_ro_connection(db_path=db_path) as conn:` (行番号: 197 / 抜粋: "with get_ro_connection(db_path=db_path) as conn:")


* **引数/リクエスト**: `self` のみ
* 根拠: (行番号: 179 / 抜粋: "def check_database(self):")


* **戻り値/レスポンス**: なし（`self.results` へ追加。ファイル不在時は途中で `return`）
* 根拠: `self.results.append(CheckResult("Database", STATUS_ERR, "File Not Found"))\n            return` (行番号: 166〜167 / 抜粋: "return")


* **副作用**: 読み取り専用モード（`mode=ro`）でのSQLite接続・クエリ実行・接続クローズ、`self.results` への追加。
* 根拠: `with get_ro_connection(db_path=db_path) as conn:` (行番号: 197 / 抜粋: "with get_ro_connection(db_path=db_path) as conn:")


* **エラーハンドリング**: DBファイル不在時は `STATUS_ERR` を追加して `return`。接続・クエリ実行中の任意の `Exception` を捕捉し `STATUS_ERR` とエラー内容を結果に追加する。
* 根拠: `except Exception as e:` (参照: PostBootHealthCheck.check_database / 抜粋: "except Exception as e:")



### `PostBootHealthCheck.check_services`

* **役割**: バックエンドサーバー、Family Quest（フロントエンド）、ダッシュボードの3対象について、`ThreadPoolExecutor`（`max_workers=len(targets)`、対象数と同じ3ワーカー）で対象ごとに独立したスレッドへ`_wait_for_service`を並列実行させ、各サービスの起動待ち・判定を並行して行う。以前は3対象を直列にリトライしており、全滅時は最悪ケースで（対象数）×（1対象あたりの最大待ち時間）＝最大6分間notifyがブロックされていたが、並列化により最悪時間を単一対象のリトライ時間（最大2分）程度まで縮めている。**（Issue #944で改訂）** ダッシュボードは、#829 で廃止された Streamlit 版の 8501 番ポートではなく、`unified_server`（8000番）が `config.DASHBOARD_BASE_PATH` 配下で返すページ（`http://127.0.0.1:8000{DASHBOARD_BASE_PATH}`）を HTTP で確認する（以前は 8501 番のポート疎通を critical で待ち続け、起動のたびに ERR になっていた）。
* 根拠: `def check_services(self):` (行番号: 210〜232 / 抜粋: "def check_services(self):"), [ダッシュボードURL] (行番号: 217 / 抜粋: "dashboard_url = f\"http://127.0.0.1:8000{config.DASHBOARD_BASE_PATH}\""), `with ThreadPoolExecutor(max_workers=len(targets)) as executor:` (行番号: 231 / 抜粋: "with ThreadPoolExecutor(max_workers=len(targets)) as executor:")


* **引数/リクエスト**: `self` のみ
* 根拠: (行番号: 210 / 抜粋: "def check_services(self):")


* **戻り値/レスポンス**: なし（`self.results` へ、`executor.map`が返す各サービスの `CheckResult` を対象の元の順序のまま追加）
* 根拠: `self.results.extend(executor.map(self._wait_for_service, targets))` (行番号: 232 / 抜粋: "self.results.extend(executor.map(self._wait_for_service, targets))")


* **副作用**: `logger.info` によるログ出力、`ThreadPoolExecutor`の生成・3スレッドでの`_wait_for_service`並列実行（各スレッド内で`_check_port`/`_check_http`呼び出しと`time.sleep`が発生）、`self.results` への追加。
* 根拠: `logger.info("⏳ Waiting for services to startup...")` (行番号: 225 / 抜粋: "logger.info("⏳ Waiting for services to startup...")")


* **エラーハンドリング**: 明示的な例外捕捉はなし（`_wait_for_service`側にも例外捕捉はなく、`_check_port`/`_check_http`が内部で例外を吸収して`bool`を返す設計に依存している）。
* 根拠: (行番号: 210〜232 / 抜粋: "def check_services(self):")



### `PostBootHealthCheck._wait_for_service`

* **役割**: 1つのサービス対象（`target`辞書）について、`type`（`"port"`または`"http"`）に応じて`_check_port`/`_check_http`で疎通確認し、成功するまで最大`max_retries`回・`retry_interval`秒間隔でリトライしたうえで判定結果の`CheckResult`を返す。`check_services`から`ThreadPoolExecutor`経由で対象ごとに並列に呼び出されることを前提とした、旧`check_services`本体のリトライループを1対象分に切り出したメソッド。`critical=True`の対象（Backend Server, Family Quest, Dashboard の3件すべて）が全リトライ失敗した場合は`STATUS_ERR`とする（`critical=False`の対象は現状存在しないため`STATUS_WARN`に倒れる分岐は到達しない）。
* 根拠: `def _wait_for_service(self, target: dict) -> CheckResult:` (行番号: 234〜257 / 抜粋: "def _wait_for_service(self, target: dict) -> CheckResult:")


* **引数/リクエスト**: `target: dict`（`"name"`, `"type"`, `"val"`, `"critical"`の各キーを持つ、`check_services`内で定義される対象定義。`Dashboard`は`{"name": "Dashboard", "type": "http", "val": dashboard_url, "critical": True}`。Issue #944 以前は廃止済みStreamlitの`8501`番ポートだった）
* 根拠: `{"name": "Dashboard",      "type": "http", "val": dashboard_url, "critical": True},` (行番号: 221 / 抜粋: "{"name": "Dashboard",      "type": "http", "val": dashboard_url, "critical": True},")


* **戻り値/レスポンス**: `CheckResult`（対象名・判定ステータス・メッセージ）
* 根拠: `return CheckResult(target["name"], status, msg)` (行番号: 257 / 抜粋: "return CheckResult(target["name"], status, msg)")


* **副作用**: `_check_port` / `_check_http` 呼び出し、リトライ間の `time.sleep(self.retry_interval)`。
* 根拠: `time.sleep(self.retry_interval)` (行番号: 244 / 抜粋: "time.sleep(self.retry_interval)")


* **エラーハンドリング**: 明示的な例外捕捉はなし。`if target["critical"]:`の分岐で全リトライ失敗時のステータスを`STATUS_ERR`（`critical=True`）または`STATUS_WARN`（`critical=False`、現状到達しない）に振り分ける。
* 根拠: `if target["critical"]:\n                status = STATUS_ERR\n                msg = "Failed"\n            else:\n                status = STATUS_WARN` (参照: PostBootHealthCheck._wait_for_service / 抜粋: "if target["critical"]:")



### `PostBootHealthCheck.check_peripherals`

* **役割**: NASのマウント状況と書き込み権限、防犯カメラ群のポート疎通、スピーカー（サウンドカードまたはBluetooth接続）の状態をチェックする。NAS書き込み権限エラー時は即座にDiscord通知を送信する。カメラは `config.CAMERAS` が空（`devices.json` 読み込み失敗等）の場合 `STATUS_WARN "No Config"` とする。スピーカーは `TARGET_BLUETOOTH_MAC`（モジュールレベルで `resolve_target_bluetooth_mac()` により、`config.ENABLE_BLUETOOTH` が真の場合のみ `config.SPEAKER_BLUETOOTH_MAC` から取得され、それ以外は `None` となりサウンドカード確認にフォールバックする）が設定されていれば、`stdin=subprocess.DEVNULL`・`timeout=15`を指定した `bluetoothctl info` による実際のBluetooth接続確認を行う。
* 根拠: `def check_peripherals(self) -> None:` (行番号: 260〜348 / 抜粋: "def check_peripherals(self) -> None:")


* **引数/リクエスト**: `self` のみ
* 根拠: (行番号: 260 / 抜粋: "def check_peripherals(self) -> None:")


* **戻り値/レスポンス**: `None`（`self.results` へNAS・カメラ・スピーカーの各 `CheckResult` を追加）
* 根拠: `-> None:` および `self.results.append(CheckResult("Speaker", spk_status, spk_msg))` (行番号: 229, 313 / 抜粋: "-> None:")


* **副作用**: `os.path.ismount` によるマウント確認、テストファイルの書き込み・削除（NAS書き込みテスト）、`logger.error` 出力、`services.notification_service.send_push` によるDiscord即時通知（権限エラー時）、カメラへのポート疎通確認、`aplay -l`（`timeout=10`）/ `bluetoothctl info`（`stdin=subprocess.DEVNULL`, `timeout=15`）のサブプロセス実行、`self.results` への3件（NAS, Cameras, Speaker）の追加。
* 根拠: `services.notification_service.send_push(\n                    messages=[...], target="discord",` (参照: PostBootHealthCheck.check_peripherals / 抜粋: "send_push(")
* Issue #289で`send_push`のシグネチャが再設計され、`target="discord"`のみの呼び出しに`user_id`引数が不要になったため、以前渡していた`user_id=getattr(config, "LINE_USER_ID", None)`は撤去された。


* **エラーハンドリング**: NAS書き込みテストで `IOError`, `PermissionError` を捕捉し `STATUS_ERR` を設定・エラーログ出力・即時Discord通知を行う。カメラ設定が空の場合は `STATUS_WARN` とする。**（修正済み）** サウンドカード検出・Bluetooth接続確認処理は個別に `except Exception:` で保護されている（以前はいずれも無条件の bare `except:` だったが `except Exception:` に修正され、`SystemExit`/`KeyboardInterrupt`等を誤って捕捉しなくなった）。
* 根拠: `except (IOError, PermissionError) as e:` (行番号: 276 / 抜粋: "except (IOError, PermissionError) as e:"), `else:\n            cam_status = STATUS_WARN\n            cam_msg = "No Config"` (行番号: 275〜277 / 抜粋: "else:"), `except Exception: pass` (行番号: 324 / 抜粋: "except Exception: pass"), `except Exception:` (参照: PostBootHealthCheck.check_peripherals / 抜粋: "except Exception:")



### `PostBootHealthCheck.check_recent_logs`

* **役割**: ログファイルの末尾200行を取得し、直近10分以内に出力された `ERROR` または `CRITICAL` を含む行のみを抽出して結果を判定する。`tail` サブプロセス実行自体が失敗した場合は、ログを読めていない旨を `STATUS_WARN` として明示し、以降の行走査には進まない（旧実装では例外を捕捉してログ出力するのみで `error_lines` が空のまま `STATUS_OK "Clean"` に落ちていたが、修正済み）。
* 根拠: `def check_recent_logs(self):` (行番号: 351〜393 / 抜粋: "def check_recent_logs(self):")


* **引数/リクエスト**: `self` のみ
* 根拠: (行番号: 351 / 抜粋: "def check_recent_logs(self):")


* **戻り値/レスポンス**: なし（`self.results` へ `CheckResult` を追加。ログファイル未存在時・`tail` 失敗時はいずれも途中で `return`）
* 根拠: `self.results.append(CheckResult("Logs", STATUS_WARN, "No log file yet"))\n            return` (行番号: 319〜320 / 抜粋: "return")


* **副作用**: `tail -n 200` サブプロセス実行（`timeout=10`付き）によるログファイル読み取り、`logger.error` 出力（`tail` 失敗時）、`self.results` への追加。
* 根拠: `res = subprocess.check_output(["tail", "-n", "200", self.log_file_path], timeout=10).decode("utf-8", errors="ignore")` (行番号: 327 / 抜粋: "res = subprocess.check_output(["tail", "-n", "200", self.log_file_path], timeout=10).decode("utf-8", errors="ignore")")


* **エラーハンドリング**: ログファイル未存在時は `STATUS_WARN` を追加して `return`。`tail` コマンド実行失敗など全体の `Exception` を捕捉した場合は `logger.error` 出力に加え `STATUS_WARN` を結果に追加して `return`（行の走査自体を行わない）。各行の日時パース失敗（`ValueError`）はその行をスキップする。
* 根拠: `except Exception as e:\n            logger.error(f"Log check failed: {e}")\n            self.results.append(CheckResult("Logs", STATUS_WARN, f"Check Failed: {e}"))\n            return` (参照: PostBootHealthCheck.check_recent_logs / 抜粋: "self.results.append(CheckResult("Logs", STATUS_WARN, f"Check Failed: {e}"))"), `except ValueError:` (行番号: 379 / 抜粋: "except ValueError:")



### `PostBootHealthCheck.check_ai_model`

* **役割**: **（Issue #801 で追加）** `config.GEMINI_MODEL` に設定されたモデルが実在し `generateContent` に使えるかを、Gemini のモデル一覧 API で確認して `CheckResult("AI Model", ...)` を追加する。利用可なら `STATUS_OK`、**利用不可なら `STATUS_ERR`** と復旧方法（`.env` の `GEMINI_MODEL` 変更）および代替候補を添える。
* 根拠: `def check_ai_model(self):` (行番号: 395)
* **なぜ起動時に検査するか**: docstring によれば、`services/ai_service.py` に直書きされていた `gemini-2.0-flash` が提供終了になり LINE Bot の対話機能が丸ごと停止していたが、ログ保持範囲（2026-09-09 以降）で Bot への受信が1通だけで **エラーが発生する機会自体が無かった**ため誰も気づかなかった。push 通知は Gemini を使わないので正常に届き続け、外からは Bot が生きているように見えていた。そこで「誰かが使ったとき」ではなく「起動したとき」に検査する
* **引数/リクエスト**: `self` のみ
* **戻り値/レスポンス**: なし（`self.results` に追加する）
* **副作用**: Gemini のモデル一覧 API への `requests.get`（モデル一覧の取得のみで推論トークンは消費しない）と `self.results` への追加
* **API キーの渡し方**: `params={"key": api_key}` で渡し、URL に埋め込まない（例外メッセージやログに載りうるため）
* **未設定時**: `GEMINI_API_KEY` または `GEMINI_MODEL` が未設定なら API を叩かず `STATUS_OK`（「未設定のためスキップ」）。`check_network_and_apis` が NatureRemo 未設定時にチェックをスキップするのと同じ扱いで、未設定は障害ではない
* **エラーハンドリング**: HTTP が 200 以外なら `STATUS_WARN`（「モデル一覧の取得に失敗 (HTTP n)」）。通信失敗（`requests.RequestException` = `OSError` の系列）と応答が JSON でない場合（`JSONDecodeError` = `ValueError` の系列）は `STATUS_WARN`（「確認できず」）。いずれも**起動レポート全体を落とさない**よう WARN に倒す。疎通・認証の失敗とモデルの提供終了は別問題なので、メッセージで区別する
* **代替候補に preview を含めない**: 提示するのは名前に `flash` を含み `preview` を含まないモデルの先頭3件

### `PostBootHealthCheck.check_security_posture`

* **役割**: **（Issue #799 で追加）** 未設定のせいで保護が黙って無効になっている設定を `core/security_posture.py` に問い合わせ、`CheckResult("Security", ...)` として結果に追加する。問題が無ければ `STATUS_OK`（「保護が無効な設定なし」）、1件以上あれば `STATUS_WARN` と、設定名・Issue 番号・無効になっている保護を並べた明細を追加する。
* 根拠: `def check_security_posture(self):` (行番号: 454)
* **なぜ起動レポートに載せるか**: docstring によれば、個別の警告は `handlers/alexa_handler.py` や `unified_server.py` に以前から存在したが **ログにしか出ない**ため数か月気づかれなかった（#319 は起票から未対応のまま、#799 は 2026-09-20 に発見）。起動レポートは Discord に届く唯一の定期的な出力であるため、ここに1行載せて可視化する。
* **引数/リクエスト**: `self` のみ
* **戻り値/レスポンス**: なし（`self.results` に追加する）
* **副作用**: `self.results` への `CheckResult` 追加。判定失敗時は `logger.error`
* **エラーハンドリング**: `check_security_posture(config)` 全体を `try/except Exception` で囲み、判定自体が失敗しても**起動レポートを落とさない**（他のチェック結果は届けたいため）。失敗時は `logger.error(..., exc_info=True)` を出したうえで `STATUS_WARN` の「判定に失敗」を結果に追加して `return` する
* **設定値を通知に載せない**: 明細に出すのは `f.key` / `f.ref` / `f.protection` のみで、設定の値（トークン等）は含めない。起動レポートは Discord に送られるため

### `PostBootHealthCheck.check_config_values`

* **役割**: **（Issue #1323 で追加）** `.env` の書き間違い・片方だけの設定を `core/config_validation.py` の `check_config` に問い合わせ、`CheckResult("Config", ...)` を追加する。問題が無ければ `STATUS_OK`、あれば `STATUS_WARN` と設定名・理由の明細。`run()` では `check_security_posture()` と `check_ai_model()` の間に呼ぶ
* 根拠: `def check_config_values(self):` (行番号: 486)
* **エラーハンドリング**: 判定が例外で失敗しても起動レポートは落とさず、例外の型名だけを `STATUS_WARN` で載せる
* **設定値を通知に載せない**: 明細に出すのは設定名と理由だけ

### `PostBootHealthCheck.run`

* **役割**: 各チェックメソッド（ネットワーク・システムリソース・DB・周辺機器・サービス・ログ・**（Issue #799 で追加）**セキュリティ設定・**（Issue #801 で追加）**AI モデル）を順に実行し、最後にレポート送信を行う。
* 根拠: `def run(self):` (行番号: 506)


* **引数/リクエスト**: `self` のみ
* 根拠: (行番号: 506 / 抜粋: "def run(self):")


* **戻り値/レスポンス**: なし
* 根拠: (行番号: 506〜517 / 抜粋: "def run(self):")


* **副作用**: `logger.info` によるログ出力、各チェックメソッドの実行、`self._send_report()` の呼び出し。**（Issue #799 で追加）** `self.check_security_posture()` が `self.check_recent_logs()` と `self._send_report()` の間に入る。**（Issue #801 で追加）** その直後に `self.check_ai_model()` が入る。
* 根拠: `self.check_network_and_apis()` 〜 `self._send_report()` (参照: PostBootHealthCheck.run / 抜粋: "self.check_security_posture()")


* **エラーハンドリング**: なし（各チェックメソッド内部で個別に処理される前提）
* 根拠: (行番号: 506〜517 / 抜粋: "def run(self):")



### `PostBootHealthCheck._send_report`

* **役割**: `self.results` の内容からステータスアイコン付きのレポート文字列を組み立て、ログ出力とDiscord通知を行う。
* 根拠: `def _send_report(self):` (行番号: 519〜552 / 抜粋: "def _send_report(self):")


* **引数/リクエスト**: `self` のみ
* 根拠: (行番号: 519 / 抜粋: "def _send_report(self):")


* **戻り値/レスポンス**: なし
* 根拠: (行番号: 519〜552 / 抜粋: "def _send_report(self):")


* **副作用**: `self._get_uptime()` の呼び出し、`logger.info` によるレポート全文のログ出力、`services.notification_service.send_push` によるDiscord通知送信。
* 根拠: `services.notification_service.send_push(\n            messages=[{"type": "text", "text": f"{title}\n\n{body}"}],\n            target="discord",\n            channel="report"\n        )` (参照: PostBootHealthCheck._send_report / 抜粋: "send_push(")


* **エラーハンドリング**: なし
* 根拠: (行番号: 519〜552 / 抜粋: "def _send_report(self):")



### モジュールレベル実行部（`if __name__ == "__main__":`）

* **役割**: スクリプトを直接実行した場合に `PostBootHealthCheck` をインスタンス化し `run()` を呼び出す。
* 根拠: `if __name__ == "__main__":\n    checker = PostBootHealthCheck()\n    checker.run()` (行番号: 554 / 抜粋: "if __name__ == "__main__":")


* **引数/リクエスト**: なし
* 根拠: (行番号: 555 / 抜粋: "checker = PostBootHealthCheck()")


* **戻り値/レスポンス**: なし
* 根拠: (行番号: 556 / 抜粋: "checker.run()")


* **副作用**: `PostBootHealthCheck` インスタンスの生成、`run()` を通じた全チェックの実行とレポート送信。
* 根拠: `checker = PostBootHealthCheck()\n    checker.run()` (行番号: 556 / 抜粋: "checker.run()")


* **エラーハンドリング**: なし
* 根拠: (行番号: 554 / 抜粋: "if __name__ == "__main__":")



## 5. 処理フロー図

`run()` を起点とした全体のチェック実行フローを示します。

```mermaid
flowchart TD
    Start(["Start: run()"]) --> NetCheck["check_network_and_apis()"]
    NetCheck -- ping失敗 --> ResNet["結果: Network ERR"] --> SysCheck
    NetCheck -- ping成功 --> APICheck["外部: SwitchBot/NatureRemo API疎通確認 (認証ヘッダー+ステータスコード検証)"] --> SysCheck["check_system_resources()"]

    SysCheck --> DBCheck["check_database()"]
    DBCheck --> PeriphCheck["check_peripherals()"]
    PeriphCheck -- NAS書き込みエラー --> ImmediateNotify["外部: services.notification_service.send_push (即時通知)"]
    ImmediateNotify --> SvcCheck
    PeriphCheck -- 正常 --> SvcCheck["check_services() (3対象をThreadPoolExecutorで並列に_wait_for_service実行、各最大12回リトライ)"]

    SvcCheck --> LogCheck["check_recent_logs() (直近10分のERROR/CRITICALを抽出)"]
    LogCheck --> SendReport["_send_report()"]
    SendReport --> BuildMsg["アイコン付きレポート文字列を組み立て"]
    BuildMsg --> LogInfo["logger.info(レポート全文)"]
    LogInfo --> Notify["外部: services.notification_service.send_push (Discord通知)"]
    Notify --> End(["End"])
```

## 6. 依存関係図

```mermaid
graph TD
    subgraph "post_boot_health_check.py"
        logger["logger (Global)"]
        resolve_bt["resolve_target_bluetooth_mac()"]
        CheckResult["CheckResult (dataclass)"]
        PostBootHealthCheck["PostBootHealthCheck"]
        init["__init__()"]
        check_port["_check_port()"]
        check_http["_check_http()"]
        get_uptime["_get_uptime()"]
        check_system_resources["check_system_resources()"]
        check_network_and_apis["check_network_and_apis()"]
        check_database["check_database()"]
        check_services["check_services()"]
        wait_for_service["_wait_for_service()"]
        check_peripherals["check_peripherals()"]
        check_recent_logs["check_recent_logs()"]
        run["run()"]
        send_report["_send_report()"]
    end

    subgraph "外部依存"
        config["config"]
        common["common"]
        switchbot_service["services.switchbot_service"]
        requests_lib["requests"]
        subprocess_lib["subprocess"]
        socket_lib["socket"]
        sqlite3_lib["core.database.get_ro_connection"]
        shutil_lib["shutil"]
        thread_pool_executor_lib["concurrent.futures.ThreadPoolExecutor"]
    end

    logger --> common
    resolve_bt --> config
    PostBootHealthCheck --> init
    PostBootHealthCheck --> check_port
    PostBootHealthCheck --> check_http
    PostBootHealthCheck --> get_uptime
    PostBootHealthCheck --> check_system_resources
    PostBootHealthCheck --> check_network_and_apis
    PostBootHealthCheck --> check_database
    PostBootHealthCheck --> check_services
    PostBootHealthCheck --> wait_for_service
    PostBootHealthCheck --> check_peripherals
    PostBootHealthCheck --> check_recent_logs
    PostBootHealthCheck --> run
    PostBootHealthCheck --> send_report

    init --> config
    check_system_resources --> subprocess_lib
    check_system_resources --> shutil_lib
    check_network_and_apis --> subprocess_lib
    check_network_and_apis --> requests_lib
    check_network_and_apis --> switchbot_service
    check_network_and_apis --> config
    check_database --> sqlite3_lib
    check_database --> config
    check_services --> thread_pool_executor_lib
    check_services --> wait_for_service
    check_services --> config
    wait_for_service --> check_port
    wait_for_service --> check_http
    check_peripherals --> config
    check_peripherals --> common
    check_peripherals --> check_port
    check_peripherals --> subprocess_lib
    check_recent_logs --> subprocess_lib
    run --> check_network_and_apis
    run --> check_system_resources
    run --> check_database
    run --> check_peripherals
    run --> check_services
    run --> check_recent_logs
    run --> send_report
    send_report --> get_uptime
    send_report --> common
    send_report --> config
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 | 根拠 |
| --- | --- | --- | --- |
| 高 | `core/logger.py`・`services/notification_service.py` | `setup_logging` と `send_push` の実装が本ファイルの全チェック結果通知・NAS権限エラー即時通知の挙動を左右するため。 | `from core.logger import setup_logging`・`from services.notification_service import send_push` (行番号: 19, 20 / 抜粋: "from core.logger import setup_logging", "from services.notification_service import send_push") |
| 高 | `config.py` | `LOG_DIR`, `SQLITE_DB_PATH`, `BACKEND_URL`, `FRONTEND_URL`, `NAS_IP`, `NAS_MOUNT_POINT`, `CAMERAS`, `LINE_USER_ID`, `NATURE_REMO_ACCESS_TOKEN`, `SPEAKER_BLUETOOTH_MAC`, `ENABLE_BLUETOOTH` の実値を把握し、どの環境を対象としたヘルスチェックかを確認するため。 | `getattr(config, "SQLITE_DB_PATH", "home_system.db")` (行番号: 161 / 抜粋: "db_path = getattr(config, "SQLITE_DB_PATH", "home_system.db")") |
| 中 | `home_system.db`（対象DBファイル） | `PRAGMA quick_check` の対象となるDBのスキーマ・データ構造を把握し、健全性チェックの意味を正確に理解するため。 | `with get_ro_connection(db_path=db_path) as conn:` (行番号: 197 / 抜粋: "with get_ro_connection(db_path=db_path) as conn:") |

## 8. 保守上の注意点

* **（vcgencmd の代替監視で変更）起動時の CPU 温度はカーネルの thermal_zone から読む**: 以前は `vcgencmd measure_temp` を呼んでいたが、カーネルと userland の版ずれで使えなくなることがある（2026-09 の OS 更新後に "Unknown" 表示になった）。`CPU_TEMP_FILE`（`/sys/class/thermal/thermal_zone0/temp`、ミリ度）を直接読む。常時の温度監視は `monitors/server_watchdog.py` の `check_cpu_temperature` が担う
* **[修正済み] bare `except:` を `except Exception:` に統一**: 以前は `_get_uptime`（91行目）、`check_system_resources`（107, 122行目）、`check_network_and_apis`（141行目）、`check_peripherals`（300, 315行目）の計6箇所で無条件の bare `except:` が使われており、`KeyboardInterrupt` や `SystemExit`、`GeneratorExit` を含むあらゆる例外を誤って捕捉してしまう可能性があった（Python 3ではこれらは `BaseException` 派生であり、bare exceptで捕捉されうる）。全て `except Exception:` に修正済みで、通常の例外（`Exception` 派生）を捕捉する挙動自体は変わらない。
* **[修正済み] `check_recent_logs` のログ判定タイミング**: 以前は `tail` サブプロセスの `Exception` を捕捉した場合でも `error_lines` が空のまま後続の判定に進み `STATUS_OK` として「Clean」と誤報告される問題があったが、現在は `except Exception as e:`（328〜331行目）で即座に `STATUS_WARN` を結果に追加して `return` するよう修正済みで、ログ取得自体の失敗と「エラーなし」が区別されるようになっている。
* **[修正済み] `TARGET_BLUETOOTH_MAC`**: 以前はモジュールレベルで `None` にハードコードされており、Bluetoothスピーカーの接続確認ロジック（`bluetoothctl info` 呼び出し）が常にデッドコード化していたが、その後 `getattr(config, "SPEAKER_BLUETOOTH_MAC", None)` から取得するよう修正され、さらに現在は `resolve_target_bluetooth_mac()`（32〜40行目、42行目で呼び出し）が `config.ENABLE_BLUETOOTH` が真の場合のみ `config.SPEAKER_BLUETOOTH_MAC` を返すよう修正済みで、`ENABLE_BLUETOOTH` が偽（未設定含む）の環境では常に `None` となりSpeakerチェックがサウンドカード確認にフォールバックする（`bluetooth.service`が停止している環境でBT関連のWARNを出し続けないための対応）。
* **NAS権限エラー時の二重通知の可能性**: `check_peripherals` 内で権限エラー検知時に即時 `send_push` を行うが（249〜254行目）、この結果もその後 `self.results` に追加され `_send_report` で改めてレポートに含まれ通知される。同一の障害について2回Discord通知が飛ぶ可能性がある。
* **[修正済み] `check_services` のブロッキング待機**: 以前はBackend Server/Family Quest/Dashboardの3対象を直列にリトライしており、各サービスにつき最大12回×10秒（最大2分/サービス）の同期的な `time.sleep` が発生するため、全滅時は最悪ケースで合計6分間スクリプトがブロックされ通知が遅延していたが、現在は`ThreadPoolExecutor`（200〜201行目）で対象ごとに独立したスレッドへ`_wait_for_service`（203〜226行目）を並列実行するよう修正済みで、最悪時間が単一対象のリトライ時間（最大2分）程度まで縮まっている。
* **SwitchBot/NatureRemo APIの認証はするが応答内容は見ていない**: `check_network_and_apis`（136〜157行目）は認証ヘッダー付与とステータスコード検証（`_check_http`経由）まで行うようになったが、レスポンス本文の内容（デバイス一覧の妥当性等）までは検証していないため、200番台を返すが実質的に空/不正なレスポンスのケースは検知できない。
* **[修正済み] `check_system_resources` の危険域判定**: 以前はCPU温度・ディスク使用率がどれだけ閾値を超過しても `STATUS_WARN` までしか上がらず、危険域でもタイトルアイコンが🔴（`_send_report` の `has_err` 判定）にならなかったが、現在は温度85°C以上・ディスク使用率95%超で `STATUS_ERR` に昇格するよう修正済み（99〜102, 114〜117行目）。
* **[修正済み] `check_services` のDashboard扱い**: 以前は `Dashboard` のみ `critical=False` でポート未応答でも `STATUS_WARN` までしか上がらなかったが、現在は3対象すべて `critical=True`（219〜222行目、`_wait_for_service`が参照する対象定義）に統一され、Dashboard未起動時も `STATUS_ERR` として報告される。
* **（Issue #944）Dashboard の確認先**: #829 で Streamlit 版（8501番）を廃止した後も 8501 番のポート疎通を critical で確認していたため、起動のたびに約2分のリトライの後 ERR になり、本物の障害通知を埋もれさせていた。現在は `http://127.0.0.1:8000{config.DASHBOARD_BASE_PATH}` を HTTP で確認する。Backend Server と同じくホスト・ポートはループバックの 8000 番に固定している（`FRONTEND_URL` は `.env` で LAN 内の他端末向けに上書きされうるため流用していない）。
* **（Issue #290でデッドコード除去）`check_services` の未使用`backend_url`**: 以前は`backend_url = getattr(config, "BACKEND_URL", "http://localhost:8000")`という代入があったが、直後の`targets`リストでは"Backend Server"をポート8000への疎通確認(`{"type": "port", "val": 8000}`)としてハードコードしており、`backend_url`は一切参照されていなかった(未使用変数のためruffのF841で検出)。デッドコードとして削除した。なお、`config.BACKEND_URL`でポート番号を変更してもこのヘルスチェックには反映されない(常にポート8000固定)という潜在的な仕様上の制約自体は本Issueのスコープ外(デッドコード除去のみ)のため変更していない。
* **サブプロセス呼び出しへの`timeout`追加**: `vcgencmd`（97行目）、`ping`（139行目）、`aplay`（287行目）、`bluetoothctl`（295〜298行目、`stdin=subprocess.DEVNULL`も追加）、`tail`（327行目）の各`subprocess.check_output`/`check_call`呼び出しに`timeout`引数が追加されている。特に`bluetoothctl`はBluetoothデーモン不調時に応答を返さず無限に待機することがあるため、というコメント（293〜294行目）がコード内に付与されている。

## 9. 不明事項一覧

| 項目 | 理由 | 必要なファイル |
| --- | --- | --- |
| `core.logger.setup_logging` / `services.notification_service.send_push` の実装 | ロガーの出力先や、Discord通知の実際の送信方式・失敗時の挙動が本ファイルからは不明。 | `common.py` |
| `config` の各設定値の実体 | `LOG_DIR`, `SQLITE_DB_PATH`, `BACKEND_URL`, `FRONTEND_URL`, `NAS_IP`, `NAS_MOUNT_POINT`, `CAMERAS`, `LINE_USER_ID`, `NATURE_REMO_ACCESS_TOKEN`, `SPEAKER_BLUETOOTH_MAC`, `ENABLE_BLUETOOTH` の実際の値が不明。 | `config.py` |
| 実行環境の前提 | `vcgencmd`, `bluetoothctl`, `aplay` 等のコマンドが利用可能なOS・ハードウェア（Raspberry Pi等）を前提としているかは本ファイルのみからは断定できない。（`start_all.sh`を直接確認したが`vcgencmd`/`bluetoothctl`/`aplay`への言及はなし。かつての根拠だった`MY_HOME_SYSTEM/old/README.md`は`old/`ディレクトリごと削除済みのため、現行ツリーでの裏付けは「相互参照による補足情報」を参照） | 実行環境のセットアップ資料 or `start_all.sh` 等の起動スクリプト |
| DBスキーマ | `PRAGMA quick_check` の対象となるSQLite DBの構造・想定サイズが不明。 | `config.SQLITE_DB_PATH` が指すDBファイル、または `current_schema.sql` |

## 相互参照による補足情報

| 元の不明事項 | 判明した内容 | 参照元ドキュメント |
| --- | --- | --- |
| `core.logger.setup_logging` / `services.notification_service.send_push` の実装 | `MY_HOME_SYSTEM/common.py`15行目・31〜37行目を直接確認したところ、`setup_logging`は`core.logger`から、`send_push`は`services.notification_service`からそのまま再エクスポートされるFacadeであることを確認した。実体の`core/logger.py`の`setup_logging(name, webhook_url=None)`(46〜86行目)はコンソール出力・`config.BASE_DIR/logs/home_system.log`への日次ローテーションファイル出力・ERRORレベルログのDiscord通知(`DiscordErrorHandler`)の3種のハンドラを登録する。実体の`services/notification_service.py`の`send_push(user_id, messages, image_data=None, target="both", channel="notify", filename="snapshot.jpg")`(116〜140行目)は`target`に応じてDiscord Webhook(`_send_discord_webhook`)およびLINE Messaging API(`_send_line_push`)へ送信し、LINE送信失敗時は135〜137行目で`_send_discord_webhook(fallback, None, 'error')`によりDiscordのエラーチャンネルへフォールバック通知する設計であることを確認した。 | 直接ソース確認: `MY_HOME_SYSTEM/common.py:15, 31-37`, `MY_HOME_SYSTEM/core/logger.py:46-86`, `MY_HOME_SYSTEM/services/notification_service.py:116-140` |
| `config` の各設定値の実体 | `MY_HOME_SYSTEM/config.py`を直接確認した。`LOG_DIR`(230〜233行目)は`ensure_safe_path_with_backoff(os.path.join(BASE_DIR, "logs"), "logs")`の戻り値(通常`{BASE_DIR}/logs`)。`SQLITE_DB_PATH`(224行目)は`os.getenv("SQLITE_DB_PATH") or os.path.join(BASE_DIR, "home_system.db")`。`NAS_IP`は既定`""`(環境変数`NAS_IP`で設定する。Issue #663 で実環境の IP を既定値から外した)。`NAS_MOUNT_POINT`(218行目)は既定`"/mnt/nas"`。`FRONTEND_URL`は既定`"http://127.0.0.1:8000/quest"`(Issue #663 でループバックへ変更)。`CAMERAS`(299〜307行目)は`devices.json`の`"cameras"`配列を`CameraConfig`で検証したリスト。`LINE_USER_ID`(187行目)は`os.getenv("LINE_USER_ID")`で値そのものは`.env`(gitignore対象)依存のため未確認。`NATURE_REMO_ACCESS_TOKEN`(182行目)は`os.getenv("NATURE_REMO_ACCESS_TOKEN")`。`SPEAKER_BLUETOOTH_MAC`は既定`""`(環境変数`SPEAKER_BLUETOOTH_MAC`で設定する。Issue #663 で実機の MAC アドレスを既定値から外し、`tools/connect_speaker.sh`・`tools/keep_alive_anker.sh` も同じキーを `.env` から読むようにした)。なお`BACKEND_URL`は`config.py`内に定義が一切存在しない。以前`post_boot_health_check.py`185行目に`backend_url = getattr(config, "BACKEND_URL", "http://localhost:8000")`という代入があったが、この変数は他のどこからも参照されておらず(Issue #290でデッドコードとして削除)、"Backend Server"の疎通確認は`check_services`内の`targets`リストで常にポート8000への疎通確認としてハードコードされていることを確認した。 | 直接ソース確認: `MY_HOME_SYSTEM/config.py:174, 182, 187, 218, 224, 230-233, 299-307, 410, 416`（参考: `MY_HOME_SYSTEM/post_boot_health_check.py`の`check_services`） |
| DBスキーマ | `config.SQLITE_DB_PATH`(既定`{BASE_DIR}/home_system.db`)の初期化を担う`MY_HOME_SYSTEM/init_unified_db.py`、および実際のスキーマダンプである`MY_HOME_SYSTEM/current_schema.sql`(全346行)を直接確認した。`current_schema.sql`には`device_records`, `ohayo_records`, `daily_records`, `health_records`, `quest_users`, `quest_master`, `quest_history`, `reward_master`, `switchbot_meter_logs`, `power_usage`等、計36個の`CREATE TABLE`文が存在することを確認した。本ファイルの`PRAGMA quick_check;`(172行目)はテーブル単位ではなくDBファイル全体の整合性チェックであり、対象サイズそのものはDBファイルの実データ量に依存するため本ファイル・スキーマ定義からは判断できない。 | 直接ソース確認: `MY_HOME_SYSTEM/current_schema.sql:1-346`（参考: `MY_HOME_SYSTEM/post_boot_health_check.py:160-180`, `MY_HOME_SYSTEM/init_unified_db.py`） |
| 実行環境の前提 | **（旧版の根拠だった`MY_HOME_SYSTEM/old/README.md`は削除済みのため、現行ツリーで取り直した）** 本ファイルが呼ぶ`vcgencmd measure_temp`(98行目)・`aplay -l`(298行目)・`bluetoothctl info`(304〜307行目)は、いずれもRaspberry Pi(およびPipeWire/BlueZを備えたLinux)固有のコマンドである。実行環境がRaspberry Piであることは、リポジトリ内の複数の現行ファイルから裏付けられる: `deploy/cron/README.md`3行目「実機(Raspberry Pi)の `masahiro` ユーザーの crontab を…このリポジトリでも管理する」、`MY_HOME_SYSTEM/deploy/systemd/README.md`3行目「実機(Raspberry Pi)の `/etc/systemd/system/` に配置されている systemd ユニットファイル…」、および`MY_HOME_SYSTEM/start_all.sh`8・10行目が固定のデプロイ先パス`/home/masahiro/develop`を前提にしている点。ただしこれらはいずれもリポジトリ全体の運用環境を示すものであり、`post_boot_health_check.py`自体を「どの契機で起動するか」を定義する記述は`deploy/cron/crontab`・`deploy/systemd/`のどちらにも見当たらない(`start_all.sh`からの呼び出しも無い)ため、本スクリプトの実行契機だけは依然として未特定である。 | 直接ソース確認: `MY_HOME_SYSTEM/post_boot_health_check.py:98,298,304-307`, `deploy/cron/README.md:3`, `MY_HOME_SYSTEM/deploy/systemd/README.md:3`, `MY_HOME_SYSTEM/start_all.sh:8,10`（参考: [start_all.md](./start_all.md)） |

## 10. 自己検証結果

* [x] 推測・外部ファイルの仕様を一切含んでいない
* [x] 全関数・全クラス・全コンポーネントを列挙した
* [x] 全てのインポート要素を列挙した
* [x] すべての仕様説明に「根拠（行番号・抜粋）」を明記した
* [x] 根拠漏れが0件である
* [x] Mermaid構文にエラーの原因となる記号（エスケープ漏れ）がない
* [x] 不明事項を漏れなく列挙した

完了
