## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `family-quest/src/features/gear/components/GearLauncher.tsx` |
| 言語 | React (TypeScript) |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [./GearOverlay.md](./GearOverlay.md) - 開いた後の画面
* [../../../hooks/useGearState.md](../../../hooks/useGearState.md) - 状態の取得
* [../../../lib/gearStorage.md](../../../lib/gearStorage.md) - 残り時間

## 2. ファイルの概要

* **（Issue #1290 で変更）** 動くマークに目印の `play-motion` を付けた。これがある間、クエストの丸は点滅しない。
* 「はぐるまで あそぶ」の入口のカード。子どもの画面にだけ出す。
* 根拠: `/** 「はぐるまで あそぶ」の入口。子どもの画面にだけ出す(涼花は PlushLauncher)。` (行番号: 19 / 抜粋: "/** 「はぐるまで あそぶ」の入口。子どもの画面にだけ出す(涼花は PlushLauncher)。")

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `React` | ライブラリ | 型 | 根拠: `import React from 'react';` (行番号: 1 / 抜粋: "import React from 'react';") |
| `Cog` | コンポーネント | アイコン | 根拠: `import { Cog } from 'lucide-react';` (行番号: 2 / 抜粋: "import { Cog } from 'lucide-react';") |
| `User` | 型 | Props | 根拠: `import { User } from '@/types';` (行番号: 3 / 抜粋: "import { User } from '@/types';") |
| `isParentUser` | 関数 | 大人の判定 | 根拠: `import { isParentUser } from '@/lib/userRole';` (行番号: 4 / 抜粋: "import { isParentUser } from '@/lib/userRole';") |
| `useGearState` | フック | 状態取得 | 根拠: `import { useGearState } from '@/hooks/useGearState';` (行番号: 5 / 抜粋: "import { useGearState } from '@/hooks/useGearState';") |
| `readGearSecondsLeft` | 関数 | 残り時間 | 根拠: `import { readGearSecondsLeft } from '@/lib/gearStorage';` (行番号: 6 / 抜粋: "import { readGearSecondsLeft } from '@/lib/gearStorage';") |
| `getPlayApp` | 関数 | 記録のキー | 根拠: `import { getPlayApp } from '@/lib/playApp';` (行番号: 7 / 抜粋: "import { getPlayApp } from '@/lib/playApp';") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `useGearState` | 本ファイル外のため | 根拠: `const gear = useGearState(isParent ? undefined : user.user_id);` (行番号: 23 / 抜粋: "const gear = useGearState(isParent ? undefined : user.user_id);") |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `GearLauncherProps`

* **役割**: Props の型定義。
* 根拠: `interface GearLauncherProps {` (行番号: 9 / 抜粋: "interface GearLauncherProps {")
* **引数/リクエスト**: `user`・`onOpen`・`compact`（任意）
* 根拠: `compact?: boolean;` (行番号: 13 / 抜粋: "compact?: boolean;")
* **戻り値/レスポンス**: 該当なし
* 根拠: `interface GearLauncherProps {` (行番号: 9 / 抜粋: "interface GearLauncherProps {")
* **副作用**: なし
* 根拠: `interface GearLauncherProps {` (行番号: 9 / 抜粋: "interface GearLauncherProps {")
* **エラーハンドリング**: なし
* 根拠: `interface GearLauncherProps {` (行番号: 9 / 抜粋: "interface GearLauncherProps {")

### `formatLeft`

* **役割**: 残り秒数を「びょう」「ふん」の文字にする。
* 根拠: `const formatLeft = (seconds: number) =>` (行番号: 16 / 抜粋: "const formatLeft = (seconds: number) =>")
* **引数/リクエスト**: `seconds: number`
* 根拠: `const formatLeft = (seconds: number) =>` (行番号: 16 / 抜粋: "const formatLeft = (seconds: number) =>")
* **戻り値/レスポンス**: 文字列（1分未満は秒、それ以外は切り上げた分）
* 根拠: `const formatLeft = (seconds: number) =>` (行番号: 16 / 抜粋: "const formatLeft = (seconds: number) =>")
* **副作用**: なし
* 根拠: `const formatLeft = (seconds: number) =>` (行番号: 16 / 抜粋: "const formatLeft = (seconds: number) =>")
* **エラーハンドリング**: なし
* 根拠: `const formatLeft = (seconds: number) =>` (行番号: 16 / 抜粋: "const formatLeft = (seconds: number) =>")

### `GearLauncher`

* **役割**: とくべつガチャが引けるときはその案内、遊べるときは残り時間を出すボタン。どちらもできないときは出さない。残り時間は、持ち時間の残りと21時までの時間（`seconds_until_play_end`）の短いほう。
* 根拠: `const GearLauncher: React.FC<GearLauncherProps> = ({ user, onOpen, compact }) => {` (行番号: 21 / 抜粋: "const GearLauncher: React.FC<GearLauncherProps> = ({ user, onOpen, compact }) => {")
* **引数/リクエスト**: `GearLauncherProps`
* 根拠: `const GearLauncher: React.FC<GearLauncherProps> = ({ user, onOpen, compact }) => {` (行番号: 21 / 抜粋: "const GearLauncher: React.FC<GearLauncherProps> = ({ user, onOpen, compact }) => {")
* **戻り値/レスポンス**: ボタン。大人、状態が取れないとき、遊べずガチャも引けないときは `null`
* 根拠: `if (isParent || !gear) return null;` (行番号: 24 / 抜粋: "if (isParent || !gear) return null;")
* **副作用**: 押すと `onOpen(user)` を呼ぶ
* 根拠: `onClick={() => onOpen(user)}` (行番号: 46 / 抜粋: "onClick={() => onOpen(user)}")
* **エラーハンドリング**: なし
* 根拠: `if (!hasSpecialDraw && !gear.can_play) return null;` (行番号: 28 / 抜粋: "if (!hasSpecialDraw && !gear.can_play) return null;")

## 5. 処理フロー図

```mermaid
flowchart TD
    A(["GearLauncher"]) --> B{"大人または状態なし?"}
    B -- "はい" --> C(["何も出さない"])
    B -- "いいえ" --> D{"遊べる、またはガチャが引ける?"}
    D -- "いいえ" --> C
    D -- "はい" --> F(["ガチャの案内か残り時間を出す"])
```

## 6. 依存関係図

```mermaid
graph TD
    GearLauncher --> useGearState
    GearLauncher --> readGearSecondsLeft
    GearLauncher --> isParentUser
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 |
| --- | --- | --- |
| 高 | `family-quest/src/features/gear/components/GearOverlay.tsx` | 押した後の画面 |

## 8. 保守上の注意点

* 使いきった後も押せるのは意図的。終わりの画面から保護者が延長できる。
* 根拠: `// 使いきった後も開ける(「きょうは ここまで」の画面に、おうちの人用の延長があるため)。` (行番号: 45 / 抜粋: "// 使いきった後も開ける(「きょうは ここまで」の画面に、おうちの人用の延長があるため)。")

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
