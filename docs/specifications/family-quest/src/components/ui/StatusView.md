## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | StatusView.tsx |
| 言語 | React (TypeScript) |

## 関連ドキュメント

* [./Button.md](./Button.md) - 「もう一度ためす」に使うボタン
* [../../features/shop/components/InventoryList.md](../../features/shop/components/InventoryList.md) - 読み込み中・空・エラーのすべてで使う呼び出し元

## 2. ファイルの概要

* 読み込み中・空・エラーの表示を1つにまとめた部品（Issue #1293）。画面ごとに言葉や形が変わらないようにする。
* `App`（起動中）・`InventoryList`・`RewardList`・`FamilyLog` が使う。

## 3. 主要要素の定義

### `StatusView`

* 根拠: (参照: StatusView / 抜粋: "export const StatusView: React.FC<StatusViewProps>")

| 引数 | 内容 |
| --- | --- |
| `kind` | `loading`（回転を出す）/ `empty` / `error` |
| `title` | 何が起きているか。必ず文字で出す（回転が止まっても分かるように） |
| `text` | 次にどうするか（任意） |
| `icon` | 絵文字（任意。`loading` では使わない） |
| `onRetry` | 渡すと「もう一度ためす」ボタンを出す |

* 読み上げ: `error` は `role="alert"`、それ以外は `role="status"`。
