# MY_HOME_SYSTEM/monitors/lab_weekly_report_job.py
"""わが家の研究所: 先週の研究速報の下書きを作る(`scheduler_boot.py` から1時間ごと)。

先週の速報(`source='auto'`)がまだ無いときだけ作る。月曜0時を過ぎた最初の実行で先週の分が
でき、その週の残りは何もしない。研究所の表(`lab_reports`)にだけ書き、家の既存の記録は読むだけ。
ダッシュボードの `quest_users` には触れない(単一プロセス前提の対象外)。

作れなくても終了コードは 0(スケジューラのエラー通知を起こさない。失敗は警告ログに残り、
次の実行で作り直す)。
"""
import os
import sys

# プロジェクトルートへのパス解決
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.logger import setup_logging
from services import lab_service

logger = setup_logging("lab_weekly_report")


def main() -> int:
    week = lab_service.last_completed_week_start()
    try:
        if lab_service.get_report(week) is not None:
            logger.debug("🔬 先週の研究速報はもうあります: %s", week)
            return 0
        report = lab_service.generate_weekly_report(week)
        logger.info("🔬 先週の研究速報を作りました: %s", report["title"])
    except Exception as exc:  # noqa: BLE001 — 次の実行で作り直す
        logger.warning("🔬 先週の研究速報を作れませんでした(次の実行で再試行します): %s", exc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
