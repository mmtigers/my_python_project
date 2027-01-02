## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `config.py` |
| 解析基準コミット | Issue #657 対応時点(2026-09-16)の master + 本PR |
| 言語 | Python |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [logger.md](./logger.md) - `config.BASE_DIR`, `config.DISCORD_WEBHOOK_ERROR`を参照する呼び出し元
* [database.md](./database.md) / [init_unified_db.md](./init_unified_db.md) - `config.SQLITE_DB_PATH`, `SQLITE_TABLE_*`定数群を参照する呼び出し元
* [notification_service.md](./notification_service.md) - `config.LINE_CHANNEL_ACCESS_TOKEN`, `config.DISCORD_WEBHOOK_*`を参照する呼び出し元
* [webhook_router.md](./webhook_router.md) - `config.SWITCHBOT_WEBHOOK_TOKEN`(SwitchBot Webhook共有シークレット検証)を参照する呼び出し元
* [line_handler.md](./line_handler.md) - `config.AUTHORIZED_LINE_USER_IDS`(認可済みLINEユーザーIDのallowlist)を参照する呼び出し元
* [quest_service.md](./quest_service.md) - `config.TV_UNLOCK_QUEST_IDS`(TVロック解除対象クエストID)、`config.YOUTUBE_REWARD_IDS`(YouTube系ごほうび券の視聴制限対象reward_id)ほかYouTube視聴制限系定数を参照する呼び出し元
* [jp_holidays.md](./jp_holidays.md) - **（祝日対応で追加）** `config.EXTRA_HOLIDAY_DATES`(祝日ではないが休日扱いにしたい日)を参照する呼び出し元
* [sound_manager.md](./sound_manager.md) - `config.SOUND_MAP`, `SOUND_DIR`, `SOUND_PLAYER_CMD`等を参照する呼び出し元
* [smart_timelapse_generator.md](./smart_timelapse_generator.md) - 解像度・しきい値・Webhook URL等の設定値を参照する呼び出し元
* `financial_service.py`（本リポジトリに実体なし。実機デプロイ先にのみ存在すると見られる） - 本ファイルとは対照的に`config`モジュール経由ではなく`os.getenv`を直接使用する設計(個人情報保護のため)

## 2. ファイルの概要

* システム全体の環境変数、定数、ディレクトリパスの定義と初期化を行う。
* 根拠: [環境変数読み込み処理] (行番号: 204 / 抜粋: `SWITCHBOT_API_TOKEN: Optional[str] = os.getenv("SWITCHBOT_API_TOKEN")`)


* BTスピーカー運用の有効/無効を切り替えるフラグ`ENABLE_BLUETOOTH`（既定`False`）を定義する。`False`の間は`post_boot_health_check.py`のSpeakerチェックがBluetooth確認をスキップしサウンドカード確認へフォールバックする。あわせて、Anker SoundCore 2（`tools/connect_speaker.sh`, `tools/keep_alive_anker.sh`と同一デバイス）のMACアドレス`SPEAKER_BLUETOOTH_MAC`（環境変数`SPEAKER_BLUETOOTH_MAC`から読み、未設定時は空文字。Issue #663で実機のMACアドレスがデフォルト値としてコミットされていたのを除去し、個人環境値は`.env`に置く方針にした。空文字の場合`post_boot_health_check.py`の`resolve_target_bluetooth_mac`は`None`を返しBTチェックをスキップする）も同じ「1. 環境・機能フラグ設定」セクションで定義されている。同セクションには Issue #665 で`LOG_LEVEL`（環境変数`LOG_LEVEL`、既定`"INFO"`、大文字化・前後空白除去済み。`core/logger.setup_logging`がロガーのレベルに使い、不正値はlogger側で`INFO`にフォールバックする）も追加された。Issue #665では、`unified_server.security_headers_middleware`が参照する`SECURITY_HEADERS_ENABLED`（環境変数`SECURITY_HEADERS_ENABLED`、既定`true`。`"false"`のときだけ偽になる）と`SECURITY_HEADER_X_FRAME_OPTIONS`（環境変数`SECURITY_HEADER_X_FRAME_OPTIONS`、既定`"SAMEORIGIN"`。空文字にすると`X-Frame-Options`だけ付与しない）も同セクションに追加された。2026-12-03の品質監査で、`unified_server.cross_site_request_guard_middleware`(CSRF対策)の逃げ道として`CROSS_SITE_GUARD_ENABLED`（環境変数`CROSS_SITE_GUARD_ENABLED`、既定`true`。`"false"`のときだけ偽になる）も追加された。Issue #488で、このセクションにあった未参照の`ENV`定数は削除された（現在このセクションは`ENABLE_BLUETOOTH`/`LOG_LEVEL`/`SPEAKER_BLUETOOTH_MAC`/`SECURITY_HEADERS_ENABLED`/`SECURITY_HEADER_X_FRAME_OPTIONS`/`CROSS_SITE_GUARD_ENABLED`の6定数）。
* 根拠: `CROSS_SITE_GUARD_ENABLED: bool = os.getenv("CROSS_SITE_GUARD_ENABLED", "true").strip().lower() != "false"` (行番号: 265)
* 根拠: [「1. 環境・機能フラグ設定」の5定数] (行番号: 240, 246, 249, 253, 259, 263 / 抜粋: "# 1. 環境・機能フラグ設定", "ENABLE_BLUETOOTH: bool = False", "LOG_LEVEL: str = os.getenv(\"LOG_LEVEL\", \"INFO\").strip().upper() or \"INFO\"", "SPEAKER_BLUETOOTH_MAC: str = os.getenv(\"SPEAKER_BLUETOOTH_MAC\", \"\")", "SECURITY_HEADERS_ENABLED: bool = os.getenv(\"SECURITY_HEADERS_ENABLED\", \"true\").strip().lower() != \"false\"", "SECURITY_HEADER_X_FRAME_OPTIONS: str = os.getenv(\"SECURITY_HEADER_X_FRAME_OPTIONS\", \"SAMEORIGIN\").strip()")


* SwitchBot Webhookの共有シークレット検証用トークン(`SWITCHBOT_WEBHOOK_TOKEN`)を環境変数から読み込む(`routers/webhook_router.py`が参照)。**（Issue #648）** 未設定時は同ルーターが HTTP 503 で拒否する(フェイルクローズ)。移行用のオプトイン `ALLOW_UNAUTHENTICATED_SWITCHBOT_WEBHOOK`(環境変数、既定 `false`)を `true` にした場合のみ従来どおり無検証で受け付ける。
* 根拠: [環境変数読み込み処理] (行番号: 224 / 抜粋: `SWITCHBOT_WEBHOOK_TOKEN: Optional[str] = os.getenv("SWITCHBOT_WEBHOOK_TOKEN")`)


* **（2026-09-06 品質監査で修正）** LINE Messaging API呼び出し(reply/push/get_profile等)に渡す(接続, 読み取り)タイムアウト秒のタプル`LINE_API_REQUEST_TIMEOUT`（固定値`(5.0, 15.0)`、環境変数からは読まない）を「2. 認証・API設定」セクションに追加した。コメントによれば、line-bot-sdk v3は`_request_timeout`未指定だとurllib3に`timeout=None`(無期限ブロック)を渡すため、`api.line.me`へのTCPがブラックホール化した場合に`BackgroundTasks`のワーカースレッドが永久に塞がり、anyioのスレッドプール(既定40)が枯渇すると同期`def`の全エンドポイント(`/api/quest/*`等)まで停止する — その対策として追加された定数であり、`handlers/line_handler.py`・`handlers/line_logic.py`・`services/notification_service.py`の各LINE API呼び出しが`_request_timeout=config.LINE_API_REQUEST_TIMEOUT`として参照する（各仕様書参照）。
* 根拠: [定数定義とコメント] (行番号: 213〜219 / 抜粋: "# LINE Messaging API 呼び出し(reply/push/get_profile 等)の (接続, 読み取り) タイムアウト秒。", "LINE_API_REQUEST_TIMEOUT: tuple = (5.0, 15.0)")


* **（Issue #620で追加）** 「2. 認証・API設定」セクションに、認可済みの家族のLINEユーザーID(`event.source.user_id`、`"U"`+32桁hex形式)のallowlist`AUTHORIZED_LINE_USER_IDS`(環境変数`AUTHORIZED_LINE_USER_IDS`、カンマ区切り)を追加した。`handlers/line_handler.py`の`_is_authorized_line_user`が、体調・食事記録の書き込みとAI経由のDB検索をこのallowlistで制限する際に参照する。パース方式は`TV_UNLOCK_QUEST_IDS`等と同様の「カンマ分割してstrip、空要素は除外」だが、`isdigit()`によるフィルタは行わない(LINEユーザーIDは`U`始まりの文字列のため)。未設定(空文字列)の場合は空リストとなり後方互換(検証なし)として扱われる。Issue #648でフェイルクローズ化した`SWITCHBOT_WEBHOOK_TOKEN`とは異なり、こちらはフェイルオープンのままである。
* 根拠: [AUTHORIZED_LINE_USER_IDS定義とコメント] (行番号: 221〜230 / 抜粋: "# Issue #620: LINE公式アカウントを友だち追加すれば誰でもメッセージを送信できてしまうため、", "_authorized_line_user_ids_str: str = os.getenv(\"AUTHORIZED_LINE_USER_IDS\", \"\")", "AUTHORIZED_LINE_USER_IDS: List[str] = [\n    uid.strip() for uid in _authorized_line_user_ids_str.split(\",\") if uid.strip()\n]")


* ロガーの初期化設定を行う。
* 根拠: [ロガー設定処理] (行番号: 38 / 抜粋: `logger = logging.getLogger`)


* NASなどの外部ストレージのマウント遅延を考慮したディレクトリの検証、作成、書き込みテストを行う関数を提供する。
* 根拠: [ストレージ検証関数] (行番号: 40 / 抜粋: `def verify_and_initialize_stora`)


* NAS死活監視(`monitors/nas_monitor.py`)の書き込みテストがタイムアウトした際の再試行回数(`NAS_WRITE_CHECK_RETRIES`、既定3)を定義する。`verify_and_initialize_storage`と同様、autofsのアイドルアンマウント後の再トリガーやNAS本体のディスクスピンアップによる一過性の遅延を、単発のタイムアウトで即座に障害と判定せずExponential Backoffで吸収する目的で追加された。
* 根拠: [NAS & Network設定セクション] (行番号: 321 / 抜粋: `NAS_WRITE_CHECK_RETRIES: int = 3`)


* `Pydantic`を用いてデバイスやカメラの設定スキーマを定義する。
* 根拠: [Pydanticモデル定義] (行番号: 166 / 抜粋: `class CameraConfig(BaseModel):`)


* 外部設定ファイル（`devices.json`）を読み込み、グローバル変数にパース結果を格納する。Issue #488で、それまで存在した`family_events.json`（`IMPORTANT_DATES`用）の読み込み処理は本ファイルから完全に削除された。
* 根拠: [JSON読み込み処理] (行番号: 293〜306 / 抜粋: `with open(DEVICES_JSON_PATH, "r", encoding="utf-8") as f:`)


* `FAMILY_SETTINGS["members"]` の実名キー自体は `handlers/line_handler.py` 等でのメッセージ文字列マッチングに機能的に使用されているためソース上に残しつつ、年齢などの個人情報は Git 管理対象外の `family_members.local.json` が存在すればそこから読み込んでマージする（存在しなくてもプレースホルダーのままアプリは起動できる）。
* 根拠: [家族設定のローカルオーバーライド読み込み] (行番号: 430〜439 / 抜粋: `_family_local_path = os.path.join(os.path.dirname`)


* NVR録画・DBバックアップの保持日数（`RECORDING_RETENTION_DAYS`, `DB_BACKUP_RETENTION_DAYS`）、保持日数を過ぎても種類ごとに残すDBバックアップの最新世代数（`DB_BACKUP_KEEP_LATEST`。既定7、0 で無効。Issue #1155、`nas_monitor.run_retention_cleanup` が参照）、DBバックアップのオフサイト複製先（`DB_BACKUP_OFFSITE_REMOTE`。rclone のリモートパス。空なら無効。2026-09-19 追加、`backup_service._copy_latest_offsite` が参照）、メモリ監視閾値（`MEMORY_ALERT_PERCENT`等）、TVロック機能に関連するクエストID（`TV_UNLOCK_QUEST_IDS`）、Alexaスキル検証用ID（`ALEXA_SKILL_ID`）、ラズパイ監視のフックスクリプトパス（`HEALTH_WATCH_INVESTIGATE_HOOK`）、**SQLite の行の保持期間（`DB_ROW_RETENTION_ENABLED` / `DB_ROW_RETENTION_SENSOR_DAYS` / `DB_ROW_RETENTION_EVENT_DAYS` / `DB_ROW_RETENTION_MAX_ROWS_PER_RUN` / `DB_ROW_RETENTION_BATCH_SIZE` / `DB_ROW_RETENTION_REQUIRE_BACKUP_WITHIN_HOURS`。Issue #733 で追加。`services/db_retention_service.py` が参照し、`DB_ROW_RETENTION_ENABLED` の既定は `false`＝ドライランで1行も削除しない）**など、他の監視・運用系モジュールが参照する多数の設定値・閾値定数も本ファイルに定義されている。なお第7章の他の設定がすべて「ファイル」の保持期間であるのに対し、`DB_ROW_RETENTION_*` だけが「SQLite の行」を対象にしている（`DB_BACKUP_RETENTION_DAYS` は名前に反して DB バックアップ**ファイル**の保持日数であり、行の保持期間ではない）。**（画面タップログで追加）** 画面タップログ(`POST /api/ui-log/events`→`ui_tap_events`)の設定として`UI_TAP_LOG_ENABLED`(環境変数`UI_TAP_LOG_ENABLED`、既定は有効。`false`のときのみ無効＝受信しても保存せず202を返す)と`UI_TAP_LOG_MAX_BATCH`(1リクエストの上限100件の固定値)が追加された(`services/ui_event_service.py`・`models/ui_log.py`が参照)。保持期間は`DB_ROW_RETENTION_EVENT_DAYS`を共有する。根拠: `UI_TAP_LOG_ENABLED: bool = (\n    os.getenv("UI_TAP_LOG_ENABLED", "true").strip().lower() != "false"\n)` (行番号: 574〜576)、`UI_TAP_LOG_MAX_BATCH: int = 100` (行番号: 578)。（Issue #488で、同種の未実装機能だった小児科予約監視の`CLINIC_MONITOR_URL`等はこのグループから削除された）
* 根拠: [保持期間設定セクション] (行番号: 389 / 抜粋: `RECORDING_RETENTION_DAYS: int = _get_int_env(`)


* CORS許可オリジン(`CORS_ORIGINS`)を定義する。以前は`unified_server.py`側にも別のハードコードされたオリジンリストが存在し、実際に使われるのはそちらだけで本ファイルの値は参照されない「死に設定」だったが、こちらに一本化された（`unified_server.py`側は本リストを直接参照するよう変更済み）。リポジトリにハードコードされるのは`localhost`/`127.0.0.1`のVite開発サーバー（5173）、および`_frontend_origin`のみで（**Issue #829**: Streamlit版ダッシュボードの廃止に伴い、そのポート（8501）のエントリは削除された）、LAN内開発サーバーのIPやCloudflare Tunnel公開ドメインのような個人環境値は環境変数`CORS_EXTRA_ORIGINS`（カンマ区切り、前後空白除去、空要素は無視）から`CORS_EXTRA_ORIGINS`リストとして読み込み`CORS_ORIGINS`末尾に展開する（Issue #663。以前は LAN 内開発サーバーのIPと公開ドメインが直書きされていた）。`FRONTEND_URL`（既定値はパス付きのループバック`"http://127.0.0.1:8000/quest"`。**Issue #663 で実環境の LAN IP から変更**した — この URL を使う `post_boot_health_check.py` は `unified_server` と同じホストで動くため、ループバックの方が確実に到達する。LAN 内の他端末を指す値は `.env` の `FRONTEND_URL` で与える）を`CORS_ORIGINS`へ追加する際は、`urlparse`で`scheme://netloc`部分のみを取り出した`_frontend_origin`を使う（Issue #112の修正。ブラウザが送信する`Origin`ヘッダーはscheme://host[:port]のみでパスを含まないため、Starletteの`CORSMiddleware`の完全一致比較ではパス付きの値が永久に一致しない「死にエントリ」になっていた）。`FRONTEND_URL`自体は`post_boot_health_check.py`等が実際にHTTPリクエストを送る完全なURLとして使われているため、パスを保持したまま変更していない。
* 根拠: [CORS許可オリジン定義] (行番号: 337〜344 / 抜粋: `CORS_ORIGINS: List[str] = [`)
* 根拠: [_frontend_originの算出(Issue #112)] (行番号: 326, 332 / 抜粋: `FRONTEND_URL: str = os.getenv("FRONTEND_URL", "http://127.0.0.1:8000/quest")`, `_frontend_origin = "{0.scheme}://{0.netloc}".format(urlparse(FRONTEND_URL))`)


* `reset_game.py`が管理者向けリセットAPI(`POST /api/quest/admin/reset_user`)を呼び出す際のサーバーのベースURL(`RESET_GAME_API_BASE_URL`、既定値`"http://127.0.0.1:8000"`)を定義する(Issue #547)。`reset_game.py`は`unified_server`と同じホストで実行される対話スクリプトという前提のため既定値はループバックアドレスとしており、LAN内の他端末からのアクセスを想定したホストIP指定である`FRONTEND_URL`とは用途が異なるためこの用途には流用しない、という趣旨のコメントが付されている。
* 根拠: [RESET_GAME_API_BASE_URL定義とコメント] (行番号: 499〜503 / 抜粋: "# Issue #547: reset_game.py が管理者向けリセットAPI(POST /api/quest/admin/reset_user)を\n# 呼び出す際のサーバーのベースURL。reset_game.pyはunified_serverと同じホストで実行される\n# 前提の対話スクリプトのため、既定値はループバックアドレスとする(FRONTEND_URLはLAN内の\n# 他端末からのアクセスを想定したホストのIP指定のため、この用途には流用しない)。\nRESET_GAME_API_BASE_URL: str = os.getenv(\"RESET_GAME_API_BASE_URL\", \"http://127.0.0.1:8000\")")

* **（Issue #738 / AUDIT-008 で追加）** 同じ箇所に、`monitors/routine_deadline_job.py`(スケジューラの定期タスク)がルーティンの締切処理API(`POST /api/routine/deadlines/process`)を呼ぶ際の`ROUTINE_DEADLINE_API_BASE_URL`(既定`"http://127.0.0.1:8000"`)と`ROUTINE_DEADLINE_API_TIMEOUT_SEC`(既定30秒)が加わった。既定がループバックなのは`RESET_GAME_API_BASE_URL`・`HEALTH_WATCH_PROBE_BASE_URL`と同じ理由(スケジューラはunified_serverと同じホストで動く)で、コメントにもその旨が明記されている。
* 根拠: [ROUTINE_DEADLINE_API_BASE_URL定義とコメント] (行番号: 505 / 抜粋: "# Issue #738 (AUDIT-008): monitors/routine_deadline_job.py(スケジューラの定期タスク)が\nROUTINE_DEADLINE_API_BASE_URL: str = os.getenv(\"ROUTINE_DEADLINE_API_BASE_URL\", \"http://127.0.0.1:8000\")\nROUTINE_DEADLINE_API_TIMEOUT_SEC: int = _get_int_env(\"ROUTINE_DEADLINE_API_TIMEOUT_SEC\", 30)")


* クエスト機能のファイルアップロード(`/api/quest/upload`)におけるアップロード可能な最大ファイルサイズ(MB単位、環境変数で上書き可、既定5MB)を定義する。M15/Issue #325対応で、フロントエンド(`family-quest/src/components/ui/AvatarUploader.tsx`の`MAX_AVATAR_SIZE_BYTES`)の5MBと揃えられた(以前は既定10MBでフロントと不一致だった)。
* 根拠: [アップロード上限設定] (行番号: 354 / 抜粋: `UPLOAD_MAX_FILE_SIZE_MB: int = `)


* タイムラプス動画生成(`monitors/smart_timelapse_generator.py`)が`getattr(config, "TIMELAPSE_...", デフォルト値)`の形で参照する解像度・背景差分検出パラメータ・エンコード設定等の定数群を定義する。以前は対応する定数が本ファイルに存在せず、常にハードコードされたデフォルト値へフォールバックしていた。（Issue #498: `monitors/scheduled_timelapse.py`は実在しないファイルへの言及だったため削除）Issue #488で、既に削除済みだった`monitors/timelapse_runner.py`/`monitors/timelapse_generator.py`(Issue #485で削除)の残置設定だった`TIMELAPSE_CAMERAS`(監視対象カメラフォルダ)・`TIMELAPSE_SCHEDULES`(実行スケジュール)・`TIMELAPSE_FPS`/`TIMELAPSE_BITRATE`/`TIMELAPSE_MAXRATE`/`TIMELAPSE_SEGMENT_TIME`(エンコード設定)がこのセクションから削除され、`monitors/smart_timelapse_generator.py`が現在も参照する定数群のみが残った。
* 根拠: [タイムラプス生成設定] (行番号: 362 / 抜粋: `# タイムラプス生成設定`)


* 「12. ラズパイ監視(health_watch)設定」セクション(Issue #339)で、層2(異常検知時のClaude自動調査)のフックスクリプト絶対パス`HEALTH_WATCH_INVESTIGATE_HOOK`（環境変数、既定は未設定=`None`）を定義する。設定すると`monitors/health_watch.py`が異常検知時(通知抑制の内側)にこのスクリプトを異常サマリつきでfire-and-forget起動し、未設定なら層1の検知・通知のみで従来と同一挙動になる、というコメントが付されている。想定値は`MY_HOME_SYSTEM/scripts/claude_investigate.sh`で、実機セットアップ完了までは未設定のままにする旨も明記されている。（Issue #488でモジュールdocstring目次の番号が旧19番から12番へ振り直された）
* 根拠: [HEALTH_WATCH_INVESTIGATE_HOOK定義とコメント] (行番号: 476〜486 / 抜粋: "# ==========================================\n# 12. ラズパイ監視(health_watch)設定\n# ==========================================\n# Issue #339: 層2(異常検知時のClaude自動調査)のフックスクリプトの絶対パス。", "HEALTH_WATCH_INVESTIGATE_HOOK: Optional[str] = os.getenv(\"HEALTH_WATCH_INVESTIGATE_HOOK\")")
* **（Issue #735 / AUDIT-005 で追加）** 同セクションに、`monitors/health_watch.py`のチェック2（HTTPプローブ）が叩く先とタイムアウトを定義する3定数が加わった。`HEALTH_WATCH_PROBE_BASE_URL`（既定 `http://127.0.0.1:8000`）、`HEALTH_WATCH_PROBE_TIMEOUT_SEC`（既定10秒。DBを触らない`/health`用）、`HEALTH_WATCH_PROBE_DB_TIMEOUT_SEC`（既定20秒。DBまで到達する`/api/quest/data`用）。既定がループバックなのは`RESET_GAME_API_BASE_URL`と同じ理由で、`health_watch`はサーバーと同じホストのcronで動くためであり、`.env`でLAN内のホスト指定へ上書きされうる`FRONTEND_URL`は流用しない旨がコメントに明記されている。
* 根拠: [HEALTH_WATCH_PROBE_*定義とコメント] (行番号: 559〜567 / 抜粋: "HEALTH_WATCH_PROBE_BASE_URL: str = os.getenv(\"HEALTH_WATCH_PROBE_BASE_URL\", \"http://127.0.0.1:8000\")", "HEALTH_WATCH_PROBE_TIMEOUT_SEC: int = _get_int_env(\"HEALTH_WATCH_PROBE_TIMEOUT_SEC\", 10)")
* **（Issue #775 で追加）** 同セクションに、層3(外部デッドマンスイッチ)向けの`HEALTH_WATCH_DEADMAN_PING_URL`（既定は空文字＝未設定。設定するとhealthchecks.io等の外部サービスのping URLとして扱われる）と`HEALTH_WATCH_DEADMAN_PING_TIMEOUT_SEC`（既定10秒）が加わった。`monitors/health_watch.py`の`run_checks`が完走するたびに`_ping_deadman_switch`がこのURLへハートビートを送り、未設定なら送信しない旨がコメントに明記されている。
* 根拠: [HEALTH_WATCH_DEADMAN_PING_*定義] (行番号: 773〜774 / 抜粋: "HEALTH_WATCH_DEADMAN_PING_URL: str = os.getenv(\"HEALTH_WATCH_DEADMAN_PING_URL\", \"\")\nHEALTH_WATCH_DEADMAN_PING_TIMEOUT_SEC: int = _get_int_env(\"HEALTH_WATCH_DEADMAN_PING_TIMEOUT_SEC\", 10)")


* 「13. NASパスの遅延解決 (Issue #330 PR-B)」セクション(Issue #488でモジュールdocstring目次の番号が旧20番から13番へ振り直された)で、NAS上のパス定数(`ASSETS_DIR`とその派生`SOUND_DIR`のみ)をPEP 562のモジュール`__getattr__`により**初回アクセス時に解決してモジュール属性へキャッシュ**する。以前はimport時に`ensure_safe_path_with_backoff`(書き込みテスト+Exponential Backoff、最悪 約31秒/パス)を実行しており、NAS障害・マウント遅延時にconfigをimportするだけのテスト・CLIツール・cronスクリプトまでブロックしていた。Issue #488で、未実装の給与PDF機能・小児科予約監視機能が削除されたことに伴い、`__getattr__`が扱っていた`TMP_VIDEO_DIR`分岐(旧・タイムラプス機能の残置設定)、および派生パス辞書`_ASSETS_DERIVED_PATHS`が保持していた`SALARY_IMAGE_DIR`/`CLINIC_HTML_DIR`/`CLINIC_STATS_CSV`/`CLINIC_GRAPH_PATH`は削除され、`_ASSETS_DERIVED_PATHS`は`{"SOUND_DIR": "sounds"}`の1エントリのみとなった。同様に、`ASSETS_DIR`配下で自動作成するサブディレクトリのリスト`_ASSETS_SUBDIRS_TO_CREATE`も(旧`["salary_images", "clinic_html"]`から)空リスト`[]`になった。`prewarm_nas_paths()`が解決する名前のタプルからも`TMP_VIDEO_DIR`が外れ、現在は`("ASSETS_DIR", *_ASSETS_DERIVED_PATHS)`のみとなっている。サーバー起動時は`unified_server.py`のlifespanが`prewarm_nas_paths()`を呼び、遅延化前と同じく起動時点で検証を済ませる。利用側の書き方(`config.ASSETS_DIR`等)は不変で、未知の属性名は従来どおり`AttributeError`を送出する。 **（Issue #664 で追加）** `LOG_DIR`(`BASE_DIR/logs`)も同じ仕組みへ移した。NAS依存ではないローカルパスだが、同じ`ensure_safe_path_with_backoff`をimport時に呼んでいたため、ディスクフル・権限異常時にはconfigをimportするだけで最大約31秒ブロックしうる取り残しだった(Issue #330 PR-B で`ASSETS_DIR`を遅延化した際に見落とされていた)。解決先のパスは`_PREFERRED_LOG_DIR`定数として残り、`prewarm_nas_paths()`が解決する名前のタプルも`("ASSETS_DIR", "LOG_DIR", *_ASSETS_DERIVED_PATHS)`になっている。`core/logger.py`は`getattr(config, "LOG_DIR", None)`で参照しており、遅延解決でも実パスが返る。
* 根拠: [遅延解決セクション] (行番号: 488〜553 / 抜粋: "# 13. NASパスの遅延解決 (Issue #330 PR-B)", "_ASSETS_SUBDIRS_TO_CREATE: List[str] = []", "_ASSETS_DERIVED_PATHS: Dict[str, str] = {\n    \"SOUND_DIR\": \"sounds\",\n}", "def __getattr__(name: str) -> str:", "def prewarm_nas_paths() -> None:\n    ...\n    for name in (\"ASSETS_DIR\", *_ASSETS_DERIVED_PATHS):")


* 「14. Family Quest: YouTubeごほうび券の視聴制限設定」セクション(Issue #488でモジュールdocstring目次の番号が旧21番から14番へ振り直された。見出しは当初「YouTubeごほうび券クールダウン設定」だったが、日次上限の追加に伴い「視聴制限設定」へ改称された)で、Family Questの子ども向けYouTube系ごほうび券について、連続視聴による目の負担を防ぐための制限対象reward_idを`YOUTUBE_REWARD_IDS`(環境変数`YOUTUBE_REWARD_IDS`、カンマ区切りの整数、未設定時は既定値`"10,11,12"`)として定義する。パース方式は「10. TVロック機能設定」の`TV_UNLOCK_QUEST_IDS`と同じ(`isdigit()`を満たす要素のみ`int`化してリスト化、パース例外は`logger.warning`のみで握りつぶす)。`services/quest_service.py`の`InventoryService.use_item`/`get_user_inventory`が参照する。
* 根拠: [Family Quest: YouTubeごほうび券の視聴制限設定セクション] (行番号: 726〜740 / 抜粋: "# 14. Family Quest: YouTubeごほうび券の視聴制限設定", "_youtube_reward_ids_str: str = os.getenv(\"YOUTUBE_REWARD_IDS\", \"10,11,12\")", "YOUTUBE_REWARD_IDS: List[int] = []")
* 同セクションに、クールダウンを実際に強制し始める日を表す`YOUTUBE_REWARD_COOLDOWN_ENFORCE_FROM`(環境変数`YOUTUBE_REWARD_COOLDOWN_ENFORCE_FROM`、`YYYY-MM-DD`形式、既定値`"2026-09-12"`、`datetime.date`型)を追加した。いきなり制限がかかると子どもが困惑するため、この日を迎えるまでは`InventoryService.use_item`が実際には使用を拒否せず、family-quest側に予告バナーのみを表示する猶予期間を設ける目的。パース失敗時は`logger.warning`を出したうえで`date(2000, 1, 1)`(=常に施行済み扱い、安全側の即時強制)にフォールバックする。
* 根拠: [YOUTUBE_REWARD_COOLDOWN_ENFORCE_FROM定義] (行番号: 875 / 抜粋: "from datetime import date as _date\n_youtube_cooldown_enforce_from_str: str = os.getenv(\"YOUTUBE_REWARD_COOLDOWN_ENFORCE_FROM\", \"2026-09-12\")\ntry:\n    YOUTUBE_REWARD_COOLDOWN_ENFORCE_FROM: _date = _date.fromisoformat(_youtube_cooldown_enforce_from_str)\nexcept Exception as e:\n    logger.warning(...)\n    YOUTUBE_REWARD_COOLDOWN_ENFORCE_FROM = _date(2000, 1, 1)")
* 同セクションに、券1枚あたりの視聴分数の対応表`YOUTUBE_REWARD_DURATION_MINUTES`(環境変数`YOUTUBE_REWARD_DURATION_MINUTES`、`"reward_id:分数"`のカンマ区切り、既定値`"10:10,11:30,12:60"`、`dict[int, int]`型)を追加した。コメントによれば用途は2つあり、(1)クールダウンの起点補正(クールダウンは券を使った瞬間`used_at`からの経過で計算されるため、視聴時間より短いクールダウンだと長い券ほど休憩が実質ゼロになる。券の長さ + 休憩時間を待ち時間にすることで「見終わってから休憩」が成立する)、(2)1日の合計視聴分数の集計、である。`"reward_id:分数"`の両側が`isdigit()`を満たす要素のみ辞書へ登録し、満たさない要素は`logger.warning`を出して無視する。ここに無い`reward_id`は長さ0分として扱われる。
* 根拠: [YOUTUBE_REWARD_DURATION_MINUTES定義] (行番号: 757〜786 / 抜粋: "_youtube_reward_durations_str: str = os.getenv(\"YOUTUBE_REWARD_DURATION_MINUTES\", \"10:10,11:30,12:60\")", "YOUTUBE_REWARD_DURATION_MINUTES: dict[int, int] = {}")
* 同セクションに、1日に使えるYouTube系ごほうび券の合計分数の上限`YOUTUBE_DAILY_LIMIT_MINUTES_WEEKDAY`(既定60)・`YOUTUBE_DAILY_LIMIT_MINUTES_HOLIDAY`(既定90)を`_get_int_env`経由で追加した。コメントによれば「クールダウン(間隔)だけでは『合計何分見たか』は縛れず、ゴールドが続く限り15分おきに何枚でも使えてしまうため、総量はこちらで制限する」もので、JSTの日付が変わるとリセットされる。`0`以下を設定すると「上限なし」になる。**（祝日対応で変更）** どちらを使うかを決める判定は`services/quest/locks.py`側にあり、`HOLIDAY`側は土日だけでなく国民の祝日と下記`EXTRA_HOLIDAY_DATES`にも適用される(判定の実体は[jp_holidays.md](./jp_holidays.md)の`is_offday`)。
* 根拠: [YOUTUBE_DAILY_LIMIT_MINUTES_*定義] (行番号: 788〜793 / 抜粋: "YOUTUBE_DAILY_LIMIT_MINUTES_WEEKDAY: int = _get_int_env(\"YOUTUBE_DAILY_LIMIT_MINUTES_WEEKDAY\", 60)", "YOUTUBE_DAILY_LIMIT_MINUTES_HOLIDAY: int = _get_int_env(\"YOUTUBE_DAILY_LIMIT_MINUTES_HOLIDAY\", 90)")
* 同セクションに、日次上限を実際に強制し始める日`YOUTUBE_DAILY_LIMIT_ENFORCE_FROM`(環境変数`YOUTUBE_DAILY_LIMIT_ENFORCE_FROM`、`YYYY-MM-DD`形式、既定値`"2026-09-24"`、`datetime.date`型)を追加した。`YOUTUBE_REWARD_COOLDOWN_ENFORCE_FROM`と同じ猶予期間の仕組みだが、コメントによれば施行日は**クールダウンとは別管理**である(判定は`services/quest/locks.py`の`_is_youtube_daily_limit_enforced`)。パース失敗時は`logger.warning`を出したうえで`date(2000, 1, 1)`(=即時強制、安全側)にフォールバックする。捕捉する例外は`ValueError`のみで、コメントによれば「`_date.fromisoformat`が不正な日付文字列に対して送出するのはこれであり、それ以外の例外(実装の誤り)まで握り潰さないため」。すぐ上の`YOUTUBE_REWARD_COOLDOWN_ENFORCE_FROM`が`Exception`を捕捉しているのは先に書かれたコードの名残で、意図的な差ではない旨も同コメントに明記されている。既定値は当初(この機能を追加した日(2026-09-20)の1週間後=)`"2026-09-27"`だったが、2026-09-23の要件確認により翌日の`"2026-09-24"`へ前倒しされた。
* 根拠: [YOUTUBE_DAILY_LIMIT_ENFORCE_FROM定義] (行番号: 797〜813 / 抜粋: "_youtube_daily_limit_enforce_from_str: str = os.getenv(\"YOUTUBE_DAILY_LIMIT_ENFORCE_FROM\", \"2026-09-24\")", "    YOUTUBE_DAILY_LIMIT_ENFORCE_FROM: _date = _date.fromisoformat(_youtube_daily_limit_enforce_from_str)", "except ValueError as e:")
* 同セクションに、日次上限を「使い切ったあとに、追加でプリントをやれば延長できる」ようにするための設定3つを追加した。`YOUTUBE_EXTENSION_QUEST_IDS`(環境変数、カンマ区切りの整数、既定値`"31,307"`、`list[int]`型)は延長の対象になるクエストの`quest_master.quest_id`で、コメントによれば既定値は`quest_data.py`の「プリント」(31/智矢)と「なぞり書きプリント」(307/娘)、いずれも`type='infinite'`(1日に何度でも報告できる)である。`YOUTUBE_EXTENSION_MINUTES_PER_QUEST`(**2026-09-23 要件変更で既定30→既定10**)はプリント1枚あたりの延長分数、`YOUTUBE_EXTENSION_MAX_PER_DAY`(既定2)は1日に延長できる回数の上限で、コメントは回数に上限を設ける理由を「プリントを大量に出せば無制限に見られる状態にしないため」と記している。いずれも空文字・`0`以下にすると延長機能が無効になる。
* 根拠: [YOUTUBE_EXTENSION_*定義] (行番号: 814〜840 / 抜粋: "# 日次上限を「使い切ったあとに、追加でプリントをやれば延長できる」ようにするための設定。", "_youtube_extension_quest_ids_str: str = os.getenv(\"YOUTUBE_EXTENSION_QUEST_IDS\", \"31,307\")", "YOUTUBE_EXTENSION_MINUTES_PER_QUEST: int = _get_int_env(\"YOUTUBE_EXTENSION_MINUTES_PER_QUEST\", 10)", "YOUTUBE_EXTENSION_MAX_PER_DAY: int = _get_int_env(\"YOUTUBE_EXTENSION_MAX_PER_DAY\", 2)")
* **（Issue報告、2026-09-24で追加）** 同セクションに、涼花が平日8:50にYouTube系ごほうび券を使えなかった不具合の修正として2定数を追加した。1つは`YOUTUBE_HOME_CARE_USER_IDS`(`set[str]`型、既定`{"daughter"}`、環境変数なし固定値)で、コメントによれば涼花は今年度自宅保育(登校しない)のため、`is_user_currently_in_free_time`(登校/下校を前提とした`routine_data.py`のルーティンフローの自由時間判定)をこのユーザーIDに適用すると、平日07:50(登校の締切)〜14:00(下校の開始)の間ずっと「自由時間ではない」扱いに固定され券が一律使えなくなっていた(登校前提の設計と登校しない実態のミスマッチ)ため、ここに含まれるユーザーにはそのゲート自体を適用しない(`services/quest/inventory_service.py`の`_is_user_in_youtube_free_time`が判定)。もう1つは`YOUTUBE_NAP_BLOCK_START`/`YOUTUBE_NAP_BLOCK_END`(環境変数`YOUTUBE_NAP_BLOCK_START`/`YOUTUBE_NAP_BLOCK_END`、`"HH:MM"`形式、既定値`"13:30"`/`"15:00"`、`datetime.time`型)で、お昼寝の時間帯を表す。この間は涼花・智矢とも常にYouTube系ごほうび券を使えず、自由時間ゲート・自宅保育の適用除外とは別軸でルーティンフローの状態に関わらず常に適用される。環境変数の読み込みは`os.getenv(name, "").strip() or デフォルト値`という形で、未設定・空文字のいずれも`_get_int_env`と同じくデフォルト値へフォールバックする(**Claude Code Reviewの指摘、PR #855で追加**: 当初`os.getenv(name, default)`のみだったため、`.env.example`の空文字プレースホルダーをそのまま`.env`へコピーするとデフォルトへフォールバックせず`fromisoformat("")`が`ValueError`になり、お昼寝ブロックが意図せず無効化されていた)。それでもパースに失敗する値(空文字・未設定以外の不正な文字列)が渡された場合は`logger.warning`を出したうえで開始・終了とも`_time_of_day(0, 0)`にフォールバックし、範囲が空(常に偽)になって実質無効化される。捕捉する例外は`ValueError`のみ。 **（2026-10-31 要件変更）** お昼寝ブロックは休日(土日・祝日・家の休み)には適用しない(判定は`inventory_service._is_within_youtube_nap_block`)。
* 根拠: [YOUTUBE_HOME_CARE_USER_IDS定義とコメント] (行番号: 854〜862 / 抜粋: "# 涼花は今年度は自宅保育(登校しない)のため、is_user_currently_in_free_time", "YOUTUBE_HOME_CARE_USER_IDS: set[str] = {\"daughter\"}")、[YOUTUBE_NAP_BLOCK_START/END定義] (行番号: 864〜881 / 抜粋: "_youtube_nap_block_start_str: str = os.getenv(\"YOUTUBE_NAP_BLOCK_START\", \"\").strip() or \"13:30\"", "    YOUTUBE_NAP_BLOCK_START: _time_of_day = _time_of_day.fromisoformat(_youtube_nap_block_start_str)", "except ValueError as e:", "    YOUTUBE_NAP_BLOCK_START = _time_of_day(0, 0)")


* **（Issue #663で追加）** 「15. 週次レポート設定」セクションを新設し、`weekly_analyze_report.py`が電力量(kWh)から電気代を概算する単価`ELEC_PRICE_PER_KWH`(環境変数`ELEC_PRICE_PER_KWH`、`_get_int_env`経由、既定31)を定義する。以前は`weekly_analyze_report.py`に`DEFAULT_ELEC_PRICE_PER_KWH = 31`として直書きされており、コメント自身が「本来はconfig.pyまたは.envから読み込むべき値」と書いていた。電気料金は地域・契約で変わる個人環境値のため`.env`へ寄せる。
* 根拠: [週次レポート設定セクション] (行番号: 655〜661 / 抜粋: "# 15. 週次レポート設定", "ELEC_PRICE_PER_KWH: int = _get_int_env(\"ELEC_PRICE_PER_KWH\", 31)")


* **（Issue #829で全面改訂）** 「16. ダッシュボード公開設定」セクション（見出しは当初「ダッシュボード(Streamlit)公開設定」だったが、Streamlit版廃止に伴い改称された。モジュールdocstringの目次も Issue #951 で同じ表記に揃えた）を持つ。以前はStreamlit製の「詳細表示」(`dashboard.py`)を`unified_server.py`がリバースプロキシする設計で、そのための4定数（`DASHBOARD_PROXY_ENABLED`/`DASHBOARD_INTERNAL_URL`/`DASHBOARD_BASE_PATH`/`DASHBOARD_PROXY_TIMEOUT_SEC`）を持っていたが、Streamlit版は廃止され、ダッシュボードは`routers/dashboard_router.py`がこのサーバー自身の中でHTMLを直接組み立てて返す(かんたん表示のみ。詳細表示・表示モード切替UIは廃止)ため、外部プロセスへの中継自体が無くなった。これに伴い定数も次の3つに置き換わった。
    * `DASHBOARD_ENABLED`（`DASHBOARD_PROXY_ENABLED`から改名。環境変数 `DASHBOARD_ENABLED`、既定 `true`。`"false"` 以外はすべて真）— `unified_server.py` が `routers/dashboard_router.py` をincludeするかどうかの分岐。
    * `DASHBOARD_BASE_PATH`（環境変数 `DASHBOARD_BASE_PATH`、既定 `"dashboard"`）— 先頭に `/` を付け、前後のスラッシュを落として `"/dashboard"` 形式へ正規化する。中継先を指定する`DASHBOARD_INTERNAL_URL`と中継タイムアウトの`DASHBOARD_PROXY_TIMEOUT_SEC`は、中継自体が無くなったため削除された。
    * `ASA_NOTE_URL`（環境変数 `ASA_NOTE_URL`、既定 `"https://asa-note.vercel.app/"`）— ホーム画面のリンクカードから開く外部サービス(あさノート)のURL。**(変更)** 旧既定 `go-to-school-one.vercel.app` から現行URLへ修正した。
    * `ELECTRICITY_YEN_PER_KWH`（環境変数 `ELECTRICITY_YEN_PER_KWH`、既定 `31.0`）— **(新機能)** 電気代の概算に使う単価(円/kWh)。契約プラン・時間帯別料金・燃料費調整は考慮しない固定値。`_get_float_env`で読み、数値でない値・有限でない値(nan/inf)は警告ログを出して既定値にする。
    * `WEATHER_LOCATION_NAME`（既定 `"伊丹"`）・`WEATHER_LATITUDE`（既定 `34.78`）・`WEATHER_LONGITUDE`（既定 `135.40`）— **(新機能)** 電気代と気温の分析用に、`monitors/weather_monitor.py`が Open-Meteo から日次の気温を取得する地点と、`weather_history`へ書き込む地点名。
* `YORU_NOTE_URL`（環境変数 `YORU_NOTE_URL`、既定 `"https://yorunote-mm.vercel.app/"`）— **(新機能)** 同じくリンクカードから開くよるノートのURL。ダッシュボード内に機能・表示は持たず、リンクのみを置く方針で追加された。
  セクション冒頭のコメントには、外部からのアクセス制御は他のパスと同じくエッジのCloudflare Accessに委譲すること(Issue #321・2026-09-03決定)、そして**このパスを Cloudflare Access のバイパス対象に設定してはならない**（`allowed_webhook_paths` とは逆で、バイパスすると無認証で外部公開される）ことが明記されている。
* 根拠: [ダッシュボード公開設定セクション] (行番号: 1016 / 抜粋: "# 16. ダッシュボード公開設定")、`DASHBOARD_ENABLED`/`DASHBOARD_BASE_PATH`/`ASA_NOTE_URL`定義 (行番号: 1029, 1031, 1042 / 抜粋: "DASHBOARD_ENABLED: bool = os.getenv(\"DASHBOARD_ENABLED\", \"true\").strip().lower() != \"false\"", "DASHBOARD_BASE_PATH: str = \"/\" + os.getenv(\"DASHBOARD_BASE_PATH\", \"dashboard\").strip().strip(\"/\")", "ASA_NOTE_URL: str = os.getenv(\"ASA_NOTE_URL\", \"https://asa-note.vercel.app/\")")、バイパス禁止の注意書き (行番号: 1025 / 抜粋: "# 重要: このパスは `unified_server.py` の `allowed_webhook_paths` とは逆で、")


* **（祝日対応で追加）** 「17. 祝日・休日判定設定」セクションを新設し、`EXTRA_HOLIDAY_DATES`(環境変数`EXTRA_HOLIDAY_DATES`、`YYYY-MM-DD`のカンマ区切り、既定は空、`frozenset`型)を定義する。セクション冒頭のコメントによれば、「国民の祝日」そのものは`core/jp_holidays.py`がローカル計算で判定する(外部の暦ライブラリは入れない)ため設定不要で、ここで設定するのは祝日ではないが家庭の運用上は休日として扱いたい日(年末年始・お盆・学校の振替休業日・家族旅行など)である。ここに入れた日は、すごろく(ルーティン)・デイリークエストの曜日判定・YouTubeごほうび券の日次上限のすべてで土日や祝日と同じ扱いになる。`_date.fromisoformat`で解釈できない要素は`logger.warning`を出して無視する(設定ミスでconfig全体のロードを落とさないため)。モジュールdocstringの目次にも「17. 祝日・休日判定設定」が追加された。
* **（冬休み対応で追加）** `SCHOOL_BREAK_PERIODS`(`(初日, 最終日)`のタプル)に書いた学校の長期休みも、環境変数の日付と合わせて`EXTRA_HOLIDAY_DATES`に入る。実機の`.env`を編集できないときでもデプロイだけで反映できるようにするためのもの。
* 根拠: [長期休みの定義] (行番号: 1072 / 抜粋: "SCHOOL_BREAK_PERIODS: tuple[tuple[_date, _date], ...] = (")
* **（2026-12-30で追加）** `SCHOOL_BREAK_WORKING_USER_IDS`は、学校の長期休みでも仕事がある人（パパ）。`core.jp_holidays.is_offday(d, user_id)`が参照し、長期休みを休日に数えない。
* 根拠: [定義] (行番号: 1077 / 抜粋: "SCHOOL_BREAK_WORKING_USER_IDS: frozenset[str] = frozenset({"dad"})")
* 根拠: [祝日・休日判定設定セクション] (行番号: 874〜899 / 抜粋: "# 17. 祝日・休日判定設定", "_extra_holiday_dates_str: str = os.getenv(\"EXTRA_HOLIDAY_DATES\", \"\")", "EXTRA_HOLIDAY_DATES: frozenset = frozenset(_extra_holiday_dates)")、[目次] (行番号: 22 / 抜粋: "    17. 祝日・休日判定設定")


* 「11. Alexaスキル設定」セクション(Issue #488でモジュールdocstring目次の番号が旧18番から11番へ振り直された)で、`routers/alexa_router.py`経由のリクエスト検証に使う`ALEXA_SKILL_ID`（Alexa Developer Consoleで発行される`"amzn1.ask.skill.xxxx"`形式のID）を定義する。設定されていれば`ask-sdk-core`がリクエストの`context.System.application.applicationId`との一致を検証し他人のスキルからのリクエストを拒否するが、未設定でも動作する（署名検証のみになる）後方互換設計であることがコメントに明記されている。
* 根拠: [ALEXA_SKILL_ID定義とコメント] (行番号: 686〜693 / 抜粋: "# ==========================================\n# 11. Alexaスキル設定\n# ==========================================\n# Alexa Developer Consoleでスキルを作成すると発行される \"amzn1.ask.skill.xxxx\" 形式のID。\n# 設定すると、routers/alexa_router.py 経由のリクエストの context.System.application.applicationId\n# がこの値と一致するかを ask-sdk-core が検証し、他人のスキルからのリクエストを拒否する。\n# 未設定でも動作するが(署名検証だけになる)、本番では設定を強く推奨。\nALEXA_SKILL_ID: Optional[str] = os.getenv(\"ALEXA_SKILL_ID\")")



## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `os` | 標準ライブラリ | 環境変数取得、パス結合、ディレクトリ作成等のOS操作 | 根拠: `import os` (行番号: 21 / 抜粋: `import os`) |
| `time` | 標準ライブラリ | `verify_and_initialize_storage`のプロセス固有の書き込みテストファイル名生成(`time.time_ns()`、Issue #384対応)に使用 | 根拠: `import time` (行番号: 22 / 抜粋: `import time`) |
| `sys` | 標準ライブラリ | ロガーの標準出力ハンドラの設定 | 根拠: `import sys` (行番号: 23 / 抜粋: `import sys`) |
| `json` | 標準ライブラリ | 外部JSONファイルの読み込み・パース | 根拠: `import json` (行番号: 24 / 抜粋: `import json`) |
| `logging` | 標準ライブラリ | ロガーの取得・設定およびログ出力 | 根拠: `import logging` (行番号: 25 / 抜粋: `import logging`) |
| `Optional`, `List`, `Dict`, `Any` | 標準ライブラリ(`typing`) | 型ヒントの定義 | 根拠: `from typing import Optional, L` (行番号: 26 / 抜粋: `from typing import Optional, L`) |
| `urlparse` | 標準ライブラリ(`urllib.parse`) | `FRONTEND_URL`から`CORS_ORIGINS`用のscheme+netloc(パスを含まないOrigin相当の値)を取り出すために使用（Issue #112の修正で追加） | 根拠: `from urllib.parse import urlparse` (行番号: 27 / 抜粋: `from urllib.parse import urlparse`) |
| `load_dotenv` | 外部ライブラリ(`dotenv`) | `.env`ファイルからの環境変数読み込み処理 | 根拠: `from dotenv import load_dotenv` (行番号: 29 / 抜粋: `from dotenv import load_dotenv`) |
| `BaseModel`, `Field`, `ValidationError` | 外部ライブラリ(`pydantic`) | データバリデーション付きのモデルクラス定義とエラー捕捉 | 根拠: `from pydantic import BaseModel` (行番号: 30 / 抜粋: `from pydantic import BaseModel`) |
| `retry_with_backoff` | 内部モジュール(`core.utils`) | `verify_and_initialize_storage`のExponential Backoffリトライ機構(Issue #292で共通ユーティリティへ切り出し) | 根拠: `from core.utils import retry_with_backoff` (行番号: 32 / 抜粋: `from core.utils import retry_with_backoff`) |
| `date`(`_date`という別名) | 標準ライブラリ(`datetime`) | `YOUTUBE_REWARD_COOLDOWN_ENFORCE_FROM`(YouTube系ごほうび券クールダウンの施行開始日)・`YOUTUBE_DAILY_LIMIT_ENFORCE_FROM`(日次上限の施行開始日)のパース・型注釈・フォールバック値の生成 | 根拠: `from datetime import date as _date` (行番号: 762 / 抜粋: `from datetime import date as _date`) |
| `time`(`_time_of_day`という別名) | 標準ライブラリ(`datetime`) | **（Issue報告、2026-09-24で追加）** `YOUTUBE_NAP_BLOCK_START`/`YOUTUBE_NAP_BLOCK_END`(お昼寝の時間帯)のパース・型注釈・フォールバック値の生成。既存の`_date as _date`と同じimport文に相乗りしている(モジュール先頭の`import time`は標準ライブラリの`time`モジュールで別物のため、別名で衝突を避けている) | 根拠: `from datetime import date as _date, time as _time_of_day` (行番号: 762 / 抜粋: `from datetime import date as _date, time as _time_of_day`) |

Issue #488で、未実装のタイムラプススケジュール機能(`TIMELAPSE_SCHEDULES`)の残置設定だった`from datetime import time as _dt_time`は使用箇所ごと削除され、当時`config.py`はこのエイリアスをインポートしていなくなった。**（Issue報告、2026-09-24で再追加）** ただしその後、上記`YOUTUBE_NAP_BLOCK_START`/`YOUTUBE_NAP_BLOCK_END`のために`datetime.time`が別名`_time_of_day`で改めてインポートされている。用途・別名とも`_dt_time`時代とは無関係の新規追加である。

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `.env`ファイル | 外部ファイルであり、実行時の環境変数の実際の内容がコードから読み取れないため。 | 根拠: `load_dotenv()` (行番号: 161 / 抜粋: `load_dotenv()`) |
| `devices.json` | システムに接続されるカメラやモニター等のデバイス設定情報を持つ外部ファイルであり、具体的な内容が不明なため。 | 根拠: `with open(DEVICES_JSON_PATH, ` (行番号: 295 / 抜粋: `with open(DEVICES_JSON_PATH, `) |
| `family_members.local.json` | Git管理対象外(gitignore)の外部ファイルであり、`FAMILY_SETTINGS["styles"]` の年齢等の実データがどのような値・構造で上書きされるか不明なため。 | 根拠: `# family_members.local.json (gitignore対象) から読み込み、` (行番号: 416 / 抜粋: `family_members.local.json`) |
| `Pydantic`の内部実装 | 外部ライブラリであり、バリデーションの厳密な挙動（例：エイリアスやデフォルトファクトリの処理詳細）は提供コードから読み取れないため。 | 根拠: `class CameraConfig(BaseModel):` (行番号: 190 / 抜粋: `class CameraConfig(BaseModel):`) |

Issue #488で、`family_events.json`（家族の記念日・イベント設定`IMPORTANT_DATES`用）の読み込み処理は本ファイルから完全に削除されたため、外部依存としては存在しなくなった。

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### 未記載だったモジュールレベル定数（Issue #657 で追記）

本仕様書に記載が漏れていた定数。いずれも `config.py` のモジュールレベルで定義され、各所から直接参照される。

| 定数 | 値 | 用途 |
| --- | --- | --- |
| `BACKUP_FILES` | `[SQLITE_DB_PATH, "config.py", "devices.json", "family_members.local.json", "quest_users.local.json"]` | `services/backup_service.py` が NAS へ退避する対象。**Issue #649 で `.env` を除外**(NAS 共有の閲覧権限がそのままシークレットの閲覧権限になるため)。**Issue #753 で gitignore 対象のローカルオーバーレイ2件を追加**(対象外のままだと復元時に失われるため。`_backup_config_files` が `os.path.exists` で確認してスキップするので、置いていない環境でも安全) |
| `BACKUP_OPTIONAL_FILES` | `["family_members.local.json", "quest_users.local.json"]` | **Issue #1036 で追加**。`BACKUP_FILES` のうち「無くても起動できる任意オーバーレイ」。`_backup_config_files` は不在時に WARNING ではなく INFO でスキップする(実機に無いのは正常で、毎日WARNINGにすると `log_analyzer` の Warnings 基準線を押し上げるため)。 |
| `DEFAULT_SOUND_SOURCE` | `{BASE_DIR}/defaults/sounds` | 効果音の配布元(NAS 側 `SOUND_DIR` へ同期する元) |
| `NAS_CHECK_TIMEOUT` | `5` | NAS 疎通確認のタイムアウト秒 |
| `NVR_RECORD_DIR` | `{NAS_MOUNT_POINT}/home_system/nvr_recordings` | NVR 録画の保存先(`camera_monitor` のスナップショット抽出元) |
| `TIMELAPSE_FONT_FILE` | `/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc` | タイムラプスの焼き込み文字フォント |
| `TIMELAPSE_FFMPEG_THREADS` | `2` | **（Issue #782 で追加）** `monitors/smart_timelapse_generator.py` が解析デコード・再エンコードで `ffmpeg` に渡す `-threads` の上限。上限が無いと Pi 5 の4コアを使い切り、CPU温度がソフト温度上限(80°C)に達してスロットリングする（`nice`/`ionice` は優先度を下げるだけで、他に走るものが無ければ全コアを使う） |
| `DB_BACKUPS_DIR` | `{NAS_PROJECT_ROOT}/db_backups` | DBバックアップの出力先 |
| `HOST_CONFIG_BACKUPS_DIR` | `{NAS_PROJECT_ROOT}/host_config_backups` | ホスト側(`/etc`)運用設定バックアップの出力先（Issue #774） |
| `HOST_CONFIG_BACKUP_RETENTION_DAYS` | `90` | 同バックアップの世代保持日数（Issue #774） |
| `NOTE_BACKUP_DB_URL` / `NOTE_BACKUP_API_URL` / `NOTE_BACKUP_SERVICE_KEY` | `""` | ノートシリーズ共有プロジェクトの控えの接続先（AsaNote#700）。3つとも空なら対象外 |
| `OYA_BACKUP_DB_URL` / `OYA_BACKUP_API_URL` / `OYA_BACKUP_SERVICE_KEY` | `""` | 同、おやノートのプロジェクト |
| `NOTE_BACKUP_AGE_RECIPIENT` | `""` | 控えを暗号化する`age`の公開鍵。秘密鍵は実機に置かない |
| `NOTE_BACKUP_RETENTION_DAYS` / `NOTE_BACKUP_KEEP_LATEST` | `60` / `7`（下限1） | 控えの保持日数と、日数に関係なく残すDBの世代数 |
| `NOTE_BACKUPS_DIR` | `{NAS_PROJECT_ROOT}/note_backups` | 控えの出力先 |
| `SOUND_PLAYER_ARGS` | `["-o", "pulse"]` | `core/sound_manager.py` が再生コマンドへ渡す追加引数 |
| `MEMORY_ALERT_LAST_NOTIFY_FILE` | `{FALLBACK_ROOT}/last_memory_alert.txt` | `memory_monitor` の通知クールダウン用状態ファイル |

* 根拠: `SQLITE_TABLE_NAS: str = "nas_records"` (行番号: 311)、`BACKUP_FILES: List[str] = [` (行番号: 327)、`DEFAULT_SOUND_SOURCE: str = os.path.join(BASE_DIR, "defaults", "sounds")` (行番号: 320)、`NAS_CHECK_TIMEOUT: int = 5` (行番号: 354)、`NVR_RECORD_DIR` (行番号: 409)、`TIMELAPSE_FONT_FILE` (行番号: 431)、`DB_BACKUPS_DIR` (行番号: 443)、`SOUND_PLAYER_ARGS` (行番号: 451)、`MEMORY_ALERT_LAST_NOTIFY_FILE` (行番号: 500)

### `_resolve_assets_dir` / `__getattr__` / `prewarm_nas_paths`（Issue #330 の遅延解決、#657 で追記）

* **役割**: 検証I/Oを伴うパス定数の遅延解決(PEP 562)。`_resolve_assets_dir()` が `ensure_safe_path_with_backoff` で `ASSETS_DIR` を検証・解決し、`_ASSETS_SUBDIRS_TO_CREATE` の各サブディレクトリを作る。モジュールの `__getattr__(name)` は `ASSETS_DIR` と `_ASSETS_DERIVED_PATHS` の派生パス(`UPLOAD_DIR`・`SOUND_DIR` 等)を初回アクセス時にだけ解決し、結果を `globals()` に書き込むため以降は通常の属性解決になる(=キャッシュ。テストは `monkeypatch.setattr`/`delattr` で上書き・再解決できる)。**（Issue #664）** `__getattr__` は `LOG_DIR` も扱い、`ensure_safe_path_with_backoff(_PREFERRED_LOG_DIR, "logs")` で解決する。`prewarm_nas_paths()` は `unified_server.py` の `lifespan` から呼ばれ、遅延化前と同じく起動時点で `ASSETS_DIR`・`LOG_DIR`・派生パスの検証・フォールバック判定を済ませる。
* **戻り値/レスポンス**: `_resolve_assets_dir` / `__getattr__` は `str`、`prewarm_nas_paths` は `None`。未知の属性名では `__getattr__` が `AttributeError` を送出する。
* **副作用**: NAS 上のディレクトリ作成、`globals()` への書き込み、失敗時の warning ログ(例外は送出せずローカルへフォールバック)。
* 根拠: `def _resolve_assets_dir() -> str:` (行番号: 798)、`def __getattr__(name: str) -> str:` (行番号: 812)、`def prewarm_nas_paths() -> None:` (行番号: 839)

### `verify_and_initialize_storage`

* **役割**: 指定されたパスのディレクトリ作成と書き込みテストを、指定回数リトライ（Exponential Backoff）しながら実行する。Issue #292で、Exponential Backoffのループ機構自体を`core.utils.retry_with_backoff`(共通ユーティリティ)へ委譲するようリファクタリングされた。`monitors/nas_monitor.py`の`check_write_permission`も同じ共通ユーティリティを使うようになったが、リトライ対象の例外集合・リトライ回数・待機時間という「ポリシー」自体は呼び出し元ごとに従来のまま維持されている(挙動を変えない純粋なリファクタリング)。
* 根拠: [関数定義] (行番号: 40 / 抜粋: `def verify_and_initialize_stora`), [retry_with_backoffへの委譲] (行番号: 78〜85 / 抜粋: `retry_with_backoff(\n            _attempt,\n            max_retries=max_retries,\n            retryable_exceptions=(OSError, PermissionError, IOError),`)
* **（Issue #384 で修正）** 書き込みテスト用ファイル名は固定の `.write_test` ではなく `.write_test.<pid>.<time_ns>` とプロセス固有にする。以前は scheduler 起動直後に同時実行される複数の監視プロセスが同じファイルを open→write→remove して衝突し(片方の `os.remove` が `FileNotFoundError`)、起動のたびにリトライ警告が出る/最悪 `temp_fallback` へ落ちていた。
* 根拠: `test_file: str = os.path.join(base_path, f".write_test.{os.getpid()}.{time.time_ns()}")` (行番号: 55)


* **引数/リクエスト**: `base_path` (str: 確認対象ディレクトリ), `max_retries` (int: 最大リトライ回数。デフォルトは5)
* 根拠: [引数定義] (行番号: 40 / 抜粋: `base_path: str, max_retries: i`)


* **戻り値/レスポンス**: `bool` (初期化・テスト成功でTrue、最終的に失敗でFalse)
* 根拠: [戻り値型ヒント] (行番号: 40 / 抜粋: `-> bool:`)


* **副作用**: ディレクトリの作成(`os.makedirs`)、一時ファイル(`.write_test`)の作成・削除、失敗時は`time.sleep`によるExponential Backoff待機(`core.utils.retry_with_backoff`内で発生)。
* 根拠: [ディレクトリ・ファイル操作] (行番号: 58〜68 / 抜粋: `os.makedirs(base_path, exist_o`)


* **エラーハンドリング**: `retry_with_backoff`に`(OSError, PermissionError, IOError)`をリトライ対象として渡し、リトライ上限未満なら`core.utils`側でExponential Backoff待機、上限到達時は`retry_with_backoff`が最後の例外を再送出するため、これを`except`で捕捉してエラーログを出力しFalseを返す。
* 根拠: [例外捕捉] (行番号: 86〜90 / 抜粋: `except (OSError, PermissionError, IOError) as e:`)




#### 追加された設定値（Issue #359 / #405 / #547）

* `WEBHOOK_BASE_URL: Optional[str]`（行番号: 227）: `switchbot_webhook_fix.py` が Webhook URL を再登録する際の公開ベースURL。以前はスクリプト側で `os.environ.get()` を直接読んでおり `.env.example` 整合テストの死角だった（Issue #405）。
* `HLS_VOD_RETENTION_DAYS: int`（既定 3）: 録画VODのキャッシュ（`BASE_DIR/data/hls_streams/vod`）の保持日数。`monitors/nas_monitor.py` の `run_retention_cleanup` が参照する（Issue #359）。**（Issue #1091以降）** ここに置かれるのは `services/record_playlist_service.py` の録画索引（`index_<日付>.json`、小さい）だけで、旧方式（ffmpeg による HLS(.ts) 化）の残りもこの保持期間で消える。
* 根拠: `HLS_VOD_RETENTION_DAYS: int = _get_int_env("HLS_VOD_RETENTION_DAYS", 3)`
* **（Issue #1091で削除）** Issue #1088 で追加した `HLS_VOD_MIN_FREE_GB`・`HLS_VOD_READRATE`・`HLS_VOD_CACHE_MAX_GB`（録画VOD生成の空き容量下限・ffmpeg の `-readrate`・VODキャッシュ全体の容量上限）は、SD カードへ大量に書き込む生成処理そのものを廃止したため削除した。
* `RESET_GAME_API_BASE_URL: str`（既定`"http://127.0.0.1:8000"`、行番号: 361）: `reset_game.py`が管理者向けリセットAPI(`POST /api/quest/admin/reset_user`)を呼び出す際のサーバーのベースURL。`reset_game.py`は`unified_server`と同じホストで実行される対話スクリプトという前提のため既定値はループバックアドレスとしている(LAN内の他端末からのアクセスを想定した`FRONTEND_URL`とは用途が異なるため流用しない)（Issue #547）。
* `ROUTINE_DEADLINE_API_BASE_URL: str`（既定`"http://127.0.0.1:8000"`）/ `ROUTINE_DEADLINE_API_TIMEOUT_SEC: int`（既定30）: `monitors/routine_deadline_job.py`がルーティンの締切処理API(`POST /api/routine/deadlines/process`)を呼ぶ際のベースURLとタイムアウト秒。スケジューラは`unified_server`と同じホストで動くため既定はループバック（Issue #738 / AUDIT-008）。

### `_get_int_env`

* **役割**: 環境変数を整数として読み込む共通ヘルパー（**#411 S-L6で追加**）。以前は `MOTION_COOLDOWN_SEC`・`UPLOAD_MAX_FILE_SIZE_MB`・`RECORDING_RETENTION_DAYS`・`HLS_VOD_RETENTION_DAYS`・`DB_BACKUP_RETENTION_DAYS`に加え、小児科予約監視の`CLINIC_MONITOR_START_HOUR`・`CLINIC_MONITOR_END_HOUR`・`CLINIC_REQUEST_TIMEOUT`の計8変数それぞれで `int(os.getenv(name, "default"))` を直書きしており、`.env` に空文字や非数値（例: コメント混じりの値）が誤って設定されると `int()` が `ValueError` を送出し、`config` モジュール全体のimportが失敗してサーバーが起動不能になっていた。未設定/空文字はデフォルト値、非数値は警告ログを出してデフォルト値にフォールバックするようにした。なお小児科予約監視機能自体は未実装のままIssue #488で`config.py`から削除されたため、現在この関数を呼び出しているのは前者5箇所のみである。
* 根拠: `def _get_int_env(name: str, default: int) -> int:` (行番号: 104〜119)、呼出し例: `MOTION_COOLDOWN_SEC: int = _get_int_env("MOTION_COOLDOWN_SEC", 60)` (行番号: 310)


* **引数/リクエスト**: `name: str` (環境変数名), `default: int` (未設定/パース失敗時のデフォルト値)
* 根拠: `def _get_int_env(name: str, default: int) -> int:` (行番号: 104)


* **戻り値/レスポンス**: `int`
* 根拠: `def _get_int_env(name: str, default: int) -> int:` (行番号: 104)


* **副作用**: パース失敗時に `logger.warning` を出力
* 根拠: `logger.warning(f"⚠️ 環境変数 {name}='{raw}' は整数として解釈できません。デフォルト値 {default} を使用します。")` (行番号: 110)


* **エラーハンドリング**: `int(raw)` の `ValueError` を捕捉してデフォルト値にフォールバック
* 根拠: `except ValueError:` (行番号: 109)

### `ensure_safe_path_with_backoff`

* **役割**: `verify_and_initialize_storage`を呼び出してパスを検証し、失敗した場合はローカルのフォールバックディレクトリを作成して返す。
* 根拠: [関数定義] (行番号: 120〜124 / 抜粋: `def ensure_safe_path_with_back`)


* **引数/リクエスト**: `preferred_path` (str: 本来の保存パス), `fallback_name` (str: フォールバック時ディレクトリ名), `max_retries` (int: 最大リトライ回数。デフォルト5)
* 根拠: [引数定義] (行番号: 121〜123 / 抜粋: `preferred_path: str, `)


* **戻り値/レスポンス**: `str` (安全な書き込みパス)
* 根拠: [戻り値型ヒント] (行番号: 124 / 抜粋: `-> str:`)


* **副作用**: `verify_and_initialize_storage`の副作用に加え、フォールバックディレクトリの作成(`os.makedirs`)。
* 根拠: [フォールバック作成] (行番号: 149 / 抜粋: `os.makedirs(fallback_path, exi`)


* **エラーハンドリング**: フォールバックディレクトリ作成時の`Exception`をキャッチし、エラーログを出力して`preferred_path`を返す。
* 根拠: [例外捕捉] (行番号: 155 / 抜粋: `except Exception as fatal_e:`)



### `CameraConfig`

* **役割**: カメラ設定のデータ構造とバリデーションを定義するPydanticモデル。
* 根拠: [クラス定義] (行番号: 166〜176 / 抜粋: `class CameraConfig(BaseModel):`)


* **引数/リクエスト**: なし（Pydanticによるインスタンス化時に属性を受け取る）
* 根拠: [クラス定義] (行番号: 166〜176 / 抜粋: `class CameraConfig(BaseModel):`)


* **戻り値/レスポンス**: 該当なし
* 根拠: [クラス定義] (行番号: 166〜176 / 抜粋: `class CameraConfig(BaseModel):`)


* **副作用**: なし
* 根拠: [クラス定義] (行番号: 166〜176 / 抜粋: `class CameraConfig(BaseModel):`)


* **エラーハンドリング**: Pydanticの機能に依存するバリデーションエラー(`ValidationError`)。
* 根拠: [Pydanticの継承] (行番号: 166〜176 / 抜粋: `class CameraConfig(BaseModel):`)



### `NotifySettings`

* **役割**: 通知設定のデータ構造とバリデーションを定義するPydanticモデル。
* **（Issue #1148 で追加）** 任意の `power_off_threshold_watts`(ON 中はこの値を下回るまで ON とみなすヒステリシス)と `min_on_sec`(ON がこの秒数以上続いたときだけ使用開始を通知)を持つ。どちらも既定 `None` で、未設定なら従来どおり `power_threshold_watts` をまたいだ瞬間に通知する。`DeviceConfig(**d).model_dump()` は未知のキーを落とすため、`devices.json` に書いた設定を `sensor_service.process_power_data` へ届けるにはここに定義が必要。詳細は [sensor_service.md](./sensor_service.md)。
* 根拠: [クラス定義] (行番号: 178〜181 / 抜粋: `class NotifySettings(BaseModel`)


* **引数/リクエスト**: なし（Pydanticによるインスタンス化時に属性を受け取る）
* 根拠: [クラス定義] (行番号: 178〜181 / 抜粋: `class NotifySettings(BaseModel`)


* **戻り値/レスポンス**: 該当なし
* 根拠: [クラス定義] (行番号: 178〜181 / 抜粋: `class NotifySettings(BaseModel`)


* **副作用**: なし
* 根拠: [クラス定義] (行番号: 178〜181 / 抜粋: `class NotifySettings(BaseModel`)


* **エラーハンドリング**: Pydanticの機能に依存するバリデーションエラー(`ValidationError`)。
* 根拠: [Pydanticの継承] (行番号: 178〜181 / 抜粋: `class NotifySettings(BaseModel`)



### `DeviceConfig`

* **役割**: デバイス設定のデータ構造とバリデーションを定義するPydanticモデル。
* **`ip`（任意項目、`Optional[str]`、既定`None`）**: SwitchBotハブの死活監視（[switchbot_hub_monitor.md](./switchbot_hub_monitor.md)）がpingする先。未設定のデバイスはping監視の対象外。形式はここでは検証しない（不正値で`ValidationError`にすると`devices.json`全体の読み込みが失敗するため、監視スクリプト側で個別に弾く）。
* **`room`（任意項目、`str | None`、既定`None`）**: **(新機能)** 同じ拠点に温湿度計が複数あるときの部屋名（例: `"WIC"`）。付けると、ダッシュボードの室温カード・ヒートマップでは「拠点名(部屋名)」として拠点とは別に扱われる（[home_status_service.md](./home_status_service.md)の`CLIMATE_SITES`に同じ名前の行が必要で、無ければ表示されない）。年間の室温統計（[analysis_service.md](./analysis_service.md)の`load_yearly_temperature_stats`）からも外れる。`location`は拠点名のまま（ハブ監視など拠点単位の処理は`location`で動く）。Pydanticは未定義の項目を黙って捨てるため、`devices.json`に書いても`model_dump()`に残すにはここでの定義が要る。
* 根拠: [クラス定義] (行番号: 183〜188 / 抜粋: `class DeviceConfig(BaseModel):`)


* **引数/リクエスト**: なし（Pydanticによるインスタンス化時に属性を受け取る）
* 根拠: [クラス定義] (行番号: 183〜188 / 抜粋: `class DeviceConfig(BaseModel):`)


* **戻り値/レスポンス**: 該当なし
* 根拠: [クラス定義] (行番号: 183〜188 / 抜粋: `class DeviceConfig(BaseModel):`)


* **副作用**: なし
* 根拠: [クラス定義] (行番号: 183〜188 / 抜粋: `class DeviceConfig(BaseModel):`)


* **エラーハンドリング**: Pydanticの機能に依存するバリデーションエラー(`ValidationError`)。
* 根拠: [Pydanticの継承] (行番号: 183〜188 / 抜粋: `class DeviceConfig(BaseModel):`)



### 追加・変更（2026-12-30: はぐるまで あそぶ）

* 14章に、歯車で1日に遊べる秒数 `GEAR_DAILY_LIMIT_SECONDS_WEEKDAY`（300）を追加。環境変数での上書きは無い。
* 根拠: `GEAR_DAILY_LIMIT_SECONDS_WEEKDAY: int = 5 * 60` (行番号: 1000 / 抜粋: "GEAR_DAILY_LIMIT_SECONDS_WEEKDAY: int = 5 * 60")

* 休日（土日・祝日・家の休み）用の `GEAR_DAILY_LIMIT_SECONDS_OFFDAY`（600）。2027-01-01 に 900 から変更。
* 根拠: `GEAR_DAILY_LIMIT_SECONDS_OFFDAY: int = 10 * 60` (行番号: 1001 / 抜粋: "GEAR_DAILY_LIMIT_SECONDS_OFFDAY: int = 10 * 60")

* 歯車とぬいぐるみで遊べる終わりの時刻 `GEAR_PLAY_END`（21:00、平日・休日とも）を追加。環境変数での上書きは無い。
* 根拠: `GEAR_PLAY_END: _time_of_day = _time_of_day(21, 0)` (行番号: 1003 / 抜粋: "GEAR_PLAY_END: _time_of_day = _time_of_day(21, 0)")

## 5. 処理フロー図

```mermaid
flowchart TD
    Start(["Start モジュール読み込み"]) --> SetupLogger["ロガー 'config_init' の初期化"]
    SetupLogger --> DefFuncs["関数の定義: verify_and_initialize_storage, ensure_safe_path_with_backoff"]
    DefFuncs --> LoadDotenv["外部: load_dotenv()"]
    LoadDotenv --> DefModels["Pydanticモデルの定義"]
    DefModels --> LoadEnvVars["環境変数・パス定数の初期化"]
    LoadEnvVars --> CheckNAS["NAS等ディレクトリの検証・作成"]
    
    CheckNAS --> LoadDevicesJson{"devices.json が存在するか?"}
    LoadDevicesJson -- Yes --> ReadDevices["外部: devices.json 読み込み・Pydanticパース"]
    LoadDevicesJson -- No --> EmptyDeviceConfig["空設定で初期化"]
    ReadDevices --> ParseOtherVars
    EmptyDeviceConfig --> ParseOtherVars["その他環境変数等のパース・初期化"]
    ParseOtherVars --> End(["End モジュール読み込み完了"])

```

（Issue #488で、それまで存在した`family_events.json`読み込み分岐と、`devices.json`読み込み後の「カメラIP/User/Pass初期化」ノード、および末尾の「ログ・アセット等ディレクトリの自動作成ループ」ノードはいずれもソースから削除された処理に対応するため、このフロー図からも削除した。）

## 6. 依存関係図

```mermaid
flowchart TD
    subgraph SubConfig["config.py"]
        logger["logger ('config_init')"]
        verify_and_initialize_storage
        ensure_safe_path_with_backoff
        CameraConfig
        NotifySettings
        DeviceConfig
        EnvVars["各種定数・環境変数群"]
    end

    subgraph SubExtLibs["外部ライブラリ"]
        os
        sys
        json
        time
        logging
        dotenv["dotenv (load_dotenv)"]
        pydantic["pydantic (BaseModel)"]
    end

    subgraph SubResources["外部ファイル・リソース"]
        env_file[".env"]
        devices_json["devices.json"]
        file_system["ファイルシステム (OSディレクトリ)"]
    end

    %% config.py内の依存関係
    ensure_safe_path_with_backoff --> verify_and_initialize_storage
    DeviceConfig --> NotifySettings
    
    %% 外部ライブラリへの依存
    verify_and_initialize_storage --> os
    verify_and_initialize_storage --> time
    logger --> logging
    logger --> sys
    ensure_safe_path_with_backoff --> os
    EnvVars --> os
    SubConfig --> json
    SubConfig --> dotenv
    CameraConfig --> pydantic
    NotifySettings --> pydantic
    DeviceConfig --> pydantic

    %% 外部リソースへの依存
    dotenv --> env_file
    SubConfig --> devices_json
    verify_and_initialize_storage --> file_system
    ensure_safe_path_with_backoff --> file_system
    SubConfig --> file_system

```

（Issue #488で`family_events.json`の読み込みが完全に削除されたため、対応する`family_events_json`ノードとその依存エッジをこの依存関係図からも削除した。）

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 | 根拠 |
| --- | --- | --- | --- |
| 高 | `devices.json` | 各種デバイス（カメラ・モニター等）の具体的な設定や台数が記載されており、システムの実態を把握するために必須。 | 根拠: `DEVICES_JSON_PATH: str = os.` (行番号: 261 / 抜粋: `DEVICES_JSON_PATH: str = os.`) |
| 中 | DBアクセス関連ファイル (例: `database.py` や `models.py`) | `SQLITE_TABLE_SENSOR`など多数のテーブル名定数が定義されており、実際のスキーマやデータ操作ロジックを解析する必要がある。 | 根拠: `SQLITE_TABLE_SENSOR: str = ` (行番号: 264 / 抜粋: `SQLITE_TABLE_SENSOR: str = `) |
| 中 | APIクライアント実装 (例: `switchbot.py`, `nature_remo.py`) | SwitchBotやNature RemoのAPIトークンが定義されており、これらを利用する外部通信ロジックを特定するため。 | 根拠: `SWITCHBOT_API_TOKEN: Optiona` (行番号: 204 / 抜粋: `SWITCHBOT_API_TOKEN: Optiona`) |
| 低 | 通知処理の実装 (例: `notifier.py` や `discord.py`) | Discord WebhookやLINEのトークンが定義されており、各種通知がいつ・どのような条件で発火するかを確認するため。 | 根拠: `DISCORD_WEBHOOK_NOTIFY: Opti` (行番号: 232 / 抜粋: `DISCORD_WEBHOOK_NOTIFY: Opti`) |

## 8. 保守上の注意点

* ~~モジュールロード時にファイルI/O（ディレクトリ作成・テストファイルの書き込み）や`time.sleep`を伴う処理（`verify_and_initialize_storage`）が実行されるため、マウント失敗時などはインポート自体に最大で数秒〜数十秒の遅延が発生する可能性がある。~~ **（Issue #330 PR-B と Issue #664 で解消）** `ASSETS_DIR`・`LOG_DIR`ともモジュール`__getattr__`による遅延解決へ移行したため、import時点ではこのI/Oは走らない。実際に走るのは初回アクセス時、またはサーバー起動時の`prewarm_nas_paths()`である。
* `fallback_path`を作成する際のフェイルセーフで例外が発生した場合、エラーログを出力しつつ元の`preferred_path`を返す仕様になっているため、後続の処理で書き込みエラー(`PermissionError`等)が誘発される可能性がある。
* モジュールロード時に外部の`devices.json`を読み込む仕様であり、JSONの構文エラーが発生した場合は例外をキャッチして警告を出すが、設定は空のまま処理が続行される（Issue #488で`family_events.json`の読み込みは完全に削除された）。
* メモリ使用率やストレージ等の警告通知に関連する定数（例：`MEMORY_ALERT_PERCENT`）が存在するが、このファイル単体では監視機構そのものは実装されていない。
* `TV_UNLOCK_QUEST_IDS` は環境変数のカンマ区切り文字列から数字のみを抽出して`int`変換しており、`isdigit()`を満たさない値（不正なID等）は例外を送出せず黙って除外される仕様のため、設定ミスに気づきにくい。
* `YOUTUBE_REWARD_IDS`も同じパース方式(`isdigit()`を満たす要素のみ`int`化)のため同じ落とし穴を持つ。加えて`TV_UNLOCK_QUEST_IDS`(未設定時は空リスト=機能無効)と異なり、環境変数が未設定の場合は既定値`"10,11,12"`にフォールバックして視聴制限機能が有効な状態になる点に注意(明示的に`YOUTUBE_REWARD_IDS=`(空文字)を設定した場合のみ空リストとなり無効化される)。
* `YOUTUBE_EXTENSION_QUEST_IDS`に指定するのは「何度でも報告できるクエスト」であることが前提である。1日1回しか完了できない`type='daily'`のクエストを指定すると、上限を使い切った後にもう一度やって延長する、という運用自体が成立しない。
* `YOUTUBE_REWARD_IDS`と`YOUTUBE_REWARD_DURATION_MINUTES`は別々の環境変数のため、片方だけ更新すると静かに不整合になる。`YOUTUBE_REWARD_IDS`に券を足して`YOUTUBE_REWARD_DURATION_MINUTES`への追記を忘れると、その券は視聴分数0分として扱われ(クールダウンは休憩ぶんのみ、日次上限にも加算されない)、例外もログも出ない。
* `FAMILY_SETTINGS["members"]` の実名文字列自体は他モジュール（`handlers/line_handler.py`等）のメッセージマッチングロジックと結合しているため、この値を変更すると気づきにくい形で機能が壊れるリスクがある。年齢等の付随情報のみ`family_members.local.json`（gitignore対象）に切り出す設計になっている。
* `NAS_WRITE_CHECK_RETRIES`(321行目)は本ファイル内では未使用で、`monitors/nas_monitor.py`の`NasMonitor.__init__`が`getattr(config, "NAS_WRITE_CHECK_RETRIES", 3)`で参照する消費専用の設定値である。本ファイル単体を見ても実際の再試行ロジック(Exponential Backoff)は確認できない点に注意。
* **Issue #488での大規模クリーンアップ**: リポジトリ全体をgrepし`config.py`以外から一切参照されていないことを確認できた53個のモジュールレベル定数を削除した。内訳は、未実装の給与PDF機能(`GMAIL_USER`・`SALARY_PDF_PASSWORDS`等)、SUUMO/土地価格監視(`SUUMO_SEARCH_URL`等)、小児科予約監視(`CLINIC_MONITOR_URL`等)、Google Photos連携(`GOOGLE_PHOTOS_TOKEN`等。当時のドキュメントが参照していた`tools/google_photos_service.py`は本リポジトリに実体がなく、参照する箇所も存在しなかった)、ショッピング・美容院予約監視(`SHOPPING_TARGETS`等)、子供健康チェック機能(`CHILDREN_NAMES`等)といった未実装機能の設定値、Issue #485で削除済みのタイムラプス関連スクリプト(`monitors/timelapse_runner.py`/`monitors/timelapse_generator.py`)の残置設定(`TIMELAPSE_CAMERAS`・`TIMELAPSE_SCHEDULES`・`TMP_VIDEO_DIR`等)、およびカメラ設定の旧方式(`CAMERA_IP`等、`CAMERAS`リストに統合済み)などである。これに伴いモジュールdocstringの目次を21セクションから14セクションへ振り直した(削除されたのは旧5.給与、6.ショッピング・美容院予約監視、7.土地価格監視、8.Google Photos連携、9.不動産情報REINFOLIB、14.外部サイト監視SUUMO、15.小児科予約監視の各セクション)。一方で`ALLOW_ALL_ORIGINS`(345行目)は`config.py`以外からの直接参照がなく一見未使用に見えるが、346〜347行目で`CORS_ORIGINS`を`["*"]`に上書きするimport時の副作用を通じて間接的にCORS設定全体を制御しているため、今回のレビューで意図的に削除対象から除外された。今後の同種クリーンアップでもこの点(環境変数経由の間接的な副作用)には注意すること。
* 根拠: [ALLOW_ALL_ORIGINSによるCORS_ORIGINS上書き] (行番号: 345〜347 / 抜粋: `ALLOW_ALL_ORIGINS: bool = os.getenv("ALLOW_ALL_ORIGINS", "False").lower() == "true"\nif ALLOW_ALL_ORIGINS:\n    CORS_ORIGINS = ["*"]`), [モジュール目次(14セクション)] (行番号: 5〜19)
* **（Issue #701・2026-09-19で削除）`SQLITE_TABLE_AI_REPORT`**: 以前は`SQLITE_TABLE_AI_REPORT = "ai_report_records"`と、Issue #584で付けた「このテーブルへの書込はリポジトリ管理外の外部プロセスが行う前提で、本リポジトリ側に書込コードは不要」というコメントがあった。しかし実機DBの最新行は`2026-07-16T19:01`で止まっており、その外部プロセスも動いていないことが確認された（Issue #584の前提が実機で成立していなかった）。ダッシュボードのAIレポート（「セバスチャンからの報告」、`dashboard.py`の`_render_ai_report`・`analysis_service.load_ai_report`）ごとオーナー判断で退役し、この定数とコメントも削除した。Issue #584の結論はこれにより置き換えられた。現在は同じ位置に退役の経緯を示す短いコメントのみが残る。`ai_report_records`テーブル自体は履歴として残しており（`migrations/0000_baseline_schema.sql`の定義も変更なし）、削除マイグレーションは追加していない。
* 根拠: 退役コメント (行番号: 382 / 抜粋: "# Issue #701 (2026-09-19): 旧 SQLITE_TABLE_AI_REPORT")

## 9. 不明事項一覧

| 項目 | 理由 | 必要なファイル |
| --- | --- | --- |
| `devices.json` の全体スキーマ | Pydanticモデルで一部定義されているが、実際のJSON構造や、設定されているデバイスの種類・台数が不明であるため。（リポジトリ内を`devices.json`で検索したが実体ファイルは存在せず、解消不可。`.gitignore`の`*.json`規則により追跡対象外と判明） | `devices.json` |
| 各種APIの利用箇所とエンドポイント | SwitchBot、Nature Remo、LINE、Discord、Gemini等のキーが定義されているが、実際にどう通信しているかが不明であるため。 | API通信を行う各種Pythonモジュール |
| Pydanticバリデーションエラー時のシステムの挙動 | `devices.json`のバリデーションエラーをキャッチしログを出力しているが、その後のシステム全体への影響が不明であるため。 | `config.py`をインポートするメインの実行ファイル |
| 各テーブルの詳細なスキーマ定義 | テーブル名の文字列が定義されているのみで、カラム構成やリレーションが不明であるため。 | データベース操作を行うモジュール |
| `family_members.local.json` の具体的な内容・スキーマ | Git管理対象外であり、実際にどの家族の年齢・表示情報がどう格納されているか本ファイルからは判別できないため。 | `family_members.local.json`（gitignore対象。`family_members.local.json.example`が参考になる可能性） |
| `TV_UNLOCK_QUEST_IDS` が参照するクエストの実体 | クエストIDのリストのみが定義されており、対応するクエスト定義やTVロック解除の実処理は別ファイルにあるため。 | クエスト機能・TVロック機能を実装するモジュール |

## 相互参照による補足情報

| 元の不明事項 | 判明した内容 | 参照元ドキュメント |
| --- | --- | --- |
| `devices.json` の全体スキーマ | 実体の`devices.json`はリポジトリ内を検索したが存在せず(`.gitignore`66行目の`*.json`規則により追跡対象外、ランタイム生成ファイル)、実データそのものの解消はできなかった。ただし期待されるスキーマは`config.py`のPydanticモデルから直接確認できる。`CameraConfig`(166〜176行目)は`id, name, nas_folder(任意), location, ip, port(既定2020), user(任意), password(エイリアス"pass", 任意), rtsp_url(任意), enabled(既定True。E-3でカメラのライブ/録画表示のON・OFF永続化用に追加)`を持ち、`DeviceConfig`(183〜188行目)は`id, type, location, name, notify_settings(NotifySettings, default_factory)`を持つ(`NotifySettings`は178〜181行目で`power_threshold_watts, notify_mode(既定"LOG_ONLY"), target`)。`config.py`297〜300行目より、`devices.json`のトップレベルは`{"cameras": [...], "monitor_devices": [...]}`という2キー構造であることも確認した。下流では`routers/camera_router.py`35〜36行目が`cam["id"]`/`cam["name"]`を、`services/analysis_service.py`75〜76行目が`d["id"]`/`d.get("name")`/`d.get("location")`を実際に参照している。 | 直接ソース確認: `MY_HOME_SYSTEM/config.py:166-188, 287-300`（参考: `MY_HOME_SYSTEM/routers/camera_router.py:33-36`, `MY_HOME_SYSTEM/services/analysis_service.py:75-76`） |
| 各種APIの利用箇所とエンドポイント | 5種のAPIについて、`config`定数を実際に参照する箇所を直接確認した。(1) SwitchBot: `services/switchbot_service.py`の`send_device_command(device_id, command, parameter="default", command_type="command")`(58〜60行目)が`config.SWITCHBOT_API_HOST`(`https://api.switch-bot.com`)を使って`{HOST}/v1.1/devices/{device_id}/commands`へPOSTし、`create_switchbot_auth_headers()`(78〜81行目)が`config.SWITCHBOT_API_TOKEN`/`SWITCHBOT_API_SECRET`から認証ヘッダーを生成する。(2) Nature Remo: `monitors/nature_remo_monitor.py`の`main()`(146〜148行目)が伊丹=`config.NATURE_REMO_ACCESS_TOKEN`、高砂=`config.NATURE_REMO_ACCESS_TOKEN_TAKASAGO`のトークンをそれぞれ`process_location(loc, token)`に渡す。(3) LINE: `services/notification_service.py`27〜28行目で`config.LINE_CHANNEL_ACCESS_TOKEN`をLINE Messaging API v3の`Configuration(access_token=...)`に設定する。(4) Discord: 同ファイル28〜43行目の`_send_discord_webhook(messages, image_data=None, channel="notify", filename="snapshot.jpg")`が`channel`引数(`"error"`/`"report"`/`"ddd"`(2026-09チャンネル再設計で追加)/既定`"notify"`)に応じて`config.DISCORD_WEBHOOK_ERROR`/`DISCORD_WEBHOOK_REPORT`/`DISCORD_WEBHOOK_DDD or DISCORD_WEBHOOK_NOTIFY or DISCORD_WEBHOOK_URL`/`DISCORD_WEBHOOK_NOTIFY or DISCORD_WEBHOOK_URL`のいずれかへ`requests.post`する。DDD専用の`config.DISCORD_WEBHOOK_DDD`も本ファイルで定義されている。(5) Gemini: `services/ai_service.py`が`config.GEMINI_API_KEY`が設定されていれば`genai.Client(api_key=...)`を生成し、**（Issue #801で変更）**モデル名は直書きをやめて`config.GEMINI_MODEL`(行番号: 287。既定`gemini-flash-latest`)を使用、未設定時はAI機能を無効化する。直書きの`gemini-2.0-flash`がGoogle側で提供終了し、LINE Botの対話機能が丸ごと停止したため、`.env`の`GEMINI_MODEL`で差し替えられるようにした(復旧にPRとデプロイが不要になる)。既定を個別バージョンではなく「常に最新の安定版」を指すエイリアスにしているのは、同じ提供終了による全停止を構造的に防ぐため。**（Issue #488で削除）** 以前はここに、`tools/google_photos_service.py`(本リポジトリに実体なし)が`config.GOOGLE_PHOTOS_TOKEN`/`GOOGLE_PHOTOS_CREDENTIALS`をGoogle Photos Library APIの認証フローに使用しているという記載があったが、`GOOGLE_PHOTOS_TOKEN`/`GOOGLE_PHOTOS_CREDENTIALS`/`GOOGLE_PHOTOS_SCOPES`はconfig.py・アプリ全体のどこからも参照されておらず(該当ファイル自体も本リポジトリに存在しない)未実装の連携だったと判明したため、3定数とも削除された。 | 直接ソース確認: `MY_HOME_SYSTEM/services/switchbot_service.py:58-81`, `MY_HOME_SYSTEM/monitors/nature_remo_monitor.py:146-148`, `MY_HOME_SYSTEM/services/notification_service.py:25-43`, `MY_HOME_SYSTEM/services/ai_service.py:34-40`（Google Photos関連定数が現行`config.py`に存在しないことを`grep`で確認済み） |
| Pydanticバリデーションエラー時のシステムの挙動 | `config.py`293〜306行目で`devices.json`のパースを`try`し、`except ValidationError as ve:`(301〜302行目)は`logger.error`でログ出力するのみで例外を再送出せず、`CAMERAS`/`MONITOR_DEVICES`は290〜291行目で初期化された空リスト`[]`のままモジュールのロード自体は正常に完了する。呼び出し元の`unified_server.py`は27行目で`import config`しているのみで、この種のエラーに対する特別なハンドリングは行っていない(エラー処理は`config.py`内で完結している)。下流の消費側も直接確認した: `routers/camera_router.py`28〜40行目の`GET /settings`は`config.CAMERAS`が空でも例外を出さず空配列`[]`を返し、42〜47行目の`GET /live/{camera_id}/stream.m3u8`は該当カメラが見つからないため`HTTPException(status_code=404, detail="Camera not found")`を送出する。`monitors/switchbot_power_monitor.py`132行目も`config.MONITOR_DEVICES`が空の場合は警告ログ(`"⚠️ No devices found in config.MONITOR_DEVICES."`)を出すのみで処理を継続する設計であることを確認した。 | 直接ソース確認: `MY_HOME_SYSTEM/config.py:284-300`, `MY_HOME_SYSTEM/unified_server.py:27`, `MY_HOME_SYSTEM/routers/camera_router.py:28-47`, `MY_HOME_SYSTEM/monitors/switchbot_power_monitor.py:132` |
| 各テーブルの詳細なスキーマ定義 | **（Issue #330でスキーマ定義元が移動）** `init_unified_db.py`から`CREATE TABLE`群は撤去され、スキーマの唯一の定義元は`MY_HOME_SYSTEM/migrations/`(空DBでは`0000_baseline_schema.sql`)になった。`config.SQLITE_TABLE_DAILY_LOGS`(実体は`"daily_logs"`)は`migrations/0000_baseline_schema.sql`59〜65行目の`CREATE TABLE IF NOT EXISTS`文で`id, user_id, category TEXT NOT NULL, detail, timestamp DATETIME NOT NULL`列を持つ。`config.SQLITE_TABLE_SWITCHBOT_LOGS`(`"switchbot_meter_logs"`)は同68〜75行目で`id, device_id, device_name, temperature REAL, humidity REAL, timestamp`列。`config.SQLITE_TABLE_POWER_USAGE`(`"power_usage"`)は同78〜84行目で`id, device_id, device_name, wattage REAL, timestamp`列。`init_unified_db.py`側に残るのは32〜75行目の`validate_schema_integrity(conn)`関数のみで、これが、これら`config.SQLITE_TABLE_*`定数を含む主要テーブル群について`PRAGMA table_info(table)`で必須カラムの存在を検証する仕組みを持つことを確認した。また`core/migrations.py`97行目〜の`apply_pending_migrations(conn)`が`migrations/`配下の`*.sql`ファイルをファイル名昇順で適用し、適用済みバージョンを`schema_migrations`テーブル(同44〜53行目で`CREATE TABLE IF NOT EXISTS`定義)で追跡する。`init_unified_db.init_db()`(77〜116行目)はWALモード設定→`apply_pending_migrations(cur.connection)`(103行目)→`validate_schema_integrity`(111行目)を行うだけの薄いラッパーであり、もはや独自のスキーマ定義を持たない(同関数のdocstring 85行目が「以前ここにあったCREATE TABLE群は migrations/0000_baseline_schema.sql へ移設済み」と明記)。 | 直接ソース確認: `MY_HOME_SYSTEM/init_unified_db.py:32-75, 77-116`, `MY_HOME_SYSTEM/core/migrations.py:44-53, 97`, `MY_HOME_SYSTEM/migrations/0000_baseline_schema.sql:59-84` |
| `family_members.local.json` の具体的な内容・スキーマ | 実体の`family_members.local.json`はリポジトリ内に存在しない(`.gitignore`69行目の`*.local.json`規則により追跡対象外)が、サンプルファイル`MY_HOME_SYSTEM/family_members.local.json.example`(全4行)を直接確認した。内容は`{"智矢": {"age": "X歳"}, "涼花": {"age": "X歳"}, "将博": {"age": "X歳"}, "春菜": {"age": "X歳"}}`という、`FAMILY_SETTINGS["members"]`の実名文字列をキーとし値に`{"age": ...}`形式の辞書を持つフラットな構造であることが判明した。この構造は`config.py`430〜438行目の読み込みロジック(`for _name, _overrides in _family_local_overrides.items(): if _name in FAMILY_SETTINGS["styles"] ...: FAMILY_SETTINGS["styles"][_name].update(_overrides)`)が期待する形式と一致し、`styles`内の実名キーと一致すれば`age`等のキーのみが上書きされる設計であることを確認した。 | 直接ソース確認: `MY_HOME_SYSTEM/family_members.local.json.example`, `MY_HOME_SYSTEM/config.py:424-432` |
| `TV_UNLOCK_QUEST_IDS` が参照するクエストの実体 | **（Issue #550の分割・その後の移設を反映）** 判定側は`MY_HOME_SYSTEM/services/quest/quest_service.py`の`_process_approve_quest_locked`へ移り、447行目の`if quest and quest['quest_id'] in config.TV_UNLOCK_QUEST_IDS and config.TV_PLUG_DEVICE_ID:`＋448行目の`if user['role'] == ROLE_CHILD:`で`tv_unlock_quest_id`を立て、DBカーソルのブロックを抜けた454行目で`switchbot_service.trigger_tv_unlock(f"quest_id={tv_unlock_quest_id}")`を呼ぶ(**発火点はクエスト「完了」ではなく親の「承認」時**)。解錠処理の実体は`MY_HOME_SYSTEM/services/switchbot_service.py`の`trigger_tv_unlock(context: str) -> None`(94〜125行目。`routine_service`からも共用するため`QuestService._trigger_tv_unlock`から切り出されたもの)で、`threading.Thread(target=unlock_task, daemon=True)`(124行目)でバックグラウンド実行し`send_device_command(config.TV_PLUG_DEVICE_ID, "turnOn")`(108行目)を呼ぶ。レスポンスの`statusCode`が100なら成功ログ、それ以外・例外時は`config.LINE_PARENTS_GROUP_ID`が設定されていれば`notification_service.send_push`で「⚠️ テレビの電源ON（自動ロック解除）に失敗しました。…」という親グループ向けFail-Soft通知を送る(113〜121行目)。なお`trigger_tv_unlock`自身は`TV_PLUG_DEVICE_ID`未設定のガードを持たない(docstring 101〜102行目が呼び出し元の責務と明記)。対応する具体的なクエストID・クエスト定義自体(`quest_master`テーブルの実データ)は依然としてこれらのファイルからは確認できない。 | 直接ソース確認: `MY_HOME_SYSTEM/services/quest/quest_service.py:447-454`, `MY_HOME_SYSTEM/services/switchbot_service.py:94-125`（参考: [quest_quest_service.md](./quest_quest_service.md)・[switchbot_service.md](./switchbot_service.md)） |

## 10. 自己検証結果

* [x] 推測・外部ファイルの仕様を一切含んでいない （完了）
* [x] 全関数・全クラス・全コンポーネントを列挙した （完了）
* [x] 全てのインポート要素を列挙した （完了）
* [x] すべての仕様説明に「根拠（行番号・抜粋）」を明記した （完了）
* [x] 根拠漏れが0件である （完了）
* [x] Mermaid構文にエラーの原因となる記号（エスケープ漏れ）がない （完了）
* [x] 不明事項を漏れなく列挙した （完了）

* **（先にリモコンで消す機能で追加）** 「10. TVロック機能設定」に`TV_NATURE_REMO_LOCATION`（テレビがあるNature Remoの拠点。`itami`か`takasago`で、対応するアクセストークンを使う）・`TV_REMO_SIGNAL_ID`（電源の信号ID）・`TV_REMO_APPLIANCE_ID`（種類が「TV」の家電ID。信号IDが優先）・`TV_POWER_ON_THRESHOLD_WATTS`（テレビがついているとみなす消費電力、既定60W。下の「待機電力に合わせた既定値の見直し」参照）・`TV_GRACEFUL_OFF_WAIT_SECONDS`（リモコンで消してから消費電力が下がるのを待つ最大秒数、既定45）を追加。Nature Remoの3項目のどれかが未設定なら、この機能は使わずプラグだけ切る。`.env.example`にも同じ項目を追記。
* **（テレビを消しそこなったことの検知で追加）** 「10. TVロック機能設定」に`TV_UNGRACEFUL_CUT_FILE`（`FALLBACK_ROOT`配下の`last_tv_ungraceful_cut.json`。環境変数ではなく導出される定数）を追加。`services/switchbot_service.turn_off_tv_gracefully`がプラグを切る直前に「テレビを消せたか／消しそこなった理由」を毎回ここへ書き、`monitors/health_watch.py`のチェック15が読んでダッシュボードの「🩺 定期チェック」とDiscordへ出す。点灯したまま100Vを断つと、`monitors/tv_lock_monitor.py`の13:59スロット（休日のみ）でプラグをONに戻した瞬間にテレビがオン状態へ復帰するため。
* 根拠: `TV_UNGRACEFUL_CUT_FILE: str = os.path.join(FALLBACK_ROOT, "last_tv_ungraceful_cut.json")` (行番号: 727)
* **（待機電力に合わせた既定値の見直し）** `TV_POWER_ON_THRESHOLD_WATTS`の既定を10Wから60Wに変更し、`.env.example`・コメントも合わせた。KJ-55X9500Gは画面を消した待機状態でも20〜30W台（実測20.3〜30.8W）を使い、点灯中は100W超（実測106.7〜184W）のため、10Wだと待機を「ついている」と誤判定し、`turn_off_tv_gracefully`のリモコン信号（トグル）が待機のテレビをつけてしまっていた（2026-10-25 12:00に29.3Wを「オン」と判定）。この値は電気の分析画面の「点灯」判定（`tv_analysis`の`threshold_watts`）にも使われるため、待機が点灯時間に数えられなくなる。待機が1W未満のテレビでは環境変数で下げてよい。

* **（ブログ通知の再送上限で追加。Issue #1087）** 「18. えむふじんブログ監視・LINE通知設定」に`MFUJIN_BLOG_MAX_SEND_ATTEMPTS`（`int`、環境変数`MFUJIN_BLOG_MAX_SEND_ATTEMPTS`、既定3）を追加した。`monitors/mfujin_blog_monitor.py`が、LINE送信に失敗した記事を再送する回数の上限として参照し、達しても送れなければ`status='failed_permanent'`にして再送をやめる。`.env.example`にも同じ項目を追記。
  根拠: [定数定義] (行番号: 1141 / 抜粋: "MFUJIN_BLOG_MAX_SEND_ATTEMPTS: int = _get_int_env(\"MFUJIN_BLOG_MAX_SEND_ATTEMPTS\", 3)")

* **（ログのダウンロードで追加）** 「20. ログのダウンロード設定」に`LOG_DOWNLOAD_MAX_MB`（`int`、環境変数`LOG_DOWNLOAD_MAX_MB`、既定10）を追加した。`services/log_download_service.py`が1ファイルあたりの返却サイズ上限（超過時は末尾側のみ返す）として参照する。
  根拠: [定数定義] (行番号: 1149 / 抜粋: "LOG_DOWNLOAD_MAX_MB: int = _get_int_env(\"LOG_DOWNLOAD_MAX_MB\", 10)")

* **（ログのまとめてダウンロードで追加）** 「20. ログのダウンロード設定」に`LOG_DOWNLOAD_MAX_TOTAL_MB`（`int`、環境変数`LOG_DOWNLOAD_MAX_TOTAL_MB`、既定30）を追加した。複数選択でまとめてダウンロードするときの合計サイズ上限で、見積もりが超える選択は`GET /dashboard/sys/logs`が413で拒否する。
  根拠: [定数定義] (行番号: 1152 / 抜粋: "LOG_DOWNLOAD_MAX_TOTAL_MB: int = _get_int_env(\"LOG_DOWNLOAD_MAX_TOTAL_MB\", 30)")

* **（GitHub Actions ワークフローの時刻起動で追加）** 「21. GitHub Actions ワークフローの時刻起動設定」を追加した。`tools/github_workflow_dispatch.py`（[github_workflow_dispatch.md](./github_workflow_dispatch.md)）が参照する。`GITHUB_DISPATCH_TOKEN`（`Optional[str]`、環境変数`GITHUB_DISPATCH_TOKEN`）・`GITHUB_DISPATCH_REPO`（`str`、`owner/repo`形式、既定空文字）・`GITHUB_DISPATCH_WORKFLOW`（`str`、ワークフローのファイル名、既定空文字）・`GITHUB_DISPATCH_REF`（`str`、既定`"main"`。空文字も`"main"`に戻す）・`GITHUB_DISPATCH_TIMEOUT_SEC`（`int`、既定20）。起動先のリポジトリ・ワークフローは個人環境値として`.env`にのみ置き、リポジトリには書かない方針。`.env.example`にも同じ項目を追記。
  根拠: [定数定義] (行番号: 1162 / 抜粋: "GITHUB_DISPATCH_TOKEN: Optional[str] = os.getenv(\"GITHUB_DISPATCH_TOKEN\")")
  根拠: [定数定義] (行番号: 1167 / 抜粋: "GITHUB_DISPATCH_REF: str = os.getenv(\"GITHUB_DISPATCH_REF\", \"main\").strip() or \"main\"")
  根拠: [定数定義] (行番号: 1168 / 抜粋: "GITHUB_DISPATCH_TIMEOUT_SEC: int = _get_int_env(\"GITHUB_DISPATCH_TIMEOUT_SEC\", 20)")
* **（家族の脱出ゲームで追加）** 「22. 家族の脱出ゲーム設定」を追加した。`ESCAPE_GAME_ENABLED`（`bool`、環境変数`ESCAPE_GAME_ENABLED`が`"true"`(大文字小文字・前後の空白は問わない)のときだけ真、既定false）。`services/escape_game_service.py`（[escape_game_service.md](./escape_game_service.md)）が参照する。ふだんは false のまま、ダッシュボードのスイッチ(再起動不要・6時間で自動で閉じる)で開く。true にすると常に開き、スイッチでは切れない。`.env.example`にも同じ項目を追記。
  根拠: [定数定義] (行番号: 1180 / 抜粋: "ESCAPE_GAME_ENABLED: bool = os.getenv(\"ESCAPE_GAME_ENABLED\", \"false\").strip().lower() == \"true\"")

## 追補: アプリ化と通知(Web Push)

* `DASHBOARD_VAPID_KEY_PATH`(既定 `BASE_DIR/dashboard_vapid_private.pem`)・`DASHBOARD_PUSH_CONTACT`(既定 `mailto:admin@example.com`)を追加した。署名鍵は初回利用時に自動生成し、バックアップ対象にはしない。
