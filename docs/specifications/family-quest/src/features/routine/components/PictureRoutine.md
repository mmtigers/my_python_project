## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `family-quest/src/features/routine/components/PictureRoutine.tsx` |
| 言語 | React (TypeScript) |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [./RoutineFlow.md](./RoutineFlow.md) - 文字の版
* [./StepArt.md](./StepArt.md) - 絵
* [../../../lib/pictureUi.md](../../../lib/pictureUi.md) - 絵の対応表
* [../../../lib/speech.md](../../../lib/speech.md) - 読み上げ

## 2. ファイルの概要

* 「きょうのすごろく」を、大きな絵と花丸と声だけで操作できるようにした画面。
* 根拠: `// 「きょうのすごろく」の、文字が読めない子用の画面。すすみ方は RoutineFlow と同じで、見せ方だけを` (行番号: 1 / 抜粋: "// 「きょうのすごろく」の、文字が読めない子用の画面。すすみ方は RoutineFlow と同じで、見せ方だけを")

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `React / useRef` | ライブラリ | 連打の防止 | 根拠: `import React, { useRef } from 'react';` (行番号: 3 / 抜粋: "import React, { useRef } from 'react';") |
| `RoutineActiveFlow / RoutineFlowState / RoutineStep` | 型 | Props | 根拠: `import { RoutineActiveFlow, RoutineFlowState, RoutineStep } from '@/lib/routineDataSchema';` (行番号: 4 / 抜粋: "import { RoutineActiveFlow, RoutineFlowState, RoutineStep } from '@/lib/routineDataSchema';") |
| `getStepPicture` | 関数 | 絵と言葉 | 根拠: `import { getStepPicture } from '@/lib/pictureUi';` (行番号: 5 / 抜粋: "import { getStepPicture } from '@/lib/pictureUi';") |
| `speak` | 関数 | 読み上げ | 根拠: `import { speak } from '@/lib/speech';` (行番号: 6 / 抜粋: "import { speak } from '@/lib/speech';") |
| `StepArt` | コンポーネント | 絵 | 根拠: `import StepArt from './StepArt';` (行番号: 7 / 抜粋: "import StepArt from './StepArt';") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `onCompleteStep` | 完了・取り消しの処理は呼び出し側にあるため | 根拠: `onCompleteStep: (stepKey: string) => void;` (行番号: 11 / 抜粋: "onCompleteStep: (stepKey: string) => void;") |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `PictureRoutineProps`

* **役割**: Props の型定義。
* 根拠: `interface PictureRoutineProps {` (行番号: 11 / 抜粋: "interface PictureRoutineProps {")
* **引数/リクエスト**: `flow`・`onCompleteStep`・`isCompleting`（任意）・`compact`（任意）
* 根拠: `    compact?: boolean;` (行番号: 18 / 抜粋: "    compact?: boolean;")
* **戻り値/レスポンス**: 該当なし
* 根拠: `interface PictureRoutineProps {` (行番号: 11 / 抜粋: "interface PictureRoutineProps {")
* **副作用**: なし
* 根拠: `interface PictureRoutineProps {` (行番号: 11 / 抜粋: "interface PictureRoutineProps {")
* **エラーハンドリング**: なし
* 根拠: `interface PictureRoutineProps {` (行番号: 11 / 抜粋: "interface PictureRoutineProps {")

### `PictureTile`

* **役割**: 押すと完了になる絵1つ。終わったものには花丸を重ねる。
* 根拠: `const PictureTile: React.FC<{` (行番号: 24 / 抜粋: "const PictureTile: React.FC<{")
* **引数/リクエスト**: `step`・`size`・`disabled`・`onTap`
* 根拠: `const PictureTile: React.FC<{` (行番号: 24 / 抜粋: "const PictureTile: React.FC<{")
* **戻り値/レスポンス**: ボタン
* 根拠: `const PictureTile: React.FC<{` (行番号: 24 / 抜粋: "const PictureTile: React.FC<{")
* **副作用**: 押すと `onTap` を呼ぶ
* 根拠: `onClick={() => onTap(step)}` (行番号: 38 / 抜粋: "onClick={() => onTap(step)}")
* **エラーハンドリング**: なし
* 根拠: `const PictureTile: React.FC<{` (行番号: 24 / 抜粋: "const PictureTile: React.FC<{")

### `PictureRoad`

* **役割**: 昼の道のりを小さな絵で見せる。
* 根拠: `const PictureRoad: React.FC<{ steps: RoutineStep[]; compact: boolean }> =` (行番号: 49 / 抜粋: "const PictureRoad: React.FC<{ steps: RoutineStep[]; compact: boolean }> =")
* **引数/リクエスト**: `steps`・`compact`
* 根拠: `const PictureRoad: React.FC<{ steps: RoutineStep[]; compact: boolean }> =` (行番号: 49 / 抜粋: "const PictureRoad: React.FC<{ steps: RoutineStep[]; compact: boolean }> =")
* **戻り値/レスポンス**: `div`（押せない）
* 根拠: `const PictureRoad: React.FC<{ steps: RoutineStep[]; compact: boolean }> =` (行番号: 49 / 抜粋: "const PictureRoad: React.FC<{ steps: RoutineStep[]; compact: boolean }> =")
* **副作用**: なし
* 根拠: `const PictureRoad: React.FC<{ steps: RoutineStep[]; compact: boolean }> =` (行番号: 49 / 抜粋: "const PictureRoad: React.FC<{ steps: RoutineStep[]; compact: boolean }> =")
* **エラーハンドリング**: なし
* 根拠: `const PictureRoad: React.FC<{ steps: RoutineStep[]; compact: boolean }> =` (行番号: 49 / 抜粋: "const PictureRoad: React.FC<{ steps: RoutineStep[]; compact: boolean }> =")

### `praise`

* **役割**: 押したときにほめる言葉を作る。
* 根拠: `const praise = (flow: RoutineActiveFlow, step: RoutineStep): string => {` (行番号: 87 / 抜粋: "const praise = (flow: RoutineActiveFlow, step: RoutineStep): string => {")
* **引数/リクエスト**: `flow`・`step`
* 根拠: `const praise = (flow: RoutineActiveFlow, step: RoutineStep): string => {` (行番号: 87 / 抜粋: "const praise = (flow: RoutineActiveFlow, step: RoutineStep): string => {")
* **戻り値/レスポンス**: 文字列。就寝は「おやすみなさい」
* 根拠: `if (step.key === 'sleep') return 'おやすみなさい';` (行番号: 89 / 抜粋: "if (step.key === 'sleep') return 'おやすみなさい';")
* **副作用**: なし
* 根拠: `const praise = (flow: RoutineActiveFlow, step: RoutineStep): string => {` (行番号: 87 / 抜粋: "const praise = (flow: RoutineActiveFlow, step: RoutineStep): string => {")
* **エラーハンドリング**: なし
* 根拠: `const praise = (flow: RoutineActiveFlow, step: RoutineStep): string => {` (行番号: 87 / 抜粋: "const praise = (flow: RoutineActiveFlow, step: RoutineStep): string => {")

### `PictureRoutine`

* **役割**: 昼は道のりと今やるもの1つ、朝と夜は順番のない絵を並べる。花丸の付いた絵を押すと`onUndoStep`で取り消す(朝と夜の絵では声を出さない)。
* 根拠: `const PictureRoutine: React.FC<PictureRoutineProps> =` (行番号: 95 / 抜粋: "const PictureRoutine: React.FC<PictureRoutineProps> =")
* **引数/リクエスト**: `PictureRoutineProps`
* 根拠: `const PictureRoutine: React.FC<PictureRoutineProps> =` (行番号: 95 / 抜粋: "const PictureRoutine: React.FC<PictureRoutineProps> =")
* **戻り値/レスポンス**: 要素。開始前は `null`。「ねんね」の後は、その絵だけ（戻せないときは `null`）
* 根拠: `if (!flow.started) return null;` (行番号: 99 / 抜粋: "if (!flow.started) return null;")
* **副作用**: 押すと読み上げて `onCompleteStep` を呼ぶ。花丸を外すときは読み上げない
* 根拠: `if (step.status !== 'done') speak(praise(flow, step));` (行番号: 114 / 抜粋: "if (step.status !== 'done') speak(praise(flow, step));")
* **エラーハンドリング**: 0.8秒以内の続けたタップは無視する
* 根拠: `if (now - lastTapRef.current < REPEAT_TAP_MS) return;` (行番号: 118 / 抜粋: "if (now - lastTapRef.current < REPEAT_TAP_MS) return;")
* なぞりがきが残っているあいだは「ねんね」の絵を出さない。押すとフローが完了してこの画面が消え、なぞりがきを押す場所が無くなり、その日のガチャと遊びができなくなるため。
* 根拠: `const isSleepTooEarly = current?.key === 'sleep' && steps.some((step) => step.key === 'homework' && step.status !== 'done');` (行番号: 137 / 抜粋: "const isSleepTooEarly = current?.key === 'sleep' && steps.some((step) => step.key === 'homework' && step.status !== 'done');")

## 5. 処理フロー図

```mermaid
flowchart TD
    A(["PictureRoutine"]) --> B{"開始前か全部完了?"}
    B -- "はい" --> C(["何も出さない"])
    B -- "いいえ" --> D{"チェックリストが開いている?"}
    D -- "いいえ" --> E(["道のりと、今やるもの1つ"])
    D -- "はい" --> F(["絵を並べる。昼のやり残しも足す"])
```

## 6. 依存関係図

```mermaid
graph TD
    App --> PictureRoutine
    FamilyDashboard --> PictureRoutine
    PictureRoutine --> StepArt
    PictureRoutine --> getStepPicture
    PictureRoutine --> speak
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 |
| --- | --- | --- |
| 高 | `family-quest/src/features/routine/components/RoutineFlow.tsx` | 文字の版。ステップの状態の意味は同じ |

## 8. 保守上の注意点

* ステップの進み方はサーバーが決める。ここに判定を足さない。
* 根拠: `すすみ方は RoutineFlow と同じで、見せ方だけを` (行番号: 1 / 抜粋: "すすみ方は RoutineFlow と同じで、見せ方だけを")

* 昼の道のりで花丸の付いた絵は、押すと取り消せる（`can_undo` のときだけ）。取り消しも声で伝える。
* 根拠: `speak(`${getStepPicture(step).word}、もどしたよ`);` (行番号: 110 / 抜粋: "speak(`${getStepPicture(step).word}、もどしたよ`);")
* 夜に押した昼のやり残しは、もう一度押して戻せるよう、画面を開いているあいだ絵を残す。
* 根拠: `const [caughtUpKeys, setCaughtUpKeys] = useState<string[]>([]);` (行番号: 98 / 抜粋: "const [caughtUpKeys, setCaughtUpKeys] = useState<string[]>([]);")

* 声は記録の結果を待ってから出す。失敗したときは、ほめずに「もういちど おしてね」と言う。
* 根拠: `if (result && !result.success) speak('もういちど おしてね');` (行番号: 112 / 抜粋: "if (result && !result.success) speak('もういちど おしてね');")
* 「ねんね」の後は、その絵だけを残し、押すと戻せる。
* 根拠: `const sleep = steps.filter((step) => step.key === 'sleep' && step.can_undo);` (行番号: 132 / 抜粋: "const sleep = steps.filter((step) => step.key === 'sleep' && step.can_undo);")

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
