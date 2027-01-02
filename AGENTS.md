# my_python_project 作業するAI向けの指示書

どのAIで作業しても、このファイルが正本。`CLAUDE.md` はこれを読み込み、Claude Code だけの補足を足したもの。ルールはここに書く。

**最初に [docs/README.md](docs/README.md)(読む順番・どの文書が正か)と [docs/MAINTENANCE_CHECKLIST.md](docs/MAINTENANCE_CHECKLIST.md)(変更の前後にすること)を読む。** 完了報告には、変えたこと・影響する範囲・流したテストと結果・**確かめていないこと**・実機で要る手作業を書く。

## リポジトリ概要

これは、共有のSQlite DB・NASマウント・REST APIを介して連携する3つの独立したサブシステムからなる個人用モノレポである。ルートレベルのビルドは存在せず、各サブシステムはそれぞれのディレクトリ内で個別に開発・テストされる。

| サブシステム | パス | スタック | 役割 |
| --- | --- | --- | --- |
| バックエンドコア | `MY_HOME_SYSTEM/` | Python 3.11, FastAPI, SQLite | IoT機器の制御、環境ロギング、LINE/Discord通知、Family Quest API |
| フロントエンド | `family-quest/` | React 19, TypeScript, Vite, Tailwind | RPG風の家族タスク/クエスト管理PWA（バックエンドが配信） |
| バッチ処理 | `DDD/` | Python, yt-dlp | 他とは無関係な動画・コンテンツのスクレイピング・ダウンロード自動化 |

`docs/specifications/` には、ソースファイル1つにつき1つのリバースエンジニアリング済みMarkdown仕様書が格納されている（詳細は後述の「仕様書ドリフト規約」を参照）。個別のファイルを読み込む前にまずここで概要を確認するとよい。サブシステム間をまたぐ全体アーキテクチャ・データフローは `docs/specifications/全体設計書.md` を参照。

## 触る前に読む文書

詳しい決まりはフォルダごとに分けてある。**触るフォルダの文書を、作業の前に開いて読む。** 自動で読み込まれない道具もある。

| 触るもの | 読む文書 |
| --- | --- |
| `MY_HOME_SYSTEM/` | [MY_HOME_SYSTEM/AGENTS.md](MY_HOME_SYSTEM/AGENTS.md)(コマンド、レイヤリング、DB、設定) |
| ダッシュボード | 上に加えて [docs/dashboard.md](docs/dashboard.md) |
| `family-quest/` | [family-quest/AGENTS.md](family-quest/AGENTS.md) と、画面なら `.claude/rules/family-quest-ui.md` |
| `DDD/` | [DDD/AGENTS.md](DDD/AGENTS.md) |
| CI・`.github/` | [docs/ci.md](docs/ci.md) |

## 必ず守ること

どれも、破ってもすぐには気づけないか、影響が大きいもの。理由と詳細は、上の文書にある。

- **並行制御は単一プロセス前提**: `uvicorn` の `workers` を増やさない。`unified_server` 以外のプロセスから `quest_users` を直接書き換えず、HTTP API を経由する。破ると、エラーが出ないままゴールドが消える。
- **スキーマの変更は `MY_HOME_SYSTEM/migrations/NNNN_*.sql` を足す**: 既存のファイルや `current_schema.sql` を手で直さない。足したら `python init_unified_db.py --dump-schema` で再生成してコミットする。
- **テストで本物の通知を出さない**: `tests/conftest.py` が認証情報を空にする仕組みを回避しない。
- **ファミクエの画面は、先に `.claude/rules/family-quest-ui.md` を読む**: 見た目・文言・操作の変更、レビュー、設計案のどれでも同じ。
- **外部アクセスの制御と認可は決定済みの設計**: アプリ側での Cloudflare Access の JWT 検証、`Depends()` による DI、OpenAPI からの型の生成は、検討のうえ採用していない。勝手に足さない。
- **API の応答の形を変えるときは**、`MY_HOME_SYSTEM/models/quest.py` と `family-quest/src/lib/gameDataSchema.ts` を同じPRで直す。
- **`MY_HOME_SYSTEM/core/` の `logger.py`・`nas_utils.py`・`utils.py` を変えたら、`DDD` のテストも流す**。
- **ソースを変えたら、対応する仕様書も同じPRで直す**(下の「仕様書ドリフト規約」)。
- **PRを revert したら、Issue と報告書の対応状況を「未対応」に戻す**(下の「その他の規約」)。

## 検証

PRを出す前に、触ったサブシステムのテストと lint を流す。コマンドは各フォルダの `AGENTS.md` の「コマンド」、CIと同じ一式は `.claude/verify.json` にある。CIで落ちる条件は [docs/ci.md](docs/ci.md)。

## 仕様書ドリフト規約

`docs/specifications/` はソースツリーをミラーしており、`MY_HOME_SYSTEM/*.{py,sh}`、`DDD/*.{py,sh}`、`family-quest/src/**/*.{ts,tsx,js,jsx}` 配下のソースファイル1つにつきMarkdownファイルが1つ対応する（テスト、マイグレーション、`__init__.py`、`.d.ts` ファイルは対象外）。`.sh`（例: `start_all.sh` → `start_all.md`）も`.py`と同様にチェック対象である点に注意。`.github/scripts/check_spec_drift.py` がこれをPRで（対応する仕様書が更新されていない新規/変更ソースファイルを検知。Actions 無料枠の節約のため、`spec-drift-pr-check.yml` は `MY_HOME_SYSTEM/`・`DDD/`・`family-quest/src/`・`docs/specifications/` などを触るPRでだけ起動する）、また週次の全体監査でチェックする — **どちらのチェックも仕組み上非ブロッキング**（gitコマンド自体が失敗するような異常時を除く。詳細は `check_spec_drift.py` 冒頭のdocstringおよび両ワークフローの `continue-on-error` 設定を参照）だが、対応する仕様書を持つソースファイルを追加・意味のある変更をした場合は、ドリフトとして検知されないよう同じPR内でその仕様書も更新すること。まだ仕様書がない新規ファイルについては新規作成が厳密に必須というわけではないが、このリポジトリで確立された習慣ではある。

`.claude/settings.json` の hooks(`.claude/hooks/spec_drift_reminder.py`)は、仕様書の更新漏れを作業中に知らせる**補助**で、動かない環境がある(複数リポジトリのクラウドセッションや、他のAIツール)。hooks の表示が無いことを「漏れが無い」と受け取らず、PRを出す前に `python3 .github/scripts/check_spec_drift.py pr --base $(git merge-base origin/master HEAD) --head HEAD` を実行する(コミット済みの変更だけが対象。Issue #1335)。

## コードレビューの観点

[docs/CODE_REVIEW.md](docs/CODE_REVIEW.md) にある(人・AI共通。自動レビューも同じ文書を読む)。

## その他の規約

- Python・シェルスクリプト全体のコメント・docstringは日本語で書かれている。既存ファイルを編集する際はそれに合わせること。新規で無関係なファイルであれば英語でも問題ない。
- 長時間稼働するホスト用スクリプト（`start_all.sh`、`run_task.sh`）は固定のデプロイ先パス（`/home/masahiro/develop/...`）と `.venv` の存在を前提にしている — これらはRaspberry Pi向けのデプロイスクリプトであり、環境間で可搬ではない。CIやローカル開発でこれらのパスが通用すると仮定しないこと。
- `config.py` の `BACKUP_FILES` と `.coveragerc` の `omit` リストは、それぞれ「本番データ/設定として扱うファイル」と「テストカバレッジ対象から除外するファイル」を定義している — 新しいトップレベルのステートフルなファイルを追加し、それが単体テスト対象外であるべき、またはバックアップに含めるべきものであれば、両方を更新すること。
- PRをrevertしたときは、そのPRが解消していたIssue・レビューレポートの対応状況を必ず「未対応」に戻すこと（Issueの再オープン、`docs/reports/` 配下の対応状況表の訂正）。2026-08-28のPR #80 revertで、Cloudflare Access JWT検証の実装は消えたのに「対応完了」の記録だけが残り、棚卸しから漏れ続ける事故が起きた（Issue #321）ことの再発防止。

## dev-hub(開発の管理)

動く場所・起動や反映や再開の手順・使うWebサービス・鍵の名前や置き場所を変えたら、[dev-hub の my_python_project の頁](https://github.com/mmtigers/dev-hub/blob/main/docs/repos/my_python_project.md) の更新案も、別の PR で出す(マージは所有者)。秘密の値は、どちらにも書かない。
