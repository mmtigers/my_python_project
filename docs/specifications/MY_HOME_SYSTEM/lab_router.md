## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `routers/lab_router.py` |
| 言語 | Python / FastAPI |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [lab_service.md](./lab_service.md) - 実処理(委譲先)
* [lab_page_service.md](./lab_page_service.md) - 画面の中身
* [unified_server.md](./unified_server.md) - 本ルーターを`include_router`する呼び出し元

## 2. ファイルの概要

わが家の研究所の画面と記録のAPIの薄いルーター。入力の検証エラー(`ValueError`)は400、無い問い・実験は404にする。

## 3. エンドポイント

| メソッド・パス | 内容 |
| --- | --- |
| `GET {DASHBOARD_BASE_PATH}/lab` | 研究所の画面(`Cache-Control: no-cache`)。スキーマには出さない。 |
| `POST /api/lab/questions` | `{"question", "asked_by"}` → `{"id"}`。 |
| `POST /api/lab/questions/{id}/close` | 問いを終わりにする。 |
| `POST /api/lab/experiments` | `{"question_id", "hypothesis", "method", "analysis"}` → `{"id"}`。 |
| `POST /api/lab/experiments/{id}/result` | `{"result", "outcome"}`。 |
| `POST /api/lab/reports` | `{"week"?, "overwrite"?}` → 速報の下書き(既定は先週。終わっていない週は400)。 |
| `POST /api/lab/reports/written` | `{"week", "title", "body", "source"}`。Claude や家族が書き直した版を保存する。 |
| `GET /api/lab/weekly-summary?week=` | 速報の材料(日ごとの集計のJSON。既定は先週)。 |
| `POST /api/lab/measurements` | 研究所が自分で測った値を足す。 |

## 4. 保守上の注意点

* 同一オリジンの画面から呼ぶAPIで外部Webhookではないので、`allowed_webhook_paths`(Cloudflare Accessのバイパス対象)には入れない。
