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

## 2. ファイルの概要

* すごろくの絵を描く。女の子がその動作をしているところを、1枚 200x200 のSVGで持つ。
* 根拠: `// すごろくの絵(文字が読めない子用)。女の子がその動作をしているところを、1枚 200x200 で描く。` (行番号: 1 / 抜粋: "// すごろくの絵(文字が読めない子用)。女の子がその動作をしているところを、1枚 200x200 で描く。")

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `React` | ライブラリ | 型 | 根拠: `import React from 'react';` (行番号: 2 / 抜粋: "import React from 'react';") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| なし | － | － |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `Face`

* **役割**: 女の子の顔。口の形と、目を閉じるかを変えられる。
* 根拠: `const Face: React.FC` (行番号: 13 / 抜粋: "const Face: React.FC")
* **引数/リクエスト**: `x`・`y`・`size`・`mouth`・`closed`
* 根拠: `const Face: React.FC` (行番号: 13 / 抜粋: "const Face: React.FC")
* **戻り値/レスポンス**: SVGの要素
* 根拠: `const Face: React.FC` (行番号: 13 / 抜粋: "const Face: React.FC")
* **副作用**: なし
* 根拠: `const Face: React.FC` (行番号: 13 / 抜粋: "const Face: React.FC")
* **エラーハンドリング**: なし
* 根拠: `const Face: React.FC` (行番号: 13 / 抜粋: "const Face: React.FC")

### `G`

* **役割**: 子の図形に、共通の輪郭線を付ける。
* 根拠: `const G: React.FC` (行番号: 49 / 抜粋: "const G: React.FC")
* **引数/リクエスト**: `w`（線の太さ）・子要素
* 根拠: `const G: React.FC` (行番号: 49 / 抜粋: "const G: React.FC")
* **戻り値/レスポンス**: SVGの要素
* 根拠: `const G: React.FC` (行番号: 49 / 抜粋: "const G: React.FC")
* **副作用**: なし
* 根拠: `const G: React.FC` (行番号: 49 / 抜粋: "const G: React.FC")
* **エラーハンドリング**: なし
* 根拠: `const G: React.FC` (行番号: 49 / 抜粋: "const G: React.FC")

### `Day`

* **役割**: 昼の背景。
* 根拠: `const Day =` (行番号: 52 / 抜粋: "const Day =")
* **引数/リクエスト**: なし
* 根拠: `const Day =` (行番号: 52 / 抜粋: "const Day =")
* **戻り値/レスポンス**: SVGの要素
* 根拠: `const Day =` (行番号: 52 / 抜粋: "const Day =")
* **副作用**: なし
* 根拠: `const Day =` (行番号: 52 / 抜粋: "const Day =")
* **エラーハンドリング**: なし
* 根拠: `const Day =` (行番号: 52 / 抜粋: "const Day =")

### `Night`

* **役割**: 夜の背景（月と星）。
* 根拠: `const Night =` (行番号: 53 / 抜粋: "const Night =")
* **引数/リクエスト**: なし
* 根拠: `const Night =` (行番号: 53 / 抜粋: "const Night =")
* **戻り値/レスポンス**: SVGの要素
* 根拠: `const Night =` (行番号: 53 / 抜粋: "const Night =")
* **副作用**: なし
* 根拠: `const Night =` (行番号: 53 / 抜粋: "const Night =")
* **エラーハンドリング**: なし
* 根拠: `const Night =` (行番号: 53 / 抜粋: "const Night =")

### `Sun`

* **役割**: 朝の太陽。
* 根拠: `const Sun =` (行番号: 62 / 抜粋: "const Sun =")
* **引数/リクエスト**: なし
* 根拠: `const Sun =` (行番号: 62 / 抜粋: "const Sun =")
* **戻り値/レスポンス**: SVGの要素
* 根拠: `const Sun =` (行番号: 62 / 抜粋: "const Sun =")
* **副作用**: なし
* 根拠: `const Sun =` (行番号: 62 / 抜粋: "const Sun =")
* **エラーハンドリング**: なし
* 根拠: `const Sun =` (行番号: 62 / 抜粋: "const Sun =")

### `Bubbles`

* **役割**: 石けんの泡。
* 根拠: `const Bubbles: React.FC` (行番号: 68 / 抜粋: "const Bubbles: React.FC")
* **引数/リクエスト**: `at`（位置と半径の配列）
* 根拠: `const Bubbles: React.FC` (行番号: 68 / 抜粋: "const Bubbles: React.FC")
* **戻り値/レスポンス**: SVGの要素
* 根拠: `const Bubbles: React.FC` (行番号: 68 / 抜粋: "const Bubbles: React.FC")
* **副作用**: なし
* 根拠: `const Bubbles: React.FC` (行番号: 68 / 抜粋: "const Bubbles: React.FC")
* **エラーハンドリング**: なし
* 根拠: `const Bubbles: React.FC` (行番号: 68 / 抜粋: "const Bubbles: React.FC")

### `Drops`

* **役割**: 水のしずく。
* 根拠: `const Drops: React.FC` (行番号: 78 / 抜粋: "const Drops: React.FC")
* **引数/リクエスト**: `at`（位置の配列）
* 根拠: `const Drops: React.FC` (行番号: 78 / 抜粋: "const Drops: React.FC")
* **戻り値/レスポンス**: SVGの要素
* 根拠: `const Drops: React.FC` (行番号: 78 / 抜粋: "const Drops: React.FC")
* **副作用**: なし
* 根拠: `const Drops: React.FC` (行番号: 78 / 抜粋: "const Drops: React.FC")
* **エラーハンドリング**: なし
* 根拠: `const Drops: React.FC` (行番号: 78 / 抜粋: "const Drops: React.FC")

### `Hand`

* **役割**: 握った手。
* 根拠: `const Hand: React.FC` (行番号: 84 / 抜粋: "const Hand: React.FC")
* **引数/リクエスト**: `x`・`y`
* 根拠: `const Hand: React.FC` (行番号: 84 / 抜粋: "const Hand: React.FC")
* **戻り値/レスポンス**: SVGの要素
* 根拠: `const Hand: React.FC` (行番号: 84 / 抜粋: "const Hand: React.FC")
* **副作用**: なし
* 根拠: `const Hand: React.FC` (行番号: 84 / 抜粋: "const Hand: React.FC")
* **エラーハンドリング**: なし
* 根拠: `const Hand: React.FC` (行番号: 84 / 抜粋: "const Hand: React.FC")

### `Meal`

* **役割**: ごはんの絵。朝はお茶わん、夜はカレー。
* 根拠: `const Meal: React.FC` (行番号: 86 / 抜粋: "const Meal: React.FC")
* **引数/リクエスト**: `night`
* 根拠: `const Meal: React.FC` (行番号: 86 / 抜粋: "const Meal: React.FC")
* **戻り値/レスポンス**: SVGの要素
* 根拠: `const Meal: React.FC` (行番号: 86 / 抜粋: "const Meal: React.FC")
* **副作用**: なし
* 根拠: `const Meal: React.FC` (行番号: 86 / 抜粋: "const Meal: React.FC")
* **エラーハンドリング**: なし
* 根拠: `const Meal: React.FC` (行番号: 86 / 抜粋: "const Meal: React.FC")

### `Teeth`

* **役割**: 歯みがきの絵。朝と夜で背景と服が変わる。
* 根拠: `const Teeth: React.FC` (行番号: 118 / 抜粋: "const Teeth: React.FC")
* **引数/リクエスト**: `night`
* 根拠: `const Teeth: React.FC` (行番号: 118 / 抜粋: "const Teeth: React.FC")
* **戻り値/レスポンス**: SVGの要素
* 根拠: `const Teeth: React.FC` (行番号: 118 / 抜粋: "const Teeth: React.FC")
* **副作用**: なし
* 根拠: `const Teeth: React.FC` (行番号: 118 / 抜粋: "const Teeth: React.FC")
* **エラーハンドリング**: なし
* 根拠: `const Teeth: React.FC` (行番号: 118 / 抜粋: "const Teeth: React.FC")

### `Paper`

* **役割**: 机に置いた紙の背景。
* 根拠: `const Paper: React.FC` (行番号: 135 / 抜粋: "const Paper: React.FC")
* **引数/リクエスト**: 子要素
* 根拠: `const Paper: React.FC` (行番号: 135 / 抜粋: "const Paper: React.FC")
* **戻り値/レスポンス**: SVGの要素
* 根拠: `const Paper: React.FC` (行番号: 135 / 抜粋: "const Paper: React.FC")
* **副作用**: なし
* 根拠: `const Paper: React.FC` (行番号: 135 / 抜粋: "const Paper: React.FC")
* **エラーハンドリング**: なし
* 根拠: `const Paper: React.FC` (行番号: 135 / 抜粋: "const Paper: React.FC")

### `Writing`

* **役割**: 鉛筆を持った手。
* 根拠: `const Writing: React.FC` (行番号: 143 / 抜粋: "const Writing: React.FC")
* **引数/リクエスト**: `x`・`y`（先の位置）・`color`
* 根拠: `const Writing: React.FC` (行番号: 143 / 抜粋: "const Writing: React.FC")
* **戻り値/レスポンス**: SVGの要素
* 根拠: `const Writing: React.FC` (行番号: 143 / 抜粋: "const Writing: React.FC")
* **副作用**: なし
* 根拠: `const Writing: React.FC` (行番号: 143 / 抜粋: "const Writing: React.FC")
* **エラーハンドリング**: なし
* 根拠: `const Writing: React.FC` (行番号: 143 / 抜粋: "const Writing: React.FC")

### `StepArt`

* **役割**: 名前に合う絵を描く。絵の無いステップは星にする。
* 根拠: `const StepArt: React.FC` (行番号: 360 / 抜粋: "const StepArt: React.FC")
* **引数/リクエスト**: `name`
* 根拠: `const StepArt: React.FC` (行番号: 360 / 抜粋: "const StepArt: React.FC")
* **戻り値/レスポンス**: SVGの要素
* 根拠: `const StepArt: React.FC` (行番号: 360 / 抜粋: "const StepArt: React.FC")
* **副作用**: なし
* 根拠: `const StepArt: React.FC` (行番号: 360 / 抜粋: "const StepArt: React.FC")
* **エラーハンドリング**: なし
* 根拠: `const StepArt: React.FC` (行番号: 360 / 抜粋: "const StepArt: React.FC")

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
    PlushLauncher --> StepArt
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 |
| --- | --- | --- |
| 低 | `family-quest/src/lib/pictureUi.ts` | 絵の対応表 |

## 8. 保守上の注意点

* ステップを足したら、同じ key で `ART` にも絵を足す。足さなくても星で表示される。
* 根拠: `const ART: Record<string, React.ReactNode> = {` (行番号: 156 / 抜粋: "const ART: Record<string, React.ReactNode> = {")
* 読み上げソフトからは隠しているので、名前は呼び出し側で付ける。
* 根拠: `<svg aria-hidden="true"` (行番号: 361 / 抜粋: "<svg aria-hidden="true"")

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
