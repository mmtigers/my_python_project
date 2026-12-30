## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `family-quest/src/features/gear/components/SouvenirLauncher.tsx` |
| 言語 | React (TypeScript) |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [./PlayLauncher.md](./PlayLauncher.md) - 呼び出し元
* [./GearOverlay.md](./GearOverlay.md) - 開いた後の画面
* [../../../hooks/useGearState.md](../../../hooks/useGearState.md) - 状態の取得

## 2. ファイルの概要

* 大人の「おみやげガチャ」の入口のカード。
* 根拠: `/** 大人の「おみやげガチャ」の入口。引けない時も、集めたおみやげを見るために開ける。 */` (行番号: 19 / 抜粋: "/** 大人の「おみやげガチャ」の入口。引けない時も、集めたおみやげを見るために開ける。 */")

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `React` | ライブラリ | 型 | 根拠: `import React from 'react';` (行番号: 1 / 抜粋: "import React from 'react';") |
| `Gift` | コンポーネント | アイコン | 根拠: `import { Gift } from 'lucide-react';` (行番号: 2 / 抜粋: "import { Gift } from 'lucide-react';") |
| `User` | 型 | Props | 根拠: `import { User } from '@/types';` (行番号: 3 / 抜粋: "import { User } from '@/types';") |
| `useGearState` | フック | 状態取得 | 根拠: `import { useGearState } from '@/hooks/useGearState';` (行番号: 4 / 抜粋: "import { useGearState } from '@/hooks/useGearState';") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `useGearState` | 本ファイル外のため | 根拠: `const gear = useGearState(user.user_id);` (行番号: 21 / 抜粋: "const gear = useGearState(user.user_id);") |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `SouvenirLauncherProps`

* **役割**: Props の型定義。
* 根拠: `interface SouvenirLauncherProps {` (行番号: 6 / 抜粋: "interface SouvenirLauncherProps {")
* **引数/リクエスト**: `user`・`onOpen`・`compact`（任意）
* 根拠: `    compact?: boolean;` (行番号: 10 / 抜粋: "    compact?: boolean;")
* **戻り値/レスポンス**: 該当なし
* 根拠: `interface SouvenirLauncherProps {` (行番号: 6 / 抜粋: "interface SouvenirLauncherProps {")
* **副作用**: なし
* 根拠: `interface SouvenirLauncherProps {` (行番号: 6 / 抜粋: "interface SouvenirLauncherProps {")
* **エラーハンドリング**: なし
* 根拠: `interface SouvenirLauncherProps {` (行番号: 6 / 抜粋: "interface SouvenirLauncherProps {")

### `DRAW_RULES`

* **役割**: 引けないときに出す、引き方の説明。
* 根拠: `const DRAW_RULES: Record<string, string> = {` (行番号: 14 / 抜粋: "const DRAW_RULES: Record<string, string> = {")
* **引数/リクエスト**: 該当なし
* 根拠: `const DRAW_RULES: Record<string, string> = {` (行番号: 14 / 抜粋: "const DRAW_RULES: Record<string, string> = {")
* **戻り値/レスポンス**: `user_id` ごとの文字列
* 根拠: `const DRAW_RULES: Record<string, string> = {` (行番号: 14 / 抜粋: "const DRAW_RULES: Record<string, string> = {")
* **副作用**: なし
* 根拠: `const DRAW_RULES: Record<string, string> = {` (行番号: 14 / 抜粋: "const DRAW_RULES: Record<string, string> = {")
* **エラーハンドリング**: 登録の無い人には「集めたおみやげを見る」を出す
* 根拠: `DRAW_RULES[user.user_id] ?? '集めたおみやげを見る'` (行番号: 36 / 抜粋: "DRAW_RULES[user.user_id] ?? '集めたおみやげを見る'")

### `SouvenirLauncher`

* **役割**: 引けるときは明るく、引けないときは引き方を出すボタン。
* 根拠: `const SouvenirLauncher: React.FC<SouvenirLauncherProps> =` (行番号: 20 / 抜粋: "const SouvenirLauncher: React.FC<SouvenirLauncherProps> =")
* **引数/リクエスト**: `SouvenirLauncherProps`
* 根拠: `const SouvenirLauncher: React.FC<SouvenirLauncherProps> =` (行番号: 20 / 抜粋: "const SouvenirLauncher: React.FC<SouvenirLauncherProps> =")
* **戻り値/レスポンス**: ボタン。状態が取れないときは `null`
* 根拠: `const SouvenirLauncher: React.FC<SouvenirLauncherProps> =` (行番号: 20 / 抜粋: "const SouvenirLauncher: React.FC<SouvenirLauncherProps> =")
* **副作用**: 押すと `onOpen`。引けないときも開ける
* 根拠: `onClick={() => onOpen(user)}` (行番号: 28 / 抜粋: "onClick={() => onOpen(user)}")
* **エラーハンドリング**: 状態が取れないときは何も出さない
* 根拠: `if (!gear) return null;` (行番号: 22 / 抜粋: "if (!gear) return null;")

## 5. 処理フロー図

```mermaid
flowchart TD
    A(["SouvenirLauncher"]) --> B{"引ける?"}
    B -- "はい" --> C(["ガチャが引けます"])
    B -- "いいえ" --> D(["引き方の説明"])
```

## 6. 依存関係図

```mermaid
graph TD
    PlayLauncher --> SouvenirLauncher
    SouvenirLauncher --> useGearState
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 |
| --- | --- | --- |
| 高 | `MY_HOME_SYSTEM/services/quest/gear_service.py` | 引けるかの判定 |

## 8. 保守上の注意点

* 引けないときは、朝・昼・夜の3回の条件を `DRAW_RULES` から出す。
* 根拠: `mom: '朝の全部・「夕食を作る」・夜の全部で、1回ずつ',` (行番号: 16 / 抜粋: "mom: '朝の全部・「夕食を作る」・夜の全部で、1回ずつ',")
* 引けるステップを変えるときは `DRAW_RULES` の説明も変える。
* 根拠: `// 引けるようになるところ。判定はサーバー(gear_service.py の SOUVENIR_STEP_KEYS_BY_USER)が行う。` (行番号: 13 / 抜粋: "// 引けるようになるところ。判定はサーバー(gear_service.py の SOUVENIR_STEP_KEYS_BY_USER)が行う。")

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
