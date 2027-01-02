## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `scheduler_boot.py` |
| 言語 | Python |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

- [switchbot_hub_monitor.md](./switchbot_hub_monitor.md) — `TASKS`に300秒間隔で登録されたSwitchBotハブのping死活監視
- [switchbot_power_monitor.md](./switchbot_power_monitor.md) — 呼び出し先の可能性がある監視スクリプト(推定。scheduler_boot.py自身の解析では`TASKS`の全内容までは確認できていない)
- [weekly_analyze_report.md](./weekly_analyze_report.md) — 呼び出し先の可能性がある週次レポートスクリプト(推定。scheduler_boot.mdの不明事項一覧で関連ファイルとして言及されている)
- [logger.md](./logger.md) — `core.logger.setup_logging`(ロガー初期化)を提供
- [config.md](./config.md) — `config`モジュール(設定値)を提供
- [unified_server.md](./unified_server.md) — 呼び出し元。FastAPIアプリの`lifespan`起動時に本スクリプトをサブプロセスとして起動する
- [parking_occupancy_monitor.md](./parking_occupancy_monitor.md) — **（#1116 で追加）** `TASKS`に600秒間隔で登録された、駐車場カメラの録画を解析して在否の特徴量を DB に保存するスクリプト
- [routine_deadline_job.md](./routine_deadline_job.md) — **（Issue #738 / AUDIT-008 で追加）** `TASKS`に60秒間隔で登録された、ルーティン締切処理のHTTPクライアント

## 2. ファイルの概要

* 指定された間隔（秒）で、プロジェクト内のPythonスクリプトを定期的にサブプロセスとして実行し管理する無限ループのスケジューラ。
* `ThreadPoolExecutor` により各タスクを並列実行する。1タスクの長時間化が他のタスクの実行タイミングを丸ごと遅延させないための設計。
* **（#1116 で追加）** `TASKS`に`monitors/parking_occupancy_monitor.py`(interval 600秒)が加わり計10本になった。駐車場カメラの録画(10分ごとに1本)のうち未解析のものを読み、自家用車の在否の特徴量を`parking_observations`に保存する。1回に読む録画は最大12本(Pi で1本約7秒)。同スクリプトは`quest_users`を触らないので、単一プロセス前提の制約には当たらない。
* 根拠: [リスト要素] (行番号: 46 / 抜粋: "{\"script\": \"monitors/parking_occupancy_monitor.py\", \"interval\": 600, \"last_run\": 0, \"args\": []},")
* **（Issue #738 / AUDIT-008 で追加）** `TASKS`の先頭に`monitors/routine_deadline_job.py`(interval 60秒)が加わった。デイリールーティンの締切(チェックポイント時刻)超過処理を、フロントエンドの15秒ポーリング(`GET /api/routine/today`)からこのスケジューラへ移したもの。同スクリプト自体はDBを触らず`POST /api/routine/deadlines/process`を叩くだけのHTTPクライアントで、実処理は`unified_server`のプロセス内で動く(スケジューラは別プロセスのため`quest_users`を直接書けない — CLAUDE.md「並行制御は単一プロセス前提」)。
* 根拠: `main` 関数内のループおよび `TASKS` 定義 (行番号: 254, 30〜44 / 抜粋: "with ThreadPoolExecutor(...", "TASKS: List[Task] = [")



## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `collections` | 標準ライブラリ | 実行履歴の保持(`deque`)等 | `import collections` (行番号: 2 / 抜粋: "import collections") |
| `time` | 標準ライブラリ | 現在時刻の取得、待機処理（スリープ） | `import time` (行番号: 3 / 抜粋: "import time") |
| `signal` | 標準ライブラリ | SIGTERM/SIGINT を捕捉してタスクを止めてから終了する | `import signal` (行番号: 4 / 抜粋: "import signal") |
| `subprocess` | 標準ライブラリ | 外部スクリプトのサブプロセス実行 | `import subprocess` (行番号: 5 / 抜粋: "import subprocess") |
| `sys` | 標準ライブラリ | モジュール検索パスの追加、プロセス終了処理、Pythonインタープリタパス取得 | `import sys` (行番号: 6 / 抜粋: "import sys") |
| `os` | 標準ライブラリ | パスの絶対パス解決・結合・存在確認、環境変数の取得 | `import os` (行番号: 7 / 抜粋: "import os") |
| `threading` | 標準ライブラリ | 停止フラグ(`Event`)・ロックによるスレッド間の同期 | `import threading` (行番号: 8 / 抜粋: "import threading") |
| `ThreadPoolExecutor`, `Future` | 標準ライブラリ (`concurrent.futures`) | タスクの並列実行、実行中タスクの完了状態管理 | `from concurrent.futures import ThreadPoolExecutor, Future` (行番号: 9 / 抜粋: "from concurrent.futures import") |
| `List` / `Dict` / `Optional` / `Set` / `TypedDict` | 標準ライブラリ (`typing`) | 型ヒント(`in_flight: Dict[str, Future]` 等) | `from typing import List, Dict, Optional, Set, TypedDict` (行番号: 10) |
| `setup_logging` | ローカルモジュール | ロガーの初期化と取得 | `from core.logger import setup_logging` (行番号: 16 / 抜粋: "from core.logger import setup_log") |

**(Issue #657 で訂正)** 以前この表には `from datetime import datetime`・`typing.Any`・`import config` が「未使用import」として載っていたが、現行の `scheduler_boot.py` にこれらの import は存在しない(§8 の注意喚起も削除済み)。代わりに実在する `collections`・`signal`・`threading` が欠けていた。

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `setup_logging` | 実装内容が外部ファイル(`core.logger`)にあるため、ログの出力先やフォーマット仕様が不明 | `from core.logger import setup_logging` (行番号: 16 / 抜粋: "from core.logger import setup_log") |
| `TASKS` に定義されている各スクリプト | サブプロセスとして呼び出される対象ファイル（`monitors/*.py`など）の実装が提供されていないため | `TASKS: List[Task] = [...]` (行番号: 40 / 抜粋: "{"script": "monitors/switchbot") |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `Task`

* **役割**: 実行するスクリプトのパス、実行間隔、最終実行時刻、引数を保持するためのデータ構造を定義する。
* 根拠: `class Task(TypedDict):` (行番号: 21-26 / 抜粋: "実行タスクのデータ構造定義。")


* **引数/リクエスト**: 該当なし（型定義のため）
* 根拠: `class Task(TypedDict):` (行番号: 21 / 抜粋: "class Task(TypedDict):")


* **戻り値/レスポンス**: 該当なし
* 根拠: `class Task(TypedDict):` (行番号: 21 / 抜粋: "class Task(TypedDict):")


* **副作用**: なし
* 根拠: 内部での状態変更なし (行番号: 21 / 抜粋: "class Task(TypedDict):")


* **エラーハンドリング**: なし
* 根拠: エラー補足の記述なし (行番号: 21 / 抜粋: "class Task(TypedDict):")



### `run_script`

* **役割**: 指定されたスクリプトをサブプロセスとして実行し、実行結果をログに出力する。
* 根拠: `def run_script(script_path: str, args: List[str]) -> bool:` (行番号: 119 / 抜粋: "def run_script(script_path: str, args: List[str]) -> bool:")、docstring (行番号: 121 / 抜粋: "指定されたスクリプトをサブプロセスとして実行する。")
* **（Issue #360 / #361 で修正）** `subprocess.run` ではなく `subprocess.Popen` で起動して `_running_children[script_path]` に登録し、`proc.wait(timeout=3600)` で完了を待つ。これにより SIGTERM 受信時に `terminate_running_children()` から実行中の子プロセスを止められる。失敗時にログへ流す stderr は末尾 20 行に絞る（Discord 通知の 2000 字制限対策）。タイムアウト時は `proc.kill()` を試みる。`finally` で `_running_children` から自分のエントリを外す。
* 根拠: `proc = subprocess.Popen(` (行番号: 145〜151)、`_running_children[script_path] = proc` (行番号: 152〜153)、`proc.wait(timeout=3600)` (行番号: 159)、`tail = "\n".join(stderr_tail)` (行番号: 178)、`_running_children.pop(script_path, None)` (行番号: 194〜197)
* **（Issue #575で修正）** returncode が非0の場合の分岐を、単純な「失敗」扱いから二分岐に変更した。以前は returncode が 0 以外であれば理由を問わず一律で ERROR ログ（`core/logger.py` の `DiscordErrorHandler` 経由で Discord に通知される）を出していたため、`terminate_running_children()`（Issue #360）がシャットダウン・デプロイ時に `proc.terminate()` で実行中の監視スクリプトを止める（SIGTERM由来の負のreturncode、典型的には-15になる）たびに、「タスク失敗」という偽のDiscordアラートが飛んでいた。現在は returncode が非0のとき、まず `_children_lock` 配下で `script_path` が モジュールレベル集合 `_intentionally_terminated`（後述）に含まれるかを確認し、含まれていればその場で `discard` して消費したうえで INFO ログのみを出力し `False` を返す（Discord通知なし）。含まれていない場合（スクリプトが自発的に非0で終了した、真の失敗）は、従来どおり ERROR ログとstderr末尾の出力を行い `False` を返す。
* 根拠: `else:` (行番号: 165)、`with _children_lock:`・`was_intentionally_terminated = script_path in _intentionally_terminated`・`_intentionally_terminated.discard(script_path)` (行番号: 169〜171)、`if was_intentionally_terminated:`・`logger.info(f"🛑 Task terminated intentionally [{script_path}] (Exit code: {proc.returncode})")`・`return False` (行番号: 172〜174)、`logger.error(f"⚠️ Task failed [{script_path}] (Exit code: {proc.returncode})")` (行番号: 175)
* **（#411 S-L5で修正・PYTHONPATH）** 以前は `env["PYTHONPATH"] = PROJECT_ROOT` で既存の `PYTHONPATH`(`start_all.sh` 等が設定した値)を無条件に上書きしていた。呼出元の設定を残しつつ `PROJECT_ROOT` を優先させるため、既存値がある場合は `os.pathsep` 区切りで先頭に追記するよう変更した。
* 根拠: `existing_pythonpath = env.get("PYTHONPATH")` (行番号: 121)、`env["PYTHONPATH"] = (...)` (行番号: 122〜124)
* **（#411 S-L5で修正・stderr保持）** 以前は `proc.communicate(timeout=3600)` でstdout/stderrをタスク完了まで全量メモリに保持していた（最大1時間分の出力を保持しうる）。ログ用途は末尾20行のみで十分なため、stdoutは`subprocess.DEVNULL`に捨て、stderrは別スレッド(`_drain_stderr`)で1行ずつ読みながら固定長`collections.deque(maxlen=20)`にのみ保持するよう変更し、メモリ使用量が出力量に依存しないようにした。
* 根拠: `stderr_tail: "collections.deque[str]" = collections.deque(maxlen=20)` (行番号: 127)、`def _drain_stderr(pipe) -> None:` (行番号: 151〜160)、`stdout=subprocess.DEVNULL` (行番号: 148)


* **引数/リクエスト**: `script_path` (`str`): 実行するスクリプトの相対パス, `args` (`List[str]`): スクリプトに渡す引数
* 根拠: 関数定義 (行番号: 119 / 抜粋: "def run_script(script_path: str, args: List[str]) -> bool:")


* **戻り値/レスポンス**: `bool`: 実行成功（returncode 0）ならTrue、それ以外（意図的terminate・真の失敗・タイムアウト・例外のいずれも）はFalse
* 根拠: docstring (行番号: 128 / 抜粋: "bool: 実行成功(returncode 0)ならTrue")、`return True` (行番号: 164)、`return False` (行番号: 174, 180, 190, 193)


* **副作用**: 外部プロセスの起動（`_running_children`への登録・完了後の削除含む）。標準出力の破棄・標準エラー出力の末尾保持とログ出力。**（Issue #575で追加）** モジュールレベル集合 `_intentionally_terminated` からの該当エントリの読み取り・消費（`discard`）。
* 根拠: `proc = subprocess.Popen(` (行番号: 145〜151)、`_running_children[script_path] = proc` (行番号: 152〜153)、`_running_children.pop(script_path, None)` (行番号: 195〜197)、`was_intentionally_terminated = script_path in _intentionally_terminated`・`_intentionally_terminated.discard(script_path)` (行番号: 170〜171)


* **エラーハンドリング**: `subprocess.TimeoutExpired`（タイムアウト時、3600秒超過）はERRORログを出力し `proc.kill()` を試みて `False` を返す。一般的な `Exception` は `logger.exception` でログ出力し `False` を返す。サブプロセスの返り値が0以外の場合は、**（Issue #575で修正）** `_intentionally_terminated` に登録済みか（＝`terminate_running_children()` による意図的な停止か）で分岐し、登録済みならINFOログのみ（Discord通知なし）、未登録なら従来どおりERRORログ（→Discord通知）とstderr末尾の出力を行う。
* 根拠: `except subprocess.TimeoutExpired:` (行番号: 182〜190)、`except Exception as e:` (行番号: 191〜193)、`else:` 以下の分岐 (行番号: 165〜180)




### `terminate_running_children` / `_handle_shutdown_signal` / `install_signal_handlers`（Issue #360 で追加）

* **役割**: `_running_children`（実行中の子プロセスの `script_path → Popen`、`_children_lock` で保護）を走査し、生存中のものを `terminate()` → timeout 後 `kill()` して停止数を返す。`_handle_shutdown_signal` は SIGTERM/SIGINT で `_shutdown_event` を立てて `terminate_running_children()` を呼ぶ。`install_signal_handlers` は両シグナルにこのハンドラを登録する（メインスレッド以外からの呼び出し等で `ValueError`/`OSError` になる場合は無視）。以前は scheduler が SIGTERM で即死し、実行中の `nas_monitor.py` 等（最大3600s）が孤児として走り続けて再起動後の新世代と DB 書き込み・保持期間削除が競合していた。
* 根拠: `_running_children: Dict[str, subprocess.Popen] = {}` (行番号: 48〜50)、`def terminate_running_children(timeout: float = 5.0) -> int:` (行番号: 80〜101)、`def _handle_shutdown_signal(signum, _frame) -> None:` (行番号: 104〜107)、`def install_signal_handlers() -> None:` (行番号: 110〜116)
* **モジュールレベル集合 `_intentionally_terminated: Set[str]`（Issue #575で追加）**: `terminate_running_children()` が「今まさに意図的に停止させようとしているスクリプト」を記録するための集合。`_children_lock` で他の `_running_children` 操作と同じロックを共有して保護する。書き込み（`add`）は `terminate_running_children` が `proc.terminate()` を呼ぶ**直前**に行う。読み取り・消費（`in` チェック後に `discard`）は `run_script` が非0のreturncodeを受け取った直後に行い、含まれていれば「意図的な停止」としてINFOログのみを出す（後述）。`add` を「シグナル送信の前」に行っているのは、`run_script` 側の別スレッドで動く `proc.wait()` がこの `terminate()` を受けて即座に返り値付きで復帰し `run_script` が判定に入るタイミングとの間で、記録がまだ間に合っていないという競合を避けるため。
* 根拠: `_intentionally_terminated: Set[str] = set()` およびコメント (行番号: 73 / 抜粋: "#575: terminate_running_children が意図的に停止したスクリプトを記録する。")、`with _children_lock:`・`_intentionally_terminated.add(script)` (行番号: 69〜70、`proc.terminate()` 呼び出し (行番号: 71) の直前)、`from typing import ... Set, ...` (行番号: 10 / 抜粋: "from typing import List, Dict, Optional, Set, TypedDict")
* **引数/リクエスト**: `timeout: float` / `(signum, _frame)` / なし
* 根拠: (行番号: 59, 83, 89)
* **戻り値/レスポンス**: `int`（停止数）/ なし / なし
* 根拠: `return stopped` (行番号: 80)
* **副作用**: 子プロセスの terminate/kill、**（Issue #575で追加）** モジュールレベル集合 `_intentionally_terminated` への対象スクリプトの追加、`_shutdown_event` の set、シグナルハンドラ登録、ログ出力
* 根拠: (行番号: 69〜77, 85〜86, 90〜95)
* **エラーハンドリング**: 子プロセス停止失敗は WARNING ログのみ、`signal.signal` の失敗は無視
* 根拠: `except Exception as e:`・`logger.warning(...)` (行番号: 78〜79)、`except (ValueError, OSError):`・`pass` (行番号: 93〜95)

### `_is_task_due`（Issue #749 / AUDIT-020 で追加）

* **役割**: タスクを今このタイミングで実行すべきかを判定する純関数。`last_run` が `0`（未実行の番兵）なら常に `True`、それ以外は `now - last_run >= interval` を返す。無限ループの `main()` を回さずに判定だけを単体テストできるよう、ループ本体から切り出してある。
* 根拠: `def _is_task_due(task: Task, now: float) -> bool:` (行番号: 220〜236 / 抜粋: "def _is_task_due(task: Task, now: float) -> bool:")
* **引数/リクエスト**: `task: Task`（`interval` と `last_run` を読む）, `now: float`（`time.monotonic()` 基準の現在値）
* 根拠: 関数定義 (行番号: 199)
* **戻り値/レスポンス**: `bool`
* 根拠: 関数定義 (行番号: 199)
* **副作用**: なし（`task` を変更しない。`last_run` の更新は呼び出し側が行う）
* 根拠: 関数本体 (参照: _is_task_due / 抜粋: "return now - last_run >= task[\"interval\"]")
* **エラーハンドリング**: なし
* 根拠: 関数本体 (行番号: 199〜215)

> **`last_run == 0` を特別扱いする理由**: 壁時計（`time.time()`）基準では `0` は「1970年」を意味し、初回は必ず即実行されていた。`time.monotonic()` 基準では `0` は「プロセス起動時刻より前の値」にすぎず、起動直後（uptime < interval）には初回実行が interval 秒遅れてしまう。`monotonic()` が `0` を返すことは実質ありえないため、`0` を「未実行」の番兵として扱い従来の挙動を保つ。

### `main`

* **役割**: `ThreadPoolExecutor`（ワーカー数 = `TASKS`件数、最低1）を使って `TASKS` リストを巡回し、`_is_task_due()` が `True`（= 最終実行からの経過が `interval` 以上、または未実行）で、かつ当該スクリプトが実行中でないタスクに対して `run_script` を非同期（別スレッド）で投入する無限ループを実行する。**（Issue #749 / AUDIT-020 で変更）** 時刻の基準は `time.time()`（壁時計）ではなく `time.monotonic()`。Raspberry Pi は RTC を持たず、起動直後のシステム時刻は「最後にシャットダウンした時刻」か1970年で、NTP 同期の瞬間に大きくジャンプする。**後方へのジャンプでは `now - last_run` が負になり、`interval`（300〜3600秒）を超えるまで6つの監視タスク（電力・環境ロギング・`server_watchdog`・TVロック・メモリ・NAS）がすべて沈黙していた。**しかも `health_watch` は「タスクが実行されていない」ことを見ないため、その沈黙自体が検知されない。`unified_server.restart_dead_children` や `core.logger.flush_pending_discord_notifications` と同じく単調時計を使う。実行中のタスクは `in_flight` 辞書（スクリプトパス→`Future`）で管理し、完了していないタスクは同一周期内で再投入しない（多重起動防止）。
* 根拠: `def main() -> None:` (行番号: 239 / 抜粋: "メインループ。")
* **（Issue #360 で修正）** 冒頭で `install_signal_handlers()` を呼び、メインループは `while True` ではなく `while not _shutdown_event.is_set()`、スリープは `_shutdown_event.wait(10)`（シャットダウン要求で即抜ける）。ループを抜けた後に `terminate_running_children()` を呼ぶ。
* 根拠: `install_signal_handlers()` (行番号: 167)、`while not _shutdown_event.is_set():` (行番号: 172)、`_shutdown_event.wait(10)` (行番号: 189)、`terminate_running_children()` (行番号: 191)


* **引数/リクエスト**: なし
* 根拠: 関数定義 (行番号: 239 / 抜粋: "def main() -> None:")


* **戻り値/レスポンス**: `None`
* 根拠: 関数定義 (行番号: 239 / 抜粋: "def main() -> None:")


* **副作用**: `ThreadPoolExecutor.submit` による `run_script` の並列実行。`TASKS` 内各タスクの `last_run` の更新。`in_flight` 辞書への `Future` の登録。1回のループ終了ごとの10秒間のスリープ。
* 根拠: [ループ本体] (行番号: 240〜262 / 抜粋: "now: float = time.monotonic()", "if _is_task_due(task, now):", 'task["last_run"] = now')


* **エラーハンドリング**: 関数内での明示的な例外キャッチはなし（各タスクの例外は `run_script` 内、または `Future` 内部で捕捉・保持される）。
* 根拠: 関数内部の処理 (行番号: 199〜235)



### `__main__` 実行ブロック

* **役割**: `main` 関数を呼び出してスケジューラを起動し、停止命令や予期せぬエラー時にプロセスを終了させる。
* 根拠: `if __name__ == "__main__":` (行番号: 286 / 抜粋: "if **name** == "**main**":")


* **引数/リクエスト**: なし
* 根拠: ブロック定義 (行番号: 286 / 抜粋: "if **name** == "**main**":")


* **戻り値/レスポンス**: なし
* 根拠: ブロック定義 (行番号: 286 / 抜粋: "if **name** == "**main**":")


* **副作用**: `sys.exit(1)` によるプロセスの終了。
* 根拠: `sys.exit(1)` (行番号: 293 / 抜粋: "sys.exit(1)")


* **エラーハンドリング**: `KeyboardInterrupt` をキャッチして停止ログを出力し正常終了する。それ以外の `Exception` をキャッチしてクリティカルログを出力し、`sys.exit(1)` で異常終了させる。
* 根拠: try-except ブロック (行番号: 131, 133 / 抜粋: "except KeyboardInterrupt:")



## 5. 処理フロー図

```mermaid
flowchart TD
    Start([Start]) --> MainBlock{"__name__ == '__main__'"}
    MainBlock -- True --> TryBlock(tryブロック開始)
    TryBlock --> InitMain("main()呼び出し")
    InitMain --> LoopStart{"while True (無限ループ)"}
    
    LoopStart --> IterateTasks{"TASKSをループ"}
    
    IterateTasks -- "タスクあり" --> CheckRunning{"in_flight[script]が<br>実行中(未完了)か?"}
    CheckRunning -- True --> IterateTasks
    CheckRunning -- False --> CheckTime{"_is_task_due(task, now)<br/>now は time.monotonic() 基準<br/>(Issue #749)"}
    CheckTime -- True --> UpdateLastRun("last_runをnowに更新")
    UpdateLastRun --> SubmitTask["外部：executor.submit(run_script)<br>(別スレッドで非同期実行)"]
    SubmitTask --> RegisterFuture("in_flight[script]にFutureを登録")
    RegisterFuture --> IterateTasks
    CheckTime -- False --> IterateTasks
    
    IterateTasks -- "タスク確認完了" --> Sleep["外部：time.sleep(10)"]
    Sleep --> LoopStart

    subgraph "run_script (別スレッドで実行)"
        RSStart(("run_script開始")) --> CheckExist{"os.path.exists()"}
        CheckExist -- True --> Subprocess["外部：subprocess.Popen()で起動→<br>proc.wait(timeout=3600)で待機"]
        CheckExist -- False --> LogError("エラーログ出力")
        Subprocess --> CheckReturnCode{"proc.returncode == 0?"}
        CheckReturnCode -- True --> LogSuccess("DEBUGログ出力→True")
        CheckReturnCode -- False --> CheckIntentional{"（#575）script_pathが<br>_intentionally_terminatedに<br>登録済みか?"}
        CheckIntentional -- "True(意図的停止)" --> LogInfoTerminated["INFOログ出力<br>(Discord通知なし)→False"]
        CheckIntentional -- "False(真の失敗)" --> LogTaskError["ERRORログ出力<br>(→Discord通知)→False"]
    end

    SubmitTask -.->|"executor.submitで別スレッド起動"| RSStart
    
    MainBlock -- False --> End([End])
    
    TryBlock -. "KeyboardInterrupt" .-> CatchKB("停止ログ出力")
    CatchKB --> End
    
    TryBlock -. "Exception" .-> CatchExc("CRITICALログ出力")
    CatchExc --> SysExit["外部：sys.exit(1)"]
    SysExit --> End

```

## 6. 依存関係図

```mermaid
graph TD
    Scheduler["scheduler_boot.py"]
    SysLib["標準ライブラリ: sys, os, time, subprocess"]
    ConcurrentLib["標準ライブラリ: concurrent.futures (ThreadPoolExecutor, Future)"]
    TypingLib["標準ライブラリ: typing"]
    ThreadLib["標準ライブラリ: threading, signal, collections"]
    Logger["外部: core.logger (ブラックボックス)"]
    Scripts["外部: TASKSで定義されたスクリプト群 (ブラックボックス)"]

    Scheduler --> SysLib
    Scheduler --> ConcurrentLib
    Scheduler --> TypingLib
    Scheduler --> ThreadLib
    Scheduler --> Logger
    Scheduler --> Scripts

```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 | 根拠 |
| --- | --- | --- | --- |
| 高 | `core/logger.py` | ログの出力先、フォーマット仕様、ログレベルの設定内容を把握するため。 | `from core.logger import setup_logging` |
| 高 | `monitors/switchbot_power_monitor.py` など | TASKSに登録されている定期実行処理の実態と、システムへの影響を解析するため。 | `TASKS: List[Task] = [...]` |
| 中 | `config.py` | 本ファイル内では使用されていないがインポートされており、副作用（グローバル変数の初期化など）があるか確認するため。 | `import config` |

## 8. 保守上の注意点

* **（Issue #953）タイムアウト時の後始末の握りつぶし**: タイムアウトした子プロセスの`kill()`/`wait()`の失敗は`except Exception: pass`で握りつぶす。直前に ERROR を記録済みのため意図的であることを行末コメントで明記した(コメントのみの変更で挙動は不変)。根拠: (行番号: 210 / 抜粋: "pass  # #953: 意図的。タイムアウト時の後始末で、直前に ERROR を記録済み")
* **並列実行への変更**: 従来は `main()` のループ内で `run_script` を直接（同期的に）呼び出しており、1タスクの実行時間が長引くと後続タスクの実行開始が遅延する問題があった。現在は `ThreadPoolExecutor`（ワーカー数=`len(TASKS)`）で各タスクを別スレッドに投入する設計に変更されており、この問題は解消されている。
* 根拠: `with ThreadPoolExecutor(...)` および `executor.submit(run_script, ...)` (行番号: 108, 123)


* **多重起動防止の仕組み**: `in_flight` 辞書（スクリプトパス→`Future`）で実行中タスクを管理し、`Future.done()` が `False`（未完了）の間はそのタスクの次回投入をスキップする。ループ周期(10秒)ごとに判定するため、タスクの完了検知には最大10秒弱の遅延がありうる。
* 根拠: `if running_future is not None and not running_future.done(): continue` (行番号: 116-118)


* **タイムアウト設定と実装の整合**: `subprocess.run` の `timeout=3600`（60分）は、直上のコメント「タイムラプスなど長時間タスクを許容するため60分に延長」および例外時のログメッセージ「exceeded 3600 seconds.」と整合しており、矛盾は確認されなかった。
* 根拠: `timeout=3600` のコメントおよび `TimeoutExpired` 時のログ (行番号: 75, 88)


* **パス解決の依存**: 外部スクリプトの実行パスは `__file__` を基準とした `PROJECT_ROOT` に依存しているため、このファイル自身のディレクトリ階層を変更するとすべてのタスク実行が失敗する。
* **[修正済み・Issue #575] シャットダウン時の意図的terminateが「タスク失敗」の偽Discordアラートを出していた**: Issue #360で`terminate_running_children()`によるシャットダウン時の子プロセス`terminate()`が追加されたが、当時は`run_script`側の対応が漏れており、`terminate()`を受けた子プロセスが負のreturncode（SIGTERM由来で典型的には-15）で終了すると、`run_script`はこれを区別なく「タスク失敗」と判定してERRORログ（`core/logger.py`の`DiscordErrorHandler`経由でDiscordへ通知）を出していた。監視スクリプトの実行間隔は最大3600秒（`nas_monitor.py`）あるため、通常の再起動・デプロイのたびに実行中タスクがあれば毎回この偽アラートが発生しうる状態だった。現在は`terminate_running_children`が`proc.terminate()`を呼ぶ直前にモジュールレベル集合`_intentionally_terminated`へ対象スクリプトを記録し、`run_script`は非0のreturncodeを受け取った際にまずこの集合を確認（該当すれば`discard`して消費）することで、「意図的な停止」はINFOログのみ（Discord通知なし）、「真の失敗」のみ従来どおりERRORログ（→Discord通知）に振り分けるようになった。
* 根拠: `_intentionally_terminated: Set[str] = set()` (行番号: 52〜56)、`with _children_lock: _intentionally_terminated.add(script)` (行番号: 69〜70)、`was_intentionally_terminated = script_path in _intentionally_terminated` 以下の分岐 (行番号: 169〜175)

## 9. 不明事項一覧

| 項目 | 理由 | 必要なファイル |
| --- | --- | --- |
| `config` モジュールの役割 | 明示的な呼び出しがないがインポートされており、副作用の有無が判断できないため | `config.py` (または同名のパッケージ) |
| ログの出力仕様 | 初期化関数 `setup_logging` の詳細な設定（コンソール出力、ファイル出力先など）が不明なため | `core/logger.py` |
| 各監視スクリプトの詳細仕様 | **（電気と気温の分析で更新: `monitors/weather_monitor.py`(21600秒=6時間間隔、`args: []`)が末尾に加わり計9本になった。日次の気温をOpen-Meteoから取得して`weather_history`へ保存する。詳細は[weather_monitor.md](./weather_monitor.md)）** `TASKS` で呼び出される各Pythonスクリプトが行う具体的な処理内容（API通信やDB操作の有無など）が不明なため | `monitors/*.py`, `weekly_analyze_report.py` |

## 相互参照による補足情報

| 元の不明事項 | 判明した内容 | 参照元ドキュメント |
| --- | --- | --- |
| `config` モジュールの役割 | `scheduler_boot.py`14行目で`import config`されているのみで、モジュール内での`config.`という属性アクセスは存在しない(検索で1件もヒットしない)ことを確認した。ただし`config.py`自体を直接確認したところ、モジュールロード時(import時)に副作用を伴う設計であることが判明した：`load_dotenv()`の呼び出し(139行目)、NAS等ディレクトリの検証・作成を行う`verify_and_initialize_storage`関数の実行、`devices.json`/`family_events.json`の読み込み・パース(283行目, 302行目)、ログ・アセット等の必須ディレクトリの自動作成ループ(516行目、`os.makedirs(d, exist_ok=True)`)が該当する。したがって`scheduler_boot.py`にとっての`import config`は、直接の属性参照はなくとも、これらモジュールロード時の環境初期化処理（ディレクトリ検証・作成、設定ファイル読み込み）を一括して発生させるための副作用目的のインポートであると判断できる。 | 直接ソース確認: `MY_HOME_SYSTEM/scheduler_boot.py:14`, `MY_HOME_SYSTEM/config.py:139, 283, 302, 516`（config.py自体の全体像は`config.md`参照） |
| ログの出力仕様 | `core/logger.py`46〜86行目の`setup_logging`を直接確認した。コンソール出力(`StreamHandler`)、ファイル出力(`WatchedFileHandler`。ローテーションは `deploy/logrotate/home_system` の logrotate に一元化。**（2026-09-06 品質監査で修正）** 以前は`TimedRotatingFileHandler`・`backupCount=7`と記述していたが現行 `core/logger.py` 行番号 196 は `WatchedFileHandler`)、ERRORレベル以上をDiscord Webhookへ送信する`DiscordErrorHandler`の3種のハンドラを登録する。ログ保存先は`os.path.join(config.BASE_DIR, "logs")`(63行目)で、`config.BASE_DIR`は`config.py`212行目で`os.path.dirname(os.path.abspath(__file__))`（`MY_HOME_SYSTEM/`ディレクトリ）と定義されているため、実際のログファイルパスは`MY_HOME_SYSTEM/logs/home_system.log`になる。Discord送信先は`webhook_url`引数指定時はそれを優先し、未指定時は`config.DISCORD_WEBHOOK_ERROR`(config.py194行目、環境変数`DISCORD_WEBHOOK_ERROR`から取得)を使用する(78行目)。`scheduler_boot.py`18行目の`setup_logging("scheduler")`は`webhook_url`引数を渡していないため、`config.DISCORD_WEBHOOK_ERROR`が使われる。 | 直接ソース確認: `MY_HOME_SYSTEM/core/logger.py:46-86`, `MY_HOME_SYSTEM/config.py:194, 212`, `MY_HOME_SYSTEM/scheduler_boot.py:18` |
| 各監視スクリプトの詳細仕様 | **（SwitchBotハブ死活監視の追加で更新: `monitors/switchbot_hub_monitor.py`(300秒間隔、`args: []`)が`nature_remo_monitor.py`の次に加わり計8本になった。詳細は[switchbot_hub_monitor.md](./switchbot_hub_monitor.md)）** **（Issue #738 / AUDIT-008 で更新: `monitors/routine_deadline_job.py`(60秒間隔、`args: []`)が先頭に加わり計7本になった。同スクリプトは`requests`でサーバーのAPIを叩くだけで、DB・サービス層をimportしない）** `scheduler_boot.py`の`TASKS`リストを直接確認した。従来から定期実行登録されているのは`monitors/switchbot_power_monitor.py`(300秒間隔), `monitors/nature_remo_monitor.py`(300秒), `monitors/server_watchdog.py`(600秒), `monitors/tv_lock_monitor.py`(60秒。2026-10-12に300秒から短縮し休日の13:59解除を実時刻どおりに効かせた。以前は300秒で、コメントが実値(300秒=5分)と乖離した「30分」という頻度区分表記だったが、#411 品質でコメントを実値に合わせて訂正済み), `monitors/memory_monitor.py`(600秒), `monitors/nas_monitor.py`(3600秒)の6本で、いずれも`args: []`（追加引数なし）である。以前はコメントアウトされた`monitors/timelapse_runner.py`の行も存在したが、実行経路が存在しない到達不能コードだったため`timelapse_runner.py`/`timelapse_generator.py`ともに削除され(Issue #485)、このコメント行自体も削除されている。旧不明事項に挙げられていた`weekly_analyze_report.py`は`TASKS`リストおよび`scheduler_boot.py`全文検索のいずれにも登場せず、本ファイルの定期実行対象には含まれていないことを確認した（別の起動経路を持つと推測されるが、その経路自体は本ファイルの解析範囲外）。各スクリプトの冒頭import文からは、`switchbot_power_monitor.py`が`services.switchbot_service`/`services.sensor_service`を、`server_watchdog.py`と`tv_lock_monitor.py`が`services.notification_service`/`services.switchbot_service`をそれぞれ利用する構成であることが確認できるが、各スクリプト内部の詳細な処理ロジックはそれぞれの専用仕様書の解析範囲である。 | 直接ソース確認: `MY_HOME_SYSTEM/scheduler_boot.py:29-43`, `MY_HOME_SYSTEM/monitors/switchbot_power_monitor.py:1-15`, `MY_HOME_SYSTEM/monitors/server_watchdog.py:1-14`, `MY_HOME_SYSTEM/monitors/tv_lock_monitor.py:1-14` |

## 10. 自己検証結果

* [x] 推測・外部ファイルの仕様を一切含んでいない
* [x] 全関数・全クラス・全コンポーネントを列挙した
* [x] 全てのインポート要素を列挙した
* [x] すべての仕様説明に「根拠（行番号・抜粋）」を明記した
* [x] 根拠漏れが0件である
* [x] Mermaid構文にエラーの原因となる記号（エスケープ漏れ）がない
* [x] 不明事項を漏れなく列挙した
完了
## 追補: アプリ化と通知(Web Push)

* `TASKS`に`monitors/dashboard_push_monitor.py`(300秒)を追加した。上の本数の記述はこの追加の前のもの。

## 追記(わが家の研究所)

* `TASKS` の `monitors/weather_monitor.py` の次に `monitors/lab_weekly_report_job.py`(3600秒=1時間間隔、`args: []`)を加えた。先週の研究速報の下書きが無ければ作る(月曜0時を過ぎた最初の実行で1回だけ作られる)。詳細は[lab_weekly_report_job.md](./lab_weekly_report_job.md)。
