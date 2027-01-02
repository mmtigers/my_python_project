# MY_HOME_SYSTEM/routers/dashboard_router.py
"""
ダッシュボード(かんたん表示)を `config.DASHBOARD_BASE_PATH` 配下で配信するルーター。

#829: 以前はStreamlit版の「詳細表示」(dashboard.py)と、それへのリバースプロキシ、
そして「かんたん表示」(カードのみの単一ページ)が別々に存在した。詳細表示・
表示モード切替UIを廃止し、かんたん表示を唯一のダッシュボードとする方針変更に伴い、
この`unified_server`自身がホーム/見守り/くらし/システム/カメラのページをHTMLで直接返す
構成に作り替えた(外部プロセスへの中継は無くなった)。見守り・システムは「一覧のカード →
タップで詳細画面(`/watch/<src>`・`/sys/<section>`)」の2段構成。

ページの組み立ては`services/dashboard_page_service.py`(Streamlit不使用)に委譲する
(CLAUDE.md「ルーターは薄く」の方針)。カードの判定・材料の取得キャッシュは
`services/home_status_service.py` が正であることに変わりはない。

ベースパス配下には、ページのほかに次のものも置く:

- スマートフォンのホーム画面に追加するためのマニフェストとアイコン
- ホームページの自動更新用に、カードのブロックだけを返す `{DASHBOARD_BASE_PATH}/status`
- 見守りページのカメラスナップショット画像
- ページ共通のCSS・各ページのJS(`static/dashboard/`。許可リスト方式、#949)
- オフライン画面用のService Worker(`{DASHBOARD_BASE_PATH}/sw.js`。スコープをベースパス配下にするため`static/`の外で返す)
"""
import json
from urllib.parse import urlencode

import pandas as pd
from fastapi import APIRouter, HTTPException, Query, Response
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from pydantic import BaseModel, Field

import config
from core.logger import setup_logging
from services import (
    dashboard_page_service,
    dashboard_pwa_service,
    home_status_service,
    lab_service,
    log_download_service,
    power_analysis_service,
    power_page_service,
    release_history_service,
    system_info_service,
    timelapse_service,
    web_push_service,
)

router = APIRouter()
logger = setup_logging("dashboard")

_BASE_PATH = config.DASHBOARD_BASE_PATH
_STATUS_PATH = f"{_BASE_PATH}/status"
# family-quest(PWA)への導線。定義の実体は `services/home_status_service.py` にある。
_QUEST_APP_PATH = home_status_service.QUEST_APP_PATH

# Streamlit版で使われていた `?tab=` の値と、新しいページパスの対応。
# 以前 `/dashboard?tab=watch` のようなURLをスマートフォンのホーム画面に置いていた
# 場合でも開けるよう、同じ値からリダイレクトする。
_LEGACY_TAB_REDIRECTS = {"home": _BASE_PATH, "watch": f"{_BASE_PATH}/watch",
                         "life": f"{_BASE_PATH}/life", "sys": f"{_BASE_PATH}/sys",
                         "updates": f"{_BASE_PATH}/updates"}


# --- スマートフォンのホーム画面に追加するための付帯物 ---
# 中継の総当たりルートは無くなったが、他の具体的なパス(`/watch`等)より
# **前**に定義する慣習は踏襲する(FastAPIは定義順に照合するため)。


@router.get(f"{_BASE_PATH}/app.webmanifest", include_in_schema=False)
def dashboard_manifest() -> Response:
    """ホーム画面に追加したときアドレスバー無し(standalone)で開くための定義。"""
    return Response(
        content=json.dumps(dashboard_pwa_service.build_dashboard_manifest(), ensure_ascii=False),
        media_type="application/manifest+json",
    )


@router.get(f"{_BASE_PATH}/icon-{{size}}.png", include_in_schema=False)
def dashboard_icon(size: int) -> Response:
    """ホーム画面アイコン。マニフェストと apple-touch-icon から参照される。"""
    if size not in dashboard_pwa_service.DASHBOARD_ICON_SIZES:
        raise HTTPException(status_code=404, detail="unknown icon size")
    return Response(
        content=dashboard_pwa_service.render_dashboard_icon_png(size),
        media_type="image/png",
        # 内容はコードから決まり、実質変わらない。実機の再取得を減らす。
        headers={"Cache-Control": "public, max-age=86400"},
    )


@router.get(f"{_BASE_PATH}/badge.png", include_in_schema=False)
def dashboard_badge() -> Response:
    """通知のステータスバーに出す小さいアイコン(Androidは透明度だけを使う)。"""
    return Response(
        content=dashboard_pwa_service.render_dashboard_badge_png(),
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@router.get(f"{_BASE_PATH}/sw.js", include_in_schema=False)
def dashboard_service_worker() -> FileResponse:
    """オフライン画面用のService Worker。スコープを`{DASHBOARD_BASE_PATH}/`にするため、`static/`配下ではなく
    ベースパス直下のURLで返す(Service Workerは自分のURLより上の階層を制御できない)。
    中身を変えたらすぐ切り替わるよう、毎回再検証させる。"""
    return FileResponse(
        dashboard_page_service.SERVICE_WORKER_PATH,
        media_type="text/javascript; charset=utf-8",
        headers={"Cache-Control": "no-cache"},
    )


@router.get(f"{_BASE_PATH}/m", include_in_schema=False)
def legacy_mobile_path_redirect() -> RedirectResponse:
    """旧「かんたん表示」(`/dashboard/m`)のURLを新しいホームページへ301で送る。

    Streamlit版廃止前は本体(詳細表示)とかんたん表示が別のURLだったため、
    スマートフォンのホーム画面にこちらを追加している可能性がある。ホームページと
    かんたん表示が統合された今、`{_BASE_PATH}/` がそのまま行き先になる。
    """
    return RedirectResponse(url=f"{_BASE_PATH}/", status_code=301)


# --- ホームページ ---


@router.get(_BASE_PATH, include_in_schema=False)
@router.get(f"{_BASE_PATH}/", include_in_schema=False)
def dashboard_home(
    tab: str | None = None, hm_loc: str | None = None, hm_metric: str | None = None, hm_src: str | None = None,
) -> Response:
    """ホームページ: いまの状態(サマリー)+ 見守り・室温のカード + システム・サービスのタイル。

    `tab` はStreamlit版で使っていたクエリパラメータ(`/dashboard?tab=watch`)。
    スマートフォンのホーム画面にこの形のURLを追加している可能性があるため、
    値があれば対応する新しいページへ302で送る。

    `hm_loc`/`hm_metric`/`hm_src` は過去30日ヒートマップの選択。ヒートマップは「くらし」ページへ
    移したので、これらが付いた古いURL(ブックマーク等)は同じ選択のままそちらへ302で送る。
    """
    if tab is not None:
        target = _LEGACY_TAB_REDIRECTS.get(tab, _BASE_PATH)
        return RedirectResponse(url=target, status_code=302)
    legacy = {k: v for k, v in (("hm_loc", hm_loc), ("hm_metric", hm_metric), ("hm_src", hm_src)) if v}
    if legacy:
        return RedirectResponse(url=f"{_BASE_PATH}/life?{urlencode(legacy)}#climate-heatmap", status_code=302)

    (cards, fetched_at, parts), pending = home_status_service.render_within_budget(_collect_home_status)
    return HTMLResponse(
        dashboard_page_service.render_home_page(
            cards,
            fetched_at,
            status_path=_STATUS_PATH,
            pending=pending,
            **parts,
        )
    )


def _collect_home_status():
    """ホームページ本体と自動更新フラグメントの材料。`home_status_service.render_within_budget` に渡し、
    材料の取得を同時に進める(外部サイト・NASの待ちで最初の描画を遅らせないため)。"""
    cards, fetched_at = home_status_service.collect_status_cards()
    return cards, fetched_at, _home_status_parts(cards)


def _home_status_parts(cards) -> dict:
    """ホームページ本体と自動更新フラグメントが共有する材料(同じ並び・同じ内容にするため1か所で作る)。"""
    dashboard_path = f"{_BASE_PATH}/"
    service_cards, alerts = home_status_service.collect_home_alerts(cards, dashboard_path=dashboard_path)
    return {
        "dashboard_path": dashboard_path,
        "refresh_sec": home_status_service.MOBILE_PAGE_REFRESH_SEC,
        "service_cards": service_cards,
        "alerts_html": home_status_service.render_home_alerts_html(alerts),
    }


def _climate_heatmap_html(
    hm_loc: str | None, hm_metric: str | None, hm_src: str | None = None,
    hm_view: str | None = None, hm_date: str | None = None, hm_dev: str | None = None,
) -> str:
    """「くらし」ページの「過去30日の温度/湿度/動き」。`hm_dev` は動きを1機器に絞る(不正なら「すべて」)。どれも10分キャッシュの集計から作る。
    選んでいる指標の分だけを読む(動きを選んでいないときは動きの集計に触れない)。
    `hm_view=day` は1日分を拠点ごとに並べる表示で、`hm_date` がその日(過去30日の範囲外・不正なら今日)。"""
    metric = dashboard_page_service.parse_climate_metric(hm_metric)
    is_activity = metric == "act"
    now = home_status_service.get_now_jst()
    return dashboard_page_service.render_home_climate_heatmap(
        pd.DataFrame() if is_activity or metric == "car" else home_status_service.get_hourly_climate(),
        now,
        dashboard_path=f"{_BASE_PATH}/",
        location=dashboard_page_service.parse_climate_location(hm_loc),
        metric=metric,
        days=home_status_service.CLIMATE_DAYS,
        activity=(
            home_status_service.get_hourly_activity(dashboard_page_service.activity_hourly_grids) if is_activity else None
        ),
        source=dashboard_page_service.parse_climate_source(hm_src),
        view=dashboard_page_service.parse_climate_view(hm_view),
        day=dashboard_page_service.parse_climate_date(hm_date, now.date(), home_status_service.CLIMATE_DAYS),
        car_away=home_status_service.get_hourly_car_away() if metric == "car" else None,
        device=hm_dev or None,
    )


@router.get(_STATUS_PATH, include_in_schema=False)
def dashboard_status_fragment() -> HTMLResponse:
    """ホームページの自動更新用(サマリー・カード・タイルのブロックだけを返す)。"""
    (cards, fetched_at, parts), pending = home_status_service.render_within_budget(_collect_home_status)
    return HTMLResponse(
        dashboard_page_service.render_home_status_section(cards, fetched_at, pending=pending, **parts)
    )


# --- 見守り / くらし / システム ---


@router.get(f"{_BASE_PATH}/watch", include_in_schema=False)
def dashboard_watch(
    date: str | None = None,
    device: str | None = None,
    hour: str | None = None,
    src: str | None = None,
    hdev: str | None = None,
    tl_all: str | None = None,
) -> Response:
    """見守りページ(一覧): 見守りのカード・カメラの写真・今日の動き。

    ログ・時間帯の詳細は詳細画面(`/watch/<src>`)、タイムラプスはカメラのページ(`/watch/live`)へ移した。
    移す前のURL(ヒートマップのマスの `?date=&hour=&src=`・`?tl_all=1` 等。ブックマークや開いたままの
    画面に残りうる)は、同じ内容の新しいページへ302で送る。`src` が無い `?date=`/`?device=` は防犯ログ
    ではなく元々センサーログ向けの指定が主だったが、行き先を1つに決められないため一覧を表示する。
    """
    if dashboard_page_service.parse_log_source(src) is not None:
        query = {k: v for k, v in (("date", date), ("device", device), ("hour", hour), ("hdev", hdev)) if v}
        suffix = f"?{urlencode(query)}" if query else ""
        target = f"{_BASE_PATH}/watch/{src}{suffix}"
        if hour:
            target += "#hour-log"
        return RedirectResponse(url=target, status_code=302)
    if tl_all is not None:
        return RedirectResponse(url=f"{_BASE_PATH}/watch/live?{urlencode({'tl_all': tl_all})}#timelapse-section", status_code=302)
    cards, _ = home_status_service.collect_status_cards()
    return HTMLResponse(
        dashboard_page_service.render_watch_page(
            cards,
            dashboard_path=f"{_BASE_PATH}/",
            snapshot_url_prefix=f"{_BASE_PATH}/snapshot",
            df_today=home_status_service.get_sensor_data_today(),
        )
    )


@router.get(f"{_BASE_PATH}/watch/live", include_in_schema=False)
def dashboard_watch_live(tl_all: str | None = None) -> HTMLResponse:
    """カメラのページ(下部ナビの「カメラ」)。ライブ映像・最近の写真・タイムラプス。
    `?camera=<id>` はブラウザ側(`camera.js`)が読み、そのカメラの再生を始める。
    `?tl_all=1`はタイムラプス一覧の先頭10件の上限を外す(動画は`/assets/timelapse/`の静的配信を使う)。"""
    return HTMLResponse(
        dashboard_page_service.render_watch_live_page(
            dashboard_path=f"{_BASE_PATH}/",
            snapshot_url_prefix=f"{_BASE_PATH}/snapshot",
            timelapses=timelapse_service.list_timelapses(),
            show_all_timelapses=tl_all == "1",
        )
    )


@router.get(f"{_BASE_PATH}/watch/{{src}}", include_in_schema=False)
def dashboard_watch_detail(
    src: str,
    date: str | None = None,
    device: str | None = None,
    hour: str | None = None,
    hdev: str | None = None,
) -> Response:
    """見守りの詳細画面(`src`=security|takasago|itami)。`?date=YYYY-MM-DD`でその日(JST)に絞る。
    `?device=<device_id>`でセンサーログをその機器だけに絞る(高砂・伊丹のみ。組み合わせ可)。
    `?hour=0〜23[&hdev=<device_id>]`はヒートマップのマスをタップした先で、その時間のログを出す
    (`date`未指定なら今日)。形式が不正な値は無視して通常表示にする(壊れたURLでも開けるように)。
    知らない`src`は見守りの一覧へ送る。"""
    if dashboard_page_service.parse_log_source(src) is None:
        return RedirectResponse(url=f"{_BASE_PATH}/watch", status_code=302)
    selected_date = dashboard_page_service.parse_log_date(date)
    if selected_date is not None:
        df_sensor = home_status_service.get_sensor_data_for_day(selected_date)
        df_heatmap = None  # 指定日の全件が既に df_sensor
    else:
        df_sensor = home_status_service.get_cached_materials().df_sensor
        # キャッシュは直近N件のため、ヒートマップ用に今日(JST)の全件を別に取る
        df_heatmap = home_status_service.get_sensor_data_today()
    card = None
    if src in ("takasago", "itami"):
        cards, _ = home_status_service.collect_status_cards()
        card = next((c for c in cards if c.anchor == f"/{src}"), None)
    return HTMLResponse(
        dashboard_page_service.render_watch_detail_page(
            src,
            df_sensor,
            dashboard_path=f"{_BASE_PATH}/",
            selected_date=selected_date,
            selected_device=device or None,
            df_heatmap=df_heatmap,
            hour=dashboard_page_service.parse_log_hour(hour),
            hour_device=hdev or None,
            card=card,
        )
    )


@router.get(f"{_BASE_PATH}/life", include_in_schema=False)
def dashboard_life(
    hm_loc: str | None = None, hm_metric: str | None = None, hm_src: str | None = None,
    hm_view: str | None = None, hm_date: str | None = None, hm_dev: str | None = None,
) -> HTMLResponse:
    """くらしページ。`hm_dev=<機器キー>`は動きを1機器に絞る。`?hm_loc=itami|takasago|nagaokakyo&hm_metric=temp|hum|act&hm_src=security|takasago|itami`は
    過去30日ヒートマップの拠点・指標・動きの対象、`hm_view=days|day&hm_date=YYYY-MM-DD`は表示
    (30日の推移/その日を拠点で並べる)と並べる日(不正な値は既定)。"""
    cards, _ = home_status_service.collect_status_cards()
    return HTMLResponse(
        dashboard_page_service.render_life_page(
            cards, dashboard_path=f"{_BASE_PATH}/",
            climate_html=_climate_heatmap_html(hm_loc, hm_metric, hm_src, hm_view, hm_date, hm_dev),
            car_usage=home_status_service.get_car_usage_trends(),
            lab_question=_lab_question_text(),
        )
    )


def _lab_question_text() -> str | None:
    """くらしの研究所の入口に添える今週の問い。読めなくても、くらしページは出す。"""
    try:
        question = lab_service.current_question()
    except Exception as exc:  # noqa: BLE001 — 入口の一文のために、くらしページ全体を落とさない
        logger.warning("🔬 研究所の問いを読めませんでした: %s", exc)
        return None
    return question["question"] if question else None


def _sys_materials():
    """システムページ(一覧・詳細画面)が共通で使う材料: (材料, 現在時刻, カード, 最終更新の行, 定期チェック, リンクの稼働)。"""
    materials = home_status_service.get_cached_materials()
    now = home_status_service.get_now_jst()
    cards, _ = home_status_service.collect_status_cards(now)
    rows = dashboard_page_service.build_freshness_rows(
        materials.df_sensor, materials.nas_data, materials.memory, now, car=home_status_service.get_car_summary()
    )
    health = home_status_service.read_health_result(now)
    link_health = home_status_service.collect_link_health(config.ASA_NOTE_URL, config.YORU_NOTE_URL)
    sys_cards = dashboard_page_service.build_sys_cards(cards, rows, health=health, link_health=link_health)
    return materials, now, sys_cards, rows, health, link_health


@router.get(f"{_BASE_PATH}/sys", include_in_schema=False)
def dashboard_sys(nas_days: str | None = None) -> Response:
    """システムページ(一覧)。カードをタップすると詳細画面(`/sys/<section>`)を開く。
    `?nas_days=` はNASの容量推移が一覧にあった頃のURL。NASの詳細画面へ同じ指定のまま送る。"""
    if nas_days is not None:
        return RedirectResponse(url=f"{_BASE_PATH}/sys/nas?{urlencode({'nas_days': nas_days})}", status_code=302)
    _, _, sys_cards, rows, health, _ = _sys_materials()
    return HTMLResponse(
        dashboard_page_service.render_sys_page(sys_cards, rows, dashboard_path=f"{_BASE_PATH}/", health=health)
    )


# --- エラーの案内画面(#1225) ---

# ログのダウンロード(`/sys/logs`)の入力エラーの文言。案内画面には `detail` をそのまま出すので日本語にする。
_LOGS_NOT_SELECTED = "ダウンロードするログを選んでください"
_LOGS_NOT_FOUND = "選んだログが見つかりませんでした。一覧が古くなっている可能性があります。画面を読み込み直してから選び直してください"
# ダッシュボードの中でも、画面ではなくデータを返すパス(案内画面にしない)。
_NON_PAGE_PREFIXES = (
    f"{_BASE_PATH}/static/", f"{_BASE_PATH}/snapshot/", f"{_BASE_PATH}/sw.js",
    f"{_BASE_PATH}/app.webmanifest", f"{_BASE_PATH}/icon-", _STATUS_PATH,
    f"{_BASE_PATH}/badge.png", f"{_BASE_PATH}/push/",
)


def wants_dashboard_page(path: str, accept: str | None) -> bool:
    """エラーを案内画面(HTML)で返すべき要求か: ダッシュボードの画面のパスで、ブラウザがHTMLを求めている。

    `fetch()`(自動更新・ボタンの操作)は既定で `Accept: */*` なので対象外のまま(従来どおりJSON)。
    `/api/` 配下はダッシュボードのパスではないので、常に従来どおり。
    """
    if not config.DASHBOARD_ENABLED:
        return False
    if not (path == _BASE_PATH or path.startswith(f"{_BASE_PATH}/")):
        return False
    if path.startswith(_NON_PAGE_PREFIXES):
        return False
    return "text/html" in (accept or "")


def render_error_response(path: str, status_code: int, detail: object = None) -> HTMLResponse:
    """ダッシュボードの画面で起きたエラーを、日本語の案内画面にして返す(`unified_server` の例外ハンドラーが呼ぶ)。

    ログのダウンロードの入力エラー(未選択・上限超過・見つからない)は理由をそのまま出し、管理者向けの
    画面のログの欄へ戻るリンクを付ける。それ以外は番号・英語を出さない決まった文言にする。
    """
    dashboard_path = f"{_BASE_PATH}/"
    if path == f"{_BASE_PATH}/sys/logs" and isinstance(detail, str) and status_code in (400, 404, 413):
        page = dashboard_page_service.render_error_page(
            dashboard_path=dashboard_path, heading="ログをダウンロードできませんでした", message=detail,
            back_href=f"{_BASE_PATH}/sys/admin#log-download", back_label="管理者向け",
        )
    elif status_code == 404:
        page = dashboard_page_service.render_error_page(
            dashboard_path=dashboard_path, heading="ページが見つかりませんでした",
            message="開こうとしたページはありません。ホームから開き直してください。",
        )
    else:
        page = dashboard_page_service.render_error_page(
            dashboard_path=dashboard_path, heading="表示できませんでした",
            message="少し待ってから、もう一度お試しください。続くときは、システムの「🛠️ 管理者向け」でログを確認してください。",
        )
    return HTMLResponse(page, status_code=status_code)


@router.get(f"{_BASE_PATH}/sys/logs", include_in_schema=False)
def dashboard_download_logs(group: list[str] = Query(default=[])) -> Response:
    """システムページで選んだログ(複数可)を、機密情報を伏せて1つのテキストにしてダウンロードさせる。

    `group` は一覧のチェックボックスの値(ローテーション分をまとめた名前)で、一覧との完全一致でしか
    解決しない(パス・`..` は一覧に無いので404)。未選択は400、合計サイズが上限を超える選択は413。
    """
    if not group:
        raise HTTPException(status_code=400, detail=_LOGS_NOT_SELECTED)
    groups = log_download_service.resolve_log_groups(group)
    if groups is None:
        raise HTTPException(status_code=404, detail=_LOGS_NOT_FOUND)
    if log_download_service.estimated_download_bytes(groups) > log_download_service.max_total_bytes():
        raise HTTPException(
            status_code=413,
            detail=f"選択したログが大きすぎます(合計の上限 {config.LOG_DOWNLOAD_MAX_TOTAL_MB}MB)。選択を減らしてください",
        )
    try:
        text = log_download_service.read_groups_for_download(groups)
    except OSError:
        # 一覧の取得後にlogrotate等でファイルが消えた場合
        raise HTTPException(status_code=404, detail=_LOGS_NOT_FOUND)
    filename = log_download_service.download_filename(groups, home_status_service.get_now_jst())
    return Response(
        content=text,
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"},
    )


@router.get(f"{_BASE_PATH}/sys/{{section}}", include_in_schema=False)
def dashboard_sys_detail(section: str, nas_days: str | None = None) -> Response:
    """システムの詳細画面(`section` は `dashboard_page_service.SYS_SECTIONS` のキー。知らない値は一覧へ)。
    `/sys/logs`(ログのダウンロード)は上で先に定義しているため、ここには来ない。
    NASの画面だけ `?nas_days=7|30|90` で容量グラフの表示期間を切り替える
    (それ以外の値・数値でない値は既定の30日。壊れたブックマークでも開けるようにする)。"""
    if section not in dashboard_page_service.SYS_SECTION_TITLES:
        return RedirectResponse(url=f"{_BASE_PATH}/sys", status_code=302)
    materials, now, sys_cards, rows, health, link_health = _sys_materials()
    kwargs: dict = {}
    if section == "nas":
        try:
            days = int(nas_days) if nas_days is not None else None
        except ValueError:
            days = None
        if days not in dashboard_page_service.NAS_HISTORY_DAYS_CHOICES:
            days = dashboard_page_service.NAS_HISTORY_DEFAULT_DAYS
        kwargs = {"nas_history": home_status_service.get_nas_history(days), "nas_days": days}
    elif section == "server":
        kwargs = {"boot_history": system_info_service.get_boot_history()}
    elif section == "admin":
        kwargs = {"log_groups": log_download_service.list_log_groups()}
    return HTMLResponse(
        dashboard_page_service.render_sys_detail_page(
            section,
            dashboard_path=f"{_BASE_PATH}/",
            sys_cards=sys_cards,
            rows=rows,
            memory=materials.memory,
            disk=materials.disk,
            health=health,
            link_health=link_health,
            quest_path=_QUEST_APP_PATH,
            asa_note_url=config.ASA_NOTE_URL,
            yoru_note_url=config.YORU_NOTE_URL,
            **kwargs,
        )
    )


@router.get(f"{_BASE_PATH}/power", include_in_schema=False)
def dashboard_power(days: str | None = None) -> HTMLResponse:
    """電気ページ(くらしの「今月の電気代」カードのタップ先)。今月のまとめ・月ごとの推移・日別の電気代・
    気温との関係・テレビの使い方を表示する。
    `?days=30|60|90`で日別・気温・テレビの対象期間を切り替える(それ以外の値・数値でない値は30日。
    壊れたブックマークでも開けるようにする)。分析は10分キャッシュされる。
    `async def`にしない(DB取得とpandasの計算が同期のため、イベントループを止めない)。"""
    try:
        selected = int(days) if days is not None else None
    except ValueError:
        selected = None
    selected = selected if selected in power_analysis_service.DAYS_CHOICES else power_analysis_service.DEFAULT_DAYS
    report = power_analysis_service.build_power_report(selected)
    materials = home_status_service.get_cached_materials()
    return HTMLResponse(power_page_service.render_power_page(
        report, dashboard_path=f"{_BASE_PATH}/",
        monthly_cost=materials.monthly_cost, last_month_cost=materials.last_month_cost,
        daily_cost_rows=home_status_service.get_daily_cost_rows(),
    ))


@router.get(f"{_BASE_PATH}/updates", include_in_schema=False)
def dashboard_updates(app: str | None = None) -> HTMLResponse:
    """アップデートページ。ダッシュボード・ファミクエ・あさノート・よるノートの更新履歴を
    新しい順にまとめて表示する。`?app=dashboard|quest|asa|yoru`で1アプリに絞る
    (未知の値は無視して全件)。あさノート・よるノートは外部から取得する(タイムアウト・
    キャッシュ付き。失敗しても残りのアプリは表示する)。
    `async def`にしない(外部取得が同期のため、イベントループを止めない)。"""
    history = release_history_service.get_release_history()
    return HTMLResponse(
        dashboard_page_service.render_updates_page(
            history["entries"], history["sources"], dashboard_path=f"{_BASE_PATH}/", selected_app=app,
        )
    )


@router.get(f"{_BASE_PATH}/help", include_in_schema=False)
def dashboard_help() -> HTMLResponse:
    """「📖 カードの色と見方」(#1230)。システム一覧の下のリンクから開く。基準は判定の定数から作る。"""
    return HTMLResponse(dashboard_page_service.render_help_page(dashboard_path=f"{_BASE_PATH}/"))


# --- アプリと通知 ---


class PushKeys(BaseModel):
    p256dh: str = Field(pattern=r"^[A-Za-z0-9_+/=-]{20,200}$")
    auth: str = Field(pattern=r"^[A-Za-z0-9_+/=-]{10,100}$")


class PushSubscription(BaseModel):
    endpoint: str = Field(max_length=1000)
    keys: PushKeys


class PushEndpoint(BaseModel):
    endpoint: str = Field(max_length=1000)


@router.get(f"{_BASE_PATH}/app", include_in_schema=False)
def dashboard_app_page() -> HTMLResponse:
    """「📲 アプリと通知」。ホーム画面への追加と、この端末の通知のオン/オフ。"""
    return HTMLResponse(dashboard_page_service.render_app_page(dashboard_path=f"{_BASE_PATH}/"))


@router.get(f"{_BASE_PATH}/push/key", include_in_schema=False)
def dashboard_push_key() -> dict:
    return {"key": web_push_service.public_key()}


@router.post(f"{_BASE_PATH}/push/subscribe", include_in_schema=False)
def dashboard_push_subscribe(body: PushSubscription) -> dict:
    if not web_push_service.is_allowed_endpoint(body.endpoint):
        raise HTTPException(status_code=400, detail="この端末の通知の送り先には対応していません")
    web_push_service.save_subscription(body.endpoint, body.keys.p256dh, body.keys.auth)
    return {"status": "ok"}


@router.post(f"{_BASE_PATH}/push/unsubscribe", include_in_schema=False)
def dashboard_push_unsubscribe(body: PushEndpoint) -> dict:
    web_push_service.delete_subscription(body.endpoint)
    return {"status": "ok"}


@router.post(f"{_BASE_PATH}/push/test", include_in_schema=False)
def dashboard_push_test(body: PushEndpoint) -> dict:
    sent = web_push_service.send_notification(
        "🏠 テスト通知", "通知は届いています。", f"{_BASE_PATH}/app", endpoint=body.endpoint
    )
    if not sent:
        raise HTTPException(status_code=502, detail="テスト通知を送れませんでした")
    return {"status": "ok"}


@router.get(f"{_BASE_PATH}/static/{{filename}}", include_in_schema=False)
def dashboard_static(filename: str) -> FileResponse:
    """ページ共通のCSS・JSを返す。URLの`?v=`(更新時刻)で版を切り替えるので、古い版を握らせないよう毎回再検証させる。"""
    asset = dashboard_page_service.resolve_static_asset(filename)
    if asset is None:
        raise HTTPException(status_code=404, detail="static asset not found")
    path, media_type = asset
    return FileResponse(path, media_type=media_type, headers={"Cache-Control": "no-cache"})


@router.get(f"{_BASE_PATH}/snapshot/{{filename}}", include_in_schema=False)
def dashboard_snapshot(filename: str) -> FileResponse:
    """見守りページのカメラスナップショット画像を1枚返す(パストラバーサル対策込み)。"""
    path = dashboard_page_service.resolve_snapshot_path(filename)
    if path is None:
        raise HTTPException(status_code=404, detail="snapshot not found")
    return FileResponse(path, media_type="image/jpeg")
