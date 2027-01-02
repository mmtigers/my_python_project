#!/usr/bin/env python3
# MY_HOME_SYSTEM/tools/backup_note_supabase.py
"""ノートシリーズ(Supabase)のDBと写真の控えを取る CLI (AsaNote#700)。

実体は `services/note_backup_service.py`。毎日 04:30 に cron から動く。
設定・戻し方は `docs/runbooks/note_backup.md`。

終了コード: 全部取れた、または `.env` が未設定なら 0。1つでも取れなければ 1
(`run_task.sh` が失敗を Discord に知らせる)。
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from services import note_backup_service as svc


def main() -> int:
    try:
        outcomes = svc.perform_backup()
    except svc.NoteBackupError as e:
        print(f"❌ {e}", file=sys.stderr)
        return 1
    if not outcomes:
        print("設定が無いため、何もしませんでした(docs/runbooks/note_backup.md)")
        return 0
    for o in outcomes:
        print(
            f"{'✅' if o.ok else '❌'} {o.project}: DB {'あり' if o.db_dir else 'なし'} / "
            f"写真 {o.photos_total}枚(追加 {o.photos_added}・失敗 {o.photos_failed}) / 古い控えの削除 {o.pruned}件"
            + (f" / {o.error}" if o.error else "")
        )
    return 0 if all(o.ok for o in outcomes) else 1


if __name__ == "__main__":
    sys.exit(main())
