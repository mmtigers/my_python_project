# DDD/test_batch_download_run_flow.py
"""
batch_download_discord.py の「実行全体の流れ」のテスト。

前提チェック(クールダウン・時間帯・NASマウント) → タスクの絞り込み → 順次実行の
各分岐が対象。ネットワーク・Discord・実ファイル(リポジトリ内の list/ や history.txt)には
触れないよう、設定は tmp_path に差し替え、通知は記録するだけにする。
"""
import dataclasses
import errno
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

DDD_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(DDD_DIR))

import batch_download_discord as module  # noqa: E402


@pytest.fixture
def sent(monkeypatch):
    messages = []
    monkeypatch.setattr(module.DiscordNotifier, "send", lambda text, **kwargs: messages.append(text))
    return messages


@pytest.fixture
def configure(monkeypatch, tmp_path):
    """CONFIG(frozen dataclass)を、tmp_path を向いた値に差し替える。"""
    def _configure(**overrides):
        values = dict(
            RESTRICT_TIME=False,
            REQUIRE_NAS_MOUNT=False,
            NAS_MOUNT_POINT=tmp_path / "nas",
            BOT_DETECTION_COOLDOWN_FILE=tmp_path / ".cooldown",
            HISTORY_FILE_PATH=tmp_path / "history.txt",
        )
        values.update(overrides)
        config = dataclasses.replace(module.CONFIG, **values)
        monkeypatch.setattr(module, "CONFIG", config)
        return config

    monkeypatch.setattr(module, "FORCE_MODE", False)
    return _configure


@pytest.fixture
def downloader(monkeypatch):
    """シグナルハンドラやセッションを作らない BatchDownloader。"""
    instance = module.BatchDownloader.__new__(module.BatchDownloader)
    instance._shutdown_requested = False
    instance._interrupt_count = 0
    monkeypatch.setattr(instance, "_sleep_between_tasks", lambda url: None)
    monkeypatch.setattr(module.FileSystemManager, "sweep_stale_fragment_dirs", lambda: None)
    monkeypatch.setattr(module.SystemHealthChecker, "check_dependencies", lambda: None)
    return instance


def _tasks(*urls):
    return [module.DownloadTask(url, "list.txt") for url in urls]


class TestNasMountCheck:
    def test_skipped_when_not_required(self, configure, sent):
        configure(REQUIRE_NAS_MOUNT=False)

        assert module.SystemHealthChecker.verify_nas_mount() is True
        assert sent == []

    def test_requires_the_marker_file(self, configure, sent, tmp_path):
        config = configure(REQUIRE_NAS_MOUNT=True)
        config.NAS_MOUNT_POINT.mkdir()

        assert module.SystemHealthChecker.verify_nas_mount() is False
        assert len(sent) == 1

        config.nas_marker_path.write_text("", encoding="utf-8")
        assert module.SystemHealthChecker.verify_nas_mount() is True

    @pytest.mark.parametrize("code", [errno.EBUSY, errno.EHOSTDOWN, errno.EAGAIN])
    def test_unresponsive_nas_is_skipped_instead_of_crashing(self, configure, sent, monkeypatch, code):
        """2026-12-01 の NAS 障害: stat が OSError を送出しても、通知して見送る。"""
        config = configure(REQUIRE_NAS_MOUNT=True)

        def _raise(self, *args, **kwargs):
            raise OSError(code, os.strerror(code), str(self))

        monkeypatch.setattr(type(config.NAS_MOUNT_POINT), "exists", _raise)

        assert module.SystemHealthChecker.verify_nas_mount() is False
        assert len(sent) == 1 and os.strerror(code) in sent[0]


class TestCooldown:
    def test_trigger_then_clear(self, configure):
        configure()
        assert module.CooldownManager.is_in_cooldown() is None

        module.CooldownManager.trigger_cooldown()
        assert module.CooldownManager.is_in_cooldown() is not None

        module.CooldownManager.clear()
        assert module.CooldownManager.is_in_cooldown() is None

    def test_broken_file_does_not_block(self, configure):
        config = configure()
        config.BOT_DETECTION_COOLDOWN_FILE.write_text("not-a-date", encoding="utf-8")

        assert module.CooldownManager.is_in_cooldown() is None


class TestPreflight:
    def test_passes_when_nothing_blocks(self, configure, downloader):
        configure()

        assert downloader._preflight_checks() is True

    def test_stops_during_cooldown(self, configure, downloader):
        configure()
        module.CooldownManager.trigger_cooldown()

        assert downloader._preflight_checks() is False

    def test_stops_outside_time_window(self, configure, downloader):
        configure(RESTRICT_TIME=True, START_HOUR=0, END_HOUR=0)

        assert downloader._preflight_checks() is False

    def test_stops_when_nas_is_missing(self, configure, downloader, sent):
        configure(REQUIRE_NAS_MOUNT=True)

        assert downloader._preflight_checks() is False


class TestPrepareTasks:
    def test_no_tasks(self, configure, downloader, monkeypatch):
        configure()
        monkeypatch.setattr(downloader, "_collect_tasks", lambda: [])

        assert downloader._prepare_tasks() == []

    def test_youtube_is_purged_when_disabled_and_rest_is_capped(self, configure, downloader, monkeypatch):
        configure(ENABLE_YOUTUBE_DL=False, MAX_TASKS_PER_RUN=1)
        tasks = _tasks("https://youtu.be/a", "https://example.com/1", "https://example.com/2")
        purged = []
        monkeypatch.setattr(downloader, "_collect_tasks", lambda: tasks)
        monkeypatch.setattr(downloader, "_purge_skipped_tasks", purged.extend)

        assert downloader._prepare_tasks() == [tasks[1]]
        assert purged == [tasks[0]]

    def test_nothing_left_after_purge(self, configure, downloader, monkeypatch):
        configure(ENABLE_YOUTUBE_DL=False)
        monkeypatch.setattr(downloader, "_collect_tasks", lambda: _tasks("https://www.youtube.com/watch?v=a"))
        monkeypatch.setattr(downloader, "_purge_skipped_tasks", lambda tasks: None)

        assert downloader._prepare_tasks() == []


class TestProcessTasks:
    def _strategy(self, monkeypatch, downloader, side_effect):
        strategy = MagicMock()
        strategy.download.side_effect = side_effect
        monkeypatch.setattr(downloader, "_get_strategy", lambda url: strategy)
        history = []
        monkeypatch.setattr(module.HistoryManager, "add_history", history.append)
        return strategy, history

    def test_only_successful_urls_go_to_history(self, configure, downloader, monkeypatch, sent):
        configure()
        _, history = self._strategy(monkeypatch, downloader, [True, False, True])

        downloader._process_tasks(_tasks("u1", "u2", "u3"))

        assert history == ["u1", "u3"]
        assert sent == []

    def test_stops_after_consecutive_failures(self, configure, downloader, monkeypatch, sent):
        configure(CONSECUTIVE_FAILURE_THRESHOLD=2)
        strategy, history = self._strategy(monkeypatch, downloader, [False, RuntimeError("boom"), True])

        downloader._process_tasks(_tasks("u1", "u2", "u3"))

        assert strategy.download.call_count == 2
        assert history == []
        assert len(sent) == 1

    def test_bot_detection_aborts_and_starts_cooldown(self, configure, downloader, monkeypatch, sent):
        configure()
        strategy, _ = self._strategy(monkeypatch, downloader, module.BotDetectionError("429"))

        downloader._process_tasks(_tasks("u1", "u2"))

        assert strategy.download.call_count == 1
        assert module.CooldownManager.is_in_cooldown() is not None
        assert len(sent) == 1

    def test_shutdown_request_stops_before_the_next_task(self, configure, downloader, monkeypatch):
        configure()
        strategy, _ = self._strategy(monkeypatch, downloader, [True])
        downloader._shutdown_requested = True

        downloader._process_tasks(_tasks("u1"))

        strategy.download.assert_not_called()


class TestRunLocked:
    def test_processes_prepared_tasks(self, configure, downloader, monkeypatch):
        configure()
        tasks = _tasks("u1")
        processed = []
        monkeypatch.setattr(downloader, "_prepare_tasks", lambda: tasks)
        monkeypatch.setattr(downloader, "_process_tasks", processed.extend)

        downloader._run_locked()

        assert processed == tasks

    def test_does_nothing_without_tasks(self, configure, downloader, monkeypatch):
        configure()
        process = MagicMock()
        monkeypatch.setattr(downloader, "_prepare_tasks", lambda: [])
        monkeypatch.setattr(downloader, "_process_tasks", process)

        downloader._run_locked()

        process.assert_not_called()
