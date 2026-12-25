## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `dashboard_push_monitor.py` |
| 言語 | Python |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [dashboard_router.md](./dashboard_router.md) / [home_status_service.md](./home_status_service.md) / [scheduler_boot.md](./scheduler_boot.md)

## 2. ファイルの概要

ホームのサマリー(「確認が必要なこと」)に新しい項目が出たら、アプリへ通知する定期実行スクリプト(`scheduler_boot`が300秒ごとに起動)。

## 3. 外部依存関係

`config`、`core.state_file`、`core.logger`、`services.home_status_service`、`services.web_push_service`。状態は`dashboard_push_state.json`。

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

* `alert_items`: サマリーの項目を重複判定キーに対応づける。値の文言が変わっても同じキー。定期チェックは異常の種類ごとに分ける。根拠: [関数定義] (参照: alert_items / 抜粋: "def alert_items(alerts)")
* `run`: 登録が無ければ何もしない。新しいキーをまとめて1件の通知にする。1台にも送れなければ通知済みにしない。消えて`RESOLVE_AFTER_SEC`(3600秒)以上たったキーは忘れる。根拠: [関数定義] (参照: run / 抜粋: "def run(now: float | None = None) -> int:")

## 5. 処理フロー図

```mermaid
flowchart TD
    A[run] --> B{登録あり?}
    B -- なし --> C[終了]
    B -- あり --> D[カードとサマリーを集める]
    D --> E{新しい項目?}
    E -- あり --> F[通知]
    E --> G[状態を保存]
```

## 6. 依存関係図

```mermaid
graph LR
    scheduler_boot --> dashboard_push_monitor
    dashboard_push_monitor --> home_status_service
    dashboard_push_monitor --> web_push_service
    dashboard_push_monitor --> state_file
```

## 7. 次のステップ（リバースエンジニアリングの提案）

`static/dashboard/push.js`(端末の登録)と`static/dashboard/sw.js`(受信と表示)。

## 8. 保守上の注意点

* 判定はホームの画面と同じ`collect_home_alerts`を使う。ここに別の判定を書き足さない。

## 9. 不明事項一覧

| 項目 | 内容 |
| --- | --- |
| 実機での配信 | 配信サービス(FCM等)を経た端末への到達は、本ファイルからは不明。 |

## 10. 自己検証結果

* コードに無い内容を書いていないことを確認した。
