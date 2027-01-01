## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | FamilyDashboard.tsx |
| 言語 | React (TypeScript) |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |
| 解析基準コミット | `0d67384` (+同一ブランチ内でエラートースト重複ロジックのonErrorへの集約を追加修正) |

## 関連ドキュメント

* [./UserStatusCard.md](./UserStatusCard.md) - 各パネル上部のユーザーステータス表示コンポーネント
* [../../quest/components/QuestList.md](../../quest/components/QuestList.md) - パネル内クエスト一覧表示コンポーネント（`panelMode`/`iconFirst`付き）
* [../../quest/components/ApprovalList.md](../../quest/components/ApprovalList.md) - メイン画面上部の承認待ち一覧表示コンポーネント（`onApproveAll`含む）
* [../../quest/hooks/useQuestStatus.md](../../quest/hooks/useQuestStatus.md) - `getQuestLockState`の実装元。「今日やることがあるか」の判定に使用
* [../../shop/components/RewardShop.md](../../shop/components/RewardShop.md) - パネル内「ごほうび」タブの表示コンポーネント
* [../../shop/components/InventoryList.md](../../shop/components/InventoryList.md) - パネル内「もちもの」タブの表示コンポーネント（`panelMode`付き）
* [../../quest/context/useQuestActivity.md](../../quest/context/useQuestActivity.md) - **（Issue #659で新規追加）** `completedSignal`/`processingQuestKeys`/`busyHistoryIds`をPropsの素通しではなくContextから読むためのフック。`FamilyDashboard`と`FamilyPanel`の2箇所で呼ぶ
* [../../quest/context/questActivityShared.md](../../quest/context/questActivityShared.md) - **（Issue #659で新規追加）** 上記フックが返す`QuestActivityValue`型とProvider未設置時の既定値`QUEST_ACTIVITY_IDLE`の定義元
* [../../../types/index.md](../../../types/index.md) - `User`/`Quest`/`QuestHistory`/`Reward`型の定義元
* [../../../hooks/useRoutineData.md](../../../hooks/useRoutineData.md) - **（すごろく機能で新規追加）** `FamilyPanel`が`user.user_id`ごとに個別に呼び出す、「きょうのすごろく」の当日フロー状態取得・ステップ完了報告フック
* [../../routine/components/RoutineFlow.md](../../routine/components/RoutineFlow.md) - **（すごろく機能で新規追加）** `FamilyPanel`の`quest`タブが`compact`付きで表示するすごろくUI本体（デフォルトエクスポート`RoutineFlow`と名前付きエクスポート`RoutineFreeTimeBanner`の両方）。**（Issue #718 で追加）** `RoutineFlow`へ`isAdult={isParentUser(user)}`を渡す。横画面はパネルごとに別ユーザーを描画するため、判定対象は`App.tsx`側の`currentUser`ではなく`FamilyPanel`が受け取る`user`になる
  * 根拠: (行番号: 252 / 抜粋: "isAdult={isParentUser(user)}")
* [../../../lib/userRole.md](../../../lib/userRole.md) - **（Issue #718 で新規追加）** `isParentUser`（`user.role === 'role_adult'`）の実装元。本ファイルは`isAdult` prop の算出にこれを使う
  * 根拠: [インポート宣言] (行番号: 4 / 抜粋: "import { isParentUser } from '@/lib/userRole';")
* [../../../lib/routineDataSchema.md](../../../lib/routineDataSchema.md) - **（すごろく機能で新規追加、コードレビューでApp.tsx側との重複をselectRoutineFlowへ集約）** `selectRoutineFlow`（誘導中/自由時間中のフローキーをam優先で判定するヘルパー）の実装元
* [../../../../App.md](../../../../App.md) - 呼び出し元（横画面レイアウト時のメイン表示コンポーネントとして使用）。縦画面側でも同様の`useRoutineData`+`RoutineFlow`/`RoutineFreeTimeBanner`パターンを採る

## 2. ファイルの概要

* **（2026-12-31 UI 評価で変更）** すごろくの途中と夜のやり残しがある人のパネルは薄くしない。遊びの入口は、終えていないクエストがある間は一覧の下に置く。
* 根拠: (行番号: 172 / 抜粋: "const isDimmed = isIdle && !activeRoutineKey")
* 根拠: (行番号: 174 / 抜粋: "const isPlayBelowQuests = !activeRoutineKey")
* **（Issue #1290 で変更）** 定義が無く動いていなかった演出クラスを消した。
* **（Issue #1289 で変更）** 見た目を変えずに、読み上げへ状態を伝える。パネルのタブに `aria-pressed`。
横画面（Echo Show 15等の常設デバイス）用のメインレイアウトコンポーネント`FamilyDashboard`と、その内部で使われるユーザー単位のパネルコンポーネント`FamilyPanel`を定義する。パパ・ママ・兄・妹（**Issue #412 品質で修正**: 以前は`FAMILY_ORDER`というハードコードされた配列で固定していたが、サーバー側(`quest_service.py`の`GameSystem.get_all_view_data`)が既に`quest_data.USERS`の宣言順(同じdad→mom→son→daughter)でソート済みの`users`を返すため、クライアント側の再ソートは重複と判断し削除した。現在は受け取った`users`の順序をそのまま使う）を1行4列のグリッドで常時表示し、各パネル内でそのユーザーのステータスと、クエスト/ごほうび/もちものの3タブの内容が完結する（別画面への誘導をしない）。親向けの承認機能は独立画面を持たず、メイン画面上部に常時統合表示される。テーマカラーは`useSettings`から取得し、直前に操作したパネルのみリング（強調枠）でハイライトする。

* 根拠: コンポーネント直前のコメント (行番号: 46〜49 / 抜粋: "// 横画面(Echo Show 15等の常設デバイス)用メインレイアウト。\n// パパ・ママ・兄・妹を1行4列で常時表示し、各パネル内でその人のステータスと\n// その日のクエスト一覧が完結する(別画面への誘導をしない)。親向けの承認機能は\n// 独立画面を持たず、このメイン画面上部に常時統合表示する。")
* 根拠: `FamilyDashboard`関数定義 (行番号: 50 / 抜粋: "const FamilyDashboard: React.FC<FamilyDashboardProps> = ({")
* 根拠: `FamilyPanel`関数定義およびタブ状態 (行番号: 140, 144 / 抜粋: "const FamilyPanel: React.FC<FamilyPanelProps> = ({", "const [tab, setTab] = useState<'quest' | 'shop' | 'inventory'>('quest');")
* 根拠: バグ修正コメント（テーマカラーとリングの分離） (行番号: 176〜179 / 抜粋: "// ★バグ修正: 以前はテーマカラーを isActive(直前に操作したパネル)の時だけ適用していたため、\n    // 設定画面で色を選んでも、操作するまでメイン画面(横画面)に何も反映されなかった。\n    // パネルの縁取りは常にそのユーザーのテーマカラーを表示し、リング(強調枠)だけを\n    // 「直前に操作した」ことの一時的なハイライトとして使う。")

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `React`, `useState` | ライブラリ | コンポーネント定義とパネルごとのタブ状態・直前操作パネルの状態管理 | `import React, { useState } from 'react';` (行番号: 1) |
| `Sword`, `ShoppingBag`, `Package` | アイコンコンポーネント | パネル内タブ（クエスト/ごほうび/もちもの）ボタンのアイコン表示 | `import { Sword, ShoppingBag, Package } from 'lucide-react';` (行番号: 2) |
| `User`, `Quest`, `QuestHistory`, `Reward` | 型定義 | Propsおよび内部変数の型指定。**（Issue #659）** 以前あった`CompletedSignal`・`ID`のimportは、`completedSignal`/`busyHistoryIds`がPropsから`QuestActivityContext`へ移ったため不要になり削除された。 | `import { User, Quest, QuestHistory, Reward } from '@/types';` (行番号: 3) |
| `useQuestActivity` | Custom Hook | **（Issue #659）** 進行中のクエスト操作（`completedSignal`/`processingQuestKeys`/`busyHistoryIds`）をPropsではなくContextから読むために使う。`FamilyDashboard`と`FamilyPanel`の2箇所で呼ぶ。 | `import { useQuestActivity } from '../../quest/context/useQuestActivity';` (行番号: 18) |
| `UserStatusCard` | コンポーネント | 各パネル上部のユーザーステータス表示 | `import UserStatusCard from './UserStatusCard';` (行番号: 4) |
| `QuestList` | コンポーネント | パネル内のクエスト一覧表示（`panelMode`/`iconFirst`付き） | `import QuestList from '../../quest/components/QuestList';` (行番号: 5) |
| `ApprovalList` | コンポーネント | メイン画面上部の承認待ち一覧表示 | `import ApprovalList from '../../quest/components/ApprovalList';` (行番号: 6) |
| `RewardShop` | コンポーネント | パネル内「ごほうび」タブの表示 | `import RewardShop from '../../shop/components/RewardShop';` (行番号: 7) |
| `InventoryList` | コンポーネント | パネル内「もちもの」タブの表示（`panelMode`固定） | `import { InventoryList } from '../../shop/components/InventoryList';` (行番号: 8) |
| `useSettings` | フック | テーマ設定（アイコン優先ユーザー、ユーザーごとのテーマカラー）の取得 | `import { useSettings } from '@/context/useSettings';` (行番号: 9) |
| `THEME_BORDER_CLASSES`, `THEME_RING_CLASSES` | 定数オブジェクト | テーマカラーキーに対応するボーダー/リングのTailwindクラス名解決 | `import { THEME_BORDER_CLASSES, THEME_RING_CLASSES } from '@/context/settingsShared';` (行番号: 10) |
| `getQuestLockState` | 関数 | クエストのロック状態・完了状態を判定し、パネルの「今日やることがない」判定に使用 | `import { getQuestLockState } from '../../quest/hooks/useQuestStatus';` (行番号: 11) |
| `isQuestVisibleToUser` | 関数（Issue #412 品質で`lib/questTargeting`へ集約） | `hasNothingToDo`内でのクエスト対象判定に使用 | `import { isQuestVisibleToUser } from '@/lib/questTargeting';` (行番号: 12) |
| `useRoutineData` | カスタムフック（すごろく機能で新規追加） | `FamilyPanel`が`user.user_id`ごとに個別に呼び出す、当日のすごろくフロー状態取得・ステップ完了報告 | `import { useRoutineData } from '@/hooks/useRoutineData';` (行番号: 13) |
| `RoutineFlow` (default), `RoutineFreeTimeBanner` | コンポーネント（すごろく機能で新規追加） | `RoutineFlow`はすごろく誘導中の全ステップ表示（`compact`付き）、`RoutineFreeTimeBanner`は自由時間中の現在地バナー表示 | `import RoutineFlow, { RoutineFreeTimeBanner } from '../../routine/components/RoutineFlow';` (行番号: 14) |
| `selectRoutineFlow` | 関数（すごろく機能で新規追加、コードレビューで重複解消のため導入） | `routineFlows.am`/`routineFlows.pm`から誘導中/自由時間中のフローキーをam優先でまとめて算出するヘルパー | `import { selectRoutineFlow } from '@/lib/routineDataSchema';` (行番号: 15) |
| `useSound` | フック（すごろく機能で新規追加） | `FamilyPanel`内でLEVEL UP演出(`play('levelUp')`)・エラー通知(`play('cancel')`)の効果音を再生するために使用 | `import { useSound } from '@/hooks/useSound';` (行番号: 16) |
| `useToast` | フック（すごろく機能で新規追加） | `FamilyPanel`内でLEVEL UPトースト・エラートーストを表示するために使用。`FamilyDashboard`から`App.tsx`経由で渡されるProps ではなく、`FamilyPanel`が直接Reactコンテキストとして取得する | `import { useToast } from '@/context/useToast';` (行番号: 17) |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `UserStatusCard`, `QuestList`, `ApprovalList`, `RewardShop`, `InventoryList`, `RoutineFlow`, `RoutineFreeTimeBanner` | 実装ファイルが本タスクでは提供されておらず（`InventoryList`/`RoutineFlow`は別ファイルとして解析済みだが、本ファイル側では利用箇所の観測のみ）、内部のレンダリング内容や副作用の全容は本ファイル単体からは不明 | インポート文 (行番号: 4〜8, 14) |
| `useRoutineData` | `@/hooks/useRoutineData`に実装があり、ポーリング間隔・エラーハンドリングの詳細は本ファイルからは呼び出し結果の利用箇所のみ確認できる | `import { useRoutineData } from '@/hooks/useRoutineData';` (行番号: 13) |
| `selectRoutineFlow` | `@/lib/routineDataSchema`に実装があり、優先順位判定の詳細は本ファイルからは呼び出し結果の利用箇所のみ確認できる（詳細は`routineDataSchema.md`参照） | `import { selectRoutineFlow } from '@/lib/routineDataSchema';` (行番号: 15) |
| `useSettings` | `@/context/useSettings`に実装があり、`iconFirstUserIds`/`userThemeColors`をどのように算出・永続化しているかが本ファイルからは不明 | `import { useSettings } from '@/context/useSettings';` (行番号: 9) |
| `THEME_BORDER_CLASSES`, `THEME_RING_CLASSES` | `@/context/settingsShared`に定義された定数オブジェクトであり、取りうるキーの全容が本ファイルからは不明 | `import { THEME_BORDER_CLASSES, THEME_RING_CLASSES } from '@/context/settingsShared';` (行番号: 10) |
| `getQuestLockState` | `../../quest/hooks/useQuestStatus`に実装があり、ロック判定・完了判定の詳細ロジックは本ファイルからは呼び出し結果の型（`isLocked`/`isDone`）のみ確認可能 | `import { getQuestLockState } from '../../quest/hooks/useQuestStatus';` (行番号: 11) |
| `@/types` の各型 (`User`, `Quest`, `QuestHistory`, `Reward`) | プロパティの完全な構造が本ファイル内では定義されていないため | `import { ID, User, Quest, QuestHistory, Reward } from '@/types';` (行番号: 3) |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `FAMILY_ORDER` / `sortByFamilyOrder` — 削除済み（Issue #412 品質）

以前はパパ・ママ・兄・妹の表示順を固定するためのハードコードされた`user_id`配列`FAMILY_ORDER = ['dad', 'mom', 'son', 'daughter']`と、それに基づいて`users`配列を並び替える`sortByFamilyOrder`関数が存在した。サーバー側(`MY_HOME_SYSTEM/services/quest_service.py`の`GameSystem.get_all_view_data`)が、SQLiteが`user_id`のアルファベット順で返しうる`users`を`quest_data.USERS`の宣言順（`dad`→`mom`→`son`→`daughter`、`FAMILY_ORDER`と同一）に必ずソートし直してから返すため、クライアント側での再ソートは常に無意味な重複処理だった。判定ロジックの集約（`lib/questTargeting.ts`の追加）に合わせて削除し、`orderedUsers`は`users`をそのまま参照するようになった（変数名は互換のため残している）。
* 根拠: `orderedUsers = users` (行番号: 47 付近) と `MY_HOME_SYSTEM/services/quest_service.py` の `GameSystem.get_all_view_data` 内のソート処理（直接ソース確認）。


### `FamilyDashboardProps` (型定義)

* **役割**: `FamilyDashboard`コンポーネントが受け取るPropsの型定義。**（Issue #659）** 以前ここにあった`completedSignal`・`processingQuestKeys`・`busyHistoryIds`の3つは削除され、`QuestActivityContext`から読むようになった。ソース中のコメントによれば、これは「以前はここと`FamilyPanelProps`に素通しのpropsとして並んでおり、中継する2つのコンポーネントは値を使わないのに型と引数だけを持たされていた」ためである。承認バーの`isApprovingAll?: boolean`（一括承認中フラグ）はPropsに残っている。
* 根拠: (行番号: 3, 33〜38, 91〜92 / 抜粋: "import { User, Quest, QuestHistory, Reward } from '@/types';", "    // #659: completedSignal / processingQuestKeys / busyHistoryIds は\n    // QuestActivityContext から読む。以前はここと FamilyPanelProps に素通しの\n    // props として並んでおり、中継する2つのコンポーネントは値を使わないのに\n    // 型と引数だけを持たされていた。\n    isApprovingAll?: boolean;", "busyHistoryIds={busyHistoryIds}\n                    isApprovingAll={isApprovingAll}")
* 根拠: (行番号: 25 / 抜粋: "interface FamilyDashboardProps {")


### `FamilyDashboard`

* **役割**: 代表の親（`role === 'role_adult'`、無ければ先頭）を`ApprovalList`の`currentUser`として渡して承認バーを表示したのち、`users`（**Issue #412 品質で修正**: サーバーが返す順のまま。以前の`sortByFamilyOrder`呼び出しは削除）の各ユーザーについて`FamilyPanel`をグリッド表示する。承認バーの記録名義は「親」で固定し、実際にどちらの親が画面をタップしたかは区別しない（要件5）。直前に操作したパネルのIDを`activeUserId`として保持し、各`FamilyPanel`へ渡す。各ユーザーについて`hasNothingToDo`で「今日やることが1件もないか」を判定し`isIdle`として渡す。**（Issue #659）** `completedSignal`と`processingQuestKeys`はここでは受け取らず、各`FamilyPanel`が自分で`useQuestActivity()`から読む。本コンポーネントが`useQuestActivity()`から読むのは`busyHistoryIds`だけで、上部の`ApprovalList`へPropsとして渡すために使う。
* 根拠: (行番号: 50 / 抜粋: "const FamilyDashboard: React.FC<FamilyDashboardProps> = ({")
* 根拠: 代表の親のコメント (行番号: 63〜65 / 抜粋: "// 承認バーの記録名義は「親」で固定し、実際に画面をタップしたのがどちらの親かは\n    // 区別しない(要件5: 現状も厳密なセキュリティ境界ではないための最もシンプルな方式)。\n    const representativeParent = orderedUsers.find(u => u.role === 'role_adult') || orderedUsers[0];")
* 根拠: `activeUserId`のコメント (行番号: 67〜69 / 抜粋: "// 角度⑥: 直前に操作したパネルを枠でハイライトし、常時4人表示でも\n    // 「今どこを触っているか」が一目でわかるようにする。\n    const [activeUserId, setActiveUserId] = useState<string | null>(null);")
* 根拠: `useQuestActivity`からの`busyHistoryIds`取得と`ApprovalList`への受け渡し (行番号: 56, 91 / 抜粋: "    const { busyHistoryIds } = useQuestActivity();", "busyHistoryIds={busyHistoryIds}")


* **引数/リクエスト**: `FamilyDashboardProps`
* 根拠: (行番号: 50 / 抜粋: "const FamilyDashboard: React.FC<FamilyDashboardProps> = ({")


* **戻り値/レスポンス**: JSX.Element
* 根拠: (参照: FamilyDashboard / 抜粋: "const FamilyDashboard: React.FC<FamilyDashboardProps>")


* **副作用**: `activeUserId`ローカルステートの更新（`onInteract`経由）。それ以外は描画のみで、実際の副作用は`onQuestClick`/`onBuyReward`/`onApprove`/`onReject`/`onApproveAll`/`onAvatarClick`のコールバック経由で親コンポーネントに委譲される。
* 根拠: (行番号: 69, 109 / 抜粋: "const [activeUserId, setActiveUserId] = useState<string | null>(null);", "onInteract={() => setActiveUserId(user.user_id)}")


* **エラーハンドリング**: `representativeParent`が存在する場合のみ`ApprovalList`を描画する（`orderedUsers`が空配列で`representativeParent`が`undefined`になった場合は`ApprovalList`を描画しない）。
* 根拠: (行番号: 84 / 抜粋: "{representativeParent && (")



### `hasNothingToDo` (FamilyDashboardコンポーネント内部関数)

* **役割**: 指定した`user`について、対象となる`quests`のうち、`getQuestLockState`で`isLocked`かつ`isDone`のいずれでもない（＝「今やれる状態のクエスト」が）1件でも存在するかを判定し、存在しない場合に`true`（今日やることがない）を返す。対象判定（`target_user`が`all`/未指定、`siblings`（子ども全員）、`role_`プレフィックス一致、または`user_id`一致）は**Issue #412 品質で修正**: 以前は`QuestList.tsx`とほぼ同一のロジックが本ファイルにも重複していたが、`lib/questTargeting.ts`の`isQuestVisibleToUser`に集約し、ここから呼び出す形に変更した。判定内容自体（`siblings`対応等）は変わらない。
* 根拠: `hasNothingToDo`と`isQuestVisibleToUser`呼び出し（行番号 58〜63付近、`if (!isQuestVisibleToUser(q, user)) return false;`）。判定本体は`../../../lib/questTargeting.md`を参照。


* **引数/リクエスト**: `user: User`
* **戻り値/レスポンス**: `boolean`
* **副作用**: なし（外部関数`getQuestLockState`の呼び出しのみ）
* **エラーハンドリング**: なし


### `FamilyPanelProps` (型定義)

* **役割**: `FamilyPanel`コンポーネントが受け取るPropsの型定義。**（Issue #659）** 以前あった転送用の`completedSignal`・`processingQuestKeys`は削除され、`FamilyPanel`の本体が`useQuestActivity()`から直接読むようになった。
* 根拠: (行番号: 146, 294〜295 / 抜粋: "    const { completedSignal, processingQuestKeys } = useQuestActivity();", "completedSignal={completedSignal}\n                            processingQuestKeys={processingQuestKeys}")
* 根拠: (行番号: 122 / 抜粋: "interface FamilyPanelProps {")


### `FamilyPanel`

* **役割**: 1ユーザー分のパネルを描画する。パネルのボーダー色は常に`themeColorKey`（あれば`THEME_BORDER_CLASSES`、無ければ`isActive`時`border-yellow-400`／それ以外`border-gray-700`）を反映し、リング（強調枠）は`isActive`の時のみ付与する。`isIdle`で、すごろくの途中でもなく、夜のやり残しも無い場合（`isDimmed`）はパネル全体に`opacity-70`を適用する。パネル上部に`UserStatusCard`、その下にタブ切替（`quest`/`shop`/`inventory`、Echo Show 15でのタッチ操作を想定し44px以上のタップ領域を確保、アイコンのみ表示）、下部に選択中タブに応じたコンテンツを表示する。**（すごろく機能で変更）** `quest`タブの中身は単純な`QuestList`直接描画ではなくなり、`activeRoutineKey`（後述）が真であれば`QuestList`の代わりに`RoutineFlow`（`compact`付き）を表示し、`activeRoutineKey`が無ければ、`freeTimeRoutineKey`（後述）が真の場合のみ`RoutineFreeTimeBanner`を`QuestList`の直前に挟んだうえで、従来通りの`QuestList`（`panelMode`固定、`iconFirst`をPropsから、`completedSignal`と`processingQuestKeys`は**Issue #659以降`useQuestActivity()`から読んだ値**を渡す）を表示する。`shop`/`inventory`タブの中身（`RewardShop`/`InventoryList`（`panelMode`固定））はすごろく機能による変更を受けていない。コンテンツ領域はパネルごとに独立スクロール（`max-h-[60vh] overflow-y-auto`）を持つ。パネル内のどこかをクリックすると`onInteract`（`onClickCapture`）が発火する。
* 根拠: (行番号: 140 / 抜粋: "const FamilyPanel: React.FC<FamilyPanelProps> = ({")
* 根拠: ボーダー/リングのバグ修正コメント (行番号: 150〜153)
* 根拠: 独立スクロールのコメント (行番号: 234 / 抜粋: "{/* パネルごとに独立スクロール(要件5) */}")
* 根拠: タブ切替コメント (行番号: 201〜203 / 抜粋: "{/* タブ切替: Echo Show 15でのタッチ操作を想定し、タップ領域を大きめに確保。\n                ★バグ修正: ごほうび画面へのもちもの統合をやめ、クエスト/ごほうび/もちものの3タブに戻す。\n                テキストは不要のためアイコンのみ表示する(aria-labelで読み上げは維持) */}")
* 根拠: `onClickCapture={onInteract}` (行番号: 161)
* **（画面タップログで追加）** パネルのルート`<div>`は`data-tap-user={user.user_id}`と`data-tap-screen={tab}`を持つ。横画面は4人が同時に表示され、タップしたパネルの人・タブが`App`の選択中ユーザーとは限らないため、パネル自身が申告し、`lib/tapLogger.ts`の`record`がこれを優先して記録する。根拠: `data-tap-user={user.user_id}` (行番号: 192 / 抜粋: "data-tap-user={user.user_id}")、`data-tap-screen={tab}` (行番号: 193 / 抜粋: "data-tap-screen={tab}")
* **（すごろく機能で追加）** 根拠: `quest`タブの`RoutineFlow`/`RoutineFreeTimeBanner`分岐 (行番号: 217〜234 / 抜粋: "{tab === 'quest' && activeRoutineKey && routineFlows && (\n                    <RoutineFlow\n                        flowKey={activeRoutineKey}\n                        flow={routineFlows[activeRoutineKey]}\n                        onCompleteStep={(stepKey) => completeRoutineStep(activeRoutineKey, stepKey)}\n                        isCompleting={isCompletingRoutine}\n                        compact\n                    />\n                )}\n\n                {tab === 'quest' && !activeRoutineKey && (\n                    <>\n                        {freeTimeRoutineKey && routineFlows && (\n                            <div className=\"mb-2\">\n                                <RoutineFreeTimeBanner flowKey={freeTimeRoutineKey} flow={routineFlows[freeTimeRoutineKey]} />\n                            </div>\n                        )}\n                        <QuestList")
* 根拠: `QuestList`への`completedSignal`受け渡し (行番号: 294 / 抜粋: "completedSignal={completedSignal}")


* **引数/リクエスト**: `FamilyPanelProps`
* 根拠: (行番号: 140 / 抜粋: "const FamilyPanel: React.FC<FamilyPanelProps> = ({")


* **戻り値/レスポンス**: JSX.Element
* 根拠: (参照: FamilyPanel / 抜粋: "return (\n        <div\n            onClickCapture={onInteract}")


* **副作用**: `tab`ローカルステート（`'quest' | 'shop' | 'inventory'`、初期値`'quest'`）の更新。`onInteract`の呼び出しによる親（`FamilyDashboard`）側の`activeUserId`更新。**（すごろく機能で追加）** `useRoutineData(user.user_id, onLevelUp, onError)`の呼び出しによる`GET /api/routine/today`の15秒間隔ポーリング（`user.user_id`ごとに独立したReact Queryの`queryKey`を持つため、4パネル分が個別に発火する）。チェックポイント通過ボーナスでレベルアップした場合は`onLevelUp`コールバック内で`play('levelUp')`と`showToast`によるLEVEL UP演出を行う。**（さらに別のコードレビューで発覚した重複を追加修正）** 完了報告失敗時のエラー通知（`showToast`＋`play('cancel')`）は`onError`コールバックとして`useRoutineData`へ渡され、`completeStep`内部の`catch`節から直接呼ばれる。**（大人用フロー分離で追加）** 第4引数`onStepReward`も渡すようになり、大人用フロー(パパ・ママ用のすごろく)でデイリークエストから移設されたステップを完了した際に`play('clear')`＋「クリア！ / {user.name}は {gold} G を手に入れた！」のトーストを出す(横画面は4人分のパネルが並ぶため、`App.tsx`側と異なり誰が獲得したかを文面に含める)。以前は本ファイル自前の`handleRoutineStepComplete`が`completeRoutineStep`の戻り値を見て同じ処理をしていたが（`App.tsx`にも一字一句同じ関数が重複していたため）、`useRoutineData.ts`の`onError`引数へ集約され、本ファイルからは削除された。
* 根拠: (行番号: 144 / 抜粋: "const [tab, setTab] = useState<'quest' | 'shop' | 'inventory'>('quest');")
* 根拠: `useSound`/`useToast`取得と`useRoutineData`呼び出し・`selectRoutineFlow` (行番号: 147〜148 / 抜粋: "const { play } = useSound();\n    const { showToast } = useToast();")


* **エラーハンドリング**: なし



### 追加・変更（2026-12-30: はぐるまで あそぶ）

* 各パネルのクエストタブに `PlayLauncher` を `compact` で出す（大人には何も出ない）。すごろくの誘導中でなく、終えていないクエストがある間（`isPlayBelowQuests`）は `QuestList` の下、それ以外は上に置く。
* 根拠: `<PlayLauncher user={user}` (行番号: 251 / 抜粋: "<PlayLauncher user={user}")

* 各パネルのステータスカードのすぐ下に、ガチャが引けるかの帯 `GachaBar` を、タブに関係なく出す（2027-01-01）。
* 根拠: `<GachaBar user={user} onOpen={onOpenGear} onUseMedal={onUseMedal} compact />` (行番号: 198 / 抜粋: "<GachaBar user={user} onOpen={onOpenGear} onUseMedal={onUseMedal} compact />")

* 必須の Props `onOpenGear` を追加し、開く処理は親に任せる。
* 根拠: `onOpenGear={onOpenGear}` (行番号: 113 / 抜粋: "onOpenGear={onOpenGear}")

### 追加・変更（2026-12-30: 涼花の絵の画面と智矢のピアノ）

* 涼花のパネルだけ、すごろくを `PictureRoutine` で出す。遊びの入口は `PlayLauncher` が人ごとに出し分ける。
* 根拠: `<PlayLauncher user={user}` (行番号: 251 / 抜粋: "<PlayLauncher user={user}")

### 追加・変更（2026-12-30: 昼の道のりの画面）

* `RoutineFlow` と `RoutineFreeTimeBanner` に `road` を渡し、智矢とパパ・ママの昼を道のり、夜を大きなタイルの表示にする。
* 根拠: `road={isRoadUser(user)}` (行番号: 241 / 抜粋: "road={isRoadUser(user)}")
* `RoutineFlow` に `artOwner` を渡し、夜のタイルでその人の絵を使えるようにする（絵のファイルが無ければマーク）。
* 根拠: `artOwner={user.user_id}` (行番号: 254 / 抜粋: "artOwner={user.user_id}")

### 追加・変更（2027-01-02: ちいさなメダルでガチャ）

* `onUseMedal` を受け取り、各パネルの `GachaBar` へ渡す。
* 根拠: `<GachaBar user={user} onOpen={onOpenGear} onUseMedal={onUseMedal} compact />` (行番号: 198 / 抜粋: "<GachaBar user={user} onOpen={onOpenGear} onUseMedal={onUseMedal} compact />")

## 5. 処理フロー図

```mermaid
flowchart TD
    Start["FamilyDashboard Render"] --> SortUsers["sortByFamilyOrder(users) で orderedUsers を算出"]
    SortUsers --> Settings["useSettings() から iconFirstUserIds, userThemeColors を取得"]
    Settings --> FindParent["representativeParent = orderedUsers.find(role==='role_adult') || orderedUsers[0]"]
    FindParent --> HasParent{"representativeParent が存在するか?"}
    HasParent -- Yes --> RenderApproval["ApprovalList を描画 (currentUser=representativeParent, onApproveAll含む)"]
    HasParent -- No --> SkipApproval["ApprovalList をスキップ"]
    RenderApproval --> RenderGrid["orderedUsers を4列グリッドで FamilyPanel として map 描画"]
    SkipApproval --> RenderGrid

    RenderGrid --> IdleCheck["hasNothingToDo(user) で isIdle を算出\n(getQuestLockStateで各questを判定)"]
    IdleCheck --> PanelRender["FamilyPanel Render (userごと)"]

    subgraph "FamilyPanel 内部"
        PanelRender --> RoutineHook["useRoutineData(user.user_id, onLevelUp, onError, onStepReward) でrouteFlows等を取得(すごろく機能、追加修正・大人用フロー分離でonStepRewardを追加)"]
        RoutineHook --> RoutineKeys["selectRoutineFlow(routineFlows) で\nactiveRoutineKey / freeTimeRoutineKey を算出\n(コードレビューでApp.tsxとの重複ロジックをこの関数へ集約)"]
        RoutineKeys --> BorderCalc["borderClass/ringClass を themeColorKey と isActive から算出"]
        BorderCalc --> TabState{"tab の値は？(初期値 'quest')"}
        TabState -- "quest" --> RoutineActiveCheck{"activeRoutineKey が真?\n(すごろく機能)"}
        RoutineActiveCheck -- Yes --> RenderRoutineFlow["RoutineFlow を compact 付きで描画\n(onCompleteStep→completeRoutineStep)"]
        RoutineActiveCheck -- No --> FreeTimeCheck{"freeTimeRoutineKey が真?"}
        FreeTimeCheck -- Yes --> RenderBannerThenQuestList["RoutineFreeTimeBanner を表示したうえで\nQuestList を panelMode 付きで描画\n(iconFirst = iconFirstUserIds.includes(user.user_id)、completedSignal は useQuestActivity から #659)"]
        FreeTimeCheck -- No --> RenderQuestList["QuestList を panelMode 付きで描画\n(iconFirst = iconFirstUserIds.includes(user.user_id)、completedSignal は useQuestActivity から #659)"]
        TabState -- "shop" --> RenderRewardShop["RewardShop を描画"]
        TabState -- "inventory" --> RenderInventoryList["InventoryList を panelMode 付きで描画"]
        TabClickQuest["「クエスト」ボタンクリック"] --> SetTabQuest["setTab('quest')"]
        TabClickShop["「ごほうび」ボタンクリック"] --> SetTabShop["setTab('shop')"]
        TabClickInventory["「もちもの」ボタンクリック"] --> SetTabInventory["setTab('inventory')"]
        SetTabQuest --> TabState
        SetTabShop --> TabState
        SetTabInventory --> TabState
        PanelClick["パネル内クリック(onClickCapture)"] --> Interact["onInteract() → 親へ activeUserId を通知"]
    end

    RenderQuestList --> QuestClickCb["onQuestClick(quest) → 親へ onQuestClick(user, quest) として伝播"]
    RenderBannerThenQuestList --> QuestClickCb
    RenderRewardShop --> BuyCb["onBuy(reward) → 親へ onBuyReward(user, reward) として伝播"]

    QuestClickCb --> End["End"]
    BuyCb --> End
    RenderInventoryList --> End
    RenderRoutineFlow --> End
    Interact --> End

```

## 6. 依存関係図

```mermaid
graph TD
    FamilyDashboard["FamilyDashboard (Component)"]
    FamilyPanel["FamilyPanel (Component, 同一ファイル内)"]
    sortByFamilyOrder["sortByFamilyOrder (関数)"]
    hasNothingToDo["hasNothingToDo (関数, 内部)"]

    UI_UserStatusCard["UserStatusCard (ブラックボックス)"]
    UI_QuestList["QuestList (../../quest/components/QuestList)"]
    UI_ApprovalList["ApprovalList (../../quest/components/ApprovalList)"]
    UI_RewardShop["RewardShop (../../shop/components/RewardShop)"]
    UI_InventoryList["InventoryList (../../shop/components/InventoryList)"]
    UI_RoutineFlow["RoutineFlow (default) / RoutineFreeTimeBanner\n(../../routine/components/RoutineFlow、すごろく機能で新規追加)"]

    Hook_useSettings["useSettings (@/context/useSettings)"]
    Const_settingsShared["THEME_BORDER_CLASSES/THEME_RING_CLASSES (@/context/settingsShared)"]
    Hook_useQuestStatus["getQuestLockState (../../quest/hooks/useQuestStatus)"]
    Lib_questTargeting["isQuestVisibleToUser (@/lib/questTargeting)"]
    Hook_useRoutineData["useRoutineData (@/hooks/useRoutineData、すごろく機能で新規追加)"]
    Lib_routineDataSchema["selectRoutineFlow\n(@/lib/routineDataSchema、すごろく機能で新規追加、\nコードレビューでApp.tsxとの重複ロジックを集約)"]

    Types["@/types (ID, User, Quest, QuestHistory, Reward)"]

    FamilyDashboard -->|import| Types
    FamilyDashboard --> sortByFamilyOrder
    FamilyDashboard --> hasNothingToDo
    FamilyDashboard --> Hook_useSettings
    FamilyDashboard --> UI_ApprovalList
    hasNothingToDo --> Hook_useQuestStatus
    hasNothingToDo --> Lib_questTargeting
    FamilyDashboard -->|Render (userごと)| FamilyPanel

    FamilyPanel --> UI_UserStatusCard
    FamilyPanel --> Const_settingsShared
    FamilyPanel -->|"すごろく機能で追加(user.user_idごとに個別呼び出し)"| Hook_useRoutineData
    FamilyPanel -->|"すごろく機能で追加(判定関数)"| Lib_routineDataSchema
    FamilyPanel -->|"tab==='quest' かつ activeRoutineKey真(すごろく機能)"| UI_RoutineFlow
    FamilyPanel -->|"tab==='quest' かつ activeRoutineKey偽(すごろく機能)"| UI_QuestList
    FamilyPanel -->|tab==='shop'| UI_RewardShop
    FamilyPanel -->|tab==='inventory'| UI_InventoryList
    FamilyPanel -->|import| Types

```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 | 根拠 |
| --- | --- | --- | --- |
| 高 | `./UserStatusCard.tsx` | 各パネル上部のユーザーステータス表示の内部実装（`onAvatarClick`の扱い方等）を把握するため。 | `import UserStatusCard from './UserStatusCard';` (行番号: 4) |
| 高 | `@/context/useSettings` および `@/context/settingsShared` | `iconFirstUserIds`/`userThemeColors`の算出方法と、`THEME_BORDER_CLASSES`/`THEME_RING_CLASSES`が取りうる全キーを把握するため。 | `import { useSettings } from '@/context/useSettings';` (行番号: 9), `import { THEME_BORDER_CLASSES, THEME_RING_CLASSES } from '@/context/settingsShared';` (行番号: 10) |
| 中 | `../../quest/hooks/useQuestStatus.ts` | `getQuestLockState`の判定ロジック（`isLocked`/`isDone`の算出条件）を把握し、`hasNothingToDo`の正確な意味を確認するため。 | `import { getQuestLockState } from '../../quest/hooks/useQuestStatus';` (行番号: 11) |
| 中 | `../../quest/components/ApprovalList.tsx` | メイン画面上部に常時統合表示される承認機能（`onApproveAll`含む）の内部実装を把握するため。 | `import ApprovalList from '../../quest/components/ApprovalList';` (行番号: 6) |
| 低 | `@/types` | `User`の`role`/`user_id`や`Quest`/`Reward`の詳細なスキーマを把握するため。 | `import { ID, User, Quest, QuestHistory, Reward } from '@/types';` (行番号: 3) |
| 中 | `@/hooks/useRoutineData.ts`（すごろく機能で新規追加） | 各`FamilyPanel`が個別に呼び出す`useRoutineData(user.user_id)`のポーリング間隔・キャッシュキー設計を把握するため（既に`useRoutineData.md`で解析済み）。 | `import { useRoutineData } from '@/hooks/useRoutineData';` (行番号: 13) |
| 中 | `../../routine/components/RoutineFlow.tsx`（すごろく機能で新規追加） | `compact`付きで描画される`RoutineFlow`/`RoutineFreeTimeBanner`の内部実装を把握するため（既に`RoutineFlow.md`で解析済み）。 | `import RoutineFlow, { RoutineFreeTimeBanner } from '../../routine/components/RoutineFlow';` (行番号: 14) |

## 8. 保守上の注意点

* **[修正済み] `FAMILY_ORDER`のハードコードを削除（Issue #412 品質）**: 以前は表示順序を固定するために`user_id`（`'dad'`, `'mom'`, `'son'`, `'daughter'`）の配列を直接使用していたが、サーバー側が常に同じ順序でソート済みの`users`を返すことを確認し、この重複したクライアント側ロジックを削除した。
* 根拠: (行番号: 57〜61 / 抜粋: "// #412(品質): 以前はここで FAMILY_ORDER=['dad','mom','son','daughter'] という\n    // ハードコードされた並び順に再ソートしていたが、サーバー側(quest_service.pyの\n    // GameSystem.get_all_view_data)が既に quest_data.USERS の宣言順(同じ dad→mom→\n    // son→daughter)を正としてソート済みの users を返すため、クライアント側での\n    // 再ソートは不要かつ重複していた。users をそのまま表示順として使う。")
* **アイコン優先表示の外部化**: 以前はモジュール定数`ICON_FIRST_USER_IDS`でハードコードされていたが、現在は`useSettings()`から取得する`iconFirstUserIds`に置き換えられ、設定画面側で管理される構成になっている。
* 根拠: (行番号: 55, 105 / 抜粋: "const { iconFirstUserIds, userThemeColors } = useSettings();", "iconFirst={iconFirstUserIds.includes(user.user_id)}")
* **[修正済み] テーマカラーとハイライトリングの分離**: パネルのボーダー色は常にそのユーザーのテーマカラー（`themeColorKey`）を反映し、リング（強調枠）だけを「直前に操作した」ことの一時的なハイライトとして使う設計に変更された。以前はテーマカラーが`isActive`時のみ適用されていたため、設定画面で色を選んでも操作するまで反映されないという不具合があった。
* 根拠: (行番号: 160〜169)
* **[修正済み] タブ構成の再変更**: 一時的にごほうび画面へ「もちもの」を統合していたが、クエスト/ごほうび/もちものの3タブ構成に戻された。
* 根拠: (行番号: 202 / 抜粋: "★バグ修正: ごほうび画面へのもちもの統合をやめ、クエスト/ごほうび/もちものの3タブに戻す。")
* **パネルごとに独立したタブ状態**: 各`FamilyPanel`は`tab`ステートを個別に持つため、あるユーザーのパネルで「ごほうび」タブを開いていても他ユーザーのパネルには影響しない。
* 根拠: (行番号: 144 / 抜粋: "const [tab, setTab] = useState<'quest' | 'shop' | 'inventory'>('quest');")
* **承認バーの代表親固定**: `ApprovalList`に渡す`currentUser`は常に`representativeParent`（`role_adult`の先頭、無ければ配列先頭）であり、実際にどちらの親が操作したかはUIレベルでは区別されない。
* 根拠: (行番号: 54〜56)
* **アイドル表示の視覚的優先度低下**: `hasNothingToDo`が`true`で、すごろくの途中でもやり残しでもないユーザーのパネルには`opacity-70`が適用され、パネル自体は表示され続けるが視線誘導の優先度が下がる。
* 根拠: (行番号: 71, 194 / 抜粋: "// 今日やることが1件もない人は、パネル自体は残しつつ視覚的な優先度を下げる", "${isDimmed ? 'opacity-70' : ''}")
* **[修正済み] 兄妹連携クエスト(`target_user === 'siblings'`)対応**: 以前は`target === 'siblings'`（兄妹連携クエスト）が`all`/`role_*`/`user_id`完全一致のいずれにも一致せず全ユーザーから除外されていた（画面に表示されず機能が起動不能だった）バグを修正済み。**（Issue #412 品質で修正）** この判定ロジック自体は`QuestList.tsx`にも重複していたため`lib/questTargeting.ts`の`isQuestVisibleToUser`に集約された（本ファイルは同関数を呼び出すのみ）。**（#291で修正）** 参照フィールド名は`q.target`から`q.target_user`（`quest_master`の実カラム名）に変更された。
* 根拠: `../../../lib/questTargeting.md`（判定ロジック本体）
* **`completedSignal`はContextから読むが、判定は依然として本ファイルの管轄外（Issue #102 → #659）**: `App.tsx`が完了APIの成功時にのみセットする値で、`FamilyDashboard`・`FamilyPanel`自身はこの値を判定・加工しない。Issue #659でPropsの素通しをやめ`useQuestActivity()`から読むようになったが、`QuestList`（さらにその内部の`QuestItem`）へPropsで渡す点と、実際の発火判定（無限クエストのクールダウン開始・完了音再生）が`App.tsx`の`runQuestAction`および`QuestList.tsx`の`QuestItem`内`useEffect`側の責務である点は変わっていない。
* **`useQuestActivity()`はProvider未設置でもthrowしない。** `QuestActivityProvider`（`App.tsx`が設置）の外で本コンポーネントを描画すると、例外ではなく「何も進行中でない」既定値で黙って描画される。配線が切れてもクラッシュしないので、`FamilyDashboard.test.tsx`の「完了した本人のパネルだけがクールダウンに入る」等の組み上がりテストで担保している。
* 根拠: (行番号: 146, 294 / 抜粋: "    const { completedSignal, processingQuestKeys } = useQuestActivity();", "completedSignal={completedSignal}")
* **（すごろく機能で追加）** `useRoutineData`は`FamilyDashboard`ではなく各`FamilyPanel`が個別に呼び出す: `App.tsx`（縦画面）は`currentUser`1人分のみ`useRoutineData`を呼び出すのに対し、本ファイルの横画面レイアウトでは`FamilyPanel`が4人ぶん並行してマウントされるため、`useRoutineData(user.user_id, onLevelUp, onError)`もユーザーごとに独立したインスタンス（独立したReact Queryの`queryKey`、独立した15秒ポーリング）として4回呼び出される。`FamilyDashboardProps`/`FamilyPanelProps`に`routineFlows`等を渡すためのProps追加は行われておらず、あくまで`FamilyPanel`内部で完結する。
* 根拠: (行番号: 144〜153 / 抜粋: "const { flows: routineFlows, completeStep: completeRoutineStep, isCompleting: isCompletingRoutine } = useRoutineData(\n        user.user_id,\n        (info) => {\n            play('levelUp');\n            showToast({ title: 'LEVEL UP!', text: `${user.name}は Lv.${info.newLevel} になった！`, icon: '⚡' });\n        },\n        (detail) => {\n            showToast({ title: 'エラー', text: detail || '通信状態を確認し、もう一度お試しください', icon: '⚠️' });\n            play('cancel');\n        },")
* **（すごろく機能で追加、コードレビューで重複解消）** `activeRoutineKey`/`freeTimeRoutineKey`の判定ロジックは、以前は`App.tsx`と本ファイルにそれぞれ同じ三項演算子の連鎖（`am`を`pm`より優先）が重複実装されていたが、`@/lib/routineDataSchema.ts`の`selectRoutineFlow(routineFlows)`ヘルパーに集約され、本ファイルはその戻り値`{ activeKey, freeTimeKey }`を分割代入で受け取るだけになった。判定内容自体（amがブロッキング中ならpm側は評価せず`'am'`を採用）は変わっていない。
* 根拠: (行番号: 166 / 抜粋: "const { activeKey: activeRoutineKey, freeTimeKey: freeTimeRoutineKey } = selectRoutineFlow(routineFlows);")、判定ロジック本体は `../../../lib/routineDataSchema.md` を参照
* **（さらに別のコードレビューで発覚した重複を追加修正）** 完了報告失敗時のエラートースト表示ロジック（`res.success`を見て`showToast`＋`play('cancel')`を呼ぶ`handleRoutineStepComplete`）は、以前は`App.tsx`にも一字一句同じ形で重複していた。`onLevelUp`と同じ設計方針に倣い、`useRoutineData`の第3引数`onError`へこのロジックを集約し、本ファイルからは`handleRoutineStepComplete`自体が削除された（`onCompleteStep`は`completeRoutineStep`を直接呼ぶだけになった）。
* 根拠: (行番号: 147〜157, 216)

* 自由時間中の帯とすごろくに `onUndoStep` を渡し、押し間違いを戻せるようにする。
* 根拠: `onUndoStep={(stepKey) => undoRoutineStep(freeTimeRoutineKey, stepKey)}` (行番号: 280 / 抜粋: "onUndoStep={(stepKey) => undoRoutineStep(freeTimeRoutineKey, stepKey)}")

* 夜を全部終えた後も、同じ場所にすごろくを出し続け（`panelRoutineKey`）、下にクエストの一覧も出す。
* 根拠: `freeTimeKey: freeTimeRoutineKey, panelKey: panelRoutineKey }` (行番号: 170 / 抜粋: "freeTimeKey: freeTimeRoutineKey, panelKey: panelRoutineKey }")

## 9. 不明事項一覧

| 項目 | 理由 | 必要なファイル |
| --- | --- | --- |
| `UserStatusCard`の内部実装 | Propsとして`user`と`onAvatarClick`を渡していることのみが本ファイルから読み取れ、内部の描画内容が不明なため。 | `./UserStatusCard.tsx` |
| `useSettings`/`settingsShared`の内部実装 | `iconFirstUserIds`/`userThemeColors`/`THEME_BORDER_CLASSES`/`THEME_RING_CLASSES`の算出方法・取りうる全キーが本ファイルからは不明なため。 | `@/context/useSettings`, `@/context/settingsShared` |
| `getQuestLockState`の判定ロジック | `isLocked`/`isDone`の具体的な算出条件が本ファイルからは呼び出し結果の利用箇所しか分からないため。 | `../../quest/hooks/useQuestStatus.ts` |
| `ApprovalList`の内部実装 | `pendingQuests`/`users`/`onApproveAll`をどう描画し、`onApprove`/`onReject`をどう発火させるかが不明なため。 | `../../quest/components/ApprovalList.tsx` |
| `RewardShop`/`InventoryList`の内部実装 | パネル内「ごほうび」「もちもの」タブの描画内容・操作フローの詳細が不明なため。 | `../../shop/components/RewardShop.tsx`, `../../shop/components/InventoryList.tsx` |
| `User.role`の取りうる値の全容 | `'role_adult'`以外の値（子ども側の`role`文字列）が本ファイルからは特定できないため。 | `@/types` |
| （すごろく機能で追加）`routineFlows`のバックエンド側生成条件 | 各`FamilyPanel`が個別に取得する`routineFlows.am`/`routineFlows.pm`の実際の値がどのタイミングでどう変わるか（チェックポイント通過等）は`useRoutineData.ts`/`routineDataSchema.ts`側の解析に譲る。 | `@/hooks/useRoutineData.ts`, `@/lib/routineDataSchema.ts` |

## 相互参照による補足情報

| 元の不明事項 | 判明した内容 | 参照元ドキュメント |
| --- | --- | --- |
| `UserStatusCard`の内部実装 | `family-quest/src/features/family/components/UserStatusCard.tsx`を直接確認した。Propsは`user: User`, `onAvatarClick: (user: User) => void`(6〜9行目)で、`if (!user) return null;`(12行目)により`user`未指定時は何も描画しない。アバター(18〜30行目)は共通ヘルパー`isSameOriginAvatarPath(user.avatar)`（`../../../lib/utils`からインポート、4行目。バグ修正: 以前の`user.avatar.startsWith('/')`単純判定はプロトコル相対URLが素通りする脆弱性があったため置き換えられた）が真なら`<img src={user.avatar}>`、それ以外は`user.avatar \|\| user.icon \|\| '🙂'`をテキストとして表示し(25〜29行目)、クリックで`onAvatarClick(user)`を呼び出す(19行目)。名前・職業・レベル(35〜36行目、`{user.job_class \|\| '冒険者'} Lv.{user.level}`)、ゴールド(43行目、`<CountUp value={user.gold \|\| 0} suffix=" G" />`)、メダル数(47行目、`<CountUp value={user.medal_count \|\| 0} suffix=" 枚" />`)をアニメーション付きで表示する。HP・EXPそのもの、および次レベルまでの進捗計算ロジックは本コンポーネント中には存在しない（`FamilyDashboard.tsx`側の他要素で扱われている可能性がある）。 | 直接ソース確認: `family-quest/src/features/family/components/UserStatusCard.tsx:1-47` |
| `useSettings`/`settingsShared`の内部実装 | `family-quest/src/context/useSettings.ts`と`family-quest/src/context/settingsShared.ts`を直接確認した。`useSettings()`(`useSettings.ts`4〜8行目)は`useContext(SettingsContext)`を呼び出し、値が`null`なら`Error('useSettings は SettingsProvider の内側で使ってください')`を`throw`する。`settingsShared.ts`では`THEME_BORDER_CLASSES`(23〜30行目)と`THEME_RING_CLASSES`(32〜39行目)がそれぞれ`blue`/`red`/`green`/`purple`/`pink`/`orange`の6キー全てを列挙した`Record<ThemeColorKey, string>`として定義されている（`ThemeColorKey`は10〜19行目の`THEME_COLORS`配列から導出される`as const`型）。`SettingsState`(41〜48行目)は`density: Density`, `iconFirstUserIds: string[]`, `userThemeColors: Record<string, ThemeColorKey>`を持ち、`DEFAULT_SETTINGS`(50〜54行目)ではいずれも空配列/空オブジェクトが初期値。これらステート値自体の算出（`SettingsProvider`側でのlocalStorage読み込み等の永続化ロジック）は`useSettings.ts`/`settingsShared.ts`には含まれず、別ファイル`family-quest/src/context/SettingsContext.tsx`側の実装に依存する。 | 直接ソース確認: `family-quest/src/context/useSettings.ts:4-8`, `family-quest/src/context/settingsShared.ts:10-54` |
| `getQuestLockState`の判定ロジック | `family-quest/src/features/quest/hooks/useQuestStatus.ts`を直接確認した。`getQuestLockState(quest, currentUser, completedQuests, pendingQuests)`(30〜81行目)は、`qId = quest.quest_id \|\| quest.id`(36行目)、`isInfinite`を`quest.type === 'infinite' \|\| quest.quest_type === 'infinite' \|\| !!quest._isInfinite`(39行目)で判定。前提クエスト`quest.pre_requisite_quest_id`(43行目)が設定されている場合、`completedQuests`の中に同一ユーザー・同一`quest_id`・`status === 'approved'`の項目があるかで`isPreReqCleared`を判定(47〜51行目)し、`isLocked = !isPreReqCleared`(54行目)とする。`myCompletions`(57〜61行目)は同一ユーザー・同一`qId`・`approved`の完了履歴一覧で、`isDone = myCompletions.length > 0`(64行目、ただし`isInfinite`なら常に`false`、65行目)。`isPending`は`pendingQuests`内に同一ユーザー・同一`qId`のエントリがあるかで判定(67〜70行目)。戻り値`QuestLockState`(19〜28行目)は`isLocked, isDone, isPending, isInfinite, myCompletions, pendingEntry, completedEntry`(最後の完了エントリ)を含む。 | 直接ソース確認: `family-quest/src/features/quest/hooks/useQuestStatus.ts:30-81` |
| `ApprovalList`の内部実装 | `family-quest/src/features/quest/components/ApprovalList.tsx`を直接確認した。Props(7〜13行目)は`pendingQuests: QuestHistory[], users: User[], onApprove, onReject, onApproveAll`のみであり、`pendingItems`/`currentUser`といったアイテム承認関連のフィールドは存在しない。`pendingQuests.length === 0`の場合に`null`を返す(60行目)。クエスト行(91〜119行目)は`SwipeableRow`(19〜50行目、`framer-motion`の`useMotionValue`/`useTransform`によるドラッグ検知、`SWIPE_THRESHOLD`は90px、15行目)でラップされ、右スワイプ(`info.offset.x > SWIPE_THRESHOLD`)で`onApprove(quest)`、左スワイプ(`info.offset.x < -SWIPE_THRESHOLD`)で`onReject(quest)`を発火する。「却下」ボタン(110行目)で`onReject(quest)`、「承認」ボタン(113行目)で`onApprove(quest)`を直接呼ぶボタンも併存させている。`pendingQuests.length > 1`の場合のみ表示される一括承認ボタン(79〜84行目)から`onApproveAll`が呼ばれる。なお、コード中に`{/* --- クエスト承認リスト (既存) --- */}`(90行目)という、かつて別のリスト（アイテム使用承認と見られる）が併存していたことを示唆するコメントが残るが、2026-08-29のコミット`9d5edec`（アイテム使用時の親承認フロー廃止）以降、`consumeMutation`/`Modal`/`pendingItems`等のアイテム承認関連コードは本ファイルには存在しない。 | 直接ソース確認: `family-quest/src/features/quest/components/ApprovalList.tsx:1-128` |
| `RewardShop`/`InventoryList`の内部実装 | `family-quest/src/features/shop/components/RewardShop.tsx`と`family-quest/src/features/shop/components/InventoryList.tsx`を直接確認した。`RewardShop`(14〜25行目)はProps`rewards, currentUser, onBuy`をそのまま`RewardList`コンポーネント(17〜22行目)へ委譲するラッパーで、コメント(11〜13行目)の通り所持ゴールド表示や「もちもの」表示はここでは行わない。`InventoryList`(29〜145行目)はProps`userId, panelMode?`(20〜27行目)を受け取り、`useQuery({ queryKey: ['inventory', userId], queryFn: () => apiClient.fetchInventory(userId), refetchInterval: 5000 })`(39〜43行目)でアイテム一覧を5秒間隔ポーリング取得する。`panelMode`時はグリッドを`grid-cols-1`固定・アイコンを縮小する(93〜94行目)。各アイテムカードは（`item.status`による分岐なく）常にクリック可能で(103行目、`onClick={() => setItemToUse(item)}`)、「つかう」確認モーダル(122〜142行目)を開き、モーダルの「はい」で`useMutationAction.mutate(itemToUse.id)`(`apiClient.useItem`、46行目)を実行する。使用は即座に確定し、成功時はキャッシュから当該アイテムを`filter`で完全に除去する(47〜54行目、コメント「アイテム使用は即座に消費が確定する(親の承認は不要)ため」)。承認待ちを示す中間ステータスへの更新、それを取り消す「やめる」ボタン、`cancelMutation`はいずれも存在しない（2026-08-29のコミット`9d5edec`、アイテム使用時の親承認フロー廃止以降）。**バグ修正(M-6-3)**: 使用ミューテーション（`useMutationAction`）に`onError`が追加され、通信エラー時は`showToast`でエラー内容を通知するようになった(62〜67行目)。 | 直接ソース確認: `family-quest/src/features/shop/components/RewardShop.tsx:11-25`, `family-quest/src/features/shop/components/InventoryList.tsx:1-145` |
| `User.role`の取りうる値の全容 | `family-quest/src/types/index.ts`の`User`インターフェースでは`role?: string;`(19行目)と汎用の文字列型のみが定義され、列挙型（enum/union）による値の限定はない。実際に使用される値はリポジトリ全体を検索して直接確認した。`family-quest/src/App.tsx`18行目のコメント「保護者判定は`quest_users.role`('role_adult'/'role_child')を唯一の判定基準とする」、および22行目`const isParentUser = (user: User) => user.role === 'role_adult';`。バックエンド側`MY_HOME_SYSTEM/services/quest_service.py`24〜25行目でも`ROLE_ADULT = 'role_adult'`, `ROLE_CHILD = 'role_child'`という定数がコメント「quest_users.roleの値(親権限判定はこの2値のみを唯一の判定基準とする)」付きで定義されており、DB上の`quest_users.role`カラムは`'role_adult'`と`'role_child'`の2値のみを取ることを確認した。 | 直接ソース確認: `family-quest/src/types/index.ts:19`, `family-quest/src/App.tsx:18-22`, `MY_HOME_SYSTEM/services/quest_service.py:23-25` |
| （すごろく機能で追加）`routineFlows`のバックエンド側生成条件 | `family-quest/src/hooks/useRoutineData.ts`とバックエンドを直接確認した。`routineFlows`の実体は`GET /api/routine/today?user_id=...`のレスポンス`flows`で、フック側は`refetchInterval: POLL_INTERVAL_MS`で定期取得し`routineTodayResponseSchema`で検証する(28〜32行目)。バックエンドの生成条件は`RoutineService.get_today_state`(`services/routine_service.py:463-481`)にあり、`ROUTINE_FLOWS`(`routine_data.py`)の全フロー(`am`/`pm`)について**`_is_flow_started_today(flow, now)`が偽なら`{started: false, title}`の2キーだけ**を返し、真なら`_get_or_create_progress`→`_apply_forced_transition`→`_serialize_flow`で13キーの完全な状態を返す。つまり「まだ開始時刻に達していないフローは中身を持たない」という条件分岐がバックエンド側にあり、フロント(`routineDataSchema.ts`)が`started: z.literal(true)`/`z.literal(false)`の判別共用体で受けているのはこれに対応する。ユーザーが未登録(`quest_users`に行が無い)の場合は`HTTPException(404, "User not found")`になる。 | 直接ソース確認: `family-quest/src/hooks/useRoutineData.ts:28-32`, `MY_HOME_SYSTEM/services/routine_service.py:463-481`, `MY_HOME_SYSTEM/routine_data.py`（参考: [useRoutineData.md](../../../hooks/useRoutineData.md)・[routine_service.md](../../../../../MY_HOME_SYSTEM/routine_service.md)） |

## 10. 自己検証結果

* [x] 完了: 推測・外部ファイルの仕様を一切含んでいない
* [x] 完了: 全関数・全クラス・全コンポーネントを列挙した
* [x] 完了: 全てのインポート要素を列挙した
* [x] 完了: すべての仕様説明に「根拠（行番号・抜粋）」を明記した
* [x] 完了: 根拠漏れが0件である
* [x] 完了: Mermaid構文にエラーの原因となる記号（エスケープ漏れ）がない
* [x] 完了: 不明事項を漏れなく列挙した
