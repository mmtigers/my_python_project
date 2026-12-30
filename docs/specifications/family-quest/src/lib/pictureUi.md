## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `family-quest/src/lib/pictureUi.ts` |
| 言語 | TypeScript |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [../features/routine/components/PictureRoutine.md](../features/routine/components/PictureRoutine.md) - 利用側

## 2. ファイルの概要

* 文字がまだ読めない子の画面かどうかの判定と、すごろくのステップごとの絵・言葉を持つ。
* 根拠: `const PICTURE_UI_USER_IDS = ['daughter'];` (行番号: 5 / 抜粋: "const PICTURE_UI_USER_IDS = ['daughter'];")

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `User` | 型 | 引数 | 根拠: `import { User } from '@/types';` (行番号: 1 / 抜粋: "import { User } from '@/types';") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| なし | － | － |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `isPictureUser`

* **役割**: 絵で操作する画面を出す人かを返す。涼花だけ。
* 根拠: `export const isPictureUser =` (行番号: 7 / 抜粋: "export const isPictureUser =")
* **引数/リクエスト**: `user`（`user_id` を持つもの）
* 根拠: `export const isPictureUser =` (行番号: 7 / 抜粋: "export const isPictureUser =")
* **戻り値/レスポンス**: `boolean`
* 根拠: `export const isPictureUser =` (行番号: 7 / 抜粋: "export const isPictureUser =")
* **副作用**: なし
* 根拠: `export const isPictureUser =` (行番号: 7 / 抜粋: "export const isPictureUser =")
* **エラーハンドリング**: なし
* 根拠: `export const isPictureUser =` (行番号: 7 / 抜粋: "export const isPictureUser =")

### `isRoadUser`

* **役割**: 昼のすごろくを「道のりと、いまやること1つ」、夜を大きなタイルで見せる人か（`son`・`dad`・`mom`）。
* 根拠: `export const isRoadUser =` (行番号: 14 / 抜粋: "export const isRoadUser =")
* **引数/リクエスト**: `user_id` を持つオブジェクト
* 根拠: `export const isRoadUser =` (行番号: 14 / 抜粋: "export const isRoadUser =")
* **戻り値/レスポンス**: `boolean`
* 根拠: `export const isRoadUser =` (行番号: 14 / 抜粋: "export const isRoadUser =")
* **副作用**: なし
* 根拠: `export const isRoadUser =` (行番号: 14 / 抜粋: "export const isRoadUser =")
* **エラーハンドリング**: なし
* 根拠: `export const isRoadUser =` (行番号: 14 / 抜粋: "export const isRoadUser =")

### `StepPicture`

* **役割**: 絵と言葉の組の型。
* 根拠: `export interface StepPicture {` (行番号: 16 / 抜粋: "export interface StepPicture {")
* **引数/リクエスト**: 該当なし
* 根拠: `export interface StepPicture {` (行番号: 16 / 抜粋: "export interface StepPicture {")
* **戻り値/レスポンス**: `art`（`StepArt` の絵の名前）と `word`
* 根拠: `    art: string;` (行番号: 18 / 抜粋: "    art: string;")
* **副作用**: なし
* 根拠: `export interface StepPicture {` (行番号: 16 / 抜粋: "export interface StepPicture {")
* **エラーハンドリング**: なし
* 根拠: `export interface StepPicture {` (行番号: 16 / 抜粋: "export interface StepPicture {")

### `getStepPicture`

* **役割**: ステップの絵と言葉を返す。
* 根拠: `export const getStepPicture =` (行番号: 41 / 抜粋: "export const getStepPicture =")
* **引数/リクエスト**: `step`（`key` と `label`）
* 根拠: `export const getStepPicture =` (行番号: 41 / 抜粋: "export const getStepPicture =")
* **戻り値/レスポンス**: `StepPicture`。登録の無いステップは元の名前
* 根拠: `({ art: step.key, word: STEP_WORDS[step.key] ?? step.label });` (行番号: 42 / 抜粋: "({ art: step.key, word: STEP_WORDS[step.key] ?? step.label });")
* **副作用**: なし
* 根拠: `export const getStepPicture =` (行番号: 41 / 抜粋: "export const getStepPicture =")
* **エラーハンドリング**: なし
* 根拠: `export const getStepPicture =` (行番号: 41 / 抜粋: "export const getStepPicture =")

## 5. 処理フロー図

```mermaid
flowchart TD
    A(["getStepPicture"]) --> B{"言葉の登録がある?"}
    B -- "はい" --> C(["登録した言葉"])
    B -- "いいえ" --> D(["ステップの元の名前"])
```

## 6. 依存関係図

```mermaid
graph TD
    PictureRoutine --> getStepPicture
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 |
| --- | --- | --- |
| 高 | `MY_HOME_SYSTEM/routine_data.py` | ステップの key の定義元 |

## 8. 保守上の注意点

* ステップを足したら、ここの言葉と `StepArt` の絵も足す。足さなくても星で表示され、操作はできる。
* 根拠: `const STEP_WORDS: Record<string, string> = {` (行番号: 23 / 抜粋: "const STEP_WORDS: Record<string, string> = {")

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
