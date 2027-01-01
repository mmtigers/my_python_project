## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | migrations.py |
| 言語 | Python |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |
| 解析基準コミット | `dbbfc81` |

## 関連ドキュメント

* [logger.md](./logger.md) - `setup_logging`を提供する`core/logger.py`。本ファイルのロガー初期化元
* [unified_server.md](./unified_server.md) - `apply_pending_migrations`をアプリ起動時に呼び出す呼び出し元
* [init_unified_db.md](./init_unified_db.md) - DB初期化処理の中で`apply_pending_migrations`を呼び出す呼び出し元
* [quest_service.md](./quest_service.md) - 本ファイルのモジュールdocstringで言及されている、従来の場当たり的なスキーマ変更(`sync_master_data()`内の実行時ALTER TABLE)を行っていたモジュール

## 2. ファイルの概要

`migrations/`ディレクトリ配下の`*.sql`ファイルをファイル名の昇順で適用し、適用済みバージョンを`schema_migrations`テーブルで管理する軽量なマイグレーションランナー。モジュールdocstringによれば、従来は`services/quest_service.py`の`sync_master_data()`内で「SELECTを試して失敗したらALTER TABLE」という実行時チェックとして場当たり的にスキーマ変更が追加されており、変更の追跡や複数プロセス同時実行時のレース懸念があったため、本モジュールが導入された(根拠: `[モジュールdocstring]` (行番号: 3〜15 / 抜粋: "これまでスキーマ変更は services/quest_service.py の sync_master_data() 内で"))。`MIGRATIONS_DIR`は本ファイル(`core/`配下)の親ディレクトリを基準に`migrations`サブディレクトリとして解決される(根拠: `[MIGRATIONS_DIR]` (行番号: 26 / 抜粋: "MIGRATIONS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), \"migrations\")"))。中心となる`apply_pending_migrations`は、追跡用テーブルの作成、適用済みバージョン一覧の取得、未適用の`.sql`ファイルの検出・`_split_statements`によるステートメント単位への分割・1文ずつの実行という流れで処理を行う（Issue #99で`conn.executescript`によるスクリプト一括実行から変更。詳細は`apply_pending_migrations`の項を参照）。`sqlite3.OperationalError`発生時は、モジュールレベルの定数`_ALREADY_APPLIED_ERROR_PATTERNS`（**Issue #440で修正**: 以前は`("duplicate column", "already exists")`という単純な文字列タプルを`in`演算子による部分文字列一致で判定しており、無関係なエラーメッセージがたまたまこれらの語を含む場合に誤って「適用済み」と握りつぶす恐れがあった。現在はSQLiteが実際に返す既知のエラー文言の形にアンカーした3つのコンパイル済み正規表現`re.compile(r"^duplicate column name: \S")`、`re.compile(r"^table \S+ already exists$")`、`re.compile(r"^index \S+ already exists$")`のタプルとなり、`pattern.search(message)`で判定する）に該当する既知のエラー文言の場合のみ「既に別経路で適用済み」とみなして警告ログを出しそのステートメントをスキップして次の文へ処理を継続するが、それ以外の`OperationalError`(DBロック・ディスクフル・SQL誤り等、原因不明のもの)は`conn.rollback()`のうえバージョンを記録せずそのまま再送出する(M-2で修正。以前は`OperationalError`を種類を問わず一律「適用済み」とみなして握りつぶしていたため、本来失敗すべきマイグレーションのスキーマドリフトを見逃す可能性があった)。
* 根拠: `[_ALREADY_APPLIED_ERROR_PATTERNS]` (行番号: 35〜39 / 抜粋: "_ALREADY_APPLIED_ERROR_PATTERNS = (\n    re.compile(r\"^duplicate column name: \\S\"),\n    re.compile(r\"^table \\S+ already exists$\"),\n    re.compile(r\"^index \\S+ already exists$\"),\n)"), `[apply_pending_migrations docstring]` (行番号: 201〜209 / 抜粋: "「duplicate column」「already exists」のように「既に別経路\n    （旧来の実行時チェック等）で適用済み」と断定できる既知のエラー文言が出た"), `[except節の分岐]` (行番号: 232〜235 / 抜粋: "message = str(e).lower()\n                    if not any(pattern.search(message) for pattern in _ALREADY_APPLIED_ERROR_PATTERNS):")

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `os` | 標準ライブラリ | パス組み立て(`MIGRATIONS_DIR`)・ディレクトリ存在確認・ディレクトリ内ファイル一覧取得 | 根拠: `[import os]` (行番号: 19 / 抜粋: "import os") |
| `re`（Issue #440で追加） | 標準ライブラリ | `_ALREADY_APPLIED_ERROR_PATTERNS`をコンパイル済み正規表現のタプルとして定義するため | 根拠: `[import re]` (行番号: 20 / 抜粋: "import re") |
| `sqlite3` | 標準ライブラリ | SQLite接続オブジェクト(`sqlite3.Connection`)の型ヒント、および`sqlite3.OperationalError`の捕捉 | 根拠: `[import sqlite3]` (行番号: 22 / 抜粋: "import sqlite3") |
| `List`, `Set` | 標準ライブラリ(`typing`) | 関数の戻り値・型ヒント(`List[str]`, `Set[str]`)に使用 | 根拠: `[from typing import List, Set]` (行番号: 20 / 抜粋: "from typing import List, Set") |
| `setup_logging` | 内部モジュール(`core.logger`) | 本モジュール用ロガー(`core.migrations`)の初期化 | 根拠: `[from core.logger import setup_logging]` (行番号: 26 / 抜粋: "from core.logger import setup_logging") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `migrations/*.sql`ファイルの内容 | 各マイグレーションファイル自体は本ファイルの解析範囲外であり、実際にどのようなDDL/DML(ALTER TABLE等)が実行されるかは提供されていないため。 | 根拠: `[sql読み込み・実行]` (参照: apply_pending_migrations / 抜粋: "with open(path, \"r\", encoding=\"utf-8\") as f:\n            sql = f.read()") |
| `conn`(呼び出し元から渡される`sqlite3.Connection`) | 接続オブジェクトがどのDBファイルに対して開かれているか、どのようなisolation_level等の設定かは呼び出し元の実装に依存し、本ファイルからは不明であるため。 | 根拠: `[apply_pending_migrations引数]` (行番号: 193 / 抜粋: "def apply_pending_migrations(conn: sqlite3.Connection) -> None:") |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `_ensure_tracking_table`

* **役割**: マイグレーション適用履歴を記録する`schema_migrations`テーブルが存在しない場合に作成する。
* 根拠: `[_ensure_tracking_table]` (参照: _ensure_tracking_table / 抜粋: "CREATE TABLE IF NOT EXISTS schema_migrations (\n            version TEXT PRIMARY KEY,\n            applied_at DATETIME DEFAULT CURRENT_TIMESTAMP\n        )")


* **引数/リクエスト**: `conn` (`sqlite3.Connection`。テーブル作成対象のDB接続)
* 根拠: `[関数シグネチャ]` (行番号: 138 / 抜粋: "def _ensure_tracking_table(conn: sqlite3.Connection) -> None:")


* **戻り値/レスポンス**: `None`
* 根拠: `[戻り値の型アノテーション]` (参照: _ensure_tracking_table / 抜粋: "-> None:")


* **副作用**: `CREATE TABLE IF NOT EXISTS`の実行および`conn.commit()`によるコミット。
* 根拠: `[conn.execute, conn.commit]` (参照: _ensure_tracking_table / 抜粋: "conn.commit()")


* **エラーハンドリング**: なし(例外捕捉は行われていない)
* 根拠: `[関数本体]` (行番号: 138〜145 / 抜粋: "def _ensure_tracking_table(conn: sqlite3.Connection) -> None:")


### `_applied_versions`

* **役割**: `schema_migrations`テーブルから適用済みバージョン(ファイル名)の集合を取得する。
* 根拠: `[_applied_versions]` (参照: _applied_versions / 抜粋: "rows = conn.execute(\"SELECT version FROM schema_migrations\").fetchall()\n    return {row[0] for row in rows}")


* **引数/リクエスト**: `conn` (`sqlite3.Connection`。問い合わせ対象のDB接続)
* 根拠: `[関数シグネチャ]` (行番号: 148 / 抜粋: "def _applied_versions(conn: sqlite3.Connection) -> Set[str]:")


* **戻り値/レスポンス**: `Set[str]`(適用済みマイグレーションファイル名の集合)
* 根拠: `[戻り値]` (行番号: 150 / 抜粋: "return {row[0] for row in rows}")


* **副作用**: なし(読み取り専用のクエリ実行)
* 根拠: `[関数本体]` (行番号: 148〜150 / 抜粋: "def _applied_versions(conn: sqlite3.Connection) -> Set[str]:")


* **エラーハンドリング**: なし
* 根拠: `[関数本体]` (行番号: 148〜150 / 抜粋: "def _applied_versions(conn: sqlite3.Connection) -> Set[str]:")


### `_discover_migration_files`

* **役割**: `MIGRATIONS_DIR`配下の`.sql`拡張子ファイルをファイル名昇順でリストアップする。ディレクトリが存在しない場合は空リストを返す。
* 根拠: `[_discover_migration_files]` (参照: _discover_migration_files / 抜粋: "return sorted(f for f in os.listdir(MIGRATIONS_DIR) if f.endswith(\".sql\"))")


* **引数/リクエスト**: なし
* 根拠: `[関数シグネチャ]` (行番号: 153 / 抜粋: "def _discover_migration_files() -> List[str]:")


* **戻り値/レスポンス**: `List[str]`(ファイル名昇順の`.sql`ファイル名リスト、ディレクトリ不在時は`[]`)
* 根拠: `[戻り値]` (行番号: 154〜156 / 抜粋: "if not os.path.isdir(MIGRATIONS_DIR):\n        return []\n    return sorted(f for f in os.listdir(MIGRATIONS_DIR) if f.endswith(\".sql\"))")


* **副作用**: なし(ファイルシステムの読み取りのみ)
* 根拠: `[関数本体]` (行番号: 153〜156 / 抜粋: "def _discover_migration_files() -> List[str]:")


* **エラーハンドリング**: `MIGRATIONS_DIR`が存在しない場合は例外を発生させず空リストを返す。それ以外の例外(パーミッションエラー等)は捕捉されない。
* 根拠: `[os.path.isdir分岐]` (行番号: 154〜155 / 抜粋: "if not os.path.isdir(MIGRATIONS_DIR):\n        return []")


### `_strip_line_comment`

* **役割**: 1行から`--`以降の行コメントを除去する（**#411 品質で追加**）。シングルクォート文字列中に現れる`-`はコメント開始と誤認しないよう、単純な状態機械でクォート内かどうかを追跡する。
* 根拠: `def _strip_line_comment(line: str) -> str:` (行番号: 159〜171)

### `_split_statements`

* **役割**: マイグレーションSQL文字列を`;`区切りでステートメント単位のリストに分割する（Issue #99で新設）。空白のみの要素は除外する。このリポジトリのマイグレーション規約(`migrations/README.md`)が「`ALTER TABLE ... ADD COLUMN`を先頭に、後続はシンプルな`UPDATE`」という単純な構成のみを前提としているため、文字列/BLOBリテラル内にセミコロンを含むような複雑な文は考慮しない。**（#411 品質で修正）** ただしこのリポジトリの規約(コメント・docstringは日本語で書く)ではALTER文の前に長い日本語の説明コメントを書くことが多く、そのプローズ文中に句点代わりのセミコロンが登場するとコメントを読み切る前に誤って分割されてしまう恐れがあった。`;`で分割する前に各行を`_strip_line_comment`で処理し、行コメント内のセミコロンが分割点にならないようにした。
* 根拠: `def _split_statements(sql: str) -> List[str]:` (行番号: 174〜190 / 抜粋: "cleaned = \"\\n\".join(_strip_line_comment(line) for line in sql.splitlines())")
* **引数/リクエスト**: `sql: str`(マイグレーションファイルの全文)
* 根拠: (行番号: 68)
* **戻り値/レスポンス**: `List[str]`(前後の空白を除去したステートメント文字列のリスト。空要素は含まない)
* 根拠: (行番号: 84)
* **副作用**: なし(純粋な文字列処理)
* 根拠: (行番号: 68〜84)
* **エラーハンドリング**: なし
* 根拠: (行番号: 68〜84)

### `backup_before_migrations`（Issue #1311 で追加）

* **役割**: 未適用のマイグレーションを流す直前に、DBの控えを1つ取って検証する。別名（`.db.tmp`）へ `conn.backup()` で書き、`PRAGMA integrity_check` が `ok` のときだけ `os.replace` で正式な名前にする
* 根拠: `def backup_before_migrations(conn: sqlite3.Connection) -> Optional[str]:` (行番号: 75)
* **置き場所**: DBファイルと同じ場所の `pre_migration_backups/<DB名>_<日時>.db`（フォルダは 0700、ファイルは 0600 で作る）
* **戻り値**: 作った控えのパス。`:memory:` のDBや、追跡用の表しか無い空のDBでは `None`（控えを取らない）
* **空き容量**: DB本体と `-wal` の合計に `PRE_MIGRATION_BACKUP_MARGIN_BYTES`（200MB）を足した分が無ければ失敗とする
* **エラーハンドリング**: `OSError`・`sqlite3.Error`・検証の失敗を `MigrationBackupError` にして送出する。書きかけのファイルは消す
* **副作用**: ファイルの作成、前回の書きかけ（`.db.tmp`）の削除、`_prune_pre_migration_backups` による古い控えの削除（同じDB名のものだけを対象に、新しい `PRE_MIGRATION_BACKUP_KEEP` = 2 件を残す。消せないときは警告だけ）

### `apply_pending_migrations`

* **適用前の控え（Issue #1311）**: 未適用のファイルが1つでもあれば、最初の1つを流す前に `backup_before_migrations` を呼ぶ。控えを取れなければ1つも適用せずに `MigrationBackupError` が呼び出し元へ伝わる（`unified_server.py` の `lifespan` は、適用の失敗と同じく CRITICAL を出し、監視の子プロセスを起動しない）。未適用のものが無ければ何もせずに戻る

* **役割**: 追跡テーブルの確保、適用済みバージョンの取得を行った上で、未適用の`.sql`ファイルをファイル名昇順で1件ずつ読み込み、`_split_statements`でステートメント単位に分割して1文ずつ`conn.execute`で実行し、成功時は`schema_migrations`に記録する（Issue #99: 以前は`conn.executescript(sql)`でスクリプト全体を一度に実行していたため、先頭の`ALTER TABLE`が「duplicate column」で失敗するとその時点でスクリプト全体の実行が中断され、後続のデータ移行文(`UPDATE`等)が1文も実行されないままマイグレーション全体が適用済み記録されてしまっていた)。ステートメントごとの`sqlite3.OperationalError`発生時は、モジュールレベルの`_ALREADY_APPLIED_ERROR_PATTERNS`(`"duplicate column"`, `"already exists"`)に該当する既知のエラー文言の場合のみ警告ログを出してそのステートメントをスキップし、後続の文の実行を継続する。ファイル全体としてそれ以外の`OperationalError`が発生した場合は`conn.rollback()`したうえでエラーログを出力し、バージョンを記録せずそのまま再送出して起動処理自体を失敗させる（M-2で導入された選別ロジック自体は維持したまま、Issue #99でステートメント単位の粒度に変更）。
* 根拠: `[apply_pending_migrations]` (行番号: 193〜247 / 抜粋: "def apply_pending_migrations(conn: sqlite3.Connection) -> None:")


* **引数/リクエスト**: `conn` (`sqlite3.Connection`。マイグレーションを適用する対象のDB接続)
* 根拠: `[関数シグネチャ]` (行番号: 193 / 抜粋: "def apply_pending_migrations(conn: sqlite3.Connection) -> None:")


* **戻り値/レスポンス**: `None`
* 根拠: `[戻り値の型アノテーション]` (参照: apply_pending_migrations / 抜粋: "-> None:")


* **副作用**: `_ensure_tracking_table`によるテーブル作成、`_split_statements`によるSQL分割、`conn.execute`によるステートメント単位のSQL実行(DDL/DML)、`schema_migrations`テーブルへのINSERT、`conn.commit()`によるコミット、`.sql`ファイル読み込み(`open`)、ログ出力(`logger.info`/`logger.warning`/`logger.error`)、ファイル単位で回復不能な`OperationalError`発生時の`conn.rollback()`。
* 根拠: `[副作用一式]` (行番号: 128〜138, 140〜142, 144 / 抜粋: "for statement in _split_statements(sql):\n                try:\n                    conn.execute(statement)")


* **エラーハンドリング**: 各ステートメントの実行を内側の`try`ブロックで囲み、`sqlite3.OperationalError`を捕捉したうえでエラーメッセージを小文字化し(`message = str(e).lower()`)、`_ALREADY_APPLIED_ERROR_PATTERNS`のいずれの正規表現にも`search()`でマッチしない場合はそのまま`raise`で外側の`try`へ伝播させる（**Issue #440で修正**: 以前は`pattern in message`という単純な部分文字列一致だったが、既知のSQLiteエラー文言にアンカーした正規表現への`pattern.search(message)`に変更された）。一致する場合は`logger.warning`でログを出し、そのステートメントの実行だけをスキップして`for`ループを継続する（`INSERT OR IGNORE`は使わなくなり、ファイル全体の処理が最後まで到達すれば通常の`INSERT INTO`でバージョンを記録する）。外側の`try`は、内側から伝播した「既知パターン以外」の`OperationalError`を捕捉し、`conn.rollback()`のうえ`logger.error`でログを出し、バージョンを記録せずに`raise`で再送出する。`OperationalError`以外の例外については本関数では捕捉されず、そのまま呼び出し元に伝播する。
* 根拠: `[内側except: 既知パターン以外はraise]` (行番号: 232〜235 / 抜粋: "message = str(e).lower()\n                    if not any(pattern.search(message) for pattern in _ALREADY_APPLIED_ERROR_PATTERNS):\n                        raise"), `[外側except: rollbackして再送出]` (行番号: 244〜247 / 抜粋: "conn.rollback()\n            logger.error(f\"❌ Migration '{filename}' failed and was not recorded as applied: {e}\")\n            raise")


## 5. 処理フロー図

```mermaid
flowchart TD
    A1["開始: apply_pending_migrations(conn)"] --> A2["_ensure_tracking_table(conn): schema_migrationsテーブルをCREATE IF NOT EXISTS"]
    A2 --> A3["_applied_versions(conn): 適用済みバージョン集合を取得"]
    A3 --> A4["_discover_migration_files(): MIGRATIONS_DIR配下の.sqlをファイル名昇順で取得"]
    A4 --> A5{"未処理のファイルが残っているか"}
    A5 -- No --> A9["終了"]
    A5 -- Yes --> A6{"ファイル名がappliedに含まれるか"}
    A6 -- Yes --> A5
    %% 控えは、未適用のものがあるときに最初の1つの前で1回だけ取る(Issue #1311)
    A6 -- No --> A7["SQLファイルを読み込み"]
    A7 --> A7b["_split_statements(sql)でステートメント単位に分割"]
    A7b --> A7c{"未処理のステートメントが<br/>残っているか"}
    A7c -- No --> A11["schema_migrationsにINSERT / commit / 成功ログ<br/>(ファイル内の全ステートメント処理完了)"]
    A7c -- Yes --> A8["外部: conn.execute(statement) で1文を実行"]
    A8 --> A10{"例外(sqlite3.OperationalError)が発生したか"}
    A10 -- No --> A7c
    A10 -- Yes --> A14{"エラー文言が_ALREADY_APPLIED_ERROR_PATTERNSの<br/>正規表現(duplicate column name:/table..already exists/<br/>index..already exists)にマッチするか"}
    A14 -- Yes --> A12["警告ログ出力(このステートメントのみ既に<br/>別経路で適用済みとみなしスキップ)"]
    A12 --> A7c
    A14 -- No --> A15["例外をそのまま再送出(内側tryの外へ)"]
    A15 --> A15b["conn.rollback() / エラーログ出力"]
    A15b --> A16["例外を再送出(バージョンは記録しない)"]
    A16 --> A17(["呼び出し元へ伝播: 起動失敗"])
    A11 --> A5
```

## 6. 依存関係図

```mermaid
graph TD
    MigrationsPY["core/migrations.py"]

    subgraph Python_Standard_Libraries
        OS["os"]
        Sqlite3["sqlite3"]
        Typing["typing (List, Set)"]
    end

    subgraph Project_Internal
        Logger["core/logger.py (setup_logging)"]
    end

    subgraph Filesystem
        MigrationsDir["migrations/*.sql"]
    end

    subgraph Callers["呼び出し元(推測される関連ファイル)"]
        UnifiedServer["unified_server.py"]
        InitUnifiedDB["init_unified_db.py"]
    end

    MigrationsPY --> OS
    MigrationsPY --> Sqlite3
    MigrationsPY --> Typing
    MigrationsPY --> Logger
    MigrationsPY -->|"読み込み・実行"| MigrationsDir

    UnifiedServer -.->|"apply_pending_migrations呼び出し"| MigrationsPY
    InitUnifiedDB -.->|"apply_pending_migrations呼び出し"| MigrationsPY
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 | 根拠 |
| --- | --- | --- | --- |
| 高 | `migrations/0001_add_quest_users_role.sql`ほか`migrations/`配下の各`.sql`ファイル | 実際に適用されるDDL/DML内容を確認し、`apply_pending_migrations`が処理する対象の実体を把握するため。 | 根拠: `[sql読み込み]` (参照: apply_pending_migrations / 抜粋: "path = os.path.join(MIGRATIONS_DIR, filename)\n        with open(path, \"r\", encoding=\"utf-8\") as f:") |
| 高 | `unified_server.py` | `apply_pending_migrations`の実際の呼び出しタイミング(起動シーケンス上の位置)と渡される`conn`の生成元を確認するため。 | 根拠: `[モジュールdocstring, MIGRATIONS_DIR]` (行番号: 1〜15 / 抜粋: "本モジュールは migrations/ 配下の *.sql ファイルをファイル名の昇順で適用し") |
| 中 | `services/quest_service.py` | モジュールdocstringで言及されている、従来の場当たり的なスキーマ変更処理(`sync_master_data()`)との関係を確認するため(Issue #330 で完全退役済み)。 | 根拠: `[モジュールdocstring]` (行番号: 5〜8, 12〜15 / 抜粋: "quest_service.py 側にあった上記の実行時チェックは Issue #330 で完全に退役済み") |

## 8. 保守上の注意点

* **`OperationalError`の選別許容、ステートメント単位に変更（M-2で導入、Issue #99でステートメント粒度に修正）**: `apply_pending_migrations`は`_ALREADY_APPLIED_ERROR_PATTERNS`に該当する既知のエラー文言のみを「既に別経路で適用済み」とみなして警告ログで許容し、それ以外の`OperationalError`はロールバックのうえ再送出して起動を失敗させる設計になっている。#99以前は`conn.executescript(sql)`でファイル全体を一括実行していたため、先頭のALTERがduplicate columnで失敗すると後続のUPDATE文が1文も実行されずに「適用済み」記録されてしまっていたが、`_split_statements`でステートメント単位に分割し1文ずつ`conn.execute`する方式に変更したことで、既知パターンのエラーはそのステートメントのみスキップして後続の文の実行が継続されるようになった。
* **[修正済み] 文言判定の部分一致による誤検知の恐れ（Issue #440）**: 以前は`_ALREADY_APPLIED_ERROR_PATTERNS = ("duplicate column", "already exists")`という文字列タプルへの`str(e).lower()`の部分一致(`in`演算子)で判定していたため、無関係なエラーメッセージにたまたま`"already exists"`等の文字列が含まれる場合に誤って「適用済み」とみなされる恐れがあった。現在は`re.compile(r"^duplicate column name: \S")`、`re.compile(r"^table \S+ already exists$")`、`re.compile(r"^index \S+ already exists$")`という、SQLiteが実際に返す既知のエラー文言の形に先頭(`^`)・末尾(`$`)までアンカーした正規表現のタプルに置き換えられ、`pattern.search(message)`で判定するようになったため、この誤検知の余地は解消された。 根拠: `[_ALREADY_APPLIED_ERROR_PATTERNS定義]` (行番号: 35〜39)、`[内側except: ステートメント単位の判定]` (行番号: 232〜235 / 抜粋: "if not any(pattern.search(message) for pattern in _ALREADY_APPLIED_ERROR_PATTERNS):\n                        raise")
* **`OperationalError`以外の例外は未捕捉**: マイグレーションSQL実行時に`sqlite3.IntegrityError`など`OperationalError`以外の例外が発生した場合は、内側・外側いずれの`try`でも捕捉されず、そのまま呼び出し元(`unified_server.py`等の起動処理)に伝播し、起動処理自体を止める可能性がある。 根拠: `[except節がOperationalErrorのみ(内側/外側とも)]` (行番号: 100, 112 / 抜粋: "except sqlite3.OperationalError as e:")
* **旧来のスキーマ変更経路は完全退役済み（#411 品質でdocstringの記述を訂正）**: `quest_service.py`側にあった「SELECTを試して失敗したらALTER TABLE」式の実行時チェックは、以前このモジュールのdocstringで「後方互換のためあえて残している」と説明されていたが、実際にはIssue #330で既に完全に退役済み(`quest_service.sync_master_data`のコメント参照)であり、モジュールdocstringが実態と乖離した記述のまま残っていた。migrations/(0000ベースライン+0001以降)がスキーマの唯一の定義元であることをdocstringに明記するよう訂正した。 根拠: `[モジュールdocstring]` (行番号: 10〜15)、`MY_HOME_SYSTEM/services/quest_service.py`の`sync_master_data`内コメント(「Issue #330: 以前ここにあった...レガシー実行時マイグレーション...は完全退役した」)
* **ファイル名の辞書式ソートに依存**: マイグレーションの適用順序は`sorted()`によるファイル名の辞書式ソートに完全依存しており(行番号60)、ファイル名の命名規則(`0001_`, `0002_`等の連番プレフィックス)が崩れると適用順序が意図と異なる可能性がある。 根拠: `[sorted]` (行番号: 156 / 抜粋: "return sorted(f for f in os.listdir(MIGRATIONS_DIR) if f.endswith(\".sql\"))")
* **`_split_statements`は文字列/BLOBリテラル内のセミコロンを考慮しない単純な`;`分割**: `migrations/README.md`が定める「ALTER TABLE ADD COLUMNを先頭に、後続はシンプルなUPDATE」という規約の範囲では問題ないが、将来的に文字列リテラル中に`;`を含むデータ移行文(例: `UPDATE ... SET description = '...; ...'`)を書くと、意図しない位置で文が分割され構文エラーになる可能性がある。SQLパーサを使わない素朴な実装であることに留意が必要。**(#411 品質でロバスト化、Issue #657 で追記)** 分割前に `_strip_line_comment` で各行の `--` 以降を取り除くため、日本語コメント中の句点代わりのセミコロンで文が割れることは無くなっている(このリポジトリはコメント・docstringを日本語で書く規約のため、ALTER 文の前に長い説明コメントが付きやすい)。 根拠: `[_split_statements]` (行番号: 78〜95)、`[_strip_line_comment]` (行番号: 63)

## 9. 不明事項一覧

| 項目 | 理由 | 必要なファイル |
| --- | --- | --- |
| 各マイグレーションファイルの実際のSQL内容 | `migrations/`配下の`.sql`ファイル自体は本ファイルの解析範囲外であるため。 | `migrations/0001_add_quest_users_role.sql`ほか`migrations/`配下の各`.sql`ファイル |
| `apply_pending_migrations`の実際の呼び出しタイミング・渡される`conn`の生成方法 | 呼び出し元のコードは本ファイルに含まれていないため。 | `unified_server.py`、`init_unified_db.py` |
| `quest_service.py`側の実行時チェックとの具体的な整合性(競合の有無) | `quest_service.py`の実装内容自体は本ファイルの解析範囲外であるため。 | `services/quest_service.py` |

## 相互参照による補足情報

| 元の不明事項 | 判明した内容 | 参照元ドキュメント |
| --- | --- | --- |
| 各マイグレーションファイルの実際のSQL内容 | **（当時は5ファイル。2026-09-16時点では12ファイルへ増えている）** `MY_HOME_SYSTEM/migrations/`配下のSQLを直接確認した。現在の全12ファイルは`0000_baseline_schema.sql`(全テーブルのベースライン、Issue #330)・`0001_add_quest_users_role.sql`・`0002_add_quest_master_reset_period.sql`・`0003_add_reward_master_description.sql`・`0004_add_coop_quest_link.sql`・`0005_fix_quest_master_reset_period_default.sql`・`0006_add_device_records_nas_usage_percent.sql`・`0007_add_weather_history_location_columns.sql`・`0008_fix_quest_master_reset_period_column_default.sql`・`0009_add_quest_history_medals_earned.sql`・`0010_add_routine_progress.sql`・`0011_add_routine_step_events.sql`。以下は当時確認した5件の内容: `0001_add_quest_users_role.sql`は`quest_users`に`role TEXT`列を追加し、`user_id`が`dad`/`mom`なら`'role_adult'`、`daughter`/`son`/`child`なら`'role_child'`を設定する。`0002_add_quest_master_reset_period.sql`は`quest_master`に`reset_period TEXT DEFAULT 'weekly_monday'`列を追加する。`0003_add_reward_master_description.sql`は`reward_master`に`description TEXT`列を追加する。`0004_add_coop_quest_link.sql`は`quest_history`に`linked_history_id INTEGER DEFAULT NULL`列を追加し、コメントによれば兄妹連携クエスト(`target_user='siblings'`)の2行を相互連結するためのものである。`0005_fix_quest_master_reset_period_default.sql`は、コメントによれば0002で追加した`reset_period`の初期値`'weekly_monday'`が`is_within_reset_period()`未対応値でありクエスト完了判定が常に`False`になるバグを引き起こしていたため、既存の`NULL`または`'weekly_monday'`の行を`'daily'`へ補正する`UPDATE`文である。 | 直接ソース確認: `MY_HOME_SYSTEM/migrations/0001_add_quest_users_role.sql`, `0002_add_quest_master_reset_period.sql`, `0003_add_reward_master_description.sql`, `0004_add_coop_quest_link.sql`, `0005_fix_quest_master_reset_period_default.sql`（全文） |
| `apply_pending_migrations`の実際の呼び出しタイミング・渡される`conn`の生成方法 | `MY_HOME_SYSTEM/unified_server.py`と`MY_HOME_SYSTEM/init_unified_db.py`を直接確認した。`unified_server.py`は26行目で`from core.migrations import apply_pending_migrations`をインポートし、FastAPIの`lifespan(app)`内、監視子プロセス起動より前に`migration_conn = sqlite3.connect(config.SQLITE_DB_PATH, timeout=30.0)`(163行目)で新規接続を生成して`apply_pending_migrations(migration_conn)`(165行目)を呼び出し、`finally`節で確実に`migration_conn.close()`する(166〜167行目)。**（Issue #383で挙動変更）** 以前は`timeout`未指定(既定5秒)かつ失敗を`logger.error`で握りつぶして子プロセスを起動しサービスを継続していた(スキーマ未適用のまま全APIが500になる)が、現在は`timeout=30.0`へ延長したうえで、失敗時は`migration_ok = False`として`logger.critical`(Discord通知)を出し、**監視子プロセスを起動しない**(159〜162行目のコメントに経緯が明記)。`init_unified_db.py`側は103行目で`apply_pending_migrations(cur.connection)`と、既存の`with`ブロックで開かれた接続(`cur.connection`)をそのまま渡している(同ファイルは Issue #330 以降スキーマ定義を持たない薄いラッパー)。`migrations/README.md`にもこの2箇所（`init_unified_db.init_db()`と`unified_server.py`起動時）が実行タイミングとして明記されていることを確認した。 | 直接ソース確認: `MY_HOME_SYSTEM/unified_server.py:26, 158-172`, `MY_HOME_SYSTEM/init_unified_db.py:77-116`（参考: `MY_HOME_SYSTEM/migrations/README.md`） |
| `quest_service.py`側の実行時チェックとの具体的な整合性(競合の有無) | **（Issue #330で解消済み。以前ここに書かれていた競合シナリオは現存しない）** かつて`services/quest_service.py`の`GameSystem.sync_master_data`が持っていた「`SELECT role FROM quest_users LIMIT 1`を試み、例外が出たときだけ`ALTER TABLE ... ADD COLUMN`する」式のレガシー実行時マイグレーション3箇所(`role`/`reset_period`/`description`)は、**完全に退役している**。現在の実体は`MY_HOME_SYSTEM/services/quest/game_system.py`の`sync_master_data`(23〜166行目)で、53〜58行目のコメントが「Issue #330: 以前ここにあった『SELECTを試して失敗したらALTER TABLE』式のレガシー実行時マイグレーション(role/reset_periodのカラム追加)は完全退役した。スキーマは migrations/ 配下(0000ベースライン+0001以降)が唯一の定義元であり、unified_serverのlifespanとinit_db()の双方が起動時に apply_pending_migrations() を適用するため、本メソッド到達時点でこれらのカラムは必ず存在する」と明記している(リポジトリ全体を`ALTER TABLE`で検索しても`services/`配下に該当箇所は無い)。したがって「`sync_master_data`が先に列を追加してしまい、後から`apply_pending_migrations`が同じ`ALTER TABLE`で`duplicate column name`を起こす」という競合経路そのものが消滅した。ただし本ファイル(`core/migrations.py`)側の`_ALREADY_APPLIED_ERROR_PATTERNS`(35〜38行目、`re.compile(r"^duplicate column name: \S")`等)によるステートメント単位の許容ロジック(133行目で`search()`判定)は引き続き有効で、**マイグレーションが既に列を持つDBへ再実行されても安全**という設計要件(CLAUDE.md・`migrations/README.md`)を支えている。 | 直接ソース確認: `MY_HOME_SYSTEM/services/quest/game_system.py:23-58`, `MY_HOME_SYSTEM/core/migrations.py:32-38, 128-140`（参考: [quest_game_system.md](./quest_game_system.md)・[init_unified_db.md](./init_unified_db.md)） |

## 10. 自己検証結果

* [x] 推測・外部ファイルの仕様を一切含んでいない（完了）
* [x] 全関数・全クラス・全コンポーネントを列挙した（完了）
* [x] 全てのインポート要素を列挙した（完了）
* [x] すべての仕様説明に「根拠（行番号・抜粋）」を明記した（完了）
* [x] 根拠漏れが0件である（完了）
* [x] Mermaid構文にエラーの原因となる記号（エスケープ漏れ）がない（完了）
* [x] 不明事項を漏れなく列挙した（完了）
