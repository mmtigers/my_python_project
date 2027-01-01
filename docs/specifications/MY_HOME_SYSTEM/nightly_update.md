## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `tools/nightly_update.py` |
| 言語 | Python |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |
| 解析基準コミット | 新規追加時点（2027-01-02） |

## 関連ドキュメント

* [run_task.md](./run_task.md) - 呼び出し元。`deploy/cron/crontab` の 0:00 の行が `run_task.sh` 経由で起動する
* [system_maintenance_service.md](./system_maintenance_service.md) - 取り込みと再起動の本体。状態ファイルと git の補助関数も使う
* [system_router.md](./system_router.md) - `POST /api/system/deploy/nightly`・`GET /api/system/post-start-check`
* [夜間の自動更新の手順書](../../runbooks/nightly_update.md) - 使い始め方・失敗したときの対応

## 2. ファイルの概要

毎晩0時に `master` の最新を取り込ませ、再起動後の動作を確かめ、失敗したら元のコミットへ戻す CLI。取り込みと再起動はサーバーのAPIに任せ、見届け・通知・元へ戻す判断はサーバーの外にある本スクリプトが行う（サーバーが起動しなくなっても戻せるようにするため）。DBは読み取り専用の接続で見るだけで、書き換えない。

* 根拠: [モジュールdocstring] (抜粋: "毎晩0時に master の最新を取り込み、起動に失敗したら元の版へ戻す")

## 3. 外部依存関係

| 名称 | 種類 | 用途 |
| --- | --- | --- |
| `os` / `sys` / `time` / `subprocess` / `sqlite3` / `dataclasses` / `typing` | 標準 | パス・終了コード・待機・`systemctl`・DBの例外・結果の型 |
| `requests` | 外部 | サーバーのAPI呼び出し |
| `config` | 自作 | `HEALTH_WATCH_PROBE_*`（接続先とタイムアウト）・`BASE_DIR` |
| `core.state_file` | 自作 | 元に戻した版の記録の読み書き |
| `core.database.get_ro_connection` | 自作 | DBの構造の読み取り |
| `core.logger.get_logger` | 自作 | ロガー |
| `services.system_maintenance_service` | 自作 | `_git`・更新の状態・`restart_home_system` |
| `services.notification_service.send_push` | 自作 | Discord への通知 |

## 4. 主要要素の定義

### 定数

* `STATE_FILE`（`nightly_update_state.json`。`.gitignore` 対象）: 元に戻した版を `bad_commit` に覚える。
* `INGEST_TIMEOUT_SEC`（2,100秒）: 取り込みを待つ上限。サーバー側の git の上限の合計より長くし、サーバー側の結果が必ず先に決まるようにする（Issue #1358）。`VERIFY_TIMEOUT_SEC`（1020秒）: 再起動から動作を確かめ終えるまでの上限。`SETTLE_SEC`（180秒）: 応答し始めた後に問題が直るのを待つ時間。`CRASH_RESTARTS`（2回）: systemd の起動し直しがこの回数増えたら失敗とみなす。`START_LIMIT_WAIT_SEC`（310秒）: 起動回数の制限が解けるのを待つ時間。

### `db_fingerprint`

* **役割**: DBの構造（`sqlite_master`）と適用済みマイグレーションの一覧を返す。読めなければ `None`。一覧だけでなく構造も比べるのは、途中で失敗したマイグレーションが記録を残さず構造だけを変えることがあるため。
* 根拠: [関数定義] (抜粋: "def db_fingerprint() -> Optional[tuple[Any, ...]]:")

### `_should_skip_known_bad`

* **役割**: `git fetch` した `origin/master` が、前回元に戻した版と同じなら `True`（更新しない）。記録が無ければ fetch もしない。fetch の失敗は `RuntimeError`。
* 根拠: [関数定義] (抜粋: "def _should_skip_known_bad() -> bool:")

### `_trigger` / `wait_for_ingest`

* **役割**: `_trigger` は更新を依頼し、`(started/running/空文字, run_id)` を返す。接続できないときは `TRIGGER_ATTEMPTS` 回まで試す。`wait_for_ingest` は状態ファイルを見て、取り込みが終わるまで待つ。上限を過ぎたら失敗の状態に `timed_out: True` を付けて返し、`run` はコードが変わっていなければ「結果を確認できませんでした」と通知する。
* 根拠: [関数定義] (抜粋: "def wait_for_ingest(run_id: int) -> dict[str, Any]:")

### `_probe` / `verify_server`

* **役割**: `_probe` は1回だけ調べて種類を返す。`verify_server` はそれを繰り返して `Verdict` を返す。

| 見たもの | 扱い |
| --- | --- |
| 応答が無い・まだ古いプロセス・起動後チェックが確認中 | 待つ（上限まで続けば失敗） |
| `/health` が 503（DBの更新に失敗） | すぐ失敗 |
| systemd の状態が `failed`・起動し直しが2回以上増えた | すぐ失敗 |
| `/api/quest/data` が200以外・子プロセスの停止 | `SETTLE_SEC` 待って直らなければ失敗 |
| カメラの未接続だけ | `SETTLE_SEC` 待って直らなければ、成功とし `warning` に入れる |

* `updating=True` のときは、サーバーが「再起動に失敗した」と記録した時点でも失敗にする。
* 根拠: [関数定義] (抜粋: "def verify_server(since: float, updating: bool = False) -> Verdict:")

### `roll_back`

* **役割**: 元のコミットへ戻して再起動し、もう一度確かめて通知する。常に1を返す。
* **戻さない条件**: 別の更新が始まっている／DBの構造が更新前と違う・読めない／`master` 以外を向いている・元のコミットが履歴に無い。どれも緊急の通知を出して終わる。
* **手順**: 失敗した版を `STATE_FILE` に記録 → `git reset --keep`（手元の変更とぶつかるときは何も変えずに失敗する） → ダッシュボードの更新結果を失敗に書き換え（`_record_rollback`） → 再起動（`_restart_for_rollback`） → `verify_server`。
* 画面・ライブラリ・クエスト定義は、起動前の処理（`start_all.sh --prepare`）が古い版に揃える。
* 根拠: [関数定義] (抜粋: "def roll_back(run_id: int, before: str, db_before: tuple[Any, ...], reason: str) -> int:")

### `_restart_for_rollback`

* **役割**: `systemctl reset-failed` を試してから `restart_home_system(wait=False, kind="rollback")` を呼ぶ。サービスが `failed` で、かつ `reset-failed` が通らないときだけ、起動回数の制限が解けるまで待つ。
* 根拠: [関数定義] (抜粋: "def _restart_for_rollback() -> tuple[bool, str]:")

### `run` / `main`

* **役割**: `run` が全体の流れ。`main` は予期しない例外も通知して1を返す。
* **戻り値**: 正常・更新なし・見送りは0、失敗（元に戻せた場合も含む）は1。
* 根拠: [関数定義] (抜粋: "def run() -> int:")

## 5. 処理フロー図

```mermaid
flowchart TD
    A[開始] --> B{前回戻した版のままか}
    B -->|はい| Z0[何もしない]
    B -->|いいえ| C[コミットとDBの構造を控える]
    C --> D[サーバーに更新を依頼]
    D --> E{取り込めたか}
    E -->|コード変わらず失敗| N1[失敗を通知]
    E -->|更新なし| Z0
    E -->|再起動不要| N2[結果を通知]
    E -->|再起動した| F{正しく動いているか}
    F -->|はい| N2
    F -->|いいえ| G{DBの構造が同じか}
    G -->|いいえ| N3[戻さず緊急の通知]
    G -->|はい| H[元のコミットへ戻して再起動]
    H --> I[もう一度確かめて通知]
```

## 6. 依存関係図

```mermaid
graph LR
    cron[deploy/cron/crontab] --> run_task[run_task.sh]
    run_task --> nu[tools/nightly_update.py]
    nu --> api[unified_server のAPI]
    nu --> maint[services/system_maintenance_service.py]
    nu --> db[(SQLite 読み取りのみ)]
    nu --> systemctl[systemctl]
    nu --> discord[Discord]
```

## 7. 次のステップ

| 優先度 | ファイル | 理由 |
| --- | --- | --- |
| 高 | [system_maintenance_service.md](./system_maintenance_service.md) | 取り込みと再起動の本体 |
| 中 | [start_all.md](./start_all.md) | 戻した後に画面・ライブラリ・クエスト定義を揃える処理 |

## 8. 保守上の注意点

* `/health`・`/api/quest/data`・`/api/system/post-start-check` の応答を変えるときは `_probe` も直す。合わないと、正常な更新まで取り消される。
* 更新前から止まっていた機能も「更新後に失敗」と判定される。戻しても直らなければ、その旨を通知して止まる。
* crontab・systemd・logrotate の設定ファイルは反映しない。

## 9. 不明事項一覧

* 実機の sudoers が `systemctl reset-failed home_system` をパスワードなしで許しているか（許していなくても待ち時間が延びるだけで動く）。

## 10. 自己検証結果

* [x] 推測・補完を記述していない （完了）
* [x] Mermaid構文にエラーの原因となる記号（エスケープ漏れ）がない （完了）
* [x] 不明事項を漏れなく列挙した （完了）
