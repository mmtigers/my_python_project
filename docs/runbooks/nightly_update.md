# 夜間の自動更新(毎日 0:00)

最終更新: 2027-01-02(対象ブランチ `master`)

ラズパイが毎晩0時に `master` の最新を取り込み、再起動する。起動に失敗したら元の版へ戻す。
実体は `MY_HOME_SYSTEM/tools/nightly_update.py`、登録は `deploy/cron/crontab`。

## 起きること

| 状況 | 動き | Discord |
| --- | --- | --- |
| 新しいコミットが無い | 何もしない | 通知しない |
| `docs/`・`.github/` だけの変更 | 取り込むだけで、再起動しない | 結果を通知 |
| それ以外の変更 | 取り込み → 再起動 → 動作確認 | 結果を通知 |
| 更新後、カメラだけつながらない | 新しい版のまま | 即時対応のチャンネルへ通知 |
| 更新後、サーバーが正しく動かない | 元の版へ戻して再起動 → もう一度動作確認 | 即時対応のチャンネルへ通知 |
| 失敗したが、DBの構造が変わっている | **戻さない**。止まったままのことがある | 即時対応のチャンネルへ通知 |
| 取り込めない(手元の変更・`master` 以外・通信断) | 今の版のまま | 即時対応のチャンネルへ通知 |
| サーバーが止まっている | 更新しない | 即時対応のチャンネルへ通知 |
| 手動の更新が実行中 | その夜は見送る | 通知しない |

「正しく動かない」とは、サーバーが起動しない・DBの更新に失敗した・ファミクエのデータが返らない・
カメラ監視か Scheduler が止まっている、のどれか。

失敗した夜は、`run_task.sh` からも「タスク失敗」の通知が1通届く。

元へ戻した後は、`master` に新しいコミットが入るまで自動更新を休む。ダッシュボードの
「最新に更新して再起動」はいつでも使える。手動の更新では、失敗しても自動では戻らない。

## 始めるとき(1回だけ)

1. ダッシュボードの「最新に更新して再起動」を押し、この仕組みを実機へ入れる
2. 実機で crontab を登録し、0時の行が入ったことを見る

   ```bash
   cd /home/masahiro/develop && crontab deploy/cron/crontab
   crontab -l | grep nightly_update
   ```

3. 翌朝、`MY_HOME_SYSTEM/logs/nightly_update.log` に記録があることを見る

crontab・systemd・logrotate の設定ファイルの変更は、自動更新では実機に反映されない。今までどおり手で入れる。

## 「戻していない」「まだ動いていない」と通知されたとき

1. 状態を見る

   ```bash
   cd /home/masahiro/develop
   systemctl status home_system.service --no-pager
   git status && git log --oneline -5
   tail -n 50 MY_HOME_SYSTEM/logs/nightly_update.log
   journalctl -u home_system.service -n 100 --no-pager
   ```

2. 直した版が `master` に入ったら、サーバーが動いていれば更新ボタンを押す。止まっているときは次を実行する

   ```bash
   git fetch --prune origin && git merge --ff-only origin/master
   sudo systemctl reset-failed home_system.service
   sudo systemctl restart home_system.service
   ```

3. DBの構造が変わっているときは、コードだけを戻さない。古いコードは新しいDBで正しく動かないことがある。
   DBも戻すなら、適用の直前の控えが `MY_HOME_SYSTEM/pre_migration_backups/` にある。
   **控えの後に記録されたデータは消える**ので、[db_restore](db_restore.md) の手順で、内容を確かめてから行う

## 止めたいとき

実機で `crontab -e` を開き、`nightly_update.py` の行の先頭に `#` を付ける。
止めている間は、`health_watch` が「実機の crontab がリポジトリと違う」と通知する。ずっと止めるなら
`deploy/cron/crontab` からも行を消してコミットする。
