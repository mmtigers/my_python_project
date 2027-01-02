# ラズパイ自動ログ監視・調査ランブック

ラズパイ（`home_system.service` 稼働機）のログを定期監視し、異常検知時に通知（将来的には調査・改修案提示まで）を行うための構成メモ。

**現状**: 層1（検知・通知）は実装済み（`MY_HOME_SYSTEM/monitors/health_watch.py`）。層2（Claudeによる自動調査）は**実機で動いた記録がある**（2026-09〜11。Issue #339・#1074）。今も動いているかは「層2が止まっていないか」で確かめる（`MY_HOME_SYSTEM/scripts/claude_investigate.sh` + `health_watch.py` のフック拡張。`.env` の `HEALTH_WATCH_INVESTIGATE_HOOK` が未設定のうちは何も起きない）。旧雛形 `scripts/claude_log_watchdog.sh` は廃止（一次チェック部分はhealth_watch.pyに置き換え済みで、`claude -p` 起動部分はclaude_investigate.shへ移設）。

## 目的

- ラズパイ側の障害（`home_system.service` のクラッシュ、ディスク/メモリ逼迫、NASマウント断など）を、人間が能動的にダッシュボードを見に行かなくても検知したい。
- ただし、自動適用（コード修正の自動デプロイ・`systemctl restart` の自動実行）は行わない。ラズパイは家庭用の本番システムであり、誤診断による停止のリスクを避けるため、自動化は「検知・通知（将来は調査・提案まで）」に留め、適用は人間判断とする。
  - **例外(2027-01-02 決定)**: `master` へマージ済みのものは、毎晩0時に自動で取り込んで再起動し、起動に失敗したら元の版へ戻す([nightly_update](nightly_update.md))。監視・調査が作った修正案を、マージの前に自動で適用しない方針は変わらない。

## 全体構成（採用: 3層）

```
層1: 検知（ラズパイ上、毎時cron、トークン消費ゼロ） … 実装済み
  monitors/health_watch.py （run_task.sh経由、home_system.serviceから独立）
    - service active / journalctl err..emerg / logs/*.log のERROR
    - ディスク・メモリ閾値 / NASマウント
    - 実機構成(crontab / systemd / logrotate)とリポジトリ deploy/ の乖離
    - 異常あり → Discord errorチャンネルへ要約通知（同一異常の再通知は6時間抑制）
    - 異常なし → 通知せず終了

層2: 調査（異常時のみ）
  health_watch.py が異常検知時(通知抑制の内側)に、
  config.HEALTH_WATCH_INVESTIGATE_HOOK のスクリプトを異常サマリつきで
  fire-and-forget起動する。実体は scripts/claude_investigate.sh:
  `claude -p` をヘッドレス起動し、原因調査 → GitHub Issue/Draft PR起票
  (ドライラン時は調査結果の通知のみ)。フック未設定のうちは従来どおり
  検知・通知のみ（現運用: 通知を受けて人間がClaude Codeセッションで調査）。

層3: 死活監視（ラズパイの外、Issue #775で拡充）
  (a) health_watch.py からのハートビート送信（外部デッドマンスイッチ、推奨・主）。
      health_watch.py が実行完了するたびに config.HEALTH_WATCH_DEADMAN_PING_URL
      （healthchecks.io等のping URL）へ outbound でハートビートを送る
      （_ping_deadman_switch）。電源断・SDカード故障・ネットワーク断・
      systemdごと巻き込むハングでcron自体が動かなくなると、通知を出す主体
      そのものが止まるため層1のDiscord通知では検知できない穴を塞ぐ。
      外形監視（UptimeRobot等から/healthを叩く）は採らなかった —
      /health はCloudflare Accessの内側にあり（#725）、無認証の外形監視では
      常にAccessのログイン画面(302)が返って「常に落ちている」と誤判定される。
      Pi側からのoutboundハートビートはAccessの制約を受けない。
      未設定(既定)なら送信しない(段階投入)。
  (b) Cloudflare Zero Trust の Tunnel Health アラート（従来からの補助）。
      既存のCloudflare Tunnel（cloudflared、常時稼働）の切断をCloudflare側
      からメール通知させる。(a)と独立した経路のため併用してよい。
```

### なぜこの構成か（2026-09-02改訂）

初版（コミット `7c6d74c`）は「クラウドのClaude CodeからCloudflare Access経由で定期SSH」する設計だったが、以下の理由で本構成に変更した。

- Claude Code（Remote Control）がラズパイ実機上で動作しており、SSH到達性の整備（Cloudflare Access Application / Service Token）が不要になった。Tailscaleも導入済みで、緊急時の手動SSHは既に可能。
- 一次チェックは決定論的なスクリプトで十分であり、LLM（クラウドセッション）を毎時起動する必然性がない。トークンコストは異常時のみ（層2実装後）に限定できる。
- 初版がローカル完結案を却下した唯一の理由「ラズパイ本体が落ちたら自己診断できない」は、Cloudflare Tunnelの死活アラート（層3）だけで塞がる。

### 既存監視との棲み分け

`scheduler_boot.py` 配下の監視群（`server_watchdog.py`・`memory_monitor.py`・`nas_monitor.py`）は `home_system.service` と同じプロセスツリーで動くため、**サービスごと落ちると監視も一緒に停止する**。層1（cron駆動・サービス独立）はこの穴を塞ぐ位置づけであり、平常時は既存監視と重複検知しない（サービスがactiveなら層1のserviceチェックは沈黙する）。ログ走査のキーワード・除外パターンは週次の `log_analyzer.py` と共通（`LogAnalyzer` クラスを流用）。

## 手動のログ収集(`tools/collect_ops_logs.sh`)

`logs/*.log` だけでは見えない情報(`nvr-*.service`・`cloudflared`・`home_system.service` の journalctl、カーネルの OOM、実機の crontab とリポジトリの差分、生存ログ)を、読み取り専用でまとめて出す(Issue #1042)。Webhook URL・RTSP の認証情報・token 系の値はマスクされるが、共有前に目視で確認すること。

```bash
cd /home/masahiro/develop/MY_HOME_SYSTEM
tools/collect_ops_logs.sh > ~/ops_logs.txt        # 直近24時間
tools/collect_ops_logs.sh "-6h"                    # 期間を変える(journalctl の --since 形式)
```

## セットアップ

### 層1: cron登録（デプロイ後に1回）

`monitors/health_watch.py` がデプロイ済み（mergeして本番チェックアウトにpull済み）の状態で:

```
# ラズパイ一次ヘルスチェック (毎時10分)
10 * * * * /home/masahiro/develop/MY_HOME_SYSTEM/run_task.sh monitors/health_watch.py
```

毎時10分にしているのは、毎時0分に走る既存ジョブ（tv_lock_monitor の定時スロット等)や時報系の負荷と重ねないため（newface_monitor も Issue #1035 で毎時7分にずらした）。

### 層3(a): 外部デッドマンスイッチ（healthchecks.io等のアカウント作成が必要。Issue #775）

1. [healthchecks.io](https://healthchecks.io/) 等でアカウントを作成し、新規チェック(Check)を1つ作る。
2. **Period（周期）を60分**、**Grace（猶予）を180分**に設定する（health_watch.pyの毎時cron
   ＝(a)節の設定と揃える。周期の3倍程度を猶予にすることで、一時的なネットワーク瞬断による
   誤検知を避ける）。
3. 通知先（メール等、Discordに依存しない経路）をサービス側の設定で有効化する。
4. 発行されたping URL（例: `https://hc-ping.com/xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx`）を
   実機の `.env` の `HEALTH_WATCH_DEADMAN_PING_URL` に設定する
   （未設定のうちは送信されない。`HEALTH_WATCH_DEADMAN_PING_TIMEOUT_SEC`は既定10秒）。
5. `home_system.service` を再起動せず(cronの次回実行を待つか)、手動で一度
   `python monitors/health_watch.py` を実行し、サービス側のダッシュボードでping受信を確認する。

これでラズパイの電源断・SDカード故障・ネットワーク断・systemdごと巻き込むハングで
health_watch.py自体が動かなくなった場合に、外部サービス側がハートビートの途絶を
検知して通知する。

### 層3(b): Cloudflare Tunnelアラート（ダッシュボードで1回、無料）

1. [Cloudflare Zero Trustダッシュボード](https://one.dash.cloudflare.com/) → Notifications（アカウントの通知設定）
2. 「Add」→ アラートタイプ **Tunnel Health（Tunnel status changes / becomes unhealthy）** を選択
3. 対象トンネル（ラズパイで稼働中の既存Tunnel）とメール宛先を設定

これでラズパイの電源断・ネットワーク断・OSフリーズ時に、cloudflaredの切断をトリガーとしてCloudflareからメールが届く。

### 残存ギャップと運用でのカバー

- **層1のcron自体が壊れた場合**（venv破損等でPython自体が起動できない）: health_watch.py本体が動かないため層3(a)のハートビートも送られない。`HEALTH_WATCH_DEADMAN_PING_URL` を設定していれば、Grace（既定180分）を超えた時点で外部サービス側が検知・通知する（未設定なら従来どおり `run_task.sh` が `logs/health_watch.log` にERROR行を記録し、週次の `log_analyzer.py` レポートが拾う。最大1週間の検知遅延は許容）。
- **通知の送信失敗**: health_watchはexit 1で終了し、同様に週次レポートで拾われる。ただし層3(a)の成功pingは `internal_errors`（チェック関数自体の例外）がある場合のみ抑止され、Discordへの異常通知(`send_push`)が失敗しただけでは抑止されない（cronとネットワークが生きている事実自体は変わらないため）。

## マーカーファイル規約

- `MY_HOME_SYSTEM/logs/.claude_watch_marker`: 前回チェック完了時刻のISO8601文字列のみ。ログ走査の重複検知を防ぐ。
- `MY_HOME_SYSTEM/logs/.claude_investigate_launch`・`.claude_investigate_result`: 層2を最後に起動した時刻と、最後の結果（終了コード・続けて失敗した回数）。下の「層2が止まっていないか」で使う。
- `MY_HOME_SYSTEM/logs/.claude_watch_notify_state`: 直近に通知した異常セットのフィンガープリントと通知時刻（JSON）。同一異常の継続中は6時間再通知を抑制する。
- いずれも `home_system.service` 本体のコードからは読み書きしない（監視の追加が本体アプリの挙動に影響しないようにするため）。

## 一次チェック基準

`monitors/health_watch.py` 実装（詳細は `docs/specifications/MY_HOME_SYSTEM/health_watch.md`）:

- `systemctl is-active home_system.service` が active でない
- `journalctl -u home_system.service --since <marker> -p err..emerg` に出力がある
- `logs/*.log` に前回マーカー以降で `ERROR`/`CRITICAL` 等を含む行がある（キーワード・除外は `log_analyzer.py` と共通。WARNINGは週次レポートに任せる）
- ルートディスク使用率 ≥ 90% / メモリ使用率 ≥ 90%（`services/analysis_service.py` と同じ取得方法）
- `NAS_MOUNT_POINT` がマウントされていない
- 最新のDBバックアップが30時間より古い、または無い(チェック16)。`logs/backup.log` と crontab を確認する
- ノートシリーズ(Supabase)の控えが30時間より古い、または無い(チェック18。`.env` が未設定なら対象外)。[note_backup.md](note_backup.md)
- 実機構成がリポジトリと乖離している(チェック8・構成ドリフト検知): `crontab -l` と `deploy/cron/crontab`、`/etc/systemd/system/*.service` と `MY_HOME_SYSTEM/deploy/systemd/*.service`、`/etc/logrotate.d/home_system` と `MY_HOME_SYSTEM/deploy/logrotate/home_system` を、コメント・空行を除いた内容で比較し、差分・未導入・crontab未登録を報告する。各READMEの「実機を変更したらこのファイルにも反映してコミット」の反映漏れを機械的に拾う位置づけで、自動で書き戻しはしない(実機側が正なら `crontab -l > deploy/cron/crontab` 等でリポジトリへ反映、リポジトリ側が正なら各READMEの導入手順で再導入)

誤検知（flakyな一時的エラー等）が続く場合は、`LogAnalyzer.IGNORE_PATTERNS` や閾値側を見直す。

## 層2（自動調査）のガードレール・有効化手順

リポジトリ側の実装（Issue #339）:

- `monitors/health_watch.py` の `_fire_investigate_hook()`: 異常検知かつ通知抑制(`_should_notify`)を通過したときのみ、`config.HEALTH_WATCH_INVESTIGATE_HOOK` のスクリプトを異常サマリ(標準入力)つきでfire-and-forget起動する。未設定なら完全no-op。フックの出力は `logs/claude_investigate.log` に追記される（`check_app_logs` はこのファイル名を明示的に除外する。2026-09-06 品質監査: 以前は除外が未実装だった）。
- `scripts/claude_investigate.sh`: 調査専用スクリプト。flockによる多重起動防止、`timeout`(既定900秒)+`--max-budget-usd`(既定2.00ドル)、`--allowedTools` の機械的制限、`CLAUDE_INVESTIGATE_DRY_RUN=1` でのドライラン(gh起票なし)に対応。環境変数は `.env.example` の「ラズパイ監視 層2」セクション参照。

- **層2の対象外の異常（Issue #1074）**: `INVESTIGATE_NOTIFY_ONLY_KEYS`（`repo_behind`・`stale_code`・`deploy_config`・`python_version`・`tv_lock`・`backup`・`note_backup`・`investigate`）は、原因が自明で `git pull`・再起動・設定の反映・環境の作り直しで解消する「遅れ・ドリフト」の類なので、**通知だけ**で層2を起動しない（コストの無駄と、結論の出ない調査を避けるため）。ほかの異常と同時に出た場合は、調査側へ渡すのは対象の異常だけ。通知本文は全部の異常を載せる。対象を変えるときは `health_watch.py` のこの定数だけを直す。

有効化手順（ラズパイ側。下の「準備」完了後）:

1. ~~`claude -p --help` で `--permission-mode` / `--allowedTools` / `--max-turns` / `--output-format` の実フラグ名を確認~~ **完了(Issue #339, 2026-09-07)**: ラズパイ実機の Claude Code CLI v2.1.263 で確認済み。`--permission-mode`/`--allowedTools`/`--disallowedTools`/`--output-format`は想定どおりだったが、`--max-turns`はこのバージョンに存在せず、`claude_investigate.sh`側を`--max-budget-usd`(ドル建て上限)に修正済み。CLIが更新された場合は再確認すること。
2. `.env` に `HEALTH_WATCH_INVESTIGATE_HOOK` と `CLAUDE_INVESTIGATE_DRY_RUN=1` を設定（まずドライラン）。
3. 異常サマリを手で流して単体検証: `echo "テスト異常" | MY_HOME_SYSTEM/scripts/claude_investigate.sh`
4. 1〜2週間ドライランで観察し、問題なければ `CLAUDE_INVESTIGATE_DRY_RUN` を外してgh起票を有効化する。

**2026-09-21 の状況(Issue #339)**: ドライランを 9/20 から始めていたが、同日 `home_system` を systemd 管理へ移して以降、
`claude` が `PATH` に無く毎回 `exit=127` で失敗しており、実際に調査できたのは 9/20 09:24 の1回だけだった
(`scripts/claude_investigate.sh` の `resolve_claude_bin` で修正)。そのうえでオーナー判断により起票モードを有効化した
(`CLAUDE_INVESTIGATE_DRY_RUN=0`)。**このリポジトリは一般公開**のため、起票モードには次の歯止めを入れてある:
1日の起票数の上限(`CLAUDE_INVESTIGATE_MAX_ISSUES_PER_DAY`、既定2。確認できなければその回はドライラン)、
起票前の重複確認と同じ原因ならコメントで追記、改修不要な一時的状態では起票しない、個人情報(LINE本文・人名・
IP・ホスト名・URL・認証情報)を書かない、`auto-investigation` ラベルを付ける。後半4つはプロンプトの指示で、
個人情報が載らないことの機械的な保証は無い。自動起票された Issue は `auto-investigation` ラベルで絞り込んで
定期的に目を通し、個人情報が載っていたら Issue を削除(`gh issue delete`)すること。

ガードレール:

- コード修正の自動適用・自動デプロイは行わない（GitHub IssueまたはDraft PRとして提案するのみ。マージ済みの `master` を夜間に反映する [nightly_update](nightly_update.md) は別の仕組みで、調査とはつながっていない）。`claude -p` の `--allowedTools` を読み取り系 + `gh issue create`/`gh pr create --draft` のみに機械的に制限する。
- `systemctl restart` 等の破壊的操作は自動実行しない（`log_tab.py` の再起動ボタンが確認チェックボックス必須になっているのと同じ思想）。許可リストにこれらを含めないことで担保する。
- `--dangerously-skip-permissions`（全許可モード）は絶対に使わない。
- `--permission-mode` / `--allowedTools` 等のフラグ名・値はCLIのバージョンによって変わりうる。2026-09-07に実機のv2.1.263で確認済みだが、CLIが更新されたら `claude -p --help` で再確認すること（ここを飛ばすと「ガードレールが効いていない」状態になりうる）。
- 多重起動防止は `fcntl.flock`（DDDのバッチと同じ方式）、暴走対策はタイムアウトと `--max-budget-usd`（`--max-turns`はCLIに存在しないため不採用）。
- 通知は `notification_service.py` の既存Webhook設定を再利用し、新たな認証情報経路を増やさない。
- 詳細調査を毎回発火させる方向でのチューニングは行わない（コスト増につながるため）。層1の検知精度側を直す。

準備（ラズパイ側、未実施。上の有効化手順の前提）:

1. Claude Code CLIのインストール（`claude --version` で確認）。
2. ヘッドレス実行用の認証: ブラウザのある別マシンで `claude setup-token` を実行して長期トークンを発行し、ラズパイ側の環境変数 `CLAUDE_CODE_OAUTH_TOKEN` に設定（`.env` 等gitignore対象の場所。**リポジトリには絶対にコミットしない**）。
3. `gh` CLIをIssue/PR作成の最小権限トークンで認証。
4. コスト面: `claude -p` はステートレスで異常検知時のみ呼ばれるため平常時コストはゼロ。呼び出しコストは `--output-format json` のレスポンスから取得してログに記録することを検討する。

### 層2が止まっていないか（Issue #1338）

層2は異常があるときしか動かないので、起票が無いだけでは、調べるものが無かったのか止まっているのか分からない。

- **自動で気づく仕組み**: 層1のチェック17が、層2が2回続けて失敗したとき、または起動してから2時間たっても結果が無いときに、Discord の error チャンネルとダッシュボードのシステムページ（「異常の自動調査」）で知らせる。
- **手で確かめる**（ラズパイで。読むだけ）:

  ```bash
  cd /home/masahiro/develop/MY_HOME_SYSTEM
  cat logs/.claude_investigate_result                     # exit_code が 0 なら、最後の調査は成功
  zgrep -h "調査完了" logs/claude_investigate.log*         # これまでの結果の一覧
  ```

- **AI を替えるとき**: 呼び出すスクリプトは `.env` の `HEALTH_WATCH_INVESTIGATE_HOOK` で差し替えられる。新しいスクリプトは、異常サマリを標準入力で受け取り、終わったら `logs/.claude_investigate_result` に同じ形（`finished_at`・`exit_code`・`consecutive_failures`）で書く。許可するツールを絞る指定は AI ごとに違うので、下書きを流用せず、ガードレールを1つずつ確かめる。調査を止めても、層1の検知と通知は続く。

### トラブルシューティング: 層2が `401 OAuth access token has been revoked` で失敗する

`logs/claude_investigate.log`（日次でローテーションされるので `.1`・`.gz` も見る）に `claude -p の実行に失敗しました (exit=1 ...): Failed to authenticate. API Error: 401 OAuth access token has been revoked.` が出る場合は、実機の `CLAUDE_CODE_OAUTH_TOKEN` が失効している（2026-11-01 に確認）。層2は失敗しても層1の通知には影響しないが、調査も起票もされない。

1. ブラウザのある別マシンで `claude setup-token` を実行して長期トークンを再発行する
2. 実機の `MY_HOME_SYSTEM/.env` の `CLAUDE_CODE_OAUTH_TOKEN` を新しい値に更新する（値をチャット・Issue・リポジトリに貼らない）
3. 次の異常検知（または手動実行）で、`claude_investigate.log` に `調査完了 (exit=0)` が出ることを確認する

GitHub Actions の `Claude PR review` も同種のトークン（リポジトリのシークレット）を使うので、同時期に失効していないか確認する（Issue #1072）。

## 将来拡張（不採用だが記録として残す）

クラウドのClaude Codeから Cloudflare Access（Service Token + `cloudflared access ssh`）経由で定期SSHする初版設計は、ラズパイ上でClaude Codeが動かなくなった場合や、ラズパイダウン時にもクラウド側から調査を試みたい場合の拡張オプションとして有効。必要になったら初版（コミット `7c6d74c` のこのファイル）を参照。
