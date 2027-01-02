# ノートシリーズ(Supabase)の控え — 設定と戻し方(runbook)

共有の本番DB(10アプリ)とおやノートのDB・写真を、毎日 04:30 にラズパイから取り、暗号化して NAS に置く(AsaNote#700)。
Supabase の無料プランには自動の控えが無く、写真は有料プランの控えにも入らないため。

> **実機では、まだ一度も動かしていない。** 確かめた範囲は末尾。初めて動かしたら、実際の結果に直すこと。

## しくみ

| もの | 内容 |
| --- | --- |
| 動かすもの | `tools/backup_note_supabase.py`(実体は `services/note_backup_service.py`)。`deploy/cron/crontab` に登録 |
| 置き場所 | `/mnt/nas/home_system/note_backups/{note,oya}/`。`db/<日時>/`(1晩に1世代)と `photos/`(新しい写真だけを足す) |
| 暗号化 | `age`。ラズパイには公開鍵だけを置く。**秘密鍵が無いと、誰も(所有者も)中身を読めない** |
| 残す期間 | 60日(`NOTE_BACKUP_RETENTION_DAYS`)。DB は、古くても最新の7世代を残す |
| 止まったとき | 失敗は `run_task.sh` が、30時間以上取れていないときは `monitors/health_watch.py`(チェック18)が Discord に知らせる |

アプリで消した写真も、控えには最大60日ほど残る。NAS が壊れると控えも失うが、本番の Supabase は残る。

## 設定する(1回だけ)

### 1. 鍵を作る(ラズパイではなく、手元の PC で)

[age](https://github.com/FiloSottile/age) を入れて、次を実行する。

```bash
age-keygen
```

- `AGE-SECRET-KEY-...` の行: **パスワードマネージャに保存する。** なくすと控えを読めない。ラズパイ・NAS・リポジトリに置かない
- `public key: age1...`: 次の `.env` に入れる

### 2. ラズパイに道具を入れる

```bash
sudo apt install age postgresql-client
pg_dump --version    # 17 以上であること(本番は Postgres 17。古いと pg_dump が断る)
```

17 より古いときは、[PostgreSQL の公式の apt リポジトリ](https://www.postgresql.org/download/linux/debian/)から `postgresql-client-17` を入れる。

### 3. `.env` に書く

`/home/masahiro/develop/MY_HOME_SYSTEM/.env` に足す(`chmod 600` のまま)。**値は、チャット・Issue・コミットに貼らない。**

| 名前 | Supabase の画面での場所 |
| --- | --- |
| `NOTE_BACKUP_DB_URL` / `OYA_BACKUP_DB_URL` | Connect → **Session pooler** の接続文字列(パスワードの記号は `%40` のような形に直す) |
| `NOTE_BACKUP_API_URL` / `OYA_BACKUP_API_URL` | `https://<プロジェクト>.supabase.co` |
| `NOTE_BACKUP_SERVICE_KEY` / `OYA_BACKUP_SERVICE_KEY` | Project Settings → API Keys の secret キー。この用途だけに新しく作ると、漏れたときにそれだけ無効にできる |
| `NOTE_BACKUP_AGE_RECIPIENT` | 1 で作った `age1...` |

どちらか一方のプロジェクトだけにするなら、使わない側の3つを空にする。一部だけ書くと失敗として知らせる。

### 4. 1回動かして、cron に入れる

```bash
cd /home/masahiro/develop/MY_HOME_SYSTEM
./run_task.sh tools/backup_note_supabase.py; tail -5 logs/backup_note_supabase.log   # ✅ note と ✅ oya が出ること
ls -l /mnt/nas/home_system/note_backups/note/db/*/
crontab ../deploy/cron/crontab      # 実機だけの行が無いか、先に crontab -l と見比べる
```

続けて、下の「中身を確かめる」まで行う。**読み込めることを確かめるまでは、控えとして数えない。**

## 中身を確かめる・戻す

秘密鍵のある PC で行う。控えのフォルダを NAS から PC へコピーし、秘密鍵は一時的に `key.txt` に置く(終わったら両方消す)。

```bash
for f in schema public-data auth-data; do age -d -i key.txt -o $f.sql $f.sql.age; done
grep -c '^COPY public' public-data.sql      # 表の数だけあること
```

読み込みと、消えた行だけを戻す手順は AsaNote の
[backup-restore.md](https://github.com/mmtigers/AsaNote/blob/main/docs/backup-restore.md) の 2 と同じ。違うのは次の2点。

- `public-data.sql` の前に `auth-data.sql` を読み込むと、ログインの利用者とのつながりも確かめられる(Supabase の本物のプロジェクトへ戻すとき。手元の確認用の DB には `auth.identities` の表が無く、そのままでは入らない)
- データのファイルは、トリガーと外部キーの確認を止めてから入る(先頭の `session_replication_role`)。通知は飛ばない

写真は `photos/<バケット>/<パス>.<版>.age` にある。`age -d -i key.txt -o 写真.jpg 写真.jpg.xxxx.age` で戻る。
日本語や空白は `%E5...` の形になっている。同じ写真に版が複数あるときは、上書きされた前後の両方。

Edge Function・cron・ログインの設定は、この控えに入っていない(上の文書の 3 の表)。

## やめるとき

`.env` の6つの値を空にする(次の晩から何もしない)。Supabase の secret キーも無効にする。

## 確かめた範囲(2027-01-02)

| 内容 | 状態 |
| --- | --- |
| 取る → 復号 → 空の DB に読み込む(行数・日本語・写真の一致、置いたファイルに平文が無いこと) | 手元の PostgreSQL 16・AsaNote の実際の `schema.sql`・架空のデータで確認 |
| 途中で切れた・暗号化に失敗した・写真が欠けたときに、控えとして残さず失敗にする | 自動テスト |
| 本番の Supabase(Postgres 17・Session pooler・Storage)、ラズパイ、NAS | **未確認** |
