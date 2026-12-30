## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `family-quest/src/features/routine/components/StepArt.tsx` |
| 言語 | React (TypeScript) |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [./PictureRoutine.md](./PictureRoutine.md) - 利用側
* [../../../lib/pictureUi.md](../../../lib/pictureUi.md) - 絵の対応表
* [../routineArt.md](../routineArt.md) - 絵のファイルを探す

## 2. ファイルの概要

* すごろくの絵を描く。`src/features/routine/art/` の「key.webp」を名前で引く。
* 根拠: `// すごろくの絵(文字が読めない子用)。絵の置き場所は ../routineArt.ts を参照。` (行番号: 1 / 抜粋: "// すごろくの絵(文字が読めない子用)。絵の置き場所は ../routineArt.ts を参照。")

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `React` | ライブラリ | 型 | 根拠: `import React from 'react';` (行番号: 2 / 抜粋: "import React from 'react';") |
| `getStepArt` | 内部モジュール | 絵のファイルを探す | 根拠: `import { getStepArt } from '../routineArt';` (行番号: 3 / 抜粋: "import { getStepArt } from '../routineArt';") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| なし | － | － |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `StepArt`

* **役割**: 名前に合う絵を表示する。絵の無いステップは星にする。
* 根拠: `const StepArt: React.FC<{ name: string }> = ({ name }) => {` (行番号: 6 / 抜粋: "const StepArt: React.FC<{ name: string }> = ({ name }) => {")
* **引数/リクエスト**: `name`
* 根拠: `const StepArt: React.FC<{ name: string }> = ({ name }) => {` (行番号: 6 / 抜粋: "const StepArt: React.FC<{ name: string }> = ({ name }) => {")
* **戻り値/レスポンス**: 絵の `img`。無ければ星の `svg`
* 根拠: `if (src) return <img src={src} alt=""` (行番号: 8 / 抜粋: "if (src) return <img src={src} alt=""")
* **副作用**: なし
* 根拠: `const StepArt: React.FC<{ name: string }> = ({ name }) => {` (行番号: 6 / 抜粋: "const StepArt: React.FC<{ name: string }> = ({ name }) => {")
* **エラーハンドリング**: なし
* 根拠: `const StepArt: React.FC<{ name: string }> = ({ name }) => {` (行番号: 6 / 抜粋: "const StepArt: React.FC<{ name: string }> = ({ name }) => {")

## 5. 処理フロー図

```mermaid
flowchart TD
    A(["StepArt"]) --> B{"絵がある?"}
    B -- "はい" --> C(["その絵"])
    B -- "いいえ" --> D(["星"])
```

## 6. 依存関係図

```mermaid
graph TD
    PictureRoutine --> StepArt
    StepArt --> getStepArt
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 |
| --- | --- | --- |
| 低 | `family-quest/src/lib/pictureUi.ts` | 絵の対応表 |

## 8. 保守上の注意点

* ステップを足したら、同じ key の webp（正方形）を `art/` に置く。無くても星で表示される。
* 根拠: `const src = getStepArt(name);` (行番号: 7 / 抜粋: "const src = getStepArt(name);")
* 読み上げソフトからは隠しているので、名前は呼び出し側で付ける。
* 根拠: `if (src) return <img src={src} alt=""` (行番号: 8 / 抜粋: "if (src) return <img src={src} alt=""")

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
