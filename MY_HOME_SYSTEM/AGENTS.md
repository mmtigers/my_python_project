# MY_HOME_SYSTEM 作業するAI向けの指示書

このフォルダを触るときに、ルートの [AGENTS.md](../AGENTS.md) と合わせて読む。どのAIでも同じ。
`core/logger.py`・`core/nas_utils.py`・`core/utils.py` を変えるときは、`DDD/` が直接 import しているので [DDD/AGENTS.md](../DDD/AGENTS.md) も読む。

## コマンド

`MY_HOME_SYSTEM/` から実行する:

```bash
pip install -r requirements.txt -r requirements-dev.txt

# 依存の追加・変更は requirements.in / requirements-dev.in(直接依存のみ)を編集し、
# pip-compile で lock(requirements.txt / requirements-dev.txt)を再生成する(手で編集しない。Issue #647)
pip install pip-tools
pip-compile --strip-extras --no-emit-index-url --output-file requirements.txt requirements.in
pip-compile --strip-extras --no-emit-index-url --output-file requirements-dev.txt requirements-dev.in

# 全テストスイート実行 (pytest.iniの asyncio_mode=auto によりasyncテストも自動実行される)
python -m pytest tests/ -v

# 単一ファイル / 単一テストのみ実行
python -m pytest tests/test_quest_service.py -v
python -m pytest tests/test_quest_service.py::test_something -v

# カバレッジ付き (CIの閾値と同じ)
python -m pytest tests/ --cov=. --cov-report=term-missing --cov-fail-under=84

# Lint (CIでブロックされるのは未定義名・構文エラーのみ。フルレポートは参考情報)
ruff check . --select F821,F822,F823,E9 --target-version py311   # 実機・CIはPython 3.11(MY_HOME_SYSTEM/.python-version)。手元が3.12以降でも、3.11で通らない構文を検知する
ruff check .

# セキュリティスキャン
bandit -r . -x ./tests -lll

# サーバーを直接起動 (開発用)
python unified_server.py   # 0.0.0.0:8000 でバインド
```

テスト実行には以下の環境変数が必要 (CIでは設定済み。ローカルでも設定すること):
```bash
export SQLITE_DB_PATH=":memory:"
export NAS_MOUNT_POINT="./tmp_nas"
export NOTIFICATION_TARGET="none"
```

`tests/conftest.py` は `isolated_db` フィクスチャ（テストごとに新規SQLiteファイルを作成し `init_unified_db.init_db()` でスキーマ初期化、`config.SQLITE_DB_PATH` をmonkeypatch）と `api_client` フィクスチャ（`unified_server.app` に対する `TestClient` で、`lifespan` コンテキストを**実行しない**ため、カメラ監視/スケジューラ等のバックグラウンドサブプロセスがテスト中に一切起動しない）を提供する。新規テストはこれらのフィクスチャを優先して使うこと。`lifespan` そのもの（マイグレーション適用・NASプリウォーム・監視子プロセスの起動/死活監視・シャットダウン処理）を検証したいテストには `lifespan_client_factory`（`with lifespan_client_factory(migration_error=...) as (client, spawned):` の形で使い、`spawned` は `_spawn_child_process` を差し替えた偽の子プロセス。シャットダウン後の `terminate` 等を assert できるよう `with` はテスト側が張る）と、その既定引数版の `api_client_with_lifespan` を使う（Issue #756。実プロセスは起動しない）。これらより古いテストファイルは、各自の `setUp`/`setup_method` 内で `config.SQLITE_DB_PATH` の上書きと `init_unified_db.init_db()` をコピペするパターンを使っているが、挙動を変えるリスクを避けるため、既存ファイルを編集する際はついでにリファクタリングせず、そのファイル内の既存パターンにそのまま従うこと。

日付・時刻に依存するテストは実時刻に任せず `freezegun` の `freeze_time` で固定すること（Issue #658）。タイムゾーン依存は `core/utils` の JST 固定ヘルパー（`get_now_jst`/`get_today_date_str` 等）で解消済みで、TZ を UTC/America/New_York/Pacific/Honolulu/Pacific/Kiritimati に変えても全テストが通ることは確認済みだが、「JST の日付が変わる瞬間」に走ると結果が変わる判定（`tv_lock_monitor` の深夜2時、YouTubeごほうび券の施行日 `YOUTUBE_REWARD_COOLDOWN_ENFORCE_FROM` 等）は残る。境界そのものの回帰テストは `tests/test_jst_day_boundary.py` にある。

`conftest.py` は `config` がロードされる**前**に、import時点でDiscord/LINEのwebhook・トークン系環境変数をすべて空文字にしている。これは、実際の認証情報が入ったローカル `.env` によってテストが本物の通知を発火させてしまった事故が過去にあったため。`notification_service`/`line_service` の経路を通るテストを書く際は、この仕組みを回避しないこと。

## リクエストフローとレイヤリング

`unified_server.py` が唯一のFastAPIエントリーポイント。起動時 (`lifespan`) に未適用のSQLマイグレーションを適用し、その後 `monitors/camera_monitor.py` と `scheduler_boot.py` を（asyncioタスクではなく）**別プロセス**として起動し、30秒ごとに死活監視して予期せず終了していれば再起動する（1時間に5回を超えたらクラッシュループとみなして停止しCRITICALを通知。`restart_dead_children`、Issue #646） — これが `tests/conftest.py` の `api_client` フィクスチャが `lifespan` の実行を一切避けている理由である。実機では `deploy/systemd/home_system.service`（`Type=simple` + `Restart=on-failure`）が `unified_server.py` 本体をフォアグラウンドで管理し、`start_all.sh --prepare` は `ExecStartPre` の前処理（旧プロセス掃除・NAS待機・`.venv`/`dist` 鮮度チェック）のみを担う。ダッシュボードは別プロセスではなく `unified_server.py` 自身が配信する（Issue #829でStreamlit版・専用ユニット `home_dashboard.service` は廃止した）。カメラ3台の常時録画は `nvr-{entrance,garden,parking}.service`（同じく `deploy/systemd/`。ffmpeg が NAS へ10分ごとのMP4を直接書き、RTSP認証情報だけは実機の `/etc/nvr/<カメラ>.env`(600) に置きリポジトリには含めない — Issue #773）が担う。ルーターは薄く作られており、`routers/*.py` はリクエストのパース・検証のみを行い、ロジックは `services/*.py` に委譲し、そこから永続化のために `core/database.py` を呼ぶ。新規エンドポイントを追加する際は、ロジックをルーターに直接書かずこのレイヤリングに従うこと。

新規エンドポイントに関わる独自ミドルウェアが2つある:
- `ip_restriction_middleware` は非プライベートネットワークからのリクエストのうち、状態を変える操作（GET/HEAD/OPTIONS 以外）をログに記録するが（閲覧は記録しない — Issue #1156。ブロックはしない）、`/webhook/switchbot`・`/callback/line`・`/webhook/alexa` は外部からのトラフィックを受け付ける必要があるため無条件に許可している（`allowed_webhook_paths`。このリストは同時に「エッジのCloudflare Access側でバイパス設定が必要なパス」の一覧でもあり、設定漏れがあるとWebhookがサーバーまで届かない — Issue #517。新しい外部Webhookを追加したら必ずここに追記すること。`tests/test_unified_server_app.py` がマウント済みルートとの一致を検証する）。**これは意図的な設計として正式に確定している**（Issue #321・2026-09-03決定）: アプリ層では`Cf-Access-Jwt-Assertion`のJWT検証を行わず（一度PR #80で実装したが2026-08-28の障害でrevert済みで、再実装しない方針を採用）、外部アクセス制御はエッジのCloudflare Accessに委譲する。この設計は、オリジンへの直接到達がCloudflareのIPレンジ経由に限定されていること（ルーター/FW側の設定）を前提とする。
- CORSの許可オリジンは `config.CORS_ORIGINS` の1箇所だけに存在する（環境変数 `ALLOW_ALL_ORIGINS=true` で `["*"]` に上書き可能）。`unified_server.py` 側に別のハードコードされたオリジンリストを追加しないこと — 過去に2つの別々のリストが存在し、片方しか実際には反映されていないというバグがあった。

Family Quest APIの認可設計にも既知の妥協点が1つある: リクエストボディ中の `user_id`/`approver_id` はクライアント入力のまま信頼しており、サーバー側でセッション等から認可を検証していない。これは個人用IoTシステム・単一プロセス・LAN内を信頼境界とする前提のもとで「意思決定によりスコープ外」と合意済みの設計（`docs/reports/CODE_REVIEW_REPORT_ALL.md` Critical#1、2026-09-02棚卸し課題4）であり、追跡はIssue #614で行う。この判断を覆す場合は、LAN外からの到達経路（Cloudflare Access委譲の前提、上記参照）とセットで再検討すること。

ダッシュボード(`/dashboard`)の画面構成・色の意味・判定の置き場所は [docs/dashboard.md](../docs/dashboard.md) にある。**ダッシュボードに関わるファイルを触る前に読む。**

`/quest/{full_path}` と `/camera/{full_path}` のルートは、`family-quest` のSPAビルドを静的ファイルとして配信する。パストラバーサル対策（realpath化したdistディレクトリに対する `os.path.commonpath` チェック）を行い、クライアント側ルーティングのために `index.html` へフォールバックする。

毎晩0時の自動更新は、サーバーの外(cron)の `tools/nightly_update.py` が `POST /api/system/deploy/nightly` を呼び、動作を確かめ、失敗したら元のコミットへ戻す([docs/runbooks/nightly_update.md](../docs/runbooks/nightly_update.md))。判定に `/health`・`/api/quest/data`・`/api/system/post-start-check` を使うため、これらのパスや応答を変えるときは一緒に直す(合わないと、正常な更新まで取り消される)。

## 依存性注入(DI)について

`MY_HOME_SYSTEM/` は意図的にDIコンテナ・FastAPIの `Depends()` を導入していない（Issue #554で採否を検討し、現状維持を採用）。サービス（`services/*.py`）はモジュールレベルのシングルトンとしてインスタンス化され、ルーターはこれを直接importして使う（例: `routers/quest_router.py` の `from services.quest_service import game_system, quest_service, shop_service, user_service, inventory_service`）。設定も `config` モジュールのグローバル定数を各所が直接参照する（`config.UPLOAD_DIR`、`config.CAMERAS` 等）。個人用IoTシステム・単一プロセス・SQLiteという前提では、DIコンテナを導入する利益より複雑化のコストの方が大きいと判断したための意図的な設計であり、欠陥ではない。テストの分離は `tests/conftest.py` の `isolated_db` フィクスチャや、個々のテストによる `config.SQLITE_DB_PATH` 等の直接monkeypatchで行っており、この方式で十分に成立している。新規のルーター・サービスを追加する際も `Depends()` によるDIは導入せず、既存のモジュールレベルシングルトン+直接importのパターンに従うこと。

## データベース

SQLiteのみを使用し、単一ファイル `config.SQLITE_DB_PATH`（デフォルトは `config.py` と同じ場所の `home_system.db`。環境変数 `SQLITE_DB_PATH` で上書き可能で、CIではこれを `:memory:` に設定している。ただし `isolated_db` フィクスチャや既存テストの大半はこの環境変数ではなく `config.SQLITE_DB_PATH` をテストごとの一時ファイルへ直接monkeypatch/再代入している）。読み書きの標準的な方法は `core/database.py` の `get_db_cursor()` コンテキストマネージャで、`sqlite3.OperationalError`（"database is locked"）時のリトライ、WALモード・外部キー制約の設定、例外時のロールバックを行う。新規コードでは生の `sqlite3.connect()` を直接開くのではなく、これ（または単純なINSERT用の `save_log_generic`/`save_log_async`）を使うこと。

**並行制御は「単一プロセス前提」で成立している**（Issue #755 で明文化、#760 で強制）。`quest_users`（`gold`/`exp`/`level`/`medal_count`）の read-modify-write の正しさは、`services/quest/locks.py` の `_get_user_balance_lock`（`threading.Lock`）による**`unified_server` プロセス内の直列化だけ**に依存しており、`BEGIN IMMEDIATE` 等のDBレベルの排他はリポジトリ内の実行コードに存在しない（#544 で入り #547 で撤去。`core/database.py` の接続も `isolation_level` 未指定＝暗黙の deferred `BEGIN`）。したがって次の3つを守ること — いずれも破ると**エラーを出さないまま**ゴールドが消える/増える（ロストアップデート）ため、テストでも運用でも気づけない。

- `uvicorn.run()` に `workers` を渡さない・`gunicorn -w N` に置き換えない（`deploy/systemd/home_system.service` の `ExecStart` も単一プロセス）。
- `unified_server` 以外のプロセス（cronスクリプト、スケジューラのタスク等）から `quest_users` を直接書き換えない。別プロセスからの更新は `reset_game.py` と同じくHTTP API を経由する。
- 例外的に安全なのは `services/quest/shop_service.py` の `UPDATE quest_users SET gold = gold - ? WHERE user_id = ? AND gold >= ?` のような**DBレベルで原子的な条件付きUPDATE**だけ。新しい残高更新を足すならこの形にする。

この前提は `tests/test_single_process_invariant.py`・`.github/scripts/test_systemd_units.py`・`tests/test_balance_lock_cross_path_concurrency.py` の `TestConcurrencyControlDocumentationMatchesCode` が固定している。前提を変えるなら、先に残高更新をDBレベルで原子的な形へ移し、これらのテストとコメントを同時に更新すること。

横断的に使う低レベル処理は `core/` の共通モジュールに集約してある（Issue #661）。新しい経路を足すときは同種の実装を書き起こさずこれらを使うこと: Discord Webhook への送信は `core/discord.py`（分割・リトライ・URLマスク。`core.logger` を import しない制約あり）、監視スクリプトの状態ファイルは `core/state_file.py`（flock + tmp + `os.replace`）、読み取り専用のDB接続は `core/database.py` の `get_ro_connection()`（timeout 30秒）、ONVIF の WSDL 探索は `core/onvif_utils.py`。

スキーマ変更は **`migrations/NNNN_description.sql`**（ゼロ埋め連番、`core/migrations.py` の `apply_pending_migrations()` がファイル名の昇順で適用し、適用済みバージョンは `schema_migrations` テーブルで管理）を経由して行う。`ALTER TABLE ... ADD COLUMN` を先頭に書き、データ移行系の文をその後に続けること — マイグレーションは、既に列が存在するDBに対して再実行されても安全でなければならない（ランナーは "duplicate column"/"already exists" エラーを「既に適用済み」として扱い処理を継続するが、それ以外の `OperationalError` は致命的な失敗として扱う）。**`migrations/` がスキーマの唯一の定義元である**（Issue #330）: 全テーブルのベースラインは `migrations/0000_baseline_schema.sql`（全文 `CREATE TABLE IF NOT EXISTS`）にあり、`init_unified_db.init_db()` はマイグレーション適用と検証だけを行う薄いラッパー、`services/quest_service.py` に残っていたレガシーな実行時「SELECTを試して失敗したらALTER」チェックも退役済みで、このパターンを復活させないこと。新しいテーブルの追加もベースラインの書き換えではなく新しい `NNNN_*.sql` で行う。`MY_HOME_SYSTEM/current_schema.sql` は `python init_unified_db.py --dump-schema` で `migrations/` から生成される参照用ダンプであり、手で編集せず、マイグレーションを追加・変更したPRでは再生成してコミットすること（`tests/test_current_schema_sql.py` が再生成結果との完全一致を検証する）。詳細は `MY_HOME_SYSTEM/migrations/README.md` を参照。

## 設定 (Configuration)

`config.py` は、`.env`（`python-dotenv` 経由）からロードされるモジュールレベル定数の大きな1ファイルに加え、gitignore対象で**アプリの起動に必須ではない**2つのローカルJSONオーバーレイを持つ:
- `devices.json` — カメラ/IoT機器の定義。Pydanticモデル（`CameraConfig`、`DeviceConfig`）で検証される。
- `family_members.local.json` — 各メンバーの表示用データ（年齢等）。プレースホルダーである `FAMILY_SETTINGS["styles"]` 辞書にマージされる。メンバーの**名前**自体は（ローカルオーバーレイに移されず）`config.py` にハードコードされたままになっている。これはLINE Botのメッセージマッチング（`handlers/line_handler.py`）がこれらの実名に対して部分文字列マッチングを行っているためで、ここで名前を変更・削除するとそのロジックが壊れる。

新しい外部連携を追加する際は、既存の番号付きセクション構成（モジュールdocstringの目次を参照）に従って認証情報/URLを `config.py` に追加し、`.env.example` にもプレースホルダーのエントリを追加すること。
