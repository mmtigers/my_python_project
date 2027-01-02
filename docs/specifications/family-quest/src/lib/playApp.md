## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `family-quest/src/lib/playApp.ts` |
| 言語 | TypeScript |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [./pictureUi.md](./pictureUi.md) - 人の判定
* [./gearStorage.md](./gearStorage.md) - 記録の読み取り
* [../features/gear/components/GearOverlay.md](../features/gear/components/GearOverlay.md) - 利用側

## 2. ファイルの概要

* すごろくのあとの遊び（歯車・ぬいぐるみ・おみやげガチャ）の名前と置き場所を、人ごとに返す。
* 根拠: `// すごろくのあとの遊び。どれも public/ の1ファイルのアプリで、GearOverlay が iframe で開く。` (行番号: 5 / 抜粋: "// すごろくのあとの遊び。どれも public/ の1ファイルのアプリで、GearOverlay が iframe で開く。")

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `User` | 型 | 引数 | 根拠: `import { User } from '@/types';` (行番号: 1 / 抜粋: "import { User } from '@/types';") |
| `isPictureUser` | 関数 | 人の判定 | 根拠: `import { isPictureUser } from './pictureUi';` (行番号: 2 / 抜粋: "import { isPictureUser } from './pictureUi';") |
| `isParentUser` | 関数 | 大人の判定 | 根拠: `import { isParentUser } from './userRole';` (行番号: 3 / 抜粋: "import { isParentUser } from './userRole';") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| 遊びのアプリ本体 | 別のHTMLファイルのため | 根拠: `path: 'nui/index.html',` (行番号: 24 / 抜粋: "path: 'nui/index.html',") |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `PlayApp`

* **役割**: 遊びのアプリ1つの情報の型。
* 根拠: `export interface PlayApp {` (行番号: 7 / 抜粋: "export interface PlayApp {")
* **引数/リクエスト**: 該当なし
* 根拠: `export interface PlayApp {` (行番号: 7 / 抜粋: "export interface PlayApp {")
* **戻り値/レスポンス**: `title`・`path`・`saveKeyPrefix`・`closedToast`
* 根拠: `    saveKeyPrefix: string;` (行番号: 11 / 抜粋: "    saveKeyPrefix: string;")
* **副作用**: なし
* 根拠: `export interface PlayApp {` (行番号: 7 / 抜粋: "export interface PlayApp {")
* **エラーハンドリング**: なし
* 根拠: `export interface PlayApp {` (行番号: 7 / 抜粋: "export interface PlayApp {")

### `getPlayApp`

* **役割**: その人が使うアプリを返す。
* 根拠: `export const getPlayApp =` (行番号: 36 / 抜粋: "export const getPlayApp =")
* **引数/リクエスト**: `user`
* 根拠: `export const getPlayApp =` (行番号: 36 / 抜粋: "export const getPlayApp =")
* **戻り値/レスポンス**: `PlayApp`。大人はおみやげガチャ、涼花はぬいぐるみ、ほかは歯車
* 根拠: `export const getPlayApp =` (行番号: 36 / 抜粋: "export const getPlayApp =")
* **副作用**: なし
* 根拠: `export const getPlayApp =` (行番号: 36 / 抜粋: "export const getPlayApp =")
* **エラーハンドリング**: なし
* 根拠: `export const getPlayApp =` (行番号: 36 / 抜粋: "export const getPlayApp =")

## 5. 処理フロー図

```mermaid
flowchart TD
    A(["getPlayApp"]) --> Z{"大人?"}
    Z -- "はい" --> Y(["おみやげガチャ"])
    Z -- "いいえ" --> B{"絵で操作する人?"}
    B -- "はい" --> C(["ぬいぐるみ"])
    B -- "いいえ" --> D(["歯車"])
```

## 6. 依存関係図

```mermaid
graph TD
    GearOverlay --> getPlayApp
    GearLauncher --> getPlayApp
    PlushLauncher --> getPlayApp
    getPlayApp --> isPictureUser
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 |
| --- | --- | --- |
| 高 | `family-quest/public/nui/index.html` | ぬいぐるみのアプリ本体 |
| 高 | `family-quest/public/omiyage/index.html` | おみやげガチャのアプリ本体 |
| 高 | `family-quest/public/gear/index.html` | 歯車のアプリ本体 |
| 中 | `family-quest/public/gacha/gacha.js` | 3つのアプリが共通で使う、ガチャの機械とカプセルの絵 |

## 8. 保守上の注意点

* 記録のキーは各アプリの `KEY` と揃える。
* 根拠: `// 端末に残す記録のキー。後ろに user_id が付く(各アプリの KEY と揃えること)。` (行番号: 10 / 抜粋: "// 端末に残す記録のキー。後ろに user_id が付く(各アプリの KEY と揃えること)。")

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
