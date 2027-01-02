## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `routers/escape_game_router.py` |
| 言語 | Python / FastAPI |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [escape_game_service.md](./escape_game_service.md) - 答え合わせの実処理(委譲先)
* [unified_server.md](./unified_server.md) - 本ルーターを`include_router`する呼び出し元
* [config.md](./config.md) - `ESCAPE_GAME_ENABLED`・`DASHBOARD_BASE_PATH`

## 2. ファイルの概要

家族の脱出ゲームの画面・答え合わせAPIと、スマホで入れ切りするスイッチを提供する薄いルーター。ゲームを開いていない間(`escape_game_service.is_enabled()`が偽。スイッチが切れていて、`.env`の`ESCAPE_GAME_ENABLED`も false)は、状態確認とスイッチ以外を404にする(ダッシュボードのパスなので、404はダッシュボードの日本語の案内画面になる)。答え合わせは何も記録しない。
* 根拠: `def _require_enabled() -> None:` (行番号: 54)

## 3. エンドポイント

| メソッド・パス | 内容 |
| --- | --- |
| `GET {DASHBOARD_BASE_PATH}/escape` | ギアロボの管理たんまつ(`static/escape/index.html`)を`Cache-Control: no-cache`で返す。ゲーム外は404。スキーマには出さない。 |
| `GET /api/escape/status` | `{"enabled": bool, "locks": [...]}`。ゲーム外でも200で`enabled: false`を返す(ファミクエの`public/nazo/index.html`が「おやすみ」を出すため)。 |
| `GET {DASHBOARD_BASE_PATH}/escape/switch` | スイッチの画面(`static/escape/switch.html`)。ゲームを閉じていても開ける。ダッシュボードの「管理者向け」のリンクから開く。 |
| `GET /api/escape/switch` | `{"enabled", "by_env", "until", "hours"}`。 |
| `POST /api/escape/switch` | 本文`{"on": bool}`。入れると`SWITCH_HOURS`時間で自動で閉じる。保存できなければ500。応答はGETと同じ形。 |
| `POST /api/escape/check` | 本文`{"lock": str(20字まで), "answer": str(200字まで)}`。`lock`が`"final"`ならさいごの合言葉を照合して`{"ok": bool}`、ロックなら正解時`{"ok": true, "piece_no", "piece"}`・不正解`{"ok": false}`。無いロックとゲーム外は404。 |

## 4. 保守上の注意点

* 外部Webhookではなく同一オリジンの画面から呼ぶAPIなので、`allowed_webhook_paths`(Cloudflare Accessのバイパス対象)には入れない。スイッチはダッシュボードの再起動ボタンと同じく、エッジのCloudflare Accessと、別サイトからのPOSTを止める`cross_site_request_guard_middleware`に守られる前提。
* `static/escape/index.html`はビルドも型検査も無い1ファイルの画面。変えたらブラウザで動かして確かめる。
