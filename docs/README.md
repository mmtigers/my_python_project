# ドキュメントの入口

最終更新: 2027-01-02(対象ブランチ `master`)。文書を足す・移す・やめるときに、この表も直す。

## 久しぶりに触るときの順番

1. [全体設計書](specifications/全体設計書.md) — 3つのサブシステムと、データの流れ
2. [AGENTS.md](../AGENTS.md) — 必ず守ること(単一プロセス・認可の方針など)と、触るフォルダごとの指示書への案内
3. [保守チェックリスト](MAINTENANCE_CHECKLIST.md) — 変更の前後にすること
4. 触るファイルの仕様書([索引](specifications/README.md))と、そのテスト
5. 残っている課題を知りたいとき: [改善ロードマップ](IMPROVEMENT_ROADMAP.md) と GitHub の open Issue

## どれが正か

食い違いを見つけたら、左の「正」に合わせて右を直す。

| 知りたいこと | 正 | 説明・写し |
| --- | --- | --- |
| 実際の動き | ソースコードとテスト | [specifications/](specifications/README.md)(ソース1つに1つ) |
| DB の構造 | `MY_HOME_SYSTEM/migrations/*.sql` | `current_schema.sql`(自動生成)、[migrations/README](../MY_HOME_SYSTEM/migrations/README.md) |
| ファミクエ API の形 | `MY_HOME_SYSTEM/models/quest.py` と `family-quest/src/lib/gameDataSchema.ts` | `tests/test_quest_api_type_contract.py` が両者を照合する |
| ファミクエの画面のルール | [.claude/rules/family-quest-ui.md](../.claude/rules/family-quest-ui.md) | 写しを作らない |
| 設定値・環境変数 | `MY_HOME_SYSTEM/config.py` | `.env.example` |
| CI で落ちる条件 | `.github/workflows/test.yml` | [ci.md](ci.md) |
| 実機の cron・systemd・logrotate | `deploy/`・`MY_HOME_SYSTEM/deploy/` | [host_config_restore](runbooks/host_config_restore.md) |
| 使う人向けの説明 | [family_quest_guide](runbooks/family_quest_guide.md) | |
| コードレビューの観点 | [CODE_REVIEW.md](CODE_REVIEW.md) | 自動レビュー(`claude-review.yml`)もこれを読む |
| 設計の判断と理由 | 各フォルダの `AGENTS.md`([MY_HOME_SYSTEM](../MY_HOME_SYSTEM/AGENTS.md)・[family-quest](../family-quest/AGENTS.md)・[DDD](../DDD/AGENTS.md))、[dashboard.md](dashboard.md) と、各所に書いた Issue 番号 | |

## 困ったとき

| 状況 | 手順 |
| --- | --- |
| DB・設定ファイルを戻したい | [runbooks/db_restore.md](runbooks/db_restore.md) |
| ノートシリーズ(Supabase)の控えを設定する・戻す | [runbooks/note_backup.md](runbooks/note_backup.md) |
| 実機を作り直す(cron・systemd・NAS) | [runbooks/host_config_restore.md](runbooks/host_config_restore.md) |
| `.venv` を作り直す | [runbooks/venv_rebuild_python311.md](runbooks/venv_rebuild_python311.md) |
| 外から届かない・Webhook が来ない | [runbooks/cloudflare_access_connectivity_check.md](runbooks/cloudflare_access_connectivity_check.md) |
| 実機のログを調べる | [runbooks/raspi_claude_log_monitoring.md](runbooks/raspi_claude_log_monitoring.md) |
| 夜間の自動更新が失敗した・止めたい | [runbooks/nightly_update.md](runbooks/nightly_update.md) |
| 実機へ反映する前の確認 | [runbooks/ラズパイデプロイ前動作検証手順.md](runbooks/ラズパイデプロイ前動作検証手順.md) |
| `master` を守る設定・緊急時に一時的に外す | [runbooks/master_protection.md](runbooks/master_protection.md) |
| カバレッジで CI が落ちた | [runbooks/ci_coverage_ratchet.md](runbooks/ci_coverage_ratchet.md) |
| 自動化(Claude Code・Routine)を変える | [runbooks/claude_automation.md](runbooks/claude_automation.md)・[runbooks/claude_routines.md](runbooks/claude_routines.md) |

## 監査・レビューの記録

[AUDIT_REPORT.md](AUDIT_REPORT.md) が最新。`reports/` は、その日付の時点の記録で、今の状態を表すとは限らない。
