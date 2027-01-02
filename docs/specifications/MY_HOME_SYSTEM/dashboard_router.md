## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `routers/dashboard_router.py` |
| 言語 | Python |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [config.md](./config.md) - `DASHBOARD_BASE_PATH`/`ASA_NOTE_URL`の提供元
* [home_status_service.md](./home_status_service.md) - `collect_status_cards`/`get_cached_materials`/`QUEST_APP_PATH`/`MOBILE_PAGE_REFRESH_SEC`/`get_now_jst`の実体
* [dashboard_page_service.md](./dashboard_page_service.md) - 各`render_*`関数・`resolve_snapshot_path`の実体
* [dashboard_pwa_service.md](./dashboard_pwa_service.md) - `build_dashboard_manifest`/`render_dashboard_icon_png`/`DASHBOARD_ICON_SIZES`の実体
* [unified_server.md](./unified_server.md) - 本ルーターの`include_router`元。`config.DASHBOARD_ENABLED`が`False`のときはincludeされない
* [dashboard_proxy_service.md](./dashboard_proxy_service.md) - Issue #829で廃止されたStreamlit版へのリバースプロキシ(履歴)

## 2. ファイルの概要

ダッシュボード(かんたん表示)を`config.DASHBOARD_BASE_PATH`(既定`/dashboard`)配下で配信するルーター。Issue #829で、Streamlit版の「詳細表示」とそれへのリバースプロキシ、および「かんたん表示」(カードのみの単一ページ)という構成を廃止し、この`unified_server`自身がホーム・見守り(`/watch`)・くらし(`/life`)・システム(`/sys`)の4ページをHTMLで直接返す構成に作り替えた(外部プロセスへの中継は無い)。ページの組み立ては`services/dashboard_page_service.py`に委譲し(CLAUDE.md「ルーターは薄く」の方針)、カードの判定・材料の取得キャッシュは`services/home_status_service.py`が正である。ベースパス配下には各ページのほか、スマートフォンのホーム画面に追加するためのマニフェスト・アイコン、ホームページの自動更新用フラグメント(`{DASHBOARD_BASE_PATH}/status`)、見守りページのカメラスナップショット画像、旧URL(`/dashboard/m`・`?tab=`クエリ)からのリダイレクトも置く。
根拠: [モジュールdocstring] (行番号: 2〜20)

**(2026-11-24 改訂)** ページ構成をホーム・見守り(`/watch`)・くらし(`/life`)・システム(`/sys`)・カメラ(`/watch/live`)とし、見守り・システムは「一覧のカード → タップで詳細画面(`/watch/<src>`・`/sys/<section>`)」の2段構成にした。スマホで開いたとき下までスクロールしなくても全体が分かるようにするため。詳細画面へ移した内容を指していた古いURL(`/watch?src=&hour=`・`/watch?tl_all=`・`/sys?nas_days=`)は新しい画面へ302で送る。
根拠: [モジュールdocstring] (行番号: 2〜24)

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `json` | 標準 | マニフェストのJSONエンコード | 根拠: [インポート宣言] (行番号: 24 / 抜粋: "import json") |
| `fastapi.APIRouter` / `HTTPException` / `Response` | 外部 | ルーター定義、404送出、レスポンス組み立て | 根拠: [インポート宣言] (行番号: 25 / 抜粋: "from fastapi import APIRouter, HTTPException, Response") |
| `fastapi.responses.FileResponse` / `HTMLResponse` / `RedirectResponse` | 外部 | 画像ファイル配信・HTML返却・リダイレクト | 根拠: [インポート宣言] (行番号: 29 / 抜粋: "from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse") |
| `config` | 外部 | `DASHBOARD_BASE_PATH`/`ASA_NOTE_URL`の取得 | 根拠: [インポート宣言] (行番号: 32 / 抜粋: "import config") |
| `services.dashboard_page_service` | 外部 | 各ページのHTML組み立て | 根拠: [インポート宣言] (行番号: 34 / 抜粋: "from services import (") |
| `services.dashboard_pwa_service` | 外部 | マニフェスト・アイコンの生成 | 根拠: [インポート宣言] (行番号: 27) |
| `services.home_status_service` | 外部 | カードの取得・キャッシュ、`QUEST_APP_PATH`/`MOBILE_PAGE_REFRESH_SEC`/`get_now_jst` | 根拠: [インポート宣言] (行番号: 27) |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `config.DASHBOARD_BASE_PATH` / `config.ASA_NOTE_URL` | 実際の値は`config.py`側の定義に依存し不明。 | 根拠: [変数参照] (行番号: 31, 105 / 抜粋: "_BASE_PATH = config.DASHBOARD_BASE_PATH") |
| `home_status_service.collect_status_cards` / `get_cached_materials` | 実装(DB読み取り・キャッシュ)は`home_status_service.py`側にあり、本ファイルからは呼び出しのみ。 | 根拠: [関数呼び出し] (行番号: 97, 131 / 抜粋: "home_status_service.collect_status_cards()") |
| `dashboard_page_service`の各`render_*`関数 | 実装(HTML組み立て)は`dashboard_page_service.py`側にあり、本ファイルからは呼び出しのみ。 | 根拠: [関数呼び出し] (行番号: 99, 118, 133, 145, 153) |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### モジュールレベル定数（`router` / `_BASE_PATH` / `_STATUS_PATH` / `_QUEST_APP_PATH` / `_LEGACY_TAB_REDIRECTS`）

* **役割**: `router`はAPIRouterインスタンス。`_BASE_PATH`は`config.DASHBOARD_BASE_PATH`。`_STATUS_PATH`はホームページの自動更新フラグメントのパス(`{_BASE_PATH}/status`)。`_QUEST_APP_PATH`はfamily-questへのパス(`home_status_service.QUEST_APP_PATH`の再参照)。`_LEGACY_TAB_REDIRECTS`はStreamlit版の`?tab=`クエリ値(`home`/`watch`/`life`/`sys`)から新しいページパスへの対応表。
* 根拠: `router = APIRouter()` (行番号: 29)、`_BASE_PATH = config.DASHBOARD_BASE_PATH` (行番号: 31)、`_STATUS_PATH = f"{_BASE_PATH}/status"` (行番号: 32)、`_QUEST_APP_PATH = home_status_service.QUEST_APP_PATH` (行番号: 34)、`_LEGACY_TAB_REDIRECTS = {"home": _BASE_PATH, "watch": f"{_BASE_PATH}/watch",\n                         "life": f"{_BASE_PATH}/life", "sys": f"{_BASE_PATH}/sys"}` (行番号: 39〜40)


* **引数/リクエスト**: 該当なし
* 根拠: 同上


* **戻り値/レスポンス**: 該当なし
* 根拠: 同上


* **副作用**: なし
* 根拠: 同上


* **エラーハンドリング**: なし
* 根拠: 同上



### `GET {DASHBOARD_BASE_PATH}/app.webmanifest` (`dashboard_manifest`)

* **役割**: ホーム画面に追加したときアドレスバー無し(standalone)で開くためのWebアプリマニフェストをJSONで返す。
* 根拠: [ルート定義] (行番号: 48〜54 / 抜粋: '@router.get(f"{_BASE_PATH}/app.webmanifest", include_in_schema=False)\ndef dashboard_manifest() -> Response:')


* **引数/リクエスト**: なし
* 根拠: [関数定義] (行番号: 49)


* **戻り値/レスポンス**: `Response`(`media_type="application/manifest+json"`、`dashboard_pwa_service.build_dashboard_manifest()`をJSONエンコードした本文)
* 根拠: [戻り値] (行番号: 51〜54)


* **副作用**: なし
* 根拠: [関数本体] (行番号: 51〜54)


* **エラーハンドリング**: なし
* 根拠: [関数本体] (行番号: 48〜54)



### `GET {DASHBOARD_BASE_PATH}/icon-{size}.png` (`dashboard_icon`)

* **役割**: ホーム画面アイコンのPNGを返す(マニフェストと`apple-touch-icon`から参照される)。1日(86400秒)のキャッシュヘッダーを付ける。
* 根拠: [ルート定義] (行番号: 57〜67 / 抜粋: '@router.get(f"{_BASE_PATH}/icon-{{size}}.png", include_in_schema=False)\ndef dashboard_icon(size: int) -> Response:')


* **引数/リクエスト**: `size: int`(パスパラメータ)
* 根拠: [関数定義] (行番号: 58)


* **戻り値/レスポンス**: `Response`(`media_type="image/png"`、`Cache-Control: public, max-age=86400`)
* 根拠: [戻り値] (行番号: 62〜67)


* **副作用**: なし
* 根拠: [関数本体] (行番号: 60〜67)


* **エラーハンドリング**: `size`が`dashboard_pwa_service.DASHBOARD_ICON_SIZES`に含まれない場合は`404`(`HTTPException`)。
* 根拠: [エラーハンドリング] (行番号: 60〜61 / 抜粋: 'if size not in dashboard_pwa_service.DASHBOARD_ICON_SIZES:\n        raise HTTPException(status_code=404, detail="unknown icon size")')



### `GET {DASHBOARD_BASE_PATH}/sw.js` (`dashboard_service_worker`)

* **役割**: **(2026-11-12 新設)** オフライン画面用のService Worker(`static/dashboard/sw.js`=`dashboard_page_service.SERVICE_WORKER_PATH`)を返す。Service Workerは自分のURLより上の階層を制御できないため、`static/`配下ではなくベースパス直下のURLで配信してスコープを`{DASHBOARD_BASE_PATH}/`にする。
* 根拠: [関数定義] (行番号: 102 / 抜粋: "def dashboard_service_worker() -> FileResponse:")


* **引数/リクエスト**: なし
* **戻り値/レスポンス**: `FileResponse`(`text/javascript; charset=utf-8`、`Cache-Control: no-cache`)
* **副作用**: なし
* **エラーハンドリング**: なし(ファイルが無い場合の扱いは`FileResponse`の挙動に依存)


### `GET {DASHBOARD_BASE_PATH}/m` (`legacy_mobile_path_redirect`)

* **役割**: **(#829で新設)** 旧「かんたん表示」(`/dashboard/m`)のURLを新しいホームページ(`{_BASE_PATH}/`)へ301リダイレクトする。Streamlit版廃止前は本体(詳細表示)とかんたん表示が別URLだったため、スマートフォンのホーム画面に旧URLを追加している可能性がある。
* 根拠: [ルート定義] (行番号: 70〜78 / 抜粋: '@router.get(f"{_BASE_PATH}/m", include_in_schema=False)\ndef legacy_mobile_path_redirect() -> RedirectResponse:')


* **引数/リクエスト**: なし
* 根拠: [関数定義] (行番号: 71)


* **戻り値/レスポンス**: `RedirectResponse`(`status_code=301`、`url=f"{_BASE_PATH}/"`)
* 根拠: [戻り値] (行番号: 78 / 抜粋: 'return RedirectResponse(url=f"{_BASE_PATH}/", status_code=301)')


* **副作用**: なし
* 根拠: [関数本体] (行番号: 78)


* **エラーハンドリング**: なし
* 根拠: [関数本体] (行番号: 70〜78)



### `GET {DASHBOARD_BASE_PATH}` / `GET {DASHBOARD_BASE_PATH}/` (`dashboard_home`)

* **(2026-12-19 #1246)** `_home_status_parts`は先に`build_service_cards`でタイルを作り、そのうちアプリのタイル(`new_tab`)を`build_home_alerts(..., app_tiles=…)`に渡す。アプリの「停止中」がホームのサマリー(自動更新のフラグメントも同じ材料)に数えられる。
* 根拠: [関数定義] (行番号: 167 / 抜粋: "def _home_status_parts(cards) -> dict:")
* **(2026-12-19 #1233)** `_home_status_parts`は`build_service_cards`に`recording`を渡さない(「🎥 録画」タイルをやめたため)。
* **(2026-11-24 改訂)** `_home_status_parts(cards)`が返す材料は`dashboard_path`・`refresh_sec`・`service_cards`・`alerts_html`の4つだけになった。`service_cards`は`home_status_service.build_service_cards`(サーバー・NAS・録画・ファミクエ・あさノート・よるノートのタイル)で、`collect_link_health(config.ASA_NOTE_URL, config.YORU_NOTE_URL)`と`get_camera_recording_states()`の結果から作る。今日の天気(`weather_html`)・カメラの写真(`stills_html`)・今日の動き(`heatmap_html`)・外部リンク(`quest_path`等)はホームに出さなくなったため渡さない(カメラの写真・今日の動きは見守りページ、外部アプリはタイル)。下の記述のうち天気・今日の動き・外部リンクに関する部分は現在のコードには当てはまらない。
* 根拠: [関数定義] (行番号: 167 / 抜粋: "def _home_status_parts(cards) -> dict:")

* **(2026-11-12 UX改善)** ホームの材料(サマリー・天気・カメラの写真・今日の動き・外部リンクの稼働状況)は`_home_status_parts(cards)`が1か所で作り、ページ本体(`render_home_page`)と自動更新フラグメント(`render_home_status_section`)の両方へ同じ辞書を渡す。`hm_loc`/`hm_metric`/`hm_src`が付いたURL(ヒートマップがホームにあった頃のブックマーク等)は、同じクエリのまま`{DASHBOARD_BASE_PATH}/life?...#climate-heatmap`へ302で送る。下の記述のうち、ホームでヒートマップを描画する部分・`dashboard_home`内で`collect_link_health`を直接呼ぶ部分は現在のコードには当てはまらない(`_home_status_parts`へ移動)。
* 根拠: [関数定義] (行番号: 167 / 抜粋: "def _home_status_parts(cards) -> dict:")

* **(新機能)** クエリパラメータ`hm_src`(`security`/`takasago`/`itami`。動きの対象)を追加し、`hm_metric`に`act`(動き)を加えた。不正な値は既定(防犯・温度)。`_home_climate_html`は選んでいる指標の分だけ読む(動きを選んだときだけ`home_status_service.get_hourly_activity`、温度・湿度のときは`get_hourly_climate`)。`/status`も同じ引数を受け取る。

* **(新機能)** クエリパラメータ`hm_loc`(`itami`/`takasago`。**(新機能)** 長岡京の`nagaokakyo`を追加。値は`home_status_service.CLIMATE_SITES`のキー)・`hm_metric`(`temp`/`hum`)を追加した。ホームの「過去30日の温度/湿度」ヒートマップの拠点・指標で、不正な値は既定(伊丹・温度)にする。`_home_climate_html`が10分キャッシュの集計(`home_status_service.get_hourly_climate`)から作り、`climate_html`として渡す。

* **役割**: ホームページ(ステータスカード＋見守り/くらし/システムへの導線＋外部リンク)を返す。クエリパラメータ`tab`(Streamlit版の`?tab=watch`等)が指定されていれば、`_LEGACY_TAB_REDIRECTS`を使って対応する新しいページへ302リダイレクトする(未知の値は`_BASE_PATH`=ホームへ)。 **(新機能)** ホームの「📊 今日の動き」(防犯・高砂・伊丹の3行ヒートマップ)を`_home_heatmap_html()`で作って`heatmap_html`として渡す。元データは`home_status_service.get_sensor_data_today()`(60秒キャッシュ)。
* 根拠: [ルート定義] (行番号: 84〜110 / 抜粋: '@router.get(_BASE_PATH, include_in_schema=False)\n@router.get(f"{_BASE_PATH}/", include_in_schema=False)\ndef dashboard_home(tab: str | None = None, hm_loc: str | None = None, hm_metric: str | None = None) -> Response:')


* **引数/リクエスト**: `tab: str | None = None`、`hm_loc: str | None = None`、`hm_metric: str | None = None`(いずれもクエリパラメータ)
* 根拠: [関数定義] (行番号: 86)


* **戻り値/レスポンス**: `tab`指定時は`RedirectResponse`(`status_code=302`)。それ以外は`HTMLResponse`(`dashboard_page_service.render_home_page`の結果)。
* 根拠: [戻り値] (行番号: 95, 98〜110)


* **副作用**: `home_status_service.collect_status_cards()`経由でDBの読み取り(TTLキャッシュ付き)。**(新機能)** `home_status_service.collect_link_health(config.ASA_NOTE_URL, config.YORU_NOTE_URL)`でファミクエ・あさノート・よるノートの稼働チェック(DB読み取り・あさノートへのHTTP GET。TTL60秒のキャッシュ付き)を行い、結果を`render_home_page`の`link_health`に渡して外部リンクを色分けする。
* **(2026-11-23)** 材料は`home_status_service.render_within_budget(_collect_home_status)`で集める(取得を同時に進め、外部サイト・NASの待ちで最初の描画=PWAの起動画面を長引かせない)。間に合わなかった材料があれば`pending`を`render_home_page`に渡し、ページ側が数秒後に取り直す。`_collect_home_status()`は`collect_status_cards()`と`_home_status_parts(cards)`をまとめて返す関数で、ホーム本体と`/status`が共有する。
* 根拠: [関数呼び出し] (参照: dashboard_home / 抜粋: "(cards, fetched_at, parts), pending = home_status_service.render_within_budget(_collect_home_status)")、`def _collect_home_status():` (行番号: 146)、[稼働チェック] (参照: _home_status_parts / 抜粋: "service_cards, alerts = home_status_service.collect_home_alerts(cards, dashboard_path=dashboard_path)")(稼働チェックは`home_status_service.collect_home_alerts`の中で行う)


* **エラーハンドリング**: `tab`が`_LEGACY_TAB_REDIRECTS`に無い値の場合は`.get(tab, _BASE_PATH)`によりホームへフォールバックする(例外は送出しない)。
* 根拠: [条件分岐] (行番号: 93〜95 / 抜粋: 'if tab is not None:\n        target = _LEGACY_TAB_REDIRECTS.get(tab, _BASE_PATH)\n        return RedirectResponse(url=target, status_code=302)')



### `GET {DASHBOARD_BASE_PATH}/status` (`dashboard_status_fragment`)

* **(2026-11-23)** ホーム本体と同じく`render_within_budget(_collect_home_status)`で材料を集め、`pending`を`render_home_status_section`に渡す。
* 根拠: [関数呼び出し] (行番号: 213 / 抜粋: "    (cards, fetched_at, parts), pending = home_status_service.render_within_budget(_collect_home_status)")

* **(2026-11-12 UX改善)** クエリパラメータ(`hm_loc`等)は受け取らなくなった。`render_home_status_section(cards, fetched_at, **_home_status_parts(cards))`を返す。

* **(新機能)** `hm_loc`/`hm_metric`を受け取り、ホーム本体と同じ`_home_climate_html`で温湿度ヒートマップを含める(自動更新で選択が戻らないよう、ホームのJSが現在のクエリ文字列を付けて取得する)。

* **役割**: ホームページの自動更新用に、カードと外部リンクのブロック(`<div id="status">`)を返す。 **(新機能)** ホームの「📊 今日の動き」(防犯・高砂・伊丹の3行ヒートマップ)を`_home_heatmap_html()`で作って`heatmap_html`として渡す。元データは`home_status_service.get_sensor_data_today()`(60秒キャッシュ)。 **(新機能)** 自動更新でも同じ`_home_heatmap_html()`を`heatmap_html`として渡すので、ホーム本体とヒートマップの位置・内容が食い違わない。
* 根拠: [ルート定義] (行番号: 113〜123 / 抜粋: '@router.get(_STATUS_PATH, include_in_schema=False)\ndef dashboard_status_fragment(hm_loc: str | None = None, hm_metric: str | None = None) -> HTMLResponse:')


* **引数/リクエスト**: なし
* 根拠: [関数定義] (行番号: 114)


* **戻り値/レスポンス**: `HTMLResponse`(`dashboard_page_service.render_home_status_section`の結果)
* 根拠: [戻り値] (行番号: 117〜123)


* **副作用**: `home_status_service.collect_status_cards()`経由でDBの読み取り(ホームページ本体と同じTTLキャッシュを共有)。**(新機能)** 外部リンク(ファミクエ・あさノート)の稼働チェック結果(`collect_link_health`。同じキャッシュを共有)も含め、フラグメントに外部リンクのブロックを入れる(自動更新で色が更新され、リンクが消えないようにするため)。
* 根拠: [関数呼び出し] (行番号: 116)


* **エラーハンドリング**: なし(個々の取得失敗は`home_status_service`側で吸収される)
* 根拠: [関数本体] (行番号: 113〜123)



### `GET {DASHBOARD_BASE_PATH}/watch` (`dashboard_watch`)

* **(2026-11-24 改訂)** 見守りの一覧(見守りの4枚のカード・カメラの写真・今日の動き・防犯ログ/タイムラプスへの入口)を返す。`collect_status_cards()`のカードと`get_sensor_data_today()`(今日の全件)を`render_watch_page(cards, ..., df_today=...)`に渡す。ログ・日付/機器での絞り込み・時間帯の詳細は詳細画面(`dashboard_watch_detail`)、ライブ映像・最近の写真・タイムラプスはカメラのページ(`dashboard_watch_live`)へ移した。引数は従来どおり受け取り、`src`が`HEATMAP_SOURCES`のいずれかなら`/watch/<src>`へ(`date`・`device`・`hour`・`hdev`を引き継ぎ、`hour`があれば`#hour-log`付き。Issue #1179 で遷移先を変数に分けて組み立てるようにした。挙動は同じ)、`tl_all`があれば`/watch/live?tl_all=...#timelapse-section`へ302で送る。それ以外の`date`/`device`は無視して一覧を出す(行き先を1つに決められないため)。戻り値は`Response`。下の記述(ログ・ヒートマップを一覧で描いていた頃のもの)は現在のコードには当てはまらない。
* 根拠: [関数定義] (行番号: 220 / 抜粋: "def dashboard_watch(")

### `GET {DASHBOARD_BASE_PATH}/watch/live` (`dashboard_watch_live`)

* **役割**: **(2026-11-24 新設)** 📷カメラのページ(下部ナビの「カメラ」)。`dashboard_page_service.render_watch_live_page`にタイムラプス(`timelapse_service.list_timelapses()`)を渡して返す。`?camera=<id>`はブラウザ側(`camera.js`)が読む。`/watch/{src}`より先に定義している(`live`が`src`として照合されないように)。
* **引数/リクエスト**: クエリ`tl_all`(`"1"`のときタイムラプスの先頭10件の上限を外す)
* **戻り値/レスポンス**: `HTMLResponse`
* **副作用**: NAS上のタイムラプス・スナップショットの一覧の読み取り(`render_watch_live_page`内)
* **エラーハンドリング**: なし
* 根拠: [関数定義] (行番号: 256 / 抜粋: "def dashboard_watch_live(tl_all: str | None = None) -> HTMLResponse:")

### `GET {DASHBOARD_BASE_PATH}/watch/{src}` (`dashboard_watch_detail`)

* **役割**: **(2026-11-24 新設)** 見守りの詳細画面(`src`=`security`/`takasago`/`itami`)。`dashboard_page_service.parse_log_source(src)`が None(知らない値)なら`/watch`へ302。日付指定(`parse_log_date(date)`)があれば`get_sensor_data_for_day`で指定日の全件を`df_sensor`にして`df_heatmap`は渡さず、無ければ共通キャッシュの`df_sensor`と今日の全件(`get_sensor_data_today()`)を`df_heatmap`として渡す(以前の`dashboard_watch`と同じ取り方)。高砂・伊丹のときは`collect_status_cards()`から`anchor`が`/<src>`のカードを探して画面先頭に出す。
* **引数/リクエスト**: パス`src`、クエリ`date`・`device`・`hour`(`parse_log_hour`)・`hdev`
* **戻り値/レスポンス**: `HTMLResponse`(`render_watch_detail_page`)または`RedirectResponse`(302)
* **副作用**: DBの読み取り(TTLキャッシュ付き。日付指定時は指定日をDBから)
* **エラーハンドリング**: 不正な`date`・`hour`は無視して通常表示
* 根拠: [関数定義] (行番号: 271 / 抜粋: "def dashboard_watch_detail(")

* **(新機能)** クエリパラメータ`tl_all`(`1`のときタイムラプス一覧の先頭10件の上限を外す)を追加し、`timelapse_service.list_timelapses()`の結果を`render_watch_page`へ渡す。

* **役割**: 👀見守りページを返す。`home_status_service.get_cached_materials()`で材料(`df_sensor`)を取得し、`dashboard_page_service.render_watch_page`に渡す。**(不具合修正)** 以前は`materials.df_security_log`(常に空の`security_logs`テーブル由来)も渡していたが、この材料自体が`get_cached_materials()`から削除されたため、渡すのは`df_sensor`のみになった(防犯ログは`render_watch_page`内部で`df_sensor`から`home_status_service.camera_motion_log`により抽出される)。 **(新機能)** 日付未指定のときは、共通キャッシュ(直近N件)の`df_sensor`を表・防犯ログに使い、活動ヒートマップ用に`home_status_service.get_sensor_data_today()`(今日の全件。TTLキャッシュ)を`df_heatmap`として`render_watch_page`へ渡す(直近N件では今日の早い時間帯が欠けうるため)。日付指定時は指定日の全件が既に`df_sensor`なので`df_heatmap`は渡さない。 **(新機能)** クエリ`hour`・`src`・`hdev`を追加(ヒートマップのマスをタップした先)。`parse_log_hour`/`parse_log_source`で検証し、不正値は無視する。`hour`と`src`が有効なとき、その日(`date`未指定なら今日)のその時間のログを「時間帯の詳細」として出す。`hdev`はその機器だけに絞る(`device`フィルタとは独立)。
* 根拠: [ルート定義] (行番号: 129〜139 / 抜粋: '@router.get(f"{_BASE_PATH}/watch", include_in_schema=False)\ndef dashboard_watch(date: str | None = None, device: str | None = None) -> HTMLResponse:')


* **引数/リクエスト**: **(新機能)** クエリ`device`(`device_id`、任意)で高砂・伊丹のセンサーログをその機器だけに絞る(`render_watch_page(selected_device=...)`に渡す。一覧に無い値は無視される。防犯ログは対象外)。クエリ`date`(`YYYY-MM-DD`、任意)。**(新機能)** 指定があれば`dashboard_page_service.parse_log_date`で解釈し、その日のログだけを表示する。この場合は共通キャッシュ(直近`MOBILE_SENSOR_ROW_LIMIT`件)ではなく`home_status_service.get_sensor_data_for_day`でDBから指定日の全件を取る。形式が不正な値は無視して通常表示になる。
* 根拠: [関数定義] (行番号: 220 / 抜粋: "def dashboard_watch(")、[日付の解釈] (行番号: 285 / 抜粋: "selected_date = dashboard_page_service.parse_log_date(date)")


* **戻り値/レスポンス**: `HTMLResponse`(見守りページ全体のHTML)
* 根拠: [戻り値] (行番号: 138〜146)


* **副作用**: `get_cached_materials()`(日付未指定時)または`get_sensor_data_for_day`(日付指定時)経由でDBの読み取り
* 根拠: [材料の取得] (行番号: 134〜137)


* **エラーハンドリング**: 不正な`date`はエラーにせず無視する(ブックマークの壊れたURLでも開けるように)。
* 根拠: [関数本体] (行番号: 130〜146)



### `GET {DASHBOARD_BASE_PATH}/life` (`dashboard_life`)

* **(2026-11-24 改訂)** `get_cached_materials()`を呼ばなくなり、`render_life_page`へ`daily_cost_rows`を渡さない(日別の電気代は電気ページの「今月のまとめ」へ移した)。下の「(不具合修正) `get_cached_materials()`も呼び…」は現在のコードには当てはまらない。
* 根拠: [関数定義] (行番号: 313 / 抜粋: "def dashboard_life(")

* **(新機能)** クエリ`hm_view`(`days`=30日の推移/`day`=拠点を並べる)・`hm_date`(並べる日)も受け取り、`dashboard_page_service.parse_climate_view`/`parse_climate_date`(過去`CLIMATE_DAYS`日の範囲外・不正な値は今日)で解釈して`render_home_climate_heatmap`の`view`/`day`に渡す。
* **(2026-11-12 UX改善)** クエリ`hm_loc`/`hm_metric`/`hm_src`を受け取り、`_climate_heatmap_html`(旧`_home_climate_html`)の出力を`render_life_page`の`climate_html`に渡す(過去30日ヒートマップをホームから移した)。
* 根拠: [関数定義] (行番号: 179 / 抜粋: "def _climate_heatmap_html(")
* `hm_metric=car` のときだけ `home_status_service.get_hourly_car_away()` を読み、`render_home_climate_heatmap(car_away=...)` に渡す（温湿度の集計は読まない）。

* **役割**: 💡くらしページを返す。`collect_status_cards()`のカードのうち`life`グループだけを`dashboard_page_service.render_life_page`で描画する。**(不具合修正)** `get_cached_materials()`も呼び、`materials.daily_cost_rows`(日別の電気代推移)を渡すようにした。電気代カードをタップしても意味のある詳細が無かった不具合の修正。
* 根拠: [ルート定義] (行番号: 141〜149 / 抜粋: '@router.get(f"{_BASE_PATH}/life", include_in_schema=False)\ndef dashboard_life() -> HTMLResponse:')


* **引数/リクエスト**: なし
* 根拠: [関数定義] (行番号: 142)


* **戻り値/レスポンス**: `HTMLResponse`(くらしページ全体のHTML)
* 根拠: [戻り値] (行番号: 145〜149)


* **副作用**: `collect_status_cards()`・`get_cached_materials()`経由でDBの読み取り(同じTTLキャッシュを共有するため二重取得にはならない)
* 根拠: [関数呼び出し] (行番号: 143〜144)


* **エラーハンドリング**: なし
* 根拠: [関数本体] (行番号: 141〜149)



### `GET {DASHBOARD_BASE_PATH}/power` (`dashboard_power`)

* **(2026-11-24 改訂)** くらしの「💰 今月の電気代」カードのタップ先。`get_cached_materials()`の`monthly_cost`・`last_month_cost`と、日別の電気代も`render_power_page`へ渡し、先頭に「🧾 今月のまとめ」を出す(カードと同じ数字)。**(Issue #1178 で変更)** 日別の電気代は共通の材料から外れ、このページを開いたときだけ `home_status_service.get_daily_cost_rows()`(10分キャッシュ)で取る。

* **役割**: **(新機能)** ⚡電気ページ。`power_analysis_service.build_power_report(days)`の結果を`power_page_service.render_power_page`で描く(月ごとの推移・日別の電気代・気温との関係・テレビの使い方)。分析は10分キャッシュされる。`async def`にしない(DB取得とpandasの計算が同期のため、イベントループを止めない)。
* **引数/リクエスト**: クエリ`days`(30/60/90。それ以外の値・数値でない値は既定の30。`str | None`で受けて自前で変換するので422にならない)。日別・気温・テレビの対象期間を切り替える。
* 根拠: `def dashboard_power(days: str | None = None) -> HTMLResponse:` (行番号: 491)

### `GET {DASHBOARD_BASE_PATH}/updates` (`dashboard_updates`)

* **役割**: **(新機能)** アップデートページを返す。`release_history_service.get_release_history()`でダッシュボード・ファミクエ・あさノート・よるノートの更新履歴を集め、`dashboard_page_service.render_updates_page`に渡す。あさノート・よるノートは外部から取得する(タイムアウト・キャッシュ付き。失敗しても残りのアプリは表示する)。`async def`にしない(外部取得が同期のため、イベントループを止めない)。
* **引数/リクエスト**: クエリ`app`(`dashboard`/`quest`/`asa`/`yoru`、任意)で1アプリに絞る。未知の値は無視して全件。
* 根拠: `def dashboard_updates(app: str | None = None) -> HTMLResponse:` (行番号: 512)

### `GET {DASHBOARD_BASE_PATH}/sys` (`dashboard_sys`)

* **(2026-11-24 改訂)** システムの一覧(全体サマリー+カード)を返す。材料は`_sys_materials()`(`get_cached_materials()`・現在時刻・`collect_status_cards(now)`・`build_freshness_rows`(Issue #1182 以降は在否判定の行のため `car=get_car_summary()` も渡す)・`read_health_result(now)`・`collect_link_health(...)`・`build_sys_cards(...)`をまとめて返す。詳細画面と共有)で集め、`render_sys_page(sys_cards, rows, dashboard_path=..., health=...)`に渡す。`nas_days`が付いていればNASの詳細画面(`/sys/nas?nas_days=...`)へ302で送る(NASの容量推移が一覧にあった頃のURL)。戻り値は`Response`。下の記述(NAS容量グラフ・起動履歴・ログ欄を一覧で描いていた頃のもの)は、現在は`dashboard_sys_detail`の各画面に当てはまる。
* 根拠: [関数定義] (行番号: 341 / 抜粋: "def _sys_materials():")、[関数定義] (行番号: 356 / 抜粋: "def dashboard_sys(nas_days: str | None = None) -> Response:")

* **(2026-11-12 UX改善)** `home_status_service.read_health_result(now)`(毎時の定期チェックの結果)を`render_sys_page`の`health`に渡す。

* **(新機能)** `render_sys_page`に`log_groups=log_download_service.list_log_groups()`を渡し、ログのダウンロード欄(ローテーション分をまとめたチェックボックス)を表示する。
* 根拠: (行番号: 303 / 抜粋: "log_groups=log_download_service.list_log_groups(),")

* **(新機能・起動履歴)** `system_info_service.get_boot_history()`の結果を`render_sys_page(boot_history=...)`に渡し、システムページに「サーバーの起動履歴」を出す。Gitの状態は含めない(ページ表示後にJSが`GET /api/system/git/status`から取得する)。

* **役割**: 🔧システムページを返す。`get_cached_materials()`で材料を取得し、`home_status_service.get_now_jst()`の現在時刻とあわせて`dashboard_page_service.render_sys_page`に渡す。**(不具合修正)** `materials.nas_history`(NASの容量履歴)も渡すようにした。NASカードをタップしても容量履歴を見る手段が無かった不具合の修正。
* 根拠: [ルート定義] (行番号: 152〜165 / 抜粋: '@router.get(f"{_BASE_PATH}/sys", include_in_schema=False)\ndef dashboard_sys(nas_days: str | None = None) -> HTMLResponse:')


* **引数/リクエスト**: **(新機能)** クエリ`nas_days`(7/30/90のいずれか。それ以外の値・数値でない値は既定の30。`str | None`で受けて自前で変換するので422にならない)。NAS容量グラフの表示期間で、`home_status_service.get_nas_history(nas_days)`を`render_sys_page`の`nas_history`に渡す(以前の`materials.nas_history`=直近200件は使わなくなった)。
* 根拠: [関数定義] (行番号: 153)


* **戻り値/レスポンス**: `HTMLResponse`(システムページ全体のHTML)
* 根拠: [戻り値] (行番号: 156〜165)


* **副作用**: `get_cached_materials()`経由でDBの読み取り
* 根拠: [関数呼び出し] (行番号: 154〜155)


* **エラーハンドリング**: なし
* 根拠: [関数本体] (行番号: 152〜165)



### `GET {DASHBOARD_BASE_PATH}/sys/logs` (`dashboard_download_logs`)

* **(2026-12-19 #1225)** エラーの `detail` を日本語にした(未選択=「ダウンロードするログを選んでください」、一覧に無い・読み取り中に消えた=`_LOGS_NOT_FOUND`)。ブラウザで開いた場合は `render_error_response` がこの文言を案内画面に出し、「← 管理者向けへ戻る」(`/sys/admin#log-download`)を付ける。
* 根拠: `_LOGS_NOT_SELECTED = "ダウンロードするログを選んでください"` (行番号: 349)
* **(2026-12-19 #1225 新設) `wants_dashboard_page(path, accept)` / `render_error_response(path, status_code, detail=None)`**: `unified_server` の例外ハンドラーが使う。`wants_dashboard_page` は `config.DASHBOARD_ENABLED` が真で、パスがベースパス配下(`static/`・`snapshot/`・`sw.js`・マニフェスト・アイコン・自動更新の `/status` を除く)、かつ `Accept` に `text/html` を含むとき真。`render_error_response` は `/sys/logs` の 400/404/413 なら理由と管理者向けへの戻りを、その他の404は「ページが見つかりませんでした」、それ以外は「表示できませんでした」を、`dashboard_page_service.render_error_page` で同じステータスのまま返す。
* 根拠: [関数定義] (行番号: 380 / 抜粋: "def wants_dashboard_page(path: str, accept: str | None) -> bool:")、[関数定義] (行番号: 395 / 抜粋: "def render_error_response(path: str, status_code: int, detail: object = None) -> HTMLResponse:")

* **役割**: システムページの「ログのダウンロード」でチェックしたログ(複数可)を、機密情報を伏せて1つのテキストにしてダウンロードさせる。`group`クエリ(複数指定可)は一覧のチェックボックスの値(ローテーション分をまとめたグループ名)で、`log_download_service.resolve_log_groups`が列挙した一覧との完全一致でしか解決しない(パス・`..`・`.log.1`の名前は一覧に無いので404)。選択した内容の見積もり合計が`config.LOG_DOWNLOAD_MAX_TOTAL_MB`を超える場合は413。本文は`read_groups_for_download`のマスク済みテキストで、`Content-Disposition: attachment`(保存名は`download_filename`)・`Cache-Control: no-store`・`text/plain; charset=utf-8`で返す。認証は設けず、既存のダッシュボードと同じネットワーク制御(LAN/Tailscale限定のFW、外部はCloudflare Access)に委ねる。
* 根拠: [関数定義] (行番号: 421〜447 / 抜粋: "def dashboard_download_logs(group: list[str] = Query(default=[])) -> Response:")

* **引数/リクエスト**: クエリパラメータ`group: list[str]`(ページのフォームがチェックされた分だけ送る)
* **戻り値/レスポンス**: 200で添付ファイル(`Response`)。未選択は400、一覧に無い名前は404、合計サイズ超過は413(いずれも`HTTPException`)
* **副作用**: ログファイルの読み取りのみ
* **エラーハンドリング**: 上記の400/404/413。一覧の取得後にファイルが消えた場合など、読み取り中の`OSError`も404にする

### `GET {DASHBOARD_BASE_PATH}/sys/{section}` (`dashboard_sys_detail`)

* **役割**: **(2026-11-24 新設)** システムの詳細画面(`section`は`dashboard_page_service.SYS_SECTION_TITLES`のキー=`server`/`nas`/`health`/`backup`/`data`/`apps`/`admin`)。知らない値は`/sys`へ302。`_sys_materials()`の材料に加え、`nas`は`get_nas_history(days)`(`nas_days`が7/30/90以外・数値でなければ既定30日)、`server`は`system_info_service.get_boot_history()`、`admin`は`log_download_service.list_log_groups()`を取得して`render_sys_detail_page`へ渡す。`/sys/logs`(ログのダウンロード)は先に定義しているのでここには来ない。
* **引数/リクエスト**: パス`section`、クエリ`nas_days`(NASの画面だけが使う)
* **戻り値/レスポンス**: `HTMLResponse`または`RedirectResponse`(302)
* **副作用**: DBの読み取り(TTLキャッシュ付き)、外部リンクの稼働チェック(キャッシュ付き)、ログ一覧の列挙(admin)
* **エラーハンドリング**: 不正な`nas_days`は既定の30日
* 根拠: [関数定義] (行番号: 451 / 抜粋: "def dashboard_sys_detail(section: str, nas_days: str | None = None) -> Response:")

### `GET {DASHBOARD_BASE_PATH}/static/{filename}` (`dashboard_static`)

* **(2026-12-19 #1230)** この直前に `GET {DASHBOARD_BASE_PATH}/help`(`dashboard_help`)を追加した。「📖 カードの色と見方」(`dashboard_page_service.render_help_page`)を返す。システム一覧の下のリンクから開く(下部ナビは増やさない)。
* 根拠: [関数定義] (行番号: 527 / 抜粋: "def dashboard_help() -> HTMLResponse:")

* **役割**: **(#949)** ページ共通のCSS・各ページのJS(`MY_HOME_SYSTEM/static/dashboard/`の`dashboard.css`・`camera.js`・`git_status.js`・`maintenance.js`)を返す。許可リスト(`dashboard_page_service.resolve_static_asset`)にある名前だけ配信し、それ以外(パストラバーサルを含む)は404。URLの`?v=`(更新時刻)で版が切り替わり、`Cache-Control: no-cache`で毎回再検証させる。
* **引数/リクエスト**: パス`filename`
* **戻り値/レスポンス**: `FileResponse`(Content-Typeはファイル種別ごと)/ 404
* 根拠: `MY_HOME_SYSTEM/routers/dashboard_router.py`の`dashboard_static`

### `GET {DASHBOARD_BASE_PATH}/snapshot/{filename}` (`dashboard_snapshot`)

* **役割**: 見守りページのカメラスナップショット画像を1枚返す。`dashboard_page_service.resolve_snapshot_path`でパストラバーサル対策込みの実パスに解決する。
* 根拠: [ルート定義] (行番号: 164〜170 / 抜粋: '@router.get(f"{_BASE_PATH}/snapshot/{{filename}}", include_in_schema=False)\ndef dashboard_snapshot(filename: str) -> FileResponse:')


* **引数/リクエスト**: `filename: str`(パスパラメータ)
* 根拠: [関数定義] (行番号: 165)


* **戻り値/レスポンス**: `FileResponse`(`media_type="image/jpeg"`)
* 根拠: [戻り値] (行番号: 170)


* **副作用**: なし(ファイル読み取りのみ)
* 根拠: [関数本体] (行番号: 167〜170)


* **エラーハンドリング**: `resolve_snapshot_path`が`None`を返した場合(見つからない/範囲外)は`404`(`HTTPException`)。
* 根拠: [エラーハンドリング] (行番号: 168〜169 / 抜粋: 'if path is None:\n        raise HTTPException(status_code=404, detail="snapshot not found")')



## 5. 処理フロー図

```mermaid
flowchart TD
    Start([GET {BASE_PATH} または {BASE_PATH}/]) --> TabCheck{"?tab= が指定されている?"}
    TabCheck -- Yes --> Redirect["_LEGACY_TAB_REDIRECTS.get(tab, BASE_PATH)へ302"]
    TabCheck -- No --> Collect["home_status_service.collect_status_cards()"]
    Collect --> Render["dashboard_page_service.render_home_page(...)"]
    Render --> Return["HTMLResponseを返す"]
```

## 6. 依存関係図

```mermaid
graph TD
    subgraph "dashboard_router.py"
        dashboard_manifest
        dashboard_icon
        legacy_mobile_path_redirect
        dashboard_home
        dashboard_status_fragment
        dashboard_watch
        dashboard_watch_live
        dashboard_watch_detail
        dashboard_life
        dashboard_sys
        dashboard_sys_detail
        dashboard_snapshot
    end

    subgraph "外部モジュール"
        config
        home_status_service["services.home_status_service"]
        dashboard_page_service["services.dashboard_page_service"]
        dashboard_pwa_service["services.dashboard_pwa_service"]
    end

    dashboard_manifest --> dashboard_pwa_service
    dashboard_icon --> dashboard_pwa_service
    dashboard_home --> home_status_service
    dashboard_home --> dashboard_page_service
    dashboard_status_fragment --> home_status_service
    dashboard_status_fragment --> dashboard_page_service
    dashboard_watch --> home_status_service
    dashboard_watch --> dashboard_page_service
    dashboard_life --> home_status_service
    dashboard_life --> dashboard_page_service
    dashboard_sys --> home_status_service
    dashboard_sys --> dashboard_page_service
    dashboard_watch_live --> dashboard_page_service
    dashboard_watch_detail --> home_status_service
    dashboard_watch_detail --> dashboard_page_service
    dashboard_sys_detail --> home_status_service
    dashboard_sys_detail --> dashboard_page_service
    dashboard_snapshot --> dashboard_page_service
    dashboard_home --> config
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 | 根拠 |
| --- | --- | --- | --- |
| 高 | `services/dashboard_page_service.py` | 各`render_*`関数・`resolve_snapshot_path`の実装を確認するため。 | 呼び出し元は本ファイルにあるが実装は別ファイル |
| 高 | `services/home_status_service.py` | `collect_status_cards`/`get_cached_materials`の実装を確認するため。 | 同上 |
| 中 | `unified_server.py` | 本ルーターが`config.DASHBOARD_ENABLED`の条件でどう`include_router`されるかを確認するため。 | 根拠なし(本ファイル外) |

## 8. 保守上の注意点

* ★このパスをCloudflare Accessのバイパス対象に設定してはならない(モジュールdocstring外のCLAUDE.md記載事項だが、`allowed_webhook_paths`とは逆の扱いであることに注意)。
* `_LEGACY_TAB_REDIRECTS`は`DASHBOARD_TABS`のキー(`home`/`watch`/`life`/`sys`)と一致させること。新しいページを追加する場合はこの対応表も更新する。
* **(2026-11-24)** ルートの定義順に注意: `/watch/live`は`/watch/{src}`より前、`/sys/logs`は`/sys/{section}`より前に置く(FastAPIは定義順に照合するため、逆にすると`live`・`logs`が詳細画面として扱われる)。
* `dashboard_home`・`dashboard_status_fragment`・`dashboard_watch`・`dashboard_sys`はいずれも`home_status_service`の`_cached`(TTL60秒)を共有するため、同じリクエスト内で複数ページを開いてもDB読み取り回数は増えない(`tests/test_mobile_status_page.py`の`TestStatusCacheOnTheServerSide`が固定している)。

## 9. 不明事項一覧

| 項目 | 理由 | 必要なファイル |
| --- | --- | --- |
| `config.DASHBOARD_ENABLED`が`False`のときの挙動 | 本ファイルには条件分岐が無く、`include_router`するかどうかは呼び出し元(`unified_server.py`)側の判断であるため。 | `unified_server.py` |
| Cloudflare Accessの実際の設定(バイパス対象になっていないか) | 本ファイルのコメント・CLAUDE.mdの記載のみで、実際のエッジ設定は確認できないため。 | 実機のCloudflare Access設定 |

## 10. 自己検証結果

* [x] 完了: 推測・外部ファイルの仕様を一切含んでいない
* [x] 完了: 全関数・全クラス・全コンポーネントを列挙した
* [x] 完了: 全てのインポート要素を列挙した
* [x] 完了: すべての仕様説明に「根拠（行番号・抜粋）」を明記した
* [x] 完了: 根拠漏れが0件である
* [x] 完了: Mermaid構文にエラーの原因となる記号（エスケープ漏れ）がない
* [x] 完了: 不明事項を漏れなく列挙した

完了

## 追補: くらしページの車の利用の傾向（#1183）

* `dashboard_life` は `render_life_page(..., car_usage=home_status_service.get_car_usage_trends())` を渡す。

* **(新機能)** `/life`と`_climate_heatmap_html`がクエリ`hm_dev`(動きを絞る機器キー。不正・未指定は「すべて」)を受け取り、`render_home_climate_heatmap(device=)`へ渡す。

## 追補: アプリ化と通知(Web Push)

* 追加した経路: `GET /app`(「📲 アプリと通知」)、`GET /push/key`、`POST /push/subscribe`・`/push/unsubscribe`・`/push/test`、`GET /badge.png`(いずれも`{DASHBOARD_BASE_PATH}`配下)。
* `subscribe`は`web_push_service.is_allowed_endpoint`が偽の送り先を400にする。`test`は指定した1台へ送れなければ502。
* 根拠: [関数定義] (参照: dashboard_push_subscribe / 抜粋: "if not web_push_service.is_allowed_endpoint(body.endpoint):")
* `_home_status_parts`のタイルとサマリーの収集は`home_status_service.collect_home_alerts`へ移した(通知の監視と共通にするため)。

## 追記(わが家の研究所)

* `dashboard_life` は `render_life_page` に `lab_question=_lab_question_text()` を渡す。`_lab_question_text` は `lab_service.current_question()` の問いの文を返し、読めないとき(表が無い等)は警告ログを出して None にする(くらしページ全体を落とさない)。
* 研究所のページ(`/dashboard/lab`)そのものは `routers/lab_router.py` にある([lab_router.md](./lab_router.md))。
* ロガー `setup_logging("dashboard")` を持つ(上の警告ログ用)。
