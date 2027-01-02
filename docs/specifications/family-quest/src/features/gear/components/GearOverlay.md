## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `family-quest/src/features/gear/components/GearOverlay.tsx` |
| 言語 | React (TypeScript) |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [./GearLauncher.md](./GearLauncher.md) - 入口
* [../../../../App.md](../../../../App.md) - 開閉の状態を持つ側

## 2. ファイルの概要

* **（Issue #1293 で変更）** 中身が開くまで「よみこみちゅう」と「もどる」を出す。
* 遊びのアプリ（歯車は `public/gear/index.html`、涼花のぬいぐるみは `public/nui/index.html`）を全画面の iframe で開く。
* 根拠: ` * 遊びのアプリ(歯車は public/gear/、ぬいぐるみは public/nui/)を全画面の iframe で開く。` (行番号: 36 / 抜粋: " * 遊びのアプリ(歯車は public/gear/、ぬいぐるみは public/nui/)を全画面の iframe で開く。")

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `React` ほかフック | ライブラリ | 状態・参照・副作用 | 根拠: `import React, { useCallback, useEffect, useRef, useState } from 'react';` (行番号: 1 / 抜粋: "import React, { useCallback, useEffect, useRef, useState } from 'react';") |
| `User` | 型 | Props | 根拠: `import { User } from '@/types';` (行番号: 2 / 抜粋: "import { User } from '@/types';") |
| `useQueryClient` | フック | 引いた後の取り直し | 根拠: `import { useQueryClient } from '@tanstack/react-query';` (行番号: 3 / 抜粋: "import { useQueryClient } from '@tanstack/react-query';") |
| `apiClient` | オブジェクト | とくべつガチャを引く | 根拠: `import { apiClient } from '@/lib/apiClient';` (行番号: 4 / 抜粋: "import { apiClient } from '@/lib/apiClient';") |
| `useGearState` | フック | 状態取得 | 根拠: `import { useGearState } from '@/hooks/useGearState';` (行番号: 5 / 抜粋: "import { useGearState } from '@/hooks/useGearState';") |
| `getPlayApp` | 関数 | 開くアプリと名前 | 根拠: `import { getPlayApp } from '@/lib/playApp';` (行番号: 6 / 抜粋: "import { getPlayApp } from '@/lib/playApp';") |
| `holdReload` | 関数 | 遊びのあいだ、更新の再読み込みを待たせる | 根拠: `import { holdReload } from '@/lib/updateReload';` (行番号: 7 / 抜粋: "import { holdReload } from '@/lib/updateReload';") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| 遊びのアプリ本体 | 別のHTMLファイルのため | 根拠: `const app = getPlayApp(user);` (行番号: 43 / 抜粋: "const app = getPlayApp(user);") |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `GearOverlayProps`

* **役割**: Props の型定義。
* 根拠: `interface GearOverlayProps {` (行番号: 9 / 抜粋: "interface GearOverlayProps {")
* **引数/リクエスト**: `user`・`medalCount`・`onClose`・`onUseMedal`・`onLoadError`・`onTimeUp`
* 根拠: `onTimeUp: () => void;` (行番号: 19 / 抜粋: "onTimeUp: () => void;")
* **戻り値/レスポンス**: 該当なし
* 根拠: `interface GearOverlayProps {` (行番号: 9 / 抜粋: "interface GearOverlayProps {")
* **副作用**: なし
* 根拠: `interface GearOverlayProps {` (行番号: 9 / 抜粋: "interface GearOverlayProps {")
* **エラーハンドリング**: なし
* 根拠: `interface GearOverlayProps {` (行番号: 9 / 抜粋: "interface GearOverlayProps {")

### `isGearMessage`

* **役割**: 受け取ったメッセージが歯車アプリの指定の種類かを判定する。
* 根拠: `const isGearMessage = (data: unknown, type: string): boolean =>` (行番号: 31 / 抜粋: "const isGearMessage = (data: unknown, type: string): boolean =>")
* **引数/リクエスト**: `data`・`type`
* 根拠: `const isGearMessage = (data: unknown, type: string): boolean =>` (行番号: 31 / 抜粋: "const isGearMessage = (data: unknown, type: string): boolean =>")
* **戻り値/レスポンス**: `boolean`
* 根拠: `const isGearMessage = (data: unknown, type: string): boolean =>` (行番号: 31 / 抜粋: "const isGearMessage = (data: unknown, type: string): boolean =>")
* **副作用**: なし
* 根拠: `const isGearMessage = (data: unknown, type: string): boolean =>` (行番号: 31 / 抜粋: "const isGearMessage = (data: unknown, type: string): boolean =>")
* **エラーハンドリング**: 想定外の形は `false`
* 根拠: `const isGearMessage = (data: unknown, type: string): boolean =>` (行番号: 31 / 抜粋: "const isGearMessage = (data: unknown, type: string): boolean =>")

### `GearOverlay`

* **役割**: 設定を iframe の `name` で渡して開き、歯車アプリからの合図か、遊べなくなったときに閉じる。とくべつガチャの依頼が来たらAPIで引いて結果を返す。
* 根拠: `const GearOverlay: React.FC<GearOverlayProps> = ({ user, medalCount, onClose, onUseMedal, onLoadError, onTimeUp }) => {` (行番号: 40 / 抜粋: "const GearOverlay: React.FC<GearOverlayProps> = ({ user, medalCount, onClose, onUseMedal, onLoadError, onTimeUp }) => {")
* **引数/リクエスト**: `GearOverlayProps`
* 根拠: `const GearOverlay: React.FC<GearOverlayProps> = ({ user, medalCount, onClose, onUseMedal, onLoadError, onTimeUp }) => {` (行番号: 40 / 抜粋: "const GearOverlay: React.FC<GearOverlayProps> = ({ user, medalCount, onClose, onUseMedal, onLoadError, onTimeUp }) => {")
* **戻り値/レスポンス**: 全画面の `dialog`。状態が取れるまでは iframe を出さない
* 根拠: `{frame !== null && (` (行番号: 147 / 抜粋: "{frame !== null && (")
* **副作用**: `message` の購読、とくべつガチャのAPI呼び出し、遊べなくなったときに保存を頼む `postMessage`
* 根拠: `window.addEventListener('message', handleMessage);` (行番号: 79 / 抜粋: "window.addEventListener('message', handleMessage);")
* **エラーハンドリング**: 同一オリジンかつこの iframe からの合図以外は無視する。保存の返事が来なければ1秒で閉じる。引けなかったときは種類の代わりに `null` を返す
* 根拠: `if (e.origin !== window.location.origin || e.source !== frameRef.current?.contentWindow) return;` (行番号: 74 / 抜粋: "if (e.origin !== window.location.origin || e.source !== frameRef.current?.contentWindow) return;")

### 追加・変更（2027-01-02: 引き終わった画面の「もう1かい」）

* 引ける分が無く、今日の上限の前で、メダルを持っているかを `{gear:1,t:'medal',on}` で遊びへ知らせる。開いたときと、状態が変わるたびに送る。遊びは、ガチャの結果の画面だけで、これに合わせて「🏅1まいで もう1かい ひけるよ」を出し消しする。
* 根拠: `const canUseMedal = gear?.special_draws_left === 0 && !!gear.medal_draws_left_today && medalCount > 0;` (行番号: 104 / 抜粋: "const canUseMedal = gear?.special_draws_left === 0 && !!gear.medal_draws_left_today && medalCount > 0;")
* 遊びから `{gear:1,t:'medal'}` が来たら `onUseMedal` を呼ぶ。確認と、メダルを使う処理は呼び出し側が行う。
* 根拠: `if (isGearMessage(e.data, 'medal')) onUseMedal(user);` (行番号: 77 / 抜粋: "if (isGearMessage(e.data, 'medal')) onUseMedal(user);")
* `user` は開いた時点のもので、引いている間に枚数が変わるため、今の枚数を `medalCount` で受け取る。
* 根拠: `medalCount: number;` (行番号: 12 / 抜粋: "medalCount: number;")

## 5. 処理フロー図

```mermaid
flowchart TD
    A(["GearOverlay"]) --> B["設定を固定して iframe を開く"]
    B --> G{"15秒以内に、もどるボタンのある画面が開く?"}
    G -- "開く" --> C{"閉じるきっかけ"}
    G -- "開かない(1回目)" --> H["/quest_static/ から直接開き直す"]
    H --> G
    G -- "開かない(2回目)" --> I(["onLoadError と onClose"])
    C -- "歯車アプリの合図" --> D(["onClose"])
    C -- "「もう1かい」の合図"  --> J(["onUseMedal"])
    C -- "遊べなくなった" --> E["onTimeUp と保存の依頼"]
    E --> F(["返事または1秒後に onClose"])
```

## 6. 依存関係図

```mermaid
graph TD
    GearOverlay --> useGearState
    GearOverlay --> apiClient
    GearOverlay --> iframe["public/gear/index.html"]
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 |
| --- | --- | --- |
| 高 | `family-quest/public/gear/index.html` | 歯車アプリ本体 |

## 8. 保守上の注意点

* 設定をURLのクエリで渡さないこと。Service Worker のプリキャッシュに一致せず、本体の画面が返る。
* 根拠: ` * 設定は iframe の name で渡す。URLのクエリにすると Service Worker のプリキャッシュに` (行番号: 37 / 抜粋: " * 設定は iframe の name で渡す。URLのクエリにすると Service Worker のプリキャッシュに")
* 遊べる終わりの時刻は、`useGearState` の `playEndsAt`（ミリ秒）を `end` として渡す。遊びの中の残り時間（バー・声かけ・おしまいの画面）もここまでになる。
* 根拠: `end: gear.playEndsAt,` (行番号: 54 / 抜粋: "end: gear.playEndsAt,")
* 設定は開いた時点で固定する。途中で変えると iframe が作り直され、遊びが途切れる。
* 根拠: `// 開いた時点の設定で固定する。遊んでいる途中で日付が変わっても iframe を作り直さない。` (行番号: 47 / 抜粋: "// 開いた時点の設定で固定する。遊んでいる途中で日付が変わっても iframe を作り直さない。")
* 開いているあいだは、新しい版が入っても再読み込みを待たせる。待たせないと、遊びやガチャの途中で勝手に閉じる。
* 根拠: `useEffect(() => holdReload(), []);` (行番号: 117 / 抜粋: "useEffect(() => holdReload(), []);")
* 遊べない時間に開いたとき（ガチャだけ引きに来たとき）は、遊べないことを理由に閉じない。
* iframe の読み込みが終わった時点で、中身に「もどる」ボタン(`id="bk"`)が無ければ、一度だけ Service Worker のスコープ外の `/quest_static/` から開き直す。更新前の Service Worker が残っていると、入れ替わるまで何度開いてもファミクエ本体が返るため。15秒たっても読み込みが終わらないときも同じ扱いにする。それでも開けなければ `onLoadError` を呼んで閉じる（通信エラーの画面には戻る手段が無いため）。遊びのアプリを増やすときは、もどるボタンの id を `bk` にする。
* 根拠: `if (frameRef.current?.contentDocument?.getElementById('bk')) setIsLoaded(true);` (行番号: 98 / 抜粋: "if (frameRef.current?.contentDocument?.getElementById('bk')) setIsLoaded(true);")、`const id = window.setTimeout(handleOpenFailed, LOAD_TIMEOUT_MS);` (行番号: 112 / 抜粋: "const id = window.setTimeout(handleOpenFailed, LOAD_TIMEOUT_MS);")、`const DIRECT_BASE_URL = '/quest_static/';` (行番号: 29 / 抜粋: "const DIRECT_BASE_URL = '/quest_static/';")
* 根拠: `const isTimeUp = frame?.canPlay === true && gear?.can_play === false;` (行番号: 62 / 抜粋: "const isTimeUp = frame?.canPlay === true && gear?.can_play === false;")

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
