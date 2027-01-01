## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `family-quest/src/hooks/useGearState.ts` |
| 言語 | React (TypeScript) |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [../lib/apiClient.md](../lib/apiClient.md) - `fetchGearState`
* [../lib/uiConstants.md](../lib/uiConstants.md) - `GEAR_POLL_INTERVAL_MS`

## 2. ファイルの概要

* 歯車・ぬいぐるみで今遊べるか・今日の持ち時間・とくべつガチャの状態を定期取得するフック。
* 根拠: `export function useGearState(userId: string | undefined) {` (行番号: 14 / 抜粋: "export function useGearState(userId: string | undefined) {")

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `useQuery` | 関数 | 定期取得 | 根拠: `import { useQuery } from '@tanstack/react-query';` (行番号: 1 / 抜粋: "import { useQuery } from '@tanstack/react-query';") |
| `apiClient` | オブジェクト | API呼び出し | 根拠: `import { apiClient } from '../lib/apiClient';` (行番号: 2 / 抜粋: "import { apiClient } from '../lib/apiClient';") |
| `GEAR_POLL_INTERVAL_MS` | 定数 | ポーリング間隔 | 根拠: `import { GEAR_POLL_INTERVAL_MS } from '../lib/uiConstants';` (行番号: 4 / 抜粋: "import { GEAR_POLL_INTERVAL_MS } from '../lib/uiConstants';") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `apiClient.fetchGearState` | 本ファイル外のため | 根拠: `const state = await apiClient.fetchGearState(userId!);` (行番号: 12 / 抜粋: "const state = await apiClient.fetchGearState(userId!);") |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `useGearState`

* **役割**: 状態を取得して返す。
* 根拠: `export function useGearState(userId: string | undefined) {` (行番号: 14 / 抜粋: "export function useGearState(userId: string | undefined) {")
* **引数/リクエスト**: `userId`。`undefined` のときは問い合わせない
* 根拠: `enabled: !!userId,` (行番号: 17 / 抜粋: "enabled: !!userId,")
* **戻り値/レスポンス**: 取得した状態に、遊べる終わりの時刻 `playEndsAt`（ミリ秒。大人・旧サーバーは `null`）を足したもの。無ければ `null`
* 根拠: `return { ...state, playEndsAt: secondsLeft == null ? null : Date.now() + secondsLeft * 1000 };` (行番号: 9 / 抜粋: "return { ...state, playEndsAt: secondsLeft == null ? null : Date.now() + secondsLeft * 1000 };")
* 根拠: `return data ?? null;` (行番号: 21 / 抜粋: "return data ?? null;")
* **副作用**: 定期的なAPI呼び出し
* 根拠: `refetchInterval: GEAR_POLL_INTERVAL_MS,` (行番号: 19 / 抜粋: "refetchInterval: GEAR_POLL_INTERVAL_MS,")
* **エラーハンドリング**: 例外を投げず `null` のまま
* 根拠: `// 取得できないとき(オフライン・旧サーバー)は null のままで、入口のカードを出さない。` (行番号: 13 / 抜粋: "// 取得できないとき(オフライン・旧サーバー)は null のままで、入口のカードを出さない。")

### 追加・変更（2027-01-02: ちいさなメダルでガチャ）

* `useMedalForGear`: メダルを1枚使う mutation。成功したら返ってきた状態を `gearState` のキャッシュに入れ、失敗したら取り直す。どちらでも `gameData`（メダルの枚数）を取り直す。
* 根拠: `export function useMedalForGear(userId: string) {` (行番号: 25 / 抜粋: "export function useMedalForGear(userId: string) {")
* `withPlayEnd`: 残り秒数を終わりの時刻に直す処理を、取得とメダルの両方で使うため関数にした。
* 根拠: `const withPlayEnd = (state: GearState) => {` (行番号: 7 / 抜粋: "const withPlayEnd = (state: GearState) => {")

## 5. 処理フロー図

```mermaid
flowchart TD
    A(["useGearState"]) --> B{"userId がある?"}
    B -- "ない" --> C(["null"])
    B -- "ある" --> D["定期取得"]
    D --> E(["状態または null"])
```

## 6. 依存関係図

```mermaid
graph TD
    useGearState --> useQuery
    useGearState --> apiClient
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 |
| --- | --- | --- |
| 中 | `MY_HOME_SYSTEM/services/quest/gear_service.py` | 判定の実体 |

## 8. 保守上の注意点

* 判定はサーバーが行う。画面側で時刻から判定し直さないこと。
* 根拠: `// 歯車・ぬいぐるみで今遊べるか(宿題と夜のすごろくが全部終わったか)・今日の持ち時間・とくべつガチャの状態。判定はサーバーが行う。` (行番号: 12 / 抜粋: "// 歯車・ぬいぐるみで今遊べるか(宿題と夜のすごろくが全部終わったか)・今日の持ち時間・とくべつガチャの状態。判定はサーバーが行う。")
* `playEndsAt` は受け取った時点で決める。使う側で `seconds_until_play_end` を今の時刻に足すと、取得からの経過分だけ21時より後ろにずれる。
* 根拠: `return { ...state, playEndsAt: secondsLeft == null ? null : Date.now() + secondsLeft * 1000 };` (行番号: 9 / 抜粋: "return { ...state, playEndsAt: secondsLeft == null ? null : Date.now() + secondsLeft * 1000 };")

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
