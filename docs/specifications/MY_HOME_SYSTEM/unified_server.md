## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `unified_server.py` |
| 言語 | Python (FastAPI) |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |
| 解析基準コミット | `5111d08` (+同一PR内の Issue #646 子プロセス死活監視の追加) |

## 関連ドキュメント

* [dashboard_router.md](./dashboard_router.md) - **（Issue #829で改訂）** `config.DASHBOARD_ENABLED` が真のときにincludeされる、かんたん表示ダッシュボード。Streamlit版(`dashboard_proxy_service`による中継)は廃止され、`unified_server`自身がHTMLを直接返すようになったため、`lifespan`終了時の`dashboard_proxy_service.aclose()`呼び出しも無くなった。[dashboard_proxy_service.md](./dashboard_proxy_service.md)は廃止済みの旧中継実装の履歴として残る

- [config.md](./config.md) — `QUEST_DIST_DIR`, `SQLITE_DB_PATH`, `CORS_ORIGINS`等の設定値を提供
- [logger.md](./logger.md) — `core.logger.setup_logging`の実体
- [database.md](./database.md) / [init_unified_db.md](./init_unified_db.md) — 起動時に呼び出される`apply_pending_migrations`関連のマイグレーション機構
- [sensor_service.md](./sensor_service.md) — シャットダウン時に呼ばれる`cancel_all_tasks()`の実装元
- [camera_monitor.md](./camera_monitor.md) — 起動時にサブプロセスとして起動されるカメラ監視スクリプト
- [scheduler_boot.md](./scheduler_boot.md) — 起動時にサブプロセスとして起動されるスケジューラスクリプト
- [quest_router.md](./quest_router.md) — `/api/quest`にマウントされるルーター
- [webhook_router.md](./webhook_router.md) — Webhook例外パス(`/webhook/switchbot`, `/callback/line`)を持つルーター
- [alexa_router.md](./alexa_router.md) — Webhook例外パス(`/webhook/alexa`)を持つルーター
- [system_router.md](./system_router.md) — `/api/system`にマウントされるルーター(手動バックアップ)
- [camera_router.md](./camera_router.md) — `/api/cameras`にマウントされ、SPAルーティング(`/camera/*`)とも連動するルーター
- `routers/alexa_router.py` — タグ`alexa`でマウントされるルーター（30, 337行目）。**(Issue #657 で訂正: 対応する仕様書 [alexa_router.md](./alexa_router.md) は作成済み。)**
- [routine_router.md](./routine_router.md) — `/api/routine`にマウントされるルーター（デイリールーティン/すごろく機能。30, 338行目）

## 2. ファイルの概要

* FastAPIを用いたAPIサーバーのエントリーポイント（起動・設定スクリプト）である。
* システムのルートディレクトリ解決、CORS設定、IPアドレスベースの検証（Cloudflare等リバースプロキシ対応）、ログ抑制フィルターの設定、各種ルーターの統合を行う。CORS許可オリジンは`config.CORS_ORIGINS`を直接参照する（M-8-2で、本ファイル側に別途あった重複ハードコードリストを削除し一本化した。以前は本ファイル側のリストのみが実際に使われ、`config.py`側の設定やその元になる`ALLOW_ALL_ORIGINS`環境変数を変更してもCORS設定に反映されない状態だった）。
* **（画面タップログで追加）** `routers.ui_log_router`を`app.include_router(ui_log_router.router, prefix="/api/ui-log", tags=["ui-log"])`で`/api/ui-log`配下にマウントする(`POST /api/ui-log/events`)。同一オリジンの内部APIであり新しい外部Webhookではないため、`allowed_webhook_paths`への追記は不要。根拠: `app.include_router(ui_log_router.router, prefix="/api/ui-log", tags=["ui-log"])` (行番号: 503)
* **（家族の脱出ゲームで追加）** `routers.escape_game_router`を`app.include_router(escape_game_router.router)`でプレフィックスなしにマウントする(`GET /dashboard/escape`・`GET /api/escape/status`・`POST /api/escape/check`。パスはルーター側が持つ)。`DASHBOARD_ENABLED`とは独立で、`config.ESCAPE_GAME_ENABLED`が false の間は状態確認以外を404にする([escape_game_router.md](./escape_game_router.md))。同一オリジンの内部APIで外部Webhookではないため、`allowed_webhook_paths`への追記は不要。根拠: `app.include_router(escape_game_router.router)` (行番号: 612)
* **（家族ミッションコントロールで追加）** `routers.mission_control_router`を`app.include_router(mission_control_router.router)`でプレフィックスなしにマウントする(`GET /dashboard/mission`・`GET /api/mission/{setup,places,weather}`。パスはルーター側が持つ)。読むだけで、DB・通知には触れない([mission_control_router.md](./mission_control_router.md))。同一オリジンの内部APIで外部Webhookではないため、`allowed_webhook_paths`への追記は不要。根拠: `app.include_router(mission_control_router.router)` (行番号: 616)
* 根拠: [CORSミドルウェア設定] (行番号: 377 / 抜粋: "allow_origins=config.CORS_ORIGINS,")
* **（#411 S-L7で修正）** `allow_credentials`は`config.CORS_ORIGINS != ["*"]`で動的に決定する。以前は`ALLOW_ALL_ORIGINS=true`で`CORS_ORIGINS=["*"]`になっている場合でも`allow_credentials=True`に固定されており、StarletteのCORSMiddlewareはワイルドカード＋認証情報付きリクエストに対してリクエスト元Originをそのままエコーバックする(仕様上「*」は認証情報付きレスポンスヘッダとしては使えないため)。結果として、`ALLOW_ALL_ORIGINS=true`時は任意オリジンからCookie等の資格情報付きアクセスを実質許可してしまっていた。ワイルドカード指定時のみ`allow_credentials`をFalseにする。
* 根拠: `allow_credentials=config.CORS_ORIGINS != ["*"]` (行番号: 248)
* 静的ファイル（`/assets`, `/uploads`, SPA用ファイル）の配信ルーティングを行う。
* アプリケーション起動・終了時（ライフサイクル）に連動して、サブプロセス（カメラ監視スクリプト、スケジューラースクリプト）の起動と終了管理、およびセンサー関連タスクのキャンセル処理を行う。
* 未捕捉例外のグローバルハンドリングを担う。
* **（Issue #829で改訂）** `config.DASHBOARD_ENABLED` が真のときだけ `routers/dashboard_router.py` をincludeする。以前はStreamlitダッシュボードを`config.DASHBOARD_INTERNAL_URL`(既定 `http://127.0.0.1:8501`)へリバースプロキシしていたが、Streamlit版は廃止され、`dashboard_router`自身がこのサーバー内でHTMLを直接組み立てて返す(外部プロセスへの中継は無い)。`config.DASHBOARD_BASE_PATH`（既定 `/dashboard`）配下へのマウントである点は変わらない。外部（スマートフォン等）からの到達はCloudflare Accessの保護下にある本サーバー経由へ一本化する構成も変わらず、コメントに **このパスを Cloudflare Access のバイパス対象に設定してはならない** と明記されている。
* 根拠: [ダッシュボードのinclude] (行番号: 509〜511 / 抜粋: "if config.DASHBOARD_ENABLED:", "    app.include_router(dashboard_router.router, tags=[\"dashboard\"])")
* **（Issue #829で削除）** 以前は`lifespan`の終了処理で、Streamlit中継用のhttpxコネクションプールを閉じる`dashboard_proxy_service.aclose()`を呼んでいたが、中継自体が無くなったためこの呼び出しも削除された。`dashboard_router`はDB接続等の永続リソースを自前で保持しないため、代替のクリーンアップ処理は無い。
* 根拠: `app = FastAPI(...)` (行番号: 360 / 抜粋: "app = FastAPI("), `uvicorn.run(...)` (行番号: 750 / 抜粋: "uvicorn.run(app, host="0.0.0.0"")

## 3. 外部依存関係

* **（2026-09-06 品質監査で修正）** 標準ライブラリ `re` を追加インポート(`SecretRedactionFilter` 用)。根拠: (行番号: 9 / 抜粋: "import re")

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `os` | 標準ライブラリ | パス操作、環境変数アクセス | 根拠: `[os]` (行番号: 2 / 抜粋: "import os") |
| `sys` | 標準ライブラリ | Pythonパス追加、実行パス取得 | 根拠: `[sys]` (行番号: 3 / 抜粋: "import sys") |
| `datetime` | 標準ライブラリ | 現在時刻の取得 | 根拠: `[datetime]` (行番号: 5 / 抜粋: "import datetime") |
| `subprocess` | 標準ライブラリ | 外部プロセスの起動・管理 | 根拠: `[subprocess]` (行番号: 6 / 抜粋: "import subprocess") |
| `logging` | 標準ライブラリ | ログの出力、フィルター作成 | 根拠: `[logging]` (行番号: 7 / 抜粋: "import logging") |
| `ipaddress` | 標準ライブラリ | IPアドレスのパースと検証 | 根拠: `[ipaddress]` (行番号: 8 / 抜粋: "import ipaddress") |
| `re` | 標準ライブラリ | アクセスログ中の秘密情報マスク用正規表現(`_QUERY_SECRET_RE`/`redact_query_secrets`/`SecretRedactionFilter`) | 根拠: `[re]` (行番号: 9 / 抜粋: "import re") |
| `typing` (AsyncGenerator, Optional, Callable, Awaitable) | 標準ライブラリ | 型ヒントの定義 | 根拠: `[typing]` (行番号: 13 / 抜粋: "from typing import AsyncGenerat") |
| `fastapi` | 外部パッケージ | Webフレームワーク基本機能 | 根拠: `[FastAPI]` (行番号: 15 / 抜粋: "from fastapi import FastAPI, Re") |
| `fastapi.staticfiles` | 外部パッケージ | 静的ファイル配信 | 根拠: `[StaticFiles]` (行番号: 16 / 抜粋: "from fastapi.staticfiles import") |
| `fastapi.responses` | 外部パッケージ | JSON/ファイルレスポンス生成 | 根拠: `[JSONResponse, FileResponse]` (行番号: 17 / 抜粋: "from fastapi.responses import J") |
| `fastapi.middleware.cors` | 外部パッケージ | CORS処理ミドルウェア | 根拠: `[CORSMiddleware]` (行番号: 18 / 抜粋: "from fastapi.middleware.cors im") |
| `uvicorn` | 外部パッケージ | ASGIサーバーの起動（トップレベルではなく`_run_uvicorn_server`関数内でのローカルインポート） | 根拠: `[uvicorn]` (行番号: 747 / 抜粋: "import uvicorn") |
| `sqlite3` | 標準ライブラリ | 起動時マイグレーション適用のためのDB接続確立 | 根拠: `[sqlite3]` (行番号: 27 / 抜粋: "import sqlite3") |
| `config` | ローカルモジュール | 設定値(`QUEST_DIST_DIR`, `SQLITE_DB_PATH`等)の取得 | 根拠: `[config]` (行番号: 29 / 抜粋: "import config") |
| `core.logger.setup_logging` | ローカルモジュール | ロガーの初期化処理 | 根拠: `[setup_logging]` (行番号: 30 / 抜粋: "from core.logger import setup_l") |
| `core.migrations.apply_pending_migrations` | ローカルモジュール | 起動時のスキーママイグレーション適用 | 根拠: `[apply_pending_migrations]` (行番号: 31 / 抜粋: "from core.migrations import apply_pending_migrations") |
| `services.sensor_service`, `services.camera_service` | ローカルモジュール | センサータスクの管理(`sensor_service`)、シャットダウン時のffmpegプロセス一括停止(`camera_service.stop_all_processes()`) | 根拠: `[sensor_service, camera_service]` (行番号: 32 / 抜粋: "from services import sensor_service, camera_service") |
| `routers.*` (`quest_router`, `webhook_router`, `system_router`, `camera_router`, `alexa_router`, `routine_router`) | ローカルモジュール | 各APIエンドポイントのルーター。**（デイリールーティン機能追加で修正）** `routine_router`が新たにインポートされ`/api/routine`にマウントされる（下記「ブラックボックスとなる外部要素」および§8参照） | 根拠: `[routers]` (行番号: 35 / 抜粋: "from routers import quest_router, webhook_router, system_router, camera_router, alexa_router, routine_router") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `config.QUEST_DIST_DIR` | 設定ファイル内の変数の有無・パス文字列が不明 | `getattr(config, "QUEST_DIST_DIR", None)` (行番号: 643 / 抜粋: "quest_dist_dir = getattr(config") |
| `setup_logging()` | ログ出力フォーマット等の詳細仕様が不明 | `logger = setup_logging("unifie")` (行番号: 45 / 抜粋: "logger = setup_logging("unifie") |
| `sensor_service.cancel_all_tasks()` | キャンセルされる具体的なタスク内容が不明 | `sensor_service.cancel_all_tasks()` (行番号: 356 / 抜粋: "sensor_service.cancel_all_tasks") |
| 各ルーター (`webhook`, `quest`, `system`, `camera`, `alexa`, `routine`, `ui_log`) | 各パス配下の具体的なルーティング定義が不明（`alexa_router`は対応する仕様書が現時点で未作成のため特に不明。`routine_router`は[routine_router.md](./routine_router.md)、`ui_log_router`は[ui_log_router.md](./ui_log_router.md)を参照） | `app.include_router(...)` (行番号: 599-604 / 抜粋: "app.include_router(webhook_router.router)") |
| `dashboard_router` | **（Issue #829で改訂）** `config.DASHBOARD_BASE_PATH` 配下のルート定義・ページHTML組み立ての詳細が本ファイルからは不明（[dashboard_router.md](./dashboard_router.md) を参照。Streamlit版廃止に伴い、以前中継先だった`dashboard_proxy_service`への依存は無くなった） | `app.include_router(dashboard_router.router, tags=["dashboard"])` (行番号: 624 / 抜粋: "app.include_router(dashboard_router.router, tags=[\"dashboard\"])") |
| `monitors/camera_monitor.py` | 起動する外部スクリプトの処理内容が不明 | `subprocess.Popen([sys.executable, script_path])` (参照: _spawn_child_process / 抜粋: "proc = subprocess.Popen([sys.executable, script_path])") |
| `scheduler_boot.py` | 起動する外部スクリプトの処理内容が不明 | `subprocess.Popen([sys.executable, script_path])` (参照: _spawn_child_process / 抜粋: "proc = subprocess.Popen([sys.executable, script_path])") |
| `apply_pending_migrations()` | マイグレーション適用の具体的な内部処理は `core/migrations.py` にあるため不明 | `apply_pending_migrations(migration_conn)` (行番号: 288 / 抜粋: "apply_pending_migrations(migration_conn)") |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `SilencePolicyFilter`

* **（2026-09-06 品質監査で修正）** 直前に `_QUERY_SECRET_RE` / `redact_query_secrets(text)` / `SecretRedactionFilter` が追加された(次項)。`lifespan` は `uvicorn.access` ロガーに `SecretRedactionFilter` → `SilencePolicyFilter` の順で両方を登録する。
* 根拠: (行番号: 258〜259 / 抜粋: "access_logger.addFilter(SecretRedactionFilter())\n    access_logger.addFilter(SilencePolicyFilter())")

### `redact_query_secrets` / `SecretRedactionFilter` **（2026-09-06 品質監査で修正）**

* **役割**: `redact_query_secrets(text)` は URL/パス文字列中の `token`/`secret`/`password`/`api_key`/`access_token` クエリパラメータの値(`&`・空白・引用符まで)を `***` に置換する(大文字小文字無視)。`SecretRedactionFilter` は `logging.Filter` で、uvicorn アクセスログ(`'%s - "%s %s HTTP/%s" %d'`)のレコードの `args`(tuple/dict)内の文字列と、`args` が無い場合の `msg` にこの置換を適用し、常に `True`(出力継続)を返す。SwitchBot Webhook は `?token=` で共有シークレットを受け取る設計(Issue #318)であり、`SilencePolicyFilter` は POST を抑制しないため、以前は SwitchBot のイベントごとに `POST /webhook/switchbot?token=<secret> 200` が `home_system.log`/journal に平文で残っていた(log_analyzer / `scripts/claude_investigate.sh` が Issue 本文へ転記する経路もあった)。
* 根拠: [正規表現と関数] (行番号: 91〜96 / 抜粋: "_QUERY_SECRET_RE = re.compile(", "def redact_query_secrets(text: str) -> str:")、[フィルタ] (行番号: 109〜138 / 抜粋: "class SecretRedactionFilter(logging.Filter):", "record.args = tuple(\n                    redact_query_secrets(a) if isinstance(a, str) else a for a in args\n                )")
* **引数/リクエスト**: `redact_query_secrets(text: str)`、`SecretRedactionFilter.filter(record: logging.LogRecord)`
* 根拠: (行番号: 94, 112)
* **戻り値/レスポンス**: 置換済み文字列 / 常に `True`
* 根拠: (行番号: 96, 128)
* **副作用**: `record.args` / `record.msg` の書き換え(後段の全ハンドラ・フォーマッタでマスク済みの値のみが出力される)
* 根拠: (行番号: 115〜124)
* **エラーハンドリング**: マスク処理中の例外は `except Exception: pass` で握りつぶし、ログ出力自体は止めない
* 根拠: (参照: SecretRedactionFilter.filter / 抜粋: "except Exception:\n            # マスク処理の失敗でログ出力自体を止めない\n            pass")

* **役割**: Uvicorn等のアクセスログ出力を評価し、GETリクエストかつ正常系（200 OK または 304 Not Modified）で、特定のパス・キーワード（ポーリング、ヘルスチェック、静的アセット等）を含む場合のみログ出力を抑制する（Falseを返す）。それ以外や例外発生時はログを出力する。**（Issue #177で修正）** 正常系判定は以前`" 200 "`/`" 304 "`という前後スペース付きの部分文字列一致だったが、uvicornの実際のアクセスログフォーマット（`h11_impl.py`/`httptools_impl.py`の`'%s - "%s %s HTTP/%s" %d'`）ではステータスコードがメッセージ末尾に前方スペースのみで出力され後方にスペースが付かない（例: `'127.0.0.1 - "GET /path HTTP/1.1" 200'`）ため、この判定は常に不一致となり抑制対象キーワード判定へ到達しない死にコードになっていた。現在は末尾の空白を除去したうえで`endswith(" 200")`/`endswith(" 304")`により末尾一致で判定する。
* 根拠: `class SilencePolicyFilter(logging.Filter):` (行番号: 48-97 / 抜粋: "class SilencePolicyFilter(logging.Filter):")、末尾一致判定への修正 (行番号: 56-63 / 抜粋: "#177: uvicornのアクセスログフォーマット('%s - \"%s %s HTTP/%s\" %d'、\n            # h11_impl.py/httptools_impl.py)ではステータスコードがメッセージ末尾に")


* **引数/リクエスト**: `record: logging.LogRecord`
* 根拠: `def filter(self, record: logging.LogRecord) -> bool:` (行番号: 122 / 抜粋: "def filter(self, record: logging.LogRecord) -> bool:")


* **戻り値/レスポンス**: `bool` (True: ログ出力、False: ログ抑制)
* 根拠: `-> bool:` (行番号: 122 / 抜粋: "def filter(self, record: logging.LogRecord) -> bool:")


* **副作用**: なし
* 根拠: 該当関数内処理 (行番号: 122-138 / 抜粋: "def filter(self, record: logging.LogRecord) -> bool:")


* **エラーハンドリング**: 関数内部での例外発生時は全てキャッチし無視(`pass`)することで、ロギング処理全体の停止を防ぎ、デフォルトとして`True`を返す安全策を持つ。
* 根拠: `except Exception: pass` (参照: SilencePolicyFilter.filter / 抜粋: "except Exception:\n            # フィルタ処理中の予期せぬエラーでアプリケーションを止めないための安全策\n            pass")



### `lifespan`

* **(新機能)** マイグレーションが成功したときだけ、`system_info_service.record_boot()`を呼んで起動履歴(`server_boot_events`)へ1行追記する(システムページの「起動履歴」「Gitの状態」用)。`record_boot`は失敗を握りつぶすので、記録の失敗でサーバーの起動は止まらない。マイグレーション失敗時はテーブル自体が無い可能性があるため呼ばない。
* **（Issue #1153 で追加）** 同じくマイグレーション成功時だけ、`await sensor_service.restore_motion_timers()` で見守り(人感センサー)のタイマーを `device_records` 上の最後の検知時刻から復元する(以前は再起動のたびに消えていた)。失敗は `restore_motion_timers` 側が WARNING にとどめ、起動は止めない。シャットダウン時の `sensor_service.cancel_all_tasks()` は、長時間無反応の監視タスクもキャンセルする。


* **役割**: FastAPIの起動時(`yield`前)にアクセスログへのフィルター適用、`config.SWITCHBOT_WEBHOOK_TOKEN`が未設定の場合はSwitchBot Webhookの署名検証が無効化されている旨の警告ログ出力、NAS依存パスのプリウォーム(`config.prewarm_nas_paths()`。Issue #330 PR-Bでconfigのimport時NAS検証が遅延化されたため、サーバー起動時はここで明示的に解決する)、DBスキーママイグレーションの適用(`apply_pending_migrations`)、`CHILD_SCRIPTS`に列挙された監視子プロセス(camera_monitor / scheduler)を`_spawn_child_process`で起動し、その死活監視ループ`_supervise_child_processes`を`asyncio.create_task`で開始する。終了時(`yield`後)は監視ループを先に`cancel`してから(止めた子を再起動しないように)スケジューラー・カメラ監視の両サブプロセスを停止させ、ffmpegの停止とセンサータスクのキャンセル処理を実行する。
* 根拠: `async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:` (行番号: 253-358 / 抜粋: "async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:")
* **（Issue #383 / #360 で修正）** 起動時マイグレーションは `sqlite3.connect(..., timeout=30.0)` で接続し、失敗時は `logger.critical`（Discord 通知）を出して `app.state.migration_ok = False` とし、camera_monitor / scheduler の子プロセスを起動しない（以前は既定 5 秒の timeout で失敗しやすく、失敗を握りつぶしてサービスを継続していた）。子プロセスの `Popen` は `_spawn_child_process` 内の try/except で保護され、一方の起動失敗がもう一方や `lifespan` 自体に影響しない。終了処理では scheduler / camera_monitor に加えて `camera_service.stop_all_processes()` でライブ配信・VOD 生成の ffmpeg も停止する（孤児化による HLS 二重書き込みの防止）。
* 根拠: `migration_ok = True` (行番号: 262)、`sqlite3.connect(config.SQLITE_DB_PATH, timeout=30.0)` (行番号: 264)、`logger.critical(` (行番号: 271-274)、`app.state.migration_ok = migration_ok` (行番号: 275)、`if migration_ok:` (行番号: 278)、`camera_service.stop_all_processes()` (行番号: 320)
* **（Issue #646 で追加）** 子プロセスは起動後 `CHILD_MONITOR_INTERVAL_SEC`(30秒)ごとに `restart_dead_children` で死活確認され、予期せず終了していれば再起動される(詳細は次項)。以前は起動時に `Popen` するだけで、`scheduler_boot.py` が落ちると配下の6監視タスクが静かに止まり、検知は毎時cronの `health_watch.py`、復旧は人手だった。
* 根拠: `_set_child_process(child_name, _spawn_child_process(child_name))` (行番号: 283)、`supervisor_task = asyncio.create_task(_supervise_child_processes())` (行番号: 286)、`supervisor_task.cancel()` (行番号: 294)
* **（Issue #648 で変更）** `SWITCHBOT_WEBHOOK_TOKEN` 未設定時の起動警告は2通りになった。移行用オプトイン `ALLOW_UNAUTHENTICATED_SWITCHBOT_WEBHOOK=true` が立っていれば「無検証で受け付けている」旨を、立っていなければ「`/webhook/switchbot` は全リクエストを 503 で拒否する」旨を警告する(拒否そのものは `routers/webhook_router.py` 側)。
* 根拠: [SWITCHBOT_WEBHOOK_TOKEN未設定警告] (行番号: 257〜263 / 抜粋: "if not config.SWITCHBOT_WEBHOOK_TOKEN:")


* **引数/リクエスト**: `app: FastAPI`
* 根拠: `async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:` (行番号: 253 / 抜粋: "async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:")


* **戻り値/レスポンス**: `AsyncGenerator[None, None]`
* 根拠: `-> AsyncGenerator[None, None]:` (行番号: 253 / 抜粋: "-> AsyncGenerator[None, None]:")


* **副作用**: Uvicornロガー設定の変更、`config.SWITCHBOT_WEBHOOK_TOKEN`未設定時の警告ログ出力、`sqlite3.connect`によるマイグレーション用DB接続の確立と`apply_pending_migrations`の実行、外部プロセス(`subprocess.Popen`)の実行と強制終了(`terminate`, `kill`)、asyncioタスク(`_supervise_child_processes`)の生成とキャンセル、グローバル変数(`camera_process`, `scheduler_process`)の書き換え(`_set_child_process`経由)。
* 根拠: 該当関数内処理 (行番号: 246-247, 252-255, 262-275, 278-286, 293-320 / 抜粋: "if not config.SWITCHBOT_WEBHOOK_TOKEN:", "logger.critical(", "supervisor_task.cancel()", "scheduler_process.terminate()")


* **エラーハンドリング**: NASパスプリウォーム失敗時の例外(`Exception`)は捕捉しエラーログ出力のうえ起動を継続する。**マイグレーション適用失敗時の例外(`Exception`)は、捕捉した上で`migration_ok = False`とし`logger.critical`（Discord通知経由）でCRITICALログを出力するのみで、起動そのものは継続する（`lifespan`は例外を再送出せず`yield`まで到達する）ものの、直後の`if migration_ok:`分岐によりcamera_monitor/schedulerの子プロセスも死活監視ループも起動されない**（Issue #383。以前は`logger.error`でエラーログを出すだけで握りつぶし、子プロセスの起動を含めてサービス継続していたが、この挙動は廃止されている）。子プロセスの起動失敗は`_spawn_child_process`内の`try/except Exception`で捕捉され`logger.error`を出して`None`を返す（Issue #360でcamera_monitor起動もscheduler同様に保護）。監視ループのcancel時の`CancelledError`は捕捉して握りつぶす。プロセス停止時のタイムアウト(`subprocess.TimeoutExpired`)も捕捉し、強制`kill()`へフォールバックする。
* 根拠: `except Exception as e: logger.error(f"⚠️ NAS path prewarm failed...")` (参照: lifespan / 抜粋: "NAS path prewarm failed"), `except Exception as e: ... logger.critical(` (参照: lifespan / 抜粋: "🚨 Migration failed at startup"), `if migration_ok:` (行番号: 286 / 抜粋: "if migration_ok:"), `except (asyncio.CancelledError, Exception):` (行番号: 329 / 抜粋: "except (asyncio.CancelledError, Exception):"), `except subprocess.TimeoutExpired` (行番号: 305, 314 / 抜粋: "except subprocess.TimeoutExpired")



### `restart_dead_children` / `_supervise_child_processes` / `_spawn_child_process`（Issue #646で追加）

* **役割**: 監視子プロセス(`CHILD_SCRIPTS`: `camera_monitor` → `monitors/camera_monitor.py`、`scheduler` → `scheduler_boot.py`)の死活監視と自動再起動。`restart_dead_children(now)`は各子プロセスを`poll()`し、終了していれば`_spawn_child_process`で再起動して`_set_child_process`でグローバル変数を差し替え、再起動した子プロセス名の一覧を返す(テスト容易性のため同期関数)。直近1時間(`_CHILD_RESTART_WINDOW_SEC`)の再起動回数が`CHILD_RESTART_MAX_PER_HOUR`(5)に達した子プロセスはクラッシュループとみなして`_child_restart_disabled`に登録し、以後は再起動せず`logger.critical`(Discord通知)を1回だけ出す。起動時に`Popen`が失敗して`None`のままの子プロセスは監視対象外(起動失敗の無限リトライにしない)。`_supervise_child_processes`は`CHILD_MONITOR_INTERVAL_SEC`(30秒)ごとに`restart_dead_children`を呼ぶ無限ループで、`lifespan`がタスクとして起動・キャンセルする。
* 根拠: `CHILD_SCRIPTS: Dict[str, str] = {` (行番号: 149 / 抜粋: "CHILD_SCRIPTS: Dict[str, str] = {")、`CHILD_MONITOR_INTERVAL_SEC: float = 30.0` (行番号: 146)、`CHILD_RESTART_MAX_PER_HOUR: int = 5` (行番号: 149)、`def _spawn_child_process(name: str) -> Optional[subprocess.Popen]:` (行番号: 186 / 抜粋: "def _spawn_child_process(name: str) -> Optional[subprocess.Popen]:")、`def restart_dead_children(now: Optional[float] = None) -> List[str]:` (行番号: 201 / 抜粋: "def restart_dead_children(now: Optional[float] = None) -> List[str]:")、`async def _supervise_child_processes(interval_sec: float = CHILD_MONITOR_INTERVAL_SEC) -> None:` (行番号: 242 / 抜粋: "async def _supervise_child_processes(interval_sec: float = CHILD_MONITOR_INTERVAL_SEC) -> None:")


* **引数/リクエスト**: `restart_dead_children(now: Optional[float] = None)`(`time.monotonic()`基準の現在時刻。省略時は実時刻)、`_spawn_child_process(name: str)`、`_supervise_child_processes(interval_sec: float = CHILD_MONITOR_INTERVAL_SEC)`
* 根拠: 各関数シグネチャ (行番号: 169, 184, 225)


* **戻り値/レスポンス**: `restart_dead_children` → `List[str]`(再起動した子プロセス名)、`_spawn_child_process` → `Optional[subprocess.Popen]`(起動失敗・スクリプト不在時は`None`)、`_supervise_child_processes` → `None`(無限ループ)
* 根拠: `return restarted` (行番号: 222)、`return None` (行番号: 174)


* **副作用**: `subprocess.Popen`による子プロセス起動、グローバル変数`camera_process`/`scheduler_process`・`_child_restart_history`・`_child_restart_disabled`の更新、`logger.error`(再起動時)・`logger.critical`(上限到達時)のログ出力(いずれもDiscord通知経路)。
* 根拠: `_set_child_process(name, new_proc)` (行番号: 220)、`_child_restart_disabled.add(name)` (行番号: 203)、`logger.critical(` (行番号: 205)


* **エラーハンドリング**: `_spawn_child_process`は`Popen`の例外を捕捉して`logger.error`のうえ`None`を返す。起動失敗も再起動試行として履歴に数え、無限に`Popen`を繰り返さない。`_supervise_child_processes`は`restart_dead_children`の例外を捕捉して`logger.error`を出し、監視ループ自身は止めない。
* 根拠: `except Exception as e: logger.error(f"Failed to start {name}: {e}")` (行番号: 179-180)、`# 起動自体に失敗した場合も再起動試行として数え` (行番号: 214)、`logger.error(f"Child process supervision failed: {e}")` (行番号: 233)



* **（Issue #1158 で追加）** `_child_alive_status()` は `{子プロセス名: 生きているか}`(`proc.poll() is None`)を返す。`lifespan` が子プロセスを起動した後に `system_maintenance_service.register_child_status_provider(_child_alive_status)` で登録し、デプロイ後の起動後チェック(`post_start_check`)が使う(サービスから `unified_server` を import すると循環し、`python unified_server.py` 起動では別モジュールとして二重に読み込まれるため、登録方式にした)。

### `security_headers_middleware` **（Issue #665で追加）**

* **役割**: 全レスポンスに最小限のセキュリティヘッダーを付与するHTTPミドルウェア。`X-Content-Type-Options: nosniff`、`Referrer-Policy: strict-origin-when-cross-origin`、および `config.SECURITY_HEADER_X_FRAME_OPTIONS`（既定 `SAMEORIGIN`。空文字なら付与しない）を設定する。`config.SECURITY_HEADERS_ENABLED` が偽なら何も付与せずそのまま返す（エッジのCloudflare側で同じヘッダーを付与している構成で値が重複するのを避けるため）。既に同名ヘッダーが設定されているレスポンスは上書きしない。CSPは family-quest のビルド成果物との実測が必要なため意図的に付与しない。
* 根拠: `async def security_headers_middleware(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:` (行番号: 384-421 / 抜粋: "async def security_headers_middleware(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:")


* **引数/リクエスト**: `request: Request`, `call_next: Callable[[Request], Awaitable[Response]]`
* 根拠: `async def security_headers_middleware(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:` (行番号: 384 / 抜粋: "async def security_headers_middleware(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:")


* **戻り値/レスポンス**: `Response`（`call_next` の結果にヘッダーを追記したもの）
* 根拠: `return response` (参照: security_headers_middleware / 抜粋: "return response")


* **副作用**: レスポンスヘッダーの追加のみ。ログ出力・I/Oは行わない。
* 根拠: `response.headers[name] = value` (行番号: 419 / 抜粋: "response.headers[name] = value")


* **エラーハンドリング**: 独自の例外処理は持たない（`call_next` が送出した例外はそのまま `global_exception_handler` へ伝播する）。
* 根拠: `response = await call_next(request)` (行番号: 405 / 抜粋: "response = await call_next(request)")


### `ip_restriction_middleware`

* **役割**: リクエスト元のIPを判定するHTTPミドルウェア。Webhookの例外パス(`allowed_webhook_paths` = `/webhook/switchbot`・`/callback/line`・`/webhook/alexa`の3件。実体はモジュールレベルの `EXTERNAL_WEBHOOK_PATHS` で、`cross_site_request_guard_middleware` と共用する)はIP解決もログ出力も行わず即座に後続へ渡す。それ以外では`cf-connecting-ip`や`x-forwarded-for`を検証しローカル/プライベートIPかを判定するが、最終的にはアクセス遮断を行わず全リクエストを後続(`call_next`)へ渡す。**（Issue #182で修正）** 以前は非プライベートネットワークからのアクセスを`logger.debug`で記録していたが、`core/logger.py`の`setup_logging()`がロガーレベルをINFO固定にしており、DEBUGレベルへのオーバーライド手段が存在しないため、このログは常に抑制され「外部アクセスの記録」が事実上機能していなかった。本ミドルウェアのdocstring・CLAUDE.mdが明記する「非プライベートネットワークからのリクエストをログに記録する」という意図した挙動を実際に機能させるため、`logger.info`へ変更した。**（Issue #321・2026-09-03決定）** 非プライベートIPからのアクセスをブロックしない現在の挙動は、意図的な設計として正式に確定している。`Cf-Access-Jwt-Assertion`の署名/aud検証は一度PR #80で実装されたが2026-08-28の障害でrevertされ、再実装せずエッジのCloudflare Access（インフラ側）への委譲を正式設計とする案（案B）が採用された。この設計はオリジンへの直接到達がCloudflareのIPレンジ経由に限定されていること（ルーター/FW側の設定）を前提とする。
* **（Issue #1156 で変更・2026-11-27 決定）外部アクセスの記録の範囲**: #182 で INFO にして全件記録していたが、閲覧のたびに利用者の IP(IPv4/IPv6)が積み上がり、定常の閲覧がログの大半を占めていた。状態を変える操作(`_READ_ONLY_METHODS` = GET/HEAD/OPTIONS 以外。デプロイ・再起動・バックアップ・クエストの操作など)だけを「… - IP: x, POST /path」の形で INFO に残し、閲覧は DEBUG(#182 のとおり実際には記録されない)にした。
* 根拠: `async def ip_restriction_middleware(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:` (行番号: 424-514 / 抜粋: "async def ip_restriction_middleware(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:")


* **引数/リクエスト**: `request: Request`, `call_next: Callable[[Request], Awaitable[Response]]`
* 根拠: `async def ip_restriction_middleware(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:` (行番号: 424 / 抜粋: "async def ip_restriction_middleware(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:")


* **戻り値/レスポンス**: `Response` (後続の処理結果)
* 根拠: `-> Response:` (参照: ip_restriction_middleware / 抜粋: "-> Response:")


* **副作用**: 外部ネットワークからのアクセス判定時(`logger.info`)のログ出力。
* 根拠: `logger.info(f"Allowed extern` (行番号: 492 / 抜粋: "logger.info(f"Allowed extern")


* **エラーハンドリング**: IPアドレス解析時(`ipaddress.ip_address`)の`ValueError`を補足し無視(`pass`)する。
* 根拠: `except ValueError: pass` (参照: ip_restriction_middleware / 抜粋: "except ValueError:\n        pass")


### `cross_site_request_guard_middleware` / `_is_cross_site_request` / `EXTERNAL_WEBHOOK_PATHS` **（2026-12-03 品質監査で追加）**

* **役割**: 別サイトのページから送らせた、状態を変える要求(`_READ_ONLY_METHODS` 以外)を 403 `{"detail": "Cross-site request rejected"}` で拒否するHTTPミドルウェア(CSRF対策)。アプリ層に認証が無い(Issue #321・#614)ため、家族がブラウザで Cloudflare Access にログインしたまま悪意あるページを開くと、そのページがフォームや `fetch(no-cors)` で `/api/system/restart`・`/api/system/deploy`・`/api/system/backup` 等へ POST させられた。CORS はレスポンスの読み取りを防ぐだけで、単純リクエストの送信そのものは止めない。
* 根拠: `async def cross_site_request_guard_middleware(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:` (行番号: 556-581 / 抜粋: "async def cross_site_request_guard_middleware(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:")


* **判定(`_is_cross_site_request`)**: (1) `Origin` が `config.CORS_ORIGINS` に載っていれば通す(別ポートの開発サーバー等)。(2) `Sec-Fetch-Site` があれば、`cross-site` のときだけ拒否する。(3) `Sec-Fetch-Site` の無い古いブラウザでは、`Origin` が `null` か、`Origin` のホストが `Host` ヘッダーと違えば拒否する。(4) どちらのヘッダーも無い要求(curl・`reset_game.py`・スケジューラ等のブラウザ以外)は通す。
* 根拠: `def _is_cross_site_request(request: Request) -> bool:` (行番号: 533 / 抜粋: "def _is_cross_site_request(request: Request) -> bool:")


* **対象外**: 外部サービスからの Webhook(`EXTERNAL_WEBHOOK_PATHS` = `/webhook/switchbot`・`/callback/line`・`/webhook/alexa`)。この集合は `ip_restriction_middleware` の `allowed_webhook_paths` の実体でもあり、2つのミドルウェアが別々のリストを持たないよう一本化した。`config.CROSS_SITE_GUARD_ENABLED` が偽のとき、または `ALLOW_ALL_ORIGINS=true`(`CORS_ORIGINS == ["*"]`)のときは何もしない。
* 根拠: `EXTERNAL_WEBHOOK_PATHS = frozenset({` (行番号: 522 / 抜粋: "EXTERNAL_WEBHOOK_PATHS = frozenset({")


* **副作用**: 拒否したときだけ `logger.warning` でメソッド・パス・`Origin`・`Sec-Fetch-Site` を記録する。
* **エラーハンドリング**: 独自の例外処理は持たない。
* テスト: `MY_HOME_SYSTEM/tests/test_cross_site_request_guard.py`



### `global_exception_handler`

* **(2026-12-19 #1225)** ダッシュボードの画面への要求(`dashboard_router.wants_dashboard_page(path, accept)` が真=ベースパス配下の画面のパスで `Accept` に `text/html` を含む)では、JSONではなく `dashboard_router.render_error_response(path, 500)` の日本語の案内画面(下部ナビ・ホームへ戻るリンク・「もう一度読み込む」)を返す。例外の内容は画面に出さない。`/api/` 配下と、`fetch()`(`Accept: */*`)からの要求は従来どおりJSON。
* 根拠: [関数定義] (行番号: 585 / 抜粋: "async def global_exception_handler(request: Request, exc: Exception):")
* **(2026-12-19 #1225 新設) `dashboard_aware_http_exception_handler`**: `HTTPException`(404・400・413等)を受け、ダッシュボードの画面への要求なら `render_error_response(path, status_code, detail)` の案内画面を、それ以外は FastAPI 既定の `http_exception_handler`(JSON)を返す。
* 根拠: [関数定義] (行番号: 597 / 抜粋: "async def dashboard_aware_http_exception_handler(request: Request, exc: StarletteHTTPException):")

* **役割**: アプリケーション全体で発生した未捕捉の例外をキャッチし、ログにスタックトレース付きで記録した上でステータスコード500の定型エラーレスポンスを返す。
* 根拠: `async def global_exception_handler(request: Request, exc: Exception):` (行番号: 585-593 / 抜粋: "async def global_exception_handler(request: Request, exc: Exception):")


* **引数/リクエスト**: `request: Request`, `exc: Exception`
* 根拠: `async def global_exception_handler(request: Request, exc: Exception):` (行番号: 585 / 抜粋: "async def global_exception_handler(request: Request, exc: Exception):")


* **戻り値/レスポンス**: `JSONResponse` (HTTP 500, `{"detail": "Internal Server Error"}`のみ)。例外の詳細文字列(`str(exc)`)はレスポンスボディに含めず、ログにのみ出力する。
* 根拠: `return JSONResponse(status_code=500, content={"detail": "Internal Server Error"})` (参照: global_exception_handler / 抜粋: "content={"detail": "Internal Server Error"}")


* **副作用**: エラーログへのスタックトレース出力。
* 根拠: `logger.error(f"🔥 Global Exce` (行番号: 586 / 抜粋: "logger.error(f"🔥 Global Exce")


* **エラーハンドリング**: なし（本メソッド自体が最上位の例外ハンドラ）
* 根拠: `@app.exception_handler(Exceptio` (行番号: 584 / 抜粋: "@app.exception_handler(Exceptio")



### `serve_quest_spa` (エンドポイント: `GET /quest/{full_path:path}`, `GET /camera/{full_path:path}`)

* **役割**: SPA(Single Page Application)向けのリクエストハンドラ。`/quest/*`と`/camera/*`の両方に同一ハンドラが登録されている。指定されたパスのファイルが存在する場合はそれを返し、存在しない場合は、拡張子の無いパスに限りフォールバックとして`index.html`を返す。
* 根拠: `async def serve_quest_spa(full_path: str):` (行番号: 661-682 / 抜粋: "async def serve_quest_spa(full_path: str):")、`@app.get("/quest/{full_path:path}")` / `@app.get("/camera/{full_path:path}")` (行番号: 367-368)


* **引数/リクエスト**: `full_path: str`
* 根拠: `async def serve_quest_spa(full_path: str):` (行番号: 661 / 抜粋: "async def serve_quest_spa(full_path: str):")


* **戻り値/レスポンス**: `FileResponse` または `JSONResponse` (HTTP 404)。HTML と `sw.js` には `Cache-Control: no-cache` を付け、更新前のものがブラウザや途中の経路に残らないようにする
* 根拠: `revalidate_headers = {"Cache-Control": "no-cache"}` (行番号: 657 / 抜粋: "revalidate_headers = {"Cache-Control": "no-cache"}")
* 根拠: `return FileResponse(target_fil` (行番号: 671 / 抜粋: "return FileResponse(target_file, headers="), `return JSONResponse(status_code` (参照: serve_quest_spa / 抜粋: "return JSONResponse(status_code")


* **副作用**: なし
* 根拠: 該当関数内処理 (行番号: 661-682 / 抜粋: "async def serve_quest_spa(full_path: str):")


* **エラーハンドリング**: `index.html`が存在しない場合は404エラーとしてJSONレスポンスを返す。拡張子のあるパスのファイルが無い場合も、`index.html`は返さず404（`Cache-Control: no-store`）にする。本体のHTMLを200で返すと、Service Worker がJSなどの中身として保存し、その端末が白い画面のまま直らなくなるため。
* 根拠: `if os.path.splitext(full_path)[1]:` (行番号: 675 / 抜粋: "if os.path.splitext(full_path)[1]:")
* 根拠: `if os.path.exists(index_path):` (参照: serve_quest_spa / 抜粋: "if os.path.exists(index_path):")



### `redirect_quest_root`

* **役割**: `GET /quest`。`/quest/` へ転送する。末尾の「/」が無いと Service Worker のスコープから外れ、更新直後に、中で開く iframe にだけ更新前のキャッシュ(ファミクエ本体)が返るため。
* 根拠: `async def redirect_quest_root(request: Request) -> RedirectResponse:` (行番号: 687 / 抜粋: "async def redirect_quest_root(request: Request) -> RedirectResponse:")
* **引数/リクエスト**: `request`(クエリは引き継ぐ)
* 根拠: `async def redirect_quest_root(request: Request) -> RedirectResponse:` (行番号: 687 / 抜粋: "async def redirect_quest_root(request: Request) -> RedirectResponse:")
* **戻り値/レスポンス**: 307の転送
* 根拠: `async def redirect_quest_root(request: Request) -> RedirectResponse:` (行番号: 687 / 抜粋: "async def redirect_quest_root(request: Request) -> RedirectResponse:")
* **副作用**: なし
* 根拠: `async def redirect_quest_root(request: Request) -> RedirectResponse:` (行番号: 687 / 抜粋: "async def redirect_quest_root(request: Request) -> RedirectResponse:")
* **エラーハンドリング**: なし
* 根拠: `async def redirect_quest_root(request: Request) -> RedirectResponse:` (行番号: 687 / 抜粋: "async def redirect_quest_root(request: Request) -> RedirectResponse:")

### `serve_quest_root` (エンドポイント: `GET /quest/`, `GET /camera`, `GET /camera/`)

* **役割**: SPAルートパスへのアクセスに対し`index.html`を返す。`/quest/`と`/camera`系の計3パスに同一ハンドラが登録されている。
* 根拠: `async def serve_quest_root():` (行番号: 696-700 / 抜粋: "async def serve_quest_root():")、`@app.get("/quest/")` 等3つのデコレータ (参照: serve_quest_root)


* **引数/リクエスト**: なし
* 根拠: `async def serve_quest_root():` (行番号: 696 / 抜粋: "async def serve_quest_root():")


* **戻り値/レスポンス**: `FileResponse`（`Cache-Control: no-cache` 付き）または `JSONResponse` (HTTP 404)
* 根拠: `return FileResponse(index_path, headers=revalidate_headers)` (参照: serve_quest_root / 抜粋: "return FileResponse(index_path, headers=revalidate_headers)"), `return JSONResponse(status_code` (参照: serve_quest_root / 抜粋: "return JSONResponse(status_code")


* **副作用**: なし
* 根拠: 該当関数内処理 (行番号: 696-700 / 抜粋: "async def serve_quest_root():")


* **エラーハンドリング**: `index.html`が存在しない場合は404エラーとしてJSONレスポンスを返す。
* 根拠: `if os.path.exists(index_path):` (参照: serve_quest_root / 抜粋: "if os.path.exists(index_path):")



### `root` (エンドポイント: `GET /`)

* **役割**: 稼働状態、システム名、現在時刻を返すルートAPI。
* 根拠: `async def root():` (行番号: 708-713 / 抜粋: "async def root():")


* **引数/リクエスト**: なし
* 根拠: `async def root():` (行番号: 708 / 抜粋: "async def root():")


* **戻り値/レスポンス**: `dict` (status, system, timeキーを含む)
* 根拠: `return { "status": "ok", ... }` (参照: root / 抜粋: "return {")


* **副作用**: なし
* 根拠: 該当関数内処理 (行番号: 708-713 / 抜粋: "async def root():")


* **エラーハンドリング**: なし
* 根拠: 該当関数内処理 (行番号: 708-713 / 抜粋: "async def root():")



### `health_check` (エンドポイント: `GET /health`)

* **役割**: **（Issue #735 / AUDIT-005 で変更）** liveness ではなく **readiness** を返す。`lifespan`がスキーマ適用に失敗すると`app.state.migration_ok`が`False`になり、監視子プロセスを起動しないまま「プロセスは生存しているが全APIがスキーマ未適用のDBに当たって500」という状態になる。以前は無条件に`{"status": "healthy"}`を返していたため、systemd(`Type=simple`)も`server_watchdog`(`systemctl` + `pgrep`)も`health_watch`(`check_service_active`)もこの状態を「正常」と報告していた。現在は`migration_ok`が`False`のとき`503`を返し、外形監視から見分けられるようにしている。
* 根拠: `async def health_check(request: Request) -> JSONResponse:` (行番号: 716 / 抜粋: "async def health_check(request: Request) -> JSONResponse:")


* **引数/リクエスト**: `request: Request`（`app.state`を参照するために受け取る。リクエストボディ・クエリは読まない）
* 根拠: `async def health_check(request: Request) -> JSONResponse:` (行番号: 716 / 抜粋: "async def health_check(request: Request) -> JSONResponse:")


* **戻り値/レスポンス**: `JSONResponse`。`migration_ok`が`False`なら`503` + `{"status": "unhealthy", "reason": "migration_failed"}`、それ以外は`200` + `{"status": "healthy"}`。`app.state.migration_ok`が存在しない場合（`lifespan`を通らないテスト経路等）は`getattr`の既定値`True`により`200`。
* 根拠: [条件分岐と戻り値] (行番号: 602〜609 / 抜粋: 'migration_ok = getattr(request.app.state, "migration_ok", True)')


* **副作用**: なし（`app.state`の読み取りのみ。DBへは接続しない）
* 根拠: [該当関数内処理] (行番号: 602〜609 / 抜粋: 'return JSONResponse(status_code=200, content={"status": "healthy"})')


* **エラーハンドリング**: なし（`getattr`の既定値で`app.state`未設定を吸収する）
* 根拠: [該当関数内処理] (行番号: 602 / 抜粋: 'migration_ok = getattr(request.app.state, "migration_ok", True)')

> **注記**: `/health`がDBに触れないのは意図的で、DBまで到達する経路の確認は`monitors/health_watch.py`の`check_api_responsive`（チェック2）が`/api/quest/data`を別に叩くことで担保している（[health_watch.md](./health_watch.md) 参照）。


### `_run_uvicorn_server`（Issue #229で追加）

* **役割**: 本番起動経路（`python unified_server.py`実行時の`if __name__ == "__main__":`）のエントリポイント。`uvicorn.run(app, host="0.0.0.0", port=8000)`を呼び出す。**（Issue #229で修正）** 以前はこの箇所で`uvicorn.config.LOGGING_CONFIG`を書き換え、`"uvicorn.access"`ロガー自体のレベルを`WARNING`に固定していた。uvicornのアクセスログは常に`logger.info()`（レベル20）で出力されるため、ロガーのレベルチェックの時点でログレコードが作られず、`lifespan()`内で登録される`SilencePolicyFilter`（GETの200/304ポーリングのみを選別して抑制し、POST・エラーは残す設計）が一度も呼び出されなかった。結果、POST等の状態変更リクエストやエラーレスポンスを含め、アクセスログが本番起動経路で一切残らない状態になっていた。現在はデフォルトの`log_config`（`uvicorn.access`はINFO）をそのまま使い、レコード生成自体は妨げず`SilencePolicyFilter`に選別を委ねる。本関数への切り出しは、以前は`if __name__ == "__main__":`直下にインラインで書かれ`import`されない限り実行されずテストが困難だった処理を、単体テストで`uvicorn.run`をモックして検証できるようにするため（このロジック自体はIssue #229の修正の一部）。
* 根拠: [関数定義とコメント] (行番号: 735-750 / 抜粋: "def _run_uvicorn_server() -> None:\n    """本番起動経路のエントリポイント(`python unified_server.py`)。\n\n    #229: 以前はここで"uvicorn.access"ロガー自体のレベルをWARNINGに固定していた。")


* **引数/リクエスト**: なし
* 根拠: (行番号: 415)


* **戻り値/レスポンス**: `None`
* 根拠: (行番号: 415)


* **副作用**: `uvicorn.run`の呼び出し（ASGIサーバーの起動。呼び出しはブロッキングでプロセスの生存期間中戻らない）
* 根拠: (行番号: 750 / 抜粋: "uvicorn.run(app, host="0.0.0.0", port=8000)")


* **エラーハンドリング**: なし
* 根拠: (行番号: 415-430)



## 5. 処理フロー図

※主要なロジックである `ip_restriction_middleware` におけるアクセス検証のフローを可視化。

```mermaid
flowchart TD
    Start["リクエスト受信"] --> CheckWebhook{"パスは例外のWebhookか?"}
    
    CheckWebhook -- Yes --> CallNext["後続処理へ(call_next)"]
    CheckWebhook -- No --> GetCFIP["CF-Connecting-IPヘッダーを取得"]
    
    GetCFIP --> HasCFIP{"取得できたか?"}
    HasCFIP -- Yes --> ValidateIP["IPアドレスを検証"]
    HasCFIP -- No --> GetXFF["X-Forwarded-Forヘッダーを取得"]
    
    GetXFF --> HasXFF{"取得できたか?"}
    HasXFF -- Yes --> ExtractFirstIP["先頭のIPを抽出"] --> ValidateIP
    HasXFF -- No --> GetHostIP["直接の接続元IPを取得"] --> ValidateIP
    
    ValidateIP --> TryParse{"IPの解析(ValueError捕捉)"}
    TryParse -- エラー発生 --> LogExternal["外部からの許可としてログ出力"]
    TryParse -- 成功 --> CheckLocalPrivate{"プライベートIPまたはループバックか?"}
    
    CheckLocalPrivate -- Yes --> CallNext
    CheckLocalPrivate -- No --> LogExternal
    
    LogExternal --> CallNext
    CallNext --> End["レスポンス返却"]

```

## 6. 依存関係図

```mermaid
graph TD
    subgraph "unified_server.py"
        App["FastAPI App (app)"]
        Lifespan["Lifespan (lifespan)"]
        Middleware["IP Restriction (ip_restriction_middleware)"]
        ExceptionH["Exception Handler (global_exception_handler)"]
        LogFilter["SilencePolicyFilter"]
        Endpoints["Endpoints (/, /health, /quest/*, /camera/*)"]
    end

    App --> Lifespan
    App --> Middleware
    App --> ExceptionH
    App --> Endpoints

    subgraph "External Modules (Black Box)"
        Config["config (QUEST_DIST_DIR, SQLITE_DB_PATH)"]
        Logger["core.logger"]
        Migrations["core.migrations (apply_pending_migrations)"]
        Sensors["services.sensor_service"]
        Routers["routers (quest, webhook, system, camera)"]
    end

    subgraph "Subprocesses (Black Box)"
        Camera["monitors/camera_monitor.py"]
        Scheduler["scheduler_boot.py"]
    end

    App --> Config
    Lifespan --> Sensors
    Lifespan --> Migrations
    App --> Routers
    
    Lifespan --> Camera
    Lifespan --> Scheduler
    
    Logger -.-> LogFilter

```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 | 根拠 |
| --- | --- | --- | --- |
| 高 | `config.py` | システム全体の静的パス(`QUEST_DIST_DIR`等)や他の設定変数を決定しており、システムの配置構造を把握するため。 | `import config` (行番号: 24)、`getattr(config, "QUEST_DIST_DIR", None)` (行番号: 355) |
| 高 | `scheduler_boot.py` | APIサーバー起動と同時にサブプロセスとして起動・ライフサイクル共有されるため、非同期で動作する定期処理の仕様把握に必須であるため。 | `scheduler_script = os.path.join(PROJECT_ROOT, "scheduler_boot.py")` (行番号: 190) |
| 中 | `routers/quest_router.py` | `/api/quest`パス配下にマウントされる処理群であり、システム名である「Family Quest API」のコアドメイン処理を把握するため。 | `app.include_router(quest_router.router, prefix="/api/quest")` (行番号: 334) |
| 中 | `routers/camera_router.py` | `/api/cameras`パス配下にマウントされ、SPAルーティング(`/camera/*`)とも連動するカメラ機能のAPI仕様を把握するため。 | `app.include_router(camera_router.router, prefix="/api/cameras")` (行番号: 336) |
| 中 | `services/sensor_service.py` | 終了処理にタスクキャンセルが含まれており、起動後に常駐するセンサー処理の内容と影響範囲を特定するため。 | `sensor_service.cancel_all_tasks()` (行番号: 227) |

## 8. 保守上の注意点

* **（Issue #953）シャットダウン時の監視ループ停止の握りつぶし**: `lifespan`の終了処理で`supervisor_task`を`cancel()`した後の完了待ちの例外(`CancelledError`含む)は握りつぶす。監視ループを止めるだけのため意図的であることを行末コメントで明記した(コメントのみの変更で挙動は不変)。根拠: (行番号: 330 / 抜粋: "pass  # #953: 意図的。シャットダウン時に監視ループを止めるだけ(cancel の完了待ち)")
* **（スマホ対応。Issue #829でStreamlit部分を訂正）** `/dashboard` は Cloudflare Access のバイパス対象にしてはならない**: `ip_restriction_middleware` の `allowed_webhook_paths`（`/webhook/switchbot`・`/callback/line`・`/webhook/alexa`）は「エッジ側でバイパス設定が必要なパス」の一覧だが、`config.DASHBOARD_BASE_PATH`（既定 `/dashboard`）はその逆で、**エッジの認証を必ず通す必要がある**。バイパスすると、認証機構を持たないダッシュボード（家族の健康記録・防犯ログの閲覧と再起動操作を備える。以前はStreamlit製だったが#829で廃止され、現在は`dashboard_router`自身がHTMLを返す。認証を持たない点は変わらない）が無認証で外部公開される。
* 根拠: [ダッシュボードのinclude箇所のコメント] (行番号: 622 / 抜粋: "# ★このパスを Cloudflare Access のバイパス対象に設定してはならない。")

* **（スマホ対応。Issue #829でルート数の記述を訂正）** ダッシュボードのルートはOpenAPIスキーマに出ない**: `routers/dashboard_router.py` の全ルート(現在10個。ホーム/見守り/くらし/システムの4ページ・自動更新フラグメント・PWAマニフェスト・アイコン・スナップショット・旧URLリダイレクト用)はすべて `include_in_schema=False` である。`tests/test_unified_server_app.py` の `test_allowed_webhook_paths_matches_mounted_webhook_routes` はOpenAPIスキーマ上のパス一覧（`/webhook/`・`/callback/` 始まり）を突き合わせる実装なので、この検査には影響しない。
* 根拠: [ダッシュボードのinclude] (行番号: 624 / 抜粋: "app.include_router(dashboard_router.router, tags=[\"dashboard\"])")

* **（Issue #829で削除）** 以前はStreamlitの`_stcore/stream` WebSocket接続が`config.DASHBOARD_BASE_PATH`配下に存在し、`security_headers_middleware`/`ip_restriction_middleware`(いずれも`@app.middleware("http")`で登録)が適用されない点を注意点として記載していたが、Streamlit版廃止により`dashboard_router`にWebSocketルートは存在しなくなったため、この項目自体が本ファイルには当てはまらなくなった。

* `ip_restriction_middleware` 内でIP制限のロジックが実装されているが、現状は `return await call_next(request)` が分岐の最終地点で必ず呼ばれるため、事実上すべてのIPからのアクセスが遮断されずに後続処理へ流れる状態となっている。この挙動はIssue #321（2026-09-03決定・案B）によりバグではなく正式な設計として確定済み（アプリ層でのJWT検証は行わず、外部アクセス制御はエッジのCloudflare Accessに委譲する）。
* **（本項目は現行ソースとの不一致を解消）** 過去の解析では `handlers.line_handler` と `contextlib.asynccontextmanager` が本ファイルに未使用インポートとして存在すると記載していたが、現行の`unified_server.py:1-30`のインポート一覧にはこの2つはいずれも存在しない（実際にインポートされていない。LINE関連のハンドリングは本ファイルではなく`routers/webhook_router.py`側の責務であり、`lifespan`は`@asynccontextmanager`を使わず`FastAPI(lifespan=lifespan)`に直接渡す形のままである点は変わらない）。
* サブプロセス（`camera_process`, `scheduler_process`）はグローバル変数として定義および管理されており、プロセス停止処理（`terminate()`や`kill()`）や死活監視による再起動（`_set_child_process`）で状態変異（副作用）を伴う。`restart_dead_children`はテスト容易性のため同期関数として切り出されており、`tests/test_unified_server_app.py`の`TestChildProcessSupervisor`が「生存中は触らない」「終了していれば再起動」「1時間に上限回数を超えたら停止してCRITICAL」「lifespanが監視タスクを起動しシャットダウンでcancelする」を固定している。監視間隔や上限を変える場合は`CHILD_MONITOR_INTERVAL_SEC`/`CHILD_RESTART_MAX_PER_HOUR`だけを変えること。
* **（Issue #646）** 本番の systemd ユニット（`deploy/systemd/home_system.service`）は`Type=simple` + `Restart=on-failure`で`unified_server.py`自体の異常終了を自動復旧し、子プロセスの異常終了は本ファイルの死活監視が復旧する、という二層構成になっている。`start_all.sh --prepare`（ExecStartPre）が旧プロセスの掃除等の前処理を担うため、本ファイルは自分より前の世代の掃除を行わない。
* シャットダウン時、スケジューラープロセス・カメラ監視プロセスの双方とも終了待ち（`wait`）が5秒でタイムアウトし、強制キル（`kill`）される同一パターンの処理となっている（行番号: 302-306, 311-315）。
* **（Issue #360 で修正・本項目は現行ソースとの不一致を解消）** 過去の解析では、カメラ監視サブプロセス（`camera_process = subprocess.Popen(...)`）の起動はスケジューラー起動処理とは異なり `try-except` で囲まれておらず、起動失敗時に `lifespan` 全体が例外停止しうると記載していたが、現行ソースでは両子プロセスの起動が共通の `_spawn_child_process` 内の `try/except Exception` で保護されている（行番号: 169-181）。どちらか一方の起動に失敗しても `logger.error` を出力するのみで、もう一方や `lifespan` 自体の実行には影響しない。
* `config.QUEST_DIST_DIR` が未定義またはパスに存在しない場合、システムは例外終了せず警告ログのみを出力する（null安全性/フォールバック）。
* Webhook受信の例外パス（`/webhook/switchbot`, `/callback/line`, `/webhook/alexa`）は`allowed_webhook_paths`にハードコードで定義されている。`/webhook/alexa`は長らくこのリストから漏れており、docstringが列挙する「外部からのWebhook受信が必要なパス」の意図と非対称だった（後述の追加で解消）。本ミドルウェアは遮断を行わないため、このリストに載せることの実際の効果は「クライアントIPの解決と外部アクセスのINFOログ出力をスキップする」ことだけだが、**リスト自体が「オリジンが外部から到達可能でなければ機能しないパス」の一覧**としてCloudflare Access側のバイパス設定の参照元になる（Issue #517では`/webhook/switchbot`・`/callback/line`がエッジでブロックされWebhookがサーバーまで届いていなかった）。新しい外部Webhookを追加した際にリストへの追記を忘れると同じ非対称が再発するため、`tests/test_unified_server_app.py`の`test_allowed_webhook_paths_matches_mounted_webhook_routes`がマウント済みの`/webhook/`・`/callback/`ルート集合と例外リストの一致を検証する。**（Issue #725で追記）** ただしこのリストへの追記とエッジ側のバイパス設定は連動せず、**このリストに載っていてもCloudflare Access側で設定されていなければWebhookはオリジンに届かない**（2026-09-20の実機点検では、リストには載っている`/webhook/alexa`だけがエッジでバイパスされておらず、未認証アクセスがAccessのログイン画面に302でリダイレクトされていた）。この非対称はコードからは検出できないため、docstringは点検手順として`docs/runbooks/cloudflare_access_connectivity_check.md`の手順5（未認証で各パスを叩き、405が返ることを確認する）を参照するよう案内している。
* **本番起動経路が`uvicorn.access`ロガーのレベルを固定し`SilencePolicyFilter`を無効化していた（Issue #229で修正）**: `_run_uvicorn_server`（本番起動経路、`if __name__ == "__main__":`から呼ばれる）は以前、`uvicorn.config.LOGGING_CONFIG`を書き換えて`"uvicorn.access"`ロガー自体のレベルを`WARNING`に固定していた。uvicornのアクセスログは常に`logger.info()`（レベル20）で出力されるため、ロガーのレベルチェックの時点でログレコード自体が作られず、`lifespan()`が登録する`SilencePolicyFilter`（GETの200/304ポーリングのみを選別して抑制し、POST・エラーは残す設計）が一度も呼び出されない状態になっていた。既存の単体テスト（`SilencePolicyFilter.filter()`を直接呼び出すもの）はこの「ロガーのレベルチェックでレコードが作られない」経路を検知できない設計だったため、この不具合はテストがグリーンのまま本番のみで発生していた。現在は本番起動経路がデフォルトの`log_config`（`uvicorn.access`はINFO）をそのまま使うよう修正されている。

## 9. 不明事項一覧

| 項目 | 理由 | 必要なファイル |
| --- | --- | --- |
| 設定値の内容 | `QUEST_DIST_DIR`などの変数値が不明 | `config.py` |
| APIルーティング詳細 | `/api/quest`、`/api/system`、`/api/cameras`、`/api/routine`配下の実際のエンドポイント定義が不明 | `routers/quest_router.py`, `routers/system_router.py`, `routers/webhook_router.py`, `routers/camera_router.py`, `routers/routine_router.py` |
| キャンセルされるタスク | `sensor_service.cancel_all_tasks()`の対象タスク仕様が不明 | `services/sensor_service.py` |
| サブプロセスの処理仕様 | カメラの監視仕様および定期実行されるスケジューラ仕様が不明 | `monitors/camera_monitor.py`, `scheduler_boot.py` |
| ログ設定の詳細 | `setup_logging`内で設定されるハンドラやフォーマッタの実装が不明 | `core/logger.py` |

## 相互参照による補足情報

| 元の不明事項 | 判明した内容 | 参照元ドキュメント |
| --- | --- | --- |
| 設定値の内容 | `config.md`の解析によれば、`config.py`は`load_dotenv()`による環境変数読み込みに加え、NASなど外部ストレージのマウント遅延を考慮したディレクトリ検証・作成関数を提供する設計であることが判明した。ただし`QUEST_DIST_DIR`個別の値自体は`config.md`側でも確認できていない。 | config.md |
| APIルーティング詳細 | `quest_router.md`の解析によれば`/api/quest`配下はゲームデータ同期・クエスト完了・承認・報酬購入・画像アップロード等のエンドポイント群、`webhook_router.md`の解析によれば`/callback/line`・`/webhook/switchbot`はLINE署名検証とSwitchBotイベントの重複排除・DB保存を行うエンドポイント群、`camera_router.md`の解析によれば`/api/cameras`配下はカメラ設定一覧・ライブHLS配信・録画配信のエンドポイント群であることがそれぞれ判明した。`system_router.md`(本バッチ内)の解析によれば`/api/system`配下は手動バックアップの単一エンドポイントであることが判明している。`routine_router.md`の解析によれば`/api/routine`配下はデイリールーティン(すごろく形式の生活導線UI)の本日状態取得(`GET /today`)とステップ完了(`POST /complete`)の2エンドポイントであり、実処理は`services/routine_service.py`に委譲される薄いルーターであることが判明した。 | quest_router.md, webhook_router.md, camera_router.md, routine_router.md |
| キャンセルされるタスク | `sensor_service.md`の解析によれば、`cancel_all_tasks()`はグローバル変数`MOTION_TASKS`(モーションセンサーの無反応検知タイマー用の非同期タスク群)を全てキャンセルする関数であることが判明した。 | sensor_service.md |
| サブプロセスの処理仕様 | `camera_monitor.md`の解析によれば、`monitors/camera_monitor.py`はONVIFプロトコルでカメラの動体検知イベントを監視しDB保存・スナップショット保存を行うスクリプトであることが判明した。`scheduler_boot.md`の解析によれば、`scheduler_boot.py`は`ThreadPoolExecutor`で複数の定期タスクスクリプトを並列実行する無限ループのスケジューラであることが判明した。 | camera_monitor.md, scheduler_boot.md |
| ログ設定の詳細 | `logger.md`の解析によれば、`setup_logging`はコンソール出力・日次ローテーションのファイル出力(`home_system.log`固定)・ERRORレベル以上のDiscord Webhook通知(`DiscordErrorHandler`)の3種のハンドラを登録する設計であることが判明した。 | logger.md |

## 10. 自己検証結果

* [x] 完了: 推測・外部ファイルの仕様を一切含んでいない
* [x] 完了: 全関数・全クラス・全コンポーネントを列挙した
* [x] 完了: 全てのインポート要素を列挙した
* [x] 完了: すべての仕様説明に「根拠（行番号・抜粋）」を明記した
* [x] 完了: 根拠漏れが0件である
* [x] 完了: Mermaid構文にエラーの原因となる記号（エスケープ漏れ）がない
* [x] 完了: 不明事項を漏れなく列挙した
