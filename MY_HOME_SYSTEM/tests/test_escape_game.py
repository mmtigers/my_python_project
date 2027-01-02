"""家族の脱出ゲーム(`services/escape_game_service.py`・`routers/escape_game_router.py`)のテスト。

ゲーム外(既定)では画面も答え合わせも404で、家族の記録(DB)に何も書かないことを固定する。
"""
import os

import pytest

import config
from routers import escape_game_router
from services import escape_game_service as svc


# --- service ---

@pytest.mark.parametrize(
    "raw,expected",
    [
        ("ひまわり", "ひまわり"),
        ("ヒマワリ", "ひまわり"),
        ("ﾋﾏﾜﾘ", "ひまわり"),
        (" ひ ま わ り ", "ひまわり"),
        ("まわれ、まわれ　ぎんの・はぐるま！", "まわれまわれぎんのはぐるま"),
        ("３８１５", "3815"),
        (None, ""),
    ],
)
def test_normalize_answer_absorbs_input_variations(raw, expected):
    assert svc.normalize_answer(raw) == expected


@pytest.mark.parametrize(
    "lock_id,answer,piece_no,piece",
    [
        ("color", "ピカピカ", 2, "まわれ"),
        ("cipher", "ひまわり", 1, "まわれ"),
        ("logic", "3815", 3, "ぎんの"),
        ("gear", "クルマ", 4, "はぐるま"),
    ],
)
def test_check_lock_returns_piece_on_correct_answer(lock_id, answer, piece_no, piece):
    result = svc.check_lock(lock_id, answer)
    assert result == svc.CheckResult(ok=True, piece_no=piece_no, piece=piece)


def test_check_lock_wrong_answer_reveals_nothing():
    assert svc.check_lock("logic", "1234") == svc.CheckResult(ok=False)
    assert svc.check_lock("logic", "3" * (svc.MAX_ANSWER_LEN + 1)) == svc.CheckResult(ok=False)
    assert svc.check_lock("logic", 3815) == svc.CheckResult(ok=False)


def test_check_lock_unknown_lock_is_none():
    assert svc.check_lock("nope", "x") is None


def test_final_answer_is_the_pieces_in_number_order():
    pieces = sorted((lock.piece_no, lock.piece) for lock in svc.LOCKS.values())
    assert [no for no, _ in pieces] == [1, 2, 3, 4]
    assert "".join(p for _, p in pieces) == svc.FINAL_ANSWER
    assert svc.check_final("まわれ まわれ ぎんの はぐるま")
    assert not svc.check_final("まわれ ぎんの はぐるま")
    assert not svc.check_final("ま" * (svc.MAX_ANSWER_LEN + 1))
    assert not svc.check_final(None)


def test_lock_ids_are_in_play_order():
    assert svc.lock_ids() == ["color", "cipher", "logic", "gear"]


# --- router ---

@pytest.fixture
def game_on(monkeypatch):
    monkeypatch.setattr(config, "ESCAPE_GAME_ENABLED", True)


@pytest.fixture
def game_off(monkeypatch):
    monkeypatch.setattr(config, "ESCAPE_GAME_ENABLED", False)


def test_default_is_off():
    """環境変数を入れない限り、ゲームは開かない(普段の使い方に出てこない)。"""
    if os.getenv("ESCAPE_GAME_ENABLED") is None:
        assert config.ESCAPE_GAME_ENABLED is False


def test_status_reports_off_without_404(api_client, game_off):
    res = api_client.get("/api/escape/status")
    assert res.status_code == 200
    assert res.json() == {"enabled": False, "locks": ["color", "cipher", "logic", "gear"]}


def test_status_reports_on(api_client, game_on):
    assert api_client.get("/api/escape/status").json()["enabled"] is True


def test_page_and_check_are_404_when_off(api_client, game_off):
    assert api_client.get(f"{config.DASHBOARD_BASE_PATH}/escape").status_code == 404
    res = api_client.post("/api/escape/check", json={"lock": "logic", "answer": "3815"})
    assert res.status_code == 404


def test_page_is_served_when_on(api_client, game_on):
    res = api_client.get(f"{config.DASHBOARD_BASE_PATH}/escape")
    assert res.status_code == 200
    assert "text/html" in res.headers["content-type"]
    assert res.headers["cache-control"] == "no-cache"
    assert "ギアロボ" in res.text


def test_page_file_exists():
    assert os.path.isfile(escape_game_router._PAGE_PATH)


def test_check_correct_and_wrong(api_client, game_on):
    ok = api_client.post("/api/escape/check", json={"lock": "cipher", "answer": "ヒマワリ"})
    assert ok.status_code == 200
    assert ok.json() == {"ok": True, "piece_no": 1, "piece": "まわれ"}
    ng = api_client.post("/api/escape/check", json={"lock": "cipher", "answer": "ほめあろ"})
    assert ng.json() == {"ok": False}


def test_check_final(api_client, game_on):
    res = api_client.post("/api/escape/check", json={"lock": "final", "answer": "まわれまわれ ぎんのはぐるま"})
    assert res.json() == {"ok": True}
    res = api_client.post("/api/escape/check", json={"lock": "final", "answer": "ぎんのはぐるま"})
    assert res.json() == {"ok": False}


def test_check_unknown_lock_is_404(api_client, game_on):
    assert api_client.post("/api/escape/check", json={"lock": "door", "answer": "x"}).status_code == 404


def test_check_rejects_oversized_body(api_client, game_on):
    res = api_client.post("/api/escape/check", json={"lock": "logic", "answer": "9" * 201})
    assert res.status_code == 422


def test_check_writes_nothing_to_db(api_client, game_on, isolated_db):
    """答え合わせは家族の記録に触れない(DBのどのテーブルの行数も変わらない)。"""
    import sqlite3

    def counts():
        with sqlite3.connect(config.SQLITE_DB_PATH) as conn:
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
            return {t: conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tables}  # nosec B608

    before = counts()
    for lock, answer in [("color", "ぴかぴか"), ("logic", "0000"), ("final", "まわれまわれぎんのはぐるま")]:
        api_client.post("/api/escape/check", json={"lock": lock, "answer": answer})
    assert counts() == before
