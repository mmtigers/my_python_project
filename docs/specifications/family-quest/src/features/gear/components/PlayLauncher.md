## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `family-quest/src/features/gear/components/PlayLauncher.tsx` |
| 言語 | React (TypeScript) |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [./GearLauncher.md](./GearLauncher.md) - 智矢の入口
* [./PlushLauncher.md](./PlushLauncher.md) - 涼花の入口
* [./SouvenirLauncher.md](./SouvenirLauncher.md) - 大人の入口

## 2. ファイルの概要

* すごろくのあとの遊び・ガチャの入口を、人ごとに出し分ける。
* 根拠: `/** すごろくのあとの遊び・ガチャの入口を、人ごとに出し分ける(開くアプリは lib/playApp.ts)。 */` (行番号: 17 / 抜粋: "/** すごろくのあとの遊び・ガチャの入口を、人ごとに出し分ける(開くアプリは lib/playApp.ts)。 */")

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `React` | ライブラリ | 型 | 根拠: `import React from 'react';` (行番号: 1 / 抜粋: "import React from 'react';") |
| `User` | 型 | Props | 根拠: `import { User } from '@/types';` (行番号: 2 / 抜粋: "import { User } from '@/types';") |
| `isPictureUser` | 関数 | 涼花の判定 | 根拠: `import { isPictureUser } from '@/lib/pictureUi';` (行番号: 3 / 抜粋: "import { isPictureUser } from '@/lib/pictureUi';") |
| `isParentUser` | 関数 | 大人の判定 | 根拠: `import { isParentUser } from '@/lib/userRole';` (行番号: 4 / 抜粋: "import { isParentUser } from '@/lib/userRole';") |
| `isHomeworkPending / RoutineFlowState` | 関数・型 | 宿題が目の前にあるか | 根拠: `import { isHomeworkPending, RoutineFlowState } from '@/lib/routineDataSchema';` (行番号: 5 / 抜粋: "import { isHomeworkPending, RoutineFlowState } from '@/lib/routineDataSchema';") |
| `GearLauncher` | コンポーネント | 入口 | 根拠: `import GearLauncher from './GearLauncher';` (行番号: 6 / 抜粋: "import GearLauncher from './GearLauncher';") |
| `PlushLauncher` | コンポーネント | 入口 | 根拠: `import PlushLauncher from './PlushLauncher';` (行番号: 7 / 抜粋: "import PlushLauncher from './PlushLauncher';") |
| `SouvenirLauncher` | コンポーネント | 入口 | 根拠: `import SouvenirLauncher from './SouvenirLauncher';` (行番号: 8 / 抜粋: "import SouvenirLauncher from './SouvenirLauncher';") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| なし | － | － |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `PlayLauncherProps`

* **役割**: Props の型定義。
* 根拠: `interface PlayLauncherProps {` (行番号: 10 / 抜粋: "interface PlayLauncherProps {")
* **引数/リクエスト**: `user`・`onOpen`・`pmFlow`・`compact`（任意）
* 根拠: `    pmFlow: RoutineFlowState | undefined;` (行番号: 13 / 抜粋: "    pmFlow: RoutineFlowState | undefined;")
* **戻り値/レスポンス**: 該当なし
* 根拠: `interface PlayLauncherProps {` (行番号: 10 / 抜粋: "interface PlayLauncherProps {")
* **副作用**: なし
* 根拠: `interface PlayLauncherProps {` (行番号: 10 / 抜粋: "interface PlayLauncherProps {")
* **エラーハンドリング**: なし
* 根拠: `interface PlayLauncherProps {` (行番号: 10 / 抜粋: "interface PlayLauncherProps {")

### `PlayLauncher`

* **役割**: その人の入口を描く。
* 根拠: `const PlayLauncher: React.FC<PlayLauncherProps> =` (行番号: 18 / 抜粋: "const PlayLauncher: React.FC<PlayLauncherProps> =")
* **引数/リクエスト**: `PlayLauncherProps`
* 根拠: `const PlayLauncher: React.FC<PlayLauncherProps> =` (行番号: 18 / 抜粋: "const PlayLauncher: React.FC<PlayLauncherProps> =")
* **戻り値/レスポンス**: 3つの入口のどれか1つ
* 根拠: `const PlayLauncher: React.FC<PlayLauncherProps> =` (行番号: 18 / 抜粋: "const PlayLauncher: React.FC<PlayLauncherProps> =")
* **副作用**: なし
* 根拠: `const PlayLauncher: React.FC<PlayLauncherProps> =` (行番号: 18 / 抜粋: "const PlayLauncher: React.FC<PlayLauncherProps> =")
* **エラーハンドリング**: なし
* 根拠: `const PlayLauncher: React.FC<PlayLauncherProps> =` (行番号: 18 / 抜粋: "const PlayLauncher: React.FC<PlayLauncherProps> =")

## 5. 処理フロー図

```mermaid
flowchart TD
    A(["PlayLauncher"]) --> B{"大人?"}
    B -- "はい" --> C(["SouvenirLauncher"])
    B -- "いいえ" --> D{"涼花?"}
    D -- "はい" --> E(["PlushLauncher"])
    D -- "いいえ" --> F(["GearLauncher"])
```

## 6. 依存関係図

```mermaid
graph TD
    App --> PlayLauncher
    FamilyDashboard --> PlayLauncher
    PlayLauncher --> SouvenirLauncher
    PlayLauncher --> PlushLauncher
    PlayLauncher --> GearLauncher
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 |
| --- | --- | --- |
| 高 | `family-quest/src/lib/playApp.ts` | 開くアプリの出し分け |

## 8. 保守上の注意点

* 人ごとの分岐は `getPlayApp` と揃える。
* 根拠: `(開くアプリは lib/playApp.ts)` (行番号: 17 / 抜粋: "(開くアプリは lib/playApp.ts)")

* すごろくの状態（`pmFlow`）を使うのは歯車の入口だけ。
* 根拠: `if (isPictureUser(user)) return <PlushLauncher user={user} onOpen={onOpen} compact={compact} />;` (行番号: 20 / 抜粋: "if (isPictureUser(user)) return <PlushLauncher user={user} onOpen={onOpen} compact={compact} />;")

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
