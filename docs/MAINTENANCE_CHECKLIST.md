# 保守チェックリスト

最終更新: 2027-01-02(対象ブランチ `master`)。手順や CI を変えたら、同じ PR でここも直す。
自動で確かめているものは書かない。書いてあるのは、人(または AI)が見ないと漏れるものだけ。

## 開発を始めるとき

- [ ] [docs/README.md](README.md) の順に読む。触るファイルの仕様書とテストも読む
- [ ] `git status` が空か見る。知らない変更があれば、消さずに持ち主へ確認する
- [ ] 同じ話の open Issue がないか見る
- [ ] テストの環境変数(`SQLITE_DB_PATH=":memory:"`・`NAS_MOUNT_POINT="./tmp_nas"`・`NOTIFICATION_TARGET="none"`)を入れる

## コードを変えるとき

- [ ] 使っている側を検索する。`core/` を変えたら DDD のテストも、`models/quest.py` を変えたら `gameDataSchema.ts` も見る
- [ ] 不具合は、先に失敗するテストを書く
- [ ] 残高(`gold`・`exp`・`medal_count`)を触るなら、`MY_HOME_SYSTEM/AGENTS.md` の「並行制御は単一プロセス前提」を読む
- [ ] 対応する仕様書を直し、`python3 .github/scripts/check_spec_line_refs.py --fix` で行番号を合わせる
- [ ] ファミクエの画面は、先に [UI ルール](../.claude/rules/family-quest-ui.md)を読む

## 機能を足すとき

- [ ] `routers/`(受け取り)→ `services/`(処理)→ `core/database.py`(保存)の順に分ける
- [ ] 外部連携は `config.py` と `.env.example` の両方に足す。外からの Webhook は `allowed_webhook_paths` と Cloudflare Access の両方
- [ ] 消えたら困るファイルを増やしたら、`config.py` の `BACKUP_FILES` と [db_restore](runbooks/db_restore.md) の表に足す
- [ ] 定期実行を足したら、止まったときに気づけるか(`health_watch.py`)を考える
- [ ] ファミクエで見える変更は `changelog.json` に足す

## DB を変えるとき

- [ ] 新しい `migrations/NNNN_*.sql` を足す(適用済みのファイルは書き換えない)
- [ ] `python init_unified_db.py --dump-schema` で `current_schema.sql` を作り直す
- [ ] **列・行を消す/書き換える変更は、実機へ反映する直前に手でバックアップを取る。**
      起動時の適用の前に自動では取られず、直前のものは最大24時間前(毎日 04:00)になる

  ```bash
  cd /home/masahiro/develop/MY_HOME_SYSTEM && ./run_task.sh services/backup_service.py
  ls -lt /mnt/nas/home_system/db_backups/ | head -3    # いまの時刻のファイルがあること
  ```

## PR を出すとき

- [ ] 検証: `test.yml` のブロッキング項目と同じものを流す(一覧は [.claude/verify.json](../.claude/verify.json))。
      依存を入れた手元では、pyright が `camera_service.py`・`check_onvif_subscription.py` の4件で失敗する(2026-12-31 時点。CI は依存を入れずに動くので通る)
- [ ] [PR のひな形](../.github/PULL_REQUEST_TEMPLATE.md)を埋め、次も書く: 何を・なぜ/影響する範囲/流したテストと結果/**確かめていないこと**/実機で要る手作業
- [ ] revert したら、閉じた Issue とレポートの「対応済み」を戻す

## 実機へ反映するとき

- [ ] `master` へマージしたものは、毎晩0時に自動で実機へ入る([nightly_update](runbooks/nightly_update.md))。
      夜に入ると困る変更は、0時より前に自分で反映して確かめるか、マージを待つ
- [ ] crontab・systemd・logrotate を変えたら、実機へ手で入れる(自動更新では反映されない)
- [ ] [デプロイ前の動作検証手順](runbooks/ラズパイデプロイ前動作検証手順.md)
- [ ] 反映のあと、ダッシュボードの「システム」に赤が無いか見る

## 毎月

- [ ] ダッシュボードの「システム」→ バックアップの日付と、NAS の空き
- [ ] ノートシリーズの控えが動いているか(`logs/backup_note_supabase.log` の最後が ✅。[note_backup](runbooks/note_backup.md))
- [ ] オフサイトの控えが動いているか(`rclone lsl` で、`home_system_latest.db` の日付と週次の世代を見る)
- [ ] pip-audit の Issue、Dependabot の PR(メジャー更新は自動で入らない)
- [ ] 「実機確認待ち」の Issue が溜まっていないか

## 3か月ごと

- [ ] **復元の練習**: 最新のバックアップを別の場所へコピーし、`PRAGMA integrity_check` と主な表の件数を見る([db_restore](runbooks/db_restore.md) の1まで。実機のファイルは替えない)
- [ ] ノートシリーズの控えを1つ復号し、手元の DB に読み込む([note_backup](runbooks/note_backup.md))
- [ ] `.env` とカメラのパスワードの控えが、パスワードマネージャにあるか(バックアップには入っていない)
- [ ] [改善ロードマップ](IMPROVEMENT_ROADMAP.md)の見直し

## 半年ごと

- [ ] Python・Node・Raspberry Pi OS のサポート期限
- [ ] [AUDIT_REPORT.md](AUDIT_REPORT.md) の点数と未対応を見直す
- [ ] 前回の通しの復元演習から1年たっていたら、[db_restore の「6. 復元演習」](runbooks/db_restore.md)を行い、実施記録に足す
- [ ] 予備の SD カードか別の機器で [host_config_restore](runbooks/host_config_restore.md) を試すと、機器の故障への備えになる(2026-12-31 時点で、実施の記録は見つからない)
