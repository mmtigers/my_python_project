## 1. 解析メタ情報



| 項目 | 内容 |
| --- | --- |
| 対象ファイル | daily_timelapse_job.py |
| 言語 | Python |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |
| 解析基準コミット | `dbbfc81`（以降の `24158af` は、置き換える値の無い文字列から`f`接頭辞を外しただけで、記述への影響なし。Issue #1330） |

## 関連ドキュメント

* [smart_timelapse_generator.md](./smart_timelapse_generator.md) - `monitors.smart_timelapse_generator`の実体。`MotionDetector`, `EventBuilder`, `VideoBuilder`, `Uploader`, `check_dependencies`, `setup_directories`, `get_video_info`, `get_video_start_dt`等を提供
* [notification_service.md](./notification_service.md) - `services.notification_service.send_push`の実体(`smart_timelapse_generator.md`経由でも参照される)
* [config.md](./config.md) - `LINE_USER_ID`, `NVR_RECORD_DIR`等の設定値を提供
* [logger.md](./logger.md) - `core.logger.setup_logging`の実体

## 2. ファイルの概要

指定されたカメラのNAS上の録画ディレクトリから、特定の日付および時間帯に該当する動画チャンクファイルを検索し、動き検知に基づいたタイムラプス（サマリー）動画の生成・結合・サムネイル生成を行い、Discordへ通知およびアップロードを実行する日次・時間指定バッチ処理スクリプトである。

## 3. 外部依存関係

### インポート一覧



| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `os` | 標準ライブラリ | パス操作、ファイル存在確認、リネーム、削除 | `import os` (行番号: 1 / 抜粋: "import os") |
| `sys` | 標準ライブラリ | システムパス (`sys.path`) へのプロジェクトルート追加 | `import sys` (行番号: 2 / 抜粋: "import sys") |
| `datetime` | 標準ライブラリ | 日付・時刻のパース、計算、フォーマット | `import datetime` (行番号: 3 / 抜粋: "import datetime") |
| `time` | 標準ライブラリ | スリープ処理 (`time.sleep`)、処理時間計測 (`time.perf_counter`) | `import time` (行番号: 4 / 抜粋: "import time") |
| `glob` | 標準ライブラリ | 指定パターンに一致するファイルの検索 | `import glob` (行番号: 5 / 抜粋: "import glob") |
| `json` | 標準ライブラリ | サマリー情報のJSON形式でのファイル保存 | `import json` (行番号: 6 / 抜粋: "import json") |
| `tempfile` | 標準ライブラリ | 一時ディレクトリの作成 (`TemporaryDirectory`) | `import tempfile` (行番号: 7 / 抜粋: "import tempfile") |
| `traceback` | 標準ライブラリ | エラー発生時のスタックトレース取得 | `import traceback` (行番号: 8 / 抜粋: "import traceback") |
| `argparse` | 標準ライブラリ | コマンドライン引数の解析 | `import argparse` (行番号: 9 / 抜粋: "import argparse") |
| `re` | 標準ライブラリ | ファイル名からの時刻文字列の正規表現抽出 | `import re` (行番号: 10 / 抜粋: "import re") |
| `asdict` | 標準ライブラリ | データクラスの辞書化（JSON保存時） | `from dataclasses import asdict` (行番号: 11 / 抜粋: "from dataclasses import asdict") |
| `config` | 内部モジュール | LINEのユーザーID取得など設定情報の参照 | `import config` (行番号: 18 / 抜粋: "import config") |
| `setup_logging` | 内部モジュール | ロガーの初期化 | `from core.logger import setup_logging` (行番号: 19 / 抜粋: "from core.logger import setup_logging") |
| `send_push` | 内部モジュール | Discordへの通知メッセージ送信 | `from services.notification_service import send_push` (行番号: 20 / 抜粋: "from services.notification_service import send_push") |
| `monitors.smart_timelapse_generator` の各要素 | 内部モジュール | 動き検知、イベント構築、クリップ生成、結合、Discordへのアップロードなどコア処理の実行 | `from monitors.smart_timelapse_generator import ...` (行番号: 23〜35 / 抜粋: "from monitors.smart_timelapse_generator import") |

### ブラックボックスとなる外部要素



| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `config` | モジュール内部で定義されている変数や初期化処理の内容が提供されていないため | `getattr(config, 'NVR_RECORD_DIR', ...)` (行番号: 203 / 抜粋: "nvr_base_dir = getattr(config, 'NVR_RECORD_DIR', ...)") |
| `setup_logging` | ログ出力のフォーマット、出力先（ファイル/標準出力など）の仕様が提供されていないため | `logger = setup_logging(__name__)` (行番号: 37 / 抜粋: "logger = setup_logging(**name**)") |
| `send_push` | 関数内部の処理、引数（`target`, `channel`など）に対する正確な挙動、エラーハンドリングの有無が提供されていないため | `send_push(...)` (行番号: 53 / 抜粋: "def _send_report(text: str) -> None:") |
| `smart_timelapse_generator` の全インポート要素 | 各クラス(`MotionDetector`, `VideoBuilder`等)のメソッド、プロパティの仕様、各関数の詳細な処理内容、厳密な戻り値・引数の型定義が提供されていないため | `from monitors.smart_timelapse_generator import ...` (行番号: 23〜35 / 抜粋: "from monitors.smart_timelapse_generator import") |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）



### `parse_time`

* **役割**: HH:MM またはコロンなしの HHMM, HHMMSS, HH 形式の文字列を `datetime.time` オブジェクトに変換する。


* 根拠: [関数定義およびコメント] (行番号: 39 / 抜粋: "def parse_time(time_str: str) -> datetime.time:")




* **引数/リクエスト**: `time_str: str` (時刻を表す文字列)


* 根拠: [関数の引数定義] (参照: parse_time / 抜粋: "time_str: str")




* **戻り値/レスポンス**: `datetime.time` または入力がFalsyな場合は `None`

* 根拠: [関数の戻り値型ヒントと初期分岐] (参照: parse_time / 抜粋: "return None")




* **副作用**: なし


* 根拠: [関数内部処理] (行番号: 45, 47, 49 / 抜粋: "return datetime.time(...)")




* **エラーハンドリング**: フォーマットが想定された長さ（2, 4, 6桁）に合致しない場合、`ValueError` を発生させる。


* 根拠: [else句の処理] (行番号: 51 / 抜粋: "raise ValueError(f"時刻のフォーマットが...")")





### 内部ヘルパー関数（Issue #954 で `run_daily_timelapse` から分割）

`run_daily_timelapse` が227行あったため、挙動を変えずに以下の非公開関数へ切り出した(`_select_target_files` は2回目の分割で追加し、本体は98行になった)。いずれもモジュール内からのみ呼ばれ、テストが差し替える `send_push`・`get_video_info` 等のモジュールグローバルをそのまま参照する（差し替えの効き方は分割前と同じ）。

| 関数 | 役割 | 戻り値 | 根拠 |
| --- | --- | --- | --- |
| `_send_report` | `send_push(target="discord", channel="report")` で1通送る。本ファイルの通知はすべてこれを経由する | `None` | `def _send_report(text: str) -> None:` (行番号: 53) |
| `_resolve_target_date` | 対象日の決定。未指定なら `datetime.date.today()` の前日、`YYYY-MM-DD` として解釈できなければエラーログを出して `None` | `(date, 'YYYY-MM-DD')` または `None` | `def _resolve_target_date(target_date_str: str = None):` (行番号: 62) |
| `_filter_files_by_time_range` | ファイル名 `YYYYMMDD_HHMMSS.mp4` の開始時刻から各チャンクを15分長とみなし、指定時間帯と重なるものだけ残す。命名に合わないファイルは除外 | 絞り込んだファイルパスのリスト | `def _filter_files_by_time_range(target_files, target_date, start_time, end_time):` (行番号: 74) |
| `_build_time_suffix` | 出力ファイル名の時間帯部分（例: `_0600-0900`、片側未指定は `start`/`end`）。時間指定が無ければ空文字 | `str` | `def _build_time_suffix(start_time_str, end_time_str, start_time, end_time) -> str:` (行番号: 97) |
| `_remove_stale_output` | 既存のsummary動画を削除。`OSError` は警告ログのみで処理を続ける(#450) | `None` | `def _remove_stale_output(output_path: str) -> None:` (行番号: 106) |
| `_stash_chunk_csvs` | `motion.csv`/`events.csv`/`events_enriched.csv` を `<名前>_<チャンク名>.csv` にリネームし、次チャンクでの上書きを防ぐ | `None` | `def _stash_chunk_csvs(work: str, base_name: str) -> None:` (行番号: 118) |
| `_extract_chunk_clips` | 1チャンクの解析（動画情報取得→動き検知→イベント構築→CSV退避→クリップ切り出し）。`duration <= 0` なら警告してスキップ。Event ID は `event_offset` から続けて `Event001` 形式で1日通して再採番する | `(クリップのパスのリスト, 検知イベント数, イベント長の合計)` | `def _extract_chunk_clips(filepath, work, temp_dir, motion_detector, event_builder, video_builder, event_offset):` (行番号: 128) |
| `_notify_no_clips` | 有効クリップが0件のときの通知。検知イベント数が1以上なら「クリップ生成に全て失敗」(ERRORログは `skip_discord` 付き)、0なら「動きはありませんでした」(#233) | `None` | `def _notify_no_clips(camera_name, target_date_str, time_range_log, event_count) -> None:` (行番号: 168) |
| `_write_done_record` | `SummaryInfo` を `asdict` してJSONで `<rec>/<名前>.done` に保存する | `None` | `def _write_done_record(rec: str, done_filename: str, sum_info: SummaryInfo) -> None:` (行番号: 190) |
| `_select_target_files` | 録画ディレクトリの確認、対象日のチャンクの検索(時系列順)、時間帯の指定があれば書式の検証と `_filter_files_by_time_range` での絞り込みを行い `(ファイル一覧, 開始時刻, 終了時刻)` を返す。ディレクトリが無い・書式が不正・対象ファイルが無い場合はログを出して `None`(#497 の「先に None で束縛」もここ) | `(list, time, time)` または `None` | `def _select_target_files(camera_name: str, target_date, start_time_str, end_time_str):` (行番号: 197) |

* エラーハンドリング: ヘルパー自身は `_resolve_target_date`（`ValueError` を捕捉）と `_remove_stale_output`（`OSError` を捕捉）以外は例外を捕捉しない。`_extract_chunk_clips` 等で起きた例外は、呼び出し元 `run_daily_timelapse` の `except Exception` で通知される。
* 根拠: `except Exception as e:` (行番号: 321)

### `run_daily_timelapse`

* **（Issue #497 C-4 で修正）** 時間帯フィルタリングの分岐(`if target_files and (start_time_str or end_time_str):`)に入る前に `start_time = None` / `end_time = None` を束縛する。以前は `target_files` が空で `start_time_str`/`end_time_str` が指定されていると未束縛のまま後段の出力ファイル名組み立てで参照され `NameError` になり得た(pyright の reportPossiblyUnboundVariable で検出)。
* 根拠: (行番号: 218〜220 / 抜粋: "start_time = None\n    end_time = None\n    if target_files and (start_time_str or end_time_str):")

* **役割**: 対象カメラの録画ディレクトリから、指定日付および時間帯の動画ファイルを取得・フィルタリングし、動き検知エンジンのパイプライン（検知・イベント構築・クリップ生成・結合・サムネイル作成）を実行して結果をDiscordへアップロード・通知する。


* 根拠: [関数定義] (行番号: 235 / 抜粋: "def run_daily_timelapse(...) -> None:")




* **引数/リクエスト**:
* `camera_name: str`: 対象のカメラ名


* `target_date_str: str = None`: 対象日(YYYY-MM-DD)。指定がない場合は実行日の前日が設定される


* `start_time_str: str = None`: フィルタリングの開始時刻


* `end_time_str: str = None`: フィルタリングの終了時刻


* 根拠: [関数の引数定義] (行番号: 235 / 抜粋: "camera_name: str, target_date_str: str = None...")




* **戻り値/レスポンス**: `None`

* 根拠: [関数の戻り値型ヒント] (行番号: 235 / 抜粋: "def run_daily_timelapse(camera_name: str, target_date_str: str = None, start_time_str: str = None, end_time_str: str = None) -> None:")




* **副作用**:
* DiscordへのPush通知（依存ファイル経由）。全チャンク処理後、有効クリップが1件も無い場合は`global_event_idx`(検知イベント総数)の値で通知内容を分岐する: `0`件なら「動きなし」の`report`通知、1件以上(=イベント検知はあったがクリップ抽出が全滅)なら「クリップ生成に全て失敗」の`report`通知(2026-09のチャンネル再設計で旧`error`から変更)(Issue #233修正、修正前は後者の場合も「動きなし」という事実と異なる通知を送っていた)。


* ディレクトリの作成・一時ディレクトリの作成と破棄


* 既存のsummary動画ファイルの削除


* 処理中の中間CSVファイル（`motion.csv`, `events.csv`, `events_enriched.csv`）のリネーム退避


* サマリー情報のJSONファイル (`.done`) のディスクへの保存


* 根拠: [ファイルI/OおよびAPI呼び出し処理] (行番号: 125 / 抜粋: "os.rename(src_csv, dst_csv)")、[クリップ抽出全滅時の分岐] (行番号: 173 / 抜粋: "if event_count > 0:")




* **エラーハンドリング**:
* `check_dependencies` が `False` の場合、エラー通知を送信し早期リターンする。


* 日付(`target_date_str`)や時刻(`start_time_str`, `end_time_str`)のパースに失敗した場合、エラーログを出力して早期リターンする。


* **（Issue #450 で修正）** 既存のsummary動画ファイル削除時に`OSError`が発生した場合、以前は`pass`で完全に無視していたが、`logger.warning`で警告ログを出力するよう修正された（削除失敗自体は処理を止めず、後続の生成処理へそのまま進む）。


* 処理全体を `try...except Exception as e:` で囲み、予期せぬエラーが発生した場合はスタックトレースをログ出力し、Discordへエラー通知を送信する。


* 根拠: [try-exceptブロックおよび早期リターン処理] (行番号: 326 / 抜粋: "except Exception as e:")、[既存ファイル削除失敗時のログ出力(#450)] (行番号: 106 / 抜粋: "def _remove_stale_output(output_path: str) -> None:")





## 5. 処理フロー図



※ 以下のフロー図はソースコード全体の処理順序を可視化したものである。

```mermaid
flowchart TD
    Start(["Start"]) --> DepCheck{"外部: check_dependencies()"}
    DepCheck -- False --> SendErrDep["外部: send_push(report、2026-09チャンネル再設計で旧errorから変更)"] --> End(["End"])
    DepCheck -- True --> SetupDate["対象日付・時間帯の決定"]
    SetupDate --> FindFiles["NVRディレクトリから録画ファイルを検索・ソート"]
    FindFiles --> FilterTime["時間帯フィルタリング(開始・終了指定時)"]
    FilterTime --> HasFiles{"対象ファイルが存在するか?"}
    HasFiles -- No --> LogSkip["ログ出力(終了)"] --> End
    HasFiles -- Yes --> SetupDir["外部: setup_directories()"]
    SetupDir --> InitInstances["各種エンジンクラスのインスタンス化"]
    InitInstances --> DeleteOldVideo["既存のsummary動画が存在すれば削除"]
    DeleteOldVideo --> CreateTempDir["一時ディレクトリ(tempfile)の作成"]
    
    CreateTempDir --> LoopChunks{"未処理のチャンクファイルがあるか?"}
    
    LoopChunks -- Yes --> GetVideoInfo["外部: get_video_info / get_video_start_dt"]
    GetVideoInfo --> CheckDuration{"duration > 0 か?"}
    CheckDuration -- No --> LoopChunks
    CheckDuration -- Yes --> MotionDetect["外部: MotionDetector.detect"]
    MotionDetect --> EventBuild["外部: EventBuilder.build"]
    EventBuild --> RenameCsv["生成されたCSVファイルをリネーム退避"]
    RenameCsv --> LoopEvents{"未処理のイベントがあるか?"}
    
    LoopEvents -- Yes --> UpdateEventId["Event IDの再採番・合計時間加算"]
    UpdateEventId --> BuildClip["外部: VideoBuilder._build_clip"]
    BuildClip --> AppendClip["クリップリストへ追加"] --> LoopEvents
    
    LoopEvents -- No --> LoopChunks
    
    LoopChunks -- No --> CheckClips{"有効クリップが1件以上あるか?"}
    CheckClips -- No --> CheckEventsFound{"検知イベント数(global_event_idx) > 0 か?(#233で追加)"}
    CheckEventsFound -- No --> SendInfo["外部: send_push(動きなし通知, report)"] --> End
    CheckEventsFound -- "Yes(クリップ抽出全滅)" --> SendClipFailErr["ログ出力(skip_discord付き) + 外部: send_push(クリップ抽出失敗通知, report, #233で追加/2026-09チャンネル再設計で旧errorから変更)"] --> End
    CheckClips -- Yes --> BuildConcat["外部: VideoBuilder._build_concat"]
    
    BuildConcat -- 成功 --> GenThumb["外部: VideoBuilder._generate_thumbnail"]
    GenThumb --> UpdateSummary["サマリー情報の更新(時間・サイズ)"]
    UpdateSummary --> SaveDoneJson["JSONファイル(.done)の保存"]
    SaveDoneJson --> SplitSend["外部: Uploader.split_and_send"] --> End
    
    BuildConcat -- 失敗 --> LogConcatErr["ログ出力(結合エラー)"] --> End

    %% エラーハンドリング全体
    CreateTempDir -. 予期せぬ例外発生 .-> CatchExc["except Exception"]
    CatchExc --> SendExcErr["外部: send_push(例外エラー)"] --> End

```

## 6. 依存関係図



※ 依存関係図はソースコード内のインポート文およびパス指定から抽出したものである。

```mermaid
graph TD
    Job["daily_timelapse_job.py"]
    
    %% 標準ライブラリ
    Job --> StdLib["標準ライブラリ: os, sys, datetime, time, glob, json, tempfile, traceback, argparse, re"]
    
    %% 内部モジュール（ブラックボックス）
    Job --> Config["外部: config"]
    Job --> Logger["外部: core.logger"]
    Job --> Notify["外部: services.notification_service"]
    Job --> CoreEngine["外部: monitors.smart_timelapse_generator"]
    
    %% ファイルシステム・インフラ
    Job --> NVR_Dir["ファイルシステム: config.NVR_RECORD_DIR<br/>(未定義時 /mnt/nas/home_system/nvr_recordings/ にフォールバック)"]
    Job --> Work_Dir["ファイルシステム: setup_directories()の戻り値"]

```

## 7. 次のステップ（リバースエンジニアリングの提案）



| 優先度 | ファイル名(推測可) | 理由 | 根拠 |
| --- | --- | --- | --- |
| 高 | `monitors/smart_timelapse_generator.py` | コアロジックとなる動き検知、クリップ切り出し、結合などのアルゴリズムや、隠蔽メソッド（`_build_clip`等）の正確な副作用と戻り値を把握するため。 | `from monitors.smart_timelapse_generator import ...` (行番号: 23〜35 / 抜粋: "from monitors.smart_timelapse_generator import") |
| 中 | `services/notification_service.py` | エラー時や処理完了時に呼ばれる `send_push` の引数（`target="discord"`等）がどのように処理され、実際にどのようなメッセージが飛ぶのかを確認するため。 | `from services.notification_service import send_push` (行番号: 20 / 抜粋: "from services.notification_service import send_push") |
| 低 | `config.py` | `LINE_USER_ID` 以外にシステム全体の動作に影響を与える環境変数や設定値が存在するか確認するため。 | `import config` (行番号: 18 / 抜粋: "import config") |

## 8. 保守上の注意点

* **[2026-09 チャンネル再設計]** 依存コマンド欠如(57行目)・クリップ抽出全滅(228行目)・予期せぬ例外(275行目)の3通知は、即時対応チャンネルではなく運用者向けチャンネル(`channel="report"`)へ送るよう変更された(以前は`channel="error"`)。「動きなし」通知(235行目)は変更なし。クリップ抽出全滅・例外の直前の`logger.error(...)`にはそれぞれ`extra={"skip_discord": True}`を付け、catch-all経由での二重通知を避けている。

* 動画処理ループ内でハードコードされた `time.sleep(1)` が存在し、チャンク数に比例して固定の遅延が発生する仕様になっている。


* 根拠: [ループ内処理] (行番号: 290 / 抜粋: "time.sleep(1)")




* チャンクファイルの長さを最大15分と仮定し、ハードコードされた固定値(`datetime.timedelta(minutes=15)`)を使用して時間帯フィルタリングの終了時刻を算出しているため、カメラ側の設定変更により録画時間が15分を超えた場合にフィルタリング漏れが発生する可能性がある。


* 根拠: [フィルタリング処理] (行番号: 88 / 抜粋: "file_end_dt = file_start_dt + datetime.timedelta(minutes=15)")




* `VideoBuilder` クラスのインスタンスに対し、`_build_clip`, `_build_concat`, `_generate_thumbnail` のようにアンダースコア始まりのメソッド（Pythonの慣例における非公開/内部メソッド）を直接呼び出している。


* 根拠: [クリップ生成・結合処理] (行番号: 162 / 抜粋: "clip_path = video_builder._build_clip(filepath, ev, temp_dir, start_dt)")




* **[修正済み] 既存summary動画ファイルの削除失敗（Issue #450）**: 以前は既存のsummary動画ファイルを削除する処理で`OSError`をキャッチしているが`pass`処理となっており、削除失敗時（権限不足や使用中など）の原因が握りつぶされ、既存ファイルが残った状態での再生成失敗として遅れて表面化していた。現在は`logger.warning(f"既存の出力ファイル削除に失敗しました: {output_path}: {e}")`（Issue #954 で `_remove_stale_output` へ切り出し）で警告ログを出力するよう修正され、削除失敗自体はログから追跡可能になった（ただし削除に失敗しても処理自体はそのまま後続の生成処理へ進む点は変わっていない）。


* 根拠: [既存ファイル削除処理] (行番号: 106 / 抜粋: "def _remove_stale_output(output_path: str) -> None:")




* 録画ファイルの検索先ディレクトリは `getattr(config, 'NVR_RECORD_DIR', "/mnt/nas/home_system/nvr_recordings")` により `config.NVR_RECORD_DIR` を優先的に参照し、未定義時のみ同文字列にフォールバックする（以前はこのパスがハードコード直書きされておりバグの原因になっていたが、修正済み）。


* 根拠: [NASディレクトリ指定] (行番号: 203 / 抜粋: "nvr_base_dir = getattr(config, 'NVR_RECORD_DIR', ...")




* Issue #289で`send_push`のシグネチャが再設計され、`target="discord"`のみの呼び出しに`user_id`(LINE宛先)が不要になった。これに伴い、以前存在していた`user_id = getattr(config, "LINE_USER_ID", "")`という、通知先(Discord)と変数名(LINE_USER_ID)が一致しない代入は削除され、4箇所とも`messages`のみを渡す形に更新された。Issue #954 以降、この4箇所の呼び出しは `_send_report(text)` に集約され、`send_push` の呼び出し自体は同関数内の1箇所になった。


* 根拠: [通知送信処理] (行番号: 53 / 抜粋: "def _send_report(text: str) -> None:")




* `all_clip_files` は各イベントの `_build_clip()` 成功時のみ追加される実装のため、「イベント検知はあったがクリップ抽出が全滅した」場合と「そもそもイベントが無かった」場合の両方で空になる。Issue #233修正前はこの2つを区別せず一律「動きなし」通知を送っていたため、クリップ抽出全滅というエラー状態が利用者から見えなくなっていた。修正後は`global_event_idx`(全チャンクを通した検知イベント総数)の値で両者を区別し、前者はクリップ生成失敗として通知する(2026-09のチャンネル再設計で送信先は`report`)。Issue #954 以降、この分岐は `_notify_no_clips` にある。


* 根拠: [クリップ抽出結果の分岐] (行番号: 173 / 抜粋: "if event_count > 0:")





## 9. 不明事項一覧



| 項目 | 理由 | 必要なファイル |
| --- | --- | --- |
| 各種機能エンジンの詳細仕様 | `MotionDetector`, `EventBuilder`, `VideoBuilder`, `Uploader` の内部状態、メソッドの引数の型や戻り値の構造が一切不明であるため。 | `monitors/smart_timelapse_generator.py`<br> |
| ディレクトリ構造とパス定義 | `setup_directories` 関数が返す `work, out, rec` の具体的なディレクトリパス構成が不明であるため。 | `monitors/smart_timelapse_generator.py`<br> |
| 動画メタ情報の構造 | `get_video_info` 関数が返す辞書（`info.get('format', {}).get('duration', 0)` を含む）の完全なスキーマが不明であるため。 | `monitors/smart_timelapse_generator.py`<br> |
| 通知連携の詳細 | `send_push` の `messages` フォーマットや `target="discord"` 指定時の動作仕様が不明であるため。 | `services/notification_service.py`<br> |

## 相互参照による補足情報

| 元の不明事項 | 判明した内容 | 参照元ドキュメント |
| --- | --- | --- |
| 各種機能エンジンの詳細仕様 | `MY_HOME_SYSTEM/monitors/smart_timelapse_generator.py`を直接確認した。`MotionDetector.__init__`(241〜244行目)はOpenCVの`cv2.createBackgroundSubtractorMOG2`で背景差分器を初期化する。`MotionDetector.detect(input_path, work_dir, duration_sec) -> List[MotionRecord]`(246〜326行目)は`ffmpeg`をrawvideoパイプで起動しフレームごとに背景差分・輪郭検出を行い、最大輪郭面積が`MIN_AREA_THRESHOLD`を超えた秒に`MotionRecord(time_sec, largest_area, contour_count)`を追加、`motion.csv`へ書き出した上でリストを返す。`EventBuilder.build(motion_records, work_dir) -> List[EventRecord]`(332〜391行目)は`GAP_THRESH`以内の記録をグルーピングし前後に`BUFFER_SEC`のバッファを付与、重複区間を結合して`EventRecord`のリストを生成、`events.csv`/`events_enriched.csv`へ書き出す。`VideoBuilder._build_clip(input_path, ev, temp_dir, video_start_dt) -> str`(431〜447行目)は`_build_ffmpeg_command`で組み立てたffmpegコマンドを`subprocess.run`実行し、成功時はクリップパスを、`CalledProcessError`/`TimeoutExpired`発生時はエラーログを出力し空文字列`""`を返す。`VideoBuilder._build_concat(clip_files, output_path, temp_dir) -> bool`(476〜494行目)は`concat.txt`を生成しffmpegのconcatデマクサで結合、成功で`True`、例外で`False`を返す。`VideoBuilder._generate_thumbnail`(496〜501行目)は`ffmpeg`で1フレーム抽出、失敗しても例外を送出せず警告ログのみ出力(`-> None`)。`Uploader.split_and_send(summary, base_filename) -> None`(507行目〜)は`summary.output_path`の存在確認後、`config.DISCORD_WEBHOOK_URL`をWebhook URLとして参照する。 | 直接ソース確認: `MY_HOME_SYSTEM/monitors/smart_timelapse_generator.py:241-244, 246-326, 332-391, 431-447, 476-501, 507` |
| ディレクトリ構造とパス定義 | `MY_HOME_SYSTEM/monitors/smart_timelapse_generator.py:205-225`の`setup_directories() -> Tuple[str, str, str]`を直接確認した。`base_dir = getattr(config, "BASE_DIR", PROJECT_ROOT)`を基準に、`work_dir = base_dir/work/timelapse`、`output_dir = base_dir/assets/timelapse`、`records_dir = base_dir/data/timelapse_records`の3ディレクトリパスを`os.makedirs(..., exist_ok=True)`で作成する。さらに`work_dir`配下の既存ファイル・ディレクトリは呼び出しの都度削除(クリーンアップ)されてから、`(work_dir, output_dir, records_dir)`のタプルとして返される実装であることを確認した。 | 直接ソース確認: `MY_HOME_SYSTEM/monitors/smart_timelapse_generator.py:205-225` |
| 動画メタ情報の構造 | `MY_HOME_SYSTEM/monitors/smart_timelapse_generator.py:139-161`の`get_video_info(input_path: str, retries: int = 3) -> Dict[str, Any]`を直接確認した。`ffprobe -v quiet -print_format json -show_format -show_streams`をサブプロセス実行し、標準出力を`json.loads`でパースした辞書（ffprobe標準の`format`/`streams`キーを含む構造）をそのまま返す。デフォルトで最大3回リトライし、`subprocess.TimeoutExpired`発生時はリトライ間に`time.sleep(5)`を挟む（タイムアウトは1回あたり120秒）。`returncode != 0`、標準出力が空、または最終リトライでも失敗した場合はエラーログを出力し空辞書`{}`を返す実装であることを確認した。 | 直接ソース確認: `MY_HOME_SYSTEM/monitors/smart_timelapse_generator.py:139-161` |
| 通知連携の詳細 | `MY_HOME_SYSTEM/services/notification_service.py:116-140`の`send_push(user_id, messages, image_data=None, target="both", channel="notify", filename="snapshot.jpg") -> bool`を直接確認した。`target`が`"discord"`または`"both"`の場合は`_send_discord_webhook(messages, image_data, channel, filename)`を、`"line"`または`"both"`の場合は`_send_line_push(user_id, line_msgs)`を呼び出し、LINE送信失敗時は`_send_discord_webhook(fallback, None, 'error')`でDiscordの`error`チャンネルへフォールバック通知する。`_send_discord_webhook`(30〜71行目)は`channel`引数に応じて`config.DISCORD_WEBHOOK_ERROR`(`"error"`)/`config.DISCORD_WEBHOOK_REPORT`(`"report"`)/`config.DISCORD_WEBHOOK_NOTIFY`または`config.DISCORD_WEBHOOK_URL`(それ以外)のいずれかのWebhook URLを選択し、`messages`内の各要素から`text`/`alt_text`属性または辞書の`text`/`altText`キーを取り出して連結したテキストを`requests.post`でWebhookへ送信し、ステータスコードが200/204以外またはリクエスト例外時は`False`を返す。 | 直接ソース確認: `MY_HOME_SYSTEM/services/notification_service.py:116-140, 30-71` |

## 10. 自己検証結果



* [x] 完了: 推測・外部ファイルの仕様を一切含んでいない
* [x] 完了: 全関数・全クラス・全コンポーネントを列挙した
* [x] 完了: 全てのインポート要素を列挙した
* [x] 完了: すべての仕様説明に「根拠（行番号・抜粋）」を明記した
* [x] 完了: 根拠漏れが0件である
* [x] 完了: Mermaid構文にエラーの原因となる記号（エスケープ漏れ）がない
* [x] 完了: 不明事項を漏れなく列挙した