## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `MY_HOME_SYSTEM/services/note_backup_service.py` |
| 言語 | Python |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |
| 解析基準コミット | AsaNote#700 での新規追加時点 |

## 関連ドキュメント

* [backup_note_supabase.md](./backup_note_supabase.md) - cron から呼ぶ CLI
* [health_watch.md](./health_watch.md) - チェック18が`stale_projects`を使う
* [config.md](./config.md) - `NOTE_BACKUP_*` / `OYA_BACKUP_*` の定義元
* `docs/runbooks/note_backup.md` - 設定と戻し方（仕様書ツリー外）

## 2. ファイルの概要

ノートシリーズの Supabase プロジェクト（共有の`note`と、おやノートの`oya`）から、DB と写真を取り、`age`で暗号化して NAS に置く。平文はディスクに書かない。復号の鍵は実機に置かない。接続文字列・鍵は、コマンドの引数・ログ・例外の文に出さない。

## 3. 外部依存関係

* コマンド: `pg_dump`・`psql`（本番と同じ Postgres 17 以上）、`age`。無ければ`NoteBackupError`。
* `requests`: Supabase Storage からの写真の取得。
* `config` / `core.logger` / `core.utils.get_now_jst`。

## 4. 主要な構成要素

### `load_projects`

* **役割**: `.env`の設定から対象を作る。3つとも空のプロジェクトは対象外、一部だけ空なら`NoteBackupError`。公開鍵が`age1`で始まらないときも失敗にする。
* 根拠: `def load_projects() -> list[Project]:` (参照: load_projects)

### `pg_env`

* **役割**: 接続文字列を libpq の環境変数に分解する（引数で渡すとほかのプロセスから見えるため）。ローカル以外は`PGSSLMODE=require`。
* 根拠: `def pg_env(db_url: str) -> dict[str, str]:` (参照: pg_env)

### `encrypt_to`

* **役割**: バイト列を`age`へ流し、`.part`に書いてから正式な名前に変える。途中で失敗したら何も残さない。
* 根拠: `def encrypt_to(dest: Path, chunks: Iterable[bytes]) -> None:` (参照: encrypt_to)

### `dump_chunks`

* **役割**: `pg_dump`の出力を順に返す。終了コードが0でない、または末尾に完了の行が無ければ`NoteBackupError`。データだけの書き出しには、トリガーと外部キーの確認を止める行を前後に付ける。上限は`DUMP_TIMEOUT_SEC`（30分）。
* 根拠: (参照: dump_chunks)

### `backup_db`

* **役割**: `schema`・`public-data`・`auth-data`（`auth.users`と`auth.identities`）の3つを書き出す。全部成功したときだけ、日時の名前のフォルダになる。
* 根拠: (参照: backup_db)

### `list_photos` / `photo_path` / `download_photo` / `backup_photos`

* **役割**: `storage.objects`から写真の一覧を読み、控えの無いものだけを取得する。ファイル名に版（eTag と更新日時のハッシュ）を付け、上書きされた写真は別に残す。大きさが一覧と合わなければ失敗にする。パスに`..`などがあれば断る。1枚の失敗で残りを止めない。控えにある写真は更新日時を付け直す。
* 根拠: (参照: backup_photos)

### `prune`

* **役割**: 保持日数を過ぎたものを消す。DB は最新`NOTE_BACKUP_KEEP_LATEST`世代を日数に関係なく残す。写真は、一覧から消えて保持日数が過ぎたものだけを消し、一覧が空の日・一部が失敗した日は消さない。
* 根拠: (参照: prune)

### `perform_backup`

* **役割**: 設定のある全プロジェクトを順に処理する。1つが失敗しても残りは続ける。NAS が未マウントなら`NoteBackupError`（SDカードの空のフォルダに書いて成功してしまうのを防ぐ）。
* 根拠: `def perform_backup() -> list[Outcome]:` (参照: perform_backup)

### `stale_projects`

* **役割**: DB の控えが指定時間より古い、または無いプロジェクトの名前を返す。
* 根拠: (参照: stale_projects)

## 5. 保守上の注意点

* 表を足しても変更は要らない（`public`全体を取る）。写真のバケットも一覧から自動で対象になる。
* `NoteBackupError`の文は通知に載る。秘密の値を入れないこと。
