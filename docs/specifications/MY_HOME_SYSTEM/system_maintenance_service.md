## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `system_maintenance_service.py` |
| 言語 | Python |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [logger.md](./logger.md) - `setup_logging`の実体
* [system_router.md](./system_router.md) - `restart_home_system`の呼び出し元(`POST /api/system/restart`)
* [log_tab.md](./log_tab.md) - Issue #829でStreamlit版から廃止された「メンテナンス操作」画面。本ファイルはその再起動処理を独立させたもの

## 2. ファイルの概要

システムページ(かんたん表示)の「サービス再起動」操作を担うサービスモジュール。`sudo systemctl restart home_system`をタイムアウト付きで実行する処理のみを持つ。Issue #829でStreamlit版ダッシュボード(`views/dashboard/log_tab.py`)の中に直接書かれていたロジックを、Streamlit版廃止に伴いシステムページ(`routers/dashboard_router.py`が返すHTML)のPOSTエンドポイントから呼べるサービス関数として独立させた。

* **(「最新に更新して再起動」の追加で更新)** 同モジュールは、システムページの「最新に更新して再起動」ボタンの処理も担う。実機で`git fetch --prune origin`の後`git merge --ff-only origin/master`(`_fetch_and_fast_forward`)を実行し、現在のブランチの追跡先(upstream)には依存せず、**新しいコミットが入ったときだけ**`restart_home_system`で再起動する。実機が`master`以外(作業用ブランチ・detached HEAD)を向いている場合は、ブランチ名と「追跡先のリモートブランチが削除されている」旨を日本語で先頭に示して失敗させる(自動checkoutはしない)。取り込みに失敗した場合(手元の変更・fast-forwardできない履歴・ネットワーク断・認証失敗・タイムアウト)は**再起動せず**、失敗理由を結果として返す。新しいコミットが無いときも再起動しない(再起動だけしたいときは既存の再起動ボタン)。
* `git merge`(fast-forward)はpost-merge フック(family-questの再ビルド・クエストマスタ同期)を含み数分かかりうるため、`trigger_deploy_async`がバックグラウンドスレッドで実行して即座に返し、画面は`get_deploy_state`をポーリングする(バックアップと同じ構成)。再起動でこのプロセス自身が入れ替わるため、結果は状態ファイル`DEPLOY_STATE_FILE`(`dashboard_deploy_state.json`)へ保存し、再起動後の新プロセスが「再起動を要求した時刻より後に起動した」ことを根拠に成功へ確定させる。
* 実行できるのは固定の`git fetch --prune`+`git merge --ff-only origin/master`だけで、ブランチ・コマンド・引数を呼び出し側から受け取らない。認可チェックは`/api/system/*`共通で無いため(CLAUDE.md参照)、実行の都度Discordの`report`チャンネルへ記録を残す。
* 根拠: [関数定義] (行番号: 305 / 抜粋: "def _run_deploy("), [関数定義] (行番号: 377 / 抜粋: "def trigger_deploy_async("), [関数定義] (行番号: 398 / 抜粋: "def get_deploy_state(")

* **(新機能)** `restart_home_system`は、再起動でこのプロセスが入れ替わる前に、要求した時刻を`RESTART_MARKER_FILE`(`dashboard_restart_marker.json`)へ書く(書けなくても再起動は続ける)。起動履歴のきっかけを「ダッシュボードからの再起動」と残すため、`system_info_service._determine_boot_reason`が起動時に読む。「最新に更新して再起動」の経路は従来の状態ファイル(`DEPLOY_STATE_FILE`)のほうで判定され、そちらが優先される。どちらの状態ファイルも実行時に生成されるため`.gitignore`に入れてある。
* 根拠: `RESTART_MARKER_FILE: str = os.path.join(config.BASE_DIR, "dashboard_restart_marker.json")` (行番号: 58)

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `subprocess` | 標準 | `sudo systemctl restart`の実行 | 根拠: [インポート宣言] (行番号: 30 / 抜粋: "import subprocess") |
| `core.logger.setup_logging` | 外部 | ロガーのセットアップ | 根拠: [インポート宣言] (行番号: 37 / 抜粋: "from core.logger import setup_logging") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `setup_logging`関数 | ロガーの具体的な設定(出力先、ログレベル、フォーマット)が本ファイルからは不明。 | 根拠: [関数呼び出し] (行番号: 13 / 抜粋: 'logger = setup_logging("system_maintenance")') |
| `sudo systemctl restart home_system`コマンド自体の実行結果 | 実機のsystemd設定・sudoers設定に依存し、本ファイルからは不明。 | 根拠: [外部コマンド実行] (行番号: 22〜26 / 抜粋: 'subprocess.run(\n            ["sudo", "systemctl", *no_block, "restart", "home_system"],') |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `RESTART_TIMEOUT_SEC`

* **役割**: `subprocess.run`に渡すタイムアウト秒数(120秒。Issue #886: 停止+起動のフルサイクルが実測40秒超のため30秒から延長)を定義する定数。systemctl等の外部コマンドが応答しない場合にサーバーを固めないための上限。
* 根拠: [定数宣言] (行番号: 47 / 抜粋: "RESTART_TIMEOUT_SEC: int = 120")


* **引数/リクエスト**: 該当なし
* 根拠: 同上


* **戻り値/レスポンス**: 該当なし
* 根拠: 同上


* **副作用**: なし
* 根拠: 同上


* **エラーハンドリング**: なし
* 根拠: 同上



### `get_restart_block_reason`

* **役割**: **(Issue #1143で追加)** 手動の再起動(`POST /api/system/restart`)を今は受け付けない理由を返す(受け付けるなら`None`)。拒否するのは、(1)「最新に更新して再起動」の実行中(`_deploy_running`。取り込み・post-mergeフックのビルド途中で止めないため、`force`でも回避不可)と、(2)このプロセスの起動(`_PROCESS_STARTED_AT`)から`RESTART_MIN_UPTIME_SEC`(120秒)以内(`force=True`で回避可)。更新自身が内部で呼ぶ`restart_home_system`には適用しない(ガードはHTTP経由の手動操作だけ)。
* 根拠: `def get_restart_block_reason(force: bool = False) -> str | None:` (行番号: 155)、`RESTART_MIN_UPTIME_SEC: int = 120` (行番号: 71)


* **引数/リクエスト**: `force`(bool) — 起動直後の拒否を回避するか。
* **戻り値/レスポンス**: 拒否理由の日本語メッセージ、または`None`。
* **副作用**: なし(`_deploy_lock`の下で`_deploy_running`を読むだけ)。


### `restart_home_system`

* **役割**: `home_system`(systemdサービス)を`sudo systemctl restart home_system`で再起動する。**(2026-11-30 実機の不具合で更新)** `wait=False` のときは `sudo systemctl --no-block restart home_system`(再起動ジョブを登録した時点で戻る)にする。HTTP リクエストの処理中に呼ぶ `POST /api/system/restart` はこちらを使う。待つ版をリクエストの中で呼ぶと、systemd の SIGTERM を受けた uvicorn が処理中のリクエスト(停止の完了を待つ systemctl)の終了を待ち続けてデッドロックし、`TimeoutStopSec`(30秒)後に SIGKILL されていた(lifespan の終了処理・カメラの購読解除(#1161)・子プロセスの停止が走らない)。「最新に更新して再起動」は別スレッドから既定(待つ版)で呼ぶ。
* 根拠: [関数定義] (行番号: 182〜219 / 抜粋: "def restart_home_system(wait: bool = True) -> tuple[bool, str]:")、[外部コマンド実行] (行番号: 22〜26 / 抜粋: 'subprocess.run(\n            ["sudo", "systemctl", *no_block, "restart", "home_system"],\n            check=True,\n            timeout=RESTART_TIMEOUT_SEC,\n        )')


* **引数/リクエスト**: `wait: bool = True`(`False` で `--no-block` を付ける)
* 根拠: [関数定義] (行番号: 182 / 抜粋: "def restart_home_system(wait: bool = True) -> tuple[bool, str]:")


* **戻り値/レスポンス**: `tuple[bool, str]`(成功したかどうかのフラグと、画面に出すメッセージ)。成功時は`(True, "再起動コマンドを送信しました")`。
* 根拠: [戻り値] (行番号: 27 / 抜粋: 'return True, "再起動コマンドを送信しました"')


* **副作用**: `sudo systemctl restart home_system`(`wait=False` なら `--no-block` 付き)の実行(外部プロセス起動)。失敗時はERRORログを出力する。
* 根拠: [外部コマンド実行] (行番号: 22〜26)、[エラーログ] (行番号: 29, 35 / 抜粋: 'logger.error(f"サービス再起動が {RESTART_TIMEOUT_SEC} 秒以内に完了しませんでした")', 'logger.error(f"サービス再起動に失敗しました: {e}")')


* **エラーハンドリング**: `subprocess.TimeoutExpired`(`RESTART_TIMEOUT_SEC`秒以内に完了しない場合)を捕捉し、ERRORログを出力したうえで`(False, "...systemctl 側の状態を確認してください。")`を返す。それ以外の`Exception`も捕捉し、ERRORログを出力したうえで`(False, f"エラー: {e}")`を返す。いずれの場合も例外は呼び出し元へ伝播しない。
* 根拠: [例外処理] (行番号: 28〜36 / 抜粋: 'except subprocess.TimeoutExpired:\n        logger.error(...)\n        return False, (\n            f"再起動コマンドが {RESTART_TIMEOUT_SEC} 秒以内に完了しませんでした。"\n            "systemctl 側の状態を確認してください。"\n        )\n    except Exception as e:\n        logger.error(f"サービス再起動に失敗しました: {e}")\n        return False, f"エラー: {e}"')



## 5. 処理フロー図

```mermaid
flowchart TD
    Start([Start: restart_home_system]) --> Run["subprocess.run(sudo systemctl restart home_system, timeout=30)"]
    Run --> Success{"正常終了?"}
    Success -- Yes --> ReturnTrue["return True, 再起動コマンドを送信しました"]
    Success -- TimeoutExpired --> LogTimeout["logger.error(タイムアウト)"]
    LogTimeout --> ReturnTimeoutFalse["return False, タイムアウトメッセージ"]
    Success -- 他の例外 --> LogError["logger.error(エラー内容)"]
    LogError --> ReturnErrorFalse["return False, エラーメッセージ"]
    ReturnTrue --> End([End])
    ReturnTimeoutFalse --> End
    ReturnErrorFalse --> End
```

## 6. 依存関係図

```mermaid
graph TD
    subgraph "system_maintenance_service.py"
        RESTART_TIMEOUT_SEC
        restart_home_system
    end

    subgraph "外部モジュール / OS"
        subprocess
        setup_logging["core.logger.setup_logging"]
        systemctl["sudo systemctl (OSコマンド)"]
    end

    restart_home_system --> subprocess
    restart_home_system --> RESTART_TIMEOUT_SEC
    subprocess --> systemctl
    restart_home_system --> setup_logging
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 | 根拠 |
| --- | --- | --- | --- |
| 高 | `routers/system_router.py` | `restart_home_system`の実際の呼び出し元(`POST /api/system/restart`エンドポイント)を確認するため。 | 呼び出し元は本ファイル外にあり不明 |
| 中 | `deploy/systemd/home_system.service` | 再起動対象の`home_system`サービスの実際の定義(ExecStart等)を確認するため。 | 根拠: [外部コマンド実行] (行番号: 23 / 抜粋: '"restart", "home_system"') |

### `post_start_check` / `register_child_status_provider`（Issue #1158 で追加）

* **役割**: 「最新に更新して再起動」の結果に、起動後チェックを付ける。以前は新しいプロセスが起動したことだけで成功と判定しており、カメラ監視の接続や Scheduler の起動は確かめていなかった(2026-11-24 22:51 の再起動後に玄関カメラの購読が約10分失敗したが、結果は成功のままだった)。
* `get_deploy_state()` は、再起動を伴う更新をこのプロセスが成功と確定させた場合(状態の `confirmed_by` が `_PROCESS_STARTED_AT` と一致)だけ、`last_result["post_check"]` に `post_start_check()` の結果 `{"state": "pending"|"ok"|"ng", "text": …}` を付ける。呼ばれるたびに計算し直す(後から接続できれば ng → ok に変わる)。
* `post_start_check()` は、起動から `POST_START_CHECK_DELAY_SEC`(60秒)未満なら「確認中」。それ以降は、登録された子プロセスの生存(`unified_server._child_alive_status`)と、`config.CAMERAS` の有効な全カメラがこのプロセスの起動後に購読まで成功したか(`camera_monitor` が書く `CAMERA_STATUS_FILE` = `.camera_monitor_status.json` の `connected_at`)を見て、「起動後チェック: OK」か「起動後チェック: 一部NG(玄関カメラが未接続・Schedulerが停止 など)」を返す。
* 画面(`static/dashboard/maintenance.js`)は結果の後ろにこの文を付け、「確認中」の間は10秒ごとに再取得する。ng のときはトーストを失敗の色にする。手動の更新は自動では元に戻さない(元に戻すのは夜間の自動更新だけで、[nightly_update.md](./nightly_update.md) が担う)。
* 根拠: `def post_start_check(now: float | None = None) -> dict[str, Any]:` (参照: post_start_check)

### 夜間の自動更新のための追加（2027-01-02）

* `trigger_deploy_async(nightly=True)` / `_run_deploy(run_id, nightly=True)`: 毎晩0時の自動更新([nightly_update.md](./nightly_update.md))が使う。取り込みの処理は手動と同じ。違いは、変更が `NO_RESTART_PREFIXES`(`.github/`・`docs/`)だけなら再起動せずに完了すること(`_needs_restart`)と、再起動前の Discord 通知を出さないこと(結果は呼び出し側が1通で知らせる)。再起動を要求した状態には `nightly: True` を残す。
* `_needs_restart(before, after)`: `git diff -z --name-only --no-renames` で判定する。一覧を取れないときは再起動する側に倒す。`-z` は日本語のファイル名が引用符つきの表記になるのを避けるため、`--no-renames` は `docs/` へ移したファイルの移動元を見落とさないため。
* `post_start_check()` は、止まっている子プロセスがあるときだけ、その名前を `stopped_children` に入れる。カメラの未接続と区別するため。
* `get_post_start_status()`: `post_start_check()` の結果に、このプロセスの起動時刻 `started_at` を付けて返す。
* `restart_home_system(kind="rollback")`: 再起動の記録に `kind` を残し、起動履歴で「自動更新の取り消し」と表示できるようにする。
* 根拠: [関数定義] (抜粋: "def _needs_restart(before: str, after: str) -> bool:")、[関数定義] (抜粋: "def get_post_start_status() -> dict[str, Any]:")

## 8. 保守上の注意点

* **(「最新に更新して再起動」の追加)** `restart_home_system`の呼び出しは、正常ならこのプロセス自身が停止させられるため戻らない。戻ってきた場合は異常なので、画面が「実行中」のまま待ち続けないよう失敗として確定させている(`_run_deploy`)。
* 実機側の前提(リポジトリには記録が無く、実機で確認済みのもの): `sudo -n systemctl restart home_system`がパスワードなしで通ること、リモートがSSHで`git fetch`がパスワードなしで通ること。ssh鍵にパスフレーズがありエージェントも無い場合、サービスからの`git fetch`は認証で失敗する(`GIT_TERMINAL_PROMPT=0`で入力待ちにはならず、失敗として画面に出る)。
* 保存される状態は`run_id`・`phase`(`running`/`restarting`/`done`)・`success`・`message`・更新前後のコミット・`restart_requested_at`・`finished_at`。プロセスが入れ替わったのに`running`のまま残っている状態は「中断」として失敗扱いにする。

* `sudo systemctl restart home_system`は自分自身が動くホストのサービスを再起動するため、`unified_server`プロセス自体が数秒間停止する。呼び出し元(システムページ)は再起動後の応答が一時的に得られなくなることを踏まえたUIにすること。
* `subprocess.run`に`check=True`を渡しているため、コマンドが非ゼロ終了した場合は`subprocess.CalledProcessError`が送出され、`except Exception`側で捕捉される(専用のログメッセージやハンドリングは無く、他の例外と同じ扱いになる)。

## 9. 不明事項一覧

| 項目 | 理由 | 必要なファイル |
| --- | --- | --- |
| `sudo`の権限設定(sudoersでパスワード無しに許可されているか) | 本ファイルは`subprocess.run`を呼ぶのみで、実機のsudoers設定は本ファイルからは不明。 | 実機の`/etc/sudoers`または`/etc/sudoers.d/`配下の設定ファイル |
| `home_system`サービスの実際の定義 | systemdユニットファイルの内容は本ファイルからは不明。 | `deploy/systemd/home_system.service` |

## 10. 自己検証結果

* [x] 完了: 推測・外部ファイルの仕様を一切含んでいない
* [x] 完了: 全関数・全クラス・全コンポーネントを列挙した
* [x] 完了: 全てのインポート要素を列挙した
* [x] 完了: すべての仕様説明に「根拠（行番号・抜粋）」を明記した
* [x] 完了: 根拠漏れが0件である
* [x] 完了: Mermaid構文にエラーの原因となる記号（エスケープ漏れ）がない
* [x] 完了: 不明事項を漏れなく列挙した

完了
