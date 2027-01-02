## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `family-quest/src/features/gear/components/MedalDrawDialog.tsx` |
| 言語 | React (TypeScript) |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [../../../../App.md](../../../../App.md) - 呼び出し元
* [./GearOverlay.md](./GearOverlay.md) - 入口（引き終わった画面の「もう1かい」）
* [../../../hooks/useGearState.md](../../../hooks/useGearState.md) - `useMedalForGear`

## 2. ファイルの概要

* ちいさなメダルを1枚使って、ガチャを1回引くかを確認するダイアログ。
* 根拠: `/** ちいさなメダルを1枚使って、ガチャを1回引くかの確認(要件確認済み、2027-01-02)。 */` (行番号: 14 / 抜粋: "/** ちいさなメダルを1枚使って、ガチャを1回引くかの確認(要件確認済み、2027-01-02)。 */")

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `React` | ライブラリ | 型 | 根拠: `import React from 'react';` (行番号: 1 / 抜粋: "import React from 'react';") |
| `User` | 型 | Props | 根拠: `import { User } from '@/types';` (行番号: 2 / 抜粋: "import { User } from '@/types';") |
| `Button` | コンポーネント | ボタン | 根拠: `import { Button } from '@/components/ui/Button';` (行番号: 3 / 抜粋: "import { Button } from '@/components/ui/Button';") |
| `Modal` | コンポーネント | ダイアログの枠 | 根拠: `import { Modal } from '@/components/ui/Modal';` (行番号: 4 / 抜粋: "import { Modal } from '@/components/ui/Modal';") |
| `useMedalForGear` | フック | メダルを使うAPIの呼び出し | 根拠: `import { useMedalForGear } from '@/hooks/useGearState';` (行番号: 5 / 抜粋: "import { useMedalForGear } from '@/hooks/useGearState';") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `useMedalForGear` | 本ファイル外のため | 根拠: `const { mutate, isPending, isSuccess, error } = useMedalForGear(user.user_id);` (行番号: 16 / 抜粋: "const { mutate, isPending, isSuccess, error } = useMedalForGear(user.user_id);") |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `MedalDrawDialogProps`

* **役割**: Props の型定義。`user`・`onClose`・`onExchanged`（メダルを使えたとき）。
* 根拠: `interface MedalDrawDialogProps {` (行番号: 7 / 抜粋: "interface MedalDrawDialogProps {")

### `MedalDrawDialog`

* **役割**: 絵と文で確認し、「はい」でメダルを使う。
* 根拠: `const MedalDrawDialog: React.FC<MedalDrawDialogProps> = ({ user, onClose, onExchanged }) => {` (行番号: 15 / 抜粋: "const MedalDrawDialog: React.FC<MedalDrawDialogProps> = ({ user, onClose, onExchanged }) => {")
* **引数/リクエスト**: `MedalDrawDialogProps`
* 根拠: `const MedalDrawDialog: React.FC<MedalDrawDialogProps> = ({ user, onClose, onExchanged }) => {` (行番号: 15 / 抜粋: "const MedalDrawDialog: React.FC<MedalDrawDialogProps> = ({ user, onClose, onExchanged }) => {")
* **戻り値/レスポンス**: ダイアログ
* 根拠: `<Modal isOpen onClose={onClose} title="メダルで ガチャ" preventClose={isPending}>` (行番号: 19 / 抜粋: "<Modal isOpen onClose={onClose} title="メダルで ガチャ" preventClose={isPending}>")
* **副作用**: 「はい」で `mutate` を呼び、成功したら `onExchanged`。送信中と成功した後は押せない
* 根拠: `onClick={() => mutate(undefined, { onSuccess: () => onExchanged(user) })}` (行番号: 29 / 抜粋: "onClick={() => mutate(undefined, { onSuccess: () => onExchanged(user) })}")
* **エラーハンドリング**: 理由をダイアログの中に出し、もう一度押せる
* 根拠: `{error && <p role="alert" className="mb-4 font-bold">{error.message}</p>}` (行番号: 24 / 抜粋: "{error && <p role="alert" className="mb-4 font-bold">{error.message}</p>}")

## 5. 処理フロー図

```mermaid
flowchart TD
    A(["MedalDrawDialog"]) --> B{"はい?"}
    B -- "いいえ" --> C(["onClose"])
    B -- "はい" --> D["mutate"]
    D --> E{"使えた?"}
    E -- "はい" --> F(["onExchanged"])
    E -- "いいえ" --> G["理由を出す"]
    G --> B
```

## 6. 依存関係図

```mermaid
graph TD
    App --> MedalDrawDialog
    MedalDrawDialog --> Modal
    MedalDrawDialog --> Button
    MedalDrawDialog --> useMedalForGear
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 |
| --- | --- | --- |
| 高 | `MY_HOME_SYSTEM/services/quest/gear_service.py` | メダルを使えるかの判定 |

## 8. 保守上の注意点

* 1回の枚数を変えるときは、本文と、遊びの画面（`public/gear/`・`public/nui/`・`public/omiyage/`）の「もう1かい」の文言、サーバーの処理をそろえて変える。

## 9. 不明事項一覧

| 項目 | 理由 | 必要なファイル |
| --- | --- | --- |
| なし | － | － |
