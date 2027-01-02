# MY_HOME_SYSTEM/core/config_validation.py
"""`.env` の書き間違い・足りない値を、起動時に1か所でまとめて見つける (Issue #1323)。

`config.py` は読めない値を既定値に置き換えて動き続けるため、書き間違いに気づくのは
その機能を使ったときになる。ここでは「書いてあるのに効いていない・危ない値」を列挙し、
`post_boot_health_check.py` が起動レポート(Discord)に載せる。起動は止めない。

`core/security_posture.py` との分担:

- あちら: **未設定のせいで保護が無効**になっている設定
- こちら: **書いてある値がおかしい**設定と、**組の片方だけ**が書かれた設定

どちらも書かれていない設定は「使っていない」とみなして報告しない(意図して使っていない
設定を毎回警告すると、読まれなくなるため)。
"""
from __future__ import annotations

import math
import os
from dataclasses import dataclass
from typing import Any, Mapping
from urllib.parse import urlsplit

import config as _default_config


@dataclass(frozen=True)
class ConfigFinding:
    """おかしな設定1件。`problem` に設定の値は入れない(通知に載るため)。"""

    key: str
    problem: str


# `config.py` が整数・実数として読む設定と、許す最小値。
# 保持日数の 0 以下は「全部消す」につながるので、1 を最小にする。
INT_MINIMUMS: dict[str, int] = {
    "RECORDING_RETENTION_DAYS": 1,
    "HLS_VOD_RETENTION_DAYS": 1,
    "DB_BACKUP_RETENTION_DAYS": 1,
    "HOST_CONFIG_BACKUP_RETENTION_DAYS": 1,
    "NOTE_BACKUP_RETENTION_DAYS": 0,
    "NOTE_BACKUP_KEEP_LATEST": 1,
    "DB_ROW_RETENTION_SENSOR_DAYS": 1,
    "DB_ROW_RETENTION_EVENT_DAYS": 1,
    "DB_ROW_RETENTION_MAX_ROWS_PER_RUN": 1,
    "DB_ROW_RETENTION_BATCH_SIZE": 1,
    "DB_ROW_RETENTION_REQUIRE_BACKUP_WITHIN_HOURS": 1,
    "DB_BACKUP_KEEP_LATEST": 0,
    "MOTION_COOLDOWN_SEC": 0,
    "ROUTINE_DEADLINE_API_TIMEOUT_SEC": 1,
    "UPLOAD_MAX_FILE_SIZE_MB": 1,
    "TV_GRACEFUL_OFF_WAIT_SECONDS": 0,
    "HEALTH_WATCH_PROBE_TIMEOUT_SEC": 1,
    "HEALTH_WATCH_PROBE_DB_TIMEOUT_SEC": 1,
    "HEALTH_WATCH_DEADMAN_PING_TIMEOUT_SEC": 1,
    "YOUTUBE_DAILY_LIMIT_MINUTES_WEEKDAY": 0,
    "YOUTUBE_DAILY_LIMIT_MINUTES_HOLIDAY": 0,
    "YOUTUBE_EXTENSION_MINUTES_PER_QUEST": 0,
    "YOUTUBE_EXTENSION_MAX_PER_DAY": 0,
    "ELEC_PRICE_PER_KWH": 0,
    "MFUJIN_BLOG_MIN_IMAGE_COUNT": 0,
    "MFUJIN_BLOG_REQUEST_TIMEOUT_SEC": 1,
    "MFUJIN_BLOG_IMAGE_MAX_SIZE_MB": 1,
    "MFUJIN_BLOG_MAX_SEND_ATTEMPTS": 1,
    "LOG_DOWNLOAD_MAX_MB": 1,
    "LOG_DOWNLOAD_MAX_TOTAL_MB": 1,
    "GITHUB_DISPATCH_TIMEOUT_SEC": 1,
}
FLOAT_RANGES: dict[str, tuple[float, float]] = {
    "TV_POWER_ON_THRESHOLD_WATTS": (0, math.inf),
    "ELECTRICITY_YEN_PER_KWH": (0, math.inf),
    "WEATHER_LATITUDE": (-90, 90),
    "WEATHER_LONGITUDE": (-180, 180),
}
# true / false で書く設定。`no` や `0` と書いても無視され、既定の側に倒れる。
BOOL_KEYS: tuple[str, ...] = (
    "SECURITY_HEADERS_ENABLED",
    "CROSS_SITE_GUARD_ENABLED",
    "ALLOW_UNAUTHENTICATED_SWITCHBOT_WEBHOOK",
    "ALLOW_ALL_ORIGINS",
    "DB_ROW_RETENTION_ENABLED",
    "UI_TAP_LOG_ENABLED",
    "ALEXA_ALLOW_ANY_SKILL",
    "DASHBOARD_ENABLED",
    "MFUJIN_BLOG_ENABLED",
    "ESCAPE_GAME_ENABLED",
)
URL_KEYS: tuple[str, ...] = (
    "WEBHOOK_BASE_URL",
    "DISCORD_WEBHOOK_ERROR",
    "DISCORD_WEBHOOK_REPORT",
    "DISCORD_WEBHOOK_NOTIFY",
    "DISCORD_WEBHOOK_URL",
    "DISCORD_WEBHOOK_DDD",
    "FRONTEND_URL",
    "RESET_GAME_API_BASE_URL",
    "ROUTINE_DEADLINE_API_BASE_URL",
    "HEALTH_WATCH_PROBE_BASE_URL",
    "HEALTH_WATCH_DEADMAN_PING_URL",
    "ASA_NOTE_URL",
    "YORU_NOTE_URL",
    "MFUJIN_BLOG_TOP_URL",
)
# どれかを書いたら全部要る設定の組。
REQUIRED_TOGETHER: tuple[tuple[str, ...], ...] = (
    ("SWITCHBOT_API_TOKEN", "SWITCHBOT_API_SECRET"),
    ("LINE_CHANNEL_ACCESS_TOKEN", "LINE_CHANNEL_SECRET"),
    ("GITHUB_DISPATCH_TOKEN", "GITHUB_DISPATCH_REPO", "GITHUB_DISPATCH_WORKFLOW"),
)


def _is_http_url(value: str) -> bool:
    try:
        parts = urlsplit(value)
        return parts.scheme in ("http", "https") and bool(parts.hostname)
    except ValueError:
        return False


def check_config(env: Mapping[str, str] | None = None, cfg: Any = None) -> list[ConfigFinding]:
    """おかしな設定を列挙する。副作用は無く、ログも通知も出さない。

    Args:
        env: 検査する環境変数。既定は `os.environ`(`config` が `.env` を読み込んだ後のもの)。
        cfg: パスの既定値を見るための設定モジュール。既定は `config`。
    """
    if env is None:
        env = os.environ
    if cfg is None:
        cfg = _default_config

    def raw(key: str) -> str:
        return (env.get(key) or "").strip()

    findings: list[ConfigFinding] = []

    for key, minimum in INT_MINIMUMS.items():
        if not raw(key):
            continue
        try:
            number = int(raw(key))
        except ValueError:
            findings.append(ConfigFinding(key, "整数として読めないため、既定値で動いています"))
            continue
        if number < minimum:
            findings.append(ConfigFinding(key, f"{minimum} 以上にしてください"))

    for key, (low, high) in FLOAT_RANGES.items():
        if not raw(key):
            continue
        try:
            value = float(raw(key))
        except ValueError:
            value = math.nan
        if not math.isfinite(value):
            findings.append(ConfigFinding(key, "数値として読めません"))
        elif not low <= value <= high:
            limit = f"{low:g} 以上" if high == math.inf else f"{low:g}〜{high:g}"
            findings.append(ConfigFinding(key, f"{limit}にしてください"))

    for key in BOOL_KEYS:
        if raw(key) and raw(key).lower() not in ("true", "false"):
            findings.append(ConfigFinding(key, "true か false で書いてください(今の書き方は無視されています)"))

    for key in URL_KEYS:
        if raw(key) and not _is_http_url(raw(key)):
            findings.append(ConfigFinding(key, "http:// か https:// で始まるURLになっていません"))

    for keys in REQUIRED_TOGETHER:
        missing = [k for k in keys if not raw(k)]
        if missing and len(missing) < len(keys):
            written = "・".join(k for k in keys if k not in missing)
            findings.extend(ConfigFinding(k, f"未設定です({written} と組で要ります)") for k in missing)

    hook = raw("HEALTH_WATCH_INVESTIGATE_HOOK")
    if hook and not (os.path.isfile(hook) and os.access(hook, os.X_OK)):
        findings.append(ConfigFinding("HEALTH_WATCH_INVESTIGATE_HOOK", "ファイルが無いか、実行できません"))

    dist_dir = getattr(cfg, "QUEST_DIST_DIR", None)
    if dist_dir and not os.path.isfile(os.path.join(dist_dir, "index.html")):
        findings.append(ConfigFinding("QUEST_DIST_DIR", "画面のビルド(index.html)が見つかりません"))

    return findings
