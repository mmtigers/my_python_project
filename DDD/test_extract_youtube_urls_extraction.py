# DDD/test_extract_youtube_urls_extraction.py
"""
extract_youtube_urls.py の抽出処理とコマンドライン実行のテスト。

yt-dlp は偽物に差し替えるため、ネットワークには接続しない。
"""
import sys
from pathlib import Path

import pytest

DDD_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(DDD_DIR))

import extract_youtube_urls as module  # noqa: E402


@pytest.fixture
def fake_ydl(monkeypatch):
    """extract_info が返す値(または送出する例外)を指定できる YoutubeDL の偽物。"""
    def _install(info):
        class _FakeYDL:
            def __init__(self, opts):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def extract_info(self, url, download=False):
                if isinstance(info, Exception):
                    raise info
                return info

        monkeypatch.setattr(module.yt_dlp, "YoutubeDL", _FakeYDL)

    return _install


def test_normalize_url_prefers_video_id():
    normalize = module.YouTubeExtractor._normalize_url

    assert normalize({"id": "abc"}) == "https://www.youtube.com/watch?v=abc"
    assert normalize({"url": "https://youtu.be/xyz"}) == "https://youtu.be/xyz"
    assert normalize({"url": "https://example.com/v"}) is None


@pytest.mark.parametrize("url,expected", [
    ("https://www.youtube.com/@someone", True),
    ("https://www.youtube.com/channel/UC123/?x=1", True),
    ("https://www.youtube.com/watch?v=abc", False),
])
def test_is_channel_url(url, expected):
    assert module.YouTubeExtractor()._is_channel_url(url) is expected


def test_list_is_deduplicated_and_sorted(fake_ydl):
    fake_ydl({"title": "list", "uploader": "ch", "entries": [{"id": "b"}, None, {"id": "a"}, {"id": "b"}]})

    result = module.YouTubeExtractor()._extract_single_list("https://www.youtube.com/playlist?list=1")

    assert result.title == "list"
    assert result.channel_name == "ch"
    assert result.urls == ["https://www.youtube.com/watch?v=a", "https://www.youtube.com/watch?v=b"]


def test_single_video_and_forced_title(fake_ydl):
    fake_ydl({"id": "a", "title": "ignored", "channel": "ch"})

    result = module.YouTubeExtractor()._extract_single_list("https://youtu.be/a", force_title="forced")

    assert result.title == "forced"
    assert result.urls == ["https://www.youtube.com/watch?v=a"]


@pytest.mark.parametrize("info", [None, {}, {"title": "empty", "entries": [{}]}, RuntimeError("boom")])
def test_returns_none_when_nothing_can_be_extracted(fake_ydl, info):
    fake_ydl(info)

    assert module.YouTubeExtractor()._extract_single_list("https://youtu.be/a") is None


class TestApp:
    def _app(self, monkeypatch, tmp_path, argv):
        app = module.UrlExtractorApp()
        saved = []
        monkeypatch.setattr(sys, "argv", ["extract_youtube_urls.py", *argv])
        monkeypatch.setattr(module.AppConfig, "get_output_base_dir", classmethod(lambda cls: tmp_path))
        monkeypatch.setattr(app.extractor, "extract_iter", lambda url: iter([url]))
        monkeypatch.setattr(app.file_manager, "save", lambda result, base_dir=None: saved.append(result) or True)
        return app, saved

    def test_url_argument_is_extracted_and_saved(self, monkeypatch, tmp_path):
        app, saved = self._app(monkeypatch, tmp_path, ["https://youtu.be/a"])

        app.run()

        assert saved == ["https://youtu.be/a"]

    def test_empty_interactive_input_does_nothing(self, monkeypatch, tmp_path):
        app, saved = self._app(monkeypatch, tmp_path, [])
        monkeypatch.setattr("builtins.input", lambda prompt="": "  ")

        app.run()

        assert saved == []

    def test_ctrl_c_at_prompt_exits_cleanly(self, monkeypatch, tmp_path):
        app, _ = self._app(monkeypatch, tmp_path, [])

        def _interrupt(prompt=""):
            raise KeyboardInterrupt

        monkeypatch.setattr("builtins.input", _interrupt)

        with pytest.raises(SystemExit) as excinfo:
            app.run()

        assert excinfo.value.code == 0
