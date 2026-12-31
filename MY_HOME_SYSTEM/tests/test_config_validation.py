# MY_HOME_SYSTEM/tests/test_config_validation.py
"""core/config_validation.py(設定値のまとめ検査)のテスト。Issue #1323。"""
import os
import re
from types import SimpleNamespace

import pytest

from core import config_validation as cv

CONFIG_PY = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config.py")


@pytest.fixture
def cfg(tmp_path):
    (tmp_path / "index.html").write_text("<html></html>", encoding="utf-8")
    return SimpleNamespace(QUEST_DIST_DIR=str(tmp_path))


def _keys(env, cfg):
    return [f.key for f in cv.check_config(env, cfg)]


def test_nothing_written_is_not_reported(cfg):
    assert cv.check_config({}, cfg) == []


def test_valid_values_are_not_reported(cfg):
    env = {
        "RECORDING_RETENTION_DAYS": "14", "WEATHER_LATITUDE": "34.7", "DASHBOARD_ENABLED": "False",
        "FRONTEND_URL": "http://127.0.0.1:8000/quest",
        "SWITCHBOT_API_TOKEN": "a", "SWITCHBOT_API_SECRET": "b",
    }
    assert cv.check_config(env, cfg) == []


@pytest.mark.parametrize("key,value", [
    ("RECORDING_RETENTION_DAYS", "30日"),
    ("RECORDING_RETENTION_DAYS", "0"),
    ("DB_BACKUP_RETENTION_DAYS", "-1"),
    ("WEATHER_LATITUDE", "134.7"),
    ("WEATHER_LATITUDE", "nan"),
    ("ELECTRICITY_YEN_PER_KWH", "31円"),
    ("SECURITY_HEADERS_ENABLED", "0"),
    ("FRONTEND_URL", "192.0.2.1:8000/quest"),
    ("DISCORD_WEBHOOK_ERROR", "https://"),
    ("HEALTH_WATCH_INVESTIGATE_HOOK", "/no/such/hook.sh"),
])
def test_bad_value_is_reported_without_the_value(cfg, key, value):
    findings = cv.check_config({key: value}, cfg)
    assert [f.key for f in findings] == [key]
    if value not in ("0", "-1", "https://"):
        assert value not in findings[0].problem


def test_half_written_group_reports_only_what_is_missing(cfg):
    assert _keys({"SWITCHBOT_API_TOKEN": "secret"}, cfg) == ["SWITCHBOT_API_SECRET"]
    assert _keys({"GITHUB_DISPATCH_REPO": "o/r"}, cfg) == ["GITHUB_DISPATCH_TOKEN", "GITHUB_DISPATCH_WORKFLOW"]


def test_missing_frontend_build_is_reported(tmp_path):
    assert _keys({}, SimpleNamespace(QUEST_DIST_DIR=str(tmp_path / "none"))) == ["QUEST_DIST_DIR"]


def test_every_number_and_bool_in_config_is_covered():
    """config.py に数値・真偽の設定を足したら、ここの検査にも足す。"""
    with open(CONFIG_PY, encoding="utf-8") as f:
        source = f.read()
    ints = set(re.findall(r'_get_int_env\(\s*"([A-Z_]+)"', source))
    floats = set(re.findall(r'(?:_get_float_env\(\s*|float\(os\.getenv\()"([A-Z_]+)"', source))
    bools = set(re.findall(r'getenv\("([A-Z_]+)", "[^"]*"\)(?:\.strip\(\))?\.lower\(\) [!=]= "(?:true|false)"', source))
    assert ints == set(cv.INT_MINIMUMS)
    assert floats == set(cv.FLOAT_RANGES)
    assert bools == set(cv.BOOL_KEYS)
