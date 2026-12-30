## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `family-quest/src/lib/gearStorage.ts` |
| 言語 | TypeScript |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [../features/gear/components/GearLauncher.md](../features/gear/components/GearLauncher.md) - 利用側

## 2. ファイルの概要

* 遊びのアプリ（歯車・ぬいぐるみ）が localStorage に残す記録から、今日の残り時間だけを読む。書き込みはしない。
* 根拠: `// 入口のカードに出す「きょうの残り時間」だけを読む。書き込みはアプリ側だけが行う。` (行番号: 2 / 抜粋: "// 入口のカードに出す「きょうの残り時間」だけを読む。書き込みはアプリ側だけが行う。")

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| なし | － | － | － |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `localStorage` の記録 | `public/gear/index.html`・`public/nui/index.html` が書くため | 根拠: `window.localStorage.getItem(`${saveKeyPrefix}${userId}`)` (行番号: 8 / 抜粋: "window.localStorage.getItem(`${saveKeyPrefix}${userId}`)") |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `readGearSecondsLeft`

* **役割**: その人が今日あと何秒遊べるかを返す。
* 根拠: `export function readGearSecondsLeft(` (行番号: 6 / 抜粋: "export function readGearSecondsLeft(")
* **引数/リクエスト**: `saveKeyPrefix`（アプリごとのキーの頭）、`userId`、`date`、`dailyLimitSeconds`
* 根拠: `export function readGearSecondsLeft(` (行番号: 6 / 抜粋: "export function readGearSecondsLeft(")
* **戻り値/レスポンス**: 残り秒数（0以上）。記録が無い・前の日のものなら `dailyLimitSeconds`
* 根拠: `return Math.max(0, dailyLimitSeconds + extended - played);` (行番号: 13 / 抜粋: "return Math.max(0, dailyLimitSeconds + extended - played);")
* **副作用**: なし
* 根拠: `export function readGearSecondsLeft(` (行番号: 6 / 抜粋: "export function readGearSecondsLeft(")
* **エラーハンドリング**: 読み取り・解析の失敗時は `dailyLimitSeconds` を返す
* 根拠: `} catch {` (行番号: 14 / 抜粋: "} catch {")

## 5. 処理フロー図

```mermaid
flowchart TD
    A(["readGearSecondsLeft"]) --> B{"今日の記録がある?"}
    B -- "ない" --> C(["1日分を返す"])
    B -- "ある" --> D(["上限と延長から遊んだ分を引く"])
```

## 6. 依存関係図

```mermaid
graph TD
    readGearSecondsLeft --> localStorage
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 |
| --- | --- | --- |
| 高 | `family-quest/public/gear/index.html` | 記録を書く側 |

## 8. 保守上の注意点

* キーの形と `d`/`ps`/`ex` の意味は各アプリ側と揃える必要がある。
* 根拠: `// キーの形(lib/playApp.ts)と d/ps/ex の意味は、各アプリの KEY・load() と揃えること。` (行番号: 3 / 抜粋: "// キーの形(lib/playApp.ts)と d/ps/ex の意味は、各アプリの KEY・load() と揃えること。")

## 9. 不明事項一覧

| 項目 | 理由 | 必要なファイル |
| --- | --- | --- |
| なし | － | － |

## 10. 自己検証結果

* [x] 推測・外部ファイルの仕様を一切含んでいない
* [x] 全関数・全クラス・全コンポーネントを列挙した
* [x] 全てのインポート要素を列挙した
* [x] すべての仕様説明に「根拠（行番号・抜粋）」を明記した
* [x] 根拠漏れが0件である
* [x] Mermaid構文にエラーの原因となる記号（エスケープ漏れ）がない
* [x] 不明事項を漏れなく列挙した
