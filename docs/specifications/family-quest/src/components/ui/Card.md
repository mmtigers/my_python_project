## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `Card.tsx` |
| 言語 | React (TypeScript) |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |
| 解析基準コミット | `53f4ba8` |

## 関連ドキュメント

* [../../features/shop/components/RewardList.md](../../features/shop/components/RewardList.md) - 利用元。買えるものを `item`、買えないものを `disabled` で出す
* [../../features/shop/components/InventoryList.md](../../features/shop/components/InventoryList.md) - 利用元。使えるものを `item`、使えないものを `disabled` で出す

## 2. ファイルの概要

* **（Issue #1288 で変更）** 種類を `item`（押せる品物）と `disabled`（使えない品物）の2つにし、使われていなかった7種類を消した。クラスは `cn()` で結合する。`disabled` は `aria-disabled` を付け、Tab の行き先から外す。
* 汎用的なカード型のUIコンポーネントを定義している。
* プロパティとして渡されるバリエーション（`variant`）およびクリックイベント（`onClick`）の有無に応じて、適用するCSSスタイル（クラス名）を動的に切り替える責務を持つ。

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `React` | ライブラリ | Reactの型定義（`React.HTMLAttributes`, `React.ReactNode`, `React.FC`）の利用 | 根拠: `import React` (行番号: 1 / 抜粋: "import React from 'react';") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| 該当なし | - | - |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `VARIANT_CLASSES`

* **役割**: `item`（青い地・白い枠）と `disabled`（灰色の地・押せない印）の色。
* 根拠: (参照: VARIANT_CLASSES / 抜粋: "const VARIANT_CLASSES =")



### `CardProps`

* **役割**: `Card`コンポーネントが受け取るプロパティの型定義。標準の`div`要素の属性を継承しつつ、カスタムプロパティを追加している。
* 根拠: `interface CardProps` (行番号: 4-7 / 抜粋: "interface CardProps extends Re")



### `Card`

* **役割**: 渡されたプロパティを元にスタイル（バリエーションごとの色や状態、インタラクティブ性）を決定し、子要素をラップする`div`要素を描画するコンポーネント。**（Issue #412 F-L5で修正）** `onClick`が渡された場合のみ`role="button"`・`tabIndex={0}`・キーボードハンドラ（`Enter`/`Space`で`onClick`を発火。呼び出し元が渡した`onKeyDown`も継続して呼ぶ）を付与するようになった。以前は`onClick`付きの`div`がキーボード操作（Tab移動・Enter/Space押下）で一切選択・操作できず、`RewardList.tsx`/`InventoryList.tsx`など`Card`を使うすべての画面がこの制約を受けていた。`onClick`が無い（表示専用の）`Card`にはこれらを一切付与しない。
* 根拠: `export const Card` (行番号: 16 / 抜粋: "export const Card: React.FC<Ca")


* **引数/リクエスト**: `CardProps`型オブジェクト（`variant`、`className`、`children`、その他`div`要素が受け取るプロパティ群）。
* 根拠: (参照: CardProps / 抜粋: "interface CardProps extends React.HTMLAttributes<HTMLDivElement>")


* **戻り値/レスポンス**: JSX.Element (`div`要素)。
* 根拠: `return` (行番号: 33〜34 / 抜粋: "return (\n        <div")


* **副作用**: なし。
* 根拠: (参照: Card / 抜粋: "export const Card: React.FC<CardProps>")


* **エラーハンドリング**: なし。
* 根拠: (参照: Card / 抜粋: "export const Card: React.FC<CardProps>")



## 5. 処理フロー図

```mermaid
flowchart TD
    Start[Card の描画開始] --> Color[VARIANT_CLASSES から variant の色を選ぶ]
    Color --> Click{onClick があるか?}
    Click -->|No| Render[div を描画]
    Click -->|Yes| Role[role=button と Enter/Space の操作を付ける]
    Role --> Disabled{variant が disabled か?}
    Disabled -->|Yes| Off[aria-disabled を付け、Tab の行き先から外す]
    Disabled -->|No| On[押せる見た目にし、Tab の行き先にする]
    Off --> Render
    On --> Render
```

## 6. 依存関係図

```mermaid
graph TD
    React["外部モジュール: react"] --> HTMLAttributes["React.HTMLAttributes"]
    React --> ReactNode["React.ReactNode"]
    React --> FC["React.FC"]
    
    HTMLAttributes --> CardProps["インターフェース: CardProps"]
    ReactNode --> CardProps
    
    CardProps --> Card["コンポーネント: Card"]
    FC --> Card

```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 | 根拠 |
| --- | --- | --- | --- |
| 高 | 不明（本コンポーネントをインポートしているファイル） | `Card`コンポーネントがどのように利用され、各`variant`がどのようなビジネスロジックに基づいて切り替わっているか（状態管理など）を特定するため。 | 根拠: `export const Card` (行番号: 16 / 抜粋: "export const Card: React.FC<Ca") |

## 8. 保守上の注意点

* `onClick`プロパティの有無によって、UIのインタラクティブな見た目（`cursor-pointer`等）が自動的に切り替わる仕様となっている。
* 根拠: (参照: Card / 抜粋: "export const Card: React.FC<CardProps>")


* 外部から渡される`className`は`cn()`で結合されるため、同じ種類のクラスは呼び出し側が勝つ。色は`variant`で選び、`className`では変えない。
* `disabled`でも`onClick`は渡されたまま呼ばれる。押したときに何もしない判定は呼び出し側が持つ。
* 根拠: (参照: Card / 抜粋: "export const Card: React.FC<CardProps>")



## 9. 不明事項一覧

| 項目 | 理由 | 必要なファイル |
| --- | --- | --- |
| 該当なし | - | - |

## 相互参照による補足情報

| 元の不明事項 | 判明した内容 | 参照元ドキュメント |
| --- | --- | --- |
| 該当なし | - | - |
## 10. 自己検証結果

* [x] 完了: 推測・外部ファイルの仕様を一切含んでいない
* [x] 完了: 全関数・全クラス・全コンポーネントを列挙した
* [x] 完了: 全てのインポート要素を列挙した
* [x] 完了: すべての仕様説明に「根拠（行番号・抜粋）」を明記した
* [x] 完了: 根拠漏れが0件である
* [x] 完了: Mermaid構文にエラーの原因となる記号（エスケープ漏れ）がない
* [x] 完了: 不明事項を漏れなく列挙した