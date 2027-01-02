## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `routers/mission_control_router.py` |
| 言語 | Python / FastAPI |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [mission_control_service.md](./mission_control_service.md) - 係の定義・地名検索・天気の目安(委譲先)
* [unified_server.md](./unified_server.md) - 本ルーターを`include_router`する呼び出し元
* [dashboard_page_service.md](./dashboard_page_service.md) - くらしページの「🚀 おでかけ」(`render_outing_links`)が入口

## 2. ファイルの概要

家族ミッションコントロール(おでかけ前の Go/No-Go)の画面と材料のAPIを提供する薄いルーター。どれも読むだけで、DB・ファイル・通知には触れない。
* 根拠: `def mission_weather(` (行番号: 54)

## 3. エンドポイント

| メソッド・パス | 内容 |
| --- | --- |
| `GET {DASHBOARD_BASE_PATH}/mission` | 管制の画面(`static/mission/index.html`)を`Cache-Control: no-cache`で返す。スキーマには出さない。 |
| `GET /api/mission/setup` | `{"consoles", "members", "home_name", "weather_rules", "dashboard_path"}`。 |
| `GET /api/mission/places?q=` | `{"places": [{name, area, lat, lon}]}`。`q`は40字まで(超えると422)。取得失敗は502。 |
| `GET /api/mission/weather?date=&lat=&lon=&name=` | `date`(YYYY-MM-DD。不正は422)の「おうち」と、`lat`・`lon`が両方あれば「いきさき」の目安。`lat`は-90〜90、`lon`は-180〜180(範囲外は422)、`name`は40字まで。 |

## 4. 保守上の注意点

* 同一オリジンの画面から呼ぶGETだけなので、`allowed_webhook_paths`(Cloudflare Accessのバイパス対象)には入れない。
* `static/mission/index.html`はビルドも型検査も無い1ファイルの画面。変えたらブラウザで動かして確かめる。状態は端末の`localStorage`(`mission-control-v1`)だけに残る。
