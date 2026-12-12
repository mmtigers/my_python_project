"""tools/check_onvif_subscription.py のテスト(Issue #1174)。実カメラには接続しない。"""
import pytest

from tools import check_onvif_subscription as tool

CAM = {"name": "玄関", "ip": "192.168.1.10", "port": 80, "user": "admin", "pass": "secret"}


class FakeManager:
    def __init__(self, *, renew_error=None, unsubscribe_error=None):
        self.renew_error = renew_error
        self.unsubscribe_error = unsubscribe_error
        self.unsubscribed = 0
        self.renewed = 0

    def Renew(self):
        self.renewed += 1
        if self.renew_error:
            raise self.renew_error

    def Unsubscribe(self):
        self.unsubscribed += 1
        if self.unsubscribe_error:
            raise self.unsubscribe_error


def factory(managers, fail_at=None):
    calls = {"n": 0}

    def create(cam):
        calls["n"] += 1
        if fail_at is not None and calls["n"] == fail_at:
            err = RuntimeError("Action Failed")
            err.code = "ter:Action"
            err.subcodes = ["ter:MaxPullPoints"]
            raise err
        manager = managers[calls["n"] - 1]
        return tool.SubscriptionHandle(
            manager=manager,
            termination_time="2026-12-12T12:10:00Z",
            current_time="2026-12-12T12:00:00Z",
        )

    return create


def test_probe_creates_records_and_unsubscribes_all():
    managers = [FakeManager(), FakeManager()]
    result = tool.probe_camera(CAM, 2, factory(managers))
    assert len(result["created"]) == 2
    assert result["created"][0]["termination_time"] == "2026-12-12T12:10:00Z"
    assert result["created"][0]["has_renew"] is True
    assert result["unsubscribed"] == 2
    assert all(m.unsubscribed == 1 for m in managers)
    assert result["create_error"] is None
    # 認証情報は結果に含めない
    assert "secret" not in str(result)
    assert result["camera"] == {"name": "玄関", "ip": "192.168.1.10", "port": 80}


def test_probe_stops_at_limit_and_still_unsubscribes():
    managers = [FakeManager(), FakeManager()]
    result = tool.probe_camera(CAM, 4, factory(managers, fail_at=3))
    assert len(result["created"]) == 2
    assert "MaxPullPoints" in result["create_error"]
    assert result["unsubscribed"] == 2


def test_probe_unsubscribe_failure_is_recorded_and_others_still_tried():
    managers = [FakeManager(unsubscribe_error=RuntimeError("boom")), FakeManager()]
    result = tool.probe_camera(CAM, 2, factory(managers))
    assert result["unsubscribed"] == 1
    assert len(result["unsubscribe_errors"]) == 1
    assert managers[1].unsubscribed == 1


def test_probe_verify_recreate_after_unsubscribe():
    managers = [FakeManager(), FakeManager()]
    result = tool.probe_camera(CAM, 1, factory(managers), verify_recreate=True)
    assert result["recreate_after_unsubscribe"] == {"ok": True, "error": None}
    assert all(m.unsubscribed == 1 for m in managers)


def test_probe_try_renew_records_failure():
    managers = [FakeManager(renew_error=RuntimeError("not supported"))]
    result = tool.probe_camera(CAM, 1, factory(managers), try_renew=True)
    assert result["renew"]["ok"] is False
    assert "not supported" in result["renew"]["error"]
    assert result["unsubscribed"] == 1


@pytest.mark.parametrize("count", [0, tool.MAX_COUNT + 1])
def test_probe_rejects_out_of_range_count(count):
    with pytest.raises(ValueError):
        tool.probe_camera(CAM, count, factory([]))


def test_main_without_yes_only_lists(monkeypatch, capsys):
    monkeypatch.setattr(tool, "_load_cameras", lambda: [CAM])
    assert tool.main(["--camera", "玄関"]) == 0
    out = capsys.readouterr().out
    assert "玄関: 192.168.1.10:80" in out
    assert "secret" not in out
