## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | core/config_validation.py |
| 解析基準コミット | Issue #1323 での新規作成時点(2027-01-01) |
| 言語 | Python |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [post_boot_health_check.md](./post_boot_health_check.md) - 呼び出し元。結果を起動レポート(Discord)の「Config」の行に載せる
* [config.md](./config.md) - 検査する設定の定義元
* [security_posture.md](./security_posture.md) - 未設定のせいで保護が無効になっている設定を見る側

## 2. ファイルの概要

`config.py` は読めない値を既定値に置き換えて動き続けるため、`.env` の書き間違いに気づくのが遅れる。このモジュールは「書いてあるのに効いていない・危ない値」と「組の片方だけが書かれた設定」を列挙する。ログも通知も出さず、起動も止めない。**どこにも書かれていない設定は報告しない**（意図して使っていない設定を毎回警告しないため）。

## 3. 外部依存関係

| 名称 | 種類 | 用途 |
| --- | --- | --- |
| `math` / `os` / `dataclasses` / `typing` / `urllib.parse` | 標準ライブラリ | 数値・パス・URL の判定と型 |
| `config` | 内部モジュール | `QUEST_DIST_DIR` の既定値を見るため（`_default_config` として import） |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `ConfigFinding`

* **役割**: おかしな設定1件（`key` と `problem`）。`problem` に設定の値は入れない
* 根拠: `class ConfigFinding:` (行番号: 28)

### `check_config`

* **役割**: おかしな設定を列挙する
* 根拠: `def check_config(env: Mapping[str, str] | None = None, cfg: Any = None) -> list[ConfigFinding]:` (行番号: 119)
* **引数**: `env`（既定は `os.environ`）、`cfg`（既定は `config`）
* **見るもの**:

| 表・設定 | 報告する条件 |
| --- | --- |
| `INT_MINIMUMS` | 整数として読めない、または最小値を下回る（保持日数は 1 以上） |
| `FLOAT_RANGES` | 数値として読めない（`nan`・`inf` を含む）、または範囲の外 |
| `BOOL_KEYS` | `true` / `false` 以外が書いてある |
| `URL_KEYS` | `http(s)://<ホスト名>` の形でない |
| `REQUIRED_TOGETHER` | 組のうち一部だけが書いてある |
| `HEALTH_WATCH_INVESTIGATE_HOOK` | 書いてあるファイルが無いか、実行できない |
| `QUEST_DIST_DIR` | `index.html` が無い |

* **副作用**: なし（ファイルの有無を見るだけ）
* **エラーハンドリング**: 値の変換の失敗は「読めない」という結果にする

## 5. 保守上の注意点

* `config.py` に数値・真偽の設定を足したら、ここの表にも足す。`tests/test_config_validation.py` が両者の一致を確かめる。
* `BOOL_KEYS` には、家族の脱出ゲームのフラグ `ESCAPE_GAME_ENABLED`(既定 false)も含む。
