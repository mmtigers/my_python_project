# MY_HOME_SYSTEM/services/home_status_service.py
"""「家のいまの状況」(サマリーカード)の算出と、その最小表示。

このモジュールが1箇所に集めているもの:
    - 各カードの判定ロジック(実家の動き・在宅・サーバー等)
    - カード1枚のHTML組み立て(XSS対策を含む。Issue #378)
    - カードのCSS
    - 時刻の相対表記(見守りページのログ表示・システムページの鮮度表示と共有)

#829: 以前はStreamlit版ダッシュボード(`views/dashboard/`)と、Streamlitを介さない
軽量ページ(`/dashboard/m`。旧かんたん表示)の2つが存在し、判定ロジックが
食い違わないようこのモジュールに1本化していた。Streamlit版は廃止し、
`routers/dashboard_router.py` 配下のページ(この`unified_server`が直接HTMLを返す)
だけになったが、「Streamlitに依存しないダッシュボードの正のロジック置き場」という
このモジュールの役割自体は変わらないため、そのまま維持する。
"""
import contextvars
import html
import logging
import os
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeoutError
from concurrent.futures import wait as wait_futures
from datetime import date, datetime, timedelta
from typing import Any, NamedTuple

import config
import pandas as pd
import pytz
import requests
from core import state_file
from core.database import get_ro_connection
from core.utils import get_now_jst

from services import analysis_service, parking_record_service, recording_status_service
from services import parking_occupancy_service as parking_occupancy

logger = logging.getLogger(__name__)

_JST = pytz.timezone("Asia/Tokyo")


def format_short_timestamp(value) -> str:
    """「09/21 03:04」形式にする。読めない値は空文字を返す。"""
    ts = pd.to_datetime(value, errors="coerce")
    if pd.isna(ts):
        return ""
    return ts.strftime("%m/%d %H:%M")


def format_relative_time(value, now: datetime | None = None) -> str:
    """「3分前」のような相対表記にする。1週間より古い・未来の時刻は短縮表記で返す。"""
    ts = pd.to_datetime(value, errors="coerce")
    if pd.isna(ts):
        return ""

    now = now or get_now_jst()
    if ts.tzinfo is None:
        # DB由来の naive な時刻は JST として扱う(`core.utils` のJST固定方針と同じ)
        ts = ts.tz_localize(_JST)

    seconds = (now - ts).total_seconds()
    if seconds < 0 or seconds >= 7 * 86400:
        return format_short_timestamp(ts)
    if seconds < 60:
        return "たった今"
    if seconds < 3600:
        return f"{int(seconds // 60)}分前"
    if seconds < 86400:
        return f"{int(seconds // 3600)}時間前"
    return f"{int(seconds // 86400)}日前"

# ダッシュボードのキャッシュTTL(秒)。#829 で廃止した Streamlit 版の
# DASHBOARD_CACHE_TTL_SEC と揃えていた値を引き継いでいる。センサーの書き込み間隔(5〜10分)より
# 十分短いので表示の鮮度は実質劣化しない。
STATUS_CACHE_TTL_SEC = 60

# ダッシュボードで読むセンサー行数。カードの判定・見守りページのログ表示に
# 必要なのが「直近」と「今日」だけのため、多くは読まない。
MOBILE_SENSOR_ROW_LIMIT = 3000

# カード1枚のCSS。ホームページと各サブページ(`services/dashboard_page_service.py`)が共有する。
# === カードの色の意味(#1227。ここが唯一の定義) ===
# 以前は青が「寒い」「外出中」「電気代」「手動で実行(入口)」、灰が「データなし」「判定が止まっている」
# 「入口」などを兼ねていて、同じ色でも意味が画面ごとに違った。どのカードもこの意味で色を選ぶ。
# (テーマのクラス, 印の名前, 意味)。「見方」ページ(#1230)もここから表を作る。
# 色は文字の前の小さな印(`status_mark_html`)だけに使い、印の形も変えて色だけに頼らない。
CARD_THEME_MEANINGS: tuple[tuple[str, str, str], ...] = (
    ("theme-green", "緑の丸", "正常です"),
    ("theme-yellow", "黄の三角", "気にしておいてください(しばらく動きがない・寒い・更新や判定が止まっている等)。"
                             "ホームの「確認が必要です」には数えません"),
    ("theme-red", "赤の四角", "確認が必要です。ホームやシステムの冒頭の「確認が必要です」に出ます"),
    ("theme-blue", "印なし", "お知らせです。良い・悪いのない状態です(外出中・今月の電気代・最後に動きを検知した時刻等)"),
    ("theme-gray", "灰の輪", "分かりません(データがない・確認中・確かめられない)"),
)
# 状態を持たない入口のカード(バックアップ・管理者向け)。状態の色(theme-*)を使わず、ナビの見た目にする。
NAV_CARD_THEME = "card-nav"

# 状態の印のクラス。お知らせ(青)と入口(`NAV_CARD_THEME`)は良し悪しが無いので印を付けない。
_THEME_MARKS: dict[str, str] = {
    "theme-green": "mark-ok",
    "theme-yellow": "mark-warn",
    "theme-red": "mark-bad",
    "theme-gray": "mark-unknown",
}


def status_mark_html(theme: str) -> str:
    """状態の印(正常=丸・気にしておく=三角・確認が必要=四角・分からない=輪)。意味は隣の文字が伝える。"""
    mark = _THEME_MARKS.get(theme)
    return f'<span class="mark {mark}" aria-hidden="true"></span>' if mark else ""


STATUS_CARD_CSS = """
    /* --- 状態の印 ---
       正常のときは画面のほとんどが墨色の文字だけになり、異常の赤が埋もれないようにする。 */
    .mark { display: inline-block; flex: none; width: 10px; height: 10px; margin-right: 6px; }
    .mark-ok { border-radius: 50%; background: var(--ok); }
    .mark-warn { width: 12px; background: var(--warn); clip-path: polygon(50% 0, 100% 100%, 0 100%); }
    .mark-bad { background: var(--bad); }
    .mark-unknown { border-radius: 50%; border: 2px solid var(--muted); }

    /* --- 状態の項目(見守り・くらし・システムの各ページ) ---
       面・影・左の帯は付けず、上の罫線と余白だけで分ける。 */
    .status-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 0 20px; margin-bottom: 8px; }
    /* 1枚だけのグループが行いっぱいに伸びないように、列を2つに固定する。 */
    .status-grid-solo { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .status-card {
        display: flex; flex-direction: column; justify-content: flex-start; min-height: 72px; min-width: 0;
        padding: 10px 0; border-top: 1px solid var(--border); color: var(--text);
    }
    a.status-card { text-decoration: none; -webkit-tap-highlight-color: var(--tap); }
    a.status-card:hover .status-title { color: var(--accent); }
    .status-title { font-size: 0.875rem; color: var(--muted); }
    .status-value { font-size: 1.0625rem; font-weight: bold; line-height: 1.4; overflow-wrap: anywhere; font-variant-numeric: tabular-nums; }
    .status-sub { font-size: 0.75rem; line-height: 1.5; color: var(--muted); overflow-wrap: anywhere; }
    .theme-red .status-value, .theme-red .home-value, .theme-red .home-note { color: var(--bad); }
    .theme-yellow .home-note { color: var(--warn); }
    .external-mark { margin-left: 4px; color: var(--accent); }
    /* 状態を持たない入口(#1227 `NAV_CARD_THEME`)。 */
    .card-nav .status-value { color: var(--accent); }

    /* --- ホーム(見回り帳) ---
       左端は「最後に動きがあった時刻」の列。家ごとに1まとまりにし、罫線は家と家の間だけに引く。
       押せる範囲は行の高さいっぱい(44px以上)。 */
    .home-status .status-card { display: grid; align-content: center; min-height: 44px; padding: 0; border-top: 0; }
    .home-house { display: grid; grid-template-columns: minmax(0, 1fr) auto; padding: 5px 0; }
    .home-house + .home-house { border-top: 1px solid var(--border); }
    .home-status .home-row { grid-template-columns: 52px minmax(0, 1fr); min-height: 50px; }
    .home-status .home-wide { grid-column: 1 / -1; grid-template-columns: 52px minmax(0, 1fr) auto; }
    .home-time { font-size: 0.875rem; line-height: 1.7; color: var(--muted); font-variant-numeric: tabular-nums; }
    .home-time small { display: block; font-size: 0.75rem; line-height: 1.2; }
    .home-name { display: block; font-size: 1.0625rem; font-weight: bold; line-height: 1.4; }
    .home-room .home-name { font-size: 0.875rem; font-weight: normal; }
    .home-value { font-size: 0.875rem; overflow-wrap: anywhere; }
    .home-climate { max-width: 9.5em; min-width: 84px; font-size: 0.875rem; text-align: right; font-variant-numeric: tabular-nums; }
    .home-temp { display: block; font-size: 1.0625rem; line-height: 1.4; }
    .home-room .home-temp { display: inline; font-size: 0.875rem; margin-right: 6px; }
    .home-note { display: inline-block; font-size: 0.75rem; color: var(--muted); }
    .home-climate .home-note { display: block; }
    .home-others, .home-services { margin-top: 10px; }
    .home-services { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0 16px; }
    .home-services .status-card { grid-template-columns: auto auto; justify-content: start; align-items: center; gap: 0 8px; font-size: 0.875rem; }
    .home-services .home-name { min-width: 5.4em; font-size: 0.875rem; font-weight: normal; color: var(--muted); }
    @media (min-width: 900px) {
        .home-body { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); gap: 0 64px; align-items: start; }
        .home-others { margin-top: 5px; }
        .home-status .home-row { min-height: 60px; }
    }
    .visually-hidden { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }

    /* グループ見出し(並びの区切り)。 */
    .group-title { font-size: 0.875rem; font-weight: bold; color: var(--muted); margin: 18px 0 8px; }
"""


# === ダッシュボードのタブ定義 ===
# ここに置いてある理由:
#     各カードは「どのページに詳細があるか」(`StatusCard.tab`)を持つ。ホームは
#     その情報からカードを `{DASHBOARD_BASE_PATH}/<キー>` のリンクにするので、
#     キーを知る必要がある。#829 以前は Streamlit 版の `dashboard.py` もこれを
#     読み込んでいたため、Streamlit を import しないここに置いた(Streamlit 版の
#     廃止後も、カードの組み立てと同じ場所に置く理由は変わらない)。
#
# スマホ対応の再設計: 以前はサマリーを常時最上部に出したうえでタブが10個
# (クエスト/電車遅延/防犯カメラ/電力・環境/気温詳細/健康管理/高砂実家/
#  ログ分析/システム管理/駐輪場)あり、スマートフォンでは
#   - どのタブを開いてもサマリーを越えるスクロールが必要
#   - タブ列が画面幅の数倍になり、目的のタブを探せない
# という状態だった。用途で束ね直し、サマリーも「ホーム」タブに入れてある。
# (当初は5つ。「おでかけ」は中身の電車運行情報・駐輪場を退役させたため撤去した)
#
# キーはサブページのパス(`/watch` 等)でもある。Streamlit 版の `?tab=` の値と同じため、
# 旧URLのリダイレクト(`routers/dashboard_router.py`)もこのキーで対応付く。
DASHBOARD_TABS: tuple[tuple[str, str], ...] = (
    ("home", "ホーム"),
    ("watch", "見守り"),
    ("life", "くらし"),
    ("sys", "システム"),
)
DASHBOARD_TAB_KEYS: tuple[str, ...] = tuple(key for key, _ in DASHBOARD_TABS)

# family-quest(PWA)への導線。`unified_server.py` が `/quest` にSPAをマウントしている。
# ここに置いてあるのはタブ定義と同じ理由で、カードの組み立てとページの組み立ての
# 両方から使うため(#829 以前は Streamlit 版の `dashboard.py` からも使っていた)。
QUEST_APP_PATH = "/quest"

# === カードの並びとグループ ===
# 並び順は「スマホで開いたときに上から見たい順」= 利用頻度で決めてある。
# 見守り(留守・在宅・駐車場・カメラ)を最初に、毎回は見ないシステム系を最後に置く。
# グループの見出しは、9枚が1つの塊に見えて目的のカードを探しにくくなるのを防ぐ。
#
# #829: ファミクエ(承認待ち件数)のカードは廃止した。ダッシュボード内にファミクエの
# 状態表示を残さず、外部リンクカードのみにするという方針変更のため
# (詳細は routers/dashboard_router.py の新しいページ構成を参照)。
#
# 「室温」は拠点別の温湿度カード(伊丹・伊丹のWIC・高砂・長岡京)。見守りの次に置き、
# 直下に過去30日の温湿度ヒートマップを差し込む(カード→その推移が隣り合う)。
CARD_GROUPS: tuple[tuple[str, str], ...] = (
    ("watch", "見守り"),
    ("climate", "室温"),
    ("life", "くらし"),
    ("sys", "システム"),
    # ホームの「システム・サービス」タイル(`build_service_cards`)。サーバー・NAS・外部アプリの稼働を
    # 1か所で一目で見るためのもので、上の `sys` のカード(システムページ用)とは別に組み立てる。
    ("service", "システム・サービス"),
)
CARD_GROUP_LABELS: dict[str, str] = dict(CARD_GROUPS)


# === 温湿度を表示する拠点 ===
# (拠点名, `?hm_loc=` のキー, カードの見出し)。並び順もこの順(カード・ヒートマップの切り替えとも)。
# 以前は拠点名・URLキーの対応が `dashboard_page_service` の3か所(`CLIMATE_LOCATIONS`・
# `parse_climate_location`・`_climate_switch`)に散らばっており、1か所だけ足すと
# 切り替えリンクの組み立てが KeyError でホームごと500になる構造だった。ここを唯一の定義元にする。
# 拠点名は `devices.json` の `location` と、Nature Remo の保存名の先頭(`伊丹_…`)に一致させる。
# ここに置くのは、カード(このモジュール)とヒートマップ(`dashboard_page_service`)の両方が使い、
# `dashboard_page_service` は循環importになるためこのモジュールを import 元にできないから。
# カードの見出しは見守りの「伊丹 (自宅)」「高砂 (実家)」と同じにしない(同じ見出しが2枚並ぶと
# どちらが温湿度か分からない)。長岡京(単身赴任先)も含めて「〜の室温」で揃える。
#
# 同じ拠点の別の部屋は「拠点名(部屋名)」を1つの拠点として扱う(`climate_site_name`)。
# 以前は拠点ごとに1枚で、同じ拠点に温湿度計が2台あると、カードは「どれか一番新しい記録」が
# 5分ごとに入れ替わり、ヒートマップは2部屋の平均になっていた。部屋の温湿度計は devices.json で
# `location` を拠点名のまま `room` を付けて登録し、ここに「拠点名(部屋名)」の行を足す。
CLIMATE_SITES: tuple[tuple[str, str, str], ...] = (
    ("伊丹", "itami", "伊丹の室温"),
    ("伊丹(WIC)", "itami_wic", "伊丹のWIC"),
    ("高砂", "takasago", "高砂の室温"),
    ("長岡京", "nagaokakyo", "長岡京の室温"),
)
CLIMATE_LOCATIONS: tuple[str, ...] = tuple(name for name, _, _ in CLIMATE_SITES)
CLIMATE_LOCATION_KEYS: dict[str, str] = {name: key for name, key, _ in CLIMATE_SITES}

# 温湿度の記録は5分ごと(scheduler_boot の位相ずれで最大5分遅れる)。これを超えたら
# 「更新が止まっています」として灰色にする。システムページの「電気・環境の見守り」と同じ閾値。
CLIMATE_STALE_MIN = 30
# これより古い値は出さない(「データなし」)。
CLIMATE_MAX_AGE_MIN = 24 * 60
# 温度の色分け。ヒートマップの5段階(15/20/25/30℃)の両端に合わせる。
CLIMATE_COLD_C = 15.0
CLIMATE_HOT_C = 30.0
# これ未満の湿度は補足に「乾燥」と添える。
CLIMATE_DRY_PCT = 30.0


def climate_site_name(location: Any, room: Any = None) -> str:
    """温湿度の表示単位の名前。部屋(`room`)が無ければ拠点名のまま、あれば「拠点名(部屋名)」。"""
    room_name = str(room or "").strip()
    return f"{location}({room_name})" if room_name else str(location)


def climate_location(device_id: Any, device_name: Any) -> str | None:
    """温湿度の記録がどの拠点のものか。`devices.json`の`location`を優先し、無ければ機器名の先頭
    (`伊丹_`/`高砂_`。Nature Remoの保存名)で判定する。どちらでも分からなければ None。

    Nature Remo 由来の行は device_id が devices.json に無く、`load_sensor_data` の `location` 列は
    「その他」になるため、カード・ヒートマップとも `location` 列ではなくここで判定する。

    devices.json で `room` が付いた機器は「拠点名(部屋名)」(`climate_site_name`)になる。
    その名前が `CLIMATE_SITES` に無いときは None(どこにも出さない)にし、拠点の値へは混ぜない
    (混ぜると拠点のカードの値が部屋の間で入れ替わる)。"""
    for dev in config.MONITOR_DEVICES:
        if dev.get("id") != device_id:
            continue
        if dev.get("room"):
            site = climate_site_name(dev.get("location"), dev.get("room"))
            return site if site in CLIMATE_LOCATIONS else None
        if dev.get("location") in CLIMATE_LOCATIONS:
            return dev["location"]
    # 機器名の先頭で分かるのは拠点だけ(部屋は devices.json の `room` でしか決めない)
    name = str(device_name or "")
    return next((loc for loc in CLIMATE_LOCATIONS if "(" not in loc and name.startswith(loc)), None)


class StatusCard(NamedTuple):
    """サマリーに並べる1枚のステータスカード。

    `value_is_html`: `value` に意図的なHTML断片(色付けの`<span>`・改行の`<br>`等)を
    含める呼び出し元だけ True にする。詳細は `render_status_card_html` を参照。
    `tab`: このカードの詳細が載っているページのキー(`DASHBOARD_TABS`)。ホームは
    これを使ってカード自体をそのページへのリンクにする(`card_detail_href`)。
    `sub`: 値の下に小さく出す補足(前回値・前日比・最終検知時刻など)。「いまの値」
    だけでは高いのか低いのか判断できないカードに、比べる相手を添えるためのもの。
    常にHTMLエスケープされる(`value` と違い、HTML断片は渡せない)。
    `href`: 詳細がダッシュボードのタブではなく別のアプリにあるカード(ファミクエ)
    のための、直接のリンク先。指定すると `tab` より優先される。
    `group`: カードが属する見出し(`CARD_GROUPS` のキー)。よく見るものから順に
    並べたうえで、どこからどこまでが同じ用途かを見出しで示すために使う。
    `anchor`: `tab` のURLの末尾にそのまま付け足す文字列(例: `/takasago`、
    `/live?camera=xxx`)。同じタブに複数のカードが属するとき、
    どのカードをタップしても同じページの先頭に飛ぶだけになってしまうのを防ぎ、
    タップしたカードの内容が実際に載っているページ内の場所まで連れて行く。
    `place`・`room`・`seen_at`・`note` はホーム(`render_home_body_html`)だけが使う。順に、どの家の
    カードか(拠点名)・その中の部屋名・左端の時刻の列に出す「最後に動きがあった時刻」・値に添える
    短い言葉(`sub` から時刻を除いたもの)。
    """
    title: str
    value: str
    theme: str
    value_is_html: bool = False
    tab: str | None = None
    sub: str | None = None
    href: str | None = None
    group: str | None = None
    anchor: str | None = None
    new_tab: bool = False
    place: str | None = None
    room: str | None = None
    seen_at: str | None = None
    note: str | None = None


def render_status_card_html(
    title: str,
    value: str,
    theme: str,
    *,
    value_is_html: bool = False,
    href: str | None = None,
    sub: str | None = None,
    new_tab: bool = False,
) -> str:
    """
    ステータスカードのHTMLを生成。

    Issue #378: `title`/`value`はそのまま描画されるため、以前はスクレイピング由来・
    DB由来の文字列(quest_title/reward_title等)をそのまま埋め込むと格納型XSSに
    なりえた。`title`は常にHTMLエスケープする。`value`も既定でエスケープするが、
    色付け・改行等で意図的にHTML断片
    (`<span>`/`<br>`等)を組み立てて渡す呼び出し元は、`value_is_html=True`を
    指定してエスケープをスキップできる(その場合、`value`の構築元に外部/DB由来の
    生文字列を含めないこと)。

    `href` を渡すとカード全体がリンク(`<a>`)になる。#829 で廃止した Streamlit 版は
    渡していなかった(リンクを踏むとページ全体が再読み込みになり、同じ移動を
    `dashboard.py` の「詳しく見る」ボタンが担っていたため)。現在は
    `unified_server` が返すページだけが呼び出し元で、ホームのカードが使う。

    `new_tab` は別アプリ(ファミクエ・あさノート等)へのリンク用。ダッシュボードを閉じないよう
    新しいタブで開く(`rel=noopener` で `window.opener` を渡さない)。#1229: ダッシュボード内の移動と
    見分けられるよう、見出しの右に「↗」を付け、読み上げでは「(見出し)を別の画面で開く」と状態を伝える
    (ホーム画面に追加した表示では、別のアプリ(ブラウザ)に切り替わるため)。
    """
    safe_title = html.escape(title)
    safe_value = value if value_is_html else html.escape(value)
    open_tag, close_tag = _card_tags(title, value, theme, href=href, new_tab=new_tab, value_is_html=value_is_html)
    mark = '<span class="external-mark" aria-hidden="true">↗</span>' if href is not None and new_tab else ""
    sub_html = "" if not sub else f'<div class="status-sub">{html.escape(sub)}</div>'
    return (
        f"{open_tag}"
        f'<div class="status-title">{safe_title}{mark}</div>'
        f'<div class="status-value">{status_mark_html(theme)}{safe_value}</div>'
        f"{sub_html}"
        f"{close_tag}"
    )


def _card_tags(
    title: str, value: str, theme: str, *, href: str | None, new_tab: bool,
    value_is_html: bool = False, extra_class: str = "",
) -> tuple[str, str]:
    """状態の項目の開始タグと終了タグ。`href` があればリンク、無ければただの箱。"""
    css = html.escape(f"status-card {theme}{extra_class}")
    if href is None:
        return f'<div class="{css}">', "</div>"
    if not new_tab:
        return f'<a class="{css}" href="{html.escape(href)}">', "</a>"
    state = "" if value_is_html else f"(いまの状態: {value})"
    label = html.escape(f"{title}を別の画面で開く{state}")
    return (
        f'<a class="{css} status-card-external" href="{html.escape(href)}"'
        f' target="_blank" rel="noopener" aria-label="{label}">'
    ), "</a>"


def card_detail_href(card: StatusCard, dashboard_path: str) -> str | None:
    """カードの詳細へのURLを返す(行き先が無いカードは None)。

    `href` を持つカードはそれを、そうでなければ `tab` から見守り/くらし/システムの
    各ページへのURLを作る(#829: 以前はStreamlit版の `?tab=` クエリだったが、
    Streamlit版廃止に伴い専用ページ(`/watch`/`/life`/`/sys`)へのパスに変えた)。

    `dashboard_path` は閲覧中のオリジンからのルート相対パス(例: `/dashboard/`)。
    固定URLを埋めると、LAN内のIP・Cloudflare 経由の公開ドメインのどちらか一方でしか
    繋がらなくなる(`href` 側も同じ理由でルート相対にすること)。
    """
    if card.href is not None:
        return card.href
    if card.tab is None:
        return None
    # ホームはサブページではなくダッシュボードのルート(`/dashboard/`)。`anchor`でページ内へ飛ばす
    # (温湿度カード → 同じホームのヒートマップ)。
    href = f"{dashboard_path.rstrip('/')}/" + ("" if card.tab == "home" else card.tab)
    if card.anchor:
        href += card.anchor
    return href


def group_cards(cards) -> list[tuple[str | None, list[StatusCard]]]:
    """カードを `group` ごとの塊に分ける(並び順は変えない)。

    `CARD_GROUPS` の順に並んでいる前提で、**隣り合う同じグループ**をまとめる。
    グループを持たないカードは見出し `None` の塊になるので、`group` を付けずに
    カードを足しても表示から漏れない。
    """
    grouped: list[tuple[str | None, list[StatusCard]]] = []
    for card in cards:
        if grouped and grouped[-1][0] == card.group:
            grouped[-1][1].append(card)
        else:
            grouped.append((card.group, [card]))
    return grouped


def render_status_grid_html(
    cards,
    *,
    dashboard_path: str | None = None,
    show_group_titles: bool = True,
    group_extras: dict[str, str] | None = None,
) -> str:
    """カードを自動折り返しのグリッドにまとめたHTMLを返す。

    `group` を持つカードには見出しが付く(`CARD_GROUPS`)。9枚が1つの塊に見えると
    目的のカードを探すのに時間がかかるため、用途の変わり目を示す。

    `dashboard_path` を渡すと、詳細のあるカードがその行き先へのリンクになる
    (軽量ページ専用。理由は `render_status_card_html` の docstring を参照)。

    `group_extras` は `{グループのキー: HTML}`。そのグループのカードの直後に差し込む
    (ホームの「室温」の直下に温湿度ヒートマップを置くため)。

    `show_group_titles=False` はグループ見出しを出さない(ページ自身の見出しが
    グループ名と同じで、同じ見出しが2つ並んでしまうサブページ用。表示だけの違い)。
    """
    blocks = []
    for group_key, group_cards_ in group_cards(cards):
        label = CARD_GROUP_LABELS.get(group_key or "")
        if label and show_group_titles:
            blocks.append(f'<h2 class="group-title">{html.escape(label)}</h2>')
        # 1枚だけのグループは、カードが行いっぱいに伸びないよう目印を付ける
        # (理由は `.status-grid-solo` のCSSコメントを参照)。
        solo = " status-grid-solo" if len(group_cards_) == 1 else ""
        cards_html = "".join(
            render_status_card_html(
                card.title,
                card.value,
                card.theme,
                value_is_html=card.value_is_html,
                href=None if dashboard_path is None else card_detail_href(card, dashboard_path),
                sub=card.sub,
                new_tab=card.new_tab,
            )
            for card in group_cards_
        )
        blocks.append(f'<div class="status-grid{solo}">{cards_html}</div>')
        if group_extras and group_key in group_extras:
            blocks.append(group_extras[group_key])
    return "".join(blocks)


# === ホームの並び(見回り帳) ===
# 高砂(実家)を先頭にするのは、見守りのカードの並び(`build_status_cards`)と同じ。
_HOME_PLACES: tuple[str, ...] = ("高砂", "伊丹", "長岡京")


def _home_time_html(seen_at: str | None) -> str:
    """左端の時刻。今日でなければ「昨日 / 14:06」の2段にする。無ければ空欄(列の幅は残す)。"""
    day, _, clock = (seen_at or "").rpartition(" ")
    small = f"<small>{html.escape(day)}</small>" if day else ""
    return f'<span class="home-time">{small}{html.escape(clock)}</span>'


def _home_note_html(card: StatusCard) -> str:
    return f' <span class="home-note">{html.escape(card.note)}</span>' if card.note else ""


def _home_value_html(card: StatusCard) -> str:
    value = card.value if card.value_is_html else html.escape(card.value)
    return f'<span class="home-value">{status_mark_html(card.theme)}{value}</span>{_home_note_html(card)}'


def _home_climate_html(card: StatusCard) -> str:
    """温度と湿度。正常の印は付けない(並んだ数字を読みやすくするため)。"""
    temp, _, humidity = card.value.partition(" / ")
    mark = "" if card.theme == "theme-green" else status_mark_html(card.theme)
    return (
        f'<span class="home-climate"><span class="home-value home-temp">{mark}{html.escape(temp)}</span>'
        f"{html.escape(humidity)}{_home_note_html(card)}</span>"
    )


def _home_link(card: StatusCard, inner: str, dashboard_path: str, extra_class: str) -> str:
    open_tag, close_tag = _card_tags(
        card.title, card.value, card.theme, href=card_detail_href(card, dashboard_path),
        new_tab=card.new_tab, value_is_html=card.value_is_html, extra_class=extra_class,
    )
    return f"{open_tag}{inner}{close_tag}"


def _home_house_html(place: str, cards: list[StatusCard], dashboard_path: str) -> str:
    """家1軒ぶん。1行目に様子と室温、別の部屋の温度計があればその下に1行ずつ。"""
    state = next((c for c in cards if c.group == "watch"), None)
    main = next((c for c in cards if c.group == "climate" and not c.room), None)
    rows = []
    if state is not None:
        inner = (
            f'{_home_time_html(state.seen_at)}<span><span class="home-name">{html.escape(state.title)}</span>'
            f"{_home_value_html(state)}</span>"
        )
        rows.append(_home_link(state, inner, dashboard_path, " home-row" + ("" if main else " home-wide")))
    if main is not None:
        hidden = '<span class="visually-hidden">室温</span>'
        if state is not None:
            rows.append(_home_link(main, hidden + _home_climate_html(main), dashboard_path, ""))
        else:
            inner = (
                f'{_home_time_html(None)}<span class="home-name">{html.escape(place)}</span>'
                f"{hidden}{_home_climate_html(main)}"
            )
            rows.append(_home_link(main, inner, dashboard_path, " home-row home-wide"))
    for card in cards:
        if card.group == "climate" and card.room:
            inner = f'{_home_time_html(None)}<span class="home-name">{html.escape(card.room)}</span>{_home_climate_html(card)}'
            rows.append(_home_link(card, inner, dashboard_path, " home-wide home-room"))
    return f'<div class="home-house">{"".join(rows)}</div>'


def render_home_body_html(cards, *, dashboard_path: str) -> str:
    """ホームの本体。家ごと(様子と室温)→ 駐車場・カメラ → システム・サービスの順に並べる。

    以前は「見守り」と「室温」が別の並びで、1つの家の様子を知るのに2か所を見る必要があり、
    同じ大きさのカードが13枚並んで大事さの差も見えなかった。判定・リンク先はカードのまま変えない。
    """
    places = list(_HOME_PLACES)
    places += [c.place for c in cards if c.place and c.place not in places]
    houses = []
    for place in dict.fromkeys(places):
        members = [c for c in cards if c.place == place]
        if members:
            houses.append(_home_house_html(place, members, dashboard_path))
    others = "".join(
        _home_link(
            c,
            f'{_home_time_html(c.seen_at)}<span><span class="home-name">{html.escape(c.title)}</span>{_home_value_html(c)}</span>',
            dashboard_path, " home-row",
        )
        for c in cards if not c.place and c.group != "service"
    )
    services = "".join(
        _home_link(
            c,
            f'<span class="home-name">{html.escape(c.title)}</span>'
            f'<span class="home-value">{status_mark_html(c.theme)}{html.escape(c.value)}'
            + ('<span class="external-mark" aria-hidden="true">↗</span>' if c.new_tab else "")
            + "</span>",
            dashboard_path, "",
        )
        for c in cards if c.group == "service"
    )
    others_html = f'<h2 class="visually-hidden">駐車場・カメラ</h2>{others}' if others else ""
    services_html = (
        f'<h2 class="visually-hidden">{html.escape(CARD_GROUP_LABELS["service"])}</h2>'
        f'<div class="home-services">{services}</div>'
    ) if services else ""
    return (
        '<div class="home-body">'
        f'<div><h2 class="visually-hidden">家の様子</h2>{"".join(houses)}</div>'
        f'<div class="home-others">{others_html}{services_html}</div>'
        "</div>"
    )


# === 各カードの判定 ===
# いずれも副作用を持たない純粋関数。入力(DataFrame・取得済みの値)は呼び出し側が渡す
# (下記の collect_status_cards から。#829 以前は Streamlit 版のキャッシュ付きローダからも)。

def _takasago_activity(df_sensor: pd.DataFrame) -> pd.DataFrame:
    """高砂(実家)で「動きがあった」とみなす行。

    判定(`get_takasago_status`)と補足表示(`describe_takasago`)の両方がここを使う。
    どちらかが別の条件で拾うと、カードの色と「最終検知」の時刻が食い違う。
    """
    if df_sensor.empty or "location" not in df_sensor.columns or "contact_state" not in df_sensor.columns:
        return df_sensor.iloc[0:0]
    return df_sensor[
        (df_sensor["location"] == "高砂") & (df_sensor["contact_state"].isin(["open", "detected"]))
    ]


# 高砂(実家)の判定の基準(分)。最後の動きがこれ未満なら「元気」、次の値未満なら「静か」、それ以上は赤。
# 「見方」ページ(#1230)もこの値から説明を作る。
TAKASAGO_ACTIVE_MIN = 60
TAKASAGO_QUIET_MIN = 180


def _hours_text(minutes: float) -> str:
    """分を「N時間」にする(#1228: 以前は「1h」と「5時間」が混在していた)。"""
    return f"{int(minutes // 60)}時間"


def get_takasago_status(df_sensor: pd.DataFrame, now: datetime) -> tuple[str, str]:
    val = "データなし"
    theme = "theme-gray"

    df_taka = _takasago_activity(df_sensor)
    if not df_taka.empty:
        last_active = df_taka.iloc[0]["timestamp"]
        diff_min = (now - last_active).total_seconds() / 60
        if diff_min < TAKASAGO_ACTIVE_MIN:
            val = f"元気({_hours_text(TAKASAGO_ACTIVE_MIN)}以内)"
            theme = "theme-green"
        elif diff_min < TAKASAGO_QUIET_MIN:
            val = f"静か({_hours_text(TAKASAGO_QUIET_MIN)}以内)"
            theme = "theme-yellow"
        else:
            val = f"{int(diff_min/60)}時間 動きなし"
            theme = "theme-red"
    return val, theme


def _itami_motion(df_sensor: pd.DataFrame) -> pd.DataFrame:
    """伊丹(自宅)の人感センサー由来の検知行(新しい順)。

    高砂側と同じ理由で、判定と補足表示が同じ抽出を共有する。
    """
    required_cols = ["location", "device_type", "movement_state", "contact_state"]
    if df_sensor.empty or not all(col in df_sensor.columns for col in required_cols):
        return df_sensor.iloc[0:0]

    # 1. デバイスタイプの判定: 'Motion' を含むか、または 'Webhook' (SwitchBot) である
    is_motion_device = (
        df_sensor["device_type"].str.contains("Motion", na=False) |
        (df_sensor["device_type"] == "Webhook")
    )

    # 2. 検知ステータスの判定: movement_state または contact_state が 'detected' である
    # (webhook_routerが contact_state に保存してしまう問題への対応)
    is_detected = (
        (df_sensor["movement_state"] == "detected") |
        (df_sensor["contact_state"] == "detected")
    )

    return df_sensor[
        (df_sensor["location"] == "伊丹") &
        is_motion_device &
        is_detected
    ].sort_values("timestamp", ascending=False)


def _itami_contact(df_sensor: pd.DataFrame) -> pd.DataFrame:
    """伊丹(自宅)の開閉センサーが開いた行(新しい順)。人感センサーが無いときの代替。"""
    required_cols = ["location", "contact_state"]
    if df_sensor.empty or not all(col in df_sensor.columns for col in required_cols):
        return df_sensor.iloc[0:0]
    return df_sensor[
        (df_sensor["location"] == "伊丹") & (df_sensor["contact_state"] == "open")
    ].sort_values("timestamp", ascending=False)


# 伊丹(自宅)の判定の基準(分)。人感センサーの最後の検知がこれ未満なら「活動中 (今)」、次の値未満なら
# 「活動中」、それ以上は「静か」。開閉センサーだけのときは `ITAMI_ACTIVE_MIN` 未満で「活動中」。
ITAMI_NOW_MIN = 10
ITAMI_ACTIVE_MIN = 60


def get_itami_status(df_sensor: pd.DataFrame, now: datetime) -> tuple[str, str]:
    """伊丹（自宅）のステータス判定（修正版）"""
    val = "データなし"
    theme = "theme-gray"

    df_motion = _itami_motion(df_sensor)

    if not df_motion.empty:
        diff_m = (now - df_motion.iloc[0]["timestamp"]).total_seconds() / 60
        if diff_m < ITAMI_NOW_MIN:
            val = "活動中 (今)"
            theme = "theme-green"
        elif diff_m < ITAMI_ACTIVE_MIN:
            # 何分前かは補足(最終検知 HH:MM)に出る。値はスマホ幅で1行に収まる長さにする
            # (「活動中 (16分前)」は2行に折れ、隣のカードと高さが揃わなかった)。
            val = "活動中"
            theme = "theme-green"
        else:
            val = f"静か({_hours_text(diff_m)}前)"
            theme = "theme-yellow"
    else:
        # 開閉センサーのロジック
        df_contact = _itami_contact(df_sensor)
        if not df_contact.empty:
            diff_c = (now - df_contact.iloc[0]["timestamp"]).total_seconds() / 60
            if diff_c < ITAMI_ACTIVE_MIN:
                val = "活動中"
                theme = "theme-green"
    return val, theme


# サーバーのメモリ使用率がこれ以上なら「メモリ不足」(赤)。
SERVER_MEMORY_ALERT_PERCENT = 80


def get_server_status(memory: dict[str, float] | None) -> tuple[str, str]:
    """サーバーが正常か。値は家族にも伝わる言葉(正常/メモリ不足)にし、使用率の数字は補足(`describe_server`)に出す。"""
    if memory:
        if memory["percent"] < SERVER_MEMORY_ALERT_PERCENT:
            return "正常", "theme-green"
        return "メモリ不足", "theme-red"
    return "取得できません", "theme-gray"


def get_nas_status_simple(nas_data: pd.Series | None) -> tuple[str, str]:
    if nas_data is None:
        return "データなし", "theme-gray"
    try:
        if nas_data["status_ping"] == "OK":
            return "稼働中", "theme-green"
        else:
            return "応答なし", "theme-red"
    except KeyError:
        return "データ異常", "theme-yellow"


# カメラの動体検知が `device_records` に入るときの `device_type`
# (`monitors/camera_monitor.py` が ONVIF のイベントを受けて書く)。
CAMERA_DEVICE_TYPE = "ONVIF_CAMERA"

# 駐車場カメラの `config.CAMERAS` 上の `id`(`device_records.device_id` に
# `monitors/camera_monitor.py` が書き込む値と同じ)。
#
# 以前は表示名(`name`)の完全一致(`friendly_name == "駐車場"`)で判定していたが、
# `name` は運用者がdevices.jsonで自由に付ける文字列(実際には「駐車場カメラ」)で
# あり、`name` を変えるたびに一致しなくなって静かに「データなし」に壊れる
# (エラーにならないので気づけない)。`id` は変更されにくいため、`id` で照合する。
#
# #829: 以前は「車(伊丹)」カードを car_records(action='LEAVE'/'ARRIVE')テーブルから
# 判定していたが、このテーブルへ書き込む経路がリポジトリ内のどこにも存在せず
# (car_recordsは常に空)、恒常的に「在宅」を返し続ける死んだ機能だった。
# 駐車場カメラは既に動体検知イベントを`device_records`へ記録しているため、
# これを流用する。ただし動体検知は人の往来も拾うため「車が今あるかどうか」を
# 断定はできず、あくまで「駐車場での最後の動き」という情報として扱う
# (get_camera_status と同じ理由で常に情報色(青)/グレーにし、誤って外出/在宅を
# 断定しない)。
PARKING_CAMERA_ID = "VIGI_C540_Parking"


def _camera_motion(df_sensor: pd.DataFrame) -> pd.DataFrame:
    """カメラが動きを捉えた行(新しい順)。

    判定(`get_camera_status`)と補足表示(`describe_camera`)が同じ抽出を共有する。
    """
    required_cols = ["device_type", "movement_state"]
    if df_sensor.empty or not all(col in df_sensor.columns for col in required_cols):
        return df_sensor.iloc[0:0]
    return df_sensor[
        (df_sensor["device_type"] == CAMERA_DEVICE_TYPE) &
        (df_sensor["movement_state"] == "ON")
    ].sort_values("timestamp", ascending=False)


def get_camera_status(
    df_sensor: pd.DataFrame, now: datetime, recording: list[dict[str, Any]] | None = None
) -> tuple[str, str]:
    """カメラが録画できているか(分かるとき)。分からないときは、最後に動きを捉えたのはいつか。

    `recording` は `recording_status_service.camera_recording_states()` の結果(カメラごとの
    `{"name", "state"}`。`state` は `ok`/`stalled`/`missing`)。渡されたときは録画の状態を値にする:
    1台でも止まっていれば赤(どのカメラか)、全台録画できていれば緑。カメラの故障・接続断は
    動体検知の有無からは分からない(「24時間 検知なし」は静かな日と区別できない)ため、
    録画ファイルの新しさを正とする。

    `recording` が None(NAS未マウントで判定できない・取得失敗)のときは従来どおり最後の動体検知を出す。
    **このときの色は常に情報色(青)かグレーにする**。家族が出入りすれば毎日検知するため、
    赤・黄にするとホームの「確認が必要です」が毎回埋まって意味を失う。
    """
    if recording:
        stopped = [r for r in recording if r.get("state") != "ok"]
        if len(stopped) == 1:
            return f"{stopped[0]['name']} 録画停止", "theme-red"
        if stopped:
            return f"{len(stopped)}台 録画停止", "theme-red"
        if len(recording) == 1:
            return "録画中", "theme-green"
        return f"{len(recording)}台とも録画中", "theme-green"

    df_cam = _camera_motion(df_sensor)
    if df_cam.empty:
        return "データなし", "theme-gray"

    diff_m = (now - df_cam.iloc[0]["timestamp"]).total_seconds() / 60
    if diff_m < 10:
        return "いま動きあり", "theme-blue"
    if diff_m < 60:
        return f"{int(diff_m)}分前に検知", "theme-blue"
    if diff_m < 24 * 60:
        return f"{int(diff_m / 60)}時間前に検知", "theme-blue"
    return "24時間 検知なし", "theme-gray"


def _parking_camera_motion(df_sensor: pd.DataFrame) -> pd.DataFrame:
    """駐車場カメラの動体検知行(新しい順)。`get_parking_status`/`describe_parking`が共有する。"""
    df_cam = _camera_motion(df_sensor)
    if df_cam.empty or "device_id" not in df_cam.columns:
        return df_cam.iloc[0:0]
    return df_cam[df_cam["device_id"] == PARKING_CAMERA_ID]


def get_parking_status(df_sensor: pd.DataFrame, now: datetime) -> tuple[str, str]:
    """駐車場カメラが最後に動きを捉えたのはいつか(`get_camera_status`と同じ考え方)。

    人の往来も拾うため「在宅/外出中」を断定できない。常に情報色(青)かグレーにする。
    """
    df_park = _parking_camera_motion(df_sensor)
    if df_park.empty:
        return "データなし", "theme-gray"

    diff_m = (now - df_park.iloc[0]["timestamp"]).total_seconds() / 60
    if diff_m < 10:
        return "いま動きあり", "theme-blue"
    if diff_m < 60:
        return f"{int(diff_m)}分前に検知", "theme-blue"
    if diff_m < 24 * 60:
        return f"{int(diff_m / 60)}時間前に検知", "theme-blue"
    return "24時間 検知なし", "theme-gray"


# #1117: 駐車場カメラの録画から判定した自家用車の在否(`parking_record_service.get_car_summary`)。
# 判定は10分ごとに書き終わった録画を解析して積み上がる(`monitors/parking_occupancy_monitor.py`)
# ので、最新の判定は録画の長さ(10分)+解析の間隔(10分)ぶん遅れる。それより十分古ければ
# 判定が止まっている(NAS・録画・定期実行のどれかが止まった)とみなす。
CAR_STATE_STALE_MINUTES = 45


def _car_is_stale(car: "parking_record_service.CarSummary", now: datetime) -> bool:
    """在否判定が止まっているか(最後の観測が `CAR_STATE_STALE_MINUTES` より古い・観測が無い)。

    ホームの「駐車場」カードと、システムページの「各機能の最終データ更新時刻」(#1182)が共有する。
    """
    last = car.last_observed_at
    return last is None or (now.replace(tzinfo=None) - last).total_seconds() / 60 > CAR_STATE_STALE_MINUTES


car_is_stale = _car_is_stale  # #1182: ページ組み立て側(dashboard_page_service)から呼ぶ公開名


def get_car_status(car: "parking_record_service.CarSummary | None", now: datetime) -> tuple[str, str] | None:
    """車があるか(駐車中/外出中)。判定のデータが無ければ None(呼び出し元は動体検知の表示に戻す)。

    駐車中・外出中はどちらもふだんの状態なので、赤にはしない(ホームの「確認が必要です」に
    数えない)。判定が止まっているときは黄(#1227: 以前は灰で、ただの「判定できません」と見分けられなかった)、
    判定できないときはグレー。
    """
    if car is None:
        return None
    if _car_is_stale(car, now):
        return "判定が止まっています", "theme-yellow"
    if car.state == parking_occupancy.STATE_PRESENT:
        return "駐車中", "theme-green"
    if car.state == parking_occupancy.STATE_ABSENT:
        return "外出中", "theme-blue"
    return "判定できません", "theme-gray"


def describe_car(car: "parking_record_service.CarSummary | None", now: datetime) -> str | None:
    """いつからその状態か(帰宅・出発の時刻)と、今日の外出回数。判定が止まっていれば最後の判定の時刻。"""
    if car is None:
        return None
    naive_now = now.replace(tzinfo=None)
    if _car_is_stale(car, now):
        at = _format_moment(car.last_observed_at, naive_now)
        return None if at is None else f"最終判定 {at}"
    parts = []
    at = _format_moment(car.since, naive_now)
    if at is not None and car.state == parking_occupancy.STATE_PRESENT:
        parts.append(f"{at} に帰宅")
    elif at is not None and car.state == parking_occupancy.STATE_ABSENT:
        parts.append(f"{at} に出発")
    if car.trips_today:
        parts.append(f"今日 {car.trips_today}回外出")
    return "・".join(parts) or None


# === 補足表示(カードの値の下に小さく出す) ===
# 「いまの値」だけでは高いのか低いのか・普段どおりなのかが判断できないカードに、
# 比べる相手(前回いつ・先月の同じ時点・最終検知時刻)を添える。
# 判定に使う行の抽出は上の `_*_activity` / `_*_rows` を共有するので、カードの色と
# ここに出す時刻が食い違うことはない。


def _format_moment(moment, now: datetime) -> str | None:
    """`09:40` / `昨日 18:40` / `9/18 18:40` のいずれかにする。"""
    if moment is None or pd.isna(moment):
        return None
    moment = pd.Timestamp(moment)
    day_diff = (now.date() - moment.date()).days
    if day_diff == 0:
        return moment.strftime("%H:%M")
    if day_diff == 1:
        return moment.strftime("昨日 %H:%M")
    return f"{moment.month}/{moment.day} {moment.strftime('%H:%M')}"


def _latest_timestamp(df: pd.DataFrame):
    """新しい順に並んでいる前提の DataFrame から先頭の時刻を取る。"""
    if df.empty or "timestamp" not in df.columns:
        return None
    return df.iloc[0]["timestamp"]


def takasago_seen_at(df_sensor: pd.DataFrame, now: datetime) -> str | None:
    return _format_moment(_latest_timestamp(_takasago_activity(df_sensor)), now)


def describe_takasago(df_sensor: pd.DataFrame, now: datetime) -> str | None:
    at = takasago_seen_at(df_sensor, now)
    return None if at is None else f"最終検知 {at}"


def itami_seen_at(df_sensor: pd.DataFrame, now: datetime) -> str | None:
    # 判定と同じ優先順位(人感センサーがあればそれ、無ければ開閉センサー)。
    df = _itami_motion(df_sensor)
    if df.empty:
        df = _itami_contact(df_sensor)
    return _format_moment(_latest_timestamp(df), now)


def describe_itami(df_sensor: pd.DataFrame, now: datetime) -> str | None:
    at = itami_seen_at(df_sensor, now)
    return None if at is None else f"最終検知 {at}"


def describe_parking(df_sensor: pd.DataFrame, now: datetime) -> str | None:
    at = _format_moment(latest_parking_motion_at(df_sensor), now)
    return None if at is None else f"最終検知 {at}"


def latest_parking_motion_at(df_sensor: pd.DataFrame):
    """駐車場カメラが最後に動きを捉えた時刻(無ければ None)。

    システムページ(`services/dashboard_page_service.py`)の鮮度一覧が、カード判定と
    同じ抽出(`_parking_camera_motion`)を使うための公開ラッパー。
    """
    return _latest_timestamp(_parking_camera_motion(df_sensor))


def camera_motion_log(df_sensor: pd.DataFrame) -> pd.DataFrame:
    """見守りページの防犯ログに出す、カメラが動きを捉えた行(新しい順)。

    以前は`security_logs`テーブルを読んでいたが、このテーブルへ書き込むコードが
    リポジトリ内のどこにも存在せず(camera_monitor.pyが動体検知を記録するのは
    `device_records`のみ)、防犯ログは常に「表示できるデータがありません」の
    ままだった。カード側の判定(`get_camera_status`)と同じ抽出(`_camera_motion`)を
    正のデータとして使う。
    """
    return _camera_motion(df_sensor)


def describe_camera(
    df_sensor: pd.DataFrame, now: datetime, recording: list[dict[str, Any]] | None = None
) -> str | None:
    """どのカメラが捉えたのか。値の「5分前に検知」だけでは場所が分からない。

    `recording`(`get_camera_status` と同じ)で止まっているカメラがあるときは、いつから止まっているか
    (最新の録画の開始時刻)を優先して出す。全台録画中のときは「最終検知 …」として動体検知を添える。
    """
    if recording:
        stopped = [r for r in recording if r.get("state") != "ok"]
        if stopped:
            latest = stopped[0].get("latest")
            at = _format_moment(latest.replace(tzinfo=None) if latest is not None else None, now.replace(tzinfo=None))
            return "今日・昨日の録画がありません" if at is None else f"最新の録画 {at}"
    df_cam = _camera_motion(df_sensor)
    at = _format_moment(_latest_timestamp(df_cam), now)
    if at is None:
        return None
    prefix = "最終検知 " if recording else ""
    if "friendly_name" not in df_cam.columns:
        return f"{prefix}{at}"
    name = df_cam.iloc[0]["friendly_name"]
    return f"{prefix}{at}" if pd.isna(name) else f"{prefix}{name} {at}"


def camera_home_note(
    df_sensor: pd.DataFrame, now: datetime, recording: list[dict[str, Any]] | None = None
) -> tuple[str | None, str | None]:
    """ホームのカメラの行の(時刻, 添える言葉)。録画が止まっていれば最新の録画、そうでなければ動きを捉えたカメラ名。"""
    if recording and any(r.get("state") != "ok" for r in recording):
        return None, describe_camera(df_sensor, now, recording)
    df_cam = _camera_motion(df_sensor)
    at = _format_moment(_latest_timestamp(df_cam), now)
    if at is None or "friendly_name" not in df_cam.columns or pd.isna(df_cam.iloc[0]["friendly_name"]):
        return at, None
    return at, f'{df_cam.iloc[0]["friendly_name"]}に動き'


def car_home_note(car: "parking_record_service.CarSummary", now: datetime) -> tuple[str | None, str | None]:
    """ホームの駐車場の行の(時刻, 添える言葉)。時刻はその状態になった時刻、判定が止まっていれば最後の判定。"""
    naive_now = now.replace(tzinfo=None)
    if _car_is_stale(car, now):
        return _format_moment(car.last_observed_at, naive_now), "最終判定の時刻"
    trips = f"今日 {car.trips_today}回外出" if car.trips_today else None
    return _format_moment(car.since, naive_now), trips


def get_cost_status(monthly_cost: int | None) -> tuple[str, str]:
    """今月の電気代。取得に失敗したとき(None)は「0 円」と区別できるよう灰色の「取得できません」にする。"""
    if monthly_cost is None:
        return "取得できません", "theme-gray"
    return f"{monthly_cost:,}円", "theme-blue"  # #1228: 金額は全ページ「数字+円」(空白なし)


def describe_cost(monthly_cost: int | None, last_month_cost: int | None) -> str | None:
    """先月の同じ時点と比べる。比較対象が無い(初月・取得失敗)ときは出さない。"""
    if monthly_cost is None or not last_month_cost:
        return None
    diff = monthly_cost - last_month_cost
    sign = "+" if diff > 0 else ""
    return f"先月同日 {last_month_cost:,}円 ({sign}{diff:,})"


def describe_server(disk: dict[str, float] | None, memory: dict[str, float] | None = None) -> str | None:
    """メモリ・ディスクの使用率(取れたものだけ)。値は「正常/メモリ不足」なので数字はここに出す。"""
    parts = []
    if memory and "percent" in memory:
        parts.append(f"メモリ {int(memory['percent'])}%")
    if disk and "percent" in disk:
        parts.append(f"ディスク {int(disk['percent'])}%")
    return "・".join(parts) or None


def describe_nas(nas_data: pd.Series | None) -> str | None:
    if nas_data is None:
        return None
    try:
        free_gb = nas_data["free_gb"]
    except KeyError:
        return None
    if free_gb is None or pd.isna(free_gb):
        return None
    return f"空き {int(free_gb):,}GB"


def _climate_rows(df_sensor: pd.DataFrame, location: str) -> pd.DataFrame:
    """拠点の温湿度の記録(新しい順)。判定(`get_climate_status`)と補足(`describe_climate`)が共有する。

    材料はカードの他の判定と同じ `df_sensor`(`load_sensor_data` の新しい順の結合結果。
    `switchbot_meter_logs` の行は `temperature_celsius`/`humidity_percent` を持つ)。専用の
    クエリ・キャッシュは持たない。件数上限(`MOBILE_SENSOR_ROW_LIMIT`)の外に出るほど古い
    記録は「データなし」になるが、その頃には `CLIMATE_MAX_AGE_MIN` も超えている想定。
    同じ拠点に複数の機器があるときは、どれでも一番新しい記録を使う(別の部屋の機器は
    devices.json の `room` で別の拠点になるので、ここには来ない)。
    """
    required = {"timestamp", "device_id", "device_name", "temperature_celsius"}
    if df_sensor.empty or not required.issubset(df_sensor.columns):
        return df_sensor.iloc[0:0]
    df = df_sensor[df_sensor["temperature_celsius"].notna()]
    if df.empty:
        return df
    # 拠点の判定は機器ごとに1回だけ(5分おきの記録で同じ機器の行が大量に並ぶため)
    pairs = df[["device_id", "device_name"]].drop_duplicates()
    locations = {
        (i, n): climate_location(i, n) for i, n in zip(pairs["device_id"], pairs["device_name"])
    }
    keep = [locations[(i, n)] == location for i, n in zip(df["device_id"], df["device_name"])]
    return df[keep].sort_values("timestamp", ascending=False)


def _climate_latest(df_sensor: pd.DataFrame, location: str, now: datetime) -> tuple[pd.Series, float] | None:
    """拠点の最新の記録と、その経過分数。`CLIMATE_MAX_AGE_MIN` より古い・無いときは None。"""
    rows = _climate_rows(df_sensor, location)
    if rows.empty:
        return None
    latest = rows.iloc[0]
    age_min = (now - latest["timestamp"]).total_seconds() / 60
    if age_min > CLIMATE_MAX_AGE_MIN:
        return None
    return latest, age_min


def _valid_humidity(value: Any) -> float | None:
    """湿度。取れなかったときは0.0%で保存される(`switchbot_power_monitor`・`nature_remo_monitor`)ため、
    0以下は欠損とみなす(`analysis_service.load_hourly_climate` と同じ規則)。"""
    if value is None or pd.isna(value) or float(value) <= 0:
        return None
    return float(value)


def get_climate_status(df_sensor: pd.DataFrame, location: str, now: datetime) -> tuple[str, str]:
    """拠点の今の温度・湿度(例: `19.3℃ / 43%`)と色。

    - 記録が無い・`CLIMATE_MAX_AGE_MIN`(24時間)より古い → `データなし`(灰色)
    - `CLIMATE_STALE_MIN`(30分)より古い → 値は出すが黄(補足で「更新が止まっています」。#1227: ただの
      「データなし」(灰)と見分けられるようにした)
    - それ以外は温度で色分け: 30℃以上=赤、15℃未満=黄(#1227: 以前は青。青は良し悪しのない「お知らせ」に
      統一した)、その間=緑。暑い・寒いは補足にも文字で出す(`describe_climate`)
    - 湿度が欠損(0以下)なら `--%`(前の記録の湿度は混ぜない。何分前の値かがずれるため)
    """
    found = _climate_latest(df_sensor, location, now)
    if found is None:
        return "データなし", "theme-gray"
    latest, age_min = found
    temp = float(latest["temperature_celsius"])
    humidity = _valid_humidity(latest.get("humidity_percent"))
    value = f"{temp:.1f}℃ / " + ("--%" if humidity is None else f"{humidity:.0f}%")
    if age_min > CLIMATE_STALE_MIN:
        return value, "theme-yellow"
    if temp >= CLIMATE_HOT_C:
        return value, "theme-red"
    if temp < CLIMATE_COLD_C:
        return value, "theme-yellow"
    return value, "theme-green"


def describe_climate(df_sensor: pd.DataFrame, location: str, now: datetime) -> str | None:
    """何分前の値か。古いときは「更新が止まっています」、暑い・寒い・乾燥しているときはそれを添える
    (#1227: 色だけでなく文字でも分かるように)。"""
    found = _climate_latest(df_sensor, location, now)
    if found is None:
        return None
    latest, age_min = found
    at = format_relative_time(latest["timestamp"], now)
    if age_min > CLIMATE_STALE_MIN:
        return f"{at}の値(更新が止まっています)"
    notes = []
    temp = float(latest["temperature_celsius"])
    if temp >= CLIMATE_HOT_C:
        notes.append("暑い")
    elif temp < CLIMATE_COLD_C:
        notes.append("寒い")
    humidity = _valid_humidity(latest.get("humidity_percent"))
    if humidity is not None and humidity < CLIMATE_DRY_PCT:
        notes.append("乾燥")
    return "・".join([at, *notes])


def climate_note(df_sensor: pd.DataFrame, location: str, now: datetime) -> str | None:
    """ホームの温度に添える言葉。`describe_climate` から、更新が続いているときの「N分前」を除いたもの。"""
    found = _climate_latest(df_sensor, location, now)
    text = describe_climate(df_sensor, location, now)
    if found is None or text is None or found[1] > CLIMATE_STALE_MIN:
        return text
    return "・".join(text.split("・")[1:]) or None


def build_climate_cards(df_sensor: pd.DataFrame, now: datetime) -> list[StatusCard]:
    """拠点別の温湿度カード(`CLIMATE_SITES` の順)。タップすると「くらし」ページのヒートマップでその拠点を開く。"""
    return [
        StatusCard(
            title,
            *get_climate_status(df_sensor, name, now),
            tab="life",
            group="climate",
            sub=describe_climate(df_sensor, name, now),
            anchor=f"?hm_loc={key}&hm_metric=temp#climate-heatmap",
            place=name.partition("(")[0],
            room=name.partition("(")[2].rstrip(")") or None,
            note=climate_note(df_sensor, name, now),
        )
        for name, key, title in CLIMATE_SITES
    ]


def build_status_cards(
    now: datetime,
    df_sensor: pd.DataFrame,
    nas_data: pd.Series | None,
    memory: dict[str, float] | None,
    monthly_cost: int | None,
    last_month_cost: int | None = None,
    disk: dict[str, float] | None = None,
    recording: list[dict[str, Any]] | None = None,
    car: "parking_record_service.CarSummary | None" = None,
) -> list[StatusCard]:
    """渡された材料から、並べる順にカードを組み立てる(取得は行わない)。

    並び順は「スマホで上から見たい順」= 利用頻度で決めてある(`CARD_GROUPS`)。
    見守り(実家・自宅・駐車場・カメラ)→ 室温(伊丹・伊丹のWIC・高砂・長岡京)→ くらし → システムの順で、
    毎回は見ないシステム系が最後に来る。順番を変えるとどの位置に何があるかの
    記憶が無効になるので、変えるときは(#829でStreamlit側は廃止済みのため)
    ここが唯一の定義元であることを保ったまま変えること。

    `last_month_cost`・`disk` は補足表示(`sub`)にだけ使う。渡さなければ補足が
    出ないだけで、カードの値と色は変わらない。

    `monthly_cost` が None(取得失敗)なら電気代カードは灰色の「取得できません」になる。
    `recording`(カメラごとの録画の状態)を渡すと「カメラ」カードが録画の状態を示す
    (`get_camera_status` を参照。None なら従来どおり最後の動体検知)。
    `car`(駐車場の在否判定。#1117)を渡すと「駐車場」カードが駐車中/外出中を示す
    (`get_car_status` を参照。None なら従来どおり駐車場カメラの最後の動体検知)。
    """
    taka_val, taka_theme = get_takasago_status(df_sensor, now)
    itami_val, itami_theme = get_itami_status(df_sensor, now)
    car_status = get_car_status(car, now)
    if car_status is not None:
        (parking_val, parking_theme), parking_sub = car_status, describe_car(car, now)
        parking_seen, parking_note = car_home_note(car, now)
    else:
        (parking_val, parking_theme), parking_sub = get_parking_status(df_sensor, now), describe_parking(df_sensor, now)
        parking_seen, parking_note = _format_moment(latest_parking_motion_at(df_sensor), now), None
    camera_seen, camera_note = camera_home_note(df_sensor, now, recording)
    camera_val, camera_theme = get_camera_status(df_sensor, now, recording)
    cost_val, cost_theme = get_cost_status(monthly_cost)
    server_val, server_theme = get_server_status(memory)
    nas_val, nas_theme = get_nas_status_simple(nas_data)

    # `tab` は「このカードの詳細が載っているページ」。カード自体をリンクにする
    # (異常に気づいてから詳細を開くまでを1タップにする)。`anchor` はそのページの下の
    # 詳細画面(`/watch/takasago` 等)を指す。以前は同じページ内の見出し(`#takasago-log`)へ
    # 飛ばしていたが、見守り・システムのページを「カード → タップで詳細画面」の構成に変え、
    # スマホで下までスクロールしなくても済むようにした。
    return [
        StatusCard("高砂 (実家)", taka_val, taka_theme, tab="watch", group="watch",
                   sub=describe_takasago(df_sensor, now), anchor="/takasago",
                   place="高砂", seen_at=takasago_seen_at(df_sensor, now)),
        StatusCard("伊丹 (自宅)", itami_val, itami_theme, tab="watch", group="watch",
                   sub=describe_itami(df_sensor, now), anchor="/itami",
                   place="伊丹", seen_at=itami_seen_at(df_sensor, now)),
        StatusCard("駐車場", parking_val, parking_theme, tab="watch", group="watch",
                   sub=parking_sub,
                   anchor=f"/live?camera={PARKING_CAMERA_ID}",
                   seen_at=parking_seen, note=parking_note),
        StatusCard("カメラ", camera_val, camera_theme, tab="watch", group="watch",
                   sub=describe_camera(df_sensor, now, recording), anchor="/live",
                   seen_at=camera_seen, note=camera_note),
        *build_climate_cards(df_sensor, now),
        # 電気代の詳細は「電気」ページ(`/power`)。先頭に今月のまとめがある。
        StatusCard("今月の電気代", cost_val, cost_theme, tab="power", group="life",
                   sub=describe_cost(monthly_cost, last_month_cost)),
        StatusCard("サーバー", server_val, server_theme, tab="sys", group="sys",
                   sub=describe_server(disk, memory), anchor="/server"),
        StatusCard("NAS", nas_val, nas_theme, tab="sys", group="sys",
                   sub=describe_nas(nas_data), anchor="/nas"),
    ]



def get_app_tile_status(healthy: bool | str | None) -> tuple[str, str]:
    """外部アプリ(ファミクエ・あさノート・よるノート)のタイルの値と色。None はまだ確認中(灰色)、
    `LINK_UNREACHABLE`(接続できない・時間切れ)は「確認できません」(灰色。#1240)。"""
    if healthy is None:
        return "確認中", "theme-gray"
    if healthy == LINK_UNREACHABLE:
        return "確認できません", "theme-gray"
    if healthy:
        return "稼働中", "theme-green"
    return "停止中", "theme-red"


def build_service_cards(
    cards,
    *,
    link_health: dict[str, bool | str | None] | None,
    quest_path: str,
    asa_note_url: str,
    yoru_note_url: str | None = None,
) -> list[StatusCard]:
    """ホームの「システム・サービス」タイル(サーバー・NAS・ファミクエ・あさノート・よるノート)。

    スマホでホームを開いたとき、家の様子と一緒にシステムとアプリが動いているかを一目で分かるように
    する(以前はサーバー・NASのカードがページの下の方、アプリは「よく使うリンク」として最後にあった)。
    サーバー・NASは `build_status_cards` のカードと同じ判定を流用し(2か所で判定が食い違わないように)、
    行き先はシステムページの詳細画面。アプリのタイルはそのアプリを新しいタブで開く。

    #1233: 以前は「録画」タイルもここにあったが、見守りの「カメラ」カードと同じ内容(録画の
    状態・行き先 `/watch/live`)を2回出していたのでやめた。カメラのカードは止まったカメラの名前と
    最新の録画の時刻を出せ、赤になるとホームのサマリーにも出る。サーバー・NASのタイルはカードと同じ判定
    なのでタイルとしては数えないが、アプリのタイルの「停止中」は数える(#1246)。
    """
    by_title = {card.title: card for card in cards}
    tiles: list[StatusCard] = []
    for title in ("サーバー", "NAS"):
        card = by_title.get(title)
        if card is not None:
            tiles.append(card._replace(group="service"))
    health = link_health or {}
    apps = [("ファミクエ", quest_path, "quest"), ("あさノート", asa_note_url, "asa_note")]
    if yoru_note_url:
        apps.append(("よるノート", yoru_note_url, "yoru_note"))
    for title, url, key in apps:
        val, theme = get_app_tile_status(health.get(key))
        tiles.append(StatusCard(title, val, theme, href=url, group="service", new_tab=True))
    return tiles

# === 軽量ページ用の取得(TTLキャッシュ付き) ===
# `unified_server` は Streamlit を使わないため(#829)、`@st.cache_data` の代わりに
# 同じTTLの小さなメモを自前で持つ。読み取り専用なので、並行制御の前提
# (CLAUDE.md「単一プロセス前提」)には触れない。

_cache_lock = threading.Lock()
_cache: dict[str, tuple[float, Any]] = {}

# --- 裏での取得(ホームの表示を待たせないため) ---
# ホームはスマートフォンのホーム画面から開かれることが多く、開いてから最初の描画までの間は
# 起動画面(マニフェストのアイコン+背景色)が出続ける。以前は材料(DB・外部リンクの稼働チェック・
# NASの一覧)を1つずつ順番に取っており、キャッシュが切れた状態(=しばらく開いていなかったとき)では
# 外部サイトやNASの待ちが足し算になって、起動画面が10秒以上続くことがあった。
# そこで、ホームの組み立ては `render_within_budget()` で次の2段にする:
#   1. 必要な材料の取得をすべて裏で同時に始める(このとき組み立て結果は捨てる)
#   2. 最大 `HOME_RENDER_BUDGET_SEC` 秒だけ待ってから、そろった材料で組み立てる
# DB由来の材料(`optional=False`)は2段目で必ず取り終わるまで待つ(古い家の状態を見せないため)。
# 待たないのは外部サイト・NASのように応答が保証されない材料(`optional=True`・`cached_with_timeout`)
# だけで、間に合わなければ直近の値(`STALE_SERVE_MAX_SEC` 以内のもの)か None を使い、
# ページ側が数秒後に取り直す(`RenderBudget.pending`)。
# 同じキーの取得は同時に1本しか走らせない(single-flight)。固まった取得が溜まってスレッドを
# 食い潰すことも、要求のたびに同じ待ちを繰り返すことも無くす。
HOME_RENDER_BUDGET_SEC = 1.0
STALE_SERVE_MAX_SEC = 15 * 60
_refresh_pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="dash-refresh")
# key -> (Future, 開始時刻(monotonic), 識別子)。識別子は clear_status_cache() 後に
# 古い取得の結果を書き戻さないためのもの。
_inflight: dict[str, tuple[Future, float, object]] = {}


class RenderBudget:
    """`render_within_budget()` の1回分の状態。`prefetch` 中は取得を始めるだけで待たない。"""

    def __init__(self, deadline: float, *, prefetch: bool):
        self.deadline = deadline
        self.prefetch = prefetch
        self.futures: set[Future] = set()
        # 間に合わず古い値(または None)で組み立てた材料があったか。ページはこれを見て早めに取り直す。
        self.pending = False


_render_budget: contextvars.ContextVar[RenderBudget | None] = contextvars.ContextVar(
    "dashboard_render_budget", default=None
)


def _fresh_or_stale(key: str, ttl: float) -> tuple[bool, tuple[float, Any] | None]:
    """(TTL内か, キャッシュの (時刻, 値) か None)。"""
    with _cache_lock:
        cached = _cache.get(key)
    return (cached is not None and time.monotonic() - cached[0] < ttl), cached


def _start_refresh(key: str, loader: Callable[[], Any], pool: ThreadPoolExecutor) -> tuple[Future, float]:
    """`loader` を `pool` で裏で実行する(同じキーが実行中ならそれを返す)。

    Future の結果は `(成功したか, 値)`。成功時だけキャッシュへ書く(失敗はキャッシュしない。`_cached` と同じ)。
    """
    with _cache_lock:
        running = _inflight.get(key)
        if running is not None:
            return running[0], running[1]
        token = object()

        def job() -> tuple[bool, Any]:
            ok, value = False, None
            try:
                value = loader()
                ok = True
            except Exception as e:  # noqa: BLE001 (1枚のカードの取得失敗でページ全体を落とさない)
                logger.warning(f"{key} の取得に失敗しました: {e}")
            with _cache_lock:
                current = _inflight.get(key)
                if current is not None and current[2] is token:
                    del _inflight[key]
                    if ok:
                        _cache[key] = (time.monotonic(), value)
            return ok, value

        started = time.monotonic()
        # job の後片付けは _cache_lock を取るので、ここで登録し終えるまで書き戻しは起きない
        future = pool.submit(job)
        _inflight[key] = (future, started, token)
        return future, started


def _result_or_none(future: Future) -> Any:
    ok, value = future.result()
    return value if ok else None


def _resolve_in_budget(
    budget: RenderBudget, future: Future, cached: tuple[float, Any] | None, *, optional: bool
) -> Any:
    """`render_within_budget()` の中での値の決め方(`_cached`・`cached_with_timeout` 共通)。"""
    budget.futures.add(future)
    if budget.prefetch:
        return cached[1] if cached is not None else None
    if not optional:
        return _result_or_none(future)  # DB由来の材料は必ず待つ
    try:
        future.result(timeout=max(0.0, budget.deadline - time.monotonic()))
    except FutureTimeoutError:
        pass
    if future.done():
        return _result_or_none(future)
    budget.pending = True
    if cached is not None and time.monotonic() - cached[0] < STALE_SERVE_MAX_SEC:
        return cached[1]
    return None


def render_within_budget(build: Callable[[], Any], budget_sec: float | None = None) -> tuple[Any, bool]:
    """`build`(材料を集めて組み立てる関数)を、取得を同時に進めたうえで実行する。

    戻り値は `(build の結果, 取り直しが必要か)`。`budget_sec` の省略時は `HOME_RENDER_BUDGET_SEC`。
    仕組みは `HOME_RENDER_BUDGET_SEC` の上のコメントを参照。
    `build` は材料が None(取得中)でも組み立てられること(取得失敗時と同じ扱いで既に成り立っている)。
    """
    deadline = time.monotonic() + (HOME_RENDER_BUDGET_SEC if budget_sec is None else budget_sec)
    prefetch = RenderBudget(deadline, prefetch=True)
    token = _render_budget.set(prefetch)
    try:
        build()
    finally:
        _render_budget.reset(token)
    if prefetch.futures:
        wait_futures(prefetch.futures, timeout=max(0.0, deadline - time.monotonic()))

    budget = RenderBudget(deadline, prefetch=False)
    token = _render_budget.set(budget)
    try:
        result = build()
    finally:
        _render_budget.reset(token)
    return result, budget.pending


def _cached(key: str, loader: Callable[[], Any], ttl: float | None = None, *, optional: bool = False) -> Any:
    """`ttl`(省略時は`STATUS_CACHE_TTL_SEC`)の間は前回の値を返す。

    取得に失敗した場合は例外を伝播させず None を返す(1枚のカードの取得失敗で
    ページ全体を落とさない)。失敗はキャッシュしないので、次の要求で再試行する。

    `render_within_budget()` の中では取得を裏で行う。`optional=True`(外部サイトのように
    応答が保証されない材料)は時間内に終わらなければ待たない。
    """
    ttl = STATUS_CACHE_TTL_SEC if ttl is None else ttl
    fresh, cached = _fresh_or_stale(key, ttl)
    if fresh and cached is not None:
        return cached[1]

    budget = _render_budget.get()
    if budget is not None:
        future, _ = _start_refresh(key, loader, _refresh_pool)
        return _resolve_in_budget(budget, future, cached, optional=optional)

    try:
        value = loader()
    except Exception as e:  # noqa: BLE001 (1枚のカードの取得失敗でページ全体を落とさない)
        logger.warning(f"{key} の取得に失敗しました: {e}")
        return None

    with _cache_lock:
        _cache[key] = (time.monotonic(), value)
    return value


def clear_status_cache() -> None:
    """TTLを待たずにキャッシュを捨てる(テスト・明示的な再取得用)。"""
    with _cache_lock:
        _cache.clear()
        # 実行中の取得は止められないが、結果を書き戻させない(識別子が外れるため)
        _inflight.clear()


# 「電気」ページの「今月のまとめ」の日別推移で遡る日数。今月の日を月末まで欠けずに出せるよう31日。
# (以前はくらしページの日別一覧用で14日だった)
DAILY_COST_HISTORY_DAYS = 31
# Issue #1178: 日別の電気代(最大31回のスマートメーター集計)は電気ページでしか使わないため、
# 共通の材料(`get_cached_materials`)から外し、電気ページを開いたときだけ取る。
# 電気ページの分析(`power_analysis_service.REPORT_CACHE_TTL_SEC`)と同じ10分でよい。
DAILY_COST_CACHE_TTL_SEC = 600.0


class DashboardMaterials(NamedTuple):
    """ダッシュボードの各ページ(ホーム・見守り・くらし・システム)が共有する材料。

    `get_cached_materials()` が1回のTTL(`STATUS_CACHE_TTL_SEC`)内で使い回すため、
    同じリクエストで複数ページぶんの材料を集めても、DB・スクレイピングの回数は
    増えない(`_cached`のキーはページに関わらず共通)。
    """
    df_sensor: pd.DataFrame
    nas_data: pd.Series | None
    nas_history: pd.DataFrame
    memory: dict[str, float] | None
    disk: dict[str, float] | None
    monthly_cost: int | None
    last_month_cost: int | None


def get_cached_materials() -> DashboardMaterials:
    """DB・スクレイピングから材料を集める(TTLキャッシュ付き)。取得はすべて読み取りで、
    いずれかが失敗しても他の材料は使える(`_cached`が個別に None を返すだけ)。
    """
    empty = pd.DataFrame()

    df_sensor = _cached("sensor", lambda: analysis_service.load_sensor_data(limit=MOBILE_SENSOR_ROW_LIMIT))
    nas_data = _cached("nas", analysis_service.load_nas_status)
    nas_history = _cached("nas_history", analysis_service.load_nas_history)
    memory = _cached("memory", analysis_service.get_memory_usage)
    monthly_cost = _cached("cost", analysis_service.calculate_monthly_cost_cumulative)
    last_month_cost = _cached("cost_last_month", analysis_service.calculate_last_month_cost_same_point)
    disk = _cached("disk", analysis_service.get_disk_usage)

    return DashboardMaterials(
        df_sensor=df_sensor if df_sensor is not None else empty,
        nas_data=nas_data,
        nas_history=nas_history if nas_history is not None else empty,
        memory=memory,
        disk=disk,
        # 取得失敗(None)は 0 円に丸めない(カードが「取得できません」と出し分ける)
        monthly_cost=monthly_cost,
        last_month_cost=last_month_cost,
    )


def get_daily_cost_rows() -> list[tuple[Any, int]]:
    """電気ページの「今月のまとめ」の日別の電気代(`DAILY_COST_HISTORY_DAYS`日分)。

    Issue #1178: 以前は `get_cached_materials()` が毎回集めており、キャッシュ(60秒)が切れるたびに、
    使わないホーム・見守り・システムの各ページ(とホームの60秒ごとの自動更新)でも最大31回の
    スマートメーター集計が走っていた。取得に失敗したら空のリスト。
    """
    rows = _cached(
        "daily_cost_rows",
        lambda: analysis_service.calculate_daily_cost_series(DAILY_COST_HISTORY_DAYS),
        ttl=DAILY_COST_CACHE_TTL_SEC,
    )
    return rows or []


# === ホームの外部リンク(ファミクエ・あさノート)の稼働チェック ===

# あさノート(外部サービス)へのチェックのタイムアウト(秒)。ホームの表示を待たせないよう短くする。
ASA_NOTE_HEALTH_TIMEOUT_SEC = 3
# 外部アプリの稼働チェックで「確かめられなかった」(接続できない・時間切れ)ことを表す値(#1240)。
# 稼働の結果は True(稼働中)・False(応答があってエラー=停止中)・この値・None(まだ確認中)の4つ。
# 自宅のインターネットが切れている・一時的に遅いだけで、外のアプリが動いていても「停止中」と
# 出していたため、相手が答えた(4xx/5xx)ときだけ停止中にする。
LINK_UNREACHABLE = "unreachable"


def check_quest_app_health() -> bool:
    """ファミクエが使える状態か。次の両方を満たすとき True。

    - ビルド成果物 `config.QUEST_DIST_DIR/index.html` がある(無いと `/quest` が404になる)。
    - DBに届く(`quest_users`を読み取れる。マイグレーション失敗・DB破損・恒久ロックで
      `/api/quest/data` が500になる状態を検知する)。

    ファミクエは`unified_server`自身が配信するため、自分自身へのHTTPは使わず
    プロセス内で確認する。例外は握りつぶして False(=異常)にする。
    """
    try:
        if not os.path.isfile(os.path.join(config.QUEST_DIST_DIR, "index.html")):
            return False
        with get_ro_connection() as conn:
            conn.execute("SELECT 1 FROM quest_users LIMIT 1").fetchall()
        return True
    except Exception as e:  # noqa: BLE001 (チェック失敗=異常として表示する)
        logger.warning(f"ファミクエの稼働チェックに失敗しました: {e}")
        return False


def check_asa_note_health(url: str) -> bool | str:
    """あさノート(外部サービス)が応答するか。最終的なHTTPステータスが200〜399なら True、
    4xx/5xx(相手は答えたがエラー)は False。接続失敗・タイムアウトは `LINK_UNREACHABLE`
    (相手が止まっているのか、こちらの回線の問題なのか分からない。#1240)。本文は読まない。"""
    try:
        with requests.get(url, timeout=ASA_NOTE_HEALTH_TIMEOUT_SEC, stream=True) as res:
            return 200 <= res.status_code < 400
    except requests.exceptions.RequestException as e:
        # あさノート・よるノートの両方で使うので、ログにはどちらか分かるよう確認先を出す。
        logger.warning(f"外部アプリ({url})の稼働チェックに失敗しました: {type(e).__name__}: {e}")
        return LINK_UNREACHABLE


def collect_link_health(asa_note_url: str, yoru_note_url: str | None = None) -> dict[str, bool | str | None]:
    """ホームの外部リンクの稼働状況(`{"quest": bool, "asa_note": bool}`。`yoru_note_url`を
    渡したときだけ `"yoru_note"` も入る)。`STATUS_CACHE_TTL_SEC`のTTLキャッシュ付き。
    `render_within_budget()`の中で確認が間に合わなかったものは None(未判定)。
    よるノートもあさノートと同じ外部(Vercel)サービスなので同じチェック関数を使う。"""
    quest = _cached("link_health_quest", check_quest_app_health, optional=True)
    asa_note = _cached(
        f"link_health_asa_note:{asa_note_url}", lambda: check_asa_note_health(asa_note_url), optional=True
    )
    health = {"quest": _health_flag(quest), "asa_note": _health_flag(asa_note)}
    if yoru_note_url:
        yoru_note = _cached(
            f"link_health_yoru_note:{yoru_note_url}", lambda: check_asa_note_health(yoru_note_url), optional=True
        )
        health["yoru_note"] = _health_flag(yoru_note)
    return health


def _health_flag(value: Any) -> bool | str | None:
    """チェック結果を表示用に。None(`render_within_budget()`の中でまだ確認中)は None のまま返し、
    リンクを「停止中」ではなく状態表示なしで出す(確認が終わればページの取り直しで色が付く)。
    `render_within_budget()`の外の None(チェック自体が例外で取れなかった)と `LINK_UNREACHABLE` は
    「確かめられなかった」(`LINK_UNREACHABLE`)。停止中(False)にはしない(#1240)。"""
    if value is None:
        return None if _render_budget.get() is not None else LINK_UNREACHABLE
    if value == LINK_UNREACHABLE:
        return LINK_UNREACHABLE
    return bool(value)


def get_nas_history(days: int) -> pd.DataFrame:
    """システムページのNAS容量グラフ用に、直近`days`日の履歴を返す(期間ごとのTTLキャッシュ付き)。
    期間は呼び出し側(`dashboard_router`)が7/30/90に絞るので、キャッシュのキーは3種類に収まる。
    取得失敗は空のDataFrame(ページ全体を落とさない)。"""
    df = _cached(f"nas_history:{days}", lambda: analysis_service.load_nas_history(days=days))
    return df if df is not None else pd.DataFrame()


def get_sensor_data_for_day(day: date) -> pd.DataFrame:
    """見守りページのログの日付フィルタ用に、指定日(JST)のセンサーデータを全件返す。

    `get_cached_materials()`の`df_sensor`は直近`MOBILE_SENSOR_ROW_LIMIT`件までなので、
    それより古い日は含まれない。日付指定時だけDBから範囲取得する。日付ごとに
    キーが増えて`_cache`が肥大しないよう、このデータはキャッシュしない
    (読み取り専用の1回きりの取得で、閲覧のたびに走るのは日付を指定したときだけ)。
    """
    try:
        return analysis_service.load_sensor_data(day=day)
    except Exception as e:  # noqa: BLE001 (取得失敗でページ全体を落とさない)
        logger.warning(f"{day} のセンサーデータの取得に失敗しました: {e}")
        return pd.DataFrame()


def get_sensor_data_today() -> pd.DataFrame:
    """見守りページの活動ヒートマップ用に、今日(JST)のセンサーデータを全件返す。

    `get_cached_materials()`の`df_sensor`は直近`MOBILE_SENSOR_ROW_LIMIT`件までで、温湿度計などの
    定期記録が多いと今日の早い時間帯が欠けるため、今日分だけ別に取る。固定キーで
    `STATUS_CACHE_TTL_SEC`だけキャッシュする(日付入りのキーにすると日ごとにDataFrameが
    溜まり続けるため。日付をまたいだ直後の最大TTL秒は前日のデータが返りうるが、
    呼び出し側は表示日で絞るので、その間は「記録なし」になるだけ)。
    """
    today = get_now_jst().date()
    df = _cached("sensor_today", lambda: analysis_service.load_sensor_data(day=today))
    return df if df is not None else pd.DataFrame()


# ホームの温湿度ヒートマップ。5分おきの記録を1時間ごとに平均するだけなので、ホームの
# 自動更新(60秒)より長くキャッシュして、閲覧のたびの集計を避ける。
CLIMATE_CACHE_TTL_SEC = 600
CLIMATE_DAYS = 30


def get_hourly_climate() -> pd.DataFrame:
    """過去`CLIMATE_DAYS`日(今日を含む)の温湿度を、日付×時間×機器の平均で返す(10分キャッシュ)。
    取得に失敗したときは空のDataFrame。"""
    start = get_now_jst().date() - timedelta(days=CLIMATE_DAYS - 1)
    df = _cached(f"climate:{start.isoformat()}", lambda: analysis_service.load_hourly_climate(start), ttl=CLIMATE_CACHE_TTL_SEC)
    return df if df is not None else pd.DataFrame()


def get_hourly_activity(build: Callable[[pd.DataFrame], dict]) -> dict:
    """過去`CLIMATE_DAYS`日の動きを、`build`(開閉・動体の記録のDataFrame → 集計済みの辞書)で集計して返す(10分キャッシュ)。

    DataFrameは保持せず集計結果の軽い辞書だけをキャッシュする。集計の中身(今日の動きと同じ数え方)は
    `dashboard_page_service`にあり、そちらを import すると循環するため、呼び出し側から`build`を渡す。
    取得・集計に失敗したときは空の辞書。
    """
    start = get_now_jst().date() - timedelta(days=CLIMATE_DAYS - 1)
    value = _cached(
        f"activity:{start.isoformat()}",
        lambda: build(analysis_service.load_activity_events(start)),
        ttl=CLIMATE_CACHE_TTL_SEC,
    )
    return value if isinstance(value, dict) else {}


# === NAS上のファイルを読む取得(時間制限付き) ===
# 録画の状態・カメラの写真はNAS上のファイル一覧から作る。NAS(CIFS)は不調時に応答が返らないまま
# 待たされることがあり、そのまま呼ぶとホームの表示ごと固まる。別スレッドで実行して
# `NAS_READ_TIMEOUT_SEC` で打ち切り、間に合わなければ「分からない」(None)として扱う。
# 同じキーの読み取りは同時に1本だけ(`_start_refresh`)なので、固まった読み取りがキーの数より
# 増えることはない。ワーカー数を絞ってあるのは、それでもスレッドを食い潰さないための保険。
NAS_READ_TIMEOUT_SEC = 3.0
NAS_READ_CACHE_TTL_SEC = 120
_nas_read_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="dash-nas-read")


def cached_with_timeout(
    key: str, loader: Callable[[], Any], *, ttl: float = NAS_READ_CACHE_TTL_SEC, timeout: float = NAS_READ_TIMEOUT_SEC
) -> Any:
    """`loader` を別スレッドで実行し、`timeout` 秒以内に終わらなければ None(失敗はキャッシュしない)。

    同じキーの読み取りは同時に1本だけ走らせ、2回目以降の要求は**最初の読み取りの開始から** `timeout`
    秒までしか待たない。以前は時間切れをキャッシュしなかったため、NASが固まっている間は要求のたびに
    `timeout` 秒ずつ待たされ、ホームを開くたびに表示が遅れていた。
    `render_within_budget()` の中では `optional=True` の材料として扱う(時間内に終わらなければ待たない)。
    """
    fresh, cached = _fresh_or_stale(key, ttl)
    if fresh and cached is not None:
        return cached[1]
    future, started = _start_refresh(key, loader, _nas_read_pool)
    budget = _render_budget.get()
    if budget is not None:
        return _resolve_in_budget(budget, future, cached, optional=True)
    try:
        future.result(timeout=max(0.0, started + timeout - time.monotonic()))
    except FutureTimeoutError:
        return None
    return _result_or_none(future)


def get_camera_recording_states() -> list[dict[str, Any]] | None:
    """カメラごとの録画の状態(`recording_status_service.camera_recording_states`)。
    NAS未マウント・時間切れ・取得失敗は None(カードは最後の動体検知の表示に戻る)。"""
    return cached_with_timeout("recording_states", recording_status_service.camera_recording_states)


def get_car_summary() -> "parking_record_service.CarSummary | None":
    """駐車場の在否判定のまとめ(#1117)。判定のデータが無い・取得失敗は None(カードは動体検知の表示に戻る)。

    録画ファイル名と同じホストのローカル時刻で読む(`parking_record_service` の時刻の扱いに合わせる)。
    """
    return _cached("car_summary", lambda: parking_record_service.get_car_summary(datetime.now()))


# 傾向は8週間分の集計で、数分では変わらないので長めにキャッシュする(#1183)。
CAR_USAGE_TRENDS_TTL_SEC = 600


def get_car_usage_trends() -> "parking_occupancy.UsageTrends | None":
    """車の利用の曜日・時間帯の傾向(#1183)。データが無い・取得失敗は None(くらしページは節を出さない)。"""
    return _cached("car_usage_trends", lambda: parking_record_service.get_usage_trends(datetime.now()),
                   ttl=CAR_USAGE_TRENDS_TTL_SEC)


def get_hourly_car_away() -> "dict | None":
    """過去`CLIMATE_DAYS`日の車の不在ヒートマップの材料(日付×時間の不在の分。10分キャッシュ)。
    データが無い・取得失敗は None(「くらし」のヒートマップは案内だけ出す)。"""
    now = get_now_jst().replace(tzinfo=None)
    return _cached(f"car_away:{now.date().isoformat()}", lambda: parking_record_service.get_hourly_away(now, CLIMATE_DAYS),
                   ttl=CAR_USAGE_TRENDS_TTL_SEC)


# === ホーム最上部の「いまの状態」 ===

class HomeAlert(NamedTuple):
    """ホームのサマリーに出す1件。`href` はその詳細が載っている場所(無ければ None)。"""
    text: str
    href: str | None = None


# 定期チェックそのものが止まっているときにサマリーへ出す文言(ホーム・システムで共通)。
HEALTH_STALE_ALERT_TEXT = "定期チェックが止まっています"


def build_attention_alerts(
    cards,
    *,
    dashboard_path: str,
    health: dict[str, Any] | None = None,
    health_keys: frozenset[str] | None = None,
) -> list[HomeAlert]:
    """「確認が必要なこと」の一覧を作る。ホームとシステムのサマリーが共通で使う唯一の数え方(#1223)。

    - 赤のカード(`theme-red`)を、カードの並び順のまま1件ずつ出す。黄・灰・青は出さない。
    - `health`(`read_health_result()` の結果)を渡すと、チェック自体が止まっていれば
      `HEALTH_STALE_ALERT_TEXT` を1件、そうでなければ `health_keys` に含まれる異常(None なら全部)を
      1件にまとめて出す。どちらも行き先は `/sys/health`。
      システムページは「定期チェック」カード自体が同じ状態で赤になるので `health` を渡さない
      (渡すと二重に数える)。

    以前はシステムページが「最終更新の赤」と「定期チェックの件数」だけを数え、同じ画面に並ぶ
    赤のカード(NASの応答なし・メモリ不足・アプリ停止)を数えていなかったため、ホームと逆の結論
    (すべて正常です)を出すことがあった。
    """
    alerts = [
        HomeAlert(f"{card.title}: {card.value}", card_detail_href(card, dashboard_path))
        for card in cards
        if card.theme == "theme-red" and not card.value_is_html
    ]
    if health:
        health_href = f"{dashboard_path.rstrip('/')}/sys/health"
        if health.get("stale"):
            alerts.append(HomeAlert(HEALTH_STALE_ALERT_TEXT, health_href))
        else:
            labels = [
                a["label"] for a in health.get("anomalies", [])
                if health_keys is None or a.get("key") in health_keys
            ]
            if labels:
                alerts.append(HomeAlert("定期チェック: " + "・".join(labels), health_href))
    return alerts


def build_home_alerts(
    cards, *, dashboard_path: str, health: dict[str, Any] | None = None, app_tiles=()
) -> list[HomeAlert]:
    """ホームのサマリー(`build_attention_alerts` を家の状態に関わる定期チェックだけに絞って呼ぶ)。

    - 黄は「しばらく動きがない」程度で留守のたびに付き、毎回埋まるとサマリーが意味を失うため出さない
      (過去の要望で決まった方針)。アプリのタイルは `cards` に含めない。
    - アプリのタイル(`app_tiles`。`build_service_cards` のうち別アプリを開くもの)は、赤「停止中」
      のときだけ1件ずつ数える(#1246。以前は数えず、ファミクエが停止中でも「すべて正常です」と出た)。
      灰「確認できません」(接続できなかっただけ。#1240)は家の回線断で全部そろって灰になるため数えない。
      行き先はアプリそのものではなく、システムの「アプリ」詳細。
    - 定期チェックの異常は家の状態に関わるもの(`HEALTH_HOME_KEYS`)だけ。更新の遅れ・構成の差分など
      管理者向けの項目はシステムページにだけ出る。
    - 定期チェック自体が止まっているときは「定期チェックが止まっています」を1件出す(#1223。以前は
      何も出さず、監視が止まっていても「すべて正常です」のままだった)。
    """
    alerts = build_attention_alerts(cards, dashboard_path=dashboard_path, health=health, health_keys=HEALTH_HOME_KEYS)
    apps_href = f"{dashboard_path.rstrip('/')}/sys/apps"
    alerts.extend(
        HomeAlert(f"{tile.title}: {tile.value}", apps_href)
        for tile in app_tiles
        if tile.theme == "theme-red"
    )
    return alerts


def collect_home_alerts(cards, *, dashboard_path: str) -> tuple[list[StatusCard], list[HomeAlert]]:
    """アプリの稼働チェックと定期チェックを集めて、(システム・サービスのタイル, サマリーの項目)を返す。

    ホームの画面と、アプリの通知(`monitors/dashboard_push_monitor.py`)が共通で使う。
    """
    service_cards = build_service_cards(
        cards,
        link_health=collect_link_health(config.ASA_NOTE_URL, config.YORU_NOTE_URL),
        quest_path=QUEST_APP_PATH,
        asa_note_url=config.ASA_NOTE_URL,
        yoru_note_url=config.YORU_NOTE_URL,
    )
    # #1246: アプリのタイル(別のアプリを開くもの)の「停止中」もサマリーに数える。
    alerts = build_home_alerts(
        cards,
        dashboard_path=dashboard_path,
        health=read_health_result(),
        app_tiles=[tile for tile in service_cards if tile.new_tab],
    )
    return service_cards, alerts


def render_home_alerts_html(alerts: list[HomeAlert]) -> str:
    """ホーム・システム冒頭の結論。画面でいちばん大きい文字にする。

    異常なしは面も枠も無い1行、ありは赤い面に件数と各項目(タップで詳細へ)。赤い面を使うのは
    ここだけにして、ふだんの画面との違いで気づけるようにする。
    """
    if not alerts:
        return '<p class="home-summary">すべて正常です</p>'
    items = "".join(
        "<li>" + (
            f'<a href="{html.escape(a.href)}">{html.escape(a.text)}</a>' if a.href else html.escape(a.text)
        ) + "</li>"
        for a in alerts
    )
    return (
        '<div class="home-summary home-summary-bad" role="status">'
        f"<strong>{len(alerts)}件、確認が必要です</strong><ul>{items}</ul></div>"
    )


# === 定期チェック(health_watch)の結果 ===
# `monitors/health_watch.py`(毎時cron)が検知結果をこのファイルへ書く。以前は結果がDiscordにしか
# 出ず、Discordを見ない家族には「録画が止まっている」「保存装置が外れている」が伝わらなかった。
HEALTH_RESULT_FILENAME = ".health_watch_last_result"
# 毎時実行なので、これより古ければ「チェック自体が止まっている」とみなす(分)。
HEALTH_RESULT_STALE_MIN = 150
# チェック名 → 画面に出す短い名前。
HEALTH_CHECK_LABELS: dict[str, str] = {
    "service": "サーバーの停止",
    "api": "サーバーの応答",
    "journal": "システムログのエラー",
    "app_logs": "アプリのログのエラー",
    "disk": "ディスクの空き",
    "memory": "メモリ不足",
    "nas": "NASの接続",  # #1228: カード・最終更新と同じ「NAS」に揃えた
    "recording": "カメラの録画",
    "deploy_config": "実機の設定の差分",
    "quest_master": "クエスト定義の差分",
    "orphaned_rows": "データの不整合",
    "repo_behind": "更新の取り込み遅れ",
    "stale_code": "再起動待ちの更新",
    "python_version": "Pythonの版の差",
    # テレビを消せたか確認できないままプラグを切った(休日13:59の通電復帰で
    # テレビがオンに戻る原因)。家族向けのホームには出さず、システムページだけに出す。
    "tv_lock": "テレビのロック",
}
# ホームのサマリーに出す(家の状態に関わる)チェック。それ以外は管理者向けでシステムページだけに出す。
HEALTH_HOME_KEYS: frozenset[str] = frozenset({"service", "api", "disk", "memory", "nas", "recording"})


def _as_jst(value: datetime) -> datetime:
    """aware ならJSTへ変換し、naive ならJSTの時刻とみなす。"""
    return _JST.localize(value) if value.tzinfo is None else value.astimezone(_JST)


def health_result_path() -> str:
    return os.path.join(config.LOG_DIR, HEALTH_RESULT_FILENAME)


def read_health_result(now: datetime | None = None) -> dict[str, Any] | None:
    """定期チェックの最新結果を読む。まだ記録が無い・壊れているときは None。

    戻り値: `{"checked_at": datetime, "stale": bool, "anomalies": [{"key","label","text"}],
    "history": [{"at": datetime, "labels": [str]}]}`。`stale` はチェック自体が
    `HEALTH_RESULT_STALE_MIN` 分以上動いていないこと。
    """
    try:
        raw = state_file.read_json(health_result_path())
    except Exception as e:  # noqa: BLE001 (LOG_DIR の解決失敗等でページを落とさない)
        logger.warning(f"定期チェックの結果を読めませんでした: {e}")
        return None
    if not isinstance(raw, dict):
        return None
    try:
        checked_at = _as_jst(datetime.fromisoformat(raw["checked_at"]))
    except (KeyError, TypeError, ValueError):
        return None
    now_jst = _as_jst(now or get_now_jst())
    anomalies = [
        {"key": str(a.get("key", "")), "label": HEALTH_CHECK_LABELS.get(str(a.get("key", "")), str(a.get("key", ""))),
         "text": str(a.get("text", ""))}
        for a in raw.get("anomalies", []) if isinstance(a, dict)
    ]
    history = []
    for h in raw.get("history", []):
        try:
            at = _as_jst(datetime.fromisoformat(h["at"]))
        except (KeyError, TypeError, ValueError):
            continue
        history.append({"at": at, "labels": [HEALTH_CHECK_LABELS.get(str(k), str(k)) for k in h.get("keys", [])]})
    return {
        "checked_at": checked_at,
        "stale": (now_jst - checked_at).total_seconds() / 60 > HEALTH_RESULT_STALE_MIN,
        "anomalies": anomalies,
        "history": history,
    }


# === 今日の天気(ホームの1行) ===

def collect_status_cards(now: datetime | None = None) -> tuple[list[StatusCard], datetime]:
    """材料を集めてカードを組み立て、(カード, 取得時刻)を返す。ホームページ用。"""
    now = now or get_now_jst()
    materials = get_cached_materials()

    cards = build_status_cards(
        now,
        materials.df_sensor,
        materials.nas_data,
        materials.memory,
        materials.monthly_cost,
        last_month_cost=materials.last_month_cost,
        disk=materials.disk,
        recording=get_camera_recording_states(),
        car=get_car_summary(),
    )
    return cards, now


# === ページ組み立て共通の定数 ===
# HTML自体の組み立ては `services/dashboard_page_service.py`(Streamlit不使用)が担う。
# ここに置くのは、ホームページ(`routers/dashboard_router.py`)と自動更新フラグメントの
# 両方が参照する、ページ組み立てに依存しない値だけ。

# ページの自動更新間隔(秒)。表示側のキャッシュTTLと同じにしてある。
MOBILE_PAGE_REFRESH_SEC = STATUS_CACHE_TTL_SEC

# 自動更新で差し替える範囲を囲む要素のid。
STATUS_SECTION_ID = "status"
