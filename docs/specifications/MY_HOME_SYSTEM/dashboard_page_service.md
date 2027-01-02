## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `dashboard_page_service.py` |
| 言語 | Python |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [home_status_service.md](./home_status_service.md) - カードの判定ロジック・HTML組み立て(`render_status_grid_html`/`format_relative_time`/`format_short_timestamp`/`latest_parking_motion_at`/`camera_motion_log`/`STATUS_CARD_CSS`/`STATUS_SECTION_ID`)の正。**(不具合修正)** 防犯ログのデータソース(`camera_motion_log`)もここにある
* [config.md](./config.md) - `ASSETS_DIR`/`CAMERAS`の提供元
* [dashboard_router.md](./dashboard_router.md) - 本ファイルの各`render_*`関数・`resolve_snapshot_path`の呼び出し元
* [camera_router.md](./camera_router.md) - `camera.js`が呼ぶ`/api/cameras/live/{id}/stream.m3u8`の実体
* [system_router.md](./system_router.md) - `maintenance.js`が呼ぶ`/api/system/restart`・`/api/system/backup`の実体

## 2. ファイルの概要

**(2026-11-24 改訂)** ページ構成は ホーム・見守り(`/watch`。一覧)・見守りの詳細画面(`/watch/<src>`)・カメラ(`/watch/live`)・くらし(`/life`)・システム(`/sys`。一覧)・システムの詳細画面(`/sys/<section>`)になった。スマホで下までスクロールしなくても全体が分かるよう、各ページの先頭にホームと同じカードを置き、中身はカードをタップした先の詳細画面へ移した。下の記述のうち「4ページ」構成を前提とした部分は以前のもの。

ダッシュボード(かんたん表示)のホーム・見守り(`/watch`)・くらし(`/life`)・システム(`/sys`)の4ページのHTML組み立てを担うモジュール。Issue #829で、Streamlit版の「詳細表示」とStreamlitを介さない「かんたん表示」(ステータスカードのみの単一ページ)という2画面構成を廃止し、かんたん表示だけを唯一のダッシュボードとする方針変更に伴い新設された。ホーム画面からの導線としてカードだけでは足りなかった機能(カメラのライブ映像・スナップショットギャラリー・防犯ログ・実家センサーログ・メンテナンス操作)を、Streamlitに依存しないこのモジュールへ移設している。`home_status_service.py`と同じくStreamlitをimportせず、カードの判定・HTML組み立て自体は引き続き`home_status_service.py`が正である。**(不具合修正)** 見守りページの「最近の写真」は以前タップしても拡大できず撮影日時も出ていなかったため、各画像を元ファイルへの`<a target="_blank">`にし、ファイル名から撮影日時を解析してキャプション表示するよう変更した。また防犯ログは書き込み先の無い`security_logs`テーブルではなく、`home_status_service.camera_motion_log`(カメラの動体検知)を読むよう差し替えた(このモジュール自身が`analysis_service.apply_friendly_names`を呼ぶ処理は不要になり削除された)。

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `glob` | 標準 | スナップショット画像ファイルの列挙 | 根拠: [インポート宣言] (行番号: 15 / 抜粋: "import glob") |
| `html` | 標準 | HTMLエスケープ(`html.escape`) | 根拠: [インポート宣言] (行番号: 16 / 抜粋: "import html") |
| `json` | 標準 | 自動更新スクリプトへのURL埋め込み(`json.dumps`) | 根拠: [インポート宣言] (行番号: 17 / 抜粋: "import json") |
| `os` | 標準 | パス操作(`os.path.join`/`os.path.realpath`等) | 根拠: [インポート宣言] (行番号: 18 / 抜粋: "import os") |
| `re` | 標準 | **(不具合修正で追加)** スナップショットのファイル名末尾から撮影日時を抽出する正規表現(`_SNAPSHOT_TIMESTAMP_RE`) | 根拠: [インポート宣言] (行番号: 19 / 抜粋: "import re") |
| `datetime.date`, `datetime.datetime`, `datetime.timedelta` | 標準 | 型ヒント・時刻計算・ファイル名からの日時解析(`datetime.strptime`) | 根拠: [インポート宣言] (行番号: 21 / 抜粋: "from datetime import date, datetime, timedelta") |
| `typing.Any` | 標準 | 型ヒント | 根拠: [インポート宣言] (行番号: 22 / 抜粋: "from typing import Any") |
| `config` | 外部 | `ASSETS_DIR`/`CAMERAS`の取得 | 根拠: [インポート宣言] (行番号: 25 / 抜粋: "import config") |
| `pandas` | 外部 | DataFrame操作 | 根拠: [インポート宣言] (行番号: 26 / 抜粋: "import pandas as pd") |
| `services.home_status_service` | 外部 | カードのHTML組み立て・時刻表記・鮮度判定に使う定数、および**(不具合修正で追加)** 防犯ログのデータソース(`camera_motion_log`) | 根拠: [インポート宣言] (行番号: 28 / 抜粋: "from services import home_status_service") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `config.ASSETS_DIR` | NAS上のパスの実際の値・遅延解決の詳細は`config.py`側に依存し不明。 | 根拠: [変数参照] (行番号: 311, 324 / 抜粋: "img_dir = os.path.join(config.ASSETS_DIR, \"snapshots\")") |
| `config.CAMERAS` | 各カメラ設定(`id`/`name`/`enabled`)の実際の値は`config.py`(devices.json由来)に依存し不明。 | 根拠: [変数参照] (行番号: 550 / 抜粋: "for cam in config.CAMERAS") |
| `home_status_service.render_status_grid_html`等 | 実装(カードの並び・エスケープ処理)は`home_status_service.py`側にあり本ファイルからは呼び出しのみ。 | 根拠: [関数呼び出し] (行番号: 260, 508 / 抜粋: "home_status_service.render_status_grid_html(cards, dashboard_path=dashboard_path)") |
| `/api/cameras/live/{id}/stream.m3u8`・`/api/system/restart`・`/api/system/backup` | クライアント側JS(`static/dashboard/camera.js`・`maintenance.js`)が`fetch`するエンドポイントの実装は本ファイルの外(`routers/camera_router.py`・`routers/system_router.py`)にある。 | 根拠: `MY_HOME_SYSTEM/static/dashboard/camera.js`・`maintenance.js`内の`fetch`/`hls.loadSource`呼び出し |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `static/dashboard/dashboard.css`(旧`_PAGE_BASE_CSS`)

* **役割**: **(#949)** 以前はPython文字列`_PAGE_BASE_CSS`だったが、外部ファイル`MY_HOME_SYSTEM/static/dashboard/dashboard.css`へ切り出した(`/dashboard/static/dashboard.css`で配信)。全ページ共通のCSS(ページ骨格・要約行・ナビ/リンクカード・簡易テーブル・スナップショットギャラリー・鮮度一覧・メンテナンス操作・カメラ選択の各見た目、およびダークモード対応)を保持するモジュール定数。**(UI刷新)** 色は先頭の `:root` に役割別のデザイントークン(ok/warn/bad/accent/muted等のCSS変数)として定義し、ダークモードは `@media (prefers-color-scheme: dark)` で変数だけを差し替える。本文は幅1080pxで中央寄せ。操作できる要素(リンク・ボタン)は青の面+枠、表示専用の要素は白地+細い枠で区別する。HTML構造・クラス名・IDは変更していない。
* 根拠: `MY_HOME_SYSTEM/static/dashboard/dashboard.css`(先頭の`:root`と`@media (prefers-color-scheme: dark)`)。`_page_shell`が`<link rel="stylesheet">`で読み込む


* **引数/リクエスト**: 該当なし
* 根拠: 同上

### `STATIC_ASSET_FILES` / `resolve_static_asset` / `_static_url` / `_script_tag` / `_camera_script`

* **(2026-12-19 #1231)** `heatmap.js`(くらしのヒートマップで、タップしたマスの日時と値を出す)を許可リストに加えた。`render_life_page` が `_script_tag("heatmap.js")` で読む。

* **(2026-11-12 UX改善)** 許可リストに`app.js`(全ページ共通: 表示テーマの切替・折りたたみ内の`#id`を開く・Service Workerの登録)、`sw.js`(オフライン画面用のService Worker。配信は`{DASHBOARD_BASE_PATH}/sw.js`=`SERVICE_WORKER_PATH`)、`hls.light.min.js`と`hls.LICENSE.txt`(hls.js 1.5.20 の同梱。以前は`_camera_script`がCDNのURLを返しており、インターネットが切れるとLAN内でもiOS以外ではライブを再生できなかった)、`README.md`を追加した。`_camera_script`は`_script_tag("hls.light.min.js") + _script_tag("camera.js")`を返す。
* 根拠: [関数定義] (行番号: 915 / 抜粋: "def _camera_script() -> str:")

* **役割**: **(#949)** 共通CSSと各ページのJSを`MY_HOME_SYSTEM/static/dashboard/`の外部ファイルにした仕組み。`STATIC_ASSET_FILES`は配信を許可するファイル名→Content-Typeの許可リスト、`resolve_static_asset(filename)`は許可リストにあり実在するときだけ`(実パス, Content-Type)`を返す(それ以外はNone。パストラバーサル対策を兼ねる)。`_static_url`は`{DASHBOARD_BASE_PATH}/static/<名前>?v=<更新時刻>`を返し、ファイルを変えると端末のキャッシュが切り替わる。`_script_tag`は`<script src>`(`defer`なし)を作り、`_camera_script`はhls.js(CDN)の**後**に`camera.js`を読む。実行順序は従来のインライン版と同じ(システムページは`maintenance.js`→`git_status.js`)。ESLintは`eslint.dashboard.config.cjs`(CIのfrontendジョブで`npm run lint:dashboard`。実機にnpmは不要)。
* **副作用**: ファイルの更新時刻の取得のみ。
* 根拠: `MY_HOME_SYSTEM/services/dashboard_page_service.py`の`STATIC_ASSET_FILES`・`resolve_static_asset`定義、`MY_HOME_SYSTEM/tests/test_dashboard_inline_js_syntax.py`


* **戻り値/レスポンス**: 該当なし
* 根拠: 同上


* **副作用**: なし
* 根拠: 同上


* **エラーハンドリング**: なし
* 根拠: 同上



### `_FOOTER_ITEMS` / `_render_bottom_nav` / `_page_shell`

* **(2026-12-19 #1224)** `_page_shell` に `auto_reload: bool | None = None` を追加。真なら `<body data-auto-reload-sec="MOBILE_PAGE_REFRESH_SEC">` を付け、`static/dashboard/app.js` が「表示から その秒数以上たって画面に戻った(`visibilitychange`・bfcacheからの `pageshow`)とき」に同じURLを取り直せれば再読み込みし、取れなければホームと同じ文言「⚠️ 更新できていません(表示は最後に取得できた内容です)」を見出しの下に出す。入力・選択をしたページは取り直さない。既定(None)は下部ナビのあるページのうち `_NO_AUTO_RELOAD_PAGES`(ホーム=自前の自動更新、カメラ=再生中の映像を止めない)以外。取得時刻は表示しない。
* 根拠: `_NO_AUTO_RELOAD_PAGES = frozenset({"home", "camera"})` (行番号: 122)、[関数定義] (行番号: 130 / 抜粋: "def _page_shell(")
* **(2026-12-19 #1225 新設) `render_error_page(*, dashboard_path, heading, message, back_href=None, back_label=None)`**: エラーの案内画面。「← (戻り先)へ戻る」(既定はホーム)・見出し・文言・「もう一度読み込む」ボタンを `_page_shell`(下部ナビ付き、取り直しなし)で返す。HTTPの番号・例外名は出さない。
* 根拠: [関数定義] (行番号: 185 / 抜粋: "def render_error_page(")

* **(2026-11-24)** `_FOOTER_ITEMS`は`(パス, アイコン, 表示名, 現在地のキー)`の5項目 見守り・くらし・ホーム・システム・カメラ(`watch/live`、キー`camera`)になった。ホームは真ん中で、その`<li>`だけに`class="bn-home"`を付ける(CSSで丸く大きく、ナビの上へ浮かせる)。
* 根拠: `_FOOTER_ITEMS: tuple[tuple[str, str, str, str], ...] = (` (行番号: 85)、[関数定義] (行番号: 100 / 抜粋: "def _render_bottom_nav(dashboard_path: str, current: str | None) -> str:")

* **(2026-11-12 UX改善)** `_FOOTER_ITEMS`は ホーム/見守り/くらし/システム の4項目になった(「アップデート」は常設をやめ、システムページから開く)。`_page_shell`は全ページ共通で、(1) 保存済みの表示テーマを最初の描画より前に`<html data-theme>`へ反映するインラインスクリプト`_THEME_BOOT_SCRIPT`、(2) `app.js`(`defer`。`data-base`に`config.DASHBOARD_BASE_PATH`)、(3) 右上のテーマ切替ボタン(`#themeToggle`。自動→暗い→明るい)を出力する。
* 根拠: [関数定義] (行番号: 130 / 抜粋: "def _page_shell(")

* **役割**: `_page_shell`は`<!DOCTYPE html>`から`</html>`までのページ全体の骨格を組み立てる。タイトル・共通CSS(外部`dashboard.css`への`<link>`と、続けて`home_status_service.STATUS_CARD_CSS`の`<style>`。カスケード順は従来と同じ)・任意の`extra_head`(スクリプト等)・本文HTMLを結合する。**(新機能)** `dashboard_path`を渡すと、本文の後ろに画面下固定のフッターナビ(`_render_bottom_nav`)を付ける(`current`が現在地。ホームは`"home"`、他は`_FOOTER_ITEMS`のキー)。`viewport`に`viewport-fit=cover`を足し、iOSのホームインジケーター分(`env(safe-area-inset-bottom)`)をフッターの下に空ける。フッターは🏠ホーム/👀見守り/💡くらし/🔧システム/📜アップデートの5項目(`_FOOTER_ITEMS`)で、現在地は`aria-current="page"`+面+太字で示す。1項目の高さは48px。本文の下パディングとバックアップ完了トーストの`bottom`は、フッターと重ならないよう引き上げてある。上部の「ホームへ戻る」とページ切替タブ(`_back_to_home_link`)は残している。電気ページ(`/power`)はくらし配下として`current="life"`にする。`dashboard_path`を渡さない呼び出しではフッターは付かない。
* 根拠: `_FOOTER_ITEMS: tuple[tuple[str, str, str], ...] = (` (行番号: 437)、`def _render_bottom_nav(dashboard_path: str, current: str | None) -> str:` (行番号: 100)、`def _page_shell(` (行番号: 130)


* **引数/リクエスト**: `_page_shell(title: str, body_html: str, *, extra_head: str = "", dashboard_path: str | None = None, current: str | None = None)`、`_render_bottom_nav(dashboard_path: str, current: str | None)`
* 根拠: `def _page_shell(` (行番号: 130)


* **戻り値/レスポンス**: `str`(HTML全体/`<nav class="bottom-nav">`の断片)
* 根拠: `def _render_bottom_nav(dashboard_path: str, current: str | None) -> str:` (行番号: 100)


* **副作用**: なし(純粋関数)
* **エラーハンドリング**: なし(リンク先とラベルは`html.escape`する)



### `_back_link`(旧`_back_to_home_link`)

* **(2026-11-12 UX改善で置き換え)** 以前の`_back_to_home_link`は、各サブページ先頭に「← ホームへ戻る」と兄弟ページへの切替タブ(`nav.page-tabs`)を出していた。同じ行き先が下部ナビ(`_render_bottom_nav`)・ホームの「メニュー」カードと重複し、各ページの先頭を占有していたため廃止した。ページ間の移動は下部ナビに一本化している。
* **役割**: 下部ナビに無いページ(電気`/power`・アップデート`/updates`)の上部に置く、親ページへ戻るリンク(`<div class="page-head"><a class="back-link">← {label}へ戻る</a></div>`)を返す。下部ナビにあるページ(見守り・くらし・システム)では呼ばない。
* 根拠: [関数定義] (行番号: 176 / 抜粋: "def _back_link(dashboard_path: str, key: str, label: str) -> str:")


* **引数/リクエスト**: `dashboard_path: str`、`key: str`(親ページのキー。`life`/`sys`)、`label: str`(親ページの表示名)
* **戻り値/レスポンス**: `str`(HTML片。`key`・`label`は`html.escape`する)
* **副作用**: なし
* **エラーハンドリング**: なし


### (削除済み)`_NAV_CARDS`

* **(2026-11-12 UX改善で削除)** ホーム下部の「メニュー」カード(見守り/くらし/システム/アップデート)と、サブページ上部の切替タブの定義だった。どちらも下部ナビと重複するため廃止し、この定数は本ファイルから削除された。「アップデート」への導線はシステムページの「管理者向け」内のリンク(`render_sys_page`)になった。
* 根拠: 現在の`services/dashboard_page_service.py`に`_NAV_CARDS`の定義は存在しない(`_back_link`の直後は`# === ホームページ ===`)。


### `_render_external_link` / `_render_external_links`

* **(2026-12-19 #1229)** 右端を「›」(ダッシュボード内の移動と同じ印)から「開く ↗」(`.external-open`)に替え、`aria-label="(ラベル)・別の画面で開く"` を付けた。

* **(2026-11-24)** ホームでは使わなくなり、システムの「📱 アプリ」詳細画面(`render_sys_detail_page("apps")`)だけが使う。見出しは「アプリを開く」。
* 根拠: [関数定義] (行番号: 236 / 抜粋: "def _render_external_links(")

* **役割**: **(新機能)** ホームの「よく使うリンク」(ファミクエ・あさノート・よるノート)を稼働状況で色分けして組み立てる。**(新機能)** どのリンクも`target="_blank" rel="noopener"`で新しいタブに開く。よるノートは`_render_external_links(..., yoru_note_url)`を渡したときだけ載る(`render_home_page`/`render_home_status_section`にも省略可の`yoru_note_url`を追加)。`healthy`が True なら`external-up`(緑)＋「● 稼働中」、False なら`external-down`(赤)＋「● 停止中」、None(未判定)なら既定の青系(accent)で状態表示なし。色だけに頼らず文字も添える。異常時もリンクとしてタップできる。`_render_external_links`は`home_status_service.collect_link_health`の戻り値(キー`quest`/`asa_note`)を受け取り、見出し「よく使うリンク」とリンクのグリッドを返す。
* 根拠: `def _render_external_link(href: str, label: str, healthy: bool | None) -> str:` (行番号: 214)、`def _render_external_links(quest_path: str, asa_note_url: str, link_health: dict[str, bool] | None) -> str:` (行番号: 236)


### `render_home_page`

* **(2026-12-31)** `_render_status_section` が、カードのグループごとに `<section class="home-group home-group-<グループのキー>">` で囲み、全体を `<div class="home-groups">` に入れる。`dashboard.css` が幅900px以上で見守りと室温を左右に並べ、システム・サービスをその下に置く(スマホの並びは従来どおり)。冒頭のサマリー(`.home-summary`)は文字を大きくし、確認が必要なときは赤い面に項目を1行ずつ並べる。PR #1306 でカードと絵文字をやめて行の表示にしたが、分かりにくかったため元のカードに戻した。
* 根拠: [関数定義] (行番号: 328 / 抜粋: "def _render_status_section(")

* **(2026-11-24 改訂)** 引数を`cards, fetched_at, *, dashboard_path, status_path, refresh_sec, service_cards=None, manifest_path=None, icon_path=None, alerts_html="", pending=False`に絞った(`quest_path`・`asa_note_url`・`link_health`・`yoru_note_url`・`heatmap_html`・`weather_html`・`stills_html`を削除)。並びは「いまの状態 → 👀見守り(`compact`) → 🌡️室温(`mini`) → 🖥️システム・サービス(`tiles`)」(`_HOME_GRID_VARIANTS`)。`_home_cards(cards, service_cards)`が`cards`のうち`watch`・`climate`グループだけを取り、`service_cards`(`home_status_service.build_service_cards`)を後ろに足す(電気代・システムページ用のカードは出さない)。下の並びの記述(天気・カメラの写真・今日の動き・よく使うリンク)は以前のもの。
* 根拠: `_HOME_GRID_VARIANTS = {"watch": "compact", "climate": "mini", "service": "tiles"}` (行番号: 203)、[関数定義] (行番号: 264 / 抜粋: "def _home_cards(cards, service_cards) -> list:")、[関数定義] (行番号: 270 / 抜粋: "def render_home_page(")

* **(2026-11-23)** キーワード専用引数`pending: bool = False`を追加し、`_render_status_section`へそのまま渡す(取得が間に合わなかった材料がある印。`dashboard_router`が`home_status_service.render_within_budget`の結果を渡す)。
* 根拠: [関数定義] (行番号: 270 / 抜粋: "def render_home_page(")

* **(2026-11-12 UX改善)** ホームの並びを「いまの状態(サマリー)→ 今日の天気 → 見守りカード → カメラの写真 → 今日の動き → 室温・くらし・システムのカード → よく使うリンク」に変えた。引数`climate_html`は削除(過去30日ヒートマップは`render_life_page`へ移動)、`alerts_html`・`weather_html`・`stills_html`を追加。ホーム下部の「メニュー」カードは廃止した。下の記述のうちヒートマップ・メニューに関する部分は現在のコードには当てはまらない。
* 根拠: [関数定義] (行番号: 270 / 抜粋: "def render_home_page(")

* **(新機能)** ヒートマップに指標「🏃 動き」(`hm_metric=act`)を追加した。対象は防犯/高砂(実家)/伊丹(自宅)(`hm_src`。既定は防犯で、URLでは省く)。値は1時間の回数で、色は「📊 今日の動き」と同じ4段階の赤(`_heatmap_level`)。動きなしは灰色の0回(記録なしとは区別しない)、まだ来ていない時間だけ枠線。集計の`activity_hourly_grids`は「今日の動き」と同じ`activity_source_frames`(防犯=カメラの動体検知、高砂・伊丹=状態が変わった行を開→閉でまとめたもの)を使い、`{対象: {日付: [0〜23時の回数]}}`を返す。切り替えは2段(指標=温度/湿度/動き、対象=温度・湿度は拠点、動きは防犯/高砂/伊丹)。マスはタップできない閲覧用。

* **(新機能)** 引数`climate_html`(`render_home_climate_heatmap`の出力)を追加し、ステータスカードの「見守り」グループの直下(`group_extras`)に置く。`render_home_climate_heatmap`は過去30日の温度/湿度ヒートマップ(行=日付で新しい日が上、列=0〜23時、値=1時間の平均)。色は温度=5℃刻みの8段階(5/10/15/20/25/30/35℃。CSSクラス`ct-0`〜`ct-7`)、湿度=5段階(30/40/60/70%。`cl-0`〜`cl-4`)で(`_climate_class`)、記録なし・まだ来ていない時間は枠線だけにする。タップはできない閲覧用。拠点(伊丹/高砂)と指標(温度/湿度)は`?hm_loc=&hm_metric=`のリンクで切り替える(JS不要。記録のある拠点だけを出す)。拠点は`devices.json`の`location`を優先し、無ければ機器名の先頭(`伊丹`/`高砂`)で判定する。**(新機能)** 拠点に長岡京(`hm_loc=nagaokakyo`)を追加した。**(新機能)** 伊丹のWIC(`hm_loc=itami_wic`、切り替えの表示は`伊丹(WIC)`)を追加した。`devices.json`で`room`を付けた機器が対象で、伊丹の平均には混ざらない。拠点名・キー・並び順は`home_status_service.CLIMATE_SITES`が唯一の定義元で、`CLIMATE_LOCATIONS`・`parse_climate_location`・`_climate_switch`のキー対応・`_climate_location`(`home_status_service.climate_location`への委譲)はすべてそこから作る(以前は3か所にハードコードされ、1か所だけ足すと`KeyError`で500になる構造だった)。差し込み先も「見守り」から、拠点別の温湿度カードを並べる「🌡️ 室温」グループ(`group_extras={"climate": ...}`)の直下に変わった。同じ拠点の複数機器は記録数で重み付け平均する(`climate_hourly_grid`)。**(UI改善)** 温度の段階を15/20/25/30℃の5段階から5℃刻みの8段階に増やした(冬の寝室のような10℃前後の部屋も「〜15℃」の1色にまとまり、寒さの違いが分からなかったため)。色は20℃を境に、寒い側=青・暑い側=赤で20℃から離れるほど濃いグラデーション(明るい/暗い表示とも同じ見え方。値は`static/dashboard/dashboard.css`の`--ct-0`〜`--ct-7`)。凡例は`_climate_legend`。**(新機能)** 温度・湿度に表示の切り替え(`?hm_view=days|day`、`parse_climate_view`)を追加した。`day`(🏘️ 拠点を並べる)は`_render_climate_day_compare`が、`?hm_date=`の日(`parse_climate_date`: 過去`days`日の範囲外・不正な値は今日)の1日分を、30日の中で記録のある拠点ごとに1行ずつ並べる(行=拠点、`CLIMATE_SITES`の順。その日に記録が無い拠点も行は残してマスを「記録なし」にする。行の見出しは`_climate_site_label`で`伊丹(WIC)`→`伊丹 WIC`)。拠点の切り替えの代わりに前後の日への移動リンクを出し、指標・表示の切り替えリンクは表示と日付を引き継ぐ(`hm_view`は30日の推移のとき、`hm_date`は今日のとき省く)。動き(`act`)では表示の切り替えを出さず、常に30日の推移。マス1つの組み立ては両方の表示で`_climate_cell`を共有する。時刻の目盛り(0/6/12/18/24時)は「今日の動き」のヒートマップも含めた3か所でモジュール定数`_HOUR_AXIS_TICKS`を共有する(以前は同じ組み立てが3か所に書かれていた)。

* **役割**: ホームページ全体(ステータスカード＋ファミクエ・あさノートの外部リンクカード＋見守り/くらし/システムへのナビカード)のHTMLを組み立てる。**(新機能)** 引数`link_health`を追加し、外部リンクを稼働状況で色分けする(`_render_external_links`)。外部リンクは自動更新の対象である`<div id="status">`の内側に置くよう変更した(色もカードと同じ周期で更新されるため)。`manifest_path`/`icon_path`が両方渡されたときのみホーム画面追加用の`<head>`断片を先頭に足す。**(不具合修正)** 外部リンクカード(ファミクエ・あさノート)は、以前はナビカードのさらに下・ページ最下部に、警告表示(`.alerts-warn`)と紛らわしいアンバー系の配色で置かれており、「位置が分かりにくい」「色で気づきにくい」の両方の原因になっていた。ステータスカードのすぐ下・「よく使うリンク」見出しの下、ナビカード(「メニュー」見出し)より前の位置に上げ、配色も警告色と被らない青系(`.external-card`。UI刷新前はティール系)に変更した。 **(新機能)** 引数`heatmap_html`(`str`、既定は空)を追加。`render_home_activity_heatmaps`の出力を外部リンクの下(自動更新の範囲の内側)に入れる。
* 根拠: [関数定義] (行番号: 270〜298 / 抜粋: "def render_home_page(\n    cards,\n    fetched_at: datetime,\n    *,\n    dashboard_path: str,\n    status_path: str,\n    quest_path: str,\n    asa_note_url: str,\n    refresh_sec: int,\n    manifest_path: str | None = None,\n    icon_path: str | None = None,\n) -> str:")、[配置と配色の変更] (行番号: 205〜227)


* **引数/リクエスト**: `cards`, `fetched_at: datetime`、キーワード専用で `dashboard_path: str`, `status_path: str`, `quest_path: str`, `asa_note_url: str`, `refresh_sec: int`, `manifest_path: str | None = None`, `icon_path: str | None = None`, `link_health: dict[str, bool] | None = None`
* 根拠: [関数定義] (行番号: 193〜203)


* **戻り値/レスポンス**: `str`(ホームページ全体のHTML)
* 根拠: [戻り値] (行番号: 233 / 抜粋: 'return _page_shell("おうちの様子", body, extra_head=extra_head)')


* **副作用**: なし(渡された`cards`等から純粋にHTML文字列を組み立てるのみ)
* 根拠: [関数本体] (行番号: 212〜227)


* **エラーハンドリング**: なし(不正な`cards`等はそのまま呼び出し先の例外として伝播する)
* 根拠: [関数本体] (行番号: 193〜233。try/exceptが存在しないことを確認)



### `_home_screen_install_head`

* **役割**: ホーム画面に追加したときアドレスバー無し(standalone)で開くための`<head>`断片(`<link rel="manifest">`に`crossorigin="use-credentials"`付き、`apple-touch-icon`、各種metaタグ)を組み立てる。
* 根拠: [関数定義] (参照: _home_screen_install_head / 抜粋: "def _home_screen_install_head() -> str:")


* **引数/リクエスト**: なし(パスは`config.DASHBOARD_BASE_PATH`から作る)。`_page_shell`が全ページに入れる
* 根拠: [関数定義] (参照: _home_screen_install_head / 抜粋: "def _home_screen_install_head() -> str:")


* **戻り値/レスポンス**: `str`(`<link>`/`<meta>`タグの連結)
* 根拠: [戻り値] (行番号: 231〜237)


* **副作用**: なし
* 根拠: [関数本体] (行番号: 225〜237)


* **エラーハンドリング**: なし
* 根拠: [関数本体] (行番号: 225〜237)



### `STATUS_SECTION_ID`

* **役割**: 自動更新で差し替える`<div>`の`id`(`home_status_service.STATUS_SECTION_ID`をそのまま再エクスポート)。
* 根拠: [定数宣言] (行番号: 320 / 抜粋: "STATUS_SECTION_ID = home_status_service.STATUS_SECTION_ID")


* **引数/リクエスト**: 該当なし
* 根拠: 同上


* **戻り値/レスポンス**: 該当なし
* 根拠: 同上


* **副作用**: なし
* 根拠: 同上


* **エラーハンドリング**: なし
* 根拠: 同上



### `_render_status_section` / `render_home_status_section`

* **(2026-11-24 改訂)** 取得時刻と「N秒ごとに自動更新」の表示をやめ、取得時刻は`<div id="status" class="home-status" data-fetched-at="YYYY-MM-DDTHH:MM:SS">`の属性にだけ残す(自動更新そのものは`_status_refresh_script`のまま)。中身は`alerts_html`とカードのグリッドだけ。`render_home_status_section`はルーターが本体と同じ辞書を渡すため、本体だけが使う値(`refresh_sec`等)を`**_unused`で受け流す。
* 根拠: [関数定義] (行番号: 328 / 抜粋: "def _render_status_section("), [関数定義] (行番号: 356 / 抜粋: "def render_home_status_section(")

* **(2026-11-23)** 両方にキーワード専用引数`pending: bool = False`を追加した。True のとき`<div id="status">`に`data-pending="1"`(`_PENDING_ATTR`)を付け、`_status_refresh_script`が周期を待たずに取り直す目印にする。
* 根拠: `_PENDING_ATTR = ' data-pending="1"'` (行番号: 261)、`        f'<div id="{STATUS_SECTION_ID}"{_PENDING_ATTR if pending else ""}>'` (行番号: 282)

* **(2026-11-12 UX改善)** 出力順は`meta → alerts_html → weather_html → カードのグリッド → extra_html(外部リンク)`。`watch_extra_html`(カメラの写真+今日の動き)は`render_status_grid_html`の`group_extras={"watch": ...}`として「👀 見守り」グループの直下に入る(以前の`climate_html`=室温グループ直下のヒートマップは廃止)。`render_home_status_section`も同じ引数(`alerts_html`/`weather_html`/`stills_html`/`heatmap_html`)を受け、ページ本体と同じ並びのフラグメントを返す。
* 根拠: [関数定義] (行番号: 328 / 抜粋: "def _render_status_section(")

* **役割**: **(新機能)** 外部リンクのブロックも同じ`<div id="status">`の内側に含める(`_render_status_section`の引数`extra_html`。`render_home_status_section`は`quest_path`/`asa_note_url`/`link_health`を渡されたときだけ外部リンクを含める。自動更新で範囲ごと差し替わっても外部リンクが消えないようにするため)。取得時刻・カードのグリッド(`home_status_service.render_status_grid_html`)を`<div id="status">`でまとめた1ブロックを組み立てる。`render_home_status_section`は`_render_status_section`をそのまま呼ぶ公開ラッパーで、ホームページの自動更新フラグメント(`GET {DASHBOARD_BASE_PATH}/status`)として使われる。**(不具合修正で削除)** 以前はここで`home_status_service.render_alerts_html`による「気になること」要約行も組み立てていたが、カード自体の色で判断できるため不要という要望により削除された(ホームページ・自動更新フラグメントの両方から同時に消える)。 **(新機能)** `render_home_status_section`に引数`heatmap_html`(`str`、既定は空)を追加。`render_home_activity_heatmaps`の出力(「📊 今日の動き」)を外部リンクの下に入れる。
* 根拠: [関数定義] (行番号: 328〜353, 356〜374 / 抜粋: "def _render_status_section(cards, fetched_at: datetime, *, dashboard_path: str, refresh_sec: int) -> str:", "def render_home_status_section(cards, fetched_at: datetime, *, dashboard_path: str, refresh_sec: int) -> str:\n    \"\"\"ホームページの自動更新用フラグメント(カードのブロックだけ)。\"\"\"\n    return _render_status_section(cards, fetched_at, dashboard_path=dashboard_path, refresh_sec=refresh_sec)")


* **引数/リクエスト**: `cards`, `fetched_at: datetime`、キーワード専用で `dashboard_path: str`, `refresh_sec: int`(`_render_status_section`は`extra_html: str = ""`、`render_home_status_section`は`quest_path`/`asa_note_url`/`link_health`をいずれも省略可)
* 根拠: [関数定義] (行番号: 255, 265)


* **戻り値/レスポンス**: `str`(`<div id="status">...</div>`)
* 根拠: [戻り値] (行番号: 256〜261)


* **副作用**: なし
* 根拠: [関数本体] (行番号: 255〜262)


* **エラーハンドリング**: なし
* 根拠: [関数本体] (行番号: 255〜262)



### `_status_refresh_script`

* **(2026-11-23)** `#status`に`data-pending`が付いていれば、周期(`refresh_sec`)を待たずに`_PENDING_RETRY_DELAYS_MS`(1.5秒・4秒・10秒)の間隔で取り直す(`schedulePendingRetry`。読み込み直後と差し替えのたびに確認し、尽きたら通常の周期だけに戻る。`data-pending`の無い応答が来たら回数を戻す)。ホームを開いた直後に外部リンクの稼働チェックやNASの一覧が間に合わなかった場合でも、数秒で正しい表示に揃えるため。
* 根拠: `_PENDING_RETRY_DELAYS_MS = (1500, 4000, 10000)` (行番号: 263)、`        "function schedulePendingRetry() {"` (行番号: 339)

* **(2026-11-12 UX改善)** 取得先URLに`window.location.search`を付けなくなった(ホームにヒートマップの選択クエリが無くなったため)。

* **(新機能)** 取得URLに`window.location.search`を付け、`?hm_loc=&hm_metric=`の選択を自動更新でも引き継ぐ。

* **役割**: ホームページのカードブロックだけを差し替える自動更新JSを組み立てる。`status_path`を`intervalMs`(=`refresh_sec*1000`)間隔で`fetch`し、成功時は`outerHTML`を差し替え、失敗時は`#status`に`stale`クラスを付ける。タブが非表示のときは更新を止め、可視化されたら即座に更新する。
* 根拠: [関数定義] (行番号: 377〜428 / 抜粋: "def _status_refresh_script(status_path: str, refresh_sec: int) -> str:")


* **引数/リクエスト**: `status_path: str`, `refresh_sec: int`
* 根拠: [関数定義] (行番号: 260)


* **戻り値/レスポンス**: `str`(`<script>...</script>`)
* 根拠: [戻り値] (行番号: 262〜294)


* **副作用**: なし(文字列を組み立てるのみ。実際のfetch等はブラウザ側で実行される)
* 根拠: [関数本体] (行番号: 260〜294)


* **エラーハンドリング**: なし(生成されるJS自体はfetch失敗を`.catch`で捕捉するが、Python側の関数にエラーハンドリングは無い)
* 根拠: [JS文字列内] (行番号: 282〜285 / 抜粋: '.catch(function () {')



### `_snapshot_names_newest_first` / `_list_snapshot_files` / `latest_snapshot_by_camera` / `_enabled_cameras` / `render_camera_stills`

* **(2026-11-24)** `render_camera_stills`は見守りの一覧で使う(ホームからは外した)。写真のリンク先は`{dashboard_path}watch/live?camera=<id>`(カメラのページ)。
* 根拠: [関数定義] (行番号: 553 / 抜粋: "def render_camera_stills(*, dashboard_path: str, snapshot_url_prefix: str) -> str:")

* **役割(`_snapshot_names_newest_first`)**: `config.ASSETS_DIR/snapshots`配下のJPEGファイル名を、**ファイル名末尾の撮影日時**(`_snapshot_timestamp`)の新しい順に返す。**(2026-11-12 不具合修正)** 以前はファイル名の降順で並べていたが、ファイル名は`{カメラ名}_{種別}_{日時}.jpg`でカメラ名から始まるため、実際にはカメラ名順になり「最近の写真」が名前順で最後のカメラの写真だけになっていた。日時を読めない名前は末尾に回す。`config.ASSETS_DIR`はNAS上のパスで遅延解決のためNAS障害に触れうるが、`OSError`を握りつぶして空リストを返す。
* 根拠: [関数定義] (行番号: 506 / 抜粋: "def _snapshot_names_newest_first() -> list[str]:")、[例外処理] (参照: _snapshot_names_newest_first / 抜粋: "except OSError:")


* **役割(`_list_snapshot_files`)**: 上記の先頭`_SNAPSHOT_GLOB_LIMIT`(20)件。「最近の写真」(`_render_snapshot_gallery`)が使う。
* 根拠: [関数定義] (行番号: 525 / 抜粋: "def _list_snapshot_files() -> list[str]:")


* **役割(`latest_snapshot_by_camera`)**: カメラごとの一番新しいスナップショットのファイル名を`{カメラid: ファイル名}`で返す(写真の無いカメラは含めない)。カメラの判定はファイル名が`{カメラ名}_`で始まること。一覧の取得は`home_status_service.cached_with_timeout("snapshot_names", ...)`を通す(NASが固まっても時間切れで空になり、ページは開ける。120秒キャッシュ)。スナップショットは動きを検知したときに撮られるので「今の映像」ではなく「最後に動きを検知したときの写真」である。
* 根拠: [関数定義] (行番号: 530 / 抜粋: "def latest_snapshot_by_camera(cameras: list[dict[str, Any]]) -> dict[str, str]:")


* **役割(`_enabled_cameras`)**: `config.CAMERAS`のうち`enabled`が真(既定は真)のものの`id`と`name`。見守りページとホームの写真タイルが共有する。
* 根拠: [関数定義] (行番号: 549 / 抜粋: "def _enabled_cameras() -> list[dict[str, Any]]:")


* **役割(`render_camera_stills`)**: **(2026-11-12 新機能)** ホームの「カメラの写真」。有効なカメラごとに、最後の検知時の写真(無ければ「写真なし」の枠)・カメラ名・撮影日時を並べ、タップすると見守りページのそのカメラ(`/watch?camera=<id>#camera-section`)を開くリンクにする。ホームではライブ映像を流さない(開くだけでカメラへの接続が始まるのを避ける)。有効なカメラが無ければ空文字。
* 根拠: [関数定義] (行番号: 553 / 抜粋: "def render_camera_stills(*, dashboard_path: str, snapshot_url_prefix: str) -> str:")


* **引数/リクエスト**: `render_camera_stills`は`dashboard_path: str`、`snapshot_url_prefix: str`(いずれもキーワード専用)
* **戻り値/レスポンス**: `list[str]` / `dict[str, str]` / `str`(HTML)
* **副作用**: NAS上のディレクトリの列挙(読み取りのみ)
* **エラーハンドリング**: `OSError`は空リスト。時間切れ・取得失敗は`cached_with_timeout`が`None`を返し、空として扱う。


### `resolve_snapshot_path`

* **役割**: 見守りページから要求された1件のスナップショットファイル名を、`config.ASSETS_DIR/snapshots`配下の実パスへ安全に解決する。パストラバーサル対策として、`os.path.realpath`で正規化した候補パスが`snapshots`ディレクトリの配下に収まっているか(`os.path.commonpath`)を検証する。
* 根拠: [関数定義] (行番号: 593〜607 / 抜粋: "def resolve_snapshot_path(filename: str) -> str | None:")、[パストラバーサル対策] (行番号: 327〜329 / 抜粋: 'candidate = os.path.realpath(os.path.join(base_dir, filename))\n    if os.path.commonpath([base_dir, candidate]) != base_dir:\n        return None')


* **引数/リクエスト**: `filename: str`
* 根拠: [関数定義] (行番号: 318)


* **戻り値/レスポンス**: `str | None`(解決できた絶対パス、またはNone)
* 根拠: [戻り値] (行番号: 326, 329, 331, 332)


* **副作用**: なし(ファイル存在確認`os.path.isfile`のみ。読み書きはしない)
* 根拠: [関数本体] (行番号: 330)


* **エラーハンドリング**: `config.ASSETS_DIR`解決時の`Exception`を捕捉してNoneを返す。パストラバーサル(範囲外)またはファイル非存在の場合もNoneを返す。
* 根拠: [例外処理] (行番号: 323〜326)、[条件分岐] (行番号: 328〜331)



### `_SNAPSHOT_TIMESTAMP_RE` / `_snapshot_timestamp`

* **役割**: **(不具合修正で新設)** スナップショットのファイル名(`monitors/camera_monitor.py`の`save_image_from_stream`が付与する`{カメラ名}_{種別}_{YYYYMMDD_HHMMSS}.jpg`形式)から撮影日時を取り出す。カメラ名が`_`を含みうるため、位置ではなく末尾のパターン(`_SNAPSHOT_TIMESTAMP_RE`)でマッチさせる。形式が違うファイル名(古い形式等)は`None`を返す。以前は「最近の写真」に撮影日時がまったく表示されていなかった不具合の修正。
* 根拠: `_SNAPSHOT_TIMESTAMP_RE = re.compile(r"_(\d{8}_\d{6})\.jpg$")` (行番号: 358)、`def _snapshot_timestamp(filename: str) -> datetime | None:` (行番号: 616〜624)


* **引数/リクエスト**: `filename: str`
* 根拠: [関数定義] (行番号: 361)


* **戻り値/レスポンス**: `datetime | None`(naive。ファイル名は`camera_monitor.py`側で常にJSTのローカル時刻として書かれる前提)
* 根拠: [戻り値] (行番号: 365, 367, 369 / 抜粋: "return None", 'return datetime.strptime(m.group(1), "%Y%m%d_%H%M%S")  # noqa: DTZ007')


* **副作用**: なし
* 根拠: [関数本体] (行番号: 361〜369)


* **エラーハンドリング**: 正規表現が一致しない、または`strptime`が`ValueError`を送出する場合は`None`を返す。
* 根拠: `if not m:\n        return None` (行番号: 364〜365)、`except ValueError:\n        return None` (行番号: 368〜369)



### `_render_snapshot_gallery`

* **役割**: `_list_snapshot_files`の結果を最大`_SNAPSHOT_GALLERY_LIMIT`(8)件に絞り、各画像を`<a class="snapshot-item" target="_blank">`で包んだグリッド(`snapshot-grid`)を組み立てる。ファイルが1件も無い場合は「写真なし」の注記を返す。**(不具合修正)** 以前は`<img>`を並べるだけで、タップしても元画像を拡大表示できなかった。各画像を元ファイルへのリンクにし、新しいタブで開けるようにした。あわせて`_snapshot_timestamp`でファイル名から撮影日時を解析し、`.snapshot-caption`として画像の下に表示するようにした(以前は撮影日時がどこにも出ていなかった)。日時を解析できないファイル名(古い形式)ではキャプションを出さず、画像自体は表示する。
* 根拠: [関数定義] (行番号: 627〜651 / 抜粋: "def _render_snapshot_gallery(snapshot_url_prefix: str) -> str:")、[リンク化] (行番号: 391〜395 / 抜粋: '<a class="snapshot-item" href="{url}" target="_blank" rel="noopener">')、[キャプション] (参照: _render_snapshot_gallery / 抜粋: "moment = _snapshot_timestamp(name)")


* **引数/リクエスト**: `snapshot_url_prefix: str`(画像を配信するURLプレフィックス)
* 根拠: [関数定義] (行番号: 372)


* **戻り値/レスポンス**: `str`(`<div class="snapshot-grid">`または「写真なし」の`<p>`)
* 根拠: [戻り値] (行番号: 381, 396)


* **副作用**: `_list_snapshot_files`経由でファイルシステムアクセス
* 根拠: [関数呼び出し] (行番号: 379)


* **エラーハンドリング**: なし(`_list_snapshot_files`/`_snapshot_timestamp`側で握りつぶし済み)
* 根拠: [関数本体] (行番号: 379〜396)



### `_render_simple_table`

* **(2026-11-12 UX改善)** `contact_state`・`movement_state`列の値は`state_label`で表示用の言葉にする(`open`→「開いた」、`close`→「閉じた」、`timeoutnotclose`→「開けっぱなし」、`detected`/`ON`→「動きを検知」、`not_detected`/`OFF`→「検知なし」。大文字小文字は区別しない。対応表`_STATE_LABELS`に無い値(「開 → 閉（N秒）」等)はそのまま)。以前は英語の値がそのまま表に出ていた。
* 根拠: [関数定義] (行番号: 669 / 抜粋: "def state_label(value: Any) -> str:")

* **役割**: DataFrameをスマホ向けの簡易`<table>`に変換する。`columns`(元の列名→表示名)で指定した列だけを`limit`(既定50)行ぶん描画し、`timestamp`列は`home_status_service.format_relative_time`/`format_short_timestamp`で「MM/DD HH:MM (N分前)」形式に整形する。DataFrameが空、または指定列が1つも存在しない場合は「表示できるデータがありません」を返す。
* 根拠: [関数定義] (行番号: 677〜700 / 抜粋: "def _render_simple_table(df: pd.DataFrame, columns: dict[str, str], *, limit: int = 50) -> str:")


* **引数/リクエスト**: `df: pd.DataFrame`, `columns: dict[str, str]`、キーワード専用で `limit: int = 50`
* 根拠: [関数定義] (行番号: 346)


* **戻り値/レスポンス**: `str`(`<table class="simple-table">`、またはプレースホルダの`<p>`)
* 根拠: [戻り値] (行番号: 350, 367)


* **副作用**: なし(渡された`df`を読むのみ)
* 根拠: [関数本体] (行番号: 348〜367)


* **エラーハンドリング**: なし(欠損値は`pd.isna`で空文字に変換するのみで、例外処理は無い)
* 根拠: [関数本体] (行番号: 364 / 抜粋: 'text = "" if pd.isna(value) else str(value)')



### `sensor_state_change_log`

* **役割**: **(UI改善で新設)** 見守りページの高砂/伊丹センサーログを「開閉/動体センサーの状態が変わった行」だけに絞る(新しい順)。`contact_state`/`movement_state`のどちらも無い行(温湿度計・電力プラグの5分おきの定期記録)を除き、同じ機器(`device_id`、無ければ`friendly_name`)で直前と状態が同じ行も除く。取得範囲内で最も古い行は常に残る。`render_watch_page`が`location`で絞った後に適用する。 **(UI改善)** 人感センサー(SwitchBotのWoPresence。Webhookは検知結果を`contact_state`に保存する)は検知が終わるたびに`not_detected`も記録し、`detected`と`not_detected`が短い間隔で入れ替わると状態が毎回変わるため上の重複除去で減らず、ログが毎分並んでいた。`contact_state`が`not_detected`(前後の空白・大文字小文字は無視)の行は、**重複除去のあとで**`_drop_presence_cleared`が除く(先に除くと`detected`→`not_detected`→`detected`の2回目の検知が「同じ状態の連続」として消えるため)。結果、人感センサーは「検知が始まった行」だけが残る。開閉センサー・カメラ(`movement_state`)には影響しない。

### `_OPEN_CLOSE_MERGE_SECONDS` / `merge_open_close_events`

* **役割**: **(UI改善で新設)** 開閉センサーの「open」の直後(同じ機器で60秒以内、60秒ちょうどを含む)に「close」が来た組を、開いた時刻の1行にまとめる(新しい順で返す)。まとめた行の`contact_state`は「開 → 閉（N秒）」にする。ドアを開けて閉める1回の出入りが2行に分かれてログが長くなっていた問題の改善。まとめるのは「open → close」の向きだけで、「close → open」・`timeoutnotclose`(開けっぱなし)・人感センサー(`detected`)・`movement_state`が入っている行は対象外(そのまま別行)。機器の識別は`sensor_state_change_log`と同じ(`device_id`、無ければ`friendly_name`で、無ければ何もしない)で、「直後」は同じ機器の次の行(他の機器の行が間に挟まっていても関係しない)。`sensor_state_change_log`の出力を想定する。`timestamp`が日時型でない・必要な列が無い・まとめる組が無い場合は入力をそのまま返し、入力のDataFrameは変更しない。`render_watch_page`が高砂・伊丹のログにそれぞれ`sensor_state_change_log`の後で適用する(防犯ログ・ホームのカード判定には影響しない)。
* 根拠: `_OPEN_CLOSE_MERGE_SECONDS = 60` (行番号: 592)、`def merge_open_close_events(df: pd.DataFrame) -> pd.DataFrame:` (行番号: 783)、`render_watch_page`内の適用 (行番号: 799〜800)


### `_LOG_TABLE_VISIBLE_ROWS` / `_render_collapsible_log_table`

* **役割**: **（UI改善で新設）** `_render_simple_table`を、先頭`visible`件(既定`_LOG_TABLE_VISIBLE_ROWS`=5)だけ常時表示し、残りを`<details><summary>`で折りたたむ形に拡張する。防犯ログ・センサーログが縦に長く連なりスクロールが大変だった問題の改善。全件は引き続き`limit`(既定50)件まで読み込み、隠すだけでデータ自体は減らさない。
* 根拠: `_LOG_TABLE_VISIBLE_ROWS = 5` (行番号: 467)、`def _render_collapsible_log_table(` (行番号: 707〜724 / 抜粋: "def _render_collapsible_log_table(")


* **引数/リクエスト**: `df: pd.DataFrame`, `columns: dict[str, str]`、キーワード専用で `visible: int = _LOG_TABLE_VISIBLE_ROWS`, `limit: int = 50`
* 根拠: [関数定義] (行番号: 461〜463)


* **戻り値/レスポンス**: `str`(常時表示分のHTML、行数が`visible`を超える場合はそれに続く`<details><summary>さらにN件を表示</summary>...</details>`)
* 根拠: [戻り値] (行番号: 476, 478 / 抜粋: 'return f"{head_html}<details><summary>さらに{len(rest_df)}件を表示</summary>{rest_html}</details>"')


* **副作用**: なし(`_render_simple_table`を2回まで呼び出すのみ)
* 根拠: [関数本体] (行番号: 464〜478)


* **エラーハンドリング**: なし(空DataFrame・列欠落は`_render_simple_table`側のプレースホルダにフォールバックする)
* 根拠: `if df.empty or not any(col in df.columns for col in columns):\n        return _render_simple_table(df, columns, limit=limit)` (行番号: 467〜468)



### `_render_camera_selector`

* **(2026-12-19 #1239)** 各タイルに `data-recording`(録画の状態 `ok`/`stalled`/`missing`、分からなければ空)を付け、接続できないときの表示にそのカメラの最新の写真(`posters` があればそのファイル、無ければ `#recent-photos`)へのリンク「最近の写真を見る」(`.camera-photo-link`)を置く。`camera.js` の `failureMessage` が録画の状態から「カメラが止まっている可能性があります(録画も停止中)」/「通信が混み合っている可能性があります。少し待ってからお試しください」を添える。`render_watch_live_page` の「🖼️ 最近の写真」の見出しに `id="recent-photos"` を付けた。
* 根拠: [関数定義] (行番号: 848 / 抜粋: "def _render_camera_selector(")

* **(2026-11-13 追加)** カメラが2台以上あるときは、タイル一覧(`.camera-grid`)の前に`<button class="camera-all" id="cameraAllBtn" aria-pressed="false">▶ 全部まとめて見る</button>`を出力する。1台以下のときは出さない。
* 根拠: [条件式] (参照: _render_camera_selector / 抜粋: "if len(cameras) >= 2 else \"\"")

* **(2026-11-12 UX改善で作り替え)** ライブ映像はページを開いた時点では始めず、**タップしたカメラだけ**再生する。各タイルは`<div class="camera-tile" data-state="idle" data-camera-id>`で、`<video>`(`autoplay`・`controls`なし、`preload="none"`、`posters`があれば`poster`)の上に「▶ ライブを見る」(`.camera-play`)・「接続しています…」(`.camera-loading`)・「接続できません/もう一度試す」(`.camera-error`)を重ねる。表示の切り替えは`data-state`に対するCSS。`recording`(カメラごとの録画の状態)を渡すと名前の横に「● 録画中」「✕ 録画停止」「✕ 録画なし」を出す。下の記述のうち「全台を同時に開始する」は現在のコードには当てはまらない。
* 根拠: [関数定義] (行番号: 848 / 抜粋: "def _render_camera_selector(")

* **役割**: **(仕様変更)** カメラ一覧から、有効なカメラ全台のライブ映像タイル(名前ラベル＋`<video class="camera-video" data-camera-id>`)を`camera-grid`で並べて組み立てる。切替ボタン方式は廃止し、初期表示から全台を同時に表示する(ライブ配信のffmpegはカメラ単位で独立しているため互いに止め合わない)。カメラが1台も無い場合は「カメラが登録されていません」を返す。
* 根拠: [関数定義] (行番号: 848〜912 / 抜粋: "def _render_camera_selector(cameras: list[dict[str, Any]]) -> str:")


* **引数/リクエスト**: `cameras: list[dict[str, Any]]`(各要素は`id`/`name`キーを持つ)
* 根拠: [関数定義] (行番号: 370)


* **戻り値/レスポンス**: `str`(`camera-grid`内の`camera-tile`群、またはプレースホルダの`<p>`)
* 根拠: [戻り値] (行番号: 372, 378〜381)


* **副作用**: なし
* 根拠: [関数本体] (行番号: 370〜381)


* **エラーハンドリング**: なし(`cameras`の各要素が`id`/`name`キーを持たない場合は`KeyError`がそのまま伝播する)
* 根拠: [関数本体] (行番号: 374〜375 / 抜粋: 'cam["id"]', 'cam["name"]')



### `static/dashboard/camera.js`(旧`_CAMERA_SCRIPT`)

* **(2026-11-13 追加)** 「全部まとめて見る」(`#cameraAllBtn`)を押すと`startAll`が`allMode`を真にして全タイルの再生を始め、ボタンの表示を「■ すべて止める」(`aria-pressed="true"`)に変える。もう一度押す・画面を離れる(`visibilitychange`)と`stopAll`が全タイルを止めて`allMode`を偽に戻す。`start`がほかのカメラを止めるのは`allMode`が偽のとき(1台ずつ見ているとき)だけ。全台が接続に失敗する等で再生中・接続中のカメラが1台も無くなったときも、`leaveAllModeIfNothingRuns`が`allMode`を偽に戻してボタンの表示を戻す。

* **(2026-11-12 UX改善で作り替え)** 同時に再生するのは1台(別のカメラを始めると前のカメラは`hls.destroy()`で止める)。再生開始から`START_TIMEOUT_MS`(20秒)以内に`playing`にならない・hls.jsが致命的エラー(`data.fatal`)を出す・ネイティブHLSで`error`が出る、のいずれかで`data-state="error"`にする。`visibilitychange`で画面を離れたら止める(サーバー側は視聴が途絶えるとffmpegを止める=`camera_service.stop_idle_live_streams`)。`?camera=<id>`で開いたときは、そのタイルを先頭へ移して自動で再生を始める。

* **役割**: **(#949)** 外部ファイルへ切り出した(`_camera_script()`がhls.js CDNの`<script>`の後に読み込む)。hls.jsを使い、`DOMContentLoaded`時に全`.camera-video`のライブHLS映像(`/api/cameras/live/{id}/stream.m3u8`)を同時に再生開始するJS(**仕様変更**: 以前の`dashboardSelectCamera`による1台切替と`localStorage`保存は廃止)。ブラウザがhls.jsに非対応でもネイティブHLS再生(`canPlayType`)に対応していればそちらへフォールバックする。URLクエリ`?camera=<id>`(ホームの「🚗 駐車場」カードが付ける)で指定されたカメラのタイルは、全台表示の中で先頭へ移し強調する。
* 根拠: `MY_HOME_SYSTEM/static/dashboard/camera.js`(`DOMContentLoaded`・`URLSearchParams(...).get("camera")`)、`_camera_script`(`services/dashboard_page_service.py`)


* **引数/リクエスト**: 該当なし(モジュール定数)
* 根拠: 同上


* **戻り値/レスポンス**: 該当なし
* 根拠: 同上


* **副作用**: ブラウザ側で`localStorage`の読み書き、`URLSearchParams`によるクエリ読み取り、`fetch`によるHLSセグメント取得、`<video>`要素の再生(Python側の実行時副作用は無い)
* 根拠: [JS文字列内] (行番号: 404, 421, 436)


* **エラーハンドリング**: `localStorage`アクセスおよび`URLSearchParams`の生成は`try/catch`で握りつぶす(プライベートブラウジング等でのアクセス拒否対策)。
* 根拠: [JS文字列内] (行番号: 421, 436, 438 / 抜粋: 'try { requested = new URLSearchParams(window.location.search).get("camera"); } catch (e) {}')



### `parse_log_date` / `_render_log_date_filter`

* **(2026-12-19 #1238)** 未選択のときの説明は、機器の選択肢(`device_options`)があるときだけ「日付や機器を選ぶと、ログを絞り込みます」にし、無いとき(防犯ログ)は「日付を選ぶと、その日のログを全件表示します」にした(選べない「機器」を説明に出さない)。

* **(2026-11-24)** `_render_log_date_filter`にキーワード引数`page`(既定`"watch"`)を追加し、送信先・クリアのリンクを`{dashboard_path}/{page}`にした(詳細画面は`watch/takasago`等)。機器で絞った旨の文言は「「<機器名>」だけ表示」。
* 根拠: [関数定義] (行番号: 956 / 抜粋: "def _render_log_date_filter(")

* **役割**: **(新機能)** `_render_log_date_filter`は引数`device_options`/`selected_device`を追加し、日付に加えて機器の`<select name="device">`(先頭は「すべての機器」)を同じGETフォームに置く。日付と機器は組み合わせられ、どちらか一方だけでも絞り込める(日付入力の`required`は外した)。クリアリンクと注記は日付・機器のどちらかが選ばれているときに出る。機器の選択肢は`_sensor_device_options`(`device_id`、無ければ`friendly_name`をキーに、表示名の昇順)で作り、絞り込みは`_filter_by_device`が同じキーで行う。 **(新機能)** 見守りページのログの日付フィルタ。`parse_log_date`は`?date=YYYY-MM-DD`を`date`にする(未指定・形式不正は`None`=絞り込みなし)。`_render_log_date_filter`は3つのログ共通の日付入力(`<input type="date" name="date">`)と「絞り込み」ボタンのGETフォームを返す(JS不要)。遷移先に`#log-filter`を付けて送信後にログの位置へ戻る。日付指定時は「クリア」リンクと「YYYY/MM/DD のログを全件表示しています」の注記を出す。タップターゲットは44px。
* 根拠: `def parse_log_date(value: str | None) -> date | None:` (行番号: 922)、`def _render_log_date_filter(` (行番号: 956)


### 活動ヒートマップ(`hourly_activity_counts` / `_render_heatmap_rows` / `_render_activity_heatmap` / `activity_source_frames` / `render_home_activity_heatmaps` / `_render_hour_detail`)

* **(2026-11-24)** マスのリンク先(`_hour_detail_href`)を`{dashboard_path}/watch/<src>?date=&hour=[&hdev=]#hour-log`(詳細画面)にした(`src`クエリは無くなった)。`_render_hour_detail`の「閉じる」は`/watch/<src>?date=...#<src>-log`。`render_home_activity_heatmaps`(3行の「📊 今日の動き」)は見守りの一覧で使う。
* 根拠: [関数定義] (行番号: 1549 / 抜粋: "def _hour_detail_href(dashboard_path: str, day: date, hour: int, src: str, device: str | None = None) -> str:")、[関数定義] (行番号: 1668 / 抜粋: "def _render_hour_detail(")

* **役割**: **(新機能)** 「1日の動き」を機器×0〜23時(1時間マス)の色で一目で見せる。色の段階は`_heatmap_level`(0回=グレー、1〜2回=薄い赤、3〜9回=中間の赤、10回以上=濃い赤。閾値は`_HEATMAP_LEVEL_THRESHOLDS`)。純HTML/CSS(JS・外部ライブラリなし)。各マスは`title`/`aria-label`に「N時台: M回」を持ち(色だけに頼らない)、今日は現在の時間帯より先のマスを枠線だけの「まだ先です」にして「動きなし」と区別する。1マスの高さは44px(タップ対象の最小サイズ。幅は390pxで約13px)。色は`--hm-0`〜`--hm-3`(ダークモード対応)。
* `hourly_activity_counts(df, day)`: `day`(JST)の機器別(キーは表示名。無ければ「不明」)・時間別の件数。入力は`sensor_state_change_log`+`merge_open_close_events`の出力(1行=1回)。`timestamp`が日時型でない・列が無いと空。
* `activity_source_frames(df, device)`: 防犯(`camera_motion_log`)・高砂・伊丹(`location`→`sensor_state_change_log`→機器で絞る→`merge_open_close_events`)の3種(`HEATMAP_SOURCES`)の行を返す。ヒートマップと時間帯詳細の共通の元データで、マスの件数と詳細の件数が一致する。
* `_render_activity_heatmap(df, day, now, link=...)`: 見守りページ用。1機器=1行。`link(機器の識別子, 時)`を渡すと、件数のあるマスだけが`<a>`になる(0回のマスはリンクにしない)。識別子は`device_id`(無ければ`friendly_name`)で`_filter_by_device`と同じ。その日の記録が無ければ「この日の動きの記録はありません」。
* `render_home_activity_heatmaps(df_today, now, dashboard_path)`: ホームの「📊 今日の動き」。防犯・高砂・伊丹を機器を合算した3行にまとめる(ホームは一目で分かるよう3行に絞り、機器別の行は見守りページ)。マスのリンク先は見守りページの`?date=今日&hour=&src=#hour-log`。データが無くても3行を出す。
* `_render_hour_detail(...)`: マスをタップした先の「🔎 M/D N時台のログ」。その日のその時間の行を時刻順の表で出し、件数・「◀ 前の時間」「次の時間 ▶」(0〜23の範囲内だけ)・「閉じる」(該当ログの節へ戻る)を添える。幅の狭いマスで隣を押した場合の訂正用。機器指定(`hdev`)があればその機器だけ。
* `parse_log_hour`/`parse_log_source`: `?hour=`(0〜23)・`?src=`(`HEATMAP_SOURCES`)の検証。不正値は None(詳細を出さない)。

### `render_watch_page`

* **(2026-11-24 改訂)** 見守りの一覧になった。引数は`cards, *, dashboard_path, snapshot_url_prefix, df_today=None, now=None`。見守りの4枚のカード(`compact`)→「🎥 カメラ」(`render_camera_stills`。カメラが無ければ案内)→「📊 今日の動き」(`render_home_activity_heatmaps(df_today, now)`)→ 🛡️防犯ログ(`/watch/security`)・🎞️写真・タイムラプス(`/watch/live#timelapse-section`)のナビカード。ログ・絞り込み・時間帯の詳細は`render_watch_detail_page`、ライブ・写真・タイムラプスは`render_watch_live_page`へ移し、`_watch_sensor_logs`・`_watch_heat_frames`・`_watch_hour_detail_html`は削除した。下の記述は以前のもの。
* 根拠: [関数定義] (行番号: 1723 / 抜粋: "def render_watch_page(")
* **`render_watch_detail_page(src, df_sensor, *, dashboard_path, selected_date=None, selected_device=None, df_heatmap=None, hour=None, hour_device=None, card=None)`**: 見守りの詳細画面。`src`が`HEATMAP_SOURCES`以外なら`security`。防犯は`home_status_service.camera_motion_log(df_sensor)`、高砂・伊丹(`_WATCH_DETAIL_LOCATIONS`)はその拠点の行を`sensor_state_change_log`→(選択肢はこの時点の機器から作り、無い`selected_device`は無視)→`_filter_by_device`→`merge_open_close_events`。ヒートマップの元は`df_heatmap`があれば`activity_source_frames(df_heatmap, selected_device)[src]`、無ければログと同じ行。構成は「← 見守りへ戻る → 見出し(`_WATCH_DETAIL_TITLES`)→ `card`(あれば)→ 絞り込み(`page=f"watch/{src}"`。防犯は機器の選択なし)→ `hour`があれば`_render_hour_detail` → `<div id="<src>-log">`に📊動き(1時間ごと)と📋ログ(`_render_collapsible_log_table`。日付指定時は全件)」。
* 根拠: `_WATCH_DETAIL_TITLES = {` (行番号: 1493)、[関数定義] (行番号: 1763 / 抜粋: "def render_watch_detail_page(")
* **`render_watch_live_page(*, dashboard_path, snapshot_url_prefix, timelapses=None, show_all_timelapses=False)`**: 📷カメラのページ。`<div id="camera-section">`のカメラのタイル(`_render_camera_selector`。録画の状態つき)→🖼️最近の写真(`_render_snapshot_gallery`)→🎞️タイムラプス(`_render_timelapse_section`)→防犯ログへのナビカード。`extra_head`は`_camera_script()`、下部ナビの現在地は`camera`。
* 根拠: [関数定義] (行番号: 1841 / 抜粋: "def render_watch_live_page(")

* **(新機能)** 引数`timelapses`(`timelapse_service.list_timelapses`の結果)・`show_all_timelapses`を追加し、「🖼️ 最近の写真」の下に「🎞️ タイムラプス」(`id="timelapse-section"`)を出す。新しい順で先頭10件(`_TIMELAPSE_VISIBLE`)だけ表示し、`?tl_all=1`で全件。1件は`<details class="tl-card">`で、閉じている間はサムネイル・日付(曜日)・朝/午後と時間帯・カメラ名・サイズ、開くと`<video controls playsinline preload="none">`(開くまで動画を読み込まない。JS不要)と保存リンクを出す。動画・サムネイルのURLは`timelapse_service.URL_PREFIX`(`/assets/timelapse/`)の静的配信で、ファイル名は`quote`と`html.escape`を通す。動画が無いときは案内だけ。

* **役割**: 👀見守りページ全体を組み立てる。**(UI改善)** 高砂・伊丹のセンサーログは`sensor_state_change_log`の後に`merge_open_close_events`を通し、「open」の直後60秒以内の「close」を「開 → 閉（N秒）」の1行にまとめる。**(新機能)** 引数`selected_device`(`str | None`)を追加。高砂・伊丹のセンサーログ(防犯ログは対象外)をその`device_id`の機器だけに絞る。機器の選択肢は絞り込む前の全機器から作り(選び直せなくなるのを防ぐ)、選択肢に無い値は無視して全機器を表示する。**(新機能)** 引数`selected_date`(`date | None`)を追加。指定時は3つのログ表の件数上限(通常50件)を外して`df_sensor`の全行を表示する(先頭5件の常時表示+折りたたみは同じ)。`df_sensor`は呼び出し側が指定日の全件を渡す前提で、ここでは日付による再フィルタはしない。3つのログの上に日付フィルタ(`_render_log_date_filter`)を置く。`config.CAMERAS`から有効なカメラ一覧を作り、`df_sensor`から`location == "高砂"`/`location == "伊丹"`の行をそれぞれ抽出し(**(UI改善)** さらに`sensor_state_change_log`で開閉/動体の状態変化行だけに絞って)、カメラ選択・スナップショットギャラリー・防犯ログ表・高砂実家センサーログ表・伊丹(自宅)センサーログ表の順に並べる。**(不具合修正)** カメラ映像セクションに`id="camera-section"`、高砂ログに`id="takasago-log"`、伊丹ログに`id="itami-log"`を付けている。以前は見守りグループの4枚のステータスカード(高砂・伊丹・駐車場・カメラ)が全部このページの`tab="watch"`だけを指し`anchor`が無かったため、どのカードをタップしても同じURL(ページ先頭=カメラ映像)にしか飛べなかった。`home_status_service.build_status_cards`が付ける`anchor`(`#takasago-log`等)がこれらのidを指すことで、カードごとに該当セクションへ遷移できるようにした。伊丹用のセンサーログ表(`df_itami`)は今回新設したもので、以前は`location == "伊丹"`の行を表示する場所がどこにも無かった。**(不具合修正)** 防犯ログは以前引数`df_security_log`(`security_logs`テーブル。書き込むコードが存在せず常に空)を`analysis_service.apply_friendly_names`に通して表示していたが、この引数自体を削除し、`home_status_service.camera_motion_log(df_sensor)`(カメラの動体検知。`df_sensor`は`load_sensor_data`側で既に`apply_friendly_names`済み)を防犯ログの正のデータとして使うよう差し替えた。**(UI改善)** 3つのログ表(防犯ログ・高砂/伊丹センサーログ)は以前`_render_simple_table`で直接描画しており最大50行が縦に連なりスクロールが大変だったため、`_render_collapsible_log_table`に差し替えて先頭5件だけを常時表示するようにした。 **(新機能)** 引数`df_heatmap`(`pd.DataFrame | None`)を追加。高砂・伊丹の活動ヒートマップの集計元で、表と同じ絞り込み(`location`→`sensor_state_change_log`→機器フィルタ→`merge_open_close_events`)を通して使う。日付未指定時、呼び出し側は今日(JST)の全件を渡す(`df_sensor`は直近N件のキャッシュで今日の早い時間帯が欠けうるため)。省略時は表と同じ`df_sensor`から作る。 **(新機能)** 防犯ログ・高砂・伊丹の3つにヒートマップを置き(防犯ログの節は`id="security-log"`)、件数のあるマスは時間帯の詳細へのリンク。引数`hour`(`int | None`)・`hour_src`(`str | None`)・`hour_device`(`str | None`)を追加し、`hour`と`hour_src`が有効なときだけ日付フィルタの下に`_render_hour_detail`(`id="hour-log"`)を出す。
* 根拠: [関数定義] (行番号: 1723〜1760 / 抜粋: "def render_watch_page(\n    df_sensor: pd.DataFrame,\n    *,\n    dashboard_path: str,\n    snapshot_url_prefix: str,\n    selected_date: date | None = None,\n    selected_device: str | None = None,\n) -> str:")、[セクションid] (行番号: 525〜540 / 抜粋: '\'<div id="camera-section">\'', '\'<div id="takasago-log">\'', '\'<div id="itami-log">\'')、[防犯ログの差し替え] (行番号: 505〜507, 514 / 抜粋: "df_camera_motion = home_status_service.camera_motion_log(df_sensor)")


**（Issue #954 で分割）** 本関数は134行あったため、出力するHTMLを変えずに次の3つの非公開関数へ切り出した。3つのログ欄(防犯・高砂・伊丹)は同じ形のHTMLを`log_sections`のループで組み立てる。docstring のうちセンサーログの絞り込みとヒートマップの集計元、時間帯詳細の説明は、それぞれの関数の docstring へ移した。分割前後で既存テストの全34回の描画結果が文字列として一致することを確認している。

| 関数 | 役割 | 根拠 |
| --- | --- | --- |
| `_watch_sensor_logs` | 高砂・伊丹のセンサーログを状態変化行(`sensor_state_change_log`)→機器(`_filter_by_device`)→開閉の統合(`merge_open_close_events`)の順に絞り、機器の選択肢と、選択肢に無ければ`None`に読み替えた`selected_device`を返す | (2026-11-24 削除済み) |
| `_watch_heat_frames` | ヒートマップの集計元を種別ごとに返す。`df_heatmap`があれば`activity_source_frames`、無ければ表と同じ3つのDataFrame | (2026-11-24 削除済み) |
| `_watch_hour_detail_html` | `hour`と`hour_src`が有効なときだけ`_render_hour_detail`を返す(無効なら空文字) | (2026-11-24 削除済み) |

* 根拠: `for section_id, title, src, df_log, columns in log_sections:` (行番号: 1818)

* **引数/リクエスト**: `df_sensor: pd.DataFrame`、キーワード専用で `dashboard_path: str`, `snapshot_url_prefix: str`
* 根拠: [関数定義] (行番号: 1727〜1739)


* **戻り値/レスポンス**: `str`(見守りページ全体のHTML)
* 根拠: [戻り値] (行番号: 1826 / 抜粋: 'return _page_shell("見守り - おうちの様子", body, extra_head=_camera_script(), dashboard_path=dashboard_path, current="watch")')


* **副作用**: なし(渡された`df_sensor`/`config.CAMERAS`を読むのみ)
* 根拠: [関数本体] (行番号: 1772〜1826)


* **エラーハンドリング**: なし(`config.CAMERAS`の各要素の欠損キーは`KeyError`として伝播しうる。`df_sensor`が空または`location`列が無い場合は高砂・伊丹とも空のDataFrameにフォールバックする)
* 根拠: [条件分岐] (行番号: 1665 / 抜粋: 'if not df_sensor.empty and "location" in df_sensor.columns:')（Issue #954 以降は `_watch_sensor_logs` の中）



### `_render_daily_cost_history`

* **(2026-11-24)** 引数`today: date | None = None`を追加(渡せば日付が一致する行を「今日」、無ければ従来どおり先頭行)。「⚡ 電気」ページの今月のまとめ(`power_page_service._this_month_section`)が使う。CSSで日付・金額を折り返さないようにした(`.cost-date`/`.cost-value`に`white-space: nowrap`、金額欄は`min-width`で中身に合わせて広がる。以前は固定幅で4桁以上の金額の「円」が次の行に落ちていた)。
* 根拠: [関数定義] (行番号: 1874 / 抜粋: "def _render_daily_cost_history(rows: list[tuple[Any, int]], today: date | None = None) -> str:")

* **役割**: **（不具合修正で新設）** `analysis_service.calculate_daily_cost_series`の結果(新しい順、先頭が今日)を横棒グラフ付きの簡易リスト(`.cost-history`)で表示する。以前は「今月の電気代」カードをタップしても同じカードの再掲だけで詳細と呼べる情報が無かったため、タップする価値のある詳細として日別推移を追加した。バーの幅は当該リスト内の最大値に対する相対値(`round(cost / max_cost * 100)`)で、0円の日でもバー自体が見えなくなって「データが無い」ように見えないよう最小2%の幅を確保する。先頭行(今日)は日付ではなく「今日」と表示する。
* 根拠: `def _render_daily_cost_history(rows: list[tuple[Any, int]]) -> str:` (行番号: 1874〜1896 / 抜粋: "def _render_daily_cost_history(rows: list[tuple[Any, int]]) -> str:")


* **引数/リクエスト**: `rows: list[tuple[Any, int]]`(`(日付, 電気代概算円)`のリスト)
* 根拠: [関数定義] (行番号: 611)


* **戻り値/レスポンス**: `str`(`<div class="cost-history">`、行が無ければ「表示できるデータがありません」の`<p>`)
* 根拠: [戻り値] (行番号: 613, 623)


* **副作用**: なし
* 根拠: [関数本体] (行番号: 611〜623)


* **エラーハンドリング**: なし(空リストはプレースホルダにフォールバックする)
* 根拠: `if not rows:\n        return '<p class="empty-note">表示できるデータがありません</p>'` (行番号: 612〜613)



### `render_life_page`

* **(2026-12-19 #1231)** ヒートマップのマスは `_heat_cell(css_class, tip)` で組み立て、`title`(PCのマウス用)に加えて `data-tip`・`role="img"`・`aria-label` を持つ(温度・湿度・動き・車・拠点を並べる表示のすべて)。ヒートマップの上に `_CLIMATE_READOUT`(`.climate-readout`、`role="status"`)を置き、`static/dashboard/heatmap.js` がタップしたマスの日時と値をそこに出す。マスの高さは13px→16px。**(#1232)** `_climate_switch` の各段は `role="group"` と左の見出し(`.climate-switch-label`: 見るもの/表示/場所(拠点を並べる表示では「日付」)/機器)を持つ。ボタンの高さ44pxは変えていない。
* 根拠: [関数定義] (行番号: 1284 / 抜粋: "def _heat_cell(css_class: str, tip: str) -> str:")、[関数定義] (行番号: 1197 / 抜粋: "def _climate_switch(")

* **(2026-11-24 改訂)** 引数は`cards, *, dashboard_path, climate_html=""`(`daily_cost_rows`を削除)。電気代カード(`compact`。`dashboard_path`を渡すのでタップで`/power`)→概算の注記→🌡️室温のカード(`mini`)→`climate_html`の順(`_LIFE_GRID_VARIANTS`)。日別の電気代と「電気のくわしい分析」のナビカードは削除した(カードがその導線)。下の記述は以前のもの。
* 根拠: `_LIFE_GRID_VARIANTS = {"life": "compact", "climate": "mini"}` (行番号: 1680)、[関数定義] (行番号: 1936 / 抜粋: "def render_life_page(")

* **(2026-11-12 UX改善)** 引数`climate_html`を追加。電気のカード・日別の電気代の下に「🌡️ 室温」(`group == "climate"`のカードの再掲)と過去30日ヒートマップ(`render_home_climate_heatmap`の出力。見出しのid`climate-heatmap`がホームの室温カードのリンク先)を出す。ページ上部の「ホームへ戻る」は廃止。切替リンク(`_climate_switch`)の行き先も`{dashboard_path}/life`になった。
* 根拠: [関数定義] (行番号: 1936 / 抜粋: "def render_life_page(")

* **(新機能)** 電気代の詳細の下に、電気ページ(`{dashboard_path}/power`)へのリンクカード「⚡電気のくわしい分析」を置く。電気ページ用のCSS(`.bar-chart`・`.bar`・`.power-stat`等。グラフはインラインSVG)は、他のページと同じ共通スタイルに追加してある(組み立ては[power_page_service.md](./power_page_service.md))。

* **役割**: 💡くらしページを組み立てる。渡された`cards`のうち`group == "life"`のものだけを`home_status_service.render_status_grid_html(show_group_titles=False)`で描画し(ページ見出し「💡 くらし」とグループ見出しが重複するため)、「今月の電気代はスマートメーターの記録からの概算です」の注記を添える。**(不具合修正)** `daily_cost_rows`引数(`analysis_service.calculate_daily_cost_series`)を追加し、`_render_daily_cost_history`で日別の電気代推移を「📊 日別の電気代(概算)」セクションとして表示するようにした。電気代カードをタップしても意味のある詳細が無かった不具合の修正。
* 根拠: [関数定義] (行番号: 1936〜1972 / 抜粋: "def render_life_page(cards, *, dashboard_path: str, daily_cost_rows: list[tuple[Any, int]] | None = None) -> str:")


* **引数/リクエスト**: `cards`、キーワード専用で `dashboard_path: str`, `daily_cost_rows: list[tuple[Any, int]] | None = None`
* 根拠: [関数定義] (行番号: 635)


* **戻り値/レスポンス**: `str`(くらしページ全体のHTML)
* 根拠: [戻り値] (行番号: 650 / 抜粋: 'return _page_shell("くらし - おうちの様子", body)')


* **副作用**: なし
* 根拠: [関数本体] (行番号: 641〜649)


* **エラーハンドリング**: なし(各`card`が`.group`属性を持たない場合は`AttributeError`が伝播する。`daily_cost_rows`省略時は空リスト扱い)
* 根拠: [関数本体] (行番号: 642 / 抜粋: 'life_cards = [card for card in cards if card.group == "life"]')、`f"{_render_daily_cost_history(daily_cost_rows or [])}"` (行番号: 649)



### `FreshnessRow`

* **役割**: システムページの鮮度一覧1行を表す型エイリアス(ラベル・最終更新時刻・異常とみなす経過分数のタプル。分数が`None`なら情報表示のみ)。
* 根拠: [型宣言] (行番号: 1996〜1997 / 抜粋: "# (ラベル, 最終更新時刻を取り出す関数のキー, 異常とみなす経過分数。Noneは情報表示のみ)\nFreshnessRow = tuple[str, datetime | None, int | None]")


* **引数/リクエスト**: 該当なし
* 根拠: 同上


* **戻り値/レスポンス**: 該当なし
* 根拠: 同上


* **副作用**: なし
* 根拠: 同上


* **エラーハンドリング**: なし
* 根拠: 同上



### `_electric_last_updated`

* **役割**: `df_sensor`のうち`device_type`が`"Nature Remo E Lite"`/`"Plug"`/`"Meter"`のいずれかである行の最新`timestamp`を返す。該当行が無い、または列が欠けている場合は`None`。
* 根拠: [関数定義] (行番号: 486〜492 / 抜粋: 'def _electric_last_updated(df_sensor: pd.DataFrame) -> datetime | None:\n    if df_sensor.empty or "device_type" not in df_sensor.columns:\n        return None\n    df = df_sensor[df_sensor["device_type"].isin(["Nature Remo E Lite", "Plug", "Meter"])]\n    if df.empty:\n        return None\n    return df["timestamp"].max()')


* **引数/リクエスト**: `df_sensor: pd.DataFrame`
* 根拠: [関数定義] (行番号: 486)


* **戻り値/レスポンス**: `datetime | None`
* 根拠: [戻り値] (行番号: 488, 491, 492)


* **副作用**: なし
* 根拠: [関数本体] (行番号: 486〜492)


* **エラーハンドリング**: なし(空チェック・列存在チェックのみで、例外処理は無い)
* 根拠: [関数本体] (行番号: 487, 490)



### `build_freshness_rows`

* **(2026-12-19 #1228)** NASの行のラベルを「🗄️ NAS」にした(カード・定期チェックと同じ呼び名。以前は「🗄️ 保存装置(NAS)」)。

* **（Issue #1182 で追加）在否判定の行**: キーワード引数 `car`(ルーターが `home_status_service.get_car_summary()` を渡す)があれば、「🚗 駐車場の在否判定」の行に最後の観測の時刻(`last_observed_at`)を相対表記で出し、`home_status_service.car_is_stale`(ホームの「🚗 駐車場」カードと同じ `CAR_STATE_STALE_MINUTES`=45分)が真なら赤の「(更新が止まっています)」、観測が無ければ赤の「データがありません」にする。判定はページ組み立て側に書かない。`car` が `None`(判定のデータが無い)なら行を出さない。動体検知の「🚗 駐車場カメラ(参考)」行は残している。
* **役割**: システムページの「各機能の最終データ更新時刻」一覧(⚡電気・環境の見守り/🗄️保存装置(NAS)/🚗駐車場の在否判定(#1182)/🚗駐車場カメラ(参考)/🖥️サーバー本体)を組み立てる。内部の`_add`ヘルパーが、時刻が無ければ「データがありません」(閾値ありなら赤、無ければ情報表示)、閾値を超えていれば赤で「(更新が止まっています)」を付記、それ以外は閾値の有無に応じて`ok`/`info`状態にする。駐車場カメラはイベント駆動(動きがあった時だけ記録)のため閾値`None`で「更新が無い=異常」とはみなさない。サーバー本体は`memory`の有無だけで`ok`/`red`を決める。
* 根拠: [関数定義] (行番号: 2009〜2073 / 抜粋: "def build_freshness_rows(\n    df_sensor: pd.DataFrame,\n    nas_data: pd.Series | None,\n    memory: dict[str, float] | None,\n    now: datetime,\n) -> list[dict[str, Any]]:")、[閾値判定] (行番号: 2029〜2039 / 抜粋: "def _add(label: str, at: datetime | None, threshold_min: int | None):")


* **引数/リクエスト**: `df_sensor: pd.DataFrame`, `nas_data: pd.Series | None`, `memory: dict[str, float] | None`, `now: datetime`
* 根拠: [関数定義] (行番号: 495〜500)


* **戻り値/レスポンス**: `list[dict[str, Any]]`(各要素は`label`/`text`/`state`キーを持つ)
* 根拠: [戻り値] (行番号: 2073 / 抜粋: "return rows")、[辞書組み立て] (行番号: 511, 516, 519, 536〜540)


* **副作用**: なし(渡された引数を読むのみ)
* 根拠: [関数本体] (行番号: 507〜540)


* **エラーハンドリング**: `nas_data["timestamp"]`の変換で`KeyError`/`TypeError`を捕捉し、`nas_at`を`None`にフォールバックする。
* 根拠: [例外処理] (行番号: 523〜530 / 抜粋: 'try:\n            nas_at = pd.to_datetime(nas_data["timestamp"], errors="coerce")\n            if pd.isna(nas_at):\n                nas_at = None\n        except (KeyError, TypeError):\n            nas_at = None')



### `_render_freshness_rows`

* **役割**: `build_freshness_rows`の戻り値を`<div class="freshness-row">`の並びに変換する。`state`(`red`/`ok`/`info`)に応じてCSSクラス(`freshness-red`/`freshness-ok`/`freshness-info`)を付ける。
* 根拠: [関数定義] (行番号: 2076〜2083 / 抜粋: "def _render_freshness_rows(rows: list[dict[str, Any]]) -> str:")


* **引数/リクエスト**: `rows: list[dict[str, Any]]`
* 根拠: [関数定義] (行番号: 545)


* **戻り値/レスポンス**: `str`(`<div class="freshness-row">`の連結)
* 根拠: [戻り値] (行番号: 547〜552)


* **副作用**: なし
* 根拠: [関数本体] (行番号: 545〜552)


* **エラーハンドリング**: なし(`row["state"]`が未知の値の場合、`state_class.get`が空文字にフォールバックする)
* 根拠: [関数本体] (行番号: 549 / 抜粋: 'state_class.get(row["state"], "")')



### `_render_overall_summary`

* **(2026-12-19 #1223 で削除)** `_render_overall_summary`と`_health_red_count`は削除し、`render_sys_summary(sys_cards, *, dashboard_path)`に置き換えた。最終更新の赤と定期チェックの件数だけを数えていたため、NASの応答なし・メモリ不足・アプリ停止でカードが赤でも冒頭が「✅ すべて正常です」のままだった。`render_sys_summary`は`home_status_service.build_attention_alerts`(ホームと同じ数え方)で一覧の赤のカードを数え、件数=赤のカードの枚数、内訳を各カードの詳細画面へのリンクで出す(`render_home_alerts_html`で描画)。以下の記述は削除前のもの。
* 根拠: [関数定義] (行番号: 2124 / 抜粋: "def render_sys_summary(sys_cards, *, dashboard_path: str) -> str:")

* **(2026-11-12 UX改善)** 第2引数`extra_red`(既定0)を追加。`render_sys_page`が`_health_red_count(health)`(定期チェックが止まっていれば1、そうでなければ異常の件数)を渡し、「○件、確認が必要です」に加算する。
* 根拠: (#1223 で削除済み)

* **役割**: `build_freshness_rows`の戻り値のうち`state == "red"`の件数を数え、0件なら「✅ すべて正常です」、1件以上なら「⚠️ N件、確認が必要です」を返す(項目3の全体サマリー)。
* 根拠: (#1223 で削除済み)


* **引数/リクエスト**: `rows: list[dict[str, Any]]`
* 根拠: [関数定義] (行番号: 555)


* **戻り値/レスポンス**: `str`(`<p class="alerts alerts-ok">`または`<p class="alerts alerts-warn">`)
* 根拠: [戻り値] (行番号: 558, 559)


* **副作用**: なし
* 根拠: [関数本体] (行番号: 556〜559)


* **エラーハンドリング**: なし
* 根拠: [関数本体] (行番号: 555〜559)



### `_NAS_CHART_WIDTH` / `_NAS_CHART_HEIGHT` / `_NAS_CHART_PAD` / `_render_nas_history_chart`

* **役割(UI改善)**: 以前の描画は「縦軸0-100%固定」「点を時刻でなく件数で等間隔」で、使用率が数%しか動かないNASでは水平線にしか見えなかった。現在は(1)縦軸を実測の最小〜最大に余白を足した範囲(最低`_NAS_CHART_MIN_SPAN`=4%幅。0%/100%に張り付くときは反対側へ広げる)にして%の軸ラベルを付け、(2)横軸を時刻で配置して始点・終点の日付を付け、(3)点数が`_NAS_CHART_MAX_POINTS`(150)を超えるときは期間を等間隔の時間枠に分け各枠の最後の1行だけ描く(`_downsample_by_time`)、(4)グラフの上に「空き容量・現在の使用率」と増加ペース・満杯までの目安(`compute_nas_forecast`/`_format_nas_forecast`)を文字で出し、(5)`days`/`sys_path`を渡すと表示期間(7/30/90日。`NAS_HISTORY_DAYS_CHOICES`、既定30)の切替リンク(`?nas_days=`。JS不要)を付ける。`compute_nas_forecast`は期間内の`used_gb`を時刻に対する最小二乗の直線で近似した傾きを増加ペース(GB/日)とし、増加中で空きがあるときだけ`空き ÷ ペース`を満杯までの日数とする(期間が2日未満・`used_gb`/`free_gb`列が無い・有効な点が2未満なら予測しない)。録画の自動削除で使用量が増減するため直線の目安であることを画面にも書く。`render_sys_page`には`nas_days`(既定30)を追加した。
* **以下は旧仕様(新設時)の記述**: **（不具合修正で新設）** `analysis_service.load_nas_history`の`percent`列を、インラインSVGの折れ線グラフ(`.nas-chart`)で表示する。以前はNASカードをタップしても容量履歴を見る手段が無かった。使用率は0〜100%固定でスケールし(実測範囲での拡大縮小はしない)、0/50/100%の位置に補助線(`.nas-chart-grid`)を引く。グラフだけでは正確な値を読み取れないため、`<details>`で折りたたんだ詳細テーブル(直近10件、`_render_simple_table`を再利用)も併設する。データが無い、または2点未満の場合は「表示できるデータがありません」を返す(折れ線を引くには最低2点必要)。
* 根拠: `_NAS_CHART_WIDTH = 300` (行番号: 737)、`_NAS_CHART_HEIGHT = 90` (行番号: 738)、`_NAS_CHART_PAD = 8` (行番号: 739)、`def _render_nas_history_chart(df: pd.DataFrame) -> str:` (行番号: 2221〜2300 / 抜粋: "def _render_nas_history_chart(")


* **引数/リクエスト**: `df: pd.DataFrame`(`timestamp`/`percent`/`free_gb`等の列を持つ、`load_nas_history`と同じ形)
* 根拠: [関数定義] (行番号: 742)


* **戻り値/レスポンス**: `str`(`<svg>`+現在値のキャプション+`<details>`の詳細テーブル、またはプレースホルダの`<p>`)
* 根拠: [戻り値] (行番号: 743, 772 / 抜粋: 'return f"{svg}{caption}<details><summary>詳細データを見る</summary>{detail_table}</details>"')


* **副作用**: なし(`_render_simple_table`を内部で呼び出すのみ)
* 根拠: [関数本体] (行番号: 742〜772)


* **エラーハンドリング**: なし(空DataFrame・列欠落・2点未満はプレースホルダにフォールバックする)
* 根拠: `if df.empty or "percent" not in df.columns or len(df) < 2:\n        return '<p class="empty-note">表示できるデータがありません</p>'` (行番号: 750〜751)



### `render_updates_page` / `_render_release_card` / `_RELEASES_VISIBLE`

* **(2026-12-19 #1236)** 戻るリンクを「← 管理者向けへ戻る」(`/sys/admin`)にした。アップデートは「🛠️ 管理者向け」の詳細画面のリンクから開くため(以前は `/sys` の一覧へ戻っていた)。

* **(2026-11-12 UX改善)** ページ上部は`_back_link(dashboard_path, 'sys', 'システム')`(「← システムへ戻る」)、下部ナビの現在地は`sys`になった(アップデートは下部ナビから外れ、システムページの「管理者向け」から開く)。

* **役割**: **(新機能)** 📜アップデートページ。`release_history_service.get_release_history`の`entries`/`sources`を受け取り、4アプリの更新履歴を新しい順に1本で表示する。アプリ名のバッジ(`release-badge-<app>`)・版数(あれば`v...`)・日付・タイトル・要約・詳細の箇条書きを持つカード(`_render_release_card`)。絞り込みのチップ(`?app=`。「すべて(件数)」と各アプリ(件数)。選択中は`active`)。取得に失敗したアプリは画面上部に注意(`release-warn`。古い内容があればそれを表示)。最初の`_RELEASES_VISIBLE`(20)件だけ展開し、残りは`<details>`で折りたたむ。**取得元は外部アプリ由来の文字列なので、すべて`html.escape`して出す**。
* 根拠: `def render_updates_page(` (行番号: 2330)、`def _render_release_card(entry: dict[str, Any]) -> str:` (行番号: 2307)
* **引数/リクエスト**: `entries`, `sources`、キーワード専用で`dashboard_path`, `selected_app`(未知の値は無視して全件)。

### `_render_boot_history_box` / `_render_git_status_box` / `static/dashboard/git_status.js`(旧`_GIT_STATUS_SCRIPT`)

* **役割**: システムページの「🔁サーバーの起動履歴」と「🔀Gitの状態」。**(UI改善)** 起動履歴は`system_info_service.get_boot_history`の結果を、1件1枚のカード(`.boot-card`。日時・きっかけのバッジ・コミットのハッシュと件名・ブランチ)で並べる。表は使わないので狭い画面でも横にはみ出さない。きっかけは色分けする(`_BOOT_REASON_BADGE_CLASS`: 更新・夜間の自動更新=青、手動再起動・自動更新の取り消し=橙、不明=グレー)。先頭の1件は「最新の起動」のバッジと強調枠を付ける。記録が無いときはその旨のプレースホルダ。異常終了は記録されないことを注記する。Gitの状態の枠は中身が空(「確認中...」)で、外部JS`git_status.js`(#949で切り出し)が`DOMContentLoaded`後に`GET /api/system/git/status`を取得して描く。**(UI改善)** 上部に状態バッジ(⚠️未再起動/⚠️未コミットの変更N件・✅変更なし/⬇️未取り込みN件・✅最新/手元だけN件。`dirty`が`null`のときは変更の有無のバッジを出さない)、続いて起動中のコード・手元(実機)の最新・GitHubの最新の3枚のカード(`.git-card`)、最近のコミット(取り込み済み/未取り込み/起動中の印を行頭に置く)を描く。**コミット件名は外部由来の文字列なので、DOMへは`textContent`で入れる(`innerHTML`は使わない)**。
* 根拠: `def _render_boot_history_box(boots: list[dict[str, Any]]) -> str:` (行番号: 2400)、`def _render_git_status_box() -> str:` (行番号: 2435)

### `render_sys_page`

* **(2026-12-19 #1227)** `build_sys_cards` の「📦 バックアップ」「🛠️ 管理者向け」は状態の色ではなく `home_status_service.NAV_CARD_THEME` にした。**(#1230)** カードの下に「📖 カードの色と見方」(`/help`)への入口(`_render_help_link`)を置く。
* **(2026-12-19 #1230 新設) `render_help_page(*, dashboard_path)` / `_help_rows()`**: 色の意味(`CARD_THEME_MEANINGS`)と、カードごとの表示とその基準の表。基準の数値はすべて `home_status_service` の判定の定数(`TAKASAGO_*`・`ITAMI_*`・`CAR_STATE_STALE_MINUTES`・`CLIMATE_*`・`SERVER_MEMORY_ALERT_PERCENT`・`HEALTH_RESULT_STALE_MIN`)から作るので、定数を変えると説明も変わる。
* 根拠: [関数定義] (行番号: 2656 / 抜粋: "def _render_help_link(dashboard_path: str) -> str:")、[関数定義] (行番号: 2722 / 抜粋: "def render_help_page(*, dashboard_path: str) -> str:")
* **(2026-12-19 #1223)** 冒頭のサマリーを`render_sys_summary(sys_cards, dashboard_path=…)`に替えた(赤のカードの枚数)。`rows`・`health`はカードの判定に使い済みで、互換のため引数は残す。`_data_card_status`は「🖥️ サーバー本体」の行も含めて数える(「🖥️ サーバー」カードは応答が取れないと灰になり、ここで数えないとサマリーから抜け落ちるため)。**(#1240)** `_apps_card_status`は False(4xx/5xx)だけを「🔴 N件停止」に数え、`LINK_UNREACHABLE`は灰「⚪ N件 確認できません」(2件以上なら補足に「インターネットにつながっていない可能性があります」)。`_render_external_link`も`LINK_UNREACHABLE`で「● 確認できません」を出す。
* 根拠: [関数定義] (行番号: 2518 / 抜粋: "def _data_card_status(rows: list[dict[str, Any]]) -> tuple[str, str, str | None]:")、[関数定義] (行番号: 2538 / 抜粋: "def _apps_card_status(link_health: dict[str, bool | str | None] | None) -> tuple[str, str, str | None]:")、[関数定義] (行番号: 214 / 抜粋: "def _render_external_link(href: str, label: str, healthy: bool | str | None) -> str:")

* **(2026-11-24 改訂。冒頭のサマリー・`_data_card_status`・`_apps_card_status` の数え方は、上の 2026-12-19 #1223/#1240 の記述が新しい)** システムの一覧になった。`render_sys_page(sys_cards, rows, *, dashboard_path, health=None)`は「🔧 システム → `_render_overall_summary(rows, _health_red_count(health))` → カード(`compact`)」だけを返す(JSは読まない)。カードは`build_sys_cards(cards, rows, *, health, link_health)`が`SYS_SECTIONS`の順に作る: サーバー・NAS(`home_status_service.build_status_cards`のカードを流用)、🩺定期チェック(`_health_card_status`: 記録なし=灰/止まっている・異常あり=赤/異常なし=緑、補足は最後のチェック時刻)、📦バックアップ(青「手動で実行」)、⚡データの更新(`_data_card_status`: `rows`のうちサーバー本体以外に赤があれば赤「N件停止」)、📱アプリ(`_apps_card_status`: Falseがあれば赤、Noneを含めば灰「確認中」、全部Trueなら緑)、🛠️管理者向け(灰)。すべて`tab="sys"`・`anchor="/<キー>"`。
* 根拠: `SYS_SECTIONS: tuple[tuple[str, str], ...] = (` (行番号: 2186)、[関数定義] (行番号: 2506 / 抜粋: "def _health_card_status(health: dict[str, Any] | None) -> tuple[str, str, str | None]:")、[関数定義] (行番号: 2518 / 抜粋: "def _data_card_status(rows: list[dict[str, Any]]) -> tuple[str, str, str | None]:")、[関数定義] (行番号: 2538 / 抜粋: "def _apps_card_status(link_health: dict[str, bool | None] | None) -> tuple[str, str, str | None]:")、[関数定義] (行番号: 2561 / 抜粋: "def build_sys_cards(")、[関数定義] (行番号: 2594 / 抜粋: "def render_sys_page(")
* **(2026-12-19 #1234)** `_render_admin_section` の最後に `_render_power_setup_notes()`(`<details id="power-setup">`「⚡ 電気ページに出ない項目があるとき」)を置いた。電気ページ(家族向け)から外したコマンド・設定名(`_POWER_SETUP_NOTES`)はここで確かめる。
* 根拠: [関数定義] (行番号: 2787 / 抜粋: "def _render_power_setup_notes() -> str:")
* **`render_sys_detail_page(section, *, dashboard_path, sys_cards=(), rows=None, memory=None, disk=None, nas_history=None, nas_days=..., boot_history=None, log_groups=None, health=None, link_health=None, quest_path="", asa_note_url="", yoru_note_url=None)`**: システムの詳細画面。知らない`section`は`server`。「← システムへ戻る → 見出し → 一覧と同じカード(`anchor`が`/<section>`のもの)→ 中身」。中身は server=`_render_server_info`(応答・メモリ・保存容量)+`_render_boot_history_box`、nas=`_render_nas_history_chart`(期間リンクは`/sys/nas?nas_days=`)、health=`_render_health_check_box`、backup=`_render_backup_box`(+`maintenance.js`)、data=`_render_freshness_rows`、apps=`_render_external_links`、admin=`_render_admin_section`(アップデート・Gitの状態・ログのダウンロード・メンテナンス。+`maintenance.js`・`git_status.js`)。以前の`<details id="admin-section">`の折りたたみは、一覧から1段奥の画面になったため無くなった。下の記述は以前の1ページ構成のもの。
* 根拠: [関数定義] (行番号: 2751 / 抜粋: "def _render_server_info(memory: dict[str, float] | None, disk: dict[str, float] | None) -> str:")、[関数定義] (行番号: 2764 / 抜粋: "def _render_backup_box() -> str:")、[関数定義] (行番号: 2798 / 抜粋: "def _render_admin_section(dashboard_path: str, log_groups: list[Any]) -> str:")、[関数定義] (行番号: 2842 / 抜粋: "def render_sys_detail_page(")

* **(2026-11-12 UX改善)** 並びを「家族が見るもの → 管理者だけが使うもの」に変えた: サマリー → 各機能の最終更新 → 🩺 定期チェック(`_render_health_check_box`) → NASの容量推移 → バックアップ → `<details class="admin-section" id="admin-section">`(アップデートへのリンク・Gitの状態・起動履歴・ログのダウンロード・更新して再起動・システム再起動)。再起動系のボタンは折りたたみの中で、既定では見えない。`#git-status`等へ直接飛んだときは`app.js`が開く。引数`health`(`home_status_service.read_health_result()`の戻り値)を追加。
* **`_render_health_check_box`**: `health`が`None`なら「まだ記録がありません」、`stale`なら「定期チェックが止まっています」、異常なしなら「異常は見つかっていません」、異常ありなら件数と各項目(表示名と本文。本文は`html.escape`)を出す。`history`があれば「これまでの記録」を`<details>`で出す(異常の組が空の行は「異常なしに戻りました」)。
* 根拠: [関数定義] (行番号: 2086 / 抜粋: "def _render_health_check_box(health: dict[str, Any] | None) -> str:")、[関数定義] (行番号: 2594 / 抜粋: "def render_sys_page(")

* **(新機能)** 引数`log_groups`(`list[Any] | None`、`services/log_download_service.LogGroup`の列)を追加し、NASの容量推移の次に「📄 ログのダウンロード」の枠(`_render_log_download_box`、`id="log-download"`)を置く。`log_groups`が空・省略のときは「ダウンロードできるログはありません」と表示する。それ以外は`GET {dashboard_path}/sys/logs`へ送るフォーム(`method="get"`)で、グループ(`x.log`と退避分`x.log.1`を1つにまとめたもの)ごとに`name="group"`のチェックボックスを1つ置き、各行にファイルごとのサイズ(KB)・更新時刻(最新/1つ前)を出す。名前はHTMLエスケープする。注意書きとして、トークン等は伏せるが氏名やIPアドレスは伏せないことを画面にも明記する。チェックボックスと送信ボタンの高さは44px以上(`dashboard.css`の`.log-row`/`.log-submit`)。
* **(2026-12-19 #1237)** `_render_log_download_box` は合計の上限(`config.LOG_DOWNLOAD_MAX_TOTAL_MB`)を注意書きに出し、各チェックボックスに `data-bytes`(`log_download_service.estimated_download_bytes([group])`=サーバーの413判定と同じ見積もり)、フォーム(`id="logDownloadForm"`)に `data-max-bytes`(`max_total_bytes()`)を持たせる。`static/dashboard/maintenance.js` の `logDownloadUpdate` が選んだ件数・合計を `#logDownloadTotal` に出し、未選択・上限超過のときはボタン(`#logDownloadBtn`)を無効にして理由を出す。マークアップ上はボタンを無効にしない(JSが無くても押せ、サーバー側のエラーは #1225 の案内画面になる)。 **(2026-12-19 追記)** `static/dashboard/maintenance.js` の合計の表示は、0.1MB未満を「0.0MB」ではなく「0.1MB未満」と出す(何も選んでいないように読めるため)。
* 根拠: [関数定義] (行番号: 2446 / 抜粋: "def _render_log_download_box(log_groups: list[Any], *, sys_path: str) -> str:")
* 根拠: [関数定義] (行番号: 2446〜2489 / 抜粋: "def _render_log_download_box(log_groups: list[Any], *, sys_path: str) -> str:")、[呼び出し] (行番号: 2279 / 抜粋: "f\"{_render_log_download_box(log_groups or [], sys_path=dashboard_path.rstrip('/') + '/sys')}\"")

* **(UI改善)** 情報の箱の並びを「いまの状態 → 履歴 → 操作」に変えた。`.box-grid`の中は、Gitの状態→起動履歴→各機能の最終更新→NASの容量推移の順で、その下にメンテナンス操作が続く。ボタン・チェックボックスのid、呼び出すAPIは変更していない。`_page_shell`には`dashboard_path`と`current="sys"`を渡し、フッターを付ける。

* **(新機能)** 引数`boot_history`(`list[dict] | None`)を追加し、NAS容量グラフとメンテナンス操作の間に、起動履歴とGitの状態の枠を置く。`_NAV_CARDS`にはホームのナビカード「📜アップデート」(`/updates`)も追加した。

* **役割**: 🔧システムページ全体を組み立てる。全体サマリー(`_render_overall_summary`)・各機能の最終更新一覧(`_render_freshness_rows`)・NASの容量推移(`_render_nas_history_chart`)・保存容量の使用率(`disk`があれば)・メンテナンス操作(サービス再起動の確認チェックボックス付きボタン、今すぐバックアップボタン)を並べる。**(不具合修正)** `nas_history`引数を追加し、`id="nas-history"`の`.info-box`セクションとしてNASの容量推移グラフを表示するようにした(「🗄️ NAS」カードの`anchor`のタップ先)。あわせて「各機能の最終更新」・NAS推移の各セクションを`.info-box`で視覚的にグループ化し、システムページを見やすくした。**(UI改善)** 情報の箱は`.box-grid`で包み、900px以上では2列に並べる。メンテナンスは「📦 バックアップ」(安全な日常操作)を先頭に、再起動を伴う2操作(最新に更新して再起動・システム再起動)を共通の注意文の下に`.is-danger`の箱として並べ、各箱に見出しを付けた。確認チェックは44px以上の`label.confirm-row`にした。ボタン・チェックボックスのid、呼び出すAPIは変更していない。**(UI改善)** バックアップ欄に「最新のバックアップ: 日時(サイズ)」(`id="backupLatest"`)を追加し、実行中のボタン無効化+スピナー表示・完了/失敗のトースト(`.dashboard-toast`)を出す。最新時刻はNAS列挙が必要なためページ描画には含めず、JSが`GET /api/system/backup/status`で非同期に取得する。
* 根拠: [関数定義] (行番号: 2594〜2617 / 抜粋: "def render_sys_page(\n    df_sensor: pd.DataFrame,\n    nas_data: pd.Series | None,\n    nas_history: pd.DataFrame,\n    memory: dict[str, float] | None,\n    disk: dict[str, float] | None,\n    now: datetime,\n    *,\n    dashboard_path: str,\n) -> str:")


* **引数/リクエスト**: `df_sensor: pd.DataFrame`, `nas_data: pd.Series | None`, `nas_history: pd.DataFrame`, `memory: dict[str, float] | None`, `disk: dict[str, float] | None`, `now: datetime`、キーワード専用で `dashboard_path: str`
* 根拠: [関数定義] (行番号: 784〜792)


* **戻り値/レスポンス**: `str`(システムページ全体のHTML)
* 根拠: [戻り値] (行番号: 837 / 抜粋: 'return _page_shell("システム - おうちの様子", body, extra_head=maintenance.js・git_status.js)')


* **副作用**: なし(HTML文字列の組み立てのみ。実際のAPI呼び出しはクライアント側JS(`maintenance.js`)が行う)
* 根拠: [関数本体] (行番号: 794〜836)


* **エラーハンドリング**: なし
* 根拠: [関数本体] (行番号: 784〜837)



### `static/dashboard/maintenance.js`(旧`_MAINTENANCE_SCRIPT`)

* **(2026-11-24)** 読み込み時の状態確認を、その画面にあるボタンの分だけ行うようにした(`deployBtn`があれば更新の実行状態、`backupBtn`があればバックアップの状態)。バックアップ(`/sys/backup`)と更新・再起動(`/sys/admin`)が別の画面になったため。

* **(2026-11-12 UX改善)** 「システム再起動」は送信して終わりにせず、`/api/system/deploy/status`を4秒おきに確認して「応答が止まった → 戻ってきた」を見届けてから「✅ 再起動が完了しました」を出す(`restartPoll`)。一度も止まらないまま約5分過ぎたときは完了とは表示しない。**(2027-01-02 総点検)** サーバーが応答して断ったとき(再起動コマンドの失敗で500など。`routers/system_router.py`の`restart_system`)は、戻りを待たずに「❌ 再起動できませんでした: 理由」を出し、ボタンを押せる状態に戻す。以前は通信エラーと同じ扱いで戻りを待ち、止まっていないサーバーの応答を「戻ってきた」と取り違えて「✅ 再起動が完了しました」と出していた(`tests/test_dashboard_maintenance_js.py`)。汎用の`dashboardPost`は使う箇所が無くなり削除した。

* **役割**: **(#949)** 外部ファイルへ切り出した。システムページのメンテナンス操作(再起動・バックアップ)ボタンから`POST /api/system/restart`・`POST /api/system/backup`を`fetch`するJS。共通ヘルパー`dashboardPost(url, resultId, busyText)`(再起動で使用)が実行中メッセージを表示し、レスポンスのJSON(`message`または`detail`)を結果欄に表示する。**(UI改善)** バックアップは`dashboardBackup`が`POST /api/system/backup`で起動し、返された`run_id`が`GET /api/system/backup/status`の`last_result.run_id`と一致するまで2秒間隔でポーリングして、完了/失敗をトースト表示する(ページを開いた時点で実行中なら復帰してポーリングを再開する)。
* **(「最新に更新して再起動」の追加)** システムページのメンテナンス欄に、確認チェックボックス(`deployConfirm`)付きの「⬇️ 最新に更新して再起動」ボタン(`deployBtn`、確認するまで`disabled`)が加わった。`maintenance.js`の`dashboardDeploy`が`POST /api/system/deploy`を呼び、`deployPoll`が`GET /api/system/deploy/status`を3秒間隔でポーリングする。再起動中はサーバーが応答しないため、通信エラーでも諦めず4秒間隔で待つ(上限約200回)。ページを開き直した時点で実行中ならポーリングを再開する。
* 根拠: `MY_HOME_SYSTEM/static/dashboard/maintenance.js`(`dashboardPost`・`dashboardRestart`・`dashboardBackup`・`dashboardDeploy`)


* **引数/リクエスト**: 該当なし(モジュール定数)
* 根拠: 同上


* **戻り値/レスポンス**: 該当なし
* 根拠: 同上


* **副作用**: ブラウザ側でのHTTP POST実行(Python側の実行時副作用は無い)
* 根拠: [JS文字列内] (行番号: 609)


* **エラーハンドリング**: `fetch`の`.catch`で通信エラーを結果欄に表示する。
* 根拠: [JS文字列内] (行番号: 618〜620 / 抜粋: '.catch(function (e) {\n            box.textContent = "通信エラー: " + e;\n        });')



## 5. 処理フロー図

以下は`render_sys_page`(項目3の「全体サマリー・各機能の最終更新時刻・メンテナンス操作」を組み立てる中心的な関数)のフローチャートです。

```mermaid
flowchart TD
    Start([Start: render_sys_page]) --> BuildRows["build_freshness_rows(df_sensor, nas_data, memory, now)"]
    BuildRows --> Summary["_render_overall_summary(rows)"]
    Summary --> Rows["_render_freshness_rows(rows)"]
    Rows --> DiskCheck{"disk かつ percent キーあり?"}
    DiskCheck -- Yes --> DiskLine["保存容量の使用率を表示"]
    DiskCheck -- No --> SkipDisk["disk_line = 空文字"]
    DiskLine --> NasChart
    SkipDisk --> NasChart["_render_nas_history_chart(nas_history)"]
    NasChart --> Body["本文HTMLを結合(戻る導線+見出し+サマリー+一覧+NAS推移+メンテナンス操作)"]
    Body --> Shell["_page_shell(タイトル, body, extra_head=maintenance.js・git_status.js)"]
    Shell --> End([End: HTML文字列を返す])
```

## 6. 依存関係図

```mermaid
graph TD
    subgraph "dashboard_page_service.py"
        render_home_page
        render_watch_page
        render_life_page
        render_sys_page
        render_home_status_section
        resolve_snapshot_path
        build_freshness_rows
        _page_shell
        _back_to_home_link
        _render_camera_selector
        _render_snapshot_gallery
        _render_simple_table
        _render_collapsible_log_table
        _render_freshness_rows
        _render_overall_summary
        _render_daily_cost_history
        _render_nas_history_chart
    end

    subgraph "外部モジュール"
        config
        home_status_service["services.home_status_service"]
    end

    render_home_page --> _page_shell
    render_home_page --> render_home_status_section
    render_watch_page --> _page_shell
    render_watch_page --> _render_camera_selector
    render_watch_page --> _render_snapshot_gallery
    render_watch_page --> _render_collapsible_log_table
    render_watch_page --> config
    render_watch_page --> home_status_service
    _render_collapsible_log_table --> _render_simple_table
    _render_snapshot_gallery --> home_status_service
    render_life_page --> _page_shell
    render_life_page --> home_status_service
    render_life_page --> _render_daily_cost_history
    render_sys_page --> _page_shell
    render_sys_page --> build_freshness_rows
    render_sys_page --> _render_freshness_rows
    render_sys_page --> _render_overall_summary
    render_sys_page --> _render_nas_history_chart
    _render_nas_history_chart --> _render_simple_table
    _render_nas_history_chart --> home_status_service
    build_freshness_rows --> home_status_service
    resolve_snapshot_path --> config
    _render_simple_table --> home_status_service
    _page_shell --> home_status_service
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 | 根拠 |
| --- | --- | --- | --- |
| 高 | `routers/dashboard_router.py` | 本ファイルの各`render_*`関数・`resolve_snapshot_path`の実際の呼び出し元(HTTPルーティング)を確認するため。 | 呼び出し元は本ファイル外にあり不明 |
| 高 | `services/home_status_service.py` | カードの判定ロジック・`render_status_grid_html`/`latest_parking_motion_at`等の実装を確認するため。 | 根拠: [インポート宣言] (行番号: 25) |
| 中 | `routers/camera_router.py` | `camera.js`が呼ぶ`/api/cameras/live/{id}/stream.m3u8`の実装を確認するため。 | 根拠: [JS文字列内] (行番号: 394) |
| 中 | `routers/system_router.py` | `maintenance.js`が呼ぶ`/api/system/restart`・`/api/system/backup`の実装を確認するため。 | 根拠: [JS文字列内] (行番号: 622〜623) |

## 8. 保守上の注意点

* **(2026-11-24)** 見守り・システムの詳細画面のパス(`/watch/<src>`・`/sys/<section>`)は、`home_status_service.build_status_cards`のカードの`anchor`・`build_sys_cards`・ルーターの照合(`parse_log_source`・`SYS_SECTION_TITLES`)の3か所で一致している必要がある。キーを足す・変えるときは3か所を同時に直す。

* **(Issue #1180 で記述を訂正)** hls.js は CDN ではなく、`MY_HOME_SYSTEM/static/dashboard/hls.light.min.js` を同梱して配信している(`STATIC_ASSET_FILES` に登録し、`_camera_script()` が `camera.js` と並べて `<script>` を出す)。インターネットに出られない環境でもカメラのライブ映像は表示できる。更新手順は `static/dashboard/README.md`。以前の版のこの項目は「CDN から読み込む」と書いていたが、同梱へ移した後も更新されていなかった。
* 根拠: `def _camera_script() -> str:` (参照: _camera_script)、`STATIC_ASSET_FILES: dict[str, str] = {` (参照: STATIC_ASSET_FILES)
* `_render_simple_table`は`timestamp`という列名を特別扱いして相対時刻表記に変換する。それ以外の列名では常に`str(value)`をそのまま表示するため、日時以外の列を意図的に整形したい場合はこの関数の対象外になる。
* `resolve_snapshot_path`のパストラバーサル対策は`os.path.realpath`+`os.path.commonpath`によるもので、`camera_router.py`の`_resolve_segment_path`と同種の方式である。
* ホーム画面追加用の`<head>`断片は`_page_shell`が全ページに入れる(`render_home_page`の`manifest_path`/`icon_path`引数は廃止)。下の4章の`manifest_path`/`icon_path`の記述は以前のもの。
* **防犯ログに`security_logs`テーブルを直接読む処理を復活させないこと**: 書き込むコードがリポジトリ内のどこにも存在しない(詳細は[home_status_service.md](./home_status_service.md)の保守上の注意点を参照)。防犯ログの正のデータは`home_status_service.camera_motion_log(df_sensor)`である。
* `_snapshot_timestamp`は`monitors/camera_monitor.py`の`save_image_from_stream`が付けるファイル名形式(`{カメラ名}_{種別}_{YYYYMMDD_HHMMSS}.jpg`)に依存している。この命名規則を変えると、以後撮影されるスナップショットのキャプションが出なくなる(既存の画像自体は壊れず、単にキャプション無しで表示される)。
* **(Issue #1180 で記述を訂正)** `_render_nas_history_chart` の縦軸は、実測の最小〜最大に余白を足した範囲(最低 `_NAS_CHART_MIN_SPAN` = 4%幅。0%・100% の端に張り付いたときは反対側へ広げる)で、0〜100%固定ではない。画面にも「(縦軸は実測の範囲に合わせています)」と出る。描画時は値をその範囲にクランプする(`_y`)ため、範囲の計算を変えるときは外れ値が端に張り付いて見えなくならないか確認すること。以前の版のこの項目は「0〜100%固定でスケールする」と書いていた(4章の「旧仕様の記述」は履歴として残している)。
* 根拠: `def _render_nas_history_chart(` (参照: _render_nas_history_chart)、`_NAS_CHART_MIN_SPAN = 4.0` (参照: _NAS_CHART_MIN_SPAN)
* 見守りページのログ表示件数を変えるときは`_LOG_TABLE_VISIBLE_ROWS`(常時表示件数)と`_render_simple_table`の`limit`既定値(全体の上限、既定50)の両方を確認すること。前者だけ増やしても後者を超える分は`<details>`にも出てこない。

## 9. 不明事項一覧

| 項目 | 理由 | 必要なファイル |
| --- | --- | --- |
| `routers/dashboard_router.py`側のルーティング(各ページのURLパス、`dashboard_path`/`status_path`/`snapshot_url_prefix`等の実際の値) | 本ファイルは引数として受け取るのみで、呼び出し元のURL組み立てロジックは不明。 | `routers/dashboard_router.py` |
| `config.CAMERAS`の実際の中身(台数・`id`/`name`の値) | `devices.json`由来の設定値であり本ファイルからは不明。 | `config.py`, `devices.json` |
| `home_status_service.render_status_grid_html`等の内部実装 | 本ファイルは呼び出すのみで実装は別ファイルにある。 | `services/home_status_service.py` |

## 10. 自己検証結果

* [x] 完了: 推測・外部ファイルの仕様を一切含んでいない
* [x] 完了: 全関数・全クラス・全コンポーネントを列挙した
* [x] 完了: 全てのインポート要素を列挙した
* [x] 完了: すべての仕様説明に「根拠（行番号・抜粋）」を明記した
* [x] 完了: 根拠漏れが0件である
* [x] 完了: Mermaid構文にエラーの原因となる記号（エスケープ漏れ）がない
* [x] 完了: 不明事項を漏れなく列挙した

完了

## 追補: くらしページの「🚗 車の利用の傾向」（#1183）

* **`render_car_usage_trends(trends)`**: `parking_occupancy_service.UsageTrends` から、曜日ごと・出発の時間帯ごとの外出回数と平均の外出時間の2つの表（`simple-table`）と、集計期間（直近8週間）・合計回数の注記を組み立てる。`trends` が `None` か外出0回なら空文字を返し、節を出さない。
* **`_render_car_away_heatmap(...)`**（`render_home_climate_heatmap` の `metric="car"`）: 行=日付（新しい日が上）、列=0〜23時。色は `parking_occupancy_service.away_level`（4段階の赤）。記録なし・まだ来ていない時間は枠線だけ（車あり=0分と区別）。`hm_metric=car` で選び、切り替えの「🚗 車」は対象・表示の切り替えを持たない。
* **`render_life_page`** はキーワード引数 `car_usage` を追加で受け取り、ヒートマップの後ろにこの節を置く。

* **(新機能)** 「🏃 動き」ヒートマップを機器ごとにも見られるようにした。`activity_hourly_grids`の戻り値に`devices`キー(`{対象: {機器キー: {"name", "grid"}}}`)を追加(数え方は見守り詳細画面の機器絞り込み`activity_source_frames(df, device)`と同じ。防犯はカメラ別)。集計は共通の`_hourly_counts`に切り出した。`render_home_climate_heatmap`は`device`引数、`_climate_switch`は`devices`/`device`引数を受け取り、動き指標で機器が2台以上ある対象のときだけ3段目に「すべて/機器…」の切替行を出す(リンクは`hm_dev=<機器キー>`。対象・指標を切り替えると機器の指定は外れる)。存在しない機器は「すべて」に戻し、小見出しには機器名を足す。

## 追補: アプリ化と通知(Web Push)

* `_page_shell`が全ページにマニフェスト等の`<head>`断片を入れる(どのページからでもインストールできる)。
* `render_app_page`: ホーム画面への追加と、この端末の通知のオン/オフのページ。端末の状態は`static/dashboard/push.js`が切り替える。自動再読み込みはしない。
* 根拠: [関数定義] (参照: render_app_page / 抜粋: "def render_app_page(")
* システム一覧の下に「📲 アプリと通知」への入口(`_render_app_link`)を足した。`STATIC_ASSET_FILES`に`push.js`を追加した。
* **(2027-01-02 家族の脱出ゲーム)** `_render_admin_section` の「📜 アップデート」の隣に「🗝️ 脱出ゲーム」(`{dashboard_path}/escape/switch`)のリンクを足した。スイッチの画面は`routers/escape_game_router.py`が配信する([escape_game_router.md](./escape_game_router.md))。

## 追記(わが家の研究所)

* `STATIC_ASSET_FILES` に `lab.js`(研究所の入力を `/api/lab/...` へ送る)を加えた。
* `render_life_page` に引数 `lab_question`(今週の問い。既定 None)を加え、ページのいちばん下に `render_lab_entry` の「🔬 わが家の研究所」の入口(`a.nav-card`。`{dashboard_path}/lab` へ。問いがあれば「今週の問い: …」を添える)を出す。
* `render_lab_page(body_html, *, dashboard_path)`: 研究所のページの外枠。上部に「← くらしへ戻る」、下部ナビの現在地は「くらし」、`lab.js` を読む。中身は[lab_page_service.md](./lab_page_service.md)。
* 研究所の見た目(`.lab-*`)は `static/dashboard/dashboard.css` の末尾にある。
