# MY_HOME_SYSTEM/tests/test_unified_server_spa.py
"""
unified_server.py の SPA配信ルート (/quest/*, /camera/*) のテスト。

これらのルートは unified_server.py のモジュールロード時に
`config.QUEST_DIST_DIR` が実在する場合のみ登録される(モジュールレベルのif分岐)。
通常のテスト環境ではこのディレクトリが存在しないため、他のテストが使う
`unified_server.app` にはこれらのルートが一切登録されていない。
そのため、一時ディレクトリを用意した上で config.QUEST_DIST_DIR を差し替え、
unified_server モジュール自体を再読み込みしてルート登録を発生させる。
テスト終了後は必ず元の状態に戻し、他のテストファイルへ影響しないようにする。
"""
import importlib
import os
import sys

import pytest
from starlette.testclient import TestClient

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import config
import unified_server


@pytest.fixture
def spa_client(tmp_path, monkeypatch):
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    (dist_dir / "index.html").write_text("<html><body>Quest App</body></html>")
    (dist_dir / "app.js").write_text("console.log('app');")
    (dist_dir / "sw.js").write_text("// sw")
    (dist_dir / "omiyage").mkdir()
    (dist_dir / "omiyage" / "index.html").write_text("<html><body>Souvenir</body></html>")

    monkeypatch.setenv("QUEST_DIST_DIR", str(dist_dir))
    importlib.reload(config)
    importlib.reload(unified_server)

    client = TestClient(unified_server.app)
    try:
        yield client
    finally:
        # 元の状態に戻し、他のテストファイルの unified_server.app に影響しないようにする
        monkeypatch.undo()
        importlib.reload(config)
        importlib.reload(unified_server)


def test_quest_without_trailing_slash_redirects_into_service_worker_scope(spa_client):
    """/quest のままだと、中で開くガチャの iframe に更新前のキャッシュが返ることがあるため。"""
    res = spa_client.get("/quest?a=1", follow_redirects=False)
    assert res.status_code == 307
    assert res.headers["location"] == "/quest/?a=1"
    assert "Quest App" in spa_client.get("/quest").text


def test_quest_trailing_slash_serves_index_html(spa_client):
    res = spa_client.get("/quest/")
    assert res.status_code == 200
    assert "Quest App" in res.text


def test_camera_root_serves_index_html(spa_client):
    res = spa_client.get("/camera")
    assert res.status_code == 200
    assert "Quest App" in res.text


def test_existing_static_asset_is_served_directly(spa_client):
    res = spa_client.get("/quest/app.js")
    assert res.status_code == 200
    assert "console.log" in res.text


@pytest.mark.parametrize("path, expected", [
    ("/quest/", "no-cache"),
    ("/quest/some/route", "no-cache"),
    ("/quest/index.html", "no-cache"),
    ("/quest/sw.js", "no-cache"),
    ("/quest/app.js", None),
])
def test_html_and_service_worker_are_always_revalidated(spa_client, path, expected):
    """更新前の画面や Service Worker が、ブラウザや途中の経路に残らないこと。"""
    assert spa_client.get(path).headers.get("cache-control") == expected


def test_play_app_is_served_outside_service_worker_scope(spa_client):
    """GearOverlay.tsx が、更新前の Service Worker を避けて開き直すのに使うパス。"""
    res = spa_client.get("/quest_static/omiyage/index.html?t=1")
    assert res.status_code == 200
    assert "Souvenir" in res.text


def test_unknown_spa_route_falls_back_to_index_html(spa_client):
    """SPAのクライアントサイドルーティング(例: /quest/some/deep/route)はindex.htmlにフォールバックすること"""
    res = spa_client.get("/quest/some/deep/client-route")
    assert res.status_code == 200
    assert "Quest App" in res.text


@pytest.mark.parametrize("path", ["/quest/assets/index-old.js", "/quest/new-play/index.html", "/camera/assets/x.css"])
def test_missing_file_is_404_instead_of_index_html(spa_client, path):
    """本体のHTMLを200で返すと、Service Worker が壊れた控えを保存し、白い画面のまま直らなくなるため。"""
    res = spa_client.get(path)
    assert res.status_code == 404
    assert res.headers["cache-control"] == "no-store"


def test_routes_are_not_registered_when_quest_dist_dir_missing(tmp_path, monkeypatch):
    """QUEST_DIST_DIRが存在しない場合はSPAルート自体が登録されず404になること"""
    monkeypatch.setenv("QUEST_DIST_DIR", str(tmp_path / "does_not_exist"))
    importlib.reload(config)
    importlib.reload(unified_server)
    try:
        client = TestClient(unified_server.app)
        res = client.get("/quest")
        assert res.status_code == 404
    finally:
        monkeypatch.undo()
        importlib.reload(config)
        importlib.reload(unified_server)
