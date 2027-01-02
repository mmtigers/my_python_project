## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | queryClient.ts |
| 言語 | TypeScript (React環境を想定) |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

- [main.md](../../main.md) — `QueryClientProvider`に`queryClient`インスタンスを渡すエントリーポイント。
- [useGameData.md](../hooks/useGameData.md) — `useQuery`/`useMutation`を通じて本インスタンスの既定設定（`staleTime`, `retry`等）の影響を受ける主要な利用元。

## 2. ファイルの概要

* `@tanstack/react-query` ライブラリの `QueryClient` を初期化し、システム全体で適用されるデータフェッチングのデフォルト動作（再試行回数、キャッシュ期限、ウィンドウフォーカス時の動作）を定義したインスタンスをエクスポートする。
* 根拠: [queryClient] (行番号: 3〜19 / 抜粋: "export const queryClient = new")



## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `QueryClient` | クラス | `queryClient`インスタンスを生成するため | 根拠: [import文] (行番号: 1〜1 / 抜粋: "import { QueryClient } from ") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| 該当なし | ファイル単体で設定オブジェクトの生成として完結しているため。 | 根拠: [ファイル全体] (行番号: 1〜19 / 抜粋: "import { QueryClient } ...") |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `queryClient`

* **役割**: アプリケーション全体で利用するデフォルトオプション（失敗時のリトライ1回、キャッシュの鮮度判定時間60秒、画面フォーカス復帰時の自動再取得**有効**）を適用した`QueryClient`インスタンスを保持・提供する。**（Issue #803で変更）** 以前は `refetchOnWindowFocus: false` だった。
* 根拠: [queryClient定義全体] (行番号: 3〜19 / 抜粋: "export const queryClient = new")


* **引数/リクエスト**: 該当なし（定数定義のため）
* 根拠: [queryClient] (行番号: 3〜3 / 抜粋: "export const queryClient = new")


* **戻り値/レスポンス**: `QueryClient` クラスのインスタンス
* 根拠: [queryClient] (行番号: 3〜3 / 抜粋: "new QueryClient({")


* **副作用**: なし
* 根拠: [ファイル全体] (行番号: 1〜19 / 抜粋: "export const queryClient = new")


* **エラーハンドリング**: なし
* 根拠: [ファイル全体] (行番号: 1〜19 / 抜粋: "export const queryClient = new")



## 5. 処理フロー図

```mermaid
flowchart TD
    Start([Start]) --> InitConfig{"デフォルト設定の定義"}
    InitConfig --> SetRetry["retry: 1 (再試行1回)"]
    InitConfig --> SetStaleTime["staleTime: 60000 (60秒)"]
    InitConfig --> SetRefetch["refetchOnWindowFocus: true (#803)"]
    SetRetry & SetStaleTime & SetRefetch --> CreateInstance["外部：QueryClient() のインスタンス化"]
    CreateInstance --> Export["queryClientとしてエクスポート"]
    Export --> End([End])

```

## 6. 依存関係図

```mermaid
graph TD
    subgraph 外部ライブラリ
        RQ["@tanstack/react-query"]
    end
    subgraph 対象ファイル: queryClient.ts
        QC["queryClient (インスタンス)"]
    end
    subgraph 外部ファイル
        Unknown["不明（このファイルをimportするファイル）"]
    end

    RQ -->|QueryClientクラスを提供| QC
    QC -->|export| Unknown

```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 | 根拠 |
| --- | --- | --- | --- |
| 高 | `App.tsx` または `main.tsx` (エントリーポイント) | エクスポートされた `queryClient` が `QueryClientProvider` に渡され、アプリケーション全体に適用されている箇所を特定するため。 | 根拠: [queryClientのエクスポート] (行番号: 3〜3 / 抜粋: "export const queryClient = new") |

## 8. 保守上の注意点

* `staleTime: 1000 * 60` により、デフォルトで取得したデータは60秒間「新鮮（staleではない）」とみなされ、その間は再フェッチが発生しない設定となっている。
* 根拠: [staleTime設定] (行番号: 7〜7 / 抜粋: "staleTime: 1000 * 60,")


* **（Issue #803で変更）** `refetchOnWindowFocus: true`（React Queryの既定値）により、ユーザーが別のタブやウィンドウから戻ってきた際に自動でデータが再取得される。以前は `false` で無効化されていたが、無効化した理由はコミット（React Query移行時の `8ec87bf2`）にもコメントにも記録が無かった。モバイルのバックグラウンドタブは各クエリの `refetchInterval` のタイマーごと凍結されるため、`false` のままでは「タブを離れる→タイマー停止→タブに戻っても再取得しない」という経路が残り、復帰直後に古いデータが表示され続ける（実機で1時間半前の残高が表示された）。再取得は `staleTime` を過ぎたクエリに限られるため、タブの往復が多くてもリクエストは増えすぎない。回帰テストは `src/lib/queryClient.test.ts`。
* **（2027-01-02 総点検で追加）** 送信（mutation）の既定に `networkMode: 'always'` を足した。React Query v5 の既定 `'online'` では、端末がオフラインになると送信が「保留」になって失敗もせず、購入の確認ダイアログ（`ConfirmModal`。送信中はキャンセル・閉じるが効かない）が閉じられないまま固まり、つながった時点で確認なしに購入が通っていた。クエスト完了・アイテムの使用・承認も、あとの時刻で送られていた。`'always'` ではすぐに `fetch` が失敗し、`apiClient` の「通信エラーが発生しました」の案内が出る。回帰テストは同じ `src/lib/queryClient.test.ts`。
* 根拠: [refetchOnWindowFocus設定] (行番号: 8〜16 / 抜粋: "refetchOnWindowFocus: true,")


* `retry: 1` により、デフォルトではAPI通信等のクエリ失敗時に1回だけ自動再試行される。
* 根拠: [retry設定] (行番号: 6〜6 / 抜粋: "retry: 1,")



## 9. 不明事項一覧

| 項目 | 理由 | 必要なファイル |
| --- | --- | --- |
| `queryClient`の利用箇所 | このファイルはエクスポートのみを行っており、どこでプロバイダーとして適用されているか不明であるため。 | アプリケーションのルートコンポーネントまたはエントリーポイントとなるファイル（例: `App.tsx`, `index.tsx` など） |

## 相互参照による補足情報

| 元の不明事項 | 判明した内容 | 参照元ドキュメント |
| --- | --- | --- |
| `queryClient`の利用箇所 | `main.md`の解析によれば、`queryClient`は`main.tsx`のエントリーポイントで`QueryClientProvider`に渡され、`window.location.pathname`が`/camera`を含むかどうかで`CameraDashboard`または`App`のいずれかをラップする形でアプリ全体に適用されているとされている。 | `../../main.md` |

## 10. 自己検証結果

* [x] 推測・外部ファイルの仕様を一切含んでいない
* [x] 全関数・全クラス・全コンポーネントを列挙した
* [x] 全てのインポート要素を列挙した
* [x] すべての仕様説明に「根拠（行番号・抜粋）」を明記した
* [x] 根拠漏れが0件である
* [x] Mermaid構文にエラーの原因となる記号（エスケープ漏れ）がない
* [x] 不明事項を漏れなく列挙した

完了