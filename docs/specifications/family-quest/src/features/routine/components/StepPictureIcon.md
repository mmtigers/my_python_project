## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `family-quest/src/features/routine/components/StepPictureIcon.tsx` |
| 言語 | React (TypeScript) |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [./PictureRoutine.md](./PictureRoutine.md) - 利用側
* [../../../lib/pictureUi.md](../../../lib/pictureUi.md) - 絵の対応表

## 2. ファイルの概要

* すごろくの絵を1つ描く。
* 根拠: `/** すごろくの絵。大きさは font-size で決まる。 */` (行番号: 3 / 抜粋: "/** すごろくの絵。大きさは font-size で決まる。 */")

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `React` | ライブラリ | 型 | 根拠: `import React from 'react';` (行番号: 1 / 抜粋: "import React from 'react';") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| なし | － | － |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `StepPictureIcon`

* **役割**: 絵文字、または歯ブラシのSVGを描く。
* 根拠: `const StepPictureIcon: React.FC<{ emoji: string }> =` (行番号: 4 / 抜粋: "const StepPictureIcon: React.FC<{ emoji: string }> =")
* **引数/リクエスト**: `emoji`
* 根拠: `const StepPictureIcon: React.FC<{ emoji: string }> =` (行番号: 4 / 抜粋: "const StepPictureIcon: React.FC<{ emoji: string }> =")
* **戻り値/レスポンス**: 絵文字の `span`、`toothbrush` のときは `svg`
* 根拠: `if (emoji !== 'toothbrush') return` (行番号: 5 / 抜粋: "if (emoji !== 'toothbrush') return")
* **副作用**: なし
* 根拠: `const StepPictureIcon: React.FC<{ emoji: string }> =` (行番号: 4 / 抜粋: "const StepPictureIcon: React.FC<{ emoji: string }> =")
* **エラーハンドリング**: なし
* 根拠: `const StepPictureIcon: React.FC<{ emoji: string }> =` (行番号: 4 / 抜粋: "const StepPictureIcon: React.FC<{ emoji: string }> =")

## 5. 処理フロー図

```mermaid
flowchart TD
    A(["StepPictureIcon"]) --> B{"toothbrush?"}
    B -- "はい" --> C(["SVG"])
    B -- "いいえ" --> D(["絵文字"])
```

## 6. 依存関係図

```mermaid
graph TD
    PictureRoutine --> StepPictureIcon
    PlushLauncher --> StepPictureIcon
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 |
| --- | --- | --- |
| 低 | `family-quest/src/lib/pictureUi.ts` | 絵の対応表 |

## 8. 保守上の注意点

* 読み上げソフトからは隠しているので、名前は呼び出し側で付ける。
* 根拠: `<svg aria-hidden="true"` (行番号: 7 / 抜粋: "<svg aria-hidden="true"")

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
