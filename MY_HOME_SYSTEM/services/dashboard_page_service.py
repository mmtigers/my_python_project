# MY_HOME_SYSTEM/services/dashboard_page_service.py
"""ダッシュボード(かんたん表示)の複数ページ構成。

#829: 以前はStreamlit版の「詳細表示」(`dashboard.py`ほか)とStreamlitを介さない
「かんたん表示」(`/dashboard/m`。ステータスカードのみの単一ページ)が別々に存在した。
詳細表示・表示モード切替UIを廃止し、かんたん表示だけを唯一のダッシュボードとする
方針変更に伴い、ホーム画面からの導線としてカードだけでは足りなかった機能
(カメラのライブ映像・防犯ログ・実家センサーログ・メンテナンス操作)を、
Streamlitに依存しないこのモジュールへ移設する。

`home_status_service.py` と同じく Streamlit を import しない(このサーバー自身が
HTMLを直接返すため、そもそも Streamlit は不要になった)。カードの判定・HTML組み立て
自体は引き続き `home_status_service.py` が正であり、ここはページ全体の組み立てに徹する。
"""
import glob
import html
import json
import os
import re
from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Any
from urllib.parse import quote, urlencode

import config
import pandas as pd

from services import home_status_service, log_download_service, system_info_service, timelapse_service
from services import parking_occupancy_service as parking_occupancy

# === ページ共通のシェル ===

# ページ共通のCSS・各ページのJSは`static/dashboard/`の外部ファイル(#949)。Pythonの文字列に埋め込むと
# ESLint等の対象外で、二重エスケープの取り違えが本番で構文エラーになるまで気付けなかったため。
# `{DASHBOARD_BASE_PATH}/static/<ファイル名>`で`routers/dashboard_router.py`が配信する。
_STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "dashboard")
# 配信を許可するファイル(許可リスト方式。それ以外は404)。
STATIC_ASSET_FILES: dict[str, str] = {
    "dashboard.css": "text/css; charset=utf-8",
    "app.js": "text/javascript; charset=utf-8",
    "camera.js": "text/javascript; charset=utf-8",
    # hls.js(ライブ映像の再生)。以前はCDNから読んでおり、インターネットが切れるとLAN内でも
    # iOS以外ではライブを見られなかった。版を固定して同梱する(`static/dashboard/README.md`)。
    "hls.light.min.js": "text/javascript; charset=utf-8",
    "hls.LICENSE.txt": "text/plain; charset=utf-8",
    "push.js": "text/javascript; charset=utf-8",
    "sw.js": "text/javascript; charset=utf-8",
    "README.md": "text/markdown; charset=utf-8",
    "git_status.js": "text/javascript; charset=utf-8",
    "maintenance.js": "text/javascript; charset=utf-8",
    # くらしのヒートマップで、タップしたマスの日時と値を出す(#1231)。
    "heatmap.js": "text/javascript; charset=utf-8",
    # わが家の研究所(`/lab`)の入力(問い・実験・結果・速報づくり)を `/api/lab/...` へ送る。
    "lab.js": "text/javascript; charset=utf-8",
}


# オフライン画面用のService Worker。`{DASHBOARD_BASE_PATH}/sw.js` で配信する(`dashboard_router`)。
SERVICE_WORKER_PATH = os.path.join(_STATIC_DIR, "sw.js")


def resolve_static_asset(filename: str) -> tuple[str, str] | None:
    """許可リストにある静的ファイル名なら(実パス, Content-Type)を返す。無ければNone。"""
    media_type = STATIC_ASSET_FILES.get(filename)
    if media_type is None:
        return None
    path = os.path.join(_STATIC_DIR, filename)
    return (path, media_type) if os.path.isfile(path) else None


def _static_url(filename: str) -> str:
    """静的ファイルのURL。更新時刻をクエリに付け、ファイルを変えたら端末のキャッシュが即座に切り替わるようにする。"""
    try:
        version = int(os.path.getmtime(os.path.join(_STATIC_DIR, filename)))
    except OSError:
        version = 0
    return f"{config.DASHBOARD_BASE_PATH}/static/{filename}?v={version}"


def _script_tag(filename: str) -> str:
    return f'<script src="{_static_url(filename)}"></script>'




# 画面下のナビ。ページ間の移動はここだけに集約する(以前はサブページ上部の「ホームへ戻る」・
# ページ切替タブ・ホーム下部の「メニュー」カードが同じ行き先で重複し、各ページの先頭を占有していた)。
# 「アップデート」は毎日見るものではないため常設せず、システムページからの導線にした。
# (ダッシュボード直下からのパス, アイコン, 表示名, 現在地のキー)。ホームは5つの真ん中に置き、
# 丸く大きく浮かせて目立たせる(`.bn-home`)。「📷 カメラ」はいちばんよく開くライブ映像への近道。
_FOOTER_ITEMS: tuple[tuple[str, str, str, str], ...] = (
    ("watch", "👀", "見守り", "watch"),
    ("life", "💡", "くらし", "life"),
    ("", "🏠", "ホーム", "home"),
    ("sys", "🔧", "システム", "sys"),
    ("watch/live", "📷", "カメラ", "camera"),
)


def _render_bottom_nav(dashboard_path: str, current: str | None) -> str:
    """画面下のフッターナビ。`current`は`_FOOTER_ITEMS`の現在地のキー(ホームは"home")。"""
    base = dashboard_path.rstrip("/")
    items = []
    for path, icon, label, key in _FOOTER_ITEMS:
        href = html.escape(f"{base}/{path}" if path else f"{base}/")
        attr = ' aria-current="page"' if key == current else ""
        cls = ' class="bn-home"' if key == "home" else ""
        items.append(
            f'<li{cls}><a href="{href}"{attr}><span class="bn-icon" aria-hidden="true">{icon}</span>'
            f"<span>{html.escape(label)}</span></a></li>"
        )
    return f'<nav class="bottom-nav" aria-label="メインメニュー"><ul>{"".join(items)}</ul></nav>'


# 保存済みの表示テーマ(明るい/暗い)を、最初の描画より前に `<html data-theme>` へ反映する。
# 外部JS(`app.js`)の読み込みを待つと、暗い設定の端末で一瞬白く光るため、ここだけはインラインで書く。
_THEME_BOOT_SCRIPT = (
    "<script>(function () { try {"
    ' var t = window.localStorage.getItem("dashTheme");'
    ' if (t === "light" || t === "dark") { document.documentElement.setAttribute("data-theme", t); }'
    " } catch (e) {} })();</script>"
)


# 画面に戻ったときの取り直し(#1224)をしないページ(`_page_shell` の `current`)。ホームはカードだけを
# 差し替える自前の自動更新(`_status_refresh_script`)があり、カメラは再生中の映像を止め直さないため。
_NO_AUTO_RELOAD_PAGES = frozenset({"home", "camera"})


def _page_shell(
    title: str,
    body_html: str,
    *,
    extra_head: str = "",
    dashboard_path: str | None = None,
    current: str | None = None,
    auto_reload: bool | None = None,
) -> str:
    """`dashboard_path`を渡すと、画面下にフッターナビを付ける(`current`が現在地)。

    全ページ共通で、右上に表示テーマの切替ボタン(自動→暗い→明るい。端末ごとに保存)を置き、
    `app.js`(テーマ切替・オフライン画面用のService Worker登録)を読み込む。

    `auto_reload`(#1224): 真なら `<body data-auto-reload-sec>` を付け、`app.js` が「表示から
    `MOBILE_PAGE_REFRESH_SEC` 秒以上たって画面に戻ったとき」にページを取り直す(取れなければ
    ホームと同じ文言で古い表示であることを出す)。既定(None)は、下部ナビのあるページのうち
    ホーム(カードだけを差し替える自前の自動更新がある)とカメラ(再生中の映像を止め直さない)以外。
    """
    footer = _render_bottom_nav(dashboard_path, current) if dashboard_path is not None else ""
    if auto_reload is None:
        auto_reload = dashboard_path is not None and current not in _NO_AUTO_RELOAD_PAGES
    body_attr = (
        f' data-auto-reload-sec="{int(home_status_service.MOBILE_PAGE_REFRESH_SEC)}"' if auto_reload else ""
    )
    return (
        "<!DOCTYPE html>"
        '<html lang="ja"><head>'
        '<meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">'
        f"<title>{html.escape(title)}</title>"
        f"{_home_screen_install_head()}"
        f"{_THEME_BOOT_SCRIPT}"
        f'<link rel="stylesheet" href="{_static_url("dashboard.css")}">'
        f"<style>{home_status_service.STATUS_CARD_CSS}</style>"
        f'<script src="{_static_url("app.js")}" data-base="{html.escape(config.DASHBOARD_BASE_PATH)}" defer></script>'
        f"{extra_head}"
        f"</head><body{body_attr}>"
        '<button type="button" class="theme-toggle" id="themeToggle" aria-label="表示の明るさを切り替える">'
        '表示: <span class="theme-toggle-label" id="themeToggleLabel">自動</span></button>'
        f"{body_html}"
        f"{footer}"
        "</body></html>"
    )


def _back_link(dashboard_path: str, key: str, label: str) -> str:
    """下部ナビに無いページ(各ページの詳細画面・電気・アップデート)の上部に置く、親ページへ戻るリンク。
    下部ナビにあるページ(見守り・くらし・システム・カメラ)には置かない(ナビと重複するため)。"""
    href = html.escape(f"{dashboard_path.rstrip('/')}/{key}")
    return f'<div class="page-head"><a class="back-link" href="{href}">← {html.escape(label)}へ戻る</a></div>'


# === エラーの案内画面(#1225) ===

def render_error_page(
    *,
    dashboard_path: str,
    heading: str,
    message: str,
    back_href: str | None = None,
    back_label: str | None = None,
) -> str:
    """ダッシュボードのページでエラーが起きたときの案内画面(HTML)。

    #1225: 以前は `{"detail": "Internal Server Error"}` 等の英語のJSONだけが出て、下部ナビも戻るリンクも
    無かった(ホーム画面に追加した表示ではブラウザの戻るボタンも無い)。家族向けの言葉で何が起きたかを伝え、
    下部ナビ・元の画面(またはホーム)へ戻るリンク・「もう一度読み込む」ボタンを置く。HTTPの番号・
    例外名は出さない。`back_href` はルート相対のURL(呼び出し側が組み立てる)。
    """
    base = dashboard_path.rstrip("/")
    href = back_href or f"{base}/"
    label = back_label or "ホーム"
    body = (
        f'<div class="page-head"><a class="back-link" href="{html.escape(href)}">← {html.escape(label)}へ戻る</a></div>'
        f"<h1>⚠️ {html.escape(heading)}</h1>"
        f'<p class="alerts alerts-warn error-message">{html.escape(message)}</p>'
        '<p><button type="button" class="primary" onclick="location.reload()">もう一度読み込む</button></p>'
    )
    return _page_shell(f"{heading} - おうちの様子", body, dashboard_path=dashboard_path, auto_reload=False)


# === ホームページ ===

def _render_external_link(href: str, label: str, healthy: bool | str | None) -> str:
    """外部リンクカード1枚。`healthy`が True なら緑・「稼働中」、False なら赤・「停止中」、
    `LINK_UNREACHABLE` なら「確認できません」(#1240)、None(未判定)なら従来のティールで状態表示なし。
    タップで遷移できる点は状態に関わらず同じ。"""
    if healthy is None:
        css, state = "external-card", ""
    elif healthy == home_status_service.LINK_UNREACHABLE:
        css, state = "external-card", '<span class="link-state">● 確認できません</span>'
    elif healthy:
        css, state = "external-card external-up", '<span class="link-state">● 稼働中</span>'
    else:
        css, state = "external-card external-down", '<span class="link-state">● 停止中</span>'
    # 別アプリへの遷移なのでダッシュボードを閉じないよう新しいタブで開く(rel=noopenerでwindow.openerを渡さない)。
    # #1229: ダッシュボード内の移動(「›」)と見分けられるよう「↗ 開く」を付け、読み上げでも別の画面で開くと伝える。
    plain = re.sub(r"<[^>]+>", "", label + state).strip()
    return (
        f'<a class="{css}" href="{html.escape(href)}" target="_blank" rel="noopener"'
        f' aria-label="{html.escape(plain)}・別の画面で開く">'
        f'<span>{label}{state}</span><span class="external-open" aria-hidden="true">開く ↗</span></a>'
    )


def _render_external_links(
    quest_path: str,
    asa_note_url: str,
    link_health: dict[str, bool | str | None] | None,
    yoru_note_url: str | None = None,
) -> str:
    """システムの「📱 アプリ」詳細画面のリンク(ファミクエ・あさノート・よるノート)。`link_health`は
    `home_status_service.collect_link_health`の戻り値(キー`quest`/`asa_note`/`yoru_note`)。
    よるノートは`yoru_note_url`を渡したときだけ載せる。どのリンクも新しいタブで開く。"""
    health = link_health or {}
    yoru_html = (
        _render_external_link(yoru_note_url, "🌙 よるノート", health.get("yoru_note")) if yoru_note_url else ""
    )
    return (
        "<h2>アプリを開く</h2>"
        '<div class="link-grid">'
        f'{_render_external_link(quest_path, "⚔️ ファミクエ", health.get("quest"))}'
        f'{_render_external_link(asa_note_url, "📝 あさノート", health.get("asa_note"))}'
        f"{yoru_html}"
        "</div>"
    )


# ホームのカードの見た目(`home_status_service.render_status_grid_html` の `variants`)。
# スマホ(390x844)で、見守り4枚・室温4枚・システムとサービス5枚(#1233で録画のタイルをやめた)が下部ナビの上に収まる大きさにする。
_HOME_GRID_VARIANTS = {"watch": "compact", "climate": "mini", "service": "tiles"}


def _home_cards(cards, service_cards) -> list:
    """ホームに並べるカード: 見守り → 室温 → システム・サービス。
    電気代・システムページ用のカードはホームには出さない(くらし・システムの各ページにある)。"""
    return [c for c in cards if c.group in ("watch", "climate")] + list(service_cards or [])


def render_home_page(
    cards,
    fetched_at: datetime,
    *,
    dashboard_path: str,
    status_path: str,
    refresh_sec: int,
    service_cards=None,
    alerts_html: str = "",
    pending: bool = False,
) -> str:
    """ホームページ。上から「いまの状態(サマリー)→ 見守り4枚 → 室温4枚 → システム・サービス」。

    スマホで開いたとき、スクロールせずに1画面で家・実家・各拠点・システムとアプリの状態が
    分かることを優先する。以前あった今日の天気・取得時刻と自動更新の表示は(見ても行動が変わらない
    ため)外し、カメラの写真・今日の動きは見守りページへ、電気代はくらしページへ、外部アプリの
    リンクは「システム・サービス」のタイル(稼働状況つき)へまとめた。

    `service_cards` は `home_status_service.build_service_cards` の結果。`alerts_html`
    (`home_status_service.render_home_alerts_html`)とカードはすべて自動更新の範囲
    (`STATUS_SECTION_ID`)の内側にあり、`refresh_sec` ごとに取り直す(表示はしない)。
    `pending`(取得が間に合わなかった材料がある)なら、自動更新が周期を待たずに数秒後に取り直す。
    """
    body = (
        "<h1>🏠 おうちの様子</h1>"
        f"{_render_status_section(cards, fetched_at, dashboard_path=dashboard_path, service_cards=service_cards, alerts_html=alerts_html, pending=pending)}"
    )
    extra_head = _status_refresh_script(status_path, refresh_sec)
    return _page_shell("おうちの様子", body, extra_head=extra_head, dashboard_path=dashboard_path, current="home")


def _home_screen_install_head() -> str:
    """ホーム画面に追加したときアドレスバー無し(standalone)で開くための`<head>`断片。

    マニフェストの取得は既定で認証情報を送らない。このパスは Cloudflare Access の
    内側にあるため `use-credentials` を付けないとホーム画面追加が効かない。
    どのページを開いていてもインストールできるよう、全ページに入れる。
    """
    manifest_path = f"{config.DASHBOARD_BASE_PATH}/app.webmanifest"
    icon_path = f"{config.DASHBOARD_BASE_PATH}/icon-180.png"
    return (
        f'<link rel="manifest" href="{html.escape(manifest_path)}" crossorigin="use-credentials">'
        f'<link rel="apple-touch-icon" href="{html.escape(icon_path)}">'
        '<meta name="apple-mobile-web-app-capable" content="yes">'
        '<meta name="mobile-web-app-capable" content="yes">'
        '<meta name="theme-color" content="#0d47a1">'
    )


# 自動更新で差し替える範囲のid(ホームページ専用。旧・軽量ページの STATUS_SECTION_ID と同じ名前)。
STATUS_SECTION_ID = home_status_service.STATUS_SECTION_ID
# 取得が間に合わなかった材料(外部リンクの稼働チェック・NASの一覧)がある印。
# 自動更新のスクリプトがこれを見て、周期(60秒)を待たずに数秒後に取り直す。
_PENDING_ATTR = ' data-pending="1"'
# 取り直しの間隔(ミリ秒)。まだ間に合っていなければ次の間隔で再度取り直し、尽きたら通常の周期に戻る。
_PENDING_RETRY_DELAYS_MS = (1500, 4000, 10000)


def _render_status_section(
    cards,
    fetched_at: datetime,
    *,
    dashboard_path: str,
    service_cards=None,
    alerts_html: str = "",
    pending: bool = False,
) -> str:
    # 取得時刻は画面には出さない(要望で外した)。不具合調査用に属性としてだけ残す。
    # グループごとに囲む。スマホは縦に並び、PCでは見守りと室温が左右に並ぶ(dashboard.css の `.home-groups`)。
    groups_html = "".join(
        f'<section class="home-group home-group-{html.escape(group_key or "other")}">'
        + home_status_service.render_status_grid_html(
            group, dashboard_path=dashboard_path, variants=_HOME_GRID_VARIANTS
        )
        + "</section>"
        for group_key, group in home_status_service.group_cards(_home_cards(cards, service_cards))
    )
    return (
        f'<div id="{STATUS_SECTION_ID}" class="home-status" data-fetched-at="{fetched_at.strftime("%Y-%m-%dT%H:%M:%S")}"'
        f'{_PENDING_ATTR if pending else ""}>'
        f"{alerts_html}"
        f'<div class="home-groups">{groups_html}</div>'
        "</div>"
    )


def render_home_status_section(
    cards,
    fetched_at: datetime,
    *,
    dashboard_path: str,
    service_cards=None,
    alerts_html: str = "",
    pending: bool = False,
    **_unused: Any,
) -> str:
    """ホームページの自動更新用フラグメント(サマリー・カード)。

    ホームページ本体(`render_home_page`)と同じ並び・同じ材料で組み立てる。ルーターは本体と
    フラグメントに同じ材料の辞書を渡すため、本体だけが使う値(`refresh_sec` 等)は受け流す。
    """
    return _render_status_section(
        cards, fetched_at, dashboard_path=dashboard_path, service_cards=service_cards,
        alerts_html=alerts_html, pending=pending,
    )


def _status_refresh_script(status_path: str, refresh_sec: int) -> str:
    """カードのブロックだけを差し替える自動更新スクリプト(旧・軽量ページと同じ方式)。"""
    return (
        "<script>"
        "(function () {"
        f"var url = {json.dumps(status_path)};"
        f"var intervalMs = {int(refresh_sec) * 1000};"
        "var inFlight = false;"
        f"var retryDelays = {json.dumps(list(_PENDING_RETRY_DELAYS_MS))};"
        "var retryIndex = 0;"
        "var retryTimer = null;"
        # 取得が間に合わなかった材料があれば(data-pending)、周期を待たずに少し後で取り直す
        "function schedulePendingRetry() {"
        f'var section = document.getElementById("{STATUS_SECTION_ID}");'
        "if (retryTimer || !section || !section.hasAttribute(\"data-pending\")) {"
        "if (section && !section.hasAttribute(\"data-pending\")) { retryIndex = 0; }"
        "return;"
        "}"
        "if (retryIndex >= retryDelays.length) { return; }"
        "retryTimer = setTimeout(function () { retryTimer = null; update(); }, retryDelays[retryIndex++]);"
        "}"
        "function apply(html) {"
        f'var section = document.getElementById("{STATUS_SECTION_ID}");'
        "if (!section) { return; }"
        "section.outerHTML = html;"
        "schedulePendingRetry();"
        "}"
        "function update() {"
        "if (inFlight || document.hidden) { return; }"
        "inFlight = true;"
        'fetch(url, { credentials: "same-origin", cache: "no-store" })'
        ".then(function (res) {"
        'if (!res.ok) { throw new Error("status " + res.status); }'
        "return res.text();"
        "})"
        ".then(function (t) { apply(t); })"
        ".catch(function () {"
        f'var section = document.getElementById("{STATUS_SECTION_ID}");'
        'if (section) { section.classList.add("stale"); }'
        "})"
        ".then(function () { inFlight = false; });"
        "}"
        "setInterval(update, intervalMs);"
        'if (document.readyState === "loading") {'
        'document.addEventListener("DOMContentLoaded", schedulePendingRetry);'
        "} else { schedulePendingRetry(); }"
        'document.addEventListener("visibilitychange", function () {'
        "if (!document.hidden) { update(); }"
        "});"
        "})();"
        "</script>"
    )


# === 見守りページのタイムラプス一覧 ===

_TIMELAPSE_VISIBLE = 10


def _timelapse_label(item: timelapse_service.Timelapse) -> str:
    """「10/16(金) 朝 07:30〜09:00」。時間帯の指定が無い動画は日付だけ。"""
    label = f"{item.day.month}/{item.day.day}({_WEEKDAYS[item.day.weekday()]})"
    if item.start and item.end:
        part = "朝" if item.start < "1200" else "午後"
        label += f" {part} {item.start[:2]}:{item.start[2:]}〜{item.end[:2]}:{item.end[2:]}"
    return label


def _render_timelapse_card(
    item: timelapse_service.Timelapse, camera_names: dict[str, str], url_prefix: str
) -> str:
    base = f"{url_prefix.rstrip('/')}/{quote(item.filename)}"
    video_url = html.escape(base)
    thumb_url = html.escape(base[: -len(".mp4")] + ".jpg")
    thumb = (
        f'<img class="tl-thumb" src="{thumb_url}" alt="" loading="lazy" width="96" height="54">'
        if item.has_thumbnail
        else '<span class="tl-thumb tl-thumb-none" aria-hidden="true">🎞️</span>'
    )
    poster = f' poster="{thumb_url}"' if item.has_thumbnail else ""
    camera = camera_names.get(item.camera, item.camera)
    size_mb = item.size_bytes / (1024 * 1024)
    return (
        '<details class="tl-card"><summary>'
        f"{thumb}"
        f'<span class="tl-meta"><span class="tl-title">{html.escape(_timelapse_label(item))}</span>'
        f'<span class="tl-sub">{html.escape(camera)} ・ {size_mb:.1f}MB</span></span>'
        "</summary>"
        '<div class="tl-body">'
        f'<video controls playsinline preload="none"{poster} src="{video_url}"></video>'
        f'<a class="tl-save" href="{video_url}" download>⬇️ 保存する</a>'
        "</div></details>"
    )


def _render_timelapse_section(
    items: list[timelapse_service.Timelapse],
    *,
    dashboard_path: str,
    camera_names: dict[str, str],
    show_all: bool = False,
    url_prefix: str = timelapse_service.URL_PREFIX,
) -> str:
    """カメラのページ(`/watch/live`)の「🎞️ タイムラプス」。新しい順で、先頭10件だけ出し、残りは`?tl_all=1`で出す。
    カードをタップするとその場で再生する(動画は開くまで読み込まない)。動画の無いときは案内だけ。"""
    heading = '<div id="timelapse-section"><h2>🎞️ タイムラプス</h2>'
    if not items:
        return heading + '<p class="empty-note">タイムラプスはまだありません(毎日、朝と午後の玄関の動きから自動で作られます)</p></div>'
    shown = items if show_all else items[:_TIMELAPSE_VISIBLE]
    cards = "".join(_render_timelapse_card(i, camera_names, url_prefix) for i in shown)
    watch = f"{html.escape(dashboard_path.rstrip('/'))}/watch/live"
    more = ""
    if len(items) > _TIMELAPSE_VISIBLE:
        if show_all:
            more = f'<div class="tl-more"><a href="{watch}#timelapse-section">最新{_TIMELAPSE_VISIBLE}件だけにする</a></div>'
        else:
            more = (
                f'<div class="tl-more"><a href="{watch}?tl_all=1#timelapse-section">'
                f"さらに{len(items) - _TIMELAPSE_VISIBLE}件を表示</a></div>"
            )
    return f'{heading}<p class="meta">直近{config.RECORDING_RETENTION_DAYS}日分です。タップすると再生します。</p>{cards}{more}</div>'


# === 見守りページ ===

_SNAPSHOT_GLOB_LIMIT = 20
_SNAPSHOT_GALLERY_LIMIT = 8


def _snapshot_names_newest_first() -> list[str]:
    """NAS上のスナップショット画像のファイル名一覧(撮影日時の新しい順)。

    ファイル名は`{カメラ名}_{種別}_{YYYYMMDD_HHMMSS}.jpg`なので、名前順に並べると
    カメラ名の順になってしまう(以前はそうなっており、「最近の写真」が名前順で最後のカメラの
    写真だけになっていた)。末尾の撮影日時で並べる(日時を読めないものは最後)。

    `config.ASSETS_DIR` はNAS上のパスで、遅延解決(モジュール__getattr__)のため
    アクセス時にNAS障害へ触れうる。ページ全体を落とさないよう例外を握りつぶす
    (`home_status_service._cached`と同じ「1箇所の取得失敗で全体を壊さない」方針)。
    """
    try:
        img_dir = os.path.join(config.ASSETS_DIR, "snapshots")
        names = [os.path.basename(p) for p in glob.glob(os.path.join(img_dir, "*.jpg"))]
    except OSError:
        return []
    return sorted(names, key=lambda n: (_snapshot_timestamp(n) or datetime.min, n), reverse=True)


def _list_snapshot_files() -> list[str]:
    """「最近の写真」に使う、新しい順の先頭`_SNAPSHOT_GLOB_LIMIT`件。"""
    return _snapshot_names_newest_first()[:_SNAPSHOT_GLOB_LIMIT]


def latest_snapshot_by_camera(cameras: list[dict[str, Any]]) -> dict[str, str]:
    """カメラごとの一番新しいスナップショットのファイル名(`{カメラid: ファイル名}`。無いカメラは含めない)。

    スナップショットは動きを検知したときに撮られる(`monitors/camera_monitor.py`)ので、
    「今の映像」ではなく「最後に動きを検知したときの写真」。ホームの写真タイルと、
    見守りページのライブ映像の再生前の表示(poster)に使う。
    NAS上の一覧を読むため、時間制限・キャッシュ付き(`home_status_service.cached_with_timeout`)。
    取得できなければ空の辞書。
    """
    names = home_status_service.cached_with_timeout("snapshot_names", _snapshot_names_newest_first) or []
    latest: dict[str, str] = {}
    for cam in cameras:
        prefix = f"{cam['name']}_"
        found = next((n for n in names if n.startswith(prefix)), None)
        if found is not None:
            latest[cam["id"]] = found
    return latest


def _enabled_cameras() -> list[dict[str, Any]]:
    return [{"id": cam["id"], "name": cam["name"]} for cam in config.CAMERAS if cam.get("enabled", True)]


def render_camera_stills(*, dashboard_path: str, snapshot_url_prefix: str) -> str:
    """見守りページの「カメラ」: 各カメラの最後の検知時の写真を横に並べる。タップでそのカメラのライブへ
    (`/watch/live?camera=<id>`。そのカメラだけ再生が始まる)。

    以前はホームにあったが、ホームを1画面に収めるため見守りページの1画面目へ移した。
    ライブ映像はここでは流さない(開くだけでカメラへの接続が始まり、通信量と負荷が増えるため)。
    カメラが1台も無ければ空文字。写真の無いカメラは枠だけ出す(タップでライブへは行ける)。
    """
    cameras = _enabled_cameras()
    if not cameras:
        return ""
    latest = latest_snapshot_by_camera(cameras)
    live = f"{dashboard_path.rstrip('/')}/watch/live"
    tiles = []
    for cam in cameras:
        href = html.escape(f"{live}?{urlencode({'camera': cam['id']})}")
        name = latest.get(cam["id"])
        if name is None:
            picture = '<span class="cam-still-img cam-still-none">写真なし</span>'
            caption = ""
        else:
            url = f"{html.escape(snapshot_url_prefix)}/{html.escape(quote(name))}"
            picture = f'<img class="cam-still-img" src="{url}" alt="" loading="lazy">'
            moment = _snapshot_timestamp(name)
            caption = (
                f'<span class="cam-still-time">{html.escape(home_status_service.format_short_timestamp(moment))}</span>'
                if moment is not None else ""
            )
        tiles.append(
            f'<a class="cam-still" href="{href}">{picture}'
            f'<span class="cam-still-name">{html.escape(cam["name"])}</span>{caption}</a>'
        )
    return (
        '<div class="cam-stills-wrap">'
        '<p class="meta cam-stills-note">最後に動きを検知したときの写真です。タップするとライブ映像を開きます。</p>'
        f'<div class="cam-stills">{"".join(tiles)}</div>'
        "</div>"
    )


def resolve_snapshot_path(filename: str) -> str | None:
    """スナップショットの1ファイルを安全に解決する(パストラバーサル対策)。

    見つからない/`filename`が`snapshots`配下からはみ出す場合は None を返す。
    """
    try:
        base_dir = os.path.realpath(os.path.join(config.ASSETS_DIR, "snapshots"))
    except OSError:
        return None
    candidate = os.path.realpath(os.path.join(base_dir, filename))
    if os.path.commonpath([base_dir, candidate]) != base_dir:
        return None
    if not os.path.isfile(candidate):
        return None
    return candidate


# ファイル名末尾の撮影日時(`monitors/camera_monitor.py`の`save_image_from_stream`が
# `{カメラ名}_{種別}_{YYYYMMDD_HHMMSS}.jpg`の形式で付与する)。カメラ名に`_`を含みうる
# ため、位置ではなく末尾のこのパターンで抽出する。
_SNAPSHOT_TIMESTAMP_RE = re.compile(r"_(\d{8}_\d{6})\.jpg$")


def _snapshot_timestamp(filename: str) -> datetime | None:
    """スナップショットのファイル名から撮影日時を取り出す(形式が違えば None)。"""
    m = _SNAPSHOT_TIMESTAMP_RE.search(filename)
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1), "%Y%m%d_%H%M%S")  # noqa: DTZ007
    except ValueError:
        return None


def _render_snapshot_gallery(snapshot_url_prefix: str) -> str:
    """カメラのスナップショット一覧。

    以前は`<img>`を並べるだけで、タップしても拡大できず・いつの写真かも
    分からなかった。各画像を元ファイルへの`<a target="_blank">`にしてタップで
    拡大表示できるようにし、ファイル名から撮影日時を取り出してキャプションに出す。
    """
    files = _list_snapshot_files()[:_SNAPSHOT_GALLERY_LIMIT]
    if not files:
        return '<p class="empty-note">写真なし</p>'
    items = []
    for name in files:
        url = f"{html.escape(snapshot_url_prefix)}/{html.escape(name)}"
        moment = _snapshot_timestamp(name)
        caption = (
            f'<span class="snapshot-caption">'
            f'{html.escape(home_status_service.format_short_timestamp(moment))}</span>'
            if moment is not None else ""
        )
        items.append(
            f'<a class="snapshot-item" href="{url}" target="_blank" rel="noopener">'
            f'<img src="{url}" loading="lazy" alt="スナップショット">'
            f"{caption}</a>"
        )
    return f'<div class="snapshot-grid">{"".join(items)}</div>'


# センサーが記録する状態の値 → 画面に出す言葉。以前は `open`/`close`/`detected` がそのまま表に出て、
# まとめた行の「開 → 閉（N秒）」だけが日本語で混在していた。表にない値はそのまま出す。
_STATE_LABELS: dict[str, str] = {
    "open": "開いた",
    "close": "閉じた",
    "closed": "閉じた",
    "timeoutnotclose": "開けっぱなし",
    "detected": "動きを検知",
    "not_detected": "検知なし",
    "on": "動きを検知",
    "off": "検知なし",
}
_STATE_COLUMNS = ("contact_state", "movement_state")


def state_label(value: Any) -> str:
    """`contact_state`/`movement_state` の値を表示用の言葉にする(欠損は空文字、未知の値はそのまま)。"""
    if value is None or pd.isna(value):
        return ""
    text = str(value)
    return _STATE_LABELS.get(text.strip().lower(), text)


def _render_simple_table(df: pd.DataFrame, columns: dict[str, str], *, limit: int = 50) -> str:
    """スマホ向けの簡易テーブル(列を絞り、時刻は相対表記に、センサーの状態は日本語にする)。"""
    available = {src: label for src, label in columns.items() if src in df.columns}
    if df.empty or not available:
        return '<p class="empty-note">表示できるデータがありません</p>'

    rows = df.head(limit)
    head = "".join(f"<th>{html.escape(label)}</th>" for label in available.values())
    body_rows = []
    for _, row in rows.iterrows():
        cells = []
        for src in available:
            value = row[src]
            if src == "timestamp":
                text = home_status_service.format_relative_time(value)
                if text and home_status_service.format_short_timestamp(value):
                    text = f"{home_status_service.format_short_timestamp(value)} ({text})"
            elif src in _STATE_COLUMNS:
                text = state_label(value)
            else:
                text = "" if pd.isna(value) else str(value)
            cells.append(f"<td>{html.escape(text)}</td>")
        body_rows.append(f"<tr>{''.join(cells)}</tr>")
    return f'<table class="simple-table"><thead><tr>{head}</tr></thead><tbody>{"".join(body_rows)}</tbody></table>'


# 見守りページのログ表で常時表示する件数。残りは<details>で折りたたむ。
_LOG_TABLE_VISIBLE_ROWS = 5


def _render_collapsible_log_table(
    df: pd.DataFrame, columns: dict[str, str], *, visible: int = _LOG_TABLE_VISIBLE_ROWS, limit: int = 50
) -> str:
    """`_render_simple_table`を、先頭`visible`件だけ常時表示し残りを`<details>`で
    折りたたむ形に拡張する。

    **(UI改善)** 防犯ログ・センサーログが縦に長く連なりスクロールが大変だった問題の
    改善。全件は引き続き`limit`件まで読み込み、隠れているだけでデータ自体は減らさない。
    """
    if df.empty or not any(col in df.columns for col in columns):
        return _render_simple_table(df, columns, limit=limit)

    head_html = _render_simple_table(df.head(visible), columns, limit=visible)
    rest_df = df.iloc[visible:limit]
    if rest_df.empty:
        return head_html
    rest_html = _render_simple_table(rest_df, columns, limit=len(rest_df))
    return f"{head_html}<details><summary>さらに{len(rest_df)}件を表示</summary>{rest_html}</details>"


def sensor_state_change_log(df: pd.DataFrame) -> pd.DataFrame:
    """センサーログを「開閉/動体センサーの状態が変わった行」だけに絞る(新しい順で返す)。

    **(UI改善)** 見守りページのセンサーログは`location`だけで絞っていたため、温湿度計
    (Meter)や電力プラグ(炊飯器など)が5分おきに残す定期記録も並び、開閉・動体の
    重要なログが埋もれていた。

    - `contact_state`/`movement_state`のどちらも持たない行(温湿度・電力の定期記録)は除く。
    - 残った行も、同じ機器(`device_id`。無ければ`friendly_name`)で直前の行と状態が同じなら除く(最初の行は残す)。
      取得範囲(`load_sensor_data`のlimit)の外にある過去の状態は分からないため、範囲内で
      最も古い行は常に「変化」として残る。
    - **(UI改善)** 人感センサー(SwitchBotのWoPresence)は、検知が終わるたびに`not_detected`も
      記録する(Webhookは検知結果を`contact_state`に入れる)。`detected`と`not_detected`が
      短い間隔で入れ替わると、状態が毎回変わるため上の重複除去では減らず、ログが毎分
      並んでいた。「動きを検知した」ことだけが知りたいので、`not_detected`の行は
      **重複除去のあとで**除く(先に除くと、`detected`→`not_detected`→`detected`の
      2回目の検知が「同じ状態の連続」として消えてしまう)。結果として、人感センサーは
      「検知が始まった行」だけが残る。開閉センサー(`open`/`close`等)・カメラ(`movement_state`)
      には影響しない。
    """
    state_cols = [c for c in ("contact_state", "movement_state") if c in df.columns]
    if df.empty or not state_cols or "timestamp" not in df.columns:
        return df.iloc[0:0]

    states = df[state_cols].apply(lambda col: col.fillna("").astype(str).str.strip())
    kept = df[(states != "").any(axis=1)]
    if kept.empty:
        return kept
    ordered = kept.sort_values("timestamp", kind="stable")
    # 機器の識別は`device_id`(無ければ`friendly_name`)。どちらも無ければ機器を区別できないため
    # 状態の絞り込みだけを行い、重複の除去はしない。
    device_col = next((c for c in ("device_id", "friendly_name") if c in ordered.columns), None)
    if device_col is None:
        return _drop_presence_cleared(ordered).sort_values("timestamp", ascending=False, kind="stable")
    key = states.loc[ordered.index].agg("|".join, axis=1)
    previous = key.groupby(ordered[device_col]).shift()
    changed = previous.isna() | (previous != key)
    return _drop_presence_cleared(ordered[changed]).sort_values("timestamp", ascending=False, kind="stable")


# 人感センサーが「検知が終わった」ときに`contact_state`へ記録する値(Webhookは小文字化して保存する)。
_PRESENCE_CLEARED_STATE = "not_detected"


def _drop_presence_cleared(df: pd.DataFrame) -> pd.DataFrame:
    """人感センサーの「検知なし(`not_detected`)」の行を除く。`sensor_state_change_log`専用。"""
    if "contact_state" not in df.columns:
        return df
    cleared = df["contact_state"].fillna("").astype(str).str.strip().str.lower() == _PRESENCE_CLEARED_STATE
    return df[~cleared]


# 「開 → 閉」を1行にまとめる上限秒数(この秒数ちょうどを含む)。
_OPEN_CLOSE_MERGE_SECONDS = 60


def merge_open_close_events(df: pd.DataFrame) -> pd.DataFrame:
    """開閉センサーの「open」の直後(同じ機器で`_OPEN_CLOSE_MERGE_SECONDS`秒以内)に
    「close」が来た組を、1行(開いた時刻の行)にまとめる。新しい順で返す。

    **(UI改善)** ドアを開けて閉める1回の出入りが、開いた行と閉じた行の2行に分かれて
    ログが長くなっていた。まとめた行の`contact_state`は「開 → 閉（N秒）」にする。

    - まとめるのは「open → close」の向きだけ。「close → open」や`timeoutnotclose`
      (開けっぱなし)、人感センサー(`detected`)は対象外で、そのまま別行で残す。
    - 機器の識別は`sensor_state_change_log`と同じ(`device_id`、無ければ`friendly_name`)。
      「直後」は同じ機器の次の行で、他の機器の行は間に挟まっていても関係しない。
    - `movement_state`が入っている行は(開閉以外の情報を持つため)まとめない。
    - `sensor_state_change_log`の出力(機器ごとに状態が変わった行だけ)を想定する。
    - `timestamp`が日時型でない・必要な列が無い場合は何もせずそのまま返す。
    """
    if (
        df.empty
        or "contact_state" not in df.columns
        or "timestamp" not in df.columns
        or not pd.api.types.is_datetime64_any_dtype(df["timestamp"])
    ):
        return df
    device_col = next((c for c in ("device_id", "friendly_name") if c in df.columns), None)
    if device_col is None:
        return df

    ordered = df.sort_values("timestamp", kind="stable")
    state = ordered["contact_state"].fillna("").astype(str).str.strip().str.lower()
    if "movement_state" in ordered.columns:
        has_movement = ordered["movement_state"].fillna("").astype(str).str.strip() != ""
    else:
        has_movement = pd.Series(False, index=ordered.index)
    device = ordered[device_col]

    next_state = state.groupby(device).shift(-1)
    next_has_movement = has_movement.groupby(device).shift(-1, fill_value=False).astype(bool)
    elapsed = ordered["timestamp"].groupby(device).shift(-1) - ordered["timestamp"]
    pair_start = (
        (state == "open")
        & (next_state == "close")
        & ~has_movement
        & ~next_has_movement
        & (elapsed <= pd.Timedelta(seconds=_OPEN_CLOSE_MERGE_SECONDS))
    )
    if not pair_start.any():
        return df

    # 組の「close」側は、同じ機器の1つ前の行が組の開始である行。
    pair_end = pair_start.groupby(device).shift(1, fill_value=False).astype(bool)

    merged = ordered.copy()
    merged["contact_state"] = merged["contact_state"].astype(object)
    seconds = elapsed.dt.total_seconds().round().astype("Int64")
    for idx in merged.index[pair_start]:
        merged.at[idx, "contact_state"] = f"開 → 閉（{int(seconds.at[idx])}秒）"
    return merged[~pair_end].sort_values("timestamp", ascending=False, kind="stable")


_RECORDING_BADGES = {
    "ok": ("rec-ok", "● 録画中"),
    "stalled": ("rec-bad", "✕ 録画停止"),
    "missing": ("rec-bad", "✕ 録画なし"),
}


def _render_camera_selector(
    cameras: list[dict[str, Any]],
    *,
    posters: dict[str, str] | None = None,
    snapshot_url_prefix: str = "",
    recording: list[dict[str, Any]] | None = None,
) -> str:
    """カメラのタイル一覧。**ライブ映像はタップしたカメラだけ**再生する。

    以前はページを開いた時点で全台のライブ(HLS)を同時に始めていた。ログを見たいだけのときも
    全台分のffmpegとカメラへの接続が立ち上がり、外出先では通信量も増える。再生前は最後の検知時の
    写真(`posters`=`latest_snapshot_by_camera`)を見せ、「▶ ライブを見る」で1台ずつ始める
    (`static/dashboard/camera.js`。別のカメラを始めると前のカメラは止まる)。
    カメラが2台以上あるときは、一覧の上に「▶ 全部まとめて見る」ボタンを置く。押すと全台を同時に再生し、
    ボタンは「■ すべて止める」に変わる。

    接続できないときは「接続できません」と「もう一度試す」を出す(以前は黒い枠で読み込み中の
    表示が回り続けるだけだった)。`recording`(カメラごとの録画の状態)があれば名前の横に出す。

    #1239: タイルに録画の状態(`data-recording`)を持たせ、`camera.js` が接続できなかったときの文言に
    見当を添える(録画も止まっていれば「カメラが止まっている可能性」、録画中なら「時間をおいて」)。
    失敗の表示には、そのカメラの最新の写真(無ければこのページの「最近の写真」)へのリンクを置く。
    """
    if not cameras:
        return '<p class="empty-note">カメラが登録されていません</p>'
    posters = posters or {}
    states = {r["id"]: r["state"] for r in (recording or [])}
    tiles = []
    for cam in cameras:
        poster_name = posters.get(cam["id"])
        poster = (
            f' poster="{html.escape(snapshot_url_prefix)}/{html.escape(quote(poster_name))}"' if poster_name else ""
        )
        badge = ""
        if cam["id"] in states:
            css, text = _RECORDING_BADGES.get(states[cam["id"]], ("", ""))
            badge = f'<span class="rec-badge {css}">{text}</span>' if text else ""
        cam_id = html.escape(cam["id"])
        photo_href = (
            f"{html.escape(snapshot_url_prefix)}/{html.escape(quote(poster_name))}" if poster_name else "#recent-photos"
        )
        photo_target = ' target="_blank" rel="noopener"' if poster_name else ""
        recording_attr = html.escape(states.get(cam["id"], ""))
        tiles.append(
            f'<div class="camera-tile" data-state="idle" data-camera-id="{cam_id}" data-recording="{recording_attr}">'
            f'<div class="camera-name">{html.escape(cam["name"])}{badge}</div>'
            '<div class="camera-video-box">'
            f'<video class="camera-video" data-camera-id="{cam_id}" muted playsinline preload="none"{poster}></video>'
            '<button type="button" class="camera-overlay camera-play">▶ ライブを見る</button>'
            '<div class="camera-overlay camera-loading" role="status">接続しています…</div>'
            '<div class="camera-overlay camera-error" role="alert">'
            '<p class="camera-error-text">接続できません</p>'
            '<button type="button" class="camera-retry">もう一度試す</button>'
            f'<a class="camera-photo-link" href="{photo_href}"{photo_target}>最近の写真を見る</a>'
            "</div>"
            "</div></div>"
        )
    # 2台以上あるときだけ「全部まとめて見る」を出す(押したときだけ全台を同時に再生する。ラベルの
    # 切り替え・停止は camera.js)。ふだんは1台ずつにしているのは、開くだけ・1台見たいだけのときに
    # 全台分のカメラ接続を立ち上げないため。
    all_button = (
        '<button type="button" class="camera-all" id="cameraAllBtn" aria-pressed="false">▶ 全部まとめて見る</button>'
        if len(cameras) >= 2 else ""
    )
    return f'{all_button}<div class="camera-grid">{"".join(tiles)}</div>'


def _camera_script() -> str:
    """同梱のhls.jsのあとに`camera.js`を読む。"""
    return _script_tag("hls.light.min.js") + _script_tag("camera.js")




def parse_log_date(value: str | None) -> date | None:
    """`?date=YYYY-MM-DD`を`date`にする。未指定・形式不正は None(=絞り込みなし)。"""
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _sensor_device_options(*frames: pd.DataFrame) -> list[tuple[str, str]]:
    """センサーログの機器フィルタの選択肢`(値, 表示名)`を、表示名の昇順で返す。
    値は`device_id`(無ければ`friendly_name`)。同じ値は1つにまとめる。"""
    options: dict[str, str] = {}
    for frame in frames:
        if frame.empty or "friendly_name" not in frame.columns:
            continue
        key_col = "device_id" if "device_id" in frame.columns else "friendly_name"
        for key, name in frame[[key_col, "friendly_name"]].drop_duplicates().itertuples(index=False):
            if pd.notna(key) and pd.notna(name) and str(key) not in options:
                options[str(key)] = str(name)
    return sorted(((k, v) for k, v in options.items()), key=lambda kv: kv[1])


def _filter_by_device(df: pd.DataFrame, device: str | None) -> pd.DataFrame:
    """`_sensor_device_options`と同じキー(`device_id`、無ければ`friendly_name`)で機器を絞る。"""
    if not device or df.empty:
        return df
    key_col = "device_id" if "device_id" in df.columns else "friendly_name"
    if key_col not in df.columns:
        return df
    return df[df[key_col].astype(str) == device]


def _render_log_date_filter(
    dashboard_path: str,
    selected_date: date | None,
    device_options: list[tuple[str, str]] | None = None,
    selected_device: str | None = None,
    *,
    page: str = "watch",
) -> str:
    """防犯ログ・センサーログ共通の絞り込み(GETフォーム。JS不要)。
    送信後にログの位置へ戻れるよう、遷移先にフラグメント`#log-filter`を付ける。

    **(新機能)** 日付に加えて、センサーログを機器(`device_options`)で絞れる。
    日付と機器は組み合わせられ、どちらか一方だけでも絞り込める(防犯ログは日付だけに従う)。
    `page` は送信先(ダッシュボード直下からのパス。見守りの詳細画面 `watch/takasago` 等)。
    """
    watch_path = f"{html.escape(dashboard_path.rstrip('/'))}/{html.escape(page)}"
    value = selected_date.isoformat() if selected_date else ""
    device_name = dict(device_options or []).get(selected_device or "")
    active = selected_date is not None or device_name is not None
    clear_link = f'<a class="log-filter-clear" href="{watch_path}#log-filter">クリア</a>' if active else ""
    select_html = ""
    if device_options:
        opts = ['<option value="">すべての機器</option>'] + [
            f'<option value="{html.escape(k)}"{" selected" if k == selected_device else ""}>{html.escape(v)}</option>'
            for k, v in device_options
        ]
        select_html = f'<select name="device" aria-label="センサーの機器">{"".join(opts)}</select>'
    parts = []
    if selected_date:
        parts.append(f'{selected_date.strftime("%Y/%m/%d")} のログを全件表示')
    if device_name:
        parts.append(f"「{html.escape(device_name)}」だけ表示")
    # #1238: 機器を選べない画面(防犯ログ)では、説明に「機器」を出さない。
    hint = "日付や機器を選ぶと、ログを絞り込みます" if device_options else "日付を選ぶと、その日のログを全件表示します"
    note = (
        f'<p class="meta">{" ・ ".join(parts)}しています</p>'
        if parts
        else f'<p class="meta">{hint}</p>'
    )
    return (
        '<div id="log-filter">'
        f'<form class="log-filter" method="get" action="{watch_path}#log-filter">'
        f'<input type="date" name="date" value="{value}" aria-label="ログの日付">'
        f"{select_html}"
        '<button type="submit">絞り込み</button>'
        f"{clear_link}"
        "</form>"
        f"{note}"
        "</div>"
    )


# ヒートマップの色段階の下限(1時間あたりの回数)。0回は「動きなし」。
_HEATMAP_LEVEL_THRESHOLDS = (1, 3, 10)  # 1〜2回=薄い赤 / 3〜9回=中間の赤 / 10回以上=濃い赤
_HEATMAP_LEVEL_LABELS = ("動きなし", "1〜2回", "3〜9回", "10回以上")


def hourly_activity_counts(df: pd.DataFrame, day: date) -> dict[str, list[int]]:
    """`day`(JST)の機器別・時間別(0〜23時)の件数を返す。キーは機器の表示名(無ければ「不明」)。

    入力は`sensor_state_change_log`(+`merge_open_close_events`)の出力を想定する
    (状態が変わった行だけ。開→閉は1行にまとまっている)。1行を1回として数える。
    `timestamp`が日時型でない・必要な列が無い場合は空を返す。
    """
    if df.empty or "timestamp" not in df.columns or "friendly_name" not in df.columns:
        return {}
    if not pd.api.types.is_datetime64_any_dtype(df["timestamp"]):
        return {}
    on_day = df[df["timestamp"].dt.date == day]
    counts: dict[str, list[int]] = {}
    for name, hour in zip(on_day["friendly_name"], on_day["timestamp"].dt.hour):
        key = "不明" if pd.isna(name) else str(name)
        counts.setdefault(key, [0] * 24)[int(hour)] += 1
    return counts


def _total_hourly_counts(df: pd.DataFrame, day: date) -> list[int]:
    """全機器を合算した時間別(0〜23時)の件数。"""
    per_device = hourly_activity_counts(df, day)
    return [sum(c[h] for c in per_device.values()) for h in range(24)]


# ヒートマップ(0〜23時の24列)の上に出す時刻の目盛り(0/6/12/18/24時)。「今日の動き」・温湿度の
# 30日の推移・拠点を並べる表示で共通。
_HOUR_AXIS_TICKS = (
    "".join(f'<span style="left:{h / 24 * 100:.2f}%">{h}</span>' for h in (0, 6, 12, 18)) + '<span style="left:100%">24</span>'
)


def _heatmap_level(count: int) -> int:
    """件数 → 色段階(0=なし、1=薄い赤、2=中間、3=濃い赤)。"""
    return sum(count >= t for t in _HEATMAP_LEVEL_THRESHOLDS)


# === ホームの温湿度ヒートマップ(過去30日) ===

# 拠点の定義(拠点名・`?hm_loc=`のキー・並び順)は `home_status_service.CLIMATE_SITES` が唯一の定義元。
CLIMATE_LOCATIONS = home_status_service.CLIMATE_LOCATIONS
_CLIMATE_LOCATION_KEYS = home_status_service.CLIMATE_LOCATION_KEYS
_CLIMATE_KEY_LOCATIONS = {key: name for name, key in _CLIMATE_LOCATION_KEYS.items()}
CLIMATE_METRICS = ("temp", "hum", "act", "car")
CLIMATE_DEFAULT_LOCATION = "伊丹"
CLIMATE_DEFAULT_METRIC = "temp"
CLIMATE_DEFAULT_SOURCE = "security"
# 表示の切り替え(`?hm_view=`)。days=1つの拠点の過去30日(行=日付)、day=1日分を拠点ごとに並べる(行=拠点)。
CLIMATE_VIEWS = ("days", "day")
CLIMATE_DEFAULT_VIEW = "days"
_CLIMATE_VIEW_LABELS = {"days": "📅 30日の推移", "day": "🏘️ 拠点を並べる"}
_CLIMATE_METRIC_LABELS = {"temp": "🌡️ 温度", "hum": "💧 湿度", "act": "🏃 動き", "car": "🚗 車"}
_CLIMATE_METRIC_COLUMNS = {"temp": "temp_avg", "hum": "hum_avg"}
_CLIMATE_METRIC_UNITS = {"temp": "℃", "hum": "%"}
# 段階の境界(各値未満の段階 → 最後だけ以上)。
# 温度は5℃刻みの8段階(5/10/15/20/25/30/35℃)。以前は15/20/25/30℃の5段階で、冬の寝室のような
# 10℃前後の部屋も「〜15℃」の1色にまとまって寒さの違いが分からなかった。色は20℃を境に、
# 寒い側=青(寒いほど濃い)・暑い側=赤(暑いほど濃い)のグラデーション(`--ct-0`〜`--ct-7`)。
# 湿度=30/40/60/70%の5段階(`--cl-0`〜`--cl-4`)。
_CLIMATE_THRESHOLDS = {"temp": (5.0, 10.0, 15.0, 20.0, 25.0, 30.0, 35.0), "hum": (30.0, 40.0, 60.0, 70.0)}
_CLIMATE_LEGENDS = {
    "temp": ("〜5℃", "5〜10℃", "10〜15℃", "15〜20℃", "20〜25℃", "25〜30℃", "30〜35℃", "35℃〜"),
    "hum": ("〜30%", "30〜40%", "40〜60%", "60〜70%", "70%〜"),
}
# マスの色のCSSクラス・変数の接頭辞(温度と湿度で段階の数が違うため別にする)
_CLIMATE_CLASS_PREFIX = {"temp": "ct", "hum": "cl"}
_WEEKDAYS = "月火水木金土日"


def parse_climate_location(value: str | None) -> str:
    """`?hm_loc=`の値(`itami`/`itami_wic`/`takasago`/`nagaokakyo`。`CLIMATE_SITES`のキー)。それ以外は既定(伊丹)。"""
    return _CLIMATE_KEY_LOCATIONS.get(value or "", CLIMATE_DEFAULT_LOCATION)


def parse_climate_metric(value: str | None) -> str:
    """`?hm_metric=`の値。`temp`/`hum`/`act`/`car`以外は既定(温度)。"""
    return value if value in CLIMATE_METRICS else CLIMATE_DEFAULT_METRIC


def parse_climate_view(value: str | None) -> str:
    """`?hm_view=`の値。`days`(30日の推移)/`day`(拠点を並べる)以外は既定(30日の推移)。"""
    return value if value in CLIMATE_VIEWS else CLIMATE_DEFAULT_VIEW


def parse_climate_date(value: str | None, today: date, days: int = 30) -> date:
    """`?hm_date=`(拠点を並べる日。YYYY-MM-DD)。不正な値・過去`days`日の範囲外は今日。"""
    try:
        day = date.fromisoformat(value) if value else today
    except ValueError:
        return today
    return day if today - timedelta(days=days - 1) <= day <= today else today


def parse_climate_source(value: str | None) -> str:
    """`?hm_src=`(動きの対象)の値。`HEATMAP_SOURCES`以外は既定(防犯)。"""
    return value if value in HEATMAP_SOURCES else CLIMATE_DEFAULT_SOURCE


def activity_hourly_grids(df: pd.DataFrame) -> dict[str, dict[str, list[int]]]:
    """動きを`{対象: {日付(YYYY-MM-DD): [0〜23時の回数]}}`に集計する(過去30日の動きヒートマップ用)。

    数え方は「📊 今日の動き」と同じ(`activity_source_frames`: 防犯=カメラの動体検知、高砂・伊丹=
    状態が変わった行を開→閉でまとめたもの)。入力は`analysis_service.load_activity_events`の戻り値。
    記録のない日は含めない(描画側が0回として扱う)。"""
    grids: dict[str, Any] = {src: {} for src in HEATMAP_SOURCES}
    if df.empty:
        return grids
    for src, frame in activity_source_frames(df).items():
        grids[src] = _hourly_counts(frame)
    # 機器別(各対象の機器ごとの同じ集計)。キー"devices"={対象: {機器キー: {"name", "grid"}}}。
    # 数え方は見守り詳細画面の機器絞り込み(`activity_source_frames(df, device)`)と同じ。
    devices: dict[str, dict[str, dict[str, Any]]] = {src: {} for src in HEATMAP_SOURCES}
    base = activity_source_frames(df)
    option_frames = {
        "security": base["security"],
        **{
            src: sensor_state_change_log(df[df["location"] == loc]) if "location" in df.columns else df.iloc[0:0]
            for src, loc in (("takasago", "高砂"), ("itami", "伊丹"))
        },
    }
    for src, opt_frame in option_frames.items():
        for key, name in _sensor_device_options(opt_frame):
            if src == "security":
                frame = _filter_by_device(base["security"], key)
            else:
                frame = activity_source_frames(df, key)[src]
            grid = _hourly_counts(frame)
            if grid:
                devices[src][key] = {"name": name, "grid": grid}
    grids["devices"] = devices
    return grids


def _hourly_counts(frame: pd.DataFrame) -> dict[str, list[int]]:
    """行を`{日付: [0〜23時の回数]}`に数える(`timestamp`が日時でなければ空)。"""
    grid: dict[str, list[int]] = {}
    if frame.empty or "timestamp" not in frame.columns or not pd.api.types.is_datetime64_any_dtype(frame["timestamp"]):
        return grid
    counts = frame.groupby([frame["timestamp"].dt.date, frame["timestamp"].dt.hour]).size()
    for (day, hour), n in counts.items():
        grid.setdefault(day.isoformat(), [0] * 24)[int(hour)] = int(n)
    return grid


def _climate_location(device_id: Any, device_name: Any) -> str | None:
    """機器の拠点(None はヒートマップに含めない)。判定はカードと同じ `home_status_service.climate_location`。"""
    return home_status_service.climate_location(device_id, device_name)


def _climate_level(value: float, metric: str) -> int:
    """値 → 色段階(温度=0〜7、湿度=0〜4)。"""
    return sum(value >= t for t in _CLIMATE_THRESHOLDS[metric])


def _climate_class(value: float, metric: str) -> str:
    """値 → マスのCSSクラス(温度=`ct-0`〜`ct-7`、湿度=`cl-0`〜`cl-4`)。"""
    return f"{_CLIMATE_CLASS_PREFIX[metric]}-{_climate_level(value, metric)}"


def _climate_site_label(location: str) -> str:
    """拠点を並べる表示の行の見出し。部屋は「伊丹(WIC)」→「伊丹 WIC」(行の見出しの幅に収める)。"""
    return location.replace("(", " ").replace(")", "")


def climate_hourly_grid(df: pd.DataFrame, location: str, metric: str) -> dict[str, list[float | None]]:
    """拠点の`日付 → 0〜23時の平均値(記録なしは None)`。同じ拠点の複数機器は記録数で重み付けして平均する。"""
    column = _CLIMATE_METRIC_COLUMNS[metric]
    required = {"date", "hour", "device_id", "device_name", "n", column}
    if df.empty or not required.issubset(df.columns):
        return {}
    keep = [_climate_location(i, n) == location for i, n in zip(df["device_id"], df["device_name"])]
    part = df[keep].dropna(subset=[column])
    if part.empty:
        return {}
    part = part.assign(_w=part[column] * part["n"])
    grouped = part.groupby(["date", "hour"]).agg(w=("_w", "sum"), n=("n", "sum"))
    grid: dict[str, list[float | None]] = {}
    for (day, hour), row in grouped.iterrows():
        h = int(hour)
        if 0 <= h <= 23 and row["n"] > 0:
            grid.setdefault(str(day), [None] * 24)[h] = float(row["w"] / row["n"])
    return grid


def _climate_switch(
    dashboard_path: str,
    *,
    location: str,
    metric: str,
    source: str,
    locations: list[str],
    view: str = CLIMATE_DEFAULT_VIEW,
    day: date | None = None,
    today: date | None = None,
    days: int = 30,
    devices: list[tuple[str, str]] | None = None,
    device: str | None = None,
) -> str:
    """指標(温度/湿度/動き)と、その対象(温度・湿度=拠点、動き=防犯/高砂/伊丹)の切り替えリンク(JS不要)。
    選んだ組み合わせは`?hm_loc=&hm_metric=[&hm_src=][&hm_view=day&hm_date=]`で持つ
    (`hm_src`は既定の防犯のとき、`hm_view`/`hm_date`は30日の推移のとき省く)。

    温度・湿度では表示(30日の推移/拠点を並べる)の切り替えも出す。拠点を並べる表示では、
    拠点の切り替えの代わりに前後の日への移動(過去`days`日の範囲内)を出す。"""
    # ヒートマップは「くらし」ページにある(以前はホーム)
    base = dashboard_path.rstrip("/") + "/life"
    def link(
        label: str, loc: str, met: str, src: str, current: bool,
        vw: str = CLIMATE_DEFAULT_VIEW, dt: date | None = None, dev: str | None = None,
    ) -> str:
        query = {"hm_loc": _CLIMATE_LOCATION_KEYS[loc], "hm_metric": met}
        if src != CLIMATE_DEFAULT_SOURCE:
            query["hm_src"] = src
        if dev:
            query["hm_dev"] = dev
        if vw != CLIMATE_DEFAULT_VIEW:
            query["hm_view"] = vw
            if dt is not None and dt != today:
                query["hm_date"] = dt.isoformat()
        attr = ' aria-current="true"' if current else ""
        return f'<a href="{html.escape(base)}?{html.escape(urlencode(query))}#climate-heatmap"{attr}>{html.escape(label)}</a>'

    if metric == "car":
        view = CLIMATE_DEFAULT_VIEW
        targets = []  # 車は1台だけなので、対象の切り替えは無い
    elif metric == "act":
        view = CLIMATE_DEFAULT_VIEW
        targets = [link(_HEATMAP_SOURCE_LABELS[s], location, metric, s, s == source) for s in HEATMAP_SOURCES]
    elif view == "day" and day is not None and today is not None:
        targets = []
        prev_day, next_day = day - timedelta(days=1), day + timedelta(days=1)
        if prev_day >= today - timedelta(days=days - 1):
            targets.append(link(f"‹ {prev_day.month}/{prev_day.day}", location, metric, source, False, view, prev_day))
        targets.append(link(
            f"{day.month}/{day.day}({_WEEKDAYS[day.weekday()]})", location, metric, source, True, view, day))
        if next_day <= today:
            targets.append(link(f"{next_day.month}/{next_day.day} ›", location, metric, source, False, view, next_day))
    else:
        targets = [link(loc, loc, metric, source, loc == location) for loc in locations]
    metrics = [link(_CLIMATE_METRIC_LABELS[m], location, m, source, m == metric, view, day) for m in CLIMATE_METRICS]

    def row(label: str, links: list[str]) -> str:
        # #1232: 各段の左に、何を切り替える段かの見出しを付ける(以前は同じ見た目のボタンが最大4段並ぶだけだった)。
        return (
            f'<div class="climate-switch" role="group" aria-label="{html.escape(label)}">'
            f'<span class="climate-switch-label">{html.escape(label)}</span>{"".join(links)}</div>'
        )

    views = ""
    if metric not in ("act", "car"):
        views = row("表示", [
            link(_CLIMATE_VIEW_LABELS[v], location, metric, source, v == view, v, day) for v in CLIMATE_VIEWS
        ])
    # 「拠点を並べる」ときは同じ位置の段が日付の移動になるので、見出しで「日付」と分かるようにする。
    target_label = "日付" if metric not in ("act", "car") and view == "day" else "場所"
    target_row = row(target_label, targets) if targets else ""
    device_row = ""
    if metric == "act" and devices and len(devices) >= 2:
        # 機器が1台だけの対象は「すべて」と同じなので出さない
        device_links = [link("すべて", location, metric, source, not device)] + [
            link(name, location, metric, source, key == device, dev=key) for key, name in devices
        ]
        device_row = row("機器", device_links)
    return (
        f"{row('見るもの', metrics)}"
        f"{views}"
        f"{target_row}"
        f"{device_row}"
    )


def _heat_cell(css_class: str, tip: str) -> str:
    """くらしのヒートマップのマス1つ(#1231)。

    以前は `title` だけで値を持っており、スマホ・タブレットではタップしても何も出なかった。
    `data-tip` を `static/dashboard/heatmap.js` が読み、タップしたマスの日時と値をヒートマップの上の1行
    (`.climate-readout`)に出す。読み上げ用に `role="img"` と `aria-label` も付ける(`title` はPCのマウス用に残す)。
    """
    tip_attr = html.escape(tip)
    return (
        f'<div class="climate-cell {css_class}" title="{tip_attr}" data-tip="{tip_attr}"'
        f' role="img" aria-label="{tip_attr}"></div>'
    )


# ヒートマップの上の、タップしたマスの値を出す1行(#1231)。JSが無いときは案内のまま。
_CLIMATE_READOUT = (
    '<p class="climate-readout" role="status" aria-live="polite">'
    "マスをタップすると、その日時の値がここに出ます</p>"
)


def _climate_cell(day: date, hour: int, value: float | None, metric: str, now: datetime, unit: str) -> str:
    """温度・湿度のマス1つ。まだ来ていない時間・記録なしは枠線だけ。"""
    tip = f"{day.month}/{day.day} {hour}時台"
    if day == now.date() and hour > now.hour:
        return _heat_cell("cl-none", f"{tip}: まだ先です")
    if value is None:
        return _heat_cell("cl-none", f"{tip}: 記録なし")
    return _heat_cell(_climate_class(value, metric), f"{tip}: {value:.1f}{unit}")


def render_home_climate_heatmap(
    df: pd.DataFrame,
    now: datetime,
    *,
    dashboard_path: str,
    location: str = CLIMATE_DEFAULT_LOCATION,
    metric: str = CLIMATE_DEFAULT_METRIC,
    days: int = 30,
    activity: dict[str, dict[str, list[int]]] | None = None,
    source: str = CLIMATE_DEFAULT_SOURCE,
    view: str = CLIMATE_DEFAULT_VIEW,
    day: date | None = None,
    car_away: dict[str, list[float | None]] | None = None,
    device: str | None = None,
) -> str:
    """「くらし」ページの「過去30日の温度/湿度/動き/車」ヒートマップ。行=日付(新しい日が上)、列=0〜23時。

    温度・湿度で`view="day"`のときは、`day`(無ければ今日)の1日分を拠点ごとに1行ずつ並べる
    (行=記録のある拠点、`CLIMATE_SITES`の順)。同じ時間の拠点どうしを縦に見比べるための表示。
    (関数名に`home`が残っているのは、以前はホームにあったため。毎日見るものではないので移した)

    温度・湿度は1時間の平均(`df`=`load_hourly_climate`の結果。記録のない時間は枠線だけ)、
    動きは1時間の回数(`activity`=`activity_hourly_grids`の結果。「📊 今日の動き」と同じ4段階の赤。
    動きなしは灰色の0回で、記録なしとは区別しない)。まだ来ていない時間は枠線だけ。
    マスをタップすると、その日時と値が上の1行に出る(#1231。`_heat_cell`・`heatmap.js`)。
    温度・湿度は記録のある拠点だけを切り替えに出す(1つも無ければ案内だけ)。
    """
    if metric == "car":
        return _render_car_away_heatmap(
            now, car_away, dashboard_path=dashboard_path, location=location, source=source, days=days)
    is_activity = metric == "act"
    present: list[str] = []
    if not is_activity:
        present = [loc for loc in CLIMATE_LOCATIONS if climate_hourly_grid(df, loc, "temp") or climate_hourly_grid(df, loc, "hum")]
    heading = f'<h2 id="climate-heatmap">{_CLIMATE_METRIC_LABELS[metric]}の推移(過去{days}日)</h2>'
    if not is_activity and not present:
        return heading + '<p class="empty-note">温度・湿度の記録がまだありません</p>'
    if not is_activity and location not in present:
        location = present[0]
    if not is_activity and view == "day":
        return _render_climate_day_compare(
            df, now, dashboard_path=dashboard_path, location=location, metric=metric,
            days=days, source=source, present=present, day=day or now.date(),
        )
    device_entries: dict[str, dict[str, Any]] = {}
    if is_activity:
        device_entries = ((activity or {}).get("devices") or {}).get(source) or {}
        if device not in device_entries:
            device = None  # 不正・存在しない機器は「すべて」
    grid = (
        (activity or {}).get(source, {}) if is_activity else climate_hourly_grid(df, location, metric)
    )
    if is_activity and device:
        grid = device_entries[device]["grid"]
    unit = _CLIMATE_METRIC_UNITS.get(metric, "")
    today = now.date()
    rows = []
    for offset in range(days):
        day = today - timedelta(days=offset)
        values = grid.get(day.isoformat())
        cells = []
        for hour in range(24):
            future = day == today and hour > now.hour
            value = values[hour] if values is not None else None
            tip = f"{day.month}/{day.day} {hour}時台"
            if is_activity and future:
                cells.append(_heat_cell("cl-none", f"{tip}: まだ先です"))
            elif is_activity:
                count = int(value or 0)
                note = f"{count}回" if count else "動きなし"
                cells.append(_heat_cell(f"hm-{_heatmap_level(count)}", f"{tip}: {note}"))
            else:
                cells.append(_climate_cell(day, hour, value, metric, now, unit))
        label = f"{day.month}/{day.day}({_WEEKDAYS[day.weekday()]})"
        rows.append(f'<div class="climate-row"><span class="climate-day">{label}</span><div class="climate-cells">{"".join(cells)}</div></div>')
    if is_activity:
        legend = "".join(
            f'<span><i style="background:var(--hm-{lvl})"></i>{html.escape(text)}</span>'
            for lvl, text in enumerate(_HEATMAP_LEVEL_LABELS)
        )
        device_note = f"・{device_entries[device]['name']}" if device else ""
        subtitle = f"{_HEATMAP_SOURCE_LABELS[source]}{device_note}・1時間ごとの回数(「今日の動き」と同じ数え方)"
    else:
        legend = _climate_legend(metric)
        subtitle = f"{location}・1時間ごとの平均(5分おきの記録から)"
    device_options = sorted(((k, v["name"]) for k, v in device_entries.items()), key=lambda kv: kv[1])
    switch = _climate_switch(
        dashboard_path, location=location, metric=metric, source=source, locations=present,
        devices=device_options, device=device)
    return (
        f"{heading}"
        f'<div class="climate">{switch}'
        f'<div class="meta">{html.escape(subtitle)}</div>'
        f"{_CLIMATE_READOUT}"
        f'<div class="climate-axis heatmap-axis-ticks">{_HOUR_AXIS_TICKS}</div>'
        f'{"".join(rows)}'
        f'<div class="heatmap-legend">{legend}</div>'
        "</div>"
    )


def _render_car_away_heatmap(
    now: datetime,
    car_away: dict[str, list[float | None]] | None,
    *,
    dashboard_path: str,
    location: str,
    source: str,
    days: int,
) -> str:
    """「🚗 車」: 行=日付(新しい日が上)、列=0〜23時。色は1時間のうち車が駐車場に無かった分数(4段階の赤)。

    `car_away` は `parking_record_service.get_hourly_away` の結果(日付 → 24時間の不在の分)。
    記録のない時間(判定が不明・録画の欠け)と、まだ来ていない時間は、車があった(0分)と区別して枠線だけにする。
    """
    heading = f'<h2 id="climate-heatmap">{_CLIMATE_METRIC_LABELS["car"]}の不在時間(過去{days}日)</h2>'
    switch = _climate_switch(dashboard_path, location=location, metric="car", source=source, locations=[])
    if not car_away:
        return heading + f'<div class="climate">{switch}<p class="empty-note">車の記録がまだありません</p></div>'
    today = now.date()
    rows = []
    for offset in range(days):
        d = today - timedelta(days=offset)
        values = car_away.get(d.isoformat())
        cells = []
        for hour in range(24):
            tip = f"{d.month}/{d.day} {hour}時台"
            value = values[hour] if values is not None else None
            if d == today and hour > now.hour:
                cells.append(_heat_cell("cl-none", f"{tip}: まだ先です"))
            elif value is None:
                cells.append(_heat_cell("cl-none", f"{tip}: 記録なし"))
            else:
                note = f"不在{int(round(value))}分" if value >= 1 else "車あり"
                cells.append(_heat_cell(f"hm-{parking_occupancy.away_level(value)}", f"{tip}: {note}"))
        label = f"{d.month}/{d.day}({_WEEKDAYS[d.weekday()]})"
        rows.append(f'<div class="climate-row"><span class="climate-day">{label}</span><div class="climate-cells">{"".join(cells)}</div></div>')
    legend = "".join(
        f'<span><i style="background:var(--hm-{lvl})"></i>{html.escape(text)}</span>'
        for lvl, text in enumerate(parking_occupancy.AWAY_LEVEL_LABELS)
    ) + '<span><i style="border:1px dashed var(--border)"></i>記録なし</span>'
    return (
        f"{heading}"
        f'<div class="climate">{switch}'
        '<div class="meta">駐車場カメラの録画から判定・1時間のうち車が出ていた時間(短い外出は見えにくいことがあります)</div>'
        f"{_CLIMATE_READOUT}"
        f'<div class="climate-axis heatmap-axis-ticks">{_HOUR_AXIS_TICKS}</div>'
        f'{"".join(rows)}'
        f'<div class="heatmap-legend">{legend}</div>'
        "</div>"
    )


def _climate_legend(metric: str) -> str:
    """温度・湿度の凡例(段階ごとの色と範囲+記録なし)。"""
    prefix = _CLIMATE_CLASS_PREFIX[metric]
    return "".join(
        f'<span><i style="background:var(--{prefix}-{i})"></i>{html.escape(text)}</span>'
        for i, text in enumerate(_CLIMATE_LEGENDS[metric])
    ) + '<span><i style="border:1px dashed var(--border)"></i>記録なし</span>'


def _render_climate_day_compare(
    df: pd.DataFrame,
    now: datetime,
    *,
    dashboard_path: str,
    location: str,
    metric: str,
    days: int,
    source: str,
    present: list[str],
    day: date,
) -> str:
    """「拠点を並べる」表示: `day`の1日分を、記録のある拠点ごとに1行ずつ(行=拠点、列=0〜23時)。
    その日に記録が無い拠点も行は出し、マスを「記録なし」にする(拠点の並びが日によって変わらないように)。"""
    unit = _CLIMATE_METRIC_UNITS[metric]
    key = day.isoformat()
    rows = []
    for loc in present:
        values = climate_hourly_grid(df, loc, metric).get(key)
        cells = "".join(
            _climate_cell(day, hour, values[hour] if values is not None else None, metric, now, unit)
            for hour in range(24)
        )
        rows.append(
            f'<div class="climate-row"><span class="climate-day">{html.escape(_climate_site_label(loc))}</span>'
            f'<div class="climate-cells">{cells}</div></div>'
        )
    heading = (
        f'<h2 id="climate-heatmap">{_CLIMATE_METRIC_LABELS[metric]}を拠点で比べる'
        f"({day.month}/{day.day} {_WEEKDAYS[day.weekday()]})</h2>"
    )
    switch = _climate_switch(
        dashboard_path, location=location, metric=metric, source=source, locations=present,
        view="day", day=day, today=now.date(), days=days,
    )
    return (
        f"{heading}"
        f'<div class="climate">{switch}'
        f'<div class="meta">{html.escape("拠点ごとの1時間の平均(5分おきの記録から)。前後の日は上のボタンで移動")}</div>'
        f"{_CLIMATE_READOUT}"
        f'<div class="climate-axis heatmap-axis-ticks">{_HOUR_AXIS_TICKS}</div>'
        f'{"".join(rows)}'
        f'<div class="heatmap-legend">{_climate_legend(metric)}</div>'
        "</div>"
    )


# 活動ヒートマップ・時間帯詳細の対象。キーは`?src=`の値。
HEATMAP_SOURCES = ("security", "takasago", "itami")
_HEATMAP_SOURCE_LABELS = {"security": "🛡️ 防犯", "takasago": "👵 高砂(実家)", "itami": "🏠 伊丹(自宅)"}
_HEATMAP_SOURCE_ANCHORS = {"security": "security-log", "takasago": "takasago-log", "itami": "itami-log"}
_HEATMAP_SOURCE_COLUMNS = {
    "security": {"timestamp": "検知時刻", "friendly_name": "カメラ"},
    "takasago": {"timestamp": "時刻", "friendly_name": "センサー", "contact_state": "状態"},
    "itami": {"timestamp": "時刻", "friendly_name": "センサー", "movement_state": "動体", "contact_state": "開閉"},
}


def parse_log_hour(value: str | None) -> int | None:
    """`?hour=`を0〜23の整数にする。未指定・範囲外・数値でない値は None(=詳細を出さない)。"""
    try:
        hour = int(value) if value is not None else None
    except ValueError:
        return None
    return hour if hour is not None and 0 <= hour <= 23 else None


def parse_log_source(value: str | None) -> str | None:
    """`?src=`を`HEATMAP_SOURCES`のいずれかにする。それ以外は None。"""
    return value if value in HEATMAP_SOURCES else None


def _hour_detail_href(dashboard_path: str, day: date, hour: int, src: str, device: str | None = None) -> str:
    """ヒートマップのマスの遷移先(見守りの詳細画面 `/watch/<src>` の該当時間のログ)。JS不要のただのリンク。"""
    query = {"date": day.isoformat(), "hour": str(hour)}
    if device:
        query["hdev"] = device
    return f"{dashboard_path.rstrip('/')}/watch/{src}?{urlencode(query)}#hour-log"


def _render_heatmap_rows(
    rows: list[tuple[str, list[int], Callable[[int], str | None] | None]],
    day: date,
    now: datetime,
    *,
    hint: bool = False,
) -> str:
    """`(行の名前, 0〜23時の件数, 時間→遷移先URL)`の行からヒートマップを描く(純HTML/CSS)。

    遷移先が返る(=リンクにする)のは件数が1以上のマスだけ。今日を表示するとき、まだ来ていない
    時間帯のマスは枠線だけにして「動きなし」と区別する。各マスは色だけに頼らず
    `title`/`aria-label`に回数を持つ。
    """
    current_hour = now.hour if day == now.date() else (24 if day < now.date() else -1)
    row_html = []
    for name, counts, href_for in rows:
        cells = []
        for hour, count in enumerate(counts):
            if hour > current_hour:
                cells.append(f'<div class="heatmap-cell hm-future" title="{hour}時台: まだ先です"></div>')
                continue
            label = f"{hour}時台: {count}回" if count else f"{hour}時台: 動きなし"
            attrs = f'class="heatmap-cell hm-{_heatmap_level(count)}" title="{label}" aria-label="{html.escape(name)} {label}"'
            href = href_for(hour) if href_for and count else None
            if href:
                cells.append(f'<a {attrs} href="{html.escape(href)}"></a>')
            else:
                cells.append(f'<div {attrs} role="img"></div>')
        row_html.append(
            f'<div class="heatmap-row"><div class="heatmap-name" title="{html.escape(name)}">'
            f'{html.escape(name)}</div><div class="heatmap-cells">{"".join(cells)}</div></div>'
        )
    legend = "".join(
        f'<span><i style="background:var(--hm-{lvl})"></i>{html.escape(label)}</span>'
        for lvl, label in enumerate(_HEATMAP_LEVEL_LABELS)
    )
    hint_html = '<p class="heatmap-hint">色のついたマスをタップすると、その時間のログを見られます</p>' if hint else ""
    return (
        f'<div class="heatmap"><div class="meta">{day.strftime("%Y/%m/%d")} の動き(1時間ごとの回数)</div>'
        f'{"".join(row_html)}'
        f'<div class="heatmap-axis-ticks">{_HOUR_AXIS_TICKS}</div>'
        f'<div class="heatmap-legend">{legend}</div>{hint_html}</div>'
    )


def _device_keys(df: pd.DataFrame) -> dict[str, str]:
    """表示名 → 機器の識別子(`device_id`、無ければ`friendly_name`)。`_filter_by_device`と同じキー。"""
    key_col = "device_id" if "device_id" in df.columns else "friendly_name"
    if df.empty or key_col not in df.columns or "friendly_name" not in df.columns:
        return {}
    pairs = df[["friendly_name", key_col]].dropna().drop_duplicates("friendly_name")
    return {str(name): str(key) for name, key in pairs.itertuples(index=False)}


def _render_activity_heatmap(
    df: pd.DataFrame,
    day: date,
    now: datetime,
    *,
    link: Callable[[str | None, int], str] | None = None,
) -> str:
    """機器×0〜23時の活動ヒートマップ(見守りページ用。1機器=1行)。

    `link(機器の識別子, 時)`を渡すと、件数のあるマスがその時間の詳細ログへのリンクになる。
    """
    counts = hourly_activity_counts(df, day)
    if not counts:
        return '<p class="empty-note">この日の動きの記録はありません</p>'
    keys = _device_keys(df)
    rows = []
    for name in sorted(counts):
        device = keys.get(name)
        href_for = (lambda hour, d=device: link(d, hour)) if link else None
        rows.append((name, counts[name], href_for))
    return _render_heatmap_rows(rows, day, now, hint=link is not None)


def activity_source_frames(df: pd.DataFrame, device: str | None = None) -> dict[str, pd.DataFrame]:
    """ヒートマップ・時間帯詳細の元になる、`HEATMAP_SOURCES`ごとの行(表と同じ絞り込み)。

    防犯=カメラの動体検知(`camera_motion_log`)。高砂・伊丹=`location`で絞り、
    `sensor_state_change_log`→(`device`指定時は機器で絞る)→`merge_open_close_events`の順。
    """
    frames = {"security": home_status_service.camera_motion_log(df)}
    for src, location in (("takasago", "高砂"), ("itami", "伊丹")):
        if df.empty or "location" not in df.columns:
            frames[src] = df.iloc[0:0]
        else:
            changes = sensor_state_change_log(df[df["location"] == location])
            frames[src] = merge_open_close_events(_filter_by_device(changes, device))
    return frames


def render_home_activity_heatmaps(df_today: pd.DataFrame, now: datetime, *, dashboard_path: str) -> str:
    """見守りページの「📊 今日の動き」: 防犯・高砂・伊丹を機器を合算した1行ずつにまとめて並べる。

    マスをタップすると、その詳細画面の該当時間のログ(`/watch/<src>?date=今日&hour=`)へ移る。
    機器別の行は各詳細画面にある(一覧では一目で分かるよう3行に絞る)。以前はホームにあった。
    """
    day = now.date()
    frames = activity_source_frames(df_today)
    rows = []
    for src in HEATMAP_SOURCES:
        rows.append((
            _HEATMAP_SOURCE_LABELS[src],
            _total_hourly_counts(frames[src], day),
            lambda hour, s=src: _hour_detail_href(dashboard_path, day, hour, s),
        ))
    return f'<h2>📊 今日の動き</h2>{_render_heatmap_rows(rows, day, now, hint=True)}'


def _render_hour_detail(
    df: pd.DataFrame,
    *,
    src: str,
    day: date,
    hour: int,
    device: str | None,
    dashboard_path: str,
) -> str:
    """ヒートマップのマスをタップした先: `day`の`hour`時台のログ(時刻順)。

    件数はヒートマップのマスと同じ元データ(`activity_source_frames`)なので一致する。
    前後の時間・ヒートマップへ戻るリンクを添える(幅の狭いマスで隣を押した場合の訂正用)。
    """
    detail = f"{dashboard_path.rstrip('/')}/watch/{src}"
    in_hour = pd.DataFrame()
    if not df.empty and "timestamp" in df.columns and pd.api.types.is_datetime64_any_dtype(df["timestamp"]):
        mask = (df["timestamp"].dt.date == day) & (df["timestamp"].dt.hour == hour)
        in_hour = _filter_by_device(df[mask], device).sort_values("timestamp", kind="stable")
    names = in_hour["friendly_name"].dropna().unique() if "friendly_name" in in_hour.columns else []
    device_note = f"・{html.escape(str(names[0]))}" if device and len(names) == 1 else ""

    def _link(label: str, target_hour: int | None) -> str:
        if target_hour is None or not 0 <= target_hour <= 23:
            return ""
        return f'<a href="{html.escape(_hour_detail_href(dashboard_path, day, target_hour, src, device))}">{label}</a>'

    close_href = f"{detail}?{urlencode({'date': day.isoformat()})}#{_HEATMAP_SOURCE_ANCHORS[src]}"
    table = (
        _render_simple_table(in_hour, _HEATMAP_SOURCE_COLUMNS[src], limit=max(len(in_hour), 1))
        if not in_hour.empty
        else '<p class="empty-note">この時間のログはありません</p>'
    )
    return (
        '<div id="hour-log">'
        f"<h2>🔎 {day.strftime('%m/%d')} {hour}時台のログ</h2>"
        f'<p class="meta">{html.escape(_HEATMAP_SOURCE_LABELS[src])}{device_note} ・ {len(in_hour)}件</p>'
        f'<div class="hour-nav">{_link("◀ 前の時間", hour - 1)}{_link("次の時間 ▶", hour + 1)}'
        f'<a href="{html.escape(close_href)}">閉じる</a></div>'
        f"{table}"
        "</div>"
    )


# 見守りの詳細画面(`/watch/<src>`)の見出し・ログ表の上の説明。
_WATCH_DETAIL_TITLES = {
    "security": "🛡️ 防犯ログ(カメラの動き)",
    "takasago": "👵 高砂(実家)",
    "itami": "🏠 伊丹(自宅)",
}
_WATCH_DETAIL_LOCATIONS = {"takasago": "高砂", "itami": "伊丹"}
# 見守りページのカードの見た目(ホームと同じ。`render_status_grid_html` の `variants`)。
_WATCH_GRID_VARIANTS = {"watch": "compact"}


def render_watch_page(
    cards,
    *,
    dashboard_path: str,
    snapshot_url_prefix: str,
    df_today: pd.DataFrame | None = None,
    now: datetime | None = None,
) -> str:
    """👀 見守り(一覧): 見守りの4枚のカード → カメラの写真 → 今日の動き → 防犯ログ・タイムラプスへの入口。

    スマホで下までスクロールしなくても全体が分かるよう、ホームと同じカードを先頭に置き、
    ログ・ヒートマップの機器別の行・日付での絞り込みは、カードをタップした先の詳細画面
    (`render_watch_detail_page`。`/watch/takasago`・`/watch/itami`・`/watch/security`)へ移した。
    ライブ映像・最近の写真・タイムラプスはカメラのページ(`render_watch_live_page`。`/watch/live`)。

    `cards` は `home_status_service.collect_status_cards` の結果(見守りのカードだけを使う)。
    `df_today` は今日(JST)の全件(「今日の動き」用)。
    """
    base = dashboard_path.rstrip("/")
    watch_cards = [c for c in cards if c.group == "watch"]
    stills = render_camera_stills(dashboard_path=dashboard_path, snapshot_url_prefix=snapshot_url_prefix)
    if not stills:
        stills = '<p class="empty-note">カメラが登録されていません</p>'
    now = now or home_status_service.get_now_jst()
    body = (
        "<h1>👀 見守り</h1>"
        f"{home_status_service.render_status_grid_html(watch_cards, dashboard_path=dashboard_path, show_group_titles=False, variants=_WATCH_GRID_VARIANTS)}"
        '<div id="camera-section"><h2>🎥 カメラ</h2>'
        f"{stills}</div>"
        f"{render_home_activity_heatmaps(df_today if df_today is not None else pd.DataFrame(), now, dashboard_path=dashboard_path)}"
        '<div class="link-grid">'
        f'<a class="nav-card" href="{html.escape(base)}/watch/security">🛡️ 防犯ログ'
        '<span class="nav-card-sub">カメラが動きを検知した記録</span></a>'
        f'<a class="nav-card" href="{html.escape(base)}/watch/live#timelapse-section">🎞️ 写真・タイムラプス'
        '<span class="nav-card-sub">最近の写真と、朝・午後の玄関の早送り動画</span></a>'
        "</div>"
    )
    return _page_shell("見守り - おうちの様子", body, dashboard_path=dashboard_path, current="watch")


def render_watch_detail_page(
    src: str,
    df_sensor: pd.DataFrame,
    *,
    dashboard_path: str,
    selected_date: date | None = None,
    selected_device: str | None = None,
    df_heatmap: pd.DataFrame | None = None,
    hour: int | None = None,
    hour_device: str | None = None,
    card=None,
) -> str:
    """見守りの詳細画面(`/watch/<src>`。`src` は `HEATMAP_SOURCES`)。カードをタップした先。

    上から「そのカード → 日付・機器での絞り込み → (マスをタップしたときの)その時間のログ →
    機器別の動き(1時間ごと)→ ログ」。防犯=カメラの動体検知(`home_status_service.camera_motion_log`)、
    高砂・伊丹=その拠点の開閉/動体センサーの状態が変わった行(`sensor_state_change_log` →
    機器で絞る → `merge_open_close_events`)。以前は見守りページ1枚にこの3つが縦に並んでいた。

    ログ表は先頭5件だけ常時表示し、残りは折りたたむ(`_render_collapsible_log_table`)。
    `selected_date` を指定するとその日(JST)に絞って全件を出す(`df_sensor` は呼び出し側が
    指定日の全件を渡す前提)。`df_heatmap` は日付未指定のときの今日の全件(`df_sensor` は直近N件の
    キャッシュで今日の早い時間帯が欠けうるため)。`selected_device` は高砂・伊丹だけに効き、
    その拠点の選択肢に無い値は無視する。
    """
    if src not in HEATMAP_SOURCES:
        src = "security"
    location = _WATCH_DETAIL_LOCATIONS.get(src)
    device_options: list[tuple[str, str]] | None = None
    if location is None:
        df_log = home_status_service.camera_motion_log(df_sensor)
        selected_device = None
    else:
        if not df_sensor.empty and "location" in df_sensor.columns:
            changes = sensor_state_change_log(df_sensor[df_sensor["location"] == location])
        else:
            changes = df_sensor.iloc[0:0]
        # 選択肢は絞り込む前の全機器から作る(選んだ機器だけが残って選び直せなくなるのを防ぐ)
        device_options = _sensor_device_options(changes)
        if selected_device not in dict(device_options):
            selected_device = None
        df_log = merge_open_close_events(_filter_by_device(changes, selected_device))

    now = home_status_service.get_now_jst()
    day = selected_date or now.date()
    heat_frame = df_log if df_heatmap is None else activity_source_frames(df_heatmap, selected_device)[src]
    hour_html = ""
    if hour is not None:
        hour_html = _render_hour_detail(
            heat_frame, src=src, day=day, hour=hour, device=hour_device, dashboard_path=dashboard_path
        )

    def _link(device: str | None, h: int) -> str:
        return _hour_detail_href(dashboard_path, day, h, src, device)

    limit = 50 if selected_date is None else max(len(df_log), _LOG_TABLE_VISIBLE_ROWS)
    card_html = ""
    if card is not None:
        card_html = home_status_service.render_status_grid_html(
            [card], show_group_titles=False, variants=_WATCH_GRID_VARIANTS
        )
    body = (
        f"{_back_link(dashboard_path, 'watch', '見守り')}"
        f"<h1>{html.escape(_WATCH_DETAIL_TITLES[src])}</h1>"
        f"{card_html}"
        f"{_render_log_date_filter(dashboard_path, selected_date, device_options, selected_device, page=f'watch/{src}')}"
        f"{hour_html}"
        f'<div id="{_HEATMAP_SOURCE_ANCHORS[src]}">'
        "<h2>📊 動き(1時間ごと)</h2>"
        f"{_render_activity_heatmap(heat_frame, day, now, link=_link)}"
        "<h2>📋 ログ</h2>"
        f"{_render_collapsible_log_table(df_log, _HEATMAP_SOURCE_COLUMNS[src], limit=limit)}"
        "</div>"
    )
    title = _WATCH_DETAIL_TITLES[src].split(" ", 1)[-1]
    return _page_shell(f"{title} - おうちの様子", body, dashboard_path=dashboard_path, current="watch")


def render_watch_live_page(
    *,
    dashboard_path: str,
    snapshot_url_prefix: str,
    timelapses: list[timelapse_service.Timelapse] | None = None,
    show_all_timelapses: bool = False,
) -> str:
    """📷 カメラ(`/watch/live`。下部ナビの「カメラ」): ライブ映像(タップしたカメラだけ再生)・最近の写真・タイムラプス。

    `?camera=<id>` で開くとそのカメラを先頭に移して再生を始める(`static/dashboard/camera.js`。
    「🚗 駐車場」カード・見守りページのカメラの写真から来る)。各カメラの名前の横に録画の状態を出す。
    `timelapses`(`timelapse_service.list_timelapses` の結果。新しい順)は先頭10件だけ出し、
    `show_all_timelapses` で上限を外す。
    """
    cameras = _enabled_cameras()
    base = html.escape(dashboard_path.rstrip("/"))
    body = (
        "<h1>📷 カメラ</h1>"
        '<div id="camera-section">'
        f"{_render_camera_selector(cameras, posters=latest_snapshot_by_camera(cameras), snapshot_url_prefix=snapshot_url_prefix, recording=home_status_service.get_camera_recording_states())}"
        "</div>"
        '<h2 id="recent-photos">🖼️ 最近の写真</h2>'
        f"{_render_snapshot_gallery(snapshot_url_prefix)}"
        f"{_render_timelapse_section(timelapses or [], dashboard_path=dashboard_path, camera_names={c['id']: c['name'] for c in cameras}, show_all=show_all_timelapses)}"
        f'<div class="link-grid"><a class="nav-card" href="{base}/watch/security">🛡️ 防犯ログ'
        '<span class="nav-card-sub">カメラが動きを検知した記録</span></a></div>'
    )
    return _page_shell("カメラ - おうちの様子", body, extra_head=_camera_script(), dashboard_path=dashboard_path, current="camera")


# === くらしページ ===


def _render_daily_cost_history(rows: list[tuple[Any, int]], today: date | None = None) -> str:
    """日別の電気代(概算)を横棒グラフ付きの簡易リストで表示する(新しい順、先頭が今日)。

    「⚡ 電気」ページの「今月のまとめ」で、今月の日別の推移として使う(以前はくらしページに
    30日分が並んでいたが、見ても使い道が分かりにくいとのことで優先度を下げて電気ページへ移した)。
    金額・日付は折り返さない(スマホで「円」だけが次の行に落ちてレイアウトが崩れていた)。
    """
    if not rows:
        return '<p class="empty-note">表示できるデータがありません</p>'
    max_cost = max(cost for _, cost in rows) or 1
    items = []
    for i, (day, cost) in enumerate(rows):
        is_today = day == today if today is not None else i == 0
        label = "今日" if is_today else day.strftime("%m/%d")
        width_pct = max(2, round(cost / max_cost * 100))
        items.append(
            '<div class="cost-row">'
            f'<span class="cost-date">{html.escape(label)}</span>'
            f'<div class="cost-bar-track"><div class="cost-bar" style="width:{width_pct}%"></div></div>'
            f'<span class="cost-value">{cost:,}円</span>'
            "</div>"
        )
    return f'<div class="cost-history">{"".join(items)}</div>'


# くらしページのカードの見た目(`render_status_grid_html` の `variants`)。室温はホームと同じ小さめのカード。
_LIFE_GRID_VARIANTS = {"life": "compact", "climate": "mini"}


def _format_minutes(minutes: float | None) -> str:
    if minutes is None:
        return "-"
    total = int(round(minutes))
    hours, mins = divmod(total, 60)
    return f"{hours}時間{mins}分" if hours else f"{mins}分"


def render_car_usage_trends(trends: Any) -> str:
    """🚗 車の利用の傾向(#1183): 曜日ごと・出発の時間帯ごとの外出回数と平均の外出時間。

    `trends` は `parking_occupancy_service.UsageTrends`。データが無い(None)・外出が0回なら節ごと出さない。
    """
    if trends is None or trends.total_trips == 0:
        return ""

    def table(header: str, buckets: list) -> str:
        rows = "".join(
            f"<tr><td>{html.escape(b.label)}</td><td>{b.trips}回</td><td>{_format_minutes(b.average_minutes)}</td></tr>"
            for b in buckets
        )
        return (f'<table class="simple-table"><thead><tr><th>{html.escape(header)}</th><th>回数</th>'
                f"<th>平均の外出</th></tr></thead><tbody>{rows}</tbody></table>")

    return (
        "<h2>🚗 車の利用の傾向</h2>"
        f"{table('曜日', trends.by_weekday)}"
        f"{table('出発の時間帯', trends.by_departure_band)}"
        '<p class="meta">駐車場カメラの録画から判定した、直近8週間の外出です(合計 '
        f"{trends.total_trips}回)。平均の外出は戻りが確認できた外出だけで求めています。</p>"
    )


def render_life_page(
    cards,
    *,
    dashboard_path: str,
    climate_html: str = "",
    car_usage: Any = None,
    lab_question: str | None = None,
) -> str:
    """💡 くらし: 今月の電気代のカード(タップで「⚡ 電気」ページ)・室温のカード・過去30日の推移(ヒートマップ)。

    いちばん下に「🔬 わが家の研究所」(`/lab`)への入口を置く。`lab_question` は今週の問い(無ければ None)。

    スマホで開いてすぐ全体が分かるよう、カードを先頭にまとめて小さめにし、日別の電気代(30日)は
    「⚡ 電気」ページの「今月のまとめ」へ移した(以前はここで約1画面を占め、室温・ヒートマップを
    押し下げていた)。`climate_html`(`render_home_climate_heatmap`の出力)の見出しのid
    `climate-heatmap` が室温カードのリンク先。
    """
    life_cards = [card for card in cards if card.group == "life"]
    climate_cards = [card for card in cards if card.group == "climate"]
    climate_block = ""
    if climate_cards or climate_html:
        climate_block = (
            "<h2>🌡️ 室温</h2>"
            f"{home_status_service.render_status_grid_html(climate_cards, dashboard_path=dashboard_path, show_group_titles=False, variants=_LIFE_GRID_VARIANTS)}"
            f"{climate_html}"
        )
    body = (
        "<h1>💡 くらし</h1>"
        f"{home_status_service.render_status_grid_html(life_cards, dashboard_path=dashboard_path, show_group_titles=False, variants=_LIFE_GRID_VARIANTS)}"
        '<p class="meta">電気代はスマートメーターの記録からの概算です。カードをタップすると内訳を見られます。</p>'
        f"{climate_block}"
        f"{render_car_usage_trends(car_usage)}"
        f"{render_lab_entry(dashboard_path, lab_question)}"
    )
    return _page_shell(
        "くらし - おうちの様子", body, extra_head=_script_tag("heatmap.js"), dashboard_path=dashboard_path, current="life",
    )


def render_lab_entry(dashboard_path: str, lab_question: str | None) -> str:
    """くらしページの「🔬 わが家の研究所」への入口。今週の問いがあれば添える。"""
    href = html.escape(f"{dashboard_path.rstrip('/')}/lab")
    sub = f"今週の問い: {lab_question}" if lab_question else "家族で問いを出して、家のデータで確かめよう"
    return (
        "<h2>🔬 わが家の研究所</h2>"
        f'<a class="nav-card" href="{href}">わが家の研究所'
        f'<span class="nav-card-sub">{html.escape(sub)}</span></a>'
    )


def render_lab_page(body_html: str, *, dashboard_path: str) -> str:
    """わが家の研究所(`/lab`)。中身は `services/lab_page_service.render_lab_body`。下部ナビは「くらし」。"""
    body = f"{_back_link(dashboard_path, 'life', 'くらし')}{body_html}"
    return _page_shell(
        "わが家の研究所", body, extra_head=_script_tag("lab.js"), dashboard_path=dashboard_path, current="life",
    )


# === システムページ ===

# (ラベル, 最終更新時刻を取り出す関数のキー, 異常とみなす経過分数。Noneは情報表示のみ)
FreshnessRow = tuple[str, datetime | None, int | None]


def _electric_last_updated(df_sensor: pd.DataFrame) -> datetime | None:
    if df_sensor.empty or "device_type" not in df_sensor.columns:
        return None
    df = df_sensor[df_sensor["device_type"].isin(["Nature Remo E Lite", "Plug", "Meter"])]
    if df.empty:
        return None
    return df["timestamp"].max()


def build_freshness_rows(
    df_sensor: pd.DataFrame,
    nas_data: pd.Series | None,
    memory: dict[str, float] | None,
    now: datetime,
    car: Any = None,
) -> list[dict[str, Any]]:
    """システムページの「各機能の最終データ更新時刻」一覧を組み立てる。

    #1182: `car`(`home_status_service.get_car_summary()`)があれば、10分ごとに更新される
    駐車場の在否判定の最後の観測の時刻を出し、止まっていれば赤にする。止まっているかの判定は
    ホームの「🚗 駐車場」カードと同じ `home_status_service.car_is_stale` を使う(判定をこちらに
    書かない)。判定のデータが無い(None)ときは行を出さない。

    専門用語を避け、閾値を超えたものだけ赤くする(項目3)。カメラ(駐車場)は
    イベント駆動(動きがあった時だけ記録される)ため、`get_camera_status`と同じ理由で
    「更新が無い=異常」とはみなさず、情報行として別枠にする。
    """
    rows: list[dict[str, Any]] = []

    def _add(label: str, at: datetime | None, threshold_min: int | None):
        if at is None:
            rows.append({"label": label, "text": "データがありません", "state": "red" if threshold_min else "info"})
            return
        minutes = (now - at).total_seconds() / 60
        at_text = home_status_service.format_relative_time(at, now)
        if threshold_min is not None and minutes > threshold_min:
            rows.append({"label": label, "text": f"{at_text} (更新が止まっています)", "state": "red"})
        else:
            state = "ok" if threshold_min is not None else "info"
            rows.append({"label": label, "text": at_text, "state": state})

    _add("⚡ 電気・環境の見守り", _electric_last_updated(df_sensor), 30)

    nas_at = None
    if nas_data is not None:
        try:
            nas_at = pd.to_datetime(nas_data["timestamp"], errors="coerce")
            if pd.isna(nas_at):
                nas_at = None
        except (KeyError, TypeError):
            nas_at = None
    _add("🗄️ NAS", nas_at, 15)  # #1228: カード・定期チェックと同じ呼び名

    if car is not None:
        label = "🚗 駐車場の在否判定"
        if car.last_observed_at is None:
            rows.append({"label": label, "text": "データがありません", "state": "red"})
        else:
            at_text = home_status_service.format_relative_time(car.last_observed_at, now)
            if home_status_service.car_is_stale(car, now):
                rows.append({"label": label, "text": f"{at_text} (更新が止まっています)", "state": "red"})
            else:
                rows.append({"label": label, "text": at_text, "state": "ok"})

    parking_at = home_status_service.latest_parking_motion_at(df_sensor)
    _add("🚗 駐車場カメラ(参考)", parking_at, None)

    rows.append({
        "label": "🖥️ サーバー本体",
        "text": "正常に応答しています" if memory else "応答を確認できませんでした",
        "state": "ok" if memory else "red",
    })

    return rows


def _render_freshness_rows(rows: list[dict[str, Any]]) -> str:
    state_class = {"red": "freshness-red", "ok": "freshness-ok", "info": "freshness-info"}
    items = "".join(
        f'<div class="freshness-row"><span class="freshness-label">{html.escape(row["label"])}</span>'
        f'<span class="freshness-value {state_class.get(row["state"], "")}">{html.escape(row["text"])}</span></div>'
        for row in rows
    )
    return items


def _render_health_check_box(health: dict[str, Any] | None) -> str:
    """🩺 定期チェック: `monitors/health_watch.py`(毎時)の最新結果と、異常の組が変わった履歴。

    以前は結果がDiscordにしか出ず、ダッシュボードからは「録画が止まっている」「保存装置が
    外れている」等が分からなかった。`health`は`home_status_service.read_health_result()`の戻り値。
    """
    if health is None:
        body = '<p class="empty-note">まだ記録がありません(毎時の定期チェックが動くと表示されます)</p>'
    else:
        checked = home_status_service.format_short_timestamp(health["checked_at"])
        if health["stale"]:
            body = (
                '<p class="alerts alerts-bad">⚠️ 定期チェックが止まっています'
                f"(最後のチェック: {html.escape(checked)})</p>"
            )
        elif not health["anomalies"]:
            body = f'<p class="alerts alerts-ok">✅ 異常は見つかっていません</p><p class="meta">最後のチェック: {html.escape(checked)}</p>'
        else:
            items = "".join(
                f'<li><strong>{html.escape(a["label"])}</strong>'
                f'<div class="health-text">{html.escape(a["text"])}</div></li>'
                for a in health["anomalies"]
            )
            body = (
                f'<p class="alerts alerts-bad">⚠️ {len(health["anomalies"])}件の異常を検知しています</p>'
                f'<ul class="health-list">{items}</ul>'
                f'<p class="meta">最後のチェック: {html.escape(checked)}</p>'
            )
        if health["history"]:
            rows = "".join(
                f'<li><span class="health-at">{html.escape(home_status_service.format_short_timestamp(h["at"]))}</span> '
                f'{html.escape("・".join(h["labels"]) if h["labels"] else "異常なしに戻りました")}</li>'
                for h in health["history"]
            )
            body += f'<details><summary>これまでの記録({len(health["history"])}件)</summary><ul class="health-history">{rows}</ul></details>'
    return f'<div class="info-box" id="health-check"><h2>🩺 定期チェック(1時間ごと)</h2>{body}</div>'


def render_sys_summary(sys_cards, *, dashboard_path: str) -> str:
    """システム冒頭のサマリー。一覧に並ぶ赤のカードを、ホームと同じ関数(`build_attention_alerts`)で数える。

    #1223: 以前は最終更新の赤と定期チェックの件数だけを数えていたため、NASの応答なし・メモリ不足・
    アプリの停止でカードが赤でも冒頭は「✅ すべて正常です」のままだった。定期チェックの異常・停止は
    「🩺 定期チェック」カード自体が赤になるので、`health` は渡さず二重に数えない。件数は赤のカードの
    枚数と一致し、内訳をカードの詳細画面へのリンクで1行ずつ出す。
    """
    alerts = home_status_service.build_attention_alerts(sys_cards, dashboard_path=dashboard_path)
    return home_status_service.render_home_alerts_html(alerts)


# NASの容量推移グラフのサイズ(viewBox)。
_NAS_CHART_WIDTH = 300
_NAS_CHART_HEIGHT = 120
_NAS_CHART_PAD_X = 30   # 左はY軸ラベル(%)の分を空ける
_NAS_CHART_PAD_TOP = 10
_NAS_CHART_PAD_BOTTOM = 18  # 下はX軸ラベル(日付)の分
# 縦軸が狭すぎると数%の揺れが拡大されて誇張されるため、最低でもこの幅(%)は取る。
_NAS_CHART_MIN_SPAN = 4.0
# 描画する点の上限。1時間おきの記録を90日分描くと2000点を超えるため、時間でまとめて間引く。
_NAS_CHART_MAX_POINTS = 150
# 期間切替の選択肢(日)と既定。ルーターもこの値で入力を絞る。
NAS_HISTORY_DAYS_CHOICES = (7, 30, 90)
NAS_HISTORY_DEFAULT_DAYS = 30
# 増加ペースの予測に必要な最低限の期間(日)。これより短いと日内の増減に引きずられる。
_NAS_FORECAST_MIN_DAYS = 2.0


def compute_nas_forecast(df: pd.DataFrame) -> dict[str, Any] | None:
    """NASの使用量(`used_gb`)の増加ペース(GB/日)と、満杯までの見込み日数を求める。

    期間内の`used_gb`を時刻に対して最小二乗法で直線近似した傾きをペースとする。
    録画の自動削除で使用量がのこぎり状に増減するため、あくまで目安。
    返す辞書: `per_day`(GB/日)、`days_to_full`(増加中で空きがあるとき。それ以外は None)。
    必要な列が無い・有効な点が2未満・期間が`_NAS_FORECAST_MIN_DAYS`日未満のときは None。
    """
    if df.empty or not {"timestamp", "used_gb", "free_gb"} <= set(df.columns):
        return None
    valid = df.assign(
        _t=pd.to_datetime(df["timestamp"], errors="coerce"),
        _used=pd.to_numeric(df["used_gb"], errors="coerce"),
    ).dropna(subset=["_t", "_used"])
    if len(valid) < 2:
        return None
    days = (valid["_t"] - valid["_t"].iloc[0]).dt.total_seconds() / 86400.0
    if days.iloc[-1] - days.iloc[0] < _NAS_FORECAST_MIN_DAYS:
        return None
    x_mean, y_mean = days.mean(), valid["_used"].mean()
    denom = ((days - x_mean) ** 2).sum()
    if denom == 0:
        return None
    per_day = float(((days - x_mean) * (valid["_used"] - y_mean)).sum() / denom)
    free = pd.to_numeric(valid["free_gb"], errors="coerce").iloc[-1]
    days_to_full = None
    if per_day > 0 and not pd.isna(free) and free >= 0:
        days_to_full = float(free) / per_day
    return {"per_day": per_day, "days_to_full": days_to_full}


def _downsample_by_time(df: pd.DataFrame, max_points: int) -> pd.DataFrame:
    """点数が`max_points`を超えるとき、期間を等間隔の時間枠に分け、各枠の最後の1行だけ残す。"""
    if len(df) <= max_points:
        return df
    ts = pd.to_datetime(df["timestamp"])
    span_sec = max((ts.iloc[-1] - ts.iloc[0]).total_seconds(), 1.0)
    # 最後の点はちょうど期間の終端にあたり、そのまま割ると枠が1つ余る(max_points+1個目)ため、収める。
    bucket = ((ts - ts.iloc[0]).dt.total_seconds() // (span_sec / max_points)).astype(int).clip(upper=max_points - 1)
    return df.groupby(bucket, sort=True).tail(1)


def _format_nas_forecast(forecast: dict[str, Any] | None) -> str:
    if forecast is None:
        return '<p class="meta">増加ペース: データ不足(2日分以上の記録が必要です)</p>'
    per_day = forecast["per_day"]
    if forecast["days_to_full"] is None:
        trend = "増えていません" if per_day <= 0 else "計算できません"
        return f'<p class="meta">増加ペース: {per_day:+.1f}GB/日(使用量は{trend})</p>'
    days = forecast["days_to_full"]
    full = f"約{days:.0f}日後" if days < 3650 else "10年以上先"
    return (
        f'<p class="meta">増加ペース: {per_day:+.1f}GB/日 ・ このままなら満杯まで<b>{full}</b>'
        "(直線での目安です。録画の自動削除で変わります)</p>"
    )


def _render_nas_period_links(sys_path: str, days: int) -> str:
    """表示期間の切替リンク(7/30/90日)。JS不要。現在の期間は強調して押せなくする。"""
    items = []
    for choice in NAS_HISTORY_DAYS_CHOICES:
        if choice == days:
            items.append(f'<span class="nas-period-current">{choice}日</span>')
        else:
            items.append(f'<a class="nas-period-link" href="{html.escape(sys_path)}?nas_days={choice}#nas-history">{choice}日</a>')
    return f'<p class="nas-period">表示期間: {" ".join(items)}</p>'


def _render_nas_history_chart(
    df: pd.DataFrame, *, days: int | None = None, sys_path: str | None = None
) -> str:
    """NASの使用率推移を折れ線グラフ(インラインSVG)で表示する。

    **(不具合修正で新設)** NASカードをタップしても容量の履歴を見る手段が無かった。
    `analysis_service.load_nas_history`(`nas_records`、古い順)の`percent`列を描画する。

    **(UI改善)** 以前の描画は「縦軸0-100%固定」「点を時刻でなく件数で等間隔」だったため、
    使用率が数%しか動かないNASでは水平線にしか見えなかった。
    - 縦軸は実測の最小〜最大に余白を足した範囲(最低`_NAS_CHART_MIN_SPAN`%幅)にし、軸ラベル(%)を付ける。
    - 横軸は時刻で配置し、始点・終点の日付を付ける(記録が欠けた区間は線が飛ぶ)。
    - グラフの上に「空き容量・使用率・増加ペース・満杯までの目安」を文字で出す(`compute_nas_forecast`)。
    - `days`と`sys_path`を渡すと、表示期間(7/30/90日)の切替リンクを付ける。
    グラフだけでは正確な値を読み取れないため、`<details>`の詳細テーブル(直近10件)も添える。
    """
    period_html = _render_nas_period_links(sys_path, days) if days is not None and sys_path else ""
    if df.empty or "percent" not in df.columns or len(df) < 2:
        return f'{period_html}<p class="empty-note">表示できるデータがありません</p>'

    plot = df.assign(_pct=pd.to_numeric(df["percent"], errors="coerce")).dropna(subset=["_pct"])
    plot = plot.assign(_t=pd.to_datetime(plot["timestamp"], errors="coerce")).dropna(subset=["_t"])
    if len(plot) < 2:
        return f'{period_html}<p class="empty-note">表示できるデータがありません</p>'
    plot = _downsample_by_time(plot, _NAS_CHART_MAX_POINTS)

    values = plot["_pct"].astype(float)
    w, h = _NAS_CHART_WIDTH, _NAS_CHART_HEIGHT
    x0, x1 = _NAS_CHART_PAD_X, w - 8
    y0, y1 = _NAS_CHART_PAD_TOP, h - _NAS_CHART_PAD_BOTTOM
    lo, hi = float(values.min()), float(values.max())
    pad = max((_NAS_CHART_MIN_SPAN - (hi - lo)) / 2.0, 1.0)
    lo, hi = max(0.0, lo - pad), min(100.0, hi + pad)
    if hi - lo < _NAS_CHART_MIN_SPAN:  # 0%/100%の端に張り付いたときは反対側へ広げる
        lo, hi = (0.0, _NAS_CHART_MIN_SPAN) if lo <= 0 else (100.0 - _NAS_CHART_MIN_SPAN, 100.0)
    t_start, t_end = plot["_t"].iloc[0], plot["_t"].iloc[-1]
    t_span = max((t_end - t_start).total_seconds(), 1.0)

    def _y(v: float) -> float:
        return y1 - (max(lo, min(hi, v)) - lo) / (hi - lo) * (y1 - y0)

    def _x(t) -> float:
        return x0 + (t - t_start).total_seconds() / t_span * (x1 - x0)

    points = " ".join(f"{_x(t):.1f},{_y(v):.1f}" for t, v in zip(plot["_t"], values))
    mid = (lo + hi) / 2.0
    grid = "".join(
        f'<line x1="{x0}" y1="{_y(v):.1f}" x2="{x1}" y2="{_y(v):.1f}" class="nas-chart-grid" />'
        f'<text x="{x0 - 4}" y="{_y(v) + 3:.1f}" text-anchor="end" class="nas-chart-label">{v:.0f}%</text>'
        for v in (hi, mid, lo)
    )
    oldest_at = home_status_service.format_short_timestamp(t_start)
    latest_at = home_status_service.format_short_timestamp(t_end)
    x_labels = (
        f'<text x="{x0}" y="{h - 4}" text-anchor="start" class="nas-chart-label">{html.escape(oldest_at)}</text>'
        f'<text x="{x1}" y="{h - 4}" text-anchor="end" class="nas-chart-label">{html.escape(latest_at)}</text>'
    )
    latest = float(values.iloc[-1])
    svg = (
        f'<svg viewBox="0 0 {w} {h}" class="nas-chart" role="img" '
        f'aria-label="NASの使用率推移。{html.escape(oldest_at)}から{html.escape(latest_at)}まで、'
        f'現在の使用率は{latest:.0f}パーセント">'
        f"{grid}"
        f'<polyline points="{points}" class="nas-chart-line" fill="none" />'
        f"{x_labels}"
        "</svg>"
    )
    free_gb = pd.to_numeric(df["free_gb"], errors="coerce").dropna() if "free_gb" in df.columns else None
    free_text = f"空き {int(free_gb.iloc[-1]):,}GB ・ " if free_gb is not None and not free_gb.empty else ""
    caption = (
        f'<p class="meta"><b>{free_text}現在 {latest:.0f}%</b> ・ {html.escape(oldest_at)} 〜 {html.escape(latest_at)}'
        "(縦軸は実測の範囲に合わせています)</p>"
    )
    detail_table = _render_simple_table(
        df.tail(10).iloc[::-1], {"timestamp": "日時", "percent": "使用率(%)", "free_gb": "空き(GB)"}
    )
    return (
        f"{period_html}{caption}{_format_nas_forecast(compute_nas_forecast(df))}{svg}"
        f"<details><summary>詳細データを見る</summary>{detail_table}</details>"
    )


# アップデートページで最初から開いて見せる件数。これを超える分は<details>で折りたたむ。
_RELEASES_VISIBLE = 20


def _render_release_card(entry: dict[str, Any]) -> str:
    """更新履歴1件。**取得元(外部アプリ)由来の文字列なので、すべてエスケープして出す**。"""
    version = f'<span>v{html.escape(entry["version"])}</span>' if entry.get("version") else ""
    parts = [
        (
            '<div class="release-card">'
            '<div class="release-head">'
            f'<span class="release-badge release-badge-{html.escape(entry["app"])}">{html.escape(entry["app_label"])}</span>'
            f"{version}"
            f'<span class="meta">{html.escape(entry["date"])}</span>'
            "</div>"
        )
    ]
    if entry.get("title"):
        parts.append(f'<div class="release-title">{html.escape(entry["title"])}</div>')
    if entry.get("summary"):
        parts.append(f'<p>{html.escape(entry["summary"])}</p>')
    if entry.get("details"):
        parts.append("<ul>" + "".join(f"<li>{html.escape(d)}</li>" for d in entry["details"]) + "</ul>")
    parts.append("</div>")
    return "".join(parts)


def render_updates_page(
    entries: list[dict[str, Any]],
    sources: list[dict[str, Any]],
    *,
    dashboard_path: str,
    selected_app: str | None = None,
) -> str:
    """📜 アップデート: ダッシュボード・ファミクエ・あさノート・よるノートの更新履歴を、
    日付の新しい順に1本で表示する。

    `entries`/`sources`は`release_history_service.get_release_history`の戻り値。
    `selected_app`(アプリのキー)を渡すとそのアプリだけに絞る(未知の値は無視して全件)。
    取得に失敗したアプリは、画面の上に注意を出す(古い内容があればそれを表示する)。
    """
    known = {s["app"] for s in sources}
    if selected_app not in known:
        selected_app = None
    base = f"{dashboard_path.rstrip('/')}/updates"
    counts = {s["app"]: len(s["entries"]) for s in sources}
    # f-stringの式の中にバックスラッシュを書けるのはPython 3.12以降(実機・CIは3.11)なので、
    # 属性の文字列は式の外で作る。
    active_attr = ' class="active"'
    chips = [f'<a href="{html.escape(base)}"{active_attr if selected_app is None else ""}>すべて({len(entries)})</a>'] + [
        f'<a href="{html.escape(base)}?app={html.escape(s["app"])}"'
        f'{active_attr if selected_app == s["app"] else ""}>'
        f'{html.escape(s["label"])}({counts[s["app"]]})</a>'
        for s in sources
    ]
    warnings = "".join(
        f'<p class="release-warn">⚠️ {html.escape(s["label"])}: {html.escape(s["error"])}</p>'
        for s in sources
        if not s["ok"] and (selected_app is None or selected_app == s["app"])
    )
    shown = [e for e in entries if selected_app is None or e["app"] == selected_app]
    if not shown:
        cards = '<p class="empty-note">表示できる更新履歴がありません</p>'
    else:
        head = "".join(_render_release_card(e) for e in shown[:_RELEASES_VISIBLE])
        rest = shown[_RELEASES_VISIBLE:]
        more = (
            f"<details><summary>さらに{len(rest)}件を表示</summary>{''.join(_render_release_card(e) for e in rest)}</details>"
            if rest
            else ""
        )
        cards = head + more
    # #1236: 開いた元は「🛠️ 管理者向け」(`/sys/admin` のリンク)なので、そこへ戻す(以前はシステム一覧へ戻っていた)。
    body = (
        f"{_back_link(dashboard_path, 'sys/admin', '管理者向け')}"
        "<h1>📜 アップデート</h1>"
        '<p class="meta">ダッシュボード・ファミクエ・あさノート・よるノートの更新履歴を、新しい順にまとめています。</p>'
        f'<div class="release-filter">{"".join(chips)}</div>'
        f"{warnings}"
        f"{cards}"
    )
    return _page_shell("アップデート - おうちの様子", body, dashboard_path=dashboard_path, current="sys")


def _format_boot_time(value: Any) -> str:
    """起動履歴の時刻(ISO8601)を「10/09 21:05」形式にする。読めない値は空文字。"""
    return home_status_service.format_short_timestamp(value)


_BOOT_REASON_BADGE_CLASS = {
    system_info_service.REASON_UPDATE: "badge badge-info",
    system_info_service.REASON_MANUAL: "badge badge-warn",
    system_info_service.REASON_NIGHTLY: "badge badge-info",
    system_info_service.REASON_ROLLBACK: "badge badge-warn",
}


def _render_boot_history_box(boots: list[dict[str, Any]]) -> str:
    """サーバーの起動履歴(新しい順)をカードで表示する。`system_info_service.get_boot_history`の結果を受け取る。

    起動の記録は`unified_server`の起動時に1行ずつ追記される。異常終了は記録できないため、
    「起動した時刻」の履歴であることを注記する。先頭の1件は「最新の起動」として強調する。"""
    if not boots:
        body = '<p class="empty-note">起動の記録はまだありません(この機能の導入後の最初の起動から記録されます)</p>'
    else:
        cards = []
        for i, b in enumerate(boots):
            sha = b.get("commit_sha") or "不明"
            subject = b.get("commit_subject") or ""
            branch = b.get("branch") or ""
            reason = system_info_service.REASON_LABELS.get(b.get("reason") or "", "不明")
            badge_cls = _BOOT_REASON_BADGE_CLASS.get(b.get("reason") or "", "badge")
            latest = '<span class="badge badge-ok">最新の起動</span>' if i == 0 else ""
            branch_html = f'<div class="boot-branch">ブランチ: {html.escape(branch)}</div>' if branch else ""
            cards.append(
                f'<li class="boot-card{" is-latest" if i == 0 else ""}">'
                '<div class="boot-card-head">'
                f'<span class="boot-time">{html.escape(_format_boot_time(b.get("booted_at")))}</span>'
                f"{latest}"
                f'<span class="{badge_cls}">{html.escape(reason)}</span>'
                "</div>"
                f'<div class="boot-commit"><span class="git-commit-sha">{html.escape(str(sha))}</span> {html.escape(subject)}</div>'
                f"{branch_html}"
                "</li>"
            )
        body = (
            f'<ul class="boot-list">{"".join(cards)}</ul>'
            '<p class="meta">起動した時刻の履歴です(停電などの異常終了そのものは記録されません)。</p>'
        )
    return f'<div class="info-box" id="boot-history"><h2>🔁 サーバーの起動履歴</h2>{body}</div>'


def _render_git_status_box() -> str:
    """Gitの状態の枠。中身はページ表示後に`static/dashboard/git_status.js`が`/api/system/git/status`から埋める
    (`git fetch`を含み遅いので、ページ本体では待たない)。"""
    return (
        '<div class="info-box" id="git-status"><h2>🔀 Gitの状態</h2>'
        '<div id="gitStatusBody"><p class="meta">確認中...</p></div></div>'
    )




def _render_log_download_box(log_groups: list[Any], *, sys_path: str) -> str:
    """📄 ログのダウンロード。チェックで選んだログをまとめて1つのテキストとして保存できる。

    `x.log` と、logrotateで退避された `x.log.1` は1つのチェックボックスにまとめる(古い順に連結される)。
    機密情報は伏せて返る。

    #1237: 合計の上限(`LOG_DOWNLOAD_MAX_TOTAL_MB`)を画面に書き、各チェックボックスに返却サイズの見積もり
    (`data-bytes`。サーバーの413判定と同じ `estimated_download_bytes`)を持たせる。`maintenance.js` が
    選んだ合計を表示し、1つも選んでいない・上限を超えたときはボタンを押せなくして理由を出す。
    JSが無いときはボタンは押せたままで、サーバー側の入力エラーは日本語の案内画面になる(#1225)。
    """
    if not log_groups:
        body = '<p class="meta">ダウンロードできるログはありません。</p>'
    else:
        rows = []
        for g in log_groups:
            detail = " / ".join(
                f'{"1つ前" if f.name.endswith(".log.1") else "最新"} {f.size / 1024:.0f}KB・{f.mtime.strftime("%m/%d %H:%M")}'
                for f in g.files
            )
            size = log_download_service.estimated_download_bytes([g])
            rows.append(
                '<li><label class="log-row">'
                f'<input type="checkbox" name="group" value="{html.escape(g.key)}" data-bytes="{int(size)}">'
                f'<span>{html.escape(g.key)}<span class="meta"> {html.escape(detail)}</span></span>'
                "</label></li>"
            )
        body = (
            f'<form method="get" action="{html.escape(sys_path)}/logs" id="logDownloadForm"'
            f' data-max-bytes="{int(log_download_service.max_total_bytes())}">'
            f'<ul class="log-list">{"".join(rows)}</ul>'
            '<p class="meta" id="logDownloadTotal" role="status" aria-live="polite"></p>'
            '<button type="submit" class="primary log-submit" id="logDownloadBtn">選択したログをダウンロード</button>'
            "</form>"
        )
    return (
        '<div class="info-box" id="log-download">'
        "<h2>📄 ログのダウンロード</h2>"
        '<p class="meta">チェックしたログを1つのテキストにまとめて保存します。トークン等は伏せて返しますが、'
        "氏名やIPアドレスは伏せません。"
        f"一度に保存できるのは合計 {int(config.LOG_DOWNLOAD_MAX_TOTAL_MB)}MB までです。</p>"
        f"{body}"
        "</div>"
    )


# システムの詳細画面(`/sys/<キー>`)。(キー, 見出し)。並びは一覧のカードの順。
SYS_SECTIONS: tuple[tuple[str, str], ...] = (
    ("server", "🖥️ サーバー"),
    ("nas", "🗄️ NAS"),
    ("health", "🩺 定期チェック"),
    ("backup", "📦 バックアップ"),
    ("data", "⚡ データの更新"),
    ("apps", "📱 アプリ"),
    ("admin", "🛠️ 管理者向け"),
)
SYS_SECTION_TITLES: dict[str, str] = dict(SYS_SECTIONS)
_SYS_GRID_VARIANTS = {"sys": "compact"}


def _health_card_status(health: dict[str, Any] | None) -> tuple[str, str, str | None]:
    """「🩺 定期チェック」カードの(値, 色, 補足)。`health` は `read_health_result()` の戻り値。"""
    if health is None:
        return "⚪ 記録なし", "theme-gray", None
    checked = f"最後のチェック: {home_status_service.format_short_timestamp(health['checked_at'])}"
    if health["stale"]:
        return "🔴 止まっています", "theme-red", checked
    if health["anomalies"]:
        return f"🔴 {len(health['anomalies'])}件の異常", "theme-red", checked
    return "🟢 異常なし", "theme-green", checked


def _data_card_status(rows: list[dict[str, Any]]) -> tuple[str, str, str | None]:
    """「⚡ データの更新」カードの(値, 色, 補足)。`build_freshness_rows` の全行を見る。

    「🖥️ サーバー本体」の行も含める: 「🖥️ サーバー」カードは応答が取れないとき灰(分からない)になり
    赤にならないため、ここで数えないとシステム冒頭のサマリー(赤のカードの数、#1223)から抜け落ちる。
    """
    red = [r for r in rows if r["state"] == "red"]
    if red:
        return f"🔴 {len(red)}件停止", "theme-red", "・".join(_strip_label_icon(r["label"]) for r in red)
    return "🟢 正常", "theme-green", "電気・環境・NAS・駐車場カメラ"


def _strip_label_icon(label: str) -> str:
    return label.split(" ", 1)[-1]


# 外部アプリがこの数以上まとめて「確認できません」なら、こちらの回線を疑う補足を出す(#1240)。
_APPS_UNREACHABLE_NETWORK_HINT_MIN = 2


def _apps_card_status(link_health: dict[str, bool | str | None] | None) -> tuple[str, str, str | None]:
    """「📱 アプリ」カードの(値, 色, 補足)。`collect_link_health` の結果を見る(None はまだ確認中)。

    #1240: 停止中(赤)に数えるのは、相手が答えてエラーだったもの(False)だけ。接続できない・時間切れ
    (`LINK_UNREACHABLE`)は「確認できません」(灰)にし、複数がまとめて確かめられないときは
    インターネットの不調の可能性を補足に出す。
    """
    names = {"quest": "ファミクエ", "asa_note": "あさノート", "yoru_note": "よるノート"}
    health = link_health or {}
    down = [names.get(k, k) for k, v in health.items() if v is False]
    if down:
        return f"🔴 {len(down)}件停止", "theme-red", "・".join(down)
    unreachable = [names.get(k, k) for k, v in health.items() if v == home_status_service.LINK_UNREACHABLE]
    if unreachable:
        sub = "・".join(unreachable)
        if len(unreachable) >= _APPS_UNREACHABLE_NETWORK_HINT_MIN:
            sub += "(インターネットにつながっていない可能性があります)"
        return f"⚪ {len(unreachable)}件 確認できません", "theme-gray", sub
    if not health or any(v is None for v in health.values()):
        return "⚪ 確認中", "theme-gray", None
    return "🟢 すべて稼働中", "theme-green", "・".join(names.get(k, k) for k in health)


def build_sys_cards(
    cards,
    rows: list[dict[str, Any]],
    *,
    health: dict[str, Any] | None,
    link_health: dict[str, bool | str | None] | None,
) -> list:
    """システムページの一覧に並べるカード(`SYS_SECTIONS` の順)。どれもタップでその詳細画面(`/sys/<キー>`)。

    サーバー・NASは `home_status_service.build_status_cards` のカードをそのまま使う(ホームのタイルと
    同じ判定・同じ値にするため)。`rows` は `build_freshness_rows` の結果。
    """
    card = home_status_service.StatusCard
    by_title = {c.title: c for c in cards}
    server = by_title.get("🖥️ サーバー") or card("🖥️ サーバー", "⚪ 取得できません", "theme-gray")
    nas = by_title.get("🗄️ NAS") or card("🗄️ NAS", "⚪ データなし", "theme-gray")
    health_val, health_theme, health_sub = _health_card_status(health)
    data_val, data_theme, data_sub = _data_card_status(rows)
    apps_val, apps_theme, apps_sub = _apps_card_status(link_health)
    return [
        server._replace(group="sys", tab="sys", anchor="/server"),
        nas._replace(group="sys", tab="sys", anchor="/nas"),
        card("🩺 定期チェック", health_val, health_theme, tab="sys", group="sys", sub=health_sub, anchor="/health"),
        # #1227: バックアップ・管理者向けは状態を持たない入口なので、状態の色ではなくナビの見た目にする。
        card("📦 バックアップ", "手動で実行", home_status_service.NAV_CARD_THEME, tab="sys", group="sys",
             sub="最新の確認もここから", anchor="/backup"),
        card("⚡ データの更新", data_val, data_theme, tab="sys", group="sys", sub=data_sub, anchor="/data"),
        card("📱 アプリ", apps_val, apps_theme, tab="sys", group="sys", sub=apps_sub, anchor="/apps"),
        card("🛠️ 管理者向け", "更新・再起動", home_status_service.NAV_CARD_THEME, tab="sys", group="sys",
             sub="ログ・アップデート履歴", anchor="/admin"),
    ]


def render_sys_page(
    sys_cards,
    rows: list[dict[str, Any]],
    *,
    dashboard_path: str,
    health: dict[str, Any] | None = None,
) -> str:
    """🔧 システム(一覧): 全体サマリーとカード(`build_sys_cards`)。カードをタップすると詳細画面を開く。

    以前は各機能の最終更新・定期チェック・NASの容量推移・バックアップ・管理者向けの折りたたみが
    1ページに縦に並び、スマホでは下までスクロールしないと全体が分からなかった。ホームと同じ
    カードで状態を一目で示し、中身は `render_sys_detail_page` の詳細画面へ移した。

    冒頭の「確認が必要です」の件数は、一覧に並ぶ赤のカードの枚数(`render_sys_summary`。#1223)。
    `rows`・`health` はカードの判定(`build_sys_cards`)に使い済みで、ここでは数えない(互換のため引数は残す)。
    """
    body = (
        "<h1>🔧 システム</h1>"
        f"{render_sys_summary(sys_cards, dashboard_path=dashboard_path)}"
        f"{home_status_service.render_status_grid_html(sys_cards, dashboard_path=dashboard_path, show_group_titles=False, variants=_SYS_GRID_VARIANTS)}"
        f"{_render_app_link(dashboard_path)}"
        f"{_render_help_link(dashboard_path)}"
    )
    return _page_shell("システム - おうちの様子", body, dashboard_path=dashboard_path, current="sys")


# === アプリと通知 ===

def _render_app_link(dashboard_path: str) -> str:
    """システム一覧の下に置く「アプリと通知」への入口。"""
    href = html.escape(f"{dashboard_path.rstrip('/')}/app")
    return (
        f'<div class="link-grid"><a class="nav-card" href="{href}">📲 アプリと通知'
        '<span class="nav-card-sub">ホーム画面への追加・このスマホへの通知</span></a></div>'
    )


def render_app_page(*, dashboard_path: str) -> str:
    """「📲 アプリと通知」。端末ごとの状態はブラウザにしか分からないので、ボタンと文言は
    `static/dashboard/push.js` が切り替える(読み込めるまでは押せない)。"""
    base = html.escape(config.DASHBOARD_BASE_PATH)
    body = (
        _back_link(dashboard_path, "sys", "システム")
        + "<h1>📲 アプリと通知</h1>"
        "<h2>ホーム画面に追加</h2>"
        '<p id="installState">ブラウザのメニュー(︙)の「アプリをインストール」または'
        "「ホーム画面に追加」で追加できます。</p>"
        '<div class="app-actions"><button type="button" class="primary" id="installButton" hidden>アプリをインストール</button></div>'
        "<h2>このスマホへの通知</h2>"
        "<p>ホームの「いまの状態」に出る「確認が必要なこと」が新しく増えたら知らせます(5分ごとに確認)。</p>"
        '<p id="pushState" role="status">確認しています…</p>'
        '<div class="app-actions"><button type="button" class="primary" id="pushOn" hidden>通知をオンにする</button> '
        '<button type="button" class="primary" id="pushTest" hidden>テスト通知を送る</button> '
        '<button type="button" class="primary" id="pushOff" hidden>通知をオフにする</button></div>'
        f'<script src="{_static_url("push.js")}" data-base="{base}" defer></script>'
    )
    return _page_shell("アプリと通知 - おうちの様子", body, dashboard_path=dashboard_path, current="sys",
                       auto_reload=False)


# === カードの見方(#1230) ===

def _render_help_link(dashboard_path: str) -> str:
    """システム一覧の下に置く「見方」ページへの入口(下部ナビは増やさない)。ホームから2タップで開ける。"""
    href = html.escape(f"{dashboard_path.rstrip('/')}/help")
    return (
        f'<div class="link-grid"><a class="nav-card" href="{href}">📖 カードの色と見方'
        '<span class="nav-card-sub">色の意味・「静か」等になる基準</span></a></div>'
    )


def _help_rows() -> list[tuple[str, list[tuple[str, str]]]]:
    """カードごとの(見出し, [(表示, いつそうなるか)])。基準の数値はすべて判定に使っている定数から作る
    (定数を変えると説明も変わる。文書と実装がずれないように)。"""
    h = home_status_service

    def hours(minutes: float) -> str:
        return f"{minutes / 60:g}時間"

    return [
        ("👵 高砂 (実家)", [
            ("🟢 元気", f"最後に動きがあってから{hours(h.TAKASAGO_ACTIVE_MIN)}以内"),
            ("🟡 静か", f"{hours(h.TAKASAGO_ACTIVE_MIN)}〜{hours(h.TAKASAGO_QUIET_MIN)}、動きがない"),
            ("🔴 N時間 動きなし", f"{hours(h.TAKASAGO_QUIET_MIN)}以上、動きがない"),
        ]),
        ("🏠 伊丹 (自宅)", [
            ("🟢 活動中 (今)", f"人感センサーが{h.ITAMI_NOW_MIN}分以内に動きを検知"),
            ("🟢 活動中", f"{h.ITAMI_ACTIVE_MIN}分以内に動きを検知(人感センサーの記録が無いときはドアの開閉)"),
            ("🟡 静か", f"{h.ITAMI_ACTIVE_MIN}分以上、動きがない"),
        ]),
        ("🚗 駐車場", [
            ("🅿️ 駐車中 / 🚙 外出中", "駐車場カメラの録画から、車があるかを10分ごとに判定(外出中は青=お知らせ)"),
            ("🟡 判定が止まっています", f"最後の判定から{h.CAR_STATE_STALE_MINUTES}分以上たっている"),
            ("⚪ 判定できません", "判定の結果が分からない"),
        ]),
        ("🎥 カメラ", [
            ("🟢 録画中", "すべてのカメラが録画できている"),
            ("🔴 録画停止", "1台でも録画が止まっている(止まったカメラの名前が出ます)"),
            ("🔵 N分前に検知", "録画の状態が分からないときは、最後に動きを検知した時刻をお知らせ"),
            ("⚪ 24時間 検知なし", "録画の状態が分からず、24時間動きを検知していない"),
        ]),
        ("🌡️ 室温", [
            ("🔴 (補足に「暑い」)", f"{h.CLIMATE_HOT_C:g}℃以上"),
            ("🟡 (補足に「寒い」)", f"{h.CLIMATE_COLD_C:g}℃未満"),
            ("🟢", f"{h.CLIMATE_COLD_C:g}℃以上{h.CLIMATE_HOT_C:g}℃未満"),
            ("補足に「乾燥」", f"湿度{h.CLIMATE_DRY_PCT:g}%未満"),
            ("🟡 (補足に「更新が止まっています」)", f"最後の記録から{h.CLIMATE_STALE_MIN}分以上たっている"),
            ("⚪ データなし", f"{hours(h.CLIMATE_MAX_AGE_MIN)}以上、記録がない"),
        ]),
        ("🖥️ サーバー", [
            ("🔴 メモリ不足", f"メモリの使用率が{h.SERVER_MEMORY_ALERT_PERCENT}%以上"),
            ("⚪ 取得できません", "状態を読み取れなかった"),
        ]),
        ("🗄️ NAS(録画や写真を保存している装置)", [
            ("🔴 応答なし", "NASが応答しない"),
            ("⚪ データなし", "状態の記録がない"),
        ]),
        ("🩺 定期チェック", [
            ("🔴 N件の異常", "1時間ごとのチェックで異常が見つかった"),
            ("🔴 止まっています", f"チェックの結果が{hours(h.HEALTH_RESULT_STALE_MIN)}以上更新されていない(チェック自体が止まっている)"),
        ]),
        ("📱 アプリ(ファミクエ・あさノート・よるノート)", [
            ("🔴 停止中", "アプリに接続でき、エラーが返ってきた"),
            ("⚪ 確認できません", "アプリに接続できなかった・時間切れ(家のインターネットの不調でもこうなります)"),
        ]),
    ]


def render_help_page(*, dashboard_path: str) -> str:
    """「📖 カードの色と見方」(#1230)。色の意味(`home_status_service.CARD_THEME_MEANINGS`)と、
    カードごとに「静か」「判定が止まっています」等になる基準を1ページで示す。

    以前は基準がコードの中にしか無く、「🟡 静か」が異常なのか、「⚪」が何かを家族が確かめられなかった。
    """
    colors = "".join(
        f'<tr><td class="help-color"><span class="help-swatch {html.escape(theme)}"></span>{html.escape(name)}</td>'
        f"<td>{html.escape(meaning)}</td></tr>"
        for theme, name, meaning in home_status_service.CARD_THEME_MEANINGS
    )
    sections = "".join(
        f'<h2>{html.escape(title)}</h2><table class="simple-table help-table"><tbody>'
        + "".join(f"<tr><td>{html.escape(label)}</td><td>{html.escape(rule)}</td></tr>" for label, rule in rows)
        + "</tbody></table>"
        for title, rows in _help_rows()
    )
    body = (
        f"{_back_link(dashboard_path, 'sys', 'システム')}"
        "<h1>📖 カードの色と見方</h1>"
        '<h2>色の意味</h2><table class="simple-table help-table"><tbody>'
        f"{colors}</tbody></table>"
        '<p class="meta">色だけでなく、先頭の記号(🟢🟡🔴⚪)や文字でも分かるようにしています。'
        "「📦 バックアップ」「🛠️ 管理者向け」のように色の帯が無いカードは、状態ではなく画面への入口です。</p>"
        f"{sections}"
    )
    return _page_shell("カードの見方 - おうちの様子", body, dashboard_path=dashboard_path, current="sys")


def _render_server_info(memory: dict[str, float] | None, disk: dict[str, float] | None) -> str:
    rows = [{
        "label": "応答",
        "text": "正常に応答しています" if memory else "応答を確認できませんでした",
        "state": "ok" if memory else "red",
    }]
    if memory and "percent" in memory:
        rows.append({"label": "メモリの使用率", "text": f"{int(memory['percent'])}%", "state": "info"})
    if disk and "percent" in disk:
        rows.append({"label": "保存容量の使用率", "text": f"{int(disk['percent'])}%", "state": "info"})
    return f'<div class="info-box" id="server-info"><h2>いまの状態</h2>{_render_freshness_rows(rows)}</div>'


def _render_backup_box() -> str:
    # 日常的に使える安全な操作。影響の大きい再起動系は「管理者向け」の詳細画面にまとめる。
    return (
        '<div class="maintenance-box" id="backup">'
        "<h3>📦 バックアップ</h3>"
        "<p>データベースを今すぐバックアップします。</p>"
        '<p class="meta" id="backupLatest">最新のバックアップ: 確認中...</p>'
        '<button type="button" class="primary" id="backupBtn" onclick="dashboardBackup()">'
        "📦 今すぐバックアップ</button>"
        '<div id="backupResult" class="maintenance-result" role="status" aria-live="polite"></div>'
        "</div>"
    )


# 「⚡ 電気」ページで家族向けに「準備中」と出る項目の、管理者向けの確認方法(#1234)。
# 以前は電気ページ(家族向け)にコマンドや設定名がそのまま出ていた。
_POWER_SETUP_NOTES: tuple[tuple[str, str], ...] = (
    ("気温との関係が出ない", "実機で python monitors/weather_monitor.py --backfill-days 400 を一度実行すると過去分が入り、以降は自動で更新されます。"),
    ("テレビの使い方が「登録されていません」", ".env の TV_PLUG_DEVICE_ID にテレビのプラグの機器IDを設定してください。"),
    ("テレビの使い方が「記録はまだありません」", "そのプラグが devices.json の監視対象に入っているか確認してください。"),
)


def _render_power_setup_notes() -> str:
    items = "".join(
        f"<li><strong>{html.escape(title)}</strong><div class=\"meta\">{html.escape(text)}</div></li>"
        for title, text in _POWER_SETUP_NOTES
    )
    return (
        '<details class="info-box" id="power-setup"><summary>⚡ 電気ページに出ない項目があるとき</summary>'
        f'<ul class="health-list">{items}</ul></details>'
    )


def _render_admin_section(dashboard_path: str, log_groups: list[Any]) -> str:
    base = html.escape(dashboard_path.rstrip("/"))
    sys_path = dashboard_path.rstrip("/") + "/sys"
    return (
        f'<div class="link-grid"><a class="nav-card" href="{base}/updates">'
        '📜 アップデート<span class="nav-card-sub">各アプリの更新履歴</span></a>'
        f'<a class="nav-card" href="{base}/escape/switch">'
        '🗝️ 脱出ゲーム<span class="nav-card-sub">遊ぶ日だけスイッチを入れる</span></a></div>'
        '<div class="box-grid">'
        f"{_render_git_status_box()}"
        f"{_render_log_download_box(log_groups, sys_path=sys_path)}"
        "</div>"
        '<h2 id="maintenance">🛠️ メンテナンス</h2>'
        '<div class="maintenance-group">'
        '<p class="alerts alerts-warn">⚠️ 次の2つは再起動を伴います。再起動中はダッシュボードやIoT機器の操作が'
        "一時的に使えなくなり、数分かかることがあります。</p>"
        '<div class="box-grid">'
        '<div class="maintenance-box is-danger">'
        "<h3>⬇️ 最新に更新して再起動</h3>"
        "<p>GitHubの最新を取り込んで、システムを再起動します。"
        "取り込みに失敗した場合は再起動しません(新しい内容が無いときも再起動しません)。</p>"
        '<label class="confirm-row"><input type="checkbox" id="deployConfirm" onchange="'
        'document.getElementById(\'deployBtn\').disabled = !this.checked;">'
        "最新に更新して再起動することを理解しました</label>"
        '<button type="button" class="danger" id="deployBtn" disabled onclick="dashboardDeploy()">'
        "⬇️ 最新に更新して再起動</button>"
        '<div id="deployResult" class="maintenance-result" role="status" aria-live="polite"></div>'
        "</div>"
        '<div class="maintenance-box is-danger">'
        "<h3>🔄 システム再起動</h3>"
        "<p>更新は取り込まず、システムだけを再起動します。</p>"
        '<label class="confirm-row"><input type="checkbox" id="restartConfirm" onchange="'
        'document.getElementById(\'restartBtn\').disabled = !this.checked;">'
        "再起動することを理解しました</label>"
        '<button type="button" class="danger" id="restartBtn" disabled onclick="dashboardRestart()">'
        "🔄 システム再起動</button>"
        '<div id="restartResult" class="maintenance-result" role="status" aria-live="polite"></div>'
        "</div>"
        "</div>"
        "</div>"
        f"{_render_power_setup_notes()}"
    )


def render_sys_detail_page(
    section: str,
    *,
    dashboard_path: str,
    sys_cards=(),
    rows: list[dict[str, Any]] | None = None,
    memory: dict[str, float] | None = None,
    disk: dict[str, float] | None = None,
    nas_history: pd.DataFrame | None = None,
    nas_days: int = NAS_HISTORY_DEFAULT_DAYS,
    boot_history: list[dict[str, Any]] | None = None,
    log_groups: list[Any] | None = None,
    health: dict[str, Any] | None = None,
    link_health: dict[str, bool | str | None] | None = None,
    quest_path: str = "",
    asa_note_url: str = "",
    yoru_note_url: str | None = None,
) -> str:
    """システムの詳細画面(`/sys/<section>`。`section` は `SYS_SECTIONS` のキー)。一覧のカードをタップした先。

    - server: いまの状態(応答・メモリ・保存容量)とサーバーの起動履歴
    - nas: NASの容量推移(`?nas_days=7|30|90`)
    - health: 定期チェック(`monitors/health_watch.py`。毎時)の結果と履歴
    - backup: 今すぐバックアップ(`static/dashboard/maintenance.js`)
    - data: 各機能の最終更新時刻(`build_freshness_rows`)
    - apps: ファミクエ・あさノート・よるノートの稼働状況とリンク
    - admin: アップデート履歴・Gitの状態・ログのダウンロード・更新/再起動(誤操作しにくいよう一覧からは1段奥)

    画面の先頭には一覧と同じカードを置く(どの状態の詳細を見ているかが分かるように)。
    """
    if section not in SYS_SECTION_TITLES:
        section = "server"
    sys_path = dashboard_path.rstrip("/") + "/sys"
    card = next((c for c in sys_cards if c.anchor == f"/{section}"), None)
    card_html = (
        home_status_service.render_status_grid_html([card], show_group_titles=False, variants=_SYS_GRID_VARIANTS)
        if card is not None else ""
    )
    extra_head = ""
    if section == "server":
        content = _render_server_info(memory, disk) + _render_boot_history_box(boot_history or [])
    elif section == "nas":
        content = (
            '<div class="info-box" id="nas-history"><h2>容量の推移</h2>'
            f"{_render_nas_history_chart(nas_history if nas_history is not None else pd.DataFrame(), days=nas_days, sys_path=sys_path + '/nas')}"
            "</div>"
        )
    elif section == "health":
        content = _render_health_check_box(health)
    elif section == "backup":
        content = _render_backup_box()
        extra_head = _script_tag("maintenance.js")
    elif section == "data":
        content = f'<div class="info-box" id="freshness"><h2>各機能の最終更新</h2>{_render_freshness_rows(rows or [])}</div>'
    elif section == "apps":
        content = _render_external_links(quest_path, asa_note_url, link_health, yoru_note_url)
    else:  # admin
        content = _render_admin_section(dashboard_path, log_groups or [])
        extra_head = _script_tag("maintenance.js") + _script_tag("git_status.js")
    title = SYS_SECTION_TITLES[section]
    body = (
        f"{_back_link(dashboard_path, 'sys', 'システム')}"
        f"<h1>{html.escape(title)}</h1>"
        f"{card_html}"
        f"{content}"
    )
    return _page_shell(
        f"{title.split(' ', 1)[-1]} - おうちの様子", body, extra_head=extra_head,
        dashboard_path=dashboard_path, current="sys",
    )
