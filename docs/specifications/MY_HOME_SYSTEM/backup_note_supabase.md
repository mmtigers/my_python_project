## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `MY_HOME_SYSTEM/tools/backup_note_supabase.py` |
| 言語 | Python |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |
| 解析基準コミット | AsaNote#700 での新規追加時点 |

## 関連ドキュメント

* [note_backup_service.md](./note_backup_service.md) - 実処理の実体
* `docs/runbooks/note_backup.md` - 設定と戻し方（仕様書ツリー外）

## 2. ファイルの概要

ノートシリーズ（Supabase）の控えを取る CLI。`deploy/cron/crontab`が毎日 04:30 に`run_task.sh`経由で動かす。

## 4. 主要な構成要素

### `main`

* **役割**: `svc.perform_backup`を呼び、プロジェクトごとの結果を1行ずつ表示して終了コードを返す。
* 根拠: `def main() -> int:` (参照: main)

| 条件 | 終了コード |
| --- | --- |
| 全部取れた | 0 |
| `.env`が未設定（何もしない） | 0 |
| 設定が半端・NAS が未マウント・1つでも取れなかった | 1 |
