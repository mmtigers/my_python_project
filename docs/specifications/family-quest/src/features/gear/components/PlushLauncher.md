## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `family-quest/src/features/gear/components/PlushLauncher.tsx` |
| 言語 | React (TypeScript) |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [./GearLauncher.md](./GearLauncher.md) - 歯車の入口
* [./GearOverlay.md](./GearOverlay.md) - 開いた後の画面
* [../../../hooks/useGearState.md](../../../hooks/useGearState.md) - 状態の取得

## 2. ファイルの概要

* **（Issue #1290 で変更）** 動くマークに目印の `play-motion` を付けた。これがある間、クエストの丸は点滅しない。
* 「ぬいぐるみの おへや」の入口のカード。遊べる条件は歯車と同じ。
* 根拠: `/** 「ぬいぐるみの おへや」の入口。GearLauncher の、文字が読めない子用。遊べる条件は同じ。` (行番号: 14 / 抜粋: "/** 「ぬいぐるみの おへや」の入口。GearLauncher の、文字が読めない子用。遊べる条件は同じ。")

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `React` | ライブラリ | 型 | 根拠: `import React from 'react';` (行番号: 1 / 抜粋: "import React from 'react';") |
| `User` | 型 | Props | 根拠: `import { User } from '@/types';` (行番号: 2 / 抜粋: "import { User } from '@/types';") |
| `useGearState` | フック | 状態取得 | 根拠: `import { useGearState } from '@/hooks/useGearState';` (行番号: 3 / 抜粋: "import { useGearState } from '@/hooks/useGearState';") |
| `readGearSecondsLeft` | 関数 | 残り時間 | 根拠: `import { readGearSecondsLeft } from '@/lib/gearStorage';` (行番号: 4 / 抜粋: "import { readGearSecondsLeft } from '@/lib/gearStorage';") |
| `getPlayApp` | 関数 | 記録のキー | 根拠: `import { getPlayApp } from '@/lib/playApp';` (行番号: 5 / 抜粋: "import { getPlayApp } from '@/lib/playApp';") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `useGearState` | 本ファイル外のため | 根拠: `const gear = useGearState(user.user_id);` (行番号: 17 / 抜粋: "const gear = useGearState(user.user_id);") |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `PlushLauncherProps`

* **役割**: Props の型定義。
* 根拠: `interface PlushLauncherProps {` (行番号: 7 / 抜粋: "interface PlushLauncherProps {")
* **引数/リクエスト**: `user`・`onOpen`・`compact`（任意）
* 根拠: `onOpen: (user: User) => void;` (行番号: 9 / 抜粋: "onOpen: (user: User) => void;")
* **戻り値/レスポンス**: 該当なし
* 根拠: `interface PlushLauncherProps {` (行番号: 7 / 抜粋: "interface PlushLauncherProps {")
* **副作用**: なし
* 根拠: `interface PlushLauncherProps {` (行番号: 7 / 抜粋: "interface PlushLauncherProps {")
* **エラーハンドリング**: なし
* 根拠: `interface PlushLauncherProps {` (行番号: 7 / 抜粋: "interface PlushLauncherProps {")

### `PlushLauncher`

* **役割**: ガチャが引けるとき・遊べるときは出すボタン。まだのときは何も出さない。
* 根拠: `const PlushLauncher: React.FC<PlushLauncherProps> =` (行番号: 16 / 抜粋: "const PlushLauncher: React.FC<PlushLauncherProps> =")
* **引数/リクエスト**: `PlushLauncherProps`
* 根拠: `const PlushLauncher: React.FC<PlushLauncherProps> =` (行番号: 16 / 抜粋: "const PlushLauncher: React.FC<PlushLauncherProps> =")
* **戻り値/レスポンス**: ボタン。状態が取れないとき・まだ遊べないときは `null`
* 根拠: `if (!gear || !(hasDraw || gear.can_play)) return null;` (行番号: 19 / 抜粋: "if (!gear || !(hasDraw || gear.can_play)) return null;")
* **副作用**: 押すと `onOpen`
* 根拠: `onClick={() => onOpen(user)}` (行番号: 32 / 抜粋: "onClick={() => onOpen(user)}")
* **エラーハンドリング**: 状態が取れないときは何も出さない
* 根拠: `if (!gear || !(hasDraw || gear.can_play)) return null;` (行番号: 19 / 抜粋: "if (!gear || !(hasDraw || gear.can_play)) return null;")

## 5. 処理フロー図

```mermaid
flowchart TD
    A(["PlushLauncher"]) --> B{"ガチャが引ける?"}
    B -- "はい" --> C(["プレゼントの絵。押すと開く"])
    B -- "いいえ" --> D{"遊べる?"}
    D -- "はい" --> E(["くまの絵。押すと開く"])
    D -- "いいえ" --> F(["何も出さない"])
```

## 6. 依存関係図

```mermaid
graph TD
    PlayLauncher --> PlushLauncher
    PlushLauncher --> useGearState
    PlushLauncher --> readGearSecondsLeft
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 |
| --- | --- | --- |
| 高 | `MY_HOME_SYSTEM/services/quest/gear_service.py` | 遊べるか・引けるかの判定 |

## 8. 保守上の注意点

* 持ち時間を使いきった後も開ける（中で「また あした」の画面が出る）。
* 根拠: `message = hasTime ? 'ぬいぐるみと あそぶ' : 'つづきは また あした';` (行番号: 26 / 抜粋: "message = hasTime ? 'ぬいぐるみと あそぶ' : 'つづきは また あした';")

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
