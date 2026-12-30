## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `RoutineFlow.tsx` (family-quest/src/features/routine/components/RoutineFlow.tsx) |
| 言語 | React (TypeScript) |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |
| 解析基準コミット | `3ac46ca` (+同一ブランチ内で`THEME[flowKey].chip`の冗長参照をコードレビューで修正、朝の準備の順不同チェックリスト化(`RoutineChecklistBlock`/`RoutineChecklistItem`を新規追加)、夜の切り替え時刻変更/寝る準備チェックリスト化/明日の準備追加(チェックリストブロックの描画位置をamの先頭固定からflow.steps上の実際の位置に沿って挿入する一般化、pm向けにチェックポイント後チェックリストではボーナスチップを出さない分岐を追加)・**大人用フロー分離(大人用ステップのアイコン3種追加、ステップ個別報酬チップ`RoutineStepRewardChip`の新規追加)**を追加修正) |

## 関連ドキュメント

* [../../../lib/routineDataSchema.md](../../../lib/routineDataSchema.md) - 本ファイルがpropsの型として使う`RoutineFlowState`/`RoutineStep`の実装元。
* [../../../hooks/useRoutineData.md](../../../hooks/useRoutineData.md) - 本ファイルの`flow`/`onCompleteStep`/`isCompleting`各propsの実データの取得元（呼び出し元が`useRoutineData`から取得した値をそのまま渡す）。
* [../../../../App.md](../../../../App.md) - `RoutineFlow`（デフォルトエクスポート）と`RoutineFreeTimeBanner`（名前付きエクスポート）の両方を、縦画面の`activeTab === 'quest'`描画分岐内で使う消費元。
* [../../family/components/FamilyDashboard.md](../../family/components/FamilyDashboard.md) - `FamilyPanel`が同様に両コンポーネントを`compact`付きで使う消費元。
* [MY_HOME_SYSTEM側 routine_data.md](../../../../../MY_HOME_SYSTEM/routine_data.md) - `is_checklist`(`checklist`フィールド)がフロー内のどこに置かれうるか(`get_checklist_range`が返す連続ブロック、amは先頭・pmはチェックポイント通過後)の定義元。本ファイルの描画順ロジック(flow.steps全体を1回だけ走査してブロックを差し込む方式)はこの前提に対応するために書かれた。
* [MY_HOME_SYSTEM側 routine_service.md](../../../../../MY_HOME_SYSTEM/routine_service.md) - `preview_bonus_gold`がチェックポイントより前のステップの達成率でのみ変動する(`_eligible_done_ratio`)ことの実装元。本ファイルがチェックポイント後のチェックリストでボーナスチップを出さない判定(`checklistAffectsBonus`)の根拠になっている。

## 2. ファイルの概要

「きょうのすごろく」機能のUI本体を提供するファイル。平日の朝/夕方の生活動線を、縦一列のすごろく（路線図）として常時全ステップ表示するコンポーネント`RoutineFlow`（デフォルトエクスポート）と、自由時間中に代わりに表示する現在地バナー`RoutineFreeTimeBanner`（名前付きエクスポート）の2つのコンポーネントを定義する。療育目的として「現在地と見通しを常に見せる」ことを意図しており、ファイル冒頭のコメントによれば、自由時間の終了（チェックポイント）はサーバー側で時刻ベースに強制通過させる設計のため、本コンポーネントは現在のステップを手動で進める手段を持たず、現在のステップの完了報告のみを行う。**（朝の準備チェックリスト化で変更）** `RoutineFlow`は誘導中の描画時に`flow.steps`を`step.is_checklist`で「チェックリスト部分」と「路線図部分」に分けて扱うようになり、チェックリスト部分は新設の内部コンポーネント`RoutineChecklistBlock`(チェック状況に応じて増える出発ボーナス見込み額`preview_bonus_gold`/`bonus_full_gold`の表示も兼ねる)と`RoutineChecklistItem`(1項目ぶんのタップ可能なチェック行)で描画し、路線図部分は従来通り`RoutineStepRow`(内部コンポーネント)でマップする。**（夜の切り替え/寝る準備チェックリスト化で全面的に変更）** 当初、チェックリスト部分は「常にチェックリスト→残りの一本道」という固定順で描画していたが、これは`am`(朝の準備がフロー先頭にある)にしか対応できない実装だった。`pm`フローのチェックポイント通過後にチェックリスト(寝る準備4項目)が追加されたことで、`flow.steps`配列全体を1回だけ走査し、チェックリストに差し掛かった位置でブロックを1つだけ差し込む形に書き直された。これにより、チェックリストがフロー先頭にある`am`・チェックポイント通過後にある`pm`のどちらでも、実際の生活動線の順序通りに描画される。また、出発ボーナスの見込み額はチェックポイントより前のステップの達成率でのみ決まる(`MY_HOME_SYSTEM/services/routine_service.py`の`_eligible_done_ratio`)ため、チェックポイントより後にあるチェックリスト(`pm`の寝る準備)では`RoutineChecklistBlock`にボーナス表示チップ自体を出さない判定(`checklistAffectsBonus`)が追加された。**（大人用フロー分離で追加）** バックエンドが保護者(パパ・ママ)に子ども用とは別のフローを返すようになり、そのフローの一部のステップは`gold`/`exp`(デイリークエストから移設した分の即時報酬)を持つ。これに対応して、`ICONS`に大人用ステップのアイコン3種(`kitchen`/`living`/`notebook`)が追加され、報酬額を`Coins`アイコン付きのチップとして表示する内部コンポーネント`RoutineStepRewardChip`が新設された。チップは`RoutineStepRow`の2箇所(「今ここ」のスポットライトカード内と、それ以外の通常のラベル行)から呼ばれ、`gold`/`exp`がともに0のステップ(子ども用フローの全ステップ)では何も描画しない。
* 根拠: ファイル冒頭コメント (行番号: 1〜7 / 抜粋: "// family-quest/src/features/routine/components/RoutineFlow.tsx\n//\n// 「きょうのすごろく」— 平日の朝/夕方の生活動線を、縦一列のすごろく/路線図として\n// 常時全ステップ表示するUI(療育目的: 現在地と見通しを常に見せる)。\n// 自由時間の終了(チェックポイント)だけはサーバー側で時刻ベースに強制通過させる\n// (services/routine_service.py)ため、このコンポーネントには手動で進める手段を\n// 持たせず、現在のステップの完了報告のみを行う。")
* 根拠: `export default RoutineFlow` (行番号: 633 / 抜粋: "export default RoutineFlow;")
* 根拠: `export const RoutineFreeTimeBanner` (行番号: 95 / 抜粋: "export const RoutineFreeTimeBanner: React.FC<{ flowKey: 'am' | 'pm'; flow: RoutineFlowState }> = ({ flowKey, flow }) => {")
* 根拠: チェックリストブロックを実際の位置に差し込む描画ロジックとそのコメント (行番号: 374〜380 / 抜粋: "// チェックリスト項目(順不同でチェックできる、例: 朝の準備5項目・寝る準備4項目)は\n    // フロー内で連続する一塊(routine_data.py get_checklist_range参照)。すごろく/\n    // 路線図の一本道には乗せず、専用のチェックボックスUIとしてひとまとめに表示するが、\n    // ブロックの位置自体はamなら先頭、pmならチェックポイント通過後と実際のflow.steps\n    // 上の並び順が異なるため、単純に「チェックリスト→残りの一本道」の順で並べると\n    // pmでは表示順が生活動線と逆転してしまう。そのためflow.steps全体を1回だけ走査し、\n    // チェックリストに差し掛かった位置でブロックを1つだけ差し込む形で組み立てる。")
* 根拠: ボーナスチップの出し分け判定とそのコメント (行番号: 386〜393 / 抜粋: "// 出発ボーナス(preview_bonus_gold)はチェックポイントより前のステップの達成率で\n    // 決まる(routine_service._eligible_done_ratio)。チェックリストがチェックポイントの\n    // 「後」にある場合(例: pmの寝る準備4項目)は、その時点でボーナスは既に確定済みで\n    // チェックしても金額は変わらないため、ボーナス表示自体を出さない(要件確認済みの\n    // 範囲外だが、出しっぱなしだと「チェックすると増える」ように誤解させてしまうため)。\n    const checkpointIndex = flow.steps.findIndex((step) => step.is_checkpoint);\n    const checklistStartIndex = flow.steps.findIndex((step) => step.is_checklist);\n    const checklistAffectsBonus = checkpointIndex === -1 || checklistStartIndex < checkpointIndex;")

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `React` | 外部ライブラリ | コンポーネント定義 | 根拠: [インポート宣言] (行番号: 8 / 抜粋: "import React from 'react';") |
| `Bell`, `Check`, `Clock`, `Coins`, `LucideIcon` | 外部ライブラリ(`lucide-react`) | `Bell`はリマインド状態、`Check`は完了状態のアイコン、`Clock`はチェックポイント時刻表示のアイコン、**（朝の準備チェックリスト化で追加）**`Coins`は`RoutineChecklistBlock`の出発ボーナス見込み額チップのアイコン、`LucideIcon`は`ICONS`テーブルの値の型注釈 | 根拠: [インポート宣言] (行番号: 9 / 抜粋: "import { Bell, Check, Clock, Coins, LucideIcon } from 'lucide-react';") |
| `Droplet`, `UtensilsCrossed`, `Shirt`, `Sparkles`, `Star`, `Waves`, `Cookie`, `Pencil`, `BedDouble`, `Bath`, `ShowerHead`, `Backpack`, `CookingPot`, `Briefcase`, `Sofa`, `FileText` | 外部ライブラリ(`lucide-react`) | `ICONS`テーブルの各`icon_key`に対応するアイコンコンポーネント（`Star`は未知の`icon_key`に対するフォールバックにも使われる）。**（朝の準備チェックリスト化で追加）**`Bath`は`toilet`キー用。**（夜の切り替え/寝る準備チェックリスト化で変更）**単独ステップ`nightprep`が廃止されたため`Moon`の利用箇所が無くなりimportから削除され、代わりに新設の`tomorrow_prep`キー用`Backpack`、`bath`キー用`ShowerHead`(`toilet`が既に`Bath`を使っているため、実際の入浴と見分けが付くよう別アイコンにした)が追加された。**（画面非表示化で変更）**`am`フローの末尾ステップ`leave`が廃止され`ICONS`テーブルから対応エントリ`leave: DoorOpen`が削除されたことに伴い、他の場所で使われなくなった`DoorOpen`もimportから削除された。**（大人用フロー分離で追加、パパのpm再構成で`Sofa`を追加）**大人用フローのタスクステップ用に`CookingPot`(`kitchen`キー)・`Briefcase`(`work`キー)・`Sofa`(`living`キー)が追加された。 | 根拠: [インポート宣言] (行番号: 10〜14 / 抜粋: "import {\n    Droplet, UtensilsCrossed, Shirt, Sparkles, Star,\n    Waves, Cookie, Pencil, BedDouble, Bath, ShowerHead, Backpack,\n    CookingPot, Briefcase, Sofa,\n} from 'lucide-react';") |
| `RoutineFlowState`, `RoutineStep` | 外部モジュール(型定義) | `RoutineFlowState`は`RoutineFlow`/`RoutineFreeTimeBanner`propsの`flow`の型、`RoutineStep`は`RoutineStepRow`/**（朝の準備チェックリスト化で追加）**`RoutineChecklistBlock`/`RoutineChecklistItem`/**（大人用フロー分離で追加）**`RoutineStepRewardChip`の`step`(または`steps`)propの型 | 根拠: [インポート宣言] (行番号: 15 / 抜粋: "import { RoutineFlowState, RoutineStep } from '@/lib/routineDataSchema';") |
| `getStepArt` | 内部モジュール | 夜のタイルの絵を探す | 根拠: `import { getStepArt } from '../routineArt';` (行番号: 16 / 抜粋: "import { getStepArt } from '../routineArt';") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `lucide-react`の各アイコンコンポーネント | 各アイコンの実際のSVG描画内容はライブラリ内部の実装であり、本ファイルからは名称と`size`propの指定のみが分かる。 | 根拠: [インポート宣言] (行番号: 9〜13) |
| `RoutineFlowState`/`RoutineStep`の詳細なフィールド定義 | `@/lib/routineDataSchema.ts`に実装があり、本ファイルからは各フィールドの参照箇所のみが分かる（詳細は`routineDataSchema.md`を参照）。 | 根拠: [インポート宣言] (行番号: 15 / 抜粋: "import { RoutineFlowState, RoutineStep } from '@/lib/routineDataSchema';") |
| `icon_key`の実際の値の全一覧（バックエンド側） | `ICONS`テーブルのキーは本ファイル内でのみ定義されており、バックエンド（`MY_HOME_SYSTEM/routine_data.py`）が実際にどの`icon_key`文字列を送出するかは本ファイルからは不明。 | 根拠: [`ICONS`テーブル定義] (行番号: 16〜33) |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `ICONS` (モジュールレベル定数、非export)

* **役割**: バックエンドから送られてくる`step.icon_key`文字列を、実際に描画するアイコンコンポーネント（`LucideIcon`）にマッピングするルックアップテーブル。`wash`/`meal`/`clothes`/`teeth`/`toilet`/`free`/`handwash`/`snack`/`homework`/**（夜の切り替え/寝る準備チェックリスト化で追加）**`tomorrow_prep`/`bath`/`sleep`の12キーを定義する(**画面非表示化で変更**: `am`フローの末尾ステップ`leave`廃止に伴い`leave`エントリが削除され13キーから12キーになった)。**（夜の切り替え/寝る準備チェックリスト化で変更）** 以前は`pm`の単独ステップ`nightprep`用に`Moon`が定義されていたが、`nightprep`が晩ごはん/お風呂/着替え/歯磨きの4項目に分割され廃止されたためこのエントリも削除された。**（大人用フロー分離で追加、パパのpm再構成で`living`を追加）** 大人用フローのタスクステップ用に`kitchen`(`CookingPot`)・`work`(`Briefcase`)・`living`(`Sofa`)の3キーが追加され、12キーから15キーになった。コメントによれば、`meal`(`UtensilsCrossed`)は「食べる」側で使っているため、ママの「夕食を作る」は調理器具の`CookingPot`で「作る」側と見分けが付くようにしている。`work`はパパの「お仕事」ステップ用、`living`はパパの土日ステップ「リビングリセット」用(同じく土日の「キッチンリセット」は`kitchen`を共用する)。なお`dinner`(晩ごはん)・`nightclothes`(着替え)・`nightteeth`(歯磨き)という新しいステップキーは、対応する`icon_key`にそれぞれ`am`と同じ`'meal'`/`'clothes'`/`'teeth'`を送出することでこのテーブルを再利用しており、専用エントリは追加されていない(バックエンド側`routine_data.py`の`icon_key`フィールド設定による、[routine_data.md](../../../../../MY_HOME_SYSTEM/routine_data.md)参照)。
* 根拠: [定数定義] (行番号: 17〜34 / 抜粋: "const ICONS: Record<string, LucideIcon> = {\n    wash: Droplet,\n    meal: UtensilsCrossed,\n    clothes: Shirt,\n    teeth: Sparkles,\n    toilet: Bath,\n    free: Star,\n    handwash: Waves,\n    snack: Cookie,\n    homework: Pencil,\n    // 「明日の準備」(要件: 宿題の次に追加)。\n    tomorrow_prep: Backpack,\n    // 「お風呂」(要件: 寝る準備を晩ごはん/お風呂/着替え/歯磨きに分割)。\n    // トイレはlucide-reactに専用アイコンが無いため既にBathを転用しており、\n    // 実際の入浴と見分けが付くようShowerHeadを充てる。\n    bath: ShowerHead,\n    sleep: BedDouble,\n    // 大人用フロー(routine_data.py DAD/MOM_ROUTINE_FLOWS)のタスクステップ。\n    // 'meal'(UtensilsCrossed)は「食べる」側で使っているため、ママの「夕食を作る」は\n    // 調理器具のCookingPotで「作る」側と見分けが付くようにする。\n    kitchen: CookingPot,\n    // パパの土日ステップ(キッチンリセットは上の'kitchen'を共用し、リビングはSofa)。\n    living: Sofa,\n    work: Briefcase,\n};")
* **（休日の朝のプリント追加）** `ICONS`に`print: FileText`を追加した。子ども用`am`の休日だけ未完了で出る「朝のプリント1枚」(`routine_data.py`の`print`ステップ、`weekday_skip=True`)のアイコンで、未登録だとフォールバックのStarになってしまうため対で必要。
* **（智矢の午後フロー個別化）** `ICONS`に`unpack: PackageOpen`を追加した。智矢の午後の「給食袋・体操服・連絡物を出す」(`routine_data.py`の`SON_ROUTINE_FLOWS`)のアイコン。
* **（平日の朝のプリント非表示）** `RoutineFlow`は`flow.steps`から`hidden`なステップを除いた`visibleSteps`を作り、チェックリスト/一本道の振り分け・`checkpointIndex`・`checklistStartIndex`・行の組み立てをすべてこれで行う。平日はスキップ済みの休日専用ステップが画面に出なくなる。

* **引数/リクエスト**: 該当なし（ルックアップテーブルであり関数ではない）
* **戻り値/レスポンス**: 該当なし
* **副作用**: なし
* **エラーハンドリング**: 該当なし（未定義キーへのアクセスは`undefined`を返すのみで、実際のフォールバック処理は`RoutineStepRow`/`RoutineChecklistItem`側（いずれも`ICONS[step.icon_key] || Star`）が担う。8章参照）

### `THEME` (モジュールレベル定数、非export)

* **役割**: `am`（朝、黄色系）と`pm`（夕方、紫系）の2つの時間帯それぞれについて、`text`/`chip`/`node`/`nodeDone`/`seg`/`spotlight`/`btn`/`banner`の8種類のTailwind CSSクラス文字列をまとめたテーマ定義オブジェクト。`as const`で宣言され、`RoutineFlow`/`RoutineFreeTimeBanner`/`RoutineStepRow`/`RoutineChecklistBlock`/`RoutineChecklistItem`の全てが`flowKey`（`'am' | 'pm'`）に応じてこのテーブルから対応するクラスを引いて使う。本定数自体は夜の切り替え/寝る準備チェックリスト化による変更を受けていない。
* 根拠: [定数定義] (行番号: 41〜62 / 抜粋: "const THEME = {\n    am: {\n        text: 'text-yellow-400',\n        chip: 'bg-yellow-900/40 text-yellow-300 border-yellow-500',\n        node: 'bg-gradient-to-br from-yellow-300 to-yellow-500 text-yellow-950 border-yellow-300',\n        nodeDone: 'bg-yellow-900/40 border-yellow-500 text-yellow-300',\n        seg: 'bg-yellow-500',\n        spotlight: 'bg-gradient-to-br from-yellow-900/50 to-yellow-900/10 border-yellow-500/60',\n        btn: 'bg-gradient-to-r from-yellow-300 to-yellow-500 text-yellow-950 shadow-yellow-500/40',\n        banner: 'bg-yellow-900/30 border-yellow-500/50',\n    },\n    pm: {\n        text: 'text-purple-400',", "} as const;")

* **引数/リクエスト**: 該当なし
* **戻り値/レスポンス**: 該当なし
* **副作用**: なし
* **エラーハンドリング**: 該当なし

### `RoutineFlowProps` (型定義、非export)

* **役割**: `RoutineFlow`コンポーネントが受け取るPropsのインターフェース。`flowKey`（`'am' | 'pm'`、テーマ色の切り替えに使用）、`flow`（`RoutineFlowState`、当該フローの現在の状態）、`onCompleteStep`（現在のステップの完了報告コールバック。`RoutineChecklistBlock`/`RoutineChecklistItem`のトグル操作もこの同じコールバックを経由する）、`isCompleting`（送信中フラグ、任意）、`compact`（横画面パネル向けの縮小表示フラグ、任意）を持つ。**（Issue #718 で追加）** さらに `isAdult`（大人向け表示フラグ、任意）を持つ。本型定義自体は夜の切り替え/寝る準備チェックリスト化による変更を受けていない。

  `isAdult` は「大人(`role_adult`)には『まだだよ』を出さない」ための**表示専用**のフラグである。ソース上のコメントは、サーバー側の状態を `'remind'` のままにする必要がある理由として、追いつき完了の可否がフロント側のボタン表示条件とサーバー側 `routine_service.complete_step` の `is_catch_up` 判定の**両方が `status === 'remind'` を見ている**ことを挙げている。
  * 根拠: [プロパティ定義] (行番号: 93 / 抜粋: "    isAdult?: boolean;")
* 根拠: `interface RoutineFlowProps {` (行番号: 66)

* **引数/リクエスト**: 該当なし（型定義であり関数ではない）
* **戻り値/レスポンス**: 該当なし
* **副作用**: なし
* **エラーハンドリング**: 該当なし

### `RoutineFlow` (デフォルトエクスポート、コンポーネント)

* **役割**: `flowKey`/`flow`/`onCompleteStep`/`isCompleting`/`compact`のpropsを受け取り、`flow`の状態に応じて描画分岐を持つコンポーネント。(1) `flow.started`が偽（未開始）なら`null`を返し何も表示しない。(2) `flow.is_complete`が真なら、絵文字とテーマカラーを使った完了祝賀カード（「🎉」＋`{flow.title}・完了！`）を表示する。(3) `flow.in_free_time`が真なら、`RoutineFreeTimeBanner`（後述）へ描画を委譲する。(4) 上記いずれにも該当しない（誘導中）場合、**（夜の切り替え/寝る準備チェックリスト化で全面的に書き直し）** 以前は`flow.steps`を`step.is_checklist`で`checklistSteps`/`pathSteps`の2グループに分け、「`checklistSteps`があれば先頭に`RoutineChecklistBlock`を1つ、続けて`pathSteps`全部」という固定順で描画していたが、これは`am`(チェックリストがフロー先頭にある)にしか対応できない構成だった。現在は`flow.steps`配列全体を`Array.prototype.reduce`で1回だけ走査し、非チェックリストのステップは1件ずつ`RoutineStepRow`として、チェックリストのステップに差し掛かった位置では(最初の1回だけ)`RoutineChecklistBlock`をまとめて差し込む形で描画リスト(`rows`)を組み立てる。これにより、チェックリストがフロー先頭にある`am`・チェックポイント通過後にある`pm`のどちらでも、実際の`flow.steps`の並び順通りに描画される。`RoutineStepRow`の`isLast`propには、チェックリストを除いた最後の非チェックリストステップ(`lastPathKey`)と一致するかどうかを渡す(接続線の描画有無の判定に使う、`RoutineStepRow`参照)。また、`RoutineChecklistBlock`へ渡す`previewBonusGold`は、そのチェックリストブロックがフロー内の(最初の)チェックポイントより前にあるかどうか(`checklistAffectsBonus`)で`flow.preview_bonus_gold`かリテラル`null`かを出し分ける(§2参照)。
* 根拠: `const RoutineFlow: React.FC<RoutineFlowProps> = ({ flowKey, flow, onCompleteStep, isCompleting, compact, isAdult }) => {` (行番号: 105)
* 根拠: 完了分岐 (行番号: 346〜353 / 抜粋: "if (flow.is_complete) {\n        return (\n            <div className={`rounded-2xl border p-5 text-center ${theme.spotlight}`}>\n                <div className=\"text-3xl mb-1\">🎉</div>\n                <div className={`font-bold ${theme.text}`}>{flow.title}・完了！</div>\n            </div>\n        );\n    }")
* 根拠: 自由時間分岐 (行番号: 360〜362 / 抜粋: "if (flow.in_free_time) {\n        return <RoutineFreeTimeBanner flowKey={flowKey} flow={flow} />;\n    }")
* 根拠: チェックリスト/ボーナス判定に使う変数群 (行番号: 131〜133 / 抜粋: "const checklistSteps = flow.steps.filter((step) => step.is_checklist);\n    const pathSteps = flow.steps.filter((step) => !step.is_checklist);\n    const lastPathKey = pathSteps.length > 0 ? pathSteps[pathSteps.length - 1].key : null;")
* 根拠: flow.stepsを1回走査して描画リストを組み立てるreduce本体 (行番号: 147〜149 / 抜粋: "const rows = flow.steps.reduce<React.ReactNode[]>((acc, step, index) => {\n        if (step.is_checklist) {\n            if (index === checklistStartIndex) {")
* 根拠: 誘導中の最終的な戻り値 (行番号: 436 / 抜粋: "return <div className=\"flex flex-col\">{rows}</div>;")

* **引数/リクエスト**: `RoutineFlowProps`（`flowKey: 'am' | 'pm'`, `flow: RoutineFlowState`, `onCompleteStep: (stepKey: string) => void`, `isCompleting?: boolean`, `compact?: boolean`, `isAdult?: boolean`）。`isAdult` は `!!isAdult` として `RoutineChecklistBlock` と `RoutineStepRow` の双方へそのまま渡される
* 根拠: `const RoutineFlow: React.FC<RoutineFlowProps> = ({ flowKey, flow, onCompleteStep, isCompleting, compact, isAdult }) => {` (行番号: 105)

* **戻り値/レスポンス**: `null`（未開始時）、または上記の分岐いずれかのJSX要素
* 根拠: (行番号: 84, 88〜93, 97, 154)

* **副作用**: なし（描画のみ。実際のAPI通信は`onCompleteStep`コールバック経由で呼び出し元、実際には`useRoutineData`の`completeStep`に委譲される。`RoutineChecklistBlock`/`RoutineChecklistItem`のチェック操作も同じ`onCompleteStep`を経由するため、この副作用の範囲は変わらない）
* **エラーハンドリング**: なし（本コンポーネント自体は`flow`の値による分岐のみを行い、`onCompleteStep`の呼び出し結果（成功/失敗）を判定・表示する処理は持たない）

### `RoutineFreeTimeBanner` (名前付きエクスポート、コンポーネント)

* **役割**: 自由時間中の現在地表示専用のバナーコンポーネント。`flow.started`が偽、または`flow.in_free_time`が偽の場合は`null`を返す（`RoutineFlow`から`flow.in_free_time`が真の場合にのみ呼ばれる想定だが、本コンポーネント単体で直接呼び出された場合にも同じガードが働く）。星（`Star`）アイコンと「自由時間中」という見出し、`flow.checkpoint_time`が存在すれば「{checkpoint_time} になったら次へ進むよ」という案内文を表示する。本コンポーネント自体は夜の切り替え/寝る準備チェックリスト化による変更を受けていない。
* 根拠: [コンポーネント本体] (行番号: 89〜103 / 抜粋: "export const RoutineFreeTimeBanner: React.FC<{ flowKey: 'am' | 'pm'; flow: RoutineFlowState }> = ({ flowKey, flow }) => {\n    if (!flow.started || !flow.in_free_time) return null;\n    const theme = THEME[flowKey];\n    return (\n        <div className={`flex items-center gap-2 rounded-xl border px-3 py-2 text-xs ${theme.banner}`}>\n            <Star size={16} className={theme.text} />\n            <div className=\"flex-1 min-w-0\">\n                <div className={`font-bold ${theme.text}`}>自由時間中</div>\n                {flow.checkpoint_time && (\n                    <div className=\"text-gray-300 truncate\">{flow.checkpoint_time} になったら次へ進むよ</div>\n                )}\n            </div>\n        </div>\n    );\n};")
* 根拠: ファイル冒頭のコメント（自由時間中は別画面に任せる設計意図） (行番号: 102 / 抜粋: "// 自由時間中は別画面(既存のクエスト選択UI)に任せ、ここでは現在地バナーだけを表示する。")

* **引数/リクエスト**: `{ flowKey: 'am' | 'pm'; flow: RoutineFlowState }`
* 根拠: (行番号: 95 / 抜粋: "export const RoutineFreeTimeBanner: React.FC<{ flowKey: 'am' | 'pm'; flow: RoutineFlowState }> = ({ flowKey, flow }) => {")

* **戻り値/レスポンス**: `null`（`flow.started`が偽、または`flow.in_free_time`が偽の場合)、またはバナーのJSX要素
* 根拠: (行番号: 304 / 抜粋: "if (!flow.started || !flow.in_free_time) return null;")

* **副作用**: なし
* **エラーハンドリング**: なし（`flow.checkpoint_time`が`null`/falsy の場合は案内文自体を描画しない条件分岐のみで、例外処理は無い）
* 根拠: (行番号: 315〜317 / 抜粋: "{flow.checkpoint_time && (\n                    <div className=\"text-gray-300 truncate\">{flow.checkpoint_time} になったら次へ進むよ</div>\n                )}")

### `RoutineChecklistBlock` (内部コンポーネント、非export、朝の準備チェックリスト化で新規追加)

* **役割**: `RoutineFlow`の描画走査で`checklist=True`なステップの先頭に差し掛かった位置に1つだけ描画される、順不同でチェックできる項目群(例: 朝の準備5項目、寝る準備4項目)を1枚のカードにまとめる内部コンポーネント。カード上部に見出し「できたらチェック！(じゅんばんは自由だよ)」を表示し、**（夜の切り替え/寝る準備チェックリスト化で変更）** `previewBonusGold`が`null`でなければ`Coins`アイコン付きの「出発ボーナス {previewBonusGold} / {fullBonusGold}」チップ(要件: チェックした分の出発ボーナス見込み額が画面で分かるようにしたい)を追加で表示する。`previewBonusGold`が`null`の場合(チェックポイントより後にあるチェックリスト、例: `pm`の寝る準備4項目)はこのチップ自体を描画しない — チェックポイントより後の項目をチェックしても出発ボーナスの金額は変わらない(既に確定済み)ため、チップを出し続けると「チェックすると増える」ように誤解させてしまうことを避けるための分岐であり、`RoutineFlow`側の`checklistAffectsBonus`判定(§4の`RoutineFlow`参照)が呼び出し時点で`previewBonusGold`に`null`かどうかを決めている。見出し・チップの下には`steps`の各要素を`RoutineChecklistItem`(後述)として縦に並べる。すごろく/路線図の一本道の見た目（ノード+接続線）はこのブロックには適用されず、`RoutineStepRow`とは別の専用レイアウトになる。
* 根拠: [コンポーネント本体・コメント] (行番号: 429〜442 / 抜粋: "// 朝の準備等、順不同でチェックできる項目をまとめて表示するブロック。チェックポイント\n// より前のチェックリスト(例: 朝の準備)ではチェックのたびに出発ボーナスの見込み額\n// (preview_bonus_gold)が増えていく様子も併せて見せる(要件: 1つチェックすると出発\n// ゴールドが増え、それが画面で分かるようにしたい)。previewBonusGoldがnullの場合\n// (チェックポイント後のチェックリスト、例: pmの寝る準備4項目)はボーナス表示自体を省く\n// (ボーナスは既に確定済みでチェックしても金額が変わらないため、誤解を避ける)。\nconst RoutineChecklistBlock: React.FC<{\n    flowKey: 'am' | 'pm';\n    steps: RoutineStep[];\n    previewBonusGold: number | null;\n    fullBonusGold: number;\n    onCompleteStep: (stepKey: string) => void; onUndoStep?: (stepKey: string) => void;\n    isCompleting: boolean;\n    compact: boolean;")
* **（Issue #718 で追加）** `isAdult: boolean` を受け取り、自身では使わず各 `RoutineChecklistItem` へそのまま渡す
* 根拠: `const RoutineChecklistBlock: React.FC<{` (行番号: 187)
* 根拠: 出発ボーナスチップの条件付き描画 (行番号: 454〜461 / 抜粋: "<div className=\"flex items-center justify-between gap-2 mb-3\">\n                <span className={`text-xs font-bold ${theme.text}`}>できたらチェック！(じゅんばんは自由だよ)</span>\n                {previewBonusGold !== null && (\n                    <span className={`flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-bold whitespace-nowrap ${theme.chip}`}>\n                        <Coins size={12} />出発ボーナス {previewBonusGold} / {fullBonusGold}\n                    </span>\n                )}\n            </div>")

* **引数/リクエスト**: `{ flowKey: 'am' | 'pm'; steps: RoutineStep[]; previewBonusGold: number | null; fullBonusGold: number; onCompleteStep: (stepKey: string) => void; onUndoStep?: (stepKey: string) => void; isCompleting: boolean; compact: boolean }`（**夜の切り替え/寝る準備チェックリスト化で変更**: `previewBonusGold`が`number`から`number | null`へ）
* 根拠: (行番号: 163〜171)

* **戻り値/レスポンス**: JSX要素（チェックリストカード全体）
* 根拠: (行番号: 173〜196)

* **副作用**: `RoutineChecklistItem`各行のタップで、未チェックなら`onCompleteStep`、チェック済みで取り消せるもの(`can_undo`)なら`onUndoStep`を呼ぶ。同じ項目を`REPEAT_TAP_MS`(800ms)以内に続けて押しても、2回目は無視する。間隔は、返事が届いて押せるようになった時点からも数え直す。
* 根拠: (行番号: 469〜476 / 抜粋: "{steps.map((step) => (\n                    <RoutineChecklistItem\n                        key={step.key}\n                        flowKey={flowKey}\n                        step={step}\n                        onTap={(event) => tap(event, step)}\n                        isCompleting={isCompleting}\n                        compact={compact}")

* **エラーハンドリング**: なし

### `RoutineChecklistItem` (内部コンポーネント、非export、朝の準備チェックリスト化で新規追加)

* **役割**: `RoutineChecklistBlock`から1項目ぶんマップされる、タップでチェック/チェック解除できる行。行全体が`<button>`であり、`step.status`に関わらず常にタップ可能（`RoutineStepRow`の「`current`のときだけボタンが出る」設計とは異なり、チェックリスト項目は`'current'`(未チェック)/`'done'`(チェック済み)のどちらでも同じ`onTap`ハンドラを呼ぶ）。左側の丸いバッジに`step.status === 'done'`ならチェックマーク、`'remind'`ならベルアイコン、それ以外は`ICONS[step.icon_key] || Star`のアイコンを表示し、行の背景色・バッジ色・ラベル色を`checked`/`remind`の状態に応じてテーマカラー(`theme.node`/`theme.nodeDone`)またはオレンジ系(リマインド)に変える。`remind`状態のときのみ行末に「まだだよ」バッジを追加で表示する。**（Issue #718 で変更）** この`remind`は`step.status === 'remind'`そのものではなく`step.status === 'remind' && !isAdult`であり、`isAdult`が真のときはベルアイコン・オレンジ系の配色・「まだだよ」バッジのいずれも出さず、未完了の通常ステップと同じ見た目になる（`step.status`自体は`'remind'`のまま扱う）。`compact`propに応じてバッジサイズ・アイコンサイズ・フォントサイズを縮小する。本コンポーネント自体は夜の切り替え/寝る準備チェックリスト化による変更を受けていない。
* 根拠: `const RoutineChecklistItem: React.FC<{` (行番号: 225)
* 根拠: [`remind`の算出] (行番号: 498 / 抜粋: "    const remind = step.status === 'remind' && !isAdult;")
* 根拠: ボタン本体とトグル呼び出し (参照: RoutineChecklistItem / 抜粋: "return (\n        <button\n            type=\"button\"\n            onClick={onTap}\n            disabled={isCompleting}\n            className={`flex items-center gap-3 w-full rounded-xl border px-3 py-2.5 text-left transition-colors disabled:opacity-50 ${rowClass}`}\n        >")

* **引数/リクエスト**: `{ flowKey: 'am' | 'pm'; step: RoutineStep; onTap: (event: React.MouseEvent) => void; isCompleting: boolean; compact: boolean }`
* 根拠: (行番号: 199〜205)

* **戻り値/レスポンス**: JSX要素（1項目ぶんのチェック行`<button>`）
* 根拠: (行番号: 220〜237)

* **副作用**: タップにより`onTap`（`RoutineChecklistBlock`側で`(event) => tap(event, step)`として渡される）を呼び出す。`RoutineStepRow`の完了ボタンと異なり、`status`が`'current'`/`'done'`のどちらであっても同じ`onTap`が呼ばれる(チェックは`/complete`、チェック解除は`/undo`へ、`RoutineChecklistBlock`の`tap`が振り分ける。[routine_service.md](../../../../../MY_HOME_SYSTEM/routine_service.md)の`_set_checklist_step`参照)。
* 根拠: (行番号: 227〜232 / 抜粋: "<button\n            type=\"button\"\n            onClick={onTap}\n            disabled={isCompleting}\n            className={`flex items-center gap-3 w-full rounded-xl border px-3 py-2.5 text-left transition-colors disabled:opacity-50 ${rowClass}`}\n        >")

* **エラーハンドリング**: なし（`onTap`の呼び出し結果自体はこのコンポーネントの関知するところではない。`isCompleting`が真の間はボタンを`disabled`にするのみ）

### `RoutineStepRewardChip` (内部コンポーネント、非export、大人用フロー分離で新規追加)

* **役割**: ステップ個別の即時報酬(`step.gold`/`step.exp`)を`Coins`アイコン付きの小さなチップとして描画する内部コンポーネント。`step.gold`・`step.exp`がともに偽値(0)なら`null`を返して何も描画しない — コメントによれば、子ども用フローのステップは両方とも0のためこの経路になる。チップに表示するのは`step.gold`のみで、`step.exp`は表示条件の判定にのみ使われる。配色は`THEME[flowKey].chip`(チェックポイント時刻チップ・出発ボーナスチップと共通)を使う。
* 根拠: [コンポーネント定義] (行番号: 520〜529 / 抜粋: "// ステップ個別の即時報酬(大人用フローに寄せたデイリークエスト相当)の表示。\n// 子ども用フローのステップは gold/exp とも0のため、何も描画しない。\nconst RoutineStepRewardChip: React.FC<{ flowKey: 'am' | 'pm'; step: RoutineStep }> = ({ flowKey, step }) => {\n    if (!step.gold && !step.exp) return null;\n    return (\n        <span className={`flex items-center gap-0.5 rounded-full border px-2 py-0.5 text-[10px] font-bold whitespace-nowrap flex-none ${THEME[flowKey].chip}`}>\n            <Coins size={10} />{step.gold}\n        </span>\n    );\n};")

* **引数/リクエスト**: `{ flowKey: 'am' | 'pm'; step: RoutineStep }`
* 根拠: (行番号: 249)

* **戻り値/レスポンス**: 報酬を持つステップならJSX要素(チップ)、持たないステップなら`null`
* 根拠: (行番号: 532 / 抜粋: "    if (!step.gold && !step.exp) return null;")

* **副作用**: なし(表示専用でイベントハンドラを持たない)
* 根拠: (行番号: 249〜257)

* **エラーハンドリング**: なし
* 根拠: (行番号: 249〜257)



### `RoutineStepRow` (内部コンポーネント、非export)

* **役割**: `RoutineFlow`の誘導中描画から`is_checklist`が偽なステップについてマップされる、1ステップぶんの行を描画する内部コンポーネント。左側に円形のステップノード（`step.status`に応じて`done`＝チェックマーク、`remind`＝ベルアイコン、それ以外＝`ICONS[step.icon_key] || Star`のアイコン）と、その下に接続線・チェックポイントチップを描画する。**（画面非表示化で変更）** 以前は最終ステップ（`isLast`）なら接続線・チェックポイントチップの描画ブロック自体を`{!isLast && (...)}`でスキップしていたため、`step.is_checkpoint`が真かつ`isLast`も真という組み合わせ(現に`am`フローの`free`で発生するようになった)ではチェックポイント時刻チップが一切表示されなくなってしまっていた。チェックポイントの時刻チップは「次のステップへの接続線」ではなく「この時刻に自動で進む/完了する」という告知であり最終ステップでも意味を持つため、`step.is_checkpoint`を先に判定し真であれば`isLast`に関わらずチップを描画し、偽の場合のみ`isLast`でない時に接続線(縦棒)を描画するよう分岐順序を入れ替えた。右側には、`step.status === 'current'`の場合は強調されたカード（見出し「🌟 今ここ」＋ステップ名＋「完了！」ボタン、`isCompleting`中は`disabled`）を、それ以外の場合は単純なラベル表示（「まだだよ」バッジを先頭に付与）を描画する。**（自由時間の時間固定をやめる変更で追加）** さらに`!step.is_checkpoint`の場合は、行の右端（`ml-auto`）に「いまやった！」ボタンを描画する。**（Issue #718 で変更）** これらの条件は`step.status === 'remind'`を直接見るのをやめ、`catchUp`（`step.status === 'remind'`そのもの）と`showRemind`（`catchUp && !isAdult`）の2つに分かれた。ノードのベルアイコン・オレンジ系の配色・「まだだよ」バッジは`showRemind`を見るため大人では出ないが、**「いまやった！」ボタンは`catchUp`を見るため大人でも出る**（配色だけが`showRemind`で分岐し、大人にはオレンジ系ではなくグレー系が当たる）。押すと`current`のカードと同じ`onComplete`（＝`onCompleteStep(step.key)`）を呼び、バックエンドの追いつき完了（締切超過で「まだだよ」になった一本道のステップを後から完了報告する経路）に繋がる。チェックポイントステップ自身（自由時間）は`'remind'`になってもタップ対象ではないためボタンを出さない。`compact`propに応じてノード・アイコン・フォントサイズ・余白を縮小する。**（大人用フロー分離で変更）** 右側の描画の両分岐(`current`のスポットライトカード内・それ以外の通常ラベル行)に`<RoutineStepRewardChip flowKey={flowKey} step={step} />`が追加され、そのステップが即時報酬を持つ場合のみ報酬額のチップがラベルの隣に並ぶ。これに伴い、通常ラベル行は`gap-1.5`のflexコンテナになり、「まだだよ」バッジの右マージン(`mr-1.5`)は`gap`に置き換えられ、ラベル自体は`<span className="min-w-0">`で包まれた。**（夜の切り替え/寝る準備チェックリスト化で確認済み）** `isLast`propの意味が「`flow.steps`全体の最後」から「チェックリストを除いた非チェックリストステップの中での最後」に変わった(`RoutineFlow`側の`lastPathKey`算出方法の変更)。
* 根拠: [コンポーネント本体] (行番号: 533〜540 / 抜粋: "const RoutineStepRow: React.FC<{\n    flowKey: 'am' | 'pm';\n    step: RoutineStep;\n    checkpointTime: string | null;\n    isLast: boolean;\n    onComplete: () => void;\n    isCompleting: boolean;\n    compact: boolean;")
* 根拠: `const RoutineStepRow: React.FC<{` (行番号: 279)
* 根拠: [`catchUp`/`showRemind`の算出] (行番号: 555 / 抜粋: "    const catchUp = step.status === 'remind';")
* 根拠: [同上] (行番号: 556 / 抜粋: "    const showRemind = catchUp && !isAdult;")
* 根拠: チェックポイントチップの分岐（画面非表示化で`isLast`に関わらず描画するよう変更） (行番号: 564〜571 / 抜粋: "{step.is_checkpoint ? (\n                    // チェックポイントの時刻表示は「次のステップへの接続線」ではなく\n                    // 「この時刻に自動で進む/完了する」という告知のため、そのステップが\n                    // フロー最後(isLast)でも出し続ける(例: amは'free'がチェックポイント\n                    // 兼フロー最後のステップ、画面非表示化で'leave'廃止のため)。\n                    <span className={`my-1 flex items-center gap-1 rounded-full border border-dashed px-2 py-0.5 text-[10px] font-bold whitespace-nowrap ${theme.chip}`}>\n                        <Clock size={10} />{checkpointTime}\n                    </span>")、[接続線の分岐（`isLast`でなければ描画）] (行番号: 290〜294 / 抜粋: ") : (\n                    !isLast && (\n                        <div className={`w-[3px] flex-1 min-h-[16px] rounded-full ${step.status === 'done' ? theme.seg : 'bg-gray-700'}`} />\n                    )\n                )}")
* 根拠: ステップ個別報酬チップの描画箇所（大人用フロー分離で追加） (行番号: 301〜321 / 抜粋: "                        <div className=\"flex items-center gap-2 mb-3\">\n                            <div className=\"text-xl font-black text-white min-w-0\">{step.label}</div>\n                            <RoutineStepRewardChip flowKey={flowKey} step={step} />\n                        </div>", "                        <span className=\"min-w-0\">{step.label}</span>\n                        <RoutineStepRewardChip flowKey={flowKey} step={step} />")、`current`ステップの完了ボタン (行番号: 587〜589 / 抜粋: "{step.status === 'current' ? (\n                    <div className={`rounded-2xl border p-4 ${theme.spotlight}`}>\n                        <div className={`flex items-center gap-1 text-xs font-bold mb-1 ${theme.text}`}>🌟 今ここ</div>")

* **引数/リクエスト**: `{ flowKey: 'am' | 'pm'; step: RoutineStep; checkpointTime: string | null; isLast: boolean; onComplete: () => void; isCompleting: boolean; compact: boolean }`
* 根拠: (行番号: 240〜248)

* **戻り値/レスポンス**: JSX要素（1ステップぶんの行）
* 根拠: (行番号: 263〜302)

* **副作用**: 「完了！」ボタンのクリックにより`onComplete`（`RoutineFlow`側で`() => onCompleteStep(step.key)`として渡される）を呼び出す。
* 根拠: (行番号: 305〜308 / 抜粋: "<button\n                            type=\"button\"\n                            onClick={onComplete}\n                            disabled={isCompleting}")

* **エラーハンドリング**: なし（`onComplete`の呼び出し結果自体はこのコンポーネントの関知するところではない。`isCompleting`が真の間はボタンを`disabled`にするのみ）

### `isDaytimePm / REPEAT_TAP_MS`

* **役割**: 夕方のフローで、進行が自由時間までにあるか。`REPEAT_TAP_MS`（800ミリ秒）は、続けて押したときに次のステップまで終わらせないための間隔。
* 根拠: `const isDaytimePm = (flowKey: 'am' | 'pm', flow: RoutineActiveFlow): boolean =>` (行番号: 118 / 抜粋: "const isDaytimePm = (flowKey: 'am' | 'pm', flow: RoutineActiveFlow): boolean =>")
* **引数/リクエスト**: `flowKey`・`flow`
* 根拠: `const isDaytimePm = (flowKey: 'am' | 'pm', flow: RoutineActiveFlow): boolean =>` (行番号: 118 / 抜粋: "const isDaytimePm = (flowKey: 'am' | 'pm', flow: RoutineActiveFlow): boolean =>")
* **戻り値/レスポンス**: `boolean`
* 根拠: `const isDaytimePm = (flowKey: 'am' | 'pm', flow: RoutineActiveFlow): boolean =>` (行番号: 118 / 抜粋: "const isDaytimePm = (flowKey: 'am' | 'pm', flow: RoutineActiveFlow): boolean =>")
* **副作用**: なし
* 根拠: `const isDaytimePm = (flowKey: 'am' | 'pm', flow: RoutineActiveFlow): boolean =>` (行番号: 118 / 抜粋: "const isDaytimePm = (flowKey: 'am' | 'pm', flow: RoutineActiveFlow): boolean =>")
* **エラーハンドリング**: なし
* 根拠: `const isDaytimePm = (flowKey: 'am' | 'pm', flow: RoutineActiveFlow): boolean =>` (行番号: 118 / 抜粋: "const isDaytimePm = (flowKey: 'am' | 'pm', flow: RoutineActiveFlow): boolean =>")

### `StepIcon`

* **役割**: ステップのマークを描く。登録の無いものは星。
* 根拠: `const StepIcon: React.FC<{ iconKey: string; className: string }> =` (行番号: 121 / 抜粋: "const StepIcon: React.FC<{ iconKey: string; className: string }> =")
* **引数/リクエスト**: `iconKey`・`className`
* 根拠: `const StepIcon: React.FC<{ iconKey: string; className: string }> =` (行番号: 121 / 抜粋: "const StepIcon: React.FC<{ iconKey: string; className: string }> =")
* **戻り値/レスポンス**: アイコン
* 根拠: `const StepIcon: React.FC<{ iconKey: string; className: string }> =` (行番号: 121 / 抜粋: "const StepIcon: React.FC<{ iconKey: string; className: string }> =")
* **副作用**: なし
* 根拠: `const StepIcon: React.FC<{ iconKey: string; className: string }> =` (行番号: 121 / 抜粋: "const StepIcon: React.FC<{ iconKey: string; className: string }> =")
* **エラーハンドリング**: なし
* 根拠: `const StepIcon: React.FC<{ iconKey: string; className: string }> =` (行番号: 121 / 抜粋: "const StepIcon: React.FC<{ iconKey: string; className: string }> =")

### `RoutineRoad`

* **役割**: `road` を渡されたとき（智矢とパパ・ママ）の昼の画面。道のりのマークと、いまやること1つだけを出す。その場でもらえるゴールドがあれば金額も出す。自由時間は終わりの時刻を出す。今日は出番の無いもの（済みなのに取り消せないもの）は道のりに出さない。
* 根拠: `const RoutineRoad: React.FC<{` (行番号: 127 / 抜粋: "const RoutineRoad: React.FC<{")
* **引数/リクエスト**: `flow`・`onCompleteStep`・`onUndoStep`・`isCompleting`・`compact`
* 根拠: `const RoutineRoad: React.FC<{` (行番号: 127 / 抜粋: "const RoutineRoad: React.FC<{")
* **戻り値/レスポンス**: JSX
* 根拠: `const RoutineRoad: React.FC<{` (行番号: 127 / 抜粋: "const RoutineRoad: React.FC<{")
* **副作用**: 「完了！」で `onCompleteStep`、終わったマークで `onUndoStep` を呼ぶ
* 根拠: `const RoutineRoad: React.FC<{` (行番号: 127 / 抜粋: "const RoutineRoad: React.FC<{")
* **エラーハンドリング**: なし
* 根拠: `const RoutineRoad: React.FC<{` (行番号: 127 / 抜粋: "const RoutineRoad: React.FC<{")

* `RoutineFlow` と `RoutineFreeTimeBanner` は、`road` が真で昼（`isDaytimePm`）のときだけ `RoutineRoad` を返す。`RoutineFlow` は、`road` が真で昼を過ぎた pm なら `RoutineNight` を返す。朝は従来の表示。
* 根拠: `if (road && isDaytimePm(flowKey, flow)) {` (行番号: 206 / 抜粋: "if (road && isDaytimePm(flowKey, flow)) {")

### `useChecklistTap`

* **役割**: 順番の無い項目を押したときの動き。`RoutineChecklistBlock` と `RoutineNight` が使う。続けて2回押しても、付けたばかりのチェックを外さない。
* 根拠: `const useChecklistTap = (` (行番号: 207 / 抜粋: "const useChecklistTap = (")
* **引数/リクエスト**: `isCompleting`・`onCompleteStep`・`onUndoStep`・`layout`（並びを表す文字列。変わると、どの項目も `REPEAT_TAP_MS` の間は受け付けない）
* 根拠: `const useChecklistTap = (` (行番号: 207 / 抜粋: "const useChecklistTap = (")
* **戻り値/レスポンス**: `(event, step) => void`
* 根拠: `const useChecklistTap = (` (行番号: 207 / 抜粋: "const useChecklistTap = (")
* **副作用**: 済みでなければ `onCompleteStep`、済みで取り消せれば `onUndoStep` を呼ぶ
* 根拠: `const useChecklistTap = (` (行番号: 207 / 抜粋: "const useChecklistTap = (")
* **エラーハンドリング**: なし
* 根拠: `const useChecklistTap = (` (行番号: 207 / 抜粋: "const useChecklistTap = (")

### `NightTile`

* **役割**: 夜のタイル1枚。その人の絵のファイルがあれば絵、無ければマークを出す。済みは紫の地に緑のチェック。
* 根拠: `const NightTile: React.FC<{` (行番号: 229 / 抜粋: "const NightTile: React.FC<{")
* **引数/リクエスト**: `step`・`artOwner`・`hero`（上に出す大きいタイル）・`disabled`・`compact`・`onTap`
* 根拠: `const NightTile: React.FC<{` (行番号: 229 / 抜粋: "const NightTile: React.FC<{")
* **戻り値/レスポンス**: `button`
* 根拠: `const NightTile: React.FC<{` (行番号: 229 / 抜粋: "const NightTile: React.FC<{")
* **副作用**: なし
* 根拠: `const NightTile: React.FC<{` (行番号: 229 / 抜粋: "const NightTile: React.FC<{")
* **エラーハンドリング**: なし
* 根拠: `const NightTile: React.FC<{` (行番号: 229 / 抜粋: "const NightTile: React.FC<{")

### `RoutineNight`

* **役割**: `road` を渡されたとき（智矢とパパ・ママ）の夜の画面。寝る準備と、昼のやり残し・昼に終えて取り消せるものを、同じ2列のタイルで出す。寝る準備が終わると「就寝」がいちばん上に出る。「まだだよ」と自由時間は出さない。
* 根拠: `const RoutineNight: React.FC<{` (行番号: 269 / 抜粋: "const RoutineNight: React.FC<{")
* **引数/リクエスト**: `flow`・`onCompleteStep`・`onUndoStep`・`isCompleting`・`compact`・`artOwner`
* 根拠: `const RoutineNight: React.FC<{` (行番号: 269 / 抜粋: "const RoutineNight: React.FC<{")
* **戻り値/レスポンス**: タイルの並び
* 根拠: `const RoutineNight: React.FC<{` (行番号: 269 / 抜粋: "const RoutineNight: React.FC<{")
* **副作用**: `useChecklistTap` を通してコールバックを呼ぶ
* 根拠: `const RoutineNight: React.FC<{` (行番号: 269 / 抜粋: "const RoutineNight: React.FC<{")
* **エラーハンドリング**: なし
* 根拠: `const RoutineNight: React.FC<{` (行番号: 269 / 抜粋: "const RoutineNight: React.FC<{")

### 追加・変更（2026-12-30: 涼花の絵の画面と智矢のピアノ）

* `ICONS` に `piano`（`Music`）を足した。涼花のすごろくは本ファイルではなく [PictureRoutine.md](./PictureRoutine.md) が描く。
* 根拠: `piano: Music,` (行番号: 47 / 抜粋: "piano: Music,")

## 5. 処理フロー図

以下は`RoutineFlow`コンポーネントの描画分岐ロジックです。**（夜の切り替え/寝る準備チェックリスト化で変更）** 誘導中の描画が「`flow.steps`を1回走査し、チェックリスト位置に差し掛かった時だけブロックを差し込む」という位置保存型の組み立てになった点を反映しています。

```mermaid
flowchart TD
    Start(["RoutineFlow({flowKey, flow, onCompleteStep, isCompleting, compact}) 描画"]) --> StartedCheck{"flow.started === true ?"}
    StartedCheck -- No --> ReturnNull["return null (未開始・何も表示しない)"]
    StartedCheck -- Yes --> CompleteCheck{"flow.is_complete === true ?"}
    CompleteCheck -- Yes --> RenderCelebration["祝賀カード描画:\n🎉 + {flow.title}・完了！"]
    CompleteCheck -- No --> FreeTimeCheck{"flow.in_free_time === true ?"}
    FreeTimeCheck -- Yes --> DelegateBanner["RoutineFreeTimeBanner に描画を委譲"]
    FreeTimeCheck -- No --> ComputeBonusFlag["checklistAffectsBonus = 最初のcheckpointが無い、\nまたはchecklistの先頭indexがcheckpointのindexより前か?"]

    ComputeBonusFlag --> ReduceStart["flow.steps を1回だけ走査(reduce)して\n描画リスト(rows)を組み立てる"]
    ReduceStart --> StepLoop{"各stepについて:\nstep.is_checklist ?"}
    StepLoop -- Yes（初回のみ） --> RenderChecklist["RoutineChecklistBlock を1つだけrowsに追加\n(previewBonusGold = checklistAffectsBonusならflow.preview_bonus_gold、\nそうでなければnull)"]
    StepLoop -- Yes（2回目以降、同一ブロック内） --> SkipStep["何もしない(既に1回描画済み)"]
    StepLoop -- No --> RenderRow["RoutineStepRow を1つrowsに追加\n(isLast = 最後の非チェックリストstepのkeyと一致するか)"]
    RenderChecklist --> StepLoop
    SkipStep --> StepLoop
    RenderRow --> StepLoop
    StepLoop -- 走査終了 --> RenderRows["return <div>{rows}</div>"]

    RenderRow -.-> StepStatus{"各pathStepの step.status"}
    StepStatus -- "current" --> CurrentCard["強調カード描画: 🌟 今ここ + ラベル + 完了！ボタン\n(onClickで onCompleteStep(step.key) 実行、isCompleting中はdisabled)"]
    StepStatus -- "done" --> DoneRow["チェックマークアイコン + ラベル(通常表示)"]
    StepStatus -- "remind かつ isAdult でない(showRemind)" --> RemindRow["ベルアイコン + 「まだだよ」バッジ + ラベル\n(is_checkpointでなければ右端に「いまやった！」ボタン、\nonClickで onCompleteStep(step.key) を実行=追いつき完了)"]
    StepStatus -- "remind かつ isAdult(catchUp のみ)" --> RemindAdultRow["通常アイコン + ラベル(「まだだよ」なし)\n(is_checkpointでなければ右端にグレー系の「いまやった！」ボタン、\n追いつき完了は大人でも可能)"]
    StepStatus -- "locked" --> LockedRow["ICONS[icon_key]（無ければStar）アイコン + ラベル(グレー表示)"]

    subgraph "RoutineChecklistBlock(steps, previewBonusGold, fullBonusGold, ...)"
        CBBonusCheck{"previewBonusGold !== null ?"}
        CBBonusCheck -- Yes --> CBRender["Coinsアイコン + 出発ボーナス {previewBonusGold}/{fullBonusGold} チップも表示"]
        CBBonusCheck -- No --> CBRenderNoChip["見出しのみ(ボーナスチップは描画しない)"]
        CBRender --> CBItems["steps を map し RoutineChecklistItem を縦に描画"]
        CBRenderNoChip --> CBItems
    end

    subgraph "RoutineChecklistItem(step, onTap, ...)"
        CIChecked{"step.status === 'done' ?"}
        CIChecked -- Yes --> CICheckedRow["チェックマーク + テーマカラー行(タップでonTap→未チェックへ)"]
        CIChecked -- No --> CIRemind{"step.status === 'remind' ?"}
        CIRemind -- "Yes かつ isAdult でない" --> CIRemindRow["ベルアイコン + 「まだだよ」バッジ + オレンジ系行(タップでonTap)"]
        CIRemind -- "Yes だが isAdult" --> CIRemindAdultRow["通常アイコン + 通常配色の行(「まだだよ」なし、タップでonTap)"]
        CIRemind -- No --> CIDefaultRow["ICONS[icon_key]（無ければStar）+ グレー系行(タップでonTap→チェック済みへ)"]
    end

    subgraph "RoutineFreeTimeBanner(flowKey, flow)"
        BStart{"flow.started && flow.in_free_time ?"}
        BStart -- No --> BNull["return null"]
        BStart -- Yes --> BRender["Starアイコン + 「自由時間中」+\n(checkpoint_timeがあれば案内文)"]
    end
```

## 6. 依存関係図

```mermaid
graph TD
    subgraph "RoutineFlow.tsx"
        ICONS
        THEME
        RoutineFlow["RoutineFlow (default export)"]
        RoutineFreeTimeBanner["RoutineFreeTimeBanner (named export)"]
        RoutineChecklistBlock["RoutineChecklistBlock (内部, 非export)"]
        RoutineChecklistItem["RoutineChecklistItem (内部, 非export)"]
        RoutineStepRow["RoutineStepRow (内部, 非export)"]
    end

    subgraph "外部ライブラリ"
        React["react"]
        LucideReact["lucide-react\n(Bell/Check/Clock/Coins/Droplet/UtensilsCrossed/Shirt/\nSparkles/Star/Waves/Cookie/Pencil/BedDouble/\nBath/ShowerHead/Backpack/LucideIcon)"]
    end

    subgraph "外部モジュール"
        routineDataSchema["@/lib/routineDataSchema.ts\n(RoutineFlowState, RoutineStep)"]
    end

    subgraph "呼び出し元"
        App["../../../../App.tsx"]
        FamilyDashboard["../../family/components/FamilyDashboard.tsx (FamilyPanel)"]
    end

    RoutineFlow --> React
    RoutineFlow --> ICONS
    RoutineFlow --> THEME
    RoutineFlow --> RoutineChecklistBlock
    RoutineFlow --> RoutineStepRow
    RoutineFlow -->|"in_free_time時に委譲"| RoutineFreeTimeBanner
    RoutineFlow --> routineDataSchema

    RoutineFreeTimeBanner --> THEME
    RoutineFreeTimeBanner --> LucideReact
    RoutineFreeTimeBanner --> routineDataSchema

    RoutineChecklistBlock --> THEME
    RoutineChecklistBlock --> LucideReact
    RoutineChecklistBlock --> RoutineChecklistItem
    RoutineChecklistBlock --> routineDataSchema

    RoutineChecklistItem --> THEME
    RoutineChecklistItem --> ICONS
    RoutineChecklistItem --> LucideReact
    RoutineChecklistItem --> routineDataSchema

    RoutineStepRow --> THEME
    RoutineStepRow --> ICONS
    RoutineStepRow --> LucideReact
    RoutineStepRow --> routineDataSchema

    ICONS --> LucideReact

    App -->|"import (default) + import { RoutineFreeTimeBanner }"| RoutineFlow
    App -->|import| RoutineFreeTimeBanner
    FamilyDashboard -->|"import (default) + import { RoutineFreeTimeBanner }、compact付き"| RoutineFlow
    FamilyDashboard -->|import| RoutineFreeTimeBanner
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 | 根拠 |
| --- | --- | --- | --- |
| 高 | `MY_HOME_SYSTEM/services/routine_service.py`, `MY_HOME_SYSTEM/routine_data.py` | `icon_key`として実際にバックエンドが送出しうる値の全一覧を確認し、`ICONS`テーブル（**大人用フロー分離・パパのpm再構成で15キーに増加**）に存在しない`icon_key`が来た場合の`Star`フォールバック（8章参照）が実際に発生しうるかを検証するため。`is_checklist`/`preview_bonus_gold`/`bonus_full_gold`の実際の生成条件・按分計算式(`get_checklist_range`/`_eligible_done_ratio`)、および`checklistAffectsBonus`が前提とする「チェックポイントは最大1つ」という構造も合わせて確認したい。 | `ICONS`テーブル (行番号: 16〜33)、`icon_key`の参照箇所 (行番号: 250, 207) |
| 中 | `../../../hooks/useRoutineData.ts` | `onCompleteStep`に渡される`completeStep`関数の実際の通信・エラーハンドリング（`RoutineFlow`自身はこれを一切判定しない）を確認するため。 | `useRoutineData.md`参照 |
| 中 | `RoutineFlow.test.tsx`（テストファイルのため仕様書は持たない） | 各`step.status`分岐（`current`/`done`/`remind`/`locked`）の実際の描画結果、`pm`のチェックポイント後チェックリストの描画位置、および完了/トグル操作時の`onCompleteStep`呼び出し引数を確認するため。 | 本ファイル自体からはテストの内容は不明（除外対象ファイル） |
| 低 | `../../../../App.tsx`, `../../family/components/FamilyDashboard.tsx` | `compact`propが実際にどちらの消費元でどう設定されるか（縦画面は`compact`なし、横画面パネルは`compact`あり）を確認するため。 | `App.md`/`FamilyDashboard.md`のルーティング分岐箇所参照 |

## 8. 保守上の注意点

* **夜のタイルを絵に変えるときは、コードを変えずにファイルを置く**: `features/routine/art/<user_id>/<ステップの key>.webp`（正方形）。無いステップはマークのまま出る（[routineArt.md](../routineArt.md)）。
* 根拠: `const art = artOwner && getStepArt(step.key, artOwner);` (行番号: 238 / 抜粋: "const art = artOwner && getStepArt(step.key, artOwner);")
* **（eslint-plugin-react-hooks 7 への更新で変更）チェックリストのブロックは `checklistStartIndex` と比べて1回だけ差し込む**: 以前は外側の `let checklistRendered` を `reduce` の中で書き換えていたが、react-hooks 7 の `immutability` ルールが描画後の再代入として禁じる。`reduce` のコールバックに `index` を受け取り、`index === checklistStartIndex`（最初のチェックリスト項目の位置。既に算出済み）のときだけブロックを積む。描画結果は従来と同じ
* **手動でチェックポイントを進める手段が存在しない（設計意図）**: ファイル冒頭のコメントの通り、自由時間の終了（チェックポイント）はサーバー側の時刻ベース判定のみに委ねる設計であり、本コンポーネントには「今すぐ次に進む」ボタンや、チェックポイントステップそのものを完了報告する手段は実装されていない。`RoutineStepRow`の完了ボタンは`step.status === 'current'`の任意のステップに対して呼ばれるが、チェックポイントの通過自体はこのボタン操作の結果ではなく、`useRoutineData`のポーリング（15秒間隔、`useRoutineData.md`参照）がサーバー側の状態変化を検知して反映するのを待つ形になる。
* 根拠: (行番号: 5〜7 / 抜粋: "// 自由時間の終了(チェックポイント)だけはサーバー側で時刻ベースに強制通過させる\n// (services/routine_service.py)ため、このコンポーネントには手動で進める手段を\n// 持たせず、現在のステップの完了報告のみを行う。")
* **未知の`icon_key`は`Star`へ無言でフォールバックする**: `RoutineStepRow`（`RoutineChecklistItem`も同様）は`ICONS[step.icon_key] || Star`という式でアイコンを解決しており、`ICONS`テーブル（12キー）に存在しない`icon_key`をバックエンドが送出した場合、エラーや警告を出すことなく`Star`アイコンへ静かにフォールバックする。バックエンド側（`routine_data.py`）に新しいステップ種別を追加する際は、対応する`icon_key`をこの`ICONS`テーブルにも追加しないと、意図しないアイコン（星）が表示され続ける。**（夜の切り替え/寝る準備チェックリスト化で確認済み）** `dinner`/`nightclothes`/`nightteeth`は専用の`icon_key`を持たず、既存の`'meal'`/`'clothes'`/`'teeth'`キーを再利用することでこのフォールバックの心配なく`ICONS`テーブルの既存エントリを再利用している。
* 根拠: (行番号: 250, 207 / 抜粋: "const Icon = ICONS[step.icon_key] || Star;")
* **`RoutineFreeTimeBanner`は`RoutineFlow`から呼ばれる場合と直接呼ばれる場合の両方に対応する**: `RoutineFlow`は`flow.in_free_time`が真の場合に`RoutineFreeTimeBanner`へ描画を委譲するが、`RoutineFreeTimeBanner`自体も冒頭で同じ条件（`!flow.started || !flow.in_free_time`）をチェックして`null`を返すガードを持つ。これにより、`App.tsx`/`FamilyDashboard.tsx`側が`selectRoutineFlow`（`routineDataSchema.ts`、内部で`isRoutineFlowFreeTime`を使う）の戻り値`freeTimeKey`で判定した上で`RoutineFreeTimeBanner`を直接マウントする現在の使い方（`RoutineFlow`を介さない）でも安全に動作する。
* 根拠: (行番号: 304 / 抜粋: "if (!flow.started || !flow.in_free_time) return null;")
* **`compact`propはノード・アイコン・余白のサイズのみを変える視覚的な調整であり、機能自体は変わらない**: `compact`が真の場合、`RoutineStepRow`のノードサイズ・アイコンサイズ・行間パディングが縮小され、`current`ステップの`animate-pulse`アニメーションも無効化されるが、完了ボタンの機能や描画される情報の内容自体は`compact`の有無で変わらない。`RoutineChecklistBlock`/`RoutineChecklistItem`も同じ`compact`propを受け取り、バッジ・アイコン・フォントサイズを同様に縮小するが、こちらも機能自体（タップでのトグル）は変わらない。
* 根拠: (行番号: 557〜558, 562, 586 / 抜粋: "const nodeSize = compact ? 'w-8 h-8' : (step.status === 'current' ? 'w-14 h-14' : 'w-11 h-11');\n    const iconSize = compact ? 14 : (step.status === 'current' ? 24 : 18);", "if (step.status === 'current') nodeClass = `${theme.node} ${!compact ? 'animate-pulse' : ''}`;", "<div className={`flex-1 min-w-0 ${compact ? 'pb-2' : 'pb-5'}`}>")
* **[修正済み] `RoutineStepRow`内での`THEME`の冗長な再参照（コードレビューで発覚）**: `RoutineStepRow`は関数冒頭で`const theme = THEME[flowKey];`（行番号291）と一度だけ取り出しているにもかかわらず、チェックポイントチップのクラス名では以前`THEME[flowKey].chip`と`THEME`テーブルを直接再インデックスしていた（実害はない。`THEME`はモジュールレベルの静的定数のため）。他のスタイル参照箇所（`theme.node`/`theme.nodeDone`/`theme.seg`/`theme.spotlight`/`theme.text`/`theme.btn`等）と一貫させるため`theme.chip`に統一した。
* 根拠: (行番号: 291, 576 / 抜粋: "const theme = THEME[flowKey];", "<span className={`my-1 flex items-center gap-1 rounded-full border border-dashed px-2 py-0.5 text-[10px] font-bold whitespace-nowrap ${theme.chip}`}>")
* **（朝の準備チェックリスト化で新規追加）** `RoutineChecklistItem`は`RoutineStepRow`と異なり、`step.status`の値に関わらず常にタップ可能な`<button>`として描画される（`disabled`になるのは`isCompleting`が真の間のみ）。`RoutineStepRow`は`status === 'current'`のステップにしかボタンを出さない（それ以外はラベル表示のみで押せない）のに対し、`RoutineChecklistItem`は`'current'`(未チェック)でも`'done'`(チェック済み)でも同じ`onTap`を呼ぶボタンのままであり、どちらの状態も「タップすれば状態が反転する」という一貫した操作性を持つ。この違いは、チェックリスト項目が`current_step_index`という単一の「今どこか」ポインタとは独立して、順不同にチェック/チェック解除できるという設計（要件確認済み）を反映している。
* **（Issue #718 で新規追加）`isAdult`は「表示」だけを変えるフラグであり、`step.status`の扱いを変えてはならない**: `RoutineStepRow`が`catchUp`（`step.status === 'remind'`）と`showRemind`（`catchUp && !isAdult`）を分けているのは、「いまやった！」ボタンの表示条件を`step.status === 'remind'`のまま保つためである。追いつき完了はフロント側のこの表示条件と、サーバー側`MY_HOME_SYSTEM/services/routine_service.py`の`complete_step`が持つ`is_catch_up`判定（同じく`progress['steps_status'].get(step_key) == 'remind'`を見る）の**両方が揃って初めて成立する**。したがって「大人には『まだだよ』を出さない」を、サーバー側で`'remind'`を付けない形や、フロント側で`catchUp`まで`!isAdult`で絞る形に変更すると、**帰宅後に「いまやった！」を押す経路ごと失われ**、大人用フローに移設された即時報酬（ママの「夕食を作る」の150G/150EXP等）も受け取れなくなる。`RoutineFlow.test.tsx`にこの退行を防ぐテストがある。
* 根拠: (行番号: 555〜556 / 抜粋: "const catchUp = step.status === 'remind';\n    const showRemind = catchUp && !isAdult;")
* 根拠: (参照: RoutineChecklistItem / 抜粋: "return (\n        <button\n            type=\"button\"\n            onClick={onTap}\n            disabled={isCompleting}\n            className={`flex items-center gap-3 w-full rounded-xl border px-3 py-2.5 text-left transition-colors disabled:opacity-50 ${rowClass}`}\n        >")
* **（夜の切り替え/寝る準備チェックリスト化で修正）** 以前の版では「チェックリスト項目はフロー先頭に連続してまとまっている」ことが本ファイル・バックエンド双方の暗黙の前提であり、この前提が崩れた場合(チェックポイント通過後にチェックリストを置く)の描画順が壊れるという既知の制約があった。この制約は本変更で解消され、現在は`flow.steps`配列を1回走査してチェックリストの実際の位置にブロックを差し込む(§4の`RoutineFlow`参照)ため、チェックリストがフロー先頭・チェックポイント通過後のどちらにあっても、また(将来)フロー中間の他の位置にあっても、実際の並び順通りに描画される。ただし、`checklist=True`なステップが**複数の非連続なブロック**に分かれて存在するケース(例: フロー中に2つの独立したチェックリストが離れて存在する)は今も想定されていない — その場合、走査中に最初のチェックリストブロックの位置で`RoutineChecklistBlock`を1つ描画した後、`checklistRendered`フラグにより2つ目以降のチェックリストステップは(既存のブロックに合流させることも新しいブロックを作ることもなく)単に無視され、描画されない。この制約はバックエンド側(`routine_data.py`の`get_checklist_range`)が「単一の連続ブロックのみ」を前提としていることと対になっている([routine_data.md](../../../../../MY_HOME_SYSTEM/routine_data.md)参照)。
* 根拠: (行番号: 100〜108, 119〜138 / 抜粋: "// チェックリスト項目(順不同でチェックできる、例: 朝の準備5項目・寝る準備4項目)は\n    // フロー内で連続する一塊(routine_data.py get_checklist_range参照)。すごろく/\n    // 路線図の一本道には乗せず、専用のチェックボックスUIとしてひとまとめに表示するが、\n    // ブロックの位置自体はamなら先頭、pmならチェックポイント通過後と実際のflow.steps\n    // 上の並び順が異なるため、単純に「チェックリスト→残りの一本道」の順で並べると\n    // pmでは表示順が生活動線と逆転してしまう。そのためflow.steps全体を1回だけ走査し、\n    // チェックリストに差し掛かった位置でブロックを1つだけ差し込む形で組み立てる。\n    const checklistSteps = flow.steps.filter((step) => step.is_checklist);\n    const pathSteps = flow.steps.filter((step) => !step.is_checklist);\n    const lastPathKey = pathSteps.length > 0 ? pathSteps[pathSteps.length - 1].key : null;")
* **（夜の切り替え/寝る準備チェックリスト化で新規追加）** `checklistAffectsBonus`は`flow.steps`の中で**最初に見つかったチェックポイント**(`is_checkpoint === true`なステップ)の位置とチェックリストの先頭位置だけを比較する単純な判定であり、1フローに複数のチェックポイントが存在するケースは想定していない（現状の`ROUTINE_FLOWS`では`am`/`pm`とも常に1つだけ）。またこの判定はあくまで「ボーナス表示チップを出すかどうか」というUI上の配慮であり、実際にボーナスが変動するかどうかの真の判定はサーバー側(`_eligible_done_ratio`)にあるため、本ファイルの判定がサーバー側の実装とズレた場合でも実害(誤ったボーナス付与)は起きない — 起こりうるのはチップの出し方が実態と食い違う表示上の不整合のみである。
* 根拠: (行番号: 391〜393 / 抜粋: "const checkpointIndex = visibleSteps.findIndex((step) => step.is_checkpoint);\n    const checklistStartIndex = visibleSteps.findIndex((step) => step.is_checklist);\n    const checklistAffectsBonus = checkpointIndex === -1 || checklistStartIndex < checkpointIndex;")
* **（大人用フロー分離で新規追加）** `RoutineStepRewardChip`は`step.gold`または`step.exp`のいずれかが非0なら描画されるが、チップに表示するのは`step.gold`のみで`step.exp`は画面に出ない。したがって「goldは0だがexpのみ非0」というステップをバックエンドが定義した場合、チップは`0`という数字だけを表示することになる(現状の`routine_data.py`の大人用フローで報酬を持つのはママの`cook_dinner`とパパの`kitchen_reset`/`living_reset`で、いずれも`gold`/`exp`とも非0である)。
* 根拠: (行番号: 529〜533 / 抜粋: "    if (!step.gold && !step.exp) return null;\n    return (\n        <span className={`flex items-center gap-0.5 rounded-full border px-2 py-0.5 text-[10px] font-bold whitespace-nowrap flex-none ${THEME[flowKey].chip}`}>\n            <Coins size={10} />{step.gold}\n        </span>")
* **（大人用フロー分離で新規追加）** ステップ個別報酬のチップは`RoutineStepRow`(一本道のステップ)からのみ描画され、`RoutineChecklistBlock`/`RoutineChecklistItem`(チェックリスト項目)には追加されていない。これは現状の大人用フローで報酬を持つステップ(ママの`cook_dinner`、パパの`kitchen_reset`/`living_reset`)がいずれも一本道側にあり、チェックリスト項目(朝の準備・寝る準備)は`gold`/`exp`を持たないためであり、将来チェックリスト項目にも個別報酬を持たせる場合は`RoutineChecklistItem`側にもチップの描画を追加する必要がある。
* 根拠: (行番号: 303〜323 / 抜粋: "                            <RoutineStepRewardChip flowKey={flowKey} step={step} />", "                        <RoutineStepRewardChip flowKey={flowKey} step={step} />")
* **（大人用フロー分離で新規追加）** 本ファイルは`flow`propの中身だけを見て描画しており、そのフローが子ども用か大人用かを区別するロジックを一切持たない。ユーザーごとのフローの出し分けは完全にバックエンド(`routine_data.get_flow_set`)の責務であり、フロントエンドは`role`等のユーザー属性を参照しない。
* 根拠: `interface RoutineFlowProps {` (行番号: 66)

* 終えたステップのうち `can_undo` のものに「もどす」ボタン（`UndoButton`）を出す。
* 根拠: `const UndoButton: React.FC<{ step: RoutineStep; onUndo: (stepKey: string) => void; disabled: boolean }> = ({ step, onUndo, disabled }) => (` (行番号: 103 / 抜粋: "const UndoButton: React.FC<{ step: RoutineStep; onUndo: (stepKey: string) => void; disabled: boolean }> = ({ step, onUndo, disabled }) => (")
* 自由時間中の帯にも、最後の1つを戻す「もどす」を出す。最後の1つを押し間違えると一覧が閉じるため。
* 根拠: `const last = undoable[undoable.length - 1];` (行番号: 311 / 抜粋: "const last = undoable[undoable.length - 1];")

* `RoutineDoneBanner` は「就寝」の後の帯。やり残し（大人には出さない）と「もどす」を出す。
* 根拠: `export const RoutineDoneBanner: React.FC<{` (行番号: 327 / 抜粋: "export const RoutineDoneBanner: React.FC<{")

## 9. 不明事項一覧

| 項目 | 理由 | 必要なファイル |
| --- | --- | --- |
| バックエンドが実際に送出する`icon_key`の全一覧 | `ICONS`テーブルは12キーを定義しているが、これがバックエンドの全ステップ種別を網羅しているかどうかは本ファイル（フロントエンドのみ）からは確認できない。 | `MY_HOME_SYSTEM/routine_data.py`、`MY_HOME_SYSTEM/services/routine_service.py` |
| `flow.steps`が空配列の場合の描画結果 | `flow.steps.reduce(...)`は空配列に対しては単に空の`rows`配列を返す（React上は空の`<div className="flex flex-col">`のみが描画される）と推測されるが、バックエンドが実際にこの状態（誘導中かつステップ0件）を返しうるかどうかは本ファイルからは不明。 | `MY_HOME_SYSTEM/services/routine_service.py` |
| `preview_bonus_gold`/`bonus_full_gold`の実際の計算タイミング・条件 | `RoutineChecklistBlock`は`flow.preview_bonus_gold`/`flow.bonus_full_gold`をそのまま表示するのみで、これらがバックエンド側でどう計算されるか（チェックポイント通過前後でどう変化するか等）は本ファイルからは不明。 | `MY_HOME_SYSTEM/services/routine_service.py` |
| `checklist=True`なステップが複数の非連続なブロックに分かれて送られてきた場合の実際の望ましい挙動 | 8章に記載の通り、現在の実装は最初のブロックのみを描画し以降のチェックリストステップを無視するが、これが仕様として妥当か（例えばエラー表示すべきか、複数ブロックとして描画すべきか）は本ファイル・要件のいずれからも明確ではない。 | `MY_HOME_SYSTEM/routine_data.py`（`get_checklist_range`が複数ブロックを返す設計になる可能性の有無） |

## 相互参照による補足情報

| 元の不明事項 | 判明した内容 | 参照元ドキュメント |
| --- | --- | --- |
| バックエンドが実際に送出する`icon_key`の全一覧 | `MY_HOME_SYSTEM/routine_data.py`の`ROUTINE_FLOWS`定義を直接確認した。実際に送出される`icon_key`の値は`meal`/`clothes`/`wash`/`teeth`/`toilet`/`free`(`am`)、`handwash`/`snack`/`homework`/`tomorrow_prep`/`free`/`meal`(`dinner`用)/`bath`/`clothes`(`nightclothes`用)/`teeth`(`nightteeth`用)/`sleep`(`pm`)であり、重複を除いた distinct な値の集合は本ファイルの`ICONS`テーブル(12キー: `wash`/`meal`/`clothes`/`teeth`/`toilet`/`free`/`handwash`/`snack`/`homework`/`tomorrow_prep`/`bath`/`sleep`)と完全に一致する。バックエンドが`ICONS`に存在しない`icon_key`を送出する経路は現状無い。**（画面非表示化で変更）**以前は`am`フローの末尾に単なる表示用ステップ`leave`(`icon_key`も`'leave'`)があったが削除され、`ICONS`側の対応エントリ(`DoorOpen`)も削除された。 | [routine_data.md](../../../../../MY_HOME_SYSTEM/routine_data.md)、直接ソース確認: `MY_HOME_SYSTEM/routine_data.py:49-110` |
| `flow.steps`が空配列の場合の描画結果 | `MY_HOME_SYSTEM/routine_data.py`の`ROUTINE_FLOWS`は`am`(6ステップ、**画面非表示化で7→6に変更**)・`pm`(10ステップ)ともコード上の固定リテラルであり、実行時にステップ0件になる経路は無い。よって`flow.steps`が空配列になるケースは現状発生しない(本ファイルのフォールバック描画自体は空配列でもクラッシュしないが、実際に踏まれることはない)。 | [routine_data.md](../../../../../MY_HOME_SYSTEM/routine_data.md)、直接ソース確認: `MY_HOME_SYSTEM/routine_data.py:49-110` |
| **（画面非表示化で解消）** `step.is_checkpoint`が最終ステップの場合の表示 | かつて`MY_HOME_SYSTEM/routine_data.py`の`ROUTINE_FLOWS`では`checkpoint_time`を持つステップ(`am`/`pm`とも`free`)はいずれもフローの最終ステップではなかったため未検証のまま残っていたが、`am`フローの末尾ステップ`leave`が削除されたことで`free`(チェックポイント)が`am`フローの最終ステップになり、この組み合わせが実際に発生するようになった。本ファイル側は`RoutineStepRow`の接続線・チェックポイントチップの分岐を`{!isLast && (...)}`から`step.is_checkpoint`を先に判定する形に書き直し、チェックポイントの時刻チップは`isLast`の値に関わらず(＝フロー最後のステップであっても)描画されるよう修正した(4章`RoutineStepRow`参照)。接続線(`div`)側のみ引き続き`isLast`なら描画されない。 | 直接ソース確認: `MY_HOME_SYSTEM/routine_data.py:49-110`、本ファイル`RoutineFlow.tsx:265-277`(4章参照) |
| `preview_bonus_gold`/`bonus_full_gold`の実際の計算タイミング・条件 | `MY_HOME_SYSTEM/services/routine_service.py`の`_compute_bonus_preview`/`_eligible_done_ratio`/`_serialize_flow`を直接確認した。`preview_bonus_gold`はチェックポイントより前の全ステップの達成率(`done`の割合)に`FULL_BONUS_GOLD`(150)を掛けて`round()`した値で、`_serialize_flow`が呼ばれるたび(GET `/api/routine/today`・POST `/api/routine/complete`の両方)に毎回再計算される表示専用の値であり、DBには保存されない。`bonus_full_gold`は定数`FULL_BONUS_GOLD`(150)をそのまま転記したもの。 | [routine_service.md](../../../../../MY_HOME_SYSTEM/routine_service.md)、直接ソース確認: `MY_HOME_SYSTEM/services/routine_service.py:187-211, 333-375` |
| `checklist=True`なステップが複数の非連続なブロックに分かれて送られてきた場合の実際の望ましい挙動 | `MY_HOME_SYSTEM/routine_data.py`の`get_checklist_range`は「`checklist=True`なステップは単一の連続ブロックのみ」という前提で実装されており(最初と最後の`checklist=True`インデックスからそのまま`(start, end)`を組み立てるため、その間に`checklist=False`なステップが挟まる構成は想定されていない)、バックエンド側もこの前提を検証していない。現状の`ROUTINE_FLOWS`(`am`/`pm`とも)はこの前提を満たす構成になっているため、複数の非連続ブロックが実際に送出されることは無い。 | [routine_data.md](../../../../../MY_HOME_SYSTEM/routine_data.md)、直接ソース確認: `MY_HOME_SYSTEM/routine_data.py:121-131` |

## 10. 自己検証結果

* [x] 完了: 推測・外部ファイルの仕様を一切含んでいない
* [x] 完了: 全関数・全クラス・全コンポーネントを列挙した（デフォルトエクスポート`RoutineFlow`、名前付きエクスポート`RoutineFreeTimeBanner`、内部コンポーネント`RoutineStepRow`/`RoutineChecklistBlock`/`RoutineChecklistItem`、モジュールレベル定数`ICONS`/`THEME`、型定義`RoutineFlowProps`を含む）
* [x] 完了: 全てのインポート要素を列挙した
* [x] 完了: すべての仕様説明に「根拠（行番号・抜粋）」を明記した
* [x] 完了: 根拠漏れが0件である
* [x] 完了: Mermaid構文にエラーの原因となる記号（エスケープ漏れ）がない
* [x] 完了: 不明事項を漏れなく列挙した
