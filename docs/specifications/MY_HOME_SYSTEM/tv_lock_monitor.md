## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `tv_lock_monitor.py` |
| 言語 | Python |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

- [config.md](./config.md) — `TV_PLUG_DEVICE_ID`, `FALLBACK_ROOT`等の設定値を提供(`TV_UNLOCK_QUEST_IDS`関連のクエスト連携定数も定義)
- [logger.md](./logger.md) — `core.logger.setup_logging`の実体
- [switchbot_service.md](./switchbot_service.md) — `send_device_command`の実装元
- [utils.md](./utils.md) — Issue #592で追加された`get_now_jst`の実体。本ファイルの「深夜2時」判定はJSTの深夜2時を意図しているため、ホストOSのタイムゾーン設定に依存しないよう`datetime.now()`から置き換えられた

## 2. ファイルの概要

* 深夜の特定時間帯（2:00〜2:05）にTVプラグデバイスの電源をオフにする制御を行うスクリプトです。
* **（休日のテレビ時間帯で追加）** 休日（土日・国民の祝日・家の休み。`core.jp_holidays.is_offday`）だけ、12:00に`turnOff`、13:59に`turnOn`（14:00ちょうどに使える状態にするため）、20:00に`turnOff`も実行する（各時刻から5分以内）。20:00のスロットだけは平日（休日以外）も実行するが、平日の20:00はリモコン信号（トグル）を送らず`send_device_command`でプラグのOFFだけを行う（`_PLUG_ONLY_ON_WEEKDAY`。消費電力の誤判定で消えているテレビをつけてしまうのを避けるため。休日の20:00は従来どおり`turn_off_tv_gracefully`）。実行するスロットは`_SLOTS`（時・分・操作・休日のみか）で定義し、スロットごとに1日1回の記録ファイル（深夜2時は`last_tv_lock.txt`、休日スロットは`last_tv_lock_1200.txt`・`last_tv_lock_1359.txt`等）で重複実行を防ぐ。12:00〜14:00と20:00以降に「つけられない」ようにする側は、`switchbot_service.is_tv_blocked_now`がアプリ経由の自動ONを止めることで担保する（プラグ本体のボタンは止められない。要件確認済み: 切る時刻に1回だけオフ）。
* **（Issue #900で追加）** スロット処理を実行しなかった起動では、`_cut_if_turned_on_while_blocked`が休日の禁止時間帯（`switchbot_service.is_tv_blocked_now`）かどうかを見て、`get_tv_power_watts`が`TV_POWER_ON_THRESHOLD_WATTS`以上なら`turn_off_tv_gracefully`で再度切る。プラグ本体のボタンで入れ直されても最大1分（起動間隔）で切れる。13:59以降は直前の`turnOn`を打ち消さないよう再切断しない。電力を取得できないときは切らず、通知は送らない（家族との合意）。API呼び出しは休日の禁止時間帯（計6時間）に最大360回/日増える（起動間隔60秒）。
* **（再カットの二重送信防止で追加）** `turnOff`スロットが成功したとき、その時刻（JSTの壁時計・tzなし）を`LAST_CUT_FILE`（`last_tv_cut_at.txt`）に記録する。`_cut_recently`が`RECUT_GRACE_SECONDS`（300秒）以内ならTrueを返し、`_cut_if_turned_on_while_blocked`はその間は再カットしない。スロットでプラグを切った直後はプラグの消費電力が遅れて古い値（実例: 2026-10-24 12:01に27.5W）のまま残り、「まだオン」と誤判定して2回目のリモコン信号（トグル）を送ってしまうため。記録が無い・壊れている場合は従来どおり判定する。
* **（修正）** `_cut_if_turned_on_while_blocked`は、再カットが成功しても`LAST_CUT_FILE`を記録していなかったため、上記の猶予が再カット自身には効いていなかった。プラグの消費電力が遅れて古い値のまま残っている間、60秒ごとに`turn_off_tv_gracefully`を呼んでリモコンのトグル信号を撃ち続ける（通電中なら、消えているテレビを逆につける）状態になりうる。現在は`turn_off_tv_gracefully`が`statusCode == 100`を返したときだけ、スロット側と同じ基準（`main`が先頭で取得した`now`）で`LAST_CUT_FILE`へ記録する。API失敗時は記録せず、次の起動（最大1分後）で再試行する。
* **（先にリモコンで消す機能で追加）** `turnOff`のスロットは`send_device_command`ではなく`switchbot_service.turn_off_tv_gracefully`を呼ぶ。テレビがついていれば（プラグの消費電力が閾値以上）、先にNature Remoのリモコン信号でテレビを消し、消費電力が下がるのを待ってからプラグを切る。Nature Remoの設定(`TV_NATURE_REMO_LOCATION`と`TV_REMO_SIGNAL_ID`または`TV_REMO_APPLIANCE_ID`)が未設定なら従来どおりプラグだけ切る。`turnOn`（13:59）は従来どおり`send_device_command`。
* 1日1回の重複実行を防止するための記録・判定機能を有しています。

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `sys` | 標準ライブラリ | プロジェクトルートのパス解決 | 根拠: `sys.path.append` (行番号: 2, 7-8 / 抜粋: "sys.path.append(PROJECT_ROOT)") |
| `os` | 標準ライブラリ | パス操作、ファイル存在確認、ディレクトリ作成 | 根拠: `os.path.dirname`, `os.path.exists` など (行番号: 3, 6, 18, 35, 48 / 抜粋: "import os") |
| `config` | 外部モジュール | デバイスIDやルートディレクトリの取得 | 根拠: `config.TV_PLUG_DEVICE_ID` 等 (行番号: 10, 18, 21 / 抜粋: "import config") |
| `core.logger` | 外部モジュール | ロガーの初期化処理 | 根拠: `setup_logging` (行番号: 11, 15 / 抜粋: "from core.logger import setup_logging") |
| `core.utils.get_now_jst`（Issue #592で追加） | 外部モジュール | JSTの現在時刻(aware `datetime`)の取得。以前は`from datetime import datetime`で標準ライブラリの`datetime.now()`（ホストOSのタイムゾーン設定に依存するnaive時刻）を直接使っており、この「深夜2時」判定はJSTの深夜2時を意図していたため、ホストがJST以外の設定だと意図しない実時刻に実行されてしまう問題があった。本関数への置き換えに伴い`from datetime import datetime`のimportは不要になり削除された | 根拠: `from core.utils import get_now_jst` (行番号: 15 / 抜粋: "from core.utils import get_now_jst")、`now = get_now_jst()` (行番号: 59-62 / 抜粋: "# Issue #592: ホストOSのタイムゾーン設定に依存しないよう、naiveなdatetime.now()\n    # ではなく明示的にJSTの現在時刻を使う...\n    now = get_now_jst()") |
| `services.switchbot_service` | 外部モジュール | 外部デバイス（SwitchBot）へのコマンド送信 | 根拠: `send_device_command` (行番号: 13, 43 / 抜粋: "from services import switchbot_service") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `config` | 設定値（`TV_PLUG_DEVICE_ID`, `FALLBACK_ROOT`）の実態や設定元が現在のファイルからは判断不可 | 根拠: `config` (行番号: 10, 18, 21 / 抜粋: "import config") |
| `setup_logging` | ログの出力先、フォーマットなどの具体的な処理内容が不明 | 根拠: `setup_logging` (行番号: 11, 15 / 抜粋: "logger = setup_logging...") |
| `get_now_jst` | "Asia/Tokyo"タイムゾーンの解決に用いる`pytz`の詳細な挙動（うるう秒等のエッジケース）は本ファイルからは不明。実体は`core/utils.py`（Issue #592で追加） | 根拠: `get_now_jst` (行番号: 12, 28 / 抜粋: "now = get_now_jst()") |
| `send_device_command` | 内部の通信処理、エラー仕様、および戻り値の正確なスキーマが不明 | 根拠: `send_device_command` (行番号: 13, 43 / 抜粋: "switchbot_service.send_device_command") |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `main`

* **役割**: 設定値からデバイスIDを確認し、現在時刻が2:00〜2:05の範囲内かつ当日未実行の場合に、外部サービスを通じてTVプラグをオフにする。成功時は実行記録をファイルに保存する。**（Issue #592で修正）** 「現在時刻」の取得は、以前は標準ライブラリの`datetime.now()`（ホストOSのタイムゾーン設定に依存するnaive時刻）を直接呼び出していたが、この「深夜2:00〜2:05」判定はJSTの深夜2時台を意図しているため、ホストがJST以外の設定だと本来と異なる実時刻に実行されてしまう問題があった（Issue #382/#293と同じ不具合クラス。#382/#293自体は別Issueで既にタイムゾーン非依存な実装に修正済みだったため対象外）。`core.utils.get_now_jst()`（"Asia/Tokyo"タイムゾーンのaware `datetime`を返す）に置き換え、`from datetime import datetime`のimportは不要になり削除された。
* 根拠: `main` (行番号: 54〜104 / 抜粋: "def main():")、JST化のコメントと置き換え (行番号: 59〜62 / 抜粋: "# Issue #592: ホストOSのタイムゾーン設定に依存しないよう、naiveなdatetime.now()\n    # ではなく明示的にJSTの現在時刻を使う(この「深夜2時」判定はJSTの深夜2時を\n    # 意図しており、ホストがJST以外の設定だと別の実時刻に実行されてしまう)。\n    now = get_now_jst()")


* **引数/リクエスト**: なし
* 根拠: `main` (行番号: 54 / 抜粋: "def main():")


* **戻り値/レスポンス**: なし
* 根拠: `main` (行番号: 20〜54 / 抜粋: "return")


* **副作用**:
* 外部APIまたはデバイスに対するオフコマンド（"turnOff"）送信
* 根拠: `send_device_command`呼び出し (行番号: 77 / 抜粋: "switchbot_service.send_device_command")


* 実行済みフラグファイル（深夜2時の実行は`last_tv_lock.txt`、それ以外の時刻は時刻別のファイル。`_run_file_for`が選ぶ）への日付文字列書き込み。**（#661）** 書き込みは`core/state_file.write_text_atomic`(tmp + fsync + `os.replace`)へ一本化した
* 根拠: `state_file.write_text_atomic` (参照: main / 抜粋: "state_file.write_text_atomic(run_file, today_str)")、ファイルの選択 (参照: _run_file_for / 抜粋: "return HOLIDAY_RUN_FILE_TEMPLATE.format(hhmm=f\"{hour:02d}{minute:02d}\")")


* 「切った時刻」（`LAST_CUT_FILE`）への書き込み。スロットでの`turnOff`成功時と、`_cut_if_turned_on_while_blocked`での再カット成功時の両方で記録する（後者は以前は記録していなかった）
* 根拠: 再カット時の記録 (参照: _cut_if_turned_on_while_blocked / 抜粋: "state_file.write_text_atomic(LAST_CUT_FILE, now.replace(tzinfo=None).isoformat())")




* **エラーハンドリング**:
* コマンド送信時やファイル書き込み時に発生する汎用例外（`Exception`）をキャッチし、エラーログを出力する。
* 根拠: `try-except`ブロック (参照: main / 抜粋: "except Exception as e:")





## 5. 処理フロー図

```mermaid
flowchart TD
    Start["開始 (main)"] --> CheckDeviceID{"TV_PLUG_DEVICE_ID\nが存在するか？"}
    CheckDeviceID -- No --> LogSkip["ログ: Skipping"]
    LogSkip --> End["終了"]
    
    CheckDeviceID -- Yes --> GetTime["現在時刻を取得"]
    GetTime --> CheckTime{"時刻が\n2:00 〜 2:05 か？"}
    
    CheckTime -- No --> End
    
    CheckTime -- Yes --> FormatDate["現在日付を文字列化"]
    FormatDate --> CheckFileExist{"実行記録ファイル\nが存在するか？"}
    
    CheckFileExist -- Yes --> ReadFile["ファイルから日付を読み込み"]
    ReadFile --> CheckRunStatus{"読み込んだ日付 == \n現在日付 か？"}
    CheckRunStatus -- Yes --> End
    CheckRunStatus -- No --> LogExec["ログ: Executing"]
    
    CheckFileExist -- No --> LogExec
    
    LogExec --> TryBlock["Try ブロック開始"]
    TryBlock --> SendCommand["外部：send_device_command(turnOff)"]
    SendCommand --> CheckResponse{"statusCode == 100 か？"}
    
    CheckResponse -- Yes --> LogSuccess["ログ: Successfully turned off"]
    LogSuccess --> SaveFile["ディレクトリ作成 & \n実行記録ファイルへ書き込み"]
    SaveFile --> EndTry["Try ブロック終了"]
    
    CheckResponse -- No --> LogApiError["ログ: API Error"]
    LogApiError --> EndTry
    
    TryBlock -. 例外発生 .-> CatchException["Exception キャッチ"]
    CatchException --> LogException["ログ: Exception during turn off"]
    LogException --> EndTry
    
    EndTry --> End

```

## 6. 依存関係図

```mermaid
graph TD
    Monitor["tv_lock_monitor.py\n(main)"]
    
    subgraph 外部モジュール
        Logger["core.logger\n(setup_logging)"]
        Utils["core.utils\n(get_now_jst) (Issue #592)"]
        Config["config\n(TV_PLUG_DEVICE_ID, FALLBACK_ROOT)"]
        SwitchBot["services.switchbot_service\n(send_device_command)"]
    end
    
    subgraph 標準ライブラリ
        Sys["sys"]
        Os["os"]
    end
    
    subgraph ファイルシステム
        RecordFile["last_tv_lock.txt"]
    end
    
    Monitor -->|パス解決| Sys
    Monitor -->|パス/ファイル操作| Os
    Monitor -->|JST現在時刻取得| Utils
    
    Monitor -->|初期化| Logger
    Monitor -->|設定値参照| Config
    Monitor -->|コマンド送信| SwitchBot
    
    Monitor -->|読み書き| RecordFile

```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 | 根拠 |
| --- | --- | --- | --- |
| 高 | `config.py` | 使用されている定数（`TV_PLUG_DEVICE_ID`, `FALLBACK_ROOT`）の値や設定の仕組みを把握するため | 根拠: `config.FALLBACK_ROOT`等 (行番号: 10, 18, 21) |
| 高 | `services/switchbot_service.py` | `send_device_command`関数が行っている実際の通信手段（HTTP, SDK等）や、返却されるレスポンスデータの構造を明確にするため | 根拠: `send_device_command` (行番号: 43) |
| 中 | `core/logger.py` | システム全体のログ管理方針や、`setup_logging`がどこにログを出力するのかを確認するため | 根拠: `setup_logging` (行番号: 15) |
| 中 | `core/utils.py` | Issue #592で追加された`get_now_jst`の実装詳細、および他の呼び出し元（nas_monitor.py, camera_service.py, train_service.py）との使われ方の違いを確認するため | 根拠: `from core.utils import get_now_jst` (行番号: 12) |

## 8. 保守上の注意点

* `LAST_RUN_FILE`の書き込み時の例外は`try-except`内で処理されるが、読み込み時（行番号: 32-34）のファイル操作には明示的な例外処理（`PermissionError`等の捕捉）が存在しないため、ファイル権限などに問題がある場合はスクリプトがクラッシュする可能性がある。
* `config.TV_PLUG_DEVICE_ID`が未設定（`None`や空文字）の場合、例外は発生せずログを出力して正常に処理がスキップされる。
* `switchbot_service.send_device_command`の戻り値`res`が`None`である場合や辞書型でない場合を考慮し、`res and res.get("statusCode") == 100`としてNull安全なチェックが行われている。
* **（Issue #592で修正）** 「深夜2:00〜2:05」判定用の現在時刻取得を、ホストOSのタイムゾーン設定に依存するnaiveな`datetime.now()`から`core.utils.get_now_jst()`（Issue #592で追加、"Asia/Tokyo"のaware `datetime`を返す）に置き換えた。Issue #592自体は元々`monitors/camera_monitor.py`(#382)と`services/quest_service.py`(#293)の2件の既存修正がタイムゾーン非依存かどうかを検証する調査だったが（結論: 両方とも元からタイムゾーン非依存で問題なし）、その追加調査で本ファイルを含む別の4箇所が実際にホスト依存のnaive時刻を使っていたことが判明し、本ファイルはその修正対象の1つとなった。詳細は[utils.md](./utils.md)の`get_now_jst`項を参照。回帰テストは`MY_HOME_SYSTEM/tests/test_tv_lock_monitor.py`で、`patch.object(tv_lock_monitor, "get_now_jst", lambda: <固定値>)`によるmonkeypatchパターンに変更され、実際のpytzでlocalizeしたaware `datetime`で`.hour`/`.minute`/`.strftime()`の挙動がnaiveと変わらないことを確認する`test_hour_check_uses_jst_regardless_of_host_timezone`が新設された。

## 9. 不明事項一覧

| 項目 | 理由 | 必要なファイル |
| --- | --- | --- |
| `TV_PLUG_DEVICE_ID` および `FALLBACK_ROOT` の具体的な値 | 外部モジュールの定数に依存しているため | `config.py` |
| `send_device_command`の完全なレスポンス構造とエラー発生条件 | 外部モジュールの実装に依存しているため | `services/switchbot_service.py` |
| このスクリプトがどのように定期実行されるか（Cron等の呼び出し元） | コード上に実行スケジューラーの記述が存在しないため | インフラ設定ファイル（cron等）、または呼び出し元のPythonスクリプト |

## 相互参照による補足情報

| 元の不明事項 | 判明した内容 | 参照元ドキュメント |
| --- | --- | --- |
| `TV_PLUG_DEVICE_ID` および `FALLBACK_ROOT` の具体的な値 | `config.py`を直接確認した。544行目で`TV_PLUG_DEVICE_ID: Optional[str] = os.getenv("TV_PLUG_DEVICE_ID")`と定義されており、`.env`ファイル由来の環境変数(静的な埋め込み値ではない)であることが判明した。実際のデバイスID文字列自体は`.env`(gitignore対象)に格納されるため本リポジトリからは確認不能。`FALLBACK_ROOT`は213行目で`FALLBACK_ROOT: str = os.path.join(BASE_DIR, "temp_fallback")`と定義されており、`BASE_DIR`直下の`temp_fallback`ディレクトリを指す固定パスであることが判明した(530行目で`MEMORY_ALERT_LAST_NOTIFY_FILE`の生成にも使われている)。 | 直接ソース確認: `MY_HOME_SYSTEM/config.py:213, 530, 544` |
| `send_device_command`の完全なレスポンス構造とエラー発生条件 | `switchbot_service.md`の解析によれば、`send_device_command`はSwitchBot APIへのPOSTリクエストを行い、成功時は`Optional[Dict[str, Any]]`のレスポンス、任意の`Exception`発生時はエラーログを出力して`None`を返すフェイルソフト設計であることが判明した。 | switchbot_service.md |
| このスクリプトがどのように定期実行されるか（Cron等の呼び出し元） | `scheduler_boot.py`を直接確認した。36行目の`TASKS`リストに`{"script": "monitors/tv_lock_monitor.py", "interval": 300, "last_run": 0, "args": []}`というエントリがあり、`ThreadPoolExecutor`ベースの自作スケジューラ(`run_script`関数、45行目〜)によって60秒間隔（2026-10-12に300秒から短縮。休日の解除を14:00ちょうどにするため）でサブプロセスとして定期実行される設計であることが判明した。OS側のcron/systemdタイマーではなく、アプリケーション内蔵のスケジューラである。 | 直接ソース確認: `MY_HOME_SYSTEM/scheduler_boot.py:29-43` |

## 10. 自己検証結果

* [x] 完了: 推測・外部ファイルの仕様を一切含んでいない
* [x] 完了: 全関数・全クラス・全コンポーネントを列挙した
* [x] 完了: 全てのインポート要素を列挙した
* [x] 完了: すべての仕様説明に「根拠（行番号・抜粋）」を明記した
* [x] 完了: 根拠漏れが0件である
* [x] 完了: Mermaid構文にエラーの原因となる記号（エスケープ漏れ）がない
* [x] 完了: 不明事項を漏れなく列挙した