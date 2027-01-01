#!/usr/bin/env python3
"""カメラごとの ONVIF PullPoint 購読の上限・TerminationTime・Renew 対応を確かめる確認用CLI。

Issue #1174。玄関カメラ(NC-9820)で連続再起動後に購読が約10分失敗し続けた件(#1144)の
「購読がカメラ側に残っているのか」、VIGI の Renew 対応(#1157)などは、リポジトリやCIからは
確認できず実機でしか判断できない。本ツールはその実機確認を安全に行うためのもの。

    cd MY_HOME_SYSTEM
    # 1. 設定済みカメラの一覧(name / ip / port のみ。認証情報は出さない)
    .venv/bin/python tools/check_onvif_subscription.py
    # 2. 1台について購読を1つ作って TerminationTime を記録し、すぐ解除する
    .venv/bin/python tools/check_onvif_subscription.py --camera 玄関 --count 1 --yes
    # 3. 上限を探る(1つずつ増やし、失敗したところで止める。作った購読は必ず解除する)
    .venv/bin/python tools/check_onvif_subscription.py --camera 玄関 --count 4 --yes --verify-recreate
    # 4. Renew 対応も試す(引数なし Renew の成否と SOAP Fault の Subcode を記録する)
    .venv/bin/python tools/check_onvif_subscription.py --camera 庭 --count 1 --yes --try-renew

注意:
- 本番の camera_monitor が使っている購読枠と競合しうる。監視が止まっても困らない
  時間帯に、--count は小さい値から1つずつ増やすこと(上限 MAX_COUNT)。
- 作った購読は、途中で失敗しても finally で必ず Unsubscribe する。解除に失敗した
  購読は TerminationTime の経過で失効する。
- 認証情報(user/pass)は出力・JSONのどちらにも含めない。カメラ設定は変更しない。
- 結果は Issue #1174 に貼れるよう JSON でも出せる(--json)。
"""
import argparse
import json
import os
import sys
from dataclasses import dataclass
from typing import Any, Callable

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 本番の購読枠を圧迫しないための上限。これ以上は段階的に増やす運用で十分なはず。
MAX_COUNT = 8
OPERATION_TIMEOUT_SEC = 10
SUBSCRIPTION_MANAGER_BINDING = "{http://www.onvif.org/ver10/events/wsdl}SubscriptionManagerBinding"


@dataclass
class SubscriptionHandle:
    """作った購読1つ分。manager は Unsubscribe / Renew の送り先。"""

    manager: Any
    termination_time: str | None = None
    current_time: str | None = None


def describe_error(error: Exception) -> str:
    """例外を、SOAP Fault の Code/Subcodes を含めて1行で表す(認証情報は含めない)。"""
    parts = [f"{type(error).__name__}: {error}"]
    code = getattr(error, "code", None)
    if code:
        parts.append(f"Code: {code}")
    subcodes = getattr(error, "subcodes", None)
    if subcodes:
        parts.append("Subcodes: " + ", ".join(str(s) for s in subcodes))
    return " | ".join(parts)


def public_camera(cam: dict[str, Any]) -> dict[str, Any]:
    """出力してよいカメラ情報だけ(name / ip / port)。"""
    return {"name": cam.get("name"), "ip": cam.get("ip"), "port": cam.get("port", 80)}


def probe_camera(
    cam: dict[str, Any],
    count: int,
    create_subscription: Callable[[dict[str, Any]], SubscriptionHandle],
    *,
    verify_recreate: bool = False,
    try_renew: bool = False,
) -> dict[str, Any]:
    """購読を最大 count 個まで1つずつ作り、記録して、必ず全部解除する。

    作成に失敗したらそこで止める(それが上限の手がかりになる)。
    verify_recreate=True なら、全解除の後に1つ作り直せるかも確かめる
    (Unsubscribe が実際に効いているかの確認)。
    """
    if not 1 <= count <= MAX_COUNT:
        raise ValueError(f"--count は 1〜{MAX_COUNT} で指定してください: {count}")

    result: dict[str, Any] = {
        "camera": public_camera(cam),
        "requested": count,
        "created": [],
        "create_error": None,
        "renew": None,
        "unsubscribed": 0,
        "unsubscribe_errors": [],
        "recreate_after_unsubscribe": None,
    }
    handles: list[SubscriptionHandle] = []
    try:
        for _ in range(count):
            try:
                handle = create_subscription(cam)
            except Exception as e:  # noqa: BLE001 (上限・故障の記録が目的。止めて報告する)
                result["create_error"] = describe_error(e)
                break
            handles.append(handle)
            result["created"].append(
                {
                    "termination_time": handle.termination_time,
                    "current_time": handle.current_time,
                    "has_unsubscribe": hasattr(handle.manager, "Unsubscribe"),
                    "has_renew": hasattr(handle.manager, "Renew"),
                }
            )
        if try_renew and handles:
            try:
                handles[0].manager.Renew()
                result["renew"] = {"ok": True, "error": None}
            except Exception as e:  # noqa: BLE001 (非対応の記録が目的)
                result["renew"] = {"ok": False, "error": describe_error(e)}
    finally:
        for handle in reversed(handles):
            try:
                handle.manager.Unsubscribe()
                result["unsubscribed"] += 1
            except Exception as e:  # noqa: BLE001 (残りも解除を試みる)
                result["unsubscribe_errors"].append(describe_error(e))

    if verify_recreate and handles and not result["unsubscribe_errors"]:
        try:
            extra = create_subscription(cam)
        except Exception as e:  # noqa: BLE001
            result["recreate_after_unsubscribe"] = {"ok": False, "error": describe_error(e)}
        else:
            try:
                extra.manager.Unsubscribe()
                result["recreate_after_unsubscribe"] = {"ok": True, "error": None}
            except Exception as e:  # noqa: BLE001
                result["recreate_after_unsubscribe"] = {
                    "ok": True,
                    "error": f"作り直しはできたが解除に失敗: {describe_error(e)}",
                }
    return result


def _real_create_subscription(cam: dict[str, Any]) -> SubscriptionHandle:
    """実機カメラへ購読を1つ作る(monitors/camera_monitor.py と同じ手順)。"""
    from onvif import ONVIFCamera, ONVIFService
    from requests.auth import HTTPDigestAuth

    from core.onvif_utils import find_wsdl_path

    wsdl_path = find_wsdl_path()
    if not wsdl_path:
        raise FileNotFoundError("WSDL path could not be determined.")
    mycam = ONVIFCamera(
        cam["ip"], cam.get("port", 80), cam["user"], cam["pass"],
        wsdl_dir=wsdl_path, encrypt=True,
    )
    events = mycam.create_events_service()
    events.zeep_client.transport.session.auth = HTTPDigestAuth(cam["user"], cam["pass"])
    events.zeep_client.transport.operation_timeout = OPERATION_TIMEOUT_SEC
    raw = events.CreatePullPointSubscription()
    if raw is None:
        raise RuntimeError("カメラが購読の応答を返しませんでした")
    try:
        address = raw.SubscriptionReference.Address._value_1
    except AttributeError:
        address = raw.SubscriptionReference.Address
    manager = ONVIFService(
        xaddr=address,
        user=cam["user"],
        passwd=cam["pass"],
        url=os.path.join(wsdl_path, "events.wsdl"),
        encrypt=True,
        binding_name=SUBSCRIPTION_MANAGER_BINDING,
    )
    manager.zeep_client.transport.session.auth = HTTPDigestAuth(cam["user"], cam["pass"])
    manager.zeep_client.transport.operation_timeout = OPERATION_TIMEOUT_SEC
    return SubscriptionHandle(
        manager=manager,
        termination_time=str(getattr(raw, "TerminationTime", "") or "") or None,
        current_time=str(getattr(raw, "CurrentTime", "") or "") or None,
    )


def _load_cameras() -> list[dict[str, Any]]:
    import config

    return list(config.CAMERAS)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--camera", help="対象カメラ名(devices.json の name)。省略時は一覧だけ表示")
    parser.add_argument("--count", type=int, default=1, help=f"作る購読の数(1〜{MAX_COUNT}、既定1)")
    parser.add_argument("--yes", action="store_true", help="実際に購読を作る(無ければ一覧表示のみ)")
    parser.add_argument("--verify-recreate", action="store_true", help="全解除後に1つ作り直せるか確かめる")
    parser.add_argument("--try-renew", action="store_true", help="最初の購読に Renew を試す")
    parser.add_argument("--json", action="store_true", help="結果をJSONで出す(Issueへ貼る用)")
    args = parser.parse_args(argv)

    cameras = _load_cameras()
    if not cameras:
        print("config.CAMERAS が空です(devices.json を確認)。", file=sys.stderr)
        return 2
    if not args.camera or not args.yes:
        for cam in cameras:
            info = public_camera(cam)
            print(f"{info['name']}: {info['ip']}:{info['port']}")
        if args.camera and not args.yes:
            print("実際に購読を作るには --yes を付けてください。", file=sys.stderr)
        return 0

    cam = next((c for c in cameras if c.get("name") == args.camera), None)
    if cam is None:
        print(f"カメラが見つかりません: {args.camera}", file=sys.stderr)
        return 2
    try:
        result = probe_camera(
            cam,
            args.count,
            _real_create_subscription,
            verify_recreate=args.verify_recreate,
            try_renew=args.try_renew,
        )
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        info = result["camera"]
        print(f"{info['name']} ({info['ip']}:{info['port']})")
        print(f"  作成: {len(result['created'])}/{result['requested']}")
        for i, created in enumerate(result["created"], 1):
            print(
                f"    #{i} TerminationTime={created['termination_time']} "
                f"CurrentTime={created['current_time']} "
                f"Unsubscribe={'有' if created['has_unsubscribe'] else '無'} "
                f"Renew={'有' if created['has_renew'] else '無'}"
            )
        if result["create_error"]:
            print(f"  作成失敗: {result['create_error']}")
        if result["renew"] is not None:
            print(f"  Renew: {'成功' if result['renew']['ok'] else '失敗: ' + str(result['renew']['error'])}")
        print(f"  解除: {result['unsubscribed']}/{len(result['created'])}")
        for err in result["unsubscribe_errors"]:
            print(f"  解除失敗: {err}")
        recreate = result["recreate_after_unsubscribe"]
        if recreate is not None:
            print(f"  解除後の作り直し: {'成功' if recreate['ok'] else '失敗: ' + str(recreate['error'])}")
    return 0 if not result["unsubscribe_errors"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
