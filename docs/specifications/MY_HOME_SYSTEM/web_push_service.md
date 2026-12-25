## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `web_push_service.py` |
| 言語 | Python |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [dashboard_router.md](./dashboard_router.md) / [home_status_service.md](./home_status_service.md) / [scheduler_boot.md](./scheduler_boot.md)

## 2. ファイルの概要

ダッシュボードのアプリ通知(Web Push)の、端末の登録の保存と送信を担う。

## 3. 外部依存関係

`cryptography`(公開鍵の書き出し)、`py_vapid.Vapid02`(署名鍵)、`pywebpush`(送信)、`config`、`core.database.get_db_cursor`、`core.logger`、`core.utils.get_now_iso`。テーブルは`dashboard_push_subscriptions`(migration 0026)。

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

* `is_allowed_endpoint`: https・既定ポートで、配信サービス(FCM・Mozilla・Apple・Windows)のホストだけ真。根拠: [関数定義] (参照: is_allowed_endpoint / 抜粋: "def is_allowed_endpoint(endpoint: str) -> bool:")
* `public_key`: 画面の購読に渡す公開鍵(base64url)。鍵ファイルが無ければ0600で作る。根拠: [関数定義] (参照: public_key / 抜粋: "def public_key() -> str:")
* `save_subscription` / `delete_subscription` / `list_subscriptions`: 登録の保存(上限`MAX_SUBSCRIPTIONS`件、古い順に削除)・削除・一覧。
* `send_notification`: 全端末(または指定の1台)へ送り、送れた台数を返す。404/410の登録は削除し、他の失敗はログに残して次の端末へ進む。根拠: [関数定義] (参照: send_notification / 抜粋: "def send_notification(")

## 5. 処理フロー図

```mermaid
flowchart TD
    A[send_notification] --> B{登録あり?}
    B -- なし --> C[0を返す]
    B -- あり --> D[端末ごとに webpush]
    D -- 404/410 --> E[登録を削除]
```

## 6. 依存関係図

```mermaid
graph LR
    web_push_service --> database
    web_push_service --> pywebpush
    dashboard_router --> web_push_service
    dashboard_push_monitor --> web_push_service
```

## 7. 次のステップ（リバースエンジニアリングの提案）

`static/dashboard/push.js`(端末の登録)と`static/dashboard/sw.js`(受信と表示)。

## 8. 保守上の注意点

* 登録の`endpoint`と例外の文字列はログに出さない。
* 送り先の許可リストを緩めると、サーバーから任意のURLへPOSTできるようになる。

## 9. 不明事項一覧

| 項目 | 内容 |
| --- | --- |
| 実機での配信 | 配信サービス(FCM等)を経た端末への到達は、本ファイルからは不明。 |

## 10. 自己検証結果

* コードに無い内容を書いていないことを確認した。
