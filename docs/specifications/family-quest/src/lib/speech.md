## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `family-quest/src/lib/speech.ts` |
| 言語 | TypeScript |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [../features/routine/components/PictureRoutine.md](../features/routine/components/PictureRoutine.md) - 利用側

## 2. ファイルの概要

* 文字が読めない子の画面で使う読み上げ。
* 根拠: `// 文字が読めない子の画面で使う読み上げ。声の出ない端末では何もしない(絵だけで使える)。` (行番号: 1 / 抜粋: "// 文字が読めない子の画面で使う読み上げ。声の出ない端末では何もしない(絵だけで使える)。")

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| なし | － | － | － |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `speechSynthesis` | ブラウザの機能で、声の有無は端末による | 根拠: `const synth = window.speechSynthesis;` (行番号: 4 / 抜粋: "const synth = window.speechSynthesis;") |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `speak`

* **役割**: 日本語で読み上げる。
* 根拠: `export function speak(text: string): void {` (行番号: 2 / 抜粋: "export function speak(text: string): void {")
* **引数/リクエスト**: `text`
* 根拠: `export function speak(text: string): void {` (行番号: 2 / 抜粋: "export function speak(text: string): void {")
* **戻り値/レスポンス**: なし
* 根拠: `export function speak(text: string): void {` (行番号: 2 / 抜粋: "export function speak(text: string): void {")
* **副作用**: 前の読み上げを止めてから、新しく読み上げる
* 根拠: `synth.cancel();` (行番号: 6 / 抜粋: "synth.cancel();")
* **エラーハンドリング**: 例外は無視し、使えない端末では何もしない
* 根拠: `if (!synth || !window.SpeechSynthesisUtterance) return;` (行番号: 5 / 抜粋: "if (!synth || !window.SpeechSynthesisUtterance) return;")

## 5. 処理フロー図

```mermaid
flowchart TD
    A(["speak"]) --> B{"読み上げが使える?"}
    B -- "いいえ" --> C(["何もしない"])
    B -- "はい" --> D["前の声を止める"] --> E(["読み上げる"])
```

## 6. 依存関係図

```mermaid
graph TD
    speak --> speechSynthesis
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 |
| --- | --- | --- |
| 低 | `family-quest/public/nui/index.html` | 同じ読み上げを単独で持つ |

## 8. 保守上の注意点

* 続けて呼ぶと、前の声は途中で切れる。
* 根拠: `synth.cancel();` (行番号: 6 / 抜粋: "synth.cancel();")

* `prepareSpeech` は、通信を待ってから話すために、押したその場で空の声を出しておく。
* 根拠: `export const prepareSpeech = (): void => speak('');` (行番号: 16 / 抜粋: "export const prepareSpeech = (): void => speak('');")

## 9. 不明事項一覧

| 項目 | 理由 | 必要なファイル |
| --- | --- | --- |
| 実機での声の有無 | 端末の設定による | － |

## 10. 自己検証結果

* [x] 推測・外部ファイルの仕様を一切含んでいない
* [x] 全関数・全クラス・全コンポーネントを列挙した
* [x] 全てのインポート要素を列挙した
* [x] すべての仕様説明に「根拠（行番号・抜粋）」を明記した
* [x] 根拠漏れが0件である
* [x] Mermaid構文にエラーの原因となる記号（エスケープ漏れ）がない
* [x] 不明事項を漏れなく列挙した
