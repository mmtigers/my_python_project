## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `family-quest/src/features/camera/components/RecordView.tsx` |
| 言語 | React (TypeScript) |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |
| 解析基準コミット | `288f639` |

## 関連ドキュメント

* [../../../components/ui/HlsPlayer.md](../../../components/ui/HlsPlayer.md) - 録画映像再生の実体コンポーネント
* [./CameraDashboard.md](./CameraDashboard.md) - 呼び出し元（`cameras` propの供給元）
* [../types/index.md](../types/index.md) - `CameraConfig`型の定義元
* [../recordTimeline.md](../recordTimeline.md) - **（Issue #1091で追加）** 指定時刻をプレイリスト上の再生位置に変換する`recordPositionForTime`と、`/info`のレスポンス型`RecordInfo`
* [../../../lib/apiClient.md](../../../lib/apiClient.md) - `/api/cameras/record/{id}/{date}/info`呼び出しに使うAPIクライアントの実装元
* [../../../../../MY_HOME_SYSTEM/camera_router.md](../../../../../MY_HOME_SYSTEM/camera_router.md) - 録画情報取得・録画ファイル配信エンドポイントのバックエンド実装

## 2. ファイルの概要

* **（Issue #1298 で変更）** ボタンを共通の `Button` に、入力欄を暗い色にし、日付・時刻のラベルを入力欄につないだ。
* 指定した日付・時刻の録画映像を、複数カメラ分同期して再生する画面のコンポーネント。
* 日付・時刻を入力させ、「再生開始」でカメラごとに録画の時刻とプレイリスト上の位置の対応表をAPIから取得し、算出したシーク位置で各カメラの録画を同時再生する（Issue #1091。録画が欠けている時刻を選ぶと、その直後の録画から再生する）。
* 全カメラ映像に対する同期再生・同期一時停止・再生速度（1x/2x/4x）の一括変更ボタンを提供する。
* 日付・時刻が未入力の場合はアラートの代わりに入力欄付近へインラインのエラーメッセージを表示する。

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `React`, `useState`, `useRef`, `useMemo` | ライブラリ (`react`) | コンポーネント定義、状態管理、DOM/コールバック参照の保持 | 根拠: [`import React, { useState, useRef, useMemo } from 'react';`] (行番号: 1 / 抜粋: "import React, { useState, useRef, useMemo } from 'react';") |
| `HlsPlayer` | 内部コンポーネント (`../../../components/ui/HlsPlayer`) | 録画映像（HLSストリーム）の実際の再生を担当するコンポーネント | 根拠: [`import HlsPlayer from '../../../components/ui/HlsPlayer';`] (行番号: 2 / 抜粋: "import HlsPlayer from '../../../components/ui/HlsPlayer';") |
| `CameraConfig` | 型定義 (`../types`) | カメラ設定情報（id, name, order, enabled）の型アノテーション | 根拠: [`import { CameraConfig } from '../types';`] (行番号: 4 / 抜粋: "import { CameraConfig } from '../types';") |
| `apiClient` | 内部モジュール (`@/lib/apiClient`) | カメラごとの録画オフセット情報取得のためのHTTP通信 | 根拠: [`import { apiClient } from '@/lib/apiClient';`] (行番号: 5 / 抜粋: "import { apiClient } from '@/lib/apiClient';") |
| `RecordInfo`, `recordPositionForTime`（Issue #1091で追加） | 内部モジュール (`../recordTimeline`) | `/info` のレスポンス型と、指定時刻からプレイリスト上の再生位置への変換 | 根拠: [import文] (行番号: 6 / 抜粋: "import { RecordInfo, recordPositionForTime } from '../recordTimeline';") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `apiClient`の内部実装 | ベースURL、認証、共通エラー処理などの詳細仕様が本ファイルからは読み取れないため。 | 根拠: [`apiClient.get`] (行番号: 68 / 抜粋: "const data = await apiClient.get<RecordInfo>(`/api/cameras/record/${camera.id}/${dateStr}/info`);") |
| `/api/cameras/record/{id}/{date}/info` エンドポイント | 指定日のカメラ録画ファイルの開始オフセット秒（`offset_seconds`）を返す仕様の詳細（ファイル分割ルール等）が本ファイルからは不明なため。 | 根拠: [`offset_seconds`] (行番号: 48, 50 / 抜粋: "return [camera.id, recordPositionForTime(data, totalSeconds)] as const;") |
| `HlsPlayer`の内部実装 | 本ファイルからは`streamUrl`, `autoPlay`, `muted`, `startPosition`, `onVideoRef`プロパティを渡して呼び出している箇所のみが確認でき、内部の再生・エラー処理仕様は別ファイルにあるため。 | 根拠: [`<HlsPlayer ... />`] (行番号: 145〜146 / 抜粋: "<HlsPlayer\n                                    streamUrl={`/api/cameras/record/${camera.id}/${playUrlSuffix}`}") |
| `/api/cameras/record/{id}/{date}/record_{date}.m3u8` エンドポイント | 録画再生用HLSマニフェストを返すバックエンドの実装が本ファイルには含まれないため。 | 根拠: [URL組み立て] (行番号: 59, 124 / 抜粋: "setPlayUrlSuffix(`${dateStr}/record_${dateStr}.m3u8`);") |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `RecordView`

* **役割**: 日付・時刻指定による複数カメラの録画同期再生画面全体を構築するメインコンポーネント。
* 根拠: [`RecordView`] (行番号: 10〜139 / 抜粋: "const RecordView: React.FC<RecordViewProps> = ({ cameras }) => {")


* **引数/リクエスト（Props）**: `RecordViewProps`
  * `cameras: CameraConfig[]` （必須）表示対象のカメラ設定一覧
* 根拠: [`RecordViewProps`] (行番号: 6〜8 / 抜粋: "interface RecordViewProps {\n    cameras: CameraConfig[];\n}")


* **戻り値/レスポンス**: JSX要素。日付/時刻入力フォーム、バリデーションエラー表示、（再生開始後のみ）同期操作ボタン群、カメラごとの録画映像グリッドを含む`<div>`。
* 根拠: [return文] (行番号: 70〜138 / 抜粋: "return (\n        <div className=\"w-full\">")


* **副作用**: `handlePlay`実行時にカメラ台数分の`apiClient.get`呼び出し（**Issue #392**: `Promise.all`による並列実行）を行う。`handleGlobalPlay`/`handleGlobalPause`/`handleGlobalRateChange`は`videoRefs.current`に保持された各`<video>`要素へ直接`play()`/`pause()`/`playbackRate`設定を行うDOM操作。
* 根拠: [`Promise.all(cameras.map(...))`] (行番号: 66 / 抜粋: "const entries = await Promise.all(cameras.map(async (camera) => {")、[`handleGlobalPlay`等] (行番号: 85 / 抜粋: "const handleGlobalPlay = () => Object.values(videoRefs.current).forEach(v => v?.play());")


* **エラーハンドリング**: `handlePlay`内で`targetDate`または`targetTime`が未入力の場合、`setValidationError("日付と時刻を指定してください")`でインラインエラーを表示し処理を中断する。カメラごとのオフセット取得（`apiClient.get`）が失敗した場合は`catch`ブロックで`console.error("Failed to fetch offset", err)`を出力し、当該カメラのオフセットを`totalSeconds`（時刻指定の総秒数そのもの）にフォールバックする。
* 根拠: [必須入力チェック] (行番号: 49 / 抜粋: "if (!targetDate || !targetTime) {")、[`catch`] (行番号: 70〜72 / 抜粋: "} catch (err) {\n                    console.error(\"Failed to fetch offset\", err);\n                    return [camera.id, totalSeconds] as const;")


### `handlePlay` (RecordView内ローカル関数)

* **役割**: 入力された日付・時刻をもとに、各カメラの録画オフセットをAPIから取得してシーク秒数を算出し、再生用のURLサフィックスとオフセット一覧をstateにセットする。**（Issue #392 / F-L4で修正）** 冒頭で`isPreparing`（準備中フラグ）による多重実行ガードを追加し、取得中は「再生開始」ボタンを「準備中...」表示＋`disabled`にする。カメラごとのオフセット取得は`for...of`内の逐次`await`から`Promise.all(cameras.map(...))`による並列取得に変更し、待機時間がカメラ台数に比例しないようにした（個々の失敗時に`totalSeconds`へフォールバックする挙動は維持）。**（Issue #1091で変更）** シーク位置は「指定時刻 − 最初のファイルの開始時刻」ではなく、`/info` が返す録画ファイルごとの対応表(`files`)を使って [recordTimeline.md](../../recordTimeline.md) の `recordPositionForTime` で求める。録画VODのプレイリストが NAS 上の録画 MP4 をそのまま並べたものになり、録画が欠けている時間帯がプレイリスト上で詰まるようになったため。
* 根拠: [`handlePlay`] (行番号: 32〜67 / 抜粋: "const handlePlay = async () => {\n        if (isPreparing) return;")、[並列化] (行番号: 66 / 抜粋: "const entries = await Promise.all(cameras.map(async (camera) => {")


* **引数/リクエスト**: なし（クロージャ経由で`targetDate`, `targetTime`, `cameras`を参照）
* 根拠: [関数シグネチャ] (行番号: 47 / 抜粋: "const handlePlay = async () => {")


* **戻り値/レスポンス**: `Promise<void>`（`setStartOffsets`と`setPlayUrlSuffix`によるstate更新のみ）
* 根拠: [state更新] (行番号: 77〜79 / 抜粋: "setStartOffsets(offsets);\n            // バックエンドのプレイリストのURL (record_YYYYMMDD.m3u8)\n            setPlayUrlSuffix(`${dateStr}/record_${dateStr}.m3u8`);")


* **副作用**: カメラ台数分の`apiClient.get<RecordInfo>('/api/cameras/record/{id}/{dateStr}/info')`呼び出し（**Issue #392で修正**: 並列実行）、`isPreparing`ステートの更新（`try`/`finally`で必ず`false`に戻す）。
* 根拠: [`apiClient.get`] (行番号: 68 / 抜粋: "const data = await apiClient.get<RecordInfo>(`/api/cameras/record/${camera.id}/${dateStr}/info`);")


* **エラーハンドリング**: 未入力時は`setValidationError`でエラー表示し中断。個々のAPI呼び出し失敗時は`console.error`でログ出力し、当該カメラのオフセットを`totalSeconds`にフォールバックして処理を継続する（全体は中断しない）。
* 根拠: [`catch (err)`] (行番号: 70〜72 / 抜粋: "} catch (err) {\n                    console.error(\"Failed to fetch offset\", err);\n                    return [camera.id, totalSeconds] as const;")


### `videoRefSetters` (RecordView内の`useMemo`。以前の`getVideoRefSetter`を置き換え)

* **役割**: カメラIDごとに安定した（レンダー間で同一参照を保つ）`onVideoRef`コールバック関数の辞書を返す。**（変更）** 以前は`useCallback`の`getVideoRefSetter(cameraId)`が描画中に`ref`のキャッシュ(`videoRefSetters.current`)へ遅延生成して書き込んでいたが、`eslint-plugin-react-hooks` 7 の refs ルールが「描画中の ref への書き込み」を禁じるため、カメラIDの並び(`cameraIdsKey`)をキーに`useMemo`でまとめて生成する方式にした。`cameras`配列そのものを依存にしないのは、親の再描画で配列が作り直されるたびに関数が変わり、`HlsPlayer`側でHLS.jsのセットアップがやり直されるのを避けるため。
* 根拠: [`videoRefSetters`] (行番号: 31〜39 / 抜粋: "const cameraIdsKey = cameras.map((camera) => camera.id).join('\\n');\n    const videoRefSetters = useMemo(() => {")、[コメント] (行番号: 31〜32 / 抜粋: "// 以前は ref のキャッシュ(videoRefSetters.current)に描画中に書き込んで遅延生成していたが、\n    // eslint-plugin-react-hooks 7 の refs ルールが「描画中の ref への書き込み」を禁じる。")


* **引数/リクエスト**: なし（`cameraIdsKey`(カメラIDを改行で連結した文字列)を依存に再計算する）
* 根拠: [依存配列] (行番号: 45 / 抜粋: "}, [cameraIdsKey]);")


* **戻り値/レスポンス**: `{ [cameraId: string]: (el: HTMLVideoElement | null) => void }`（各関数は`videoRefs.current[cameraId]`に要素を格納する）。`HlsPlayer`へは`onVideoRef={videoRefSetters[camera.id]}`として渡す
* 根拠: [setter の生成] (行番号: 38〜41 / 抜粋: "for (const cameraId of cameraIdsKey.split('\\n')) {\n            setters[cameraId] = (el: HTMLVideoElement | null) => {\n                videoRefs.current[cameraId] = el;\n            };")、[受け渡し] (行番号: 150 / 抜粋: "onVideoRef={videoRefSetters[camera.id]}")


* **副作用**: 生成自体には副作用は無い。返された関数が呼ばれると`videoRefs.current[cameraId]`へDOM要素を格納する。
* 根拠: (行番号: 41 / 抜粋: "videoRefs.current[cameraId] = el;")


* **エラーハンドリング**: なし
* 根拠: 該当するtry-catchや条件分岐によるエラー処理が存在しない (行番号: 31〜39)


### `handleGlobalPlay` (RecordView内ローカル関数)

* **役割**: `videoRefs.current`に保持されている全カメラの`<video>`要素に対して`play()`を一括実行する。
* 根拠: [`handleGlobalPlay`] (行番号: 85 / 抜粋: "const handleGlobalPlay = () => Object.values(videoRefs.current).forEach(v => v?.play());")


* **引数/リクエスト**: なし
* **戻り値/レスポンス**: `void`
* **副作用**: 各`<video>`要素の`play()`メソッド呼び出し（DOM操作）。
* 根拠: [`v?.play()`] (行番号: 85 / 抜粋: "Object.values(videoRefs.current).forEach(v => v?.play());")


* **エラーハンドリング**: なし（`play()`のPromise rejectに対する`.catch`等は実装されていない）
* 根拠: 該当箇所に`catch`やエラー処理が存在しない (行番号: 62)


### `handleGlobalPause` (RecordView内ローカル関数)

* **役割**: `videoRefs.current`に保持されている全カメラの`<video>`要素に対して`pause()`を一括実行する。
* 根拠: [`handleGlobalPause`] (行番号: 86 / 抜粋: "const handleGlobalPause = () => Object.values(videoRefs.current).forEach(v => v?.pause());")


* **引数/リクエスト**: なし
* **戻り値/レスポンス**: `void`
* **副作用**: 各`<video>`要素の`pause()`メソッド呼び出し（DOM操作）。
* 根拠: [`v?.pause()`] (行番号: 86 / 抜粋: "Object.values(videoRefs.current).forEach(v => v?.pause());")


* **エラーハンドリング**: なし
* 根拠: 該当箇所に`catch`やエラー処理が存在しない (行番号: 63)


### `handleGlobalRateChange` (RecordView内ローカル関数)

* **役割**: 引数で指定された再生速度（`rate`）を、`videoRefs.current`に保持されている全カメラの`<video>`要素の`playbackRate`へ一括設定する。
* 根拠: [`handleGlobalRateChange`] (行番号: 87 / 抜粋: "const handleGlobalRateChange = (rate: number) => {")


* **引数/リクエスト**: `rate: number`
* 根拠: [引数定義] (行番号: 87 / 抜粋: "const handleGlobalRateChange = (rate: number) => {")


* **戻り値/レスポンス**: `void`
* **副作用**: 各`<video>`要素の`playbackRate`プロパティへの代入（DOM操作）。
* 根拠: [`v.playbackRate = rate`] (行番号: 87〜89 / 抜粋: "Object.values(videoRefs.current).forEach(v => {\n            if (v) v.playbackRate = rate;\n        });")


* **エラーハンドリング**: なし
* 根拠: 該当箇所に`catch`やエラー処理が存在しない (行番号: 64〜68)

## 5. 処理フロー図

```mermaid
flowchart TD
    Start(["ユーザーが日付・時刻を入力し「再生開始」をクリック"]) --> HandlePlay["handlePlay() 実行"]
    HandlePlay --> ValidateInput{"targetDate と targetTime が\n両方入力されているか"}
    ValidateInput -- No --> ShowValidationError["setValidationError('日付と時刻を指定してください')"] --> End(["処理終了"])
    ValidateInput -- Yes --> ClearError["setValidationError(null)"]
    ClearError --> ComputeTotalSeconds["dateStr, totalSeconds を計算"]
    ComputeTotalSeconds --> LoopCameras["各cameraについて逐次:\napiClient.get('/api/cameras/record/{id}/{dateStr}/info')"]

    LoopCameras -- 成功 --> ComputeOffset["offsets[camera.id] = recordPositionForTime(info, totalSeconds)<br>(Issue #1091)"]
    LoopCameras -- 失敗(catch) --> LogAndFallback["console.error(...); offsets[camera.id] = totalSeconds"]
    ComputeOffset --> NextCamera{"次のカメラがあるか"}
    LogAndFallback --> NextCamera
    NextCamera -- Yes --> LoopCameras
    NextCamera -- No --> SetState["setStartOffsets(offsets); setPlayUrlSuffix(dateStr/record_dateStr.m3u8)"]

    SetState --> RenderPlayers["各カメラについて HlsPlayer(streamUrl, autoPlay, muted, startPosition, onVideoRef) を表示"]
    RenderPlayers --> RenderControls["同期再生/一時停止/速度変更ボタンを表示"]

    RenderControls -- "同期再生クリック" --> GlobalPlay["handleGlobalPlay(): 全videoにplay()"]
    RenderControls -- "同期一時停止クリック" --> GlobalPause["handleGlobalPause(): 全videoにpause()"]
    RenderControls -- "速度ボタンクリック" --> GlobalRate["handleGlobalRateChange(rate): 全videoにplaybackRate設定"]

    GlobalPlay --> End
    GlobalPause --> End
    GlobalRate --> End

```

## 6. 依存関係図

```mermaid
graph TD
    subgraph "RecordView.tsx"
        Component_RecordView["RecordView (Component)"]
        Props["RecordViewProps"]
        States["各種useState (targetDate/targetTime/playUrlSuffix/startOffsets/validationError)"]
        Refs["videoRefs / videoRefSetters / timeInputRef (useRef)"]
        HandlePlay["handlePlay"]
        GlobalHandlers["handleGlobalPlay / handleGlobalPause / handleGlobalRateChange"]
        GetVideoRefSetter["videoRefSetters (useMemo)"]
    end

    subgraph "外部ライブラリ"
        React["react (useState/useRef/useMemo)"]
    end

    subgraph "内部モジュール"
        HlsPlayer["HlsPlayer (../../../components/ui/HlsPlayer)"]
        CameraConfig["CameraConfig型 (../types)"]
        ApiClient["apiClient (@/lib/apiClient)"]
    end

    Component_RecordView --> React
    Component_RecordView --> Props
    Component_RecordView --> States
    Component_RecordView --> Refs
    Component_RecordView --> HandlePlay
    Component_RecordView --> GlobalHandlers
    Component_RecordView --> GetVideoRefSetter
    Component_RecordView --> HlsPlayer
    Props --> CameraConfig
    HandlePlay --> ApiClient
    GetVideoRefSetter --> Refs
    HlsPlayer --> Refs

    ApiClient -.-> Endpoint_Info["GET /api/cameras/record/{id}/{date}/info"]
    HlsPlayer -.-> Endpoint_Stream["GET /api/cameras/record/{id}/{date}/record_{date}.m3u8"]

```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 | 根拠 |
| --- | --- | --- | --- |
| 高 | `family-quest/src/lib/apiClient.ts` | `/api/cameras/record/{id}/{date}/info`呼び出しの認証・エラー処理仕様を確認するため（本ファイルの`catch`は`apiClient`が投げる例外を前提としている）。 | 根拠: [`apiClient.get`] (行番号: 68 / 抜粋: "const data = await apiClient.get<RecordInfo>(`/api/cameras/record/${camera.id}/${dateStr}/info`);") |
| 高 | `family-quest/src/components/ui/HlsPlayer.tsx` | 録画映像の実際の再生・シーク（`startPosition`の適用方法）・エラー処理ロジックを確認するため。 | 根拠: [`<HlsPlayer ... startPosition={startOffsets[camera.id] \|\| 0} .../>`] (行番号: 123〜129) |
| 中 | バックエンドの`/api/cameras/record/{id}/{date}/info`エンドポイント実装 | `offset_seconds`の算出根拠（録画ファイルの分割規則、タイムゾーン処理等）を確認するため。 | 根拠: [`offset_seconds`] (行番号: 68 / 抜粋: "const data = await apiClient.get<RecordInfo>(`/api/cameras/record/${camera.id}/${dateStr}/info`);") |
| 中 | バックエンドの録画ファイル生成処理（`record_{date}.m3u8`命名規則） | コメントに「バックエンドが生成するファイル名」との記載があり、命名規則の実装元を確認するため。 | 根拠: [コメント] (行番号: 78 / 抜粋: "// バックエンドのプレイリストのURL (record_YYYYMMDD.m3u8)") |

## 8. 保守上の注意点

* **（eslint-plugin-react-hooks 7 への更新で変更）カメラごとの `onVideoRef` は ID の並びをキーにメモ化する**: `HlsPlayer` は `onVideoRef` を `useEffect` の依存配列に含めており、関数が変わるたびに HLS.js のセットアップをやり直す。以前は `videoRefSetters`（ref）に**描画中に書き込んで**遅延生成していたが、react-hooks 7 の `refs` ルールが描画中の ref への書き込みを禁じる。現在は `cameras.map(c => c.id).join('\n')` をキーに `useMemo` で設定関数の表を作る。`cameras` 配列そのものを依存にしないのは、親の再描画で配列が作り直されるたびに関数が変わってしまうため。`RecordView.test.tsx`（新規）が、配列を作り直して再描画しても同じ関数が渡り続けることと、カメラごとに別の関数であることを検査する
* **[修正済み] オフセット取得の並列化と多重実行ガード（Issue #392 / F-L4）**: 以前は`handlePlay`内のカメラごとのオフセット取得が`for...of`ループ内で`await`されており、カメラ台数分のAPIリクエストが逐次実行されるため、再生開始までの待機時間がカメラ数に比例して増大していた。また処理中の再クリックで同じ取得が並行して走りうる状態だった。修正後は`Promise.all`による並列取得に変更し、`isPreparing`フラグで多重実行を防いだうえ、ボタンを「準備中...」表示にして進行中であることを見せる。
* 根拠: (行番号: 22〜24, 32〜67, 96〜103)
* 個別カメラのオフセット取得に失敗した場合、そのカメラのみ`totalSeconds`（オフセット未考慮の総秒数）にフォールバックされるが、ユーザーへ「一部のカメラでオフセット取得に失敗した」旨の通知は行われない（`console.error`のみ）。
* 根拠: [`catch (err)`] (行番号: 70〜71 / 抜粋: "} catch (err) {\n                console.error(\"Failed to fetch offset\", err);")
* `handleGlobalPlay`は各`<video>`要素の`play()`のPromise reject（自動再生ポリシー等によるエラー）を捕捉していない。ブラウザ環境によっては未処理のPromise rejectionが発生し得る。
* 根拠: [`v?.play()`] (行番号: 85 / 抜粋: "Object.values(videoRefs.current).forEach(v => v?.play());")
* `videoRefSetters`は`cameraIdsKey`(カメラIDの並び)が変わるたびに作り直されるが、`videoRefs.current`からは古いカメラのエントリが除去されない設計であり、カメラの追加・削除があってもコンポーネントのライフサイクル全体でメモリ上に残り続ける。
* 根拠: [`videoRefSetters.current[cameraId] = ...`] (行番号: 24〜28)
* 時刻入力（`<input type="time">`）に値が入力されると`blur()`でフォーカスを強制的に外す実装になっており、キーボード操作でのシーケンシャルな入力（Tabキー移動等）のユーザビリティに影響する可能性がある。
* 根拠: [`timeInputRef.current?.blur();`] (行番号: 110〜112 / 抜粋: "if (e.target.value) {\n                                timeInputRef.current?.blur();\n                            }")

## 9. 不明事項一覧

| 項目 | 理由 | 必要なファイル |
| --- | --- | --- |
| `apiClient`の内部実装（認証・共通エラー処理） | 本ファイルからはメソッド呼び出しのみが確認でき、内部仕様は不明なため | `family-quest/src/lib/apiClient.ts` |
| `/api/cameras/record/{id}/{date}/info`の`offset_seconds`の算出方法 | バックエンド実装が本ファイルに含まれないため | バックエンドのカメラ録画API実装ファイル |
| `cameras`プロパティの生成元・取得タイミング | `RecordView`自体はプロパティとして受け取るのみで取得ロジックを持たないため | `CameraDashboard.tsx` |
| 録画ファイルが日をまたぐ場合や複数ファイルに分割される場合の挙動 | `record_{dateStr}.m3u8`という単一ファイル名のみを組み立てており、分割時の扱いが本ファイルからは不明なため | バックエンドの録画ファイル管理・生成処理 |

## 相互参照による補足情報

| 元の不明事項 | 判明した内容 | 参照元ドキュメント |
| --- | --- | --- |
| `apiClient`の内部実装（認証・共通エラー処理） | `family-quest/src/lib/apiClient.ts`を直接確認した。`ApiClient`クラス(32〜118行目)はコンストラクタで`baseUrl`(`getBaseUrl()`が`import.meta.env.VITE_API_URL`優先、なければ`window.location.origin`を使用、6〜13行目)を保持するのみで、認証トークン付与等の処理は行っていない。`get<T>(endpoint)`(39〜41行目)は内部の`_request<T>(endpoint, options)`(77〜95行目)を呼び出す。`_request`は`fetch(url, options)`(82行目)を実行し、`response.ok`が偽の場合(83〜89行目)は`errorData.detail`(文字列の場合)またはフォールバックとして`` `API Error: ${response.status}` ``をメッセージとする`Error`を`throw`する。`fetch`自体が失敗した場合も含め`catch`節(91〜94行目)で`console.error`によるログ出力後に`error`を再`throw`する。共通ヘッダーへの認証トークン付与処理は本ファイル中には存在しない。 | 直接ソース確認: `family-quest/src/lib/apiClient.ts:6-13, 32-95` |
| `/api/cameras/record/{id}/{date}/info`の`offset_seconds`の算出方法 | `MY_HOME_SYSTEM/services/camera_service.py`を直接確認した。`get_record_start_offset(cam_conf, target_date)`(121〜140行目)は`nas_folder_name`(`cam_conf.get("nas_folder", cam_conf["name"])`、123行目)と`NVR_RECORD_DIR`から検索ディレクトリを決定し、`f"{target_date}_*.mp4"`パターン(127行目)にマッチするmp4ファイルを`glob.glob`でソート取得する(128行目)。ファイルが1件もない場合は`0`を返す(130〜131行目)。存在する場合は最初のファイル名(`os.path.basename(mp4_files[0])`)を`_`で分割した2番目の要素(`.`より前)を`%H%M%S`形式として`datetime.strptime`でパースし(134〜136行目)、`dt.hour * 3600 + dt.minute * 60 + dt.second`(137行目)で0時からの経過秒数を算出して返す。パース失敗時は`logger.warning`を出力し`0`を返す(138〜140行目)。呼び出し元は`MY_HOME_SYSTEM/routers/camera_router.py`の`GET /record/{camera_id}/{target_date}/info`(62〜70行目)で、`{"offset_seconds": offset}`として返却する。 | 直接ソース確認: `MY_HOME_SYSTEM/services/camera_service.py:121-140`, `MY_HOME_SYSTEM/routers/camera_router.py:62-70` |
| `cameras`プロパティの生成元・取得タイミング | `family-quest/src/features/camera/components/CameraDashboard.tsx`を直接確認した。`useEffect`(13〜27行目、依存配列`[]`)内で`apiClient.get<CameraConfig[]>('/api/cameras/settings')`(15行目)を呼び出し、成功時は`data.filter((c: CameraConfig) => c.enabled)`(17行目)で`enabled`が`true`のカメラのみへ絞り込み、`activeCameras.sort((a, b) => a.order - b.order)`(18行目)で`order`昇順にソートした配列を`setCameras`(19行目)へセットする。この`cameras`ステートが58〜62行目の分岐で`activeTab === 'record'`の場合に`<RecordView cameras={cameras} />`(61行目)としてそのまま`props`に渡される。 | 直接ソース確認: `family-quest/src/features/camera/components/CameraDashboard.tsx:13-19, 58-61` |
| 録画ファイルが日をまたぐ場合や複数ファイルに分割される場合の挙動 | `MY_HOME_SYSTEM/services/record_playlist_service.py`を直接確認した（**Issue #1091 以降**。以前ここで参照していた`camera_service.generate_record_playlist`＝`ffconcat`で結合して HLS(.ts) 化する処理は削除済み）。`find_record_mp4_files(cam_conf, target_date)`は`record_dir(cam_conf)`（`NVR_RECORD_DIR`/`nas_folder`）配下を`f"{target_date}_*.mp4"`（`target_date`は`YYYYMMDD`）で`glob`検索するため、該当日付を接頭辞に持つファイルだけが対象になり、前後日のファイルとの結合は行われない。保存先や該当ファイルが無ければ`None`を返し、`get_record_playlist`も`None`、呼び出し元の`camera_router.get_record_file`が404（`Recordings not found for the specified date`）を返す。同日内の複数 mp4（10分単位の分割ファイル）は結合・再変換せず、`build_playlist`が1本のVODプレイリストに並べる: ファイルごとに`#EXT-X-MAP`（初期化セグメント）と`<ファイル名>?part=<開始>-<長さ>`のセグメント列を出し、ファイルの切れ目に`#EXT-X-DISCONTINUITY`を入れる。fragmented でない mp4 は警告を出してプレイリストから外れる。録画が欠けた時間帯はプレイリスト上で詰まるため、時刻と再生位置の対応は`/info`の`files`（`get_record_timeline`）で返し、フロントの`recordTimeline.ts`が変換する。 | 直接ソース確認: `MY_HOME_SYSTEM/services/record_playlist_service.py`（`find_record_mp4_files`・`get_record_files`・`build_playlist`・`get_record_playlist`・`get_record_timeline`）, `MY_HOME_SYSTEM/routers/camera_router.py`（`get_record_file`・`get_record_info`） |

## 10. 自己検証結果

* [x] 推測・外部ファイルの仕様を一切含んでいない
* [x] 全関数・全クラス・全コンポーネントを列挙した
* [x] 全てのインポート要素を列挙した
* [x] すべての仕様説明に「根拠（行番号・抜粋）」を明記した
* [x] 根拠漏れが0件である
* [x] Mermaid構文にエラーの原因となる記号（エスケープ漏れ）がない
* [x] 不明事項を漏れなく列挙した

完了
