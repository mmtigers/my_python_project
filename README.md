# develop

家庭環境の自動化・ロギング、ゲーミフィケーションを通じたタスク管理、外部データの自動収集と
コンテンツ生成を統合管理する複合型プラットフォーム。Raspberry Pi上で常駐稼働する。
3つの独立したサブシステムで構成され、互いに連携しながら自律的・非同期に稼働している。
全体アーキテクチャは[docs/specifications/全体設計書.md](docs/specifications/全体設計書.md)を参照。

**はじめて触る人・久しぶりに触る人は[docs/README.md](docs/README.md)から読む**(読む順番、どの文書が正か、困ったときの手順)。

## 構成

| ディレクトリ | 役割 |
| --- | --- |
| [MY_HOME_SYSTEM/](./MY_HOME_SYSTEM/README.md) | IoT機器の制御、環境データの収集・分析、各種API・Webhookの統合ルーティングを担うFastAPIバックエンド。 |
| [family-quest/](./family-quest/README.md) | クエスト管理をRPG風UIで提供するReact/TypeScriptフロントエンド。`MY_HOME_SYSTEM`が`/quest/`で配信する。 |
| [DDD/](./DDD/README.md) | 動画・画像等のデータ自動収集バッチ処理群。 |
| [docs/specifications/](./docs/specifications/README.md) | 各ソースファイルをリバースエンジニアリング解析した仕様書群。 |
| [deploy/](./deploy) | 実機(Raspberry Pi)のcrontab・gitフック等、コード化されない構成のバージョン管理(systemdユニット・logrotate設定は`MY_HOME_SYSTEM/deploy/`)。実機との乖離は`monitors/health_watch.py`が毎時検知する。 |

## 実機構成の復元

実機の`crontab`・systemdユニット・logrotate設定・gitフックはこのリポジトリで管理している。復旧手順は
[deploy/cron/README.md](./deploy/cron/README.md)・
[MY_HOME_SYSTEM/deploy/systemd/README.md](./MY_HOME_SYSTEM/deploy/systemd/README.md)・
[MY_HOME_SYSTEM/deploy/logrotate/README.md](./MY_HOME_SYSTEM/deploy/logrotate/README.md)・
[deploy/git-hooks/README.md](./deploy/git-hooks/README.md)を参照。
実機側の`crontab`/systemd/logrotateがこれらのファイルと乖離すると、毎時cronの`monitors/health_watch.py`(`deploy_config`)がDiscordへ通知する。

## CI

`.github/workflows/`配下のワークフロー(詳細は[docs/ci.md](./docs/ci.md)を参照):

| ワークフロー | 契機 | 内容 |
| --- | --- | --- |
| `test.yml` | push / PR | lint(ruff+merge-base比の新規指摘ゲート、pyright、shellcheck、`.github/scripts/`のpytest)・テスト+カバレッジ(`MY_HOME_SYSTEM`、続けて`DDD`も常時実行。固定閾値に加えmaster比のカバレッジラチェット)・セキュリティスキャン(bandit、pip-audit。merge-base比の新規指摘ゲート)・フロントエンドビルド(`family-quest`のlint/build/vitest)。 |
| `claude-review.yml` | PR | Claude Code Actionによる自動コードレビュー(`docs/CODE_REVIEW.md`の観点と`AGENTS.md`の規約を踏まえた指摘をPRコメントとして投稿)。 |
| `spec-drift-pr-check.yml` | PR | ソースと`docs/specifications/`の対応関係チェック(PR差分)。非ブロッキングでPRコメントに結果を投稿。 |
| `spec-drift-weekly-audit.yml` | 週次 | 同チェックのリポジトリ全体監査。検知があればIssue(`spec-drift-audit`ラベル)を自動起票/更新。 |
| `changelog-pr-check.yml` | PR(`family-quest/src`) | ファミクエの変更に「アップデートのれきし」(`changelog.json`)の追記があるかを確認し、無ければPRコメントで知らせる。非ブロッキング。 |
| `dashboard-mobile-e2e.yml` | PR(ダッシュボード関連。draft では走らない) | ダッシュボードを起動し、スマホ幅のレイアウトをChromiumで検証する。非ブロッキング。 |
| `family-quest-viewport.yml` | PR(ファミクエの画面。draft では走らない) | 6つの画面サイズで横はみ出しとダイアログの崩れを確認する。非ブロッキング。 |
| `dependabot-auto-merge.yml` | PR(Dependabot) | minor/patch 更新PRの auto-merge を有効化(required checks 成功後にGitHubがマージ。メジャー更新は対象外)。 |
| `pip-audit-weekly-audit.yml` | 週次 | `MY_HOME_SYSTEM/requirements*.txt`(DDDの依存も含む)の既知CVE監査。検知があればIssue(`pip-audit-audit`ラベル)を自動起票/更新。 |

依存関係の更新は`.github/dependabot.yml`(GitHub Actions・pip・npm、週次)で自動起票され、minor/patchは`dependabot-auto-merge.yml`がCI成功後に自動マージする。

Actionsの外側では、Claude CodeのRoutine(定期起動セッション)が「仕様書ドリフトの解消→Draft PR」(月曜)と「open Issueの巡回→Draft PR」(木曜)を行う。一覧・手順は[docs/runbooks/claude_routines.md](./docs/runbooks/claude_routines.md)。

## 開発の管理(dev-hub)

このリポジトリが動く場所、起動・反映・再開の手順の要点、使うWebサービス、鍵の名前と置き場所は、非公開の管理用リポジトリ [dev-hub の my_python_project の頁](https://github.com/mmtigers/dev-hub/blob/main/docs/repos/my_python_project.md) にまとめている。リポジトリをまたぐことは dev-hub が正。このリポジトリの中の細かい手順は、これまでどおりここの文書が正。
