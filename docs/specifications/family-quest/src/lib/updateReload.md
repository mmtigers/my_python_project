## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `family-quest/src/lib/updateReload.ts` |
| 言語 | TypeScript |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [../../main.md](../../main.md) - 再読み込みを頼む側
* [../features/gear/components/GearOverlay.md](../features/gear/components/GearOverlay.md) - 待たせる側

## 2. ファイルの概要

* 新しい版が入ったときの自動の再読み込みを、途中で消えると困る操作のあいだだけ待たせる。
* 根拠: `// 新しい版が入ったときの自動の読み直し(main.tsx の controllerchange)を、途中で消えると困る操作のあいだだけ待たせる。` (行番号: 1 / 抜粋: "// 新しい版が入ったときの自動の読み直し(main.tsx の controllerchange)を、途中で消えると困る操作のあいだだけ待たせる。")

## 3. 外部依存関係

### インポート一覧

該当なし

### ブラックボックスとなる外部要素

該当なし

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `MAX_HOLD_MS`

* **役割**: 1回の待機の上限（30分）。
* 根拠: `export const MAX_HOLD_MS = 30 * 60 * 1000;` (行番号: 5 / 抜粋: "export const MAX_HOLD_MS = 30 * 60 * 1000;")

### `requestReload`

* **役割**: 待たせている操作が無ければすぐ再読み込みし、あれば終わってから1回だけ行う。
* 根拠: `export function requestReload(reload: () => void = () => window.location.reload()): void {` (行番号: 11 / 抜粋: "export function requestReload(reload: () => void = () => window.location.reload()): void {")
* **引数/リクエスト**: `reload`（再読み込みの実体。テストで差し替える）
* 根拠: `export function requestReload(reload: () => void = () => window.location.reload()): void {` (行番号: 11 / 抜粋: "export function requestReload(reload: () => void = () => window.location.reload()): void {")
* **戻り値/レスポンス**: なし
* 根拠: `export function requestReload(reload: () => void = () => window.location.reload()): void {` (行番号: 11 / 抜粋: "export function requestReload(reload: () => void = () => window.location.reload()): void {")
* **副作用**: ページの再読み込み、または予約
* 根拠: `else pendingReload = reload;` (行番号: 13 / 抜粋: "else pendingReload = reload;")
* **エラーハンドリング**: なし
* 根拠: `export function requestReload(reload: () => void = () => window.location.reload()): void {` (行番号: 11 / 抜粋: "export function requestReload(reload: () => void = () => window.location.reload()): void {")

### `holdReload`

* **役割**: 再読み込みを待たせる。上限の時間がたつと自動で解除する。
* 根拠: `const timer = window.setTimeout(release, MAX_HOLD_MS);` (行番号: 30 / 抜粋: "const timer = window.setTimeout(release, MAX_HOLD_MS);")
* **引数/リクエスト**: なし
* 根拠: `export function holdReload(): () => void {` (行番号: 17 / 抜粋: "export function holdReload(): () => void {")
* **戻り値/レスポンス**: 解除する関数。最後の1つが解除されたとき、予約があれば再読み込みする
* 根拠: `if (holdCount > 0 || !pendingReload) return;` (行番号: 25 / 抜粋: "if (holdCount > 0 || !pendingReload) return;")
* **副作用**: モジュール内の件数の増減、タイマーの登録と解除
* 根拠: `holdCount += 1;` (行番号: 18 / 抜粋: "holdCount += 1;")
* **エラーハンドリング**: 同じ解除関数を2回呼んでも1回分しか数えない
* 根拠: `if (released) return;` (行番号: 21 / 抜粋: "if (released) return;")

## 5. 処理フロー図

```mermaid
flowchart TD
    A(["requestReload"]) --> B{"待たせている操作がある?"}
    B -- "無い" --> C(["再読み込み"])
    B -- "ある" --> D["予約する"]
    D --> E["全部解除、または30分経過"]
    E --> C
```

## 6. 依存関係図

```mermaid
graph TD
    main --> updateReload
    GearOverlay --> updateReload
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 |
| --- | --- | --- |
| 高 | `family-quest/src/main.tsx` | 再読み込みを頼む側 |

## 8. 保守上の注意点

* 上限を無くさないこと。開きっぱなしの端末が古い版のまま残る。
* 根拠: `// 開きっぱなしの端末が古い版のまま残らないよう、待たせるのはこの時間まで(1日に遊べる時間より長くする)。` (行番号: 4 / 抜粋: "// 開きっぱなしの端末が古い版のまま残らないよう、待たせるのはこの時間まで(1日に遊べる時間より長くする)。")

## 9. 不明事項一覧

| 項目 | 理由 | 必要なファイル |
| --- | --- | --- |
| なし | － | － |

## 10. 自己検証結果

* [x] 推測・外部ファイルの仕様を一切含んでいない
* [x] 全関数を列挙した
* [x] すべての仕様説明に「根拠（行番号・抜粋）」を明記した
* [x] Mermaid構文にエラーの原因となる記号（エスケープ漏れ）がない
* [x] 不明事項を漏れなく列挙した
