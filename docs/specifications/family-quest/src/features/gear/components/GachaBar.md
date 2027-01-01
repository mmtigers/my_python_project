## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `family-quest/src/features/gear/components/GachaBar.tsx` |
| 言語 | React (TypeScript) |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [../../../../App.md](../../../../App.md) - 呼び出し元（縦画面）
* [../../family/components/FamilyDashboard.md](../../family/components/FamilyDashboard.md) - 呼び出し元（4人パネル）
* [./GearOverlay.md](./GearOverlay.md) - 開いた後の画面
* [../../../hooks/useGearState.md](../../../hooks/useGearState.md) - 状態の取得

## 2. ファイルの概要

* ガチャが引けるかを、ゴールドのカードのすぐ下にいつも出す帯。大人の入口だった `SouvenirLauncher` を置き換え、子どものガチャの案内もここへ移した。
* 根拠: `/** ガチャが引けるかを、ゴールドのカードのすぐ下にいつも出す帯。引けないときはグレーで、` (行番号: 24 / 抜粋: "/** ガチャが引けるかを、ゴールドのカードのすぐ下にいつも出す帯。引けないときはグレーで、")

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `React` | ライブラリ | 型 | 根拠: `import React from 'react';` (行番号: 1 / 抜粋: "import React from 'react';") |
| `Gift` | コンポーネント | アイコン | 根拠: `import { Gift } from 'lucide-react';` (行番号: 2 / 抜粋: "import { Gift } from 'lucide-react';") |
| `User` | 型 | Props | 根拠: `import { User } from '@/types';` (行番号: 3 / 抜粋: "import { User } from '@/types';") |
| `useGearState` | フック | 状態取得 | 根拠: `import { useGearState } from '@/hooks/useGearState';` (行番号: 4 / 抜粋: "import { useGearState } from '@/hooks/useGearState';") |
| `isPictureUser` | 関数 | 涼花の判定 | 根拠: `import { isPictureUser } from '@/lib/pictureUi';` (行番号: 5 / 抜粋: "import { isPictureUser } from '@/lib/pictureUi';") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `useGearState` | 本ファイル外のため | 根拠: `const gear = useGearState(user.user_id);` (行番号: 28 / 抜粋: "const gear = useGearState(user.user_id);") |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `GachaBarProps`

* **役割**: Props の型定義。
* 根拠: `interface GachaBarProps {` (行番号: 7 / 抜粋: "interface GachaBarProps {")
* **引数/リクエスト**: `user`・`onOpen`・`onUseMedal`・`compact`（任意）
* 根拠: `compact?: boolean;` (行番号: 13 / 抜粋: "compact?: boolean;")
* **戻り値/レスポンス**: 該当なし
* 根拠: `interface GachaBarProps {` (行番号: 7 / 抜粋: "interface GachaBarProps {")
* **副作用**: なし
* 根拠: `interface GachaBarProps {` (行番号: 7 / 抜粋: "interface GachaBarProps {")
* **エラーハンドリング**: なし
* 根拠: `interface GachaBarProps {` (行番号: 7 / 抜粋: "interface GachaBarProps {")

### `DRAW_RULES`

* **役割**: 引けないときに出す、いつ引けるかの説明。
* 根拠: `const DRAW_RULES: Record<string, string> = {` (行番号: 17 / 抜粋: "const DRAW_RULES: Record<string, string> = {")
* **引数/リクエスト**: 該当なし
* 根拠: `const DRAW_RULES: Record<string, string> = {` (行番号: 17 / 抜粋: "const DRAW_RULES: Record<string, string> = {")
* **戻り値/レスポンス**: `user_id` ごとの文字列
* 根拠: `const DRAW_RULES: Record<string, string> = {` (行番号: 17 / 抜粋: "const DRAW_RULES: Record<string, string> = {")
* **副作用**: なし
* 根拠: `const DRAW_RULES: Record<string, string> = {` (行番号: 17 / 抜粋: "const DRAW_RULES: Record<string, string> = {")
* **エラーハンドリング**: 登録の無い人には説明を出さない
* 根拠: `{DRAW_RULES[user.user_id]}` (行番号: 56 / 抜粋: "{DRAW_RULES[user.user_id]}")

### `GachaBar`

* **役割**: 引けるときは色付きで押せるボタン、引けないときはグレーで押せないボタンを出す。引ける分が無くても、メダルを持っていて今日の上限の前なら「🏅1まいで ガチャが ひけるよ」と出す。上限に達したら「メダルは また あした つかえるよ」を添える。
* 根拠: `const GachaBar: React.FC<GachaBarProps> =` (行番号: 27 / 抜粋: "const GachaBar: React.FC<GachaBarProps> =")
* **引数/リクエスト**: `GachaBarProps`
* 根拠: `const GachaBar: React.FC<GachaBarProps> =` (行番号: 27 / 抜粋: "const GachaBar: React.FC<GachaBarProps> =")
* **戻り値/レスポンス**: ボタン（いつも出す）
* 根拠: `const GachaBar: React.FC<GachaBarProps> =` (行番号: 27 / 抜粋: "const GachaBar: React.FC<GachaBarProps> =")
* **副作用**: 引けるときに押すと `onOpen`、メダルで引くときは `onUseMedal`
* 根拠: `onClick={() => (canUseMedal ? onUseMedal : onOpen)(user)}` (行番号: 46 / 抜粋: "onClick={() => (canUseMedal ? onUseMedal : onOpen)(user)}")
* **エラーハンドリング**: 状態が取れないときは「しらべているよ」と出し、押せない
* 根拠: `else if (!gear) title = 'ガチャが ひけるか しらべているよ';` (行番号: 40 / 抜粋: "else if (!gear) title = 'ガチャが ひけるか しらべているよ';")

## 5. 処理フロー図

```mermaid
flowchart TD
    A(["GachaBar"]) --> B{"状態が取れた?"}
    B -- "いいえ" --> C(["しらべているよ（押せない）"])
    B -- "はい" --> D{"引ける?"}
    D -- "はい" --> E(["ガチャが ひけるよ（押すと開く）"])
    D -- "いいえ" --> G{"メダルを使える?"}
    G -- "はい" --> H(["1まいで ガチャが ひけるよ（押すと確認へ）"])
    G -- "いいえ" --> F(["グレーで、いつ引けるか（押せない）"])
```

## 6. 依存関係図

```mermaid
graph TD
    App --> GachaBar
    FamilyDashboard --> GachaBar
    GachaBar --> useGearState
    GachaBar --> isPictureUser
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 |
| --- | --- | --- |
| 高 | `MY_HOME_SYSTEM/services/quest/gear_service.py` | 引けるかの判定 |

## 8. 保守上の注意点

* 引けるステップを変えるときは `DRAW_RULES` の説明も変える。
* 根拠: `// 引けるようになるところ。判定はサーバー(gear_service.py の _undrawn_dates)が行う。` (行番号: 16 / 抜粋: "// 引けるようになるところ。判定はサーバー(gear_service.py の _undrawn_dates)が行う。")
* 引けないときは全員押せない。大人が集めたおみやげを見られるのも、引けるときだけ。
* 根拠: `disabled={!hasDraw}` (行番号: 36 / 抜粋: "disabled={!hasDraw}")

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
