## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `family-quest/src/lib/pictureUi.ts` |
| 言語 | TypeScript |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [../features/routine/components/PictureRoutine.md](../features/routine/components/PictureRoutine.md) - 利用側
* [../features/gear/components/PlushLauncher.md](../features/gear/components/PlushLauncher.md) - 利用側

## 2. ファイルの概要

* 文字がまだ読めない子の画面かどうかの判定と、すごろくのステップごとの絵・言葉を持つ。
* 根拠: `const PICTURE_UI_USER_IDS = ['daughter'];` (行番号: 6 / 抜粋: "const PICTURE_UI_USER_IDS = ['daughter'];")

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `User` | 型 | 引数 | 根拠: `import { User } from '@/types';` (行番号: 1 / 抜粋: "import { User } from '@/types';") |
| `RoutineFlowState` | 型 | 引数 | 根拠: `import { RoutineFlowState } from './routineDataSchema';` (行番号: 2 / 抜粋: "import { RoutineFlowState } from './routineDataSchema';") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| なし | － | － |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `isPictureUser`

* **役割**: 絵で操作する画面を出す人かを返す。涼花だけ。
* 根拠: `export const isPictureUser =` (行番号: 8 / 抜粋: "export const isPictureUser =")
* **引数/リクエスト**: `user`（`user_id` を持つもの）
* 根拠: `export const isPictureUser =` (行番号: 8 / 抜粋: "export const isPictureUser =")
* **戻り値/レスポンス**: `boolean`
* 根拠: `export const isPictureUser =` (行番号: 8 / 抜粋: "export const isPictureUser =")
* **副作用**: なし
* 根拠: `export const isPictureUser =` (行番号: 8 / 抜粋: "export const isPictureUser =")
* **エラーハンドリング**: なし
* 根拠: `export const isPictureUser =` (行番号: 8 / 抜粋: "export const isPictureUser =")

### `StepPicture`

* **役割**: 絵と言葉の組の型。
* 根拠: `export interface StepPicture {` (行番号: 10 / 抜粋: "export interface StepPicture {")
* **引数/リクエスト**: 該当なし
* 根拠: `export interface StepPicture {` (行番号: 10 / 抜粋: "export interface StepPicture {")
* **戻り値/レスポンス**: `emoji` と `word`。`toothbrush` は自前の絵を指す
* 根拠: `    emoji: string;` (行番号: 12 / 抜粋: "    emoji: string;")
* **副作用**: なし
* 根拠: `export interface StepPicture {` (行番号: 10 / 抜粋: "export interface StepPicture {")
* **エラーハンドリング**: なし
* 根拠: `export interface StepPicture {` (行番号: 10 / 抜粋: "export interface StepPicture {")

### `getStepPicture`

* **役割**: ステップの絵と言葉を返す。
* 根拠: `export const getStepPicture =` (行番号: 36 / 抜粋: "export const getStepPicture =")
* **引数/リクエスト**: `step`（`key` と `label`）
* 根拠: `export const getStepPicture =` (行番号: 36 / 抜粋: "export const getStepPicture =")
* **戻り値/レスポンス**: `StepPicture`。登録の無いステップは星と元の名前
* 根拠: `STEP_PICTURES[step.key] ?? { emoji: '⭐', word: step.label };` (行番号: 37 / 抜粋: "STEP_PICTURES[step.key] ?? { emoji: '⭐', word: step.label };")
* **副作用**: なし
* 根拠: `export const getStepPicture =` (行番号: 36 / 抜粋: "export const getStepPicture =")
* **エラーハンドリング**: なし
* 根拠: `export const getStepPicture =` (行番号: 36 / 抜粋: "export const getStepPicture =")

### `getPicturesBeforePlay`

* **役割**: 遊べるようになるまでに残っているものの絵を返す。
* 根拠: `export const getPicturesBeforePlay =` (行番号: 42 / 抜粋: "export const getPicturesBeforePlay =")
* **引数/リクエスト**: `pm`（夕方のすごろく。無くてもよい）
* 根拠: `export const getPicturesBeforePlay =` (行番号: 42 / 抜粋: "export const getPicturesBeforePlay =")
* **戻り値/レスポンス**: 絵の配列。夕方の開始前は夜の準備の絵1つ
* 根拠: `if (!pm?.started) return [NIGHT];` (行番号: 43 / 抜粋: "if (!pm?.started) return [NIGHT];")
* **副作用**: なし
* 根拠: `export const getPicturesBeforePlay =` (行番号: 42 / 抜粋: "export const getPicturesBeforePlay =")
* **エラーハンドリング**: なし
* 根拠: `export const getPicturesBeforePlay =` (行番号: 42 / 抜粋: "export const getPicturesBeforePlay =")

## 5. 処理フロー図

```mermaid
flowchart TD
    A(["getPicturesBeforePlay"]) --> B{"夕方のすごろくが始まった?"}
    B -- "まだ" --> C(["夜の準備の絵"])
    B -- "始まった" --> D{"なぞりがきが残り、夜の前?"}
    D -- "はい" --> E(["なぞりがきだけ"])
    D -- "いいえ" --> F(["残っているもの全部"])
```

## 6. 依存関係図

```mermaid
graph TD
    PictureRoutine --> getStepPicture
    PlushLauncher --> getPicturesBeforePlay --> getStepPicture
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 |
| --- | --- | --- |
| 高 | `MY_HOME_SYSTEM/routine_data.py` | ステップの key の定義元 |

## 8. 保守上の注意点

* ステップを足したら絵も足す。足さなくても星で表示され、操作はできる。
* 根拠: `const STEP_PICTURES: Record<string, StepPicture> = {` (行番号: 17 / 抜粋: "const STEP_PICTURES: Record<string, StepPicture> = {")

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
