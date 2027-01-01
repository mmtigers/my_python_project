## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `tools/check_onvif_subscription.py` |
| 言語 | Python |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |
| 解析基準コミット | Issue #1174 での新規追加時点 |

## 関連ドキュメント

* [camera_monitor.md](./camera_monitor.md) - 本番の ONVIF 購読手順（`CreatePullPointSubscription` → `SubscriptionManagerBinding` で解除）の提供元
* [config.md](./config.md) - `CAMERAS`（`devices.json` 由来）の提供元

## 2. ファイルの概要

カメラごとの ONVIF PullPoint 購読の上限・`TerminationTime`・`Renew` 対応を実機で確かめるための確認用 CLI。常駐処理・cron からは呼ばれず、人が実機で手動実行する。

**Issue #1174**: 玄関カメラ（NC-9820）で連続再起動後に購読が約10分失敗し続けた件（#1144）の「購読がカメラ側に残っているのか」、VIGI の `Renew` 対応（#1157）はリポジトリやCIからは確認できない。本ツールで購読を1つずつ作って記録し、必ず解除することで、本番の購読枠を圧迫せずに事実を集める。

* 引数なし / `--yes` なし: 設定済みカメラの `name` / `ip` / `port` の一覧だけを表示する（購読は作らない）。
* `--camera 名 --count N --yes`: 購読を最大 N 個（上限 `MAX_COUNT` = 8）まで1つずつ作り、`TerminationTime` / `CurrentTime` / `Unsubscribe`・`Renew` メソッドの有無を記録する。作成に失敗したらそこで止め、SOAP Fault の Code / Subcodes を含めて記録する（上限の手がかり）。
* `--verify-recreate`: 全解除の後に1つ作り直せるか確かめる（`Unsubscribe` が実際に効いているかの確認）。
* `--try-renew`: 最初の購読に引数なし `Renew` を試し、成否を記録する。
* `--json`: 結果を JSON で出す（Issue へ貼る用）。
* 作った購読は途中で失敗しても `finally` で必ず `Unsubscribe` する。認証情報（user/pass）は出力・JSONのどちらにも含めない。カメラ設定は変更しない。
* 終了コード: `0` 正常 / `1` 解除に失敗した購読がある / `2` カメラ未設定・対象が見つからない・`--count` が範囲外。

## 3. 外部依存関係

| 名称 | 種類 | 用途 |
| --- | --- | --- |
| `onvif`（onvif-zeep）/ `requests` | サードパーティ | 実機への購読作成・解除（`_real_create_subscription` 内で遅延 import。タイムアウト `OPERATION_TIMEOUT_SEC` = 10秒） |
| `config` | 自作 | `CAMERAS`（遅延 import） |
| `core.onvif_utils` | 自作 | `find_wsdl_path()` |
| `argparse` / `json` / `os` / `sys` / `dataclasses` / `typing` | 標準 | 引数解析・JSON出力・型注釈 |

## 4. 関数

| 関数 | 役割 |
| --- | --- |
| `describe_error(error)` | 例外を SOAP Fault の Code / Subcodes 付きで1行に表す |
| `public_camera(cam)` | 出力してよいカメラ情報（name / ip / port）だけを返す |
| `probe_camera(cam, count, create_subscription, ...)` | 購読の作成・記録・全解除を行う中核。作成関数は注入可能で、テストでは偽物を使う |
| `_real_create_subscription(cam)` | 実機カメラへ購読を1つ作る（camera_monitor と同じ手順） |
| `main(argv)` | 引数に応じて一覧表示 / 実測を実行する |

## 5. テスト

`tests/test_check_onvif_subscription.py`（実カメラには接続せず、作成関数を偽物に差し替える）: 作成・記録・全解除、作成失敗（上限）で止まっても解除すること、解除失敗の記録と残りの解除継続、解除後の作り直し確認、`Renew` 失敗の記録、`--count` 範囲外の拒否、`--yes` なしでは一覧のみで認証情報が出ないこと。

* **カメラの応答が空のとき**（Issue #1325 で追加）: `CreatePullPointSubscription()` が `None` を返したら `RuntimeError`（「カメラが購読の応答を返しませんでした」）を送出する
