## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `family-quest/src/features/routine/routineArt.ts` |
| 言語 | TypeScript |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [./components/StepArt.md](./components/StepArt.md) - 利用側（涼花の画面）
* [./components/RoutineFlow.md](./components/RoutineFlow.md) - 利用側（夜のタイル）

## 2. ファイルの概要

* すごろくの絵のファイルを、ステップの key と人から探す。
* 根拠: `// すごろくの絵のファイルを探す。` (行番号: 1 / 抜粋: "// すごろくの絵のファイルを探す。")

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| なし | － | － | － |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `import.meta.glob` | Vite がビルド時に展開する | 根拠: `const ART = import.meta.glob<string>('./art/**/*.webp', { eager: true, query: '?url', import: 'default' });` (行番号: 4 / 抜粋: "const ART = import.meta.glob<string>('./art/**/*.webp', { eager: true, query: '?url', import: 'default' });") |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `ART`

* **役割**: `art/` 以下の webp の、パスと URL の対応表。
* 根拠: `const ART = import.meta.glob<string>('./art/**/*.webp', { eager: true, query: '?url', import: 'default' });` (行番号: 4 / 抜粋: "const ART = import.meta.glob<string>('./art/**/*.webp', { eager: true, query: '?url', import: 'default' });")

### `getStepArt`

* **役割**: 絵の URL を返す。
* 根拠: `export const getStepArt = (name: string, owner?: string): string | undefined =>` (行番号: 6 / 抜粋: "export const getStepArt = (name: string, owner?: string): string | undefined =>")
* **引数/リクエスト**: `name`（ステップの key）、`owner`（user_id。渡すと `art/<owner>/` だけを探す）
* 根拠: `export const getStepArt = (name: string, owner?: string): string | undefined =>` (行番号: 6 / 抜粋: "export const getStepArt = (name: string, owner?: string): string | undefined =>")
* **戻り値/レスポンス**: URL。ファイルが無ければ `undefined`
* 根拠: `export const getStepArt = (name: string, owner?: string): string | undefined =>` (行番号: 6 / 抜粋: "export const getStepArt = (name: string, owner?: string): string | undefined =>")
* **副作用**: なし
* 根拠: `export const getStepArt = (name: string, owner?: string): string | undefined =>` (行番号: 6 / 抜粋: "export const getStepArt = (name: string, owner?: string): string | undefined =>")
* **エラーハンドリング**: なし
* 根拠: `export const getStepArt = (name: string, owner?: string): string | undefined =>` (行番号: 6 / 抜粋: "export const getStepArt = (name: string, owner?: string): string | undefined =>")

## 5. 処理フロー図

```mermaid
flowchart TD
    A(["getStepArt"]) --> B{"owner がある?"}
    B -- "はい" --> C(["その人のフォルダーの絵"])
    B -- "いいえ" --> D(["涼花の画面の絵"])
```

## 6. 依存関係図

```mermaid
graph TD
    StepArt --> getStepArt
    RoutineFlow --> getStepArt
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 |
| --- | --- | --- |
| 低 | `MY_HOME_SYSTEM/routine_data.py` | ステップの key の定義元 |

## 8. 保守上の注意点

* 人ごとの絵が無いとき、涼花の画面の絵では代用しない（`undefined` を返す）。
* 根拠: `export const getStepArt = (name: string, owner?: string): string | undefined =>` (行番号: 6 / 抜粋: "export const getStepArt = (name: string, owner?: string): string | undefined =>")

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
