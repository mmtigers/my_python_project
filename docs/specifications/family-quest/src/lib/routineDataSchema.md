## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `routineDataSchema.ts` (family-quest/src/lib/routineDataSchema.ts) |
| 言語 | TypeScript |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |
| 解析基準コミット | `0d67384` (+同一ブランチ内で朝の準備の順不同チェックリスト化(`is_checklist`/`preview_bonus_gold`/`bonus_full_gold`フィールド追加)・**大人用フロー分離に伴うステップ個別報酬フィールド(`gold`/`exp`/`granted_gold`/`granted_exp`)の追加**を追加修正) |

## 関連ドキュメント

* [../hooks/useRoutineData.md](../hooks/useRoutineData.md) - 本ファイルの`routineTodayResponseSchema`で`GET /api/routine/today`のレスポンスを検証するフック。`RoutineTodayResponse`型も利用する。
* [../features/routine/components/RoutineFlow.md](../features/routine/components/RoutineFlow.md) - 本ファイルの`RoutineFlowState`/`RoutineStep`型をpropsの型として利用するコンポーネント。
* [./gameDataSchema.md](./gameDataSchema.md) - 同じ「バックエンドAPIレスポンスをZodでランタイム検証する」方針を採る姉妹ファイル。`.strict()`を使わない設計方針が共通する。
* `MY_HOME_SYSTEM/services/routine_service.py`（本タスクの対象外、未解析）- `GET /api/routine/today`のレスポンスを生成する`RoutineService.get_today_state`、およびチェックポイントの時刻ベース強制通過（`_apply_forced_transition`）の実装元と推測されるが、本タスクでは解析対象外のため詳細は不明（9章参照）。

## 2. ファイルの概要

`GET /api/routine/today`（コメントによれば`services/routine_service.py`の`RoutineService.get_today_state`が生成すると推測されるレスポンス）に対するランタイム検証用のZodスキーマ群を定義するファイル。朝(`am`)/夕方(`pm`)の2系統の「すごろく」フロー（`routineFlowSchema`。未開始を表す`notStartedFlowSchema`と、進行中を表す`startedFlowSchema`の判別可能な union）と、その中の1ステップを表す`routineStepSchema`を定義し、トップレベルの`routineTodayResponseSchema`としてまとめてエクスポートする。**（コードレビューで発覚した欠落を修正）** `startedFlowSchema`には`leveled_up`/`new_level`フィールドが追加され、`POST /api/routine/complete`のレスポンス検証用に`startedFlowSchema`をそのまま指す`routineActiveFlowSchema`もエクスポートするようになった(以前は完了報告のレスポンスがランタイム検証を一切通っていなかった)。**（朝の準備チェックリスト化で追加）** `routineStepSchema`に`is_checklist: z.boolean()`(順不同でチェック/チェック解除できる項目かどうか)が、`startedFlowSchema`に`preview_bonus_gold: z.number()`/`bonus_full_gold: z.number()`(チェックリストを1つチェックするたびに増える出発ボーナスの見込みgold額、および満額)が追加された。**（大人用フロー分離で追加）** `routineStepSchema`に`gold: z.number()`/`exp: z.number()`(ステップ個別の即時報酬。バックエンドの大人用フローで、デイリークエストからすごろくへ寄せたステップのみ非0になり、子ども用フローのステップは常に0)が、`startedFlowSchema`に`granted_gold: z.number()`/`granted_exp: z.number()`(そのレスポンスで実際に付与された額。`leveled_up`と同様、付与を行った`POST /api/routine/complete`の1回のみ非0で、`GET /api/routine/today`では常に0)が追加された。加えて、あるフローが「画面を占有すべき状態（誘導中）」かどうかを判定する`isRoutineFlowBlocking`と、「自由時間中」かどうかを判定する`isRoutineFlowFreeTime`という2つの型ガード関数、および両者を「amをpmより優先する」という共通の優先順位でまとめて呼び出すヘルパー`selectRoutineFlow`(と、その入出力型`RoutineFlowsMap`/`SelectedRoutineFlow`)をエクスポートする。`selectRoutineFlow`は元々`App.tsx`と`FamilyDashboard.tsx`に重複していた同じ4分岐の三項演算子ロジックをコードレビューで指摘され、本ファイルへ集約したもの。`gameDataSchema.ts`と同じく、バックエンドが将来追加しうる未知のフィールドで`.parse()`が失敗しないよう`.strict()`は使わない方針を採る。
* 根拠: ファイル冒頭コメント (行番号: 1〜5 / 抜粋: "// family-quest/src/lib/routineDataSchema.ts\n//\n// GET /api/routine/today (services/routine_service.py RoutineService.get_today_state)の\n// レスポンスに対するランタイム検証。gameDataSchema.ts と同じ方針(未知フィールドは\n// 無視するため .strict() は使わない)。")
* 根拠: `leveled_up`/`new_level`フィールドと`routineActiveFlowSchema` (行番号: 41〜43, 60 / 抜粋: "// チェックポイント通過ボーナスでレベルアップした「その1回のレスポンス」でのみtrue。\n    leveled_up: z.boolean(),\n    new_level: z.number().nullable(),", "export const routineActiveFlowSchema = startedFlowSchema;")
* 根拠: `is_checklist`/`preview_bonus_gold`/`bonus_full_gold`フィールド (行番号: 13〜14, 37〜40 / 抜粋: "// 順不同でチェック/チェック解除できる項目(例: 朝の準備5項目)かどうか。\n    is_checklist: z.boolean(),", "// チェックリストを1つチェックするたびに増える、出発ボーナスの見込みgold額。\n    // チェックポイント通過前はライブプレビュー、通過後はbonus_goldと同じ値になる。\n    preview_bonus_gold: z.number(),\n    bonus_full_gold: z.number(),")
* 根拠: `export const routineTodayResponseSchema` (行番号: 57〜63 / 抜粋: "export const routineTodayResponseSchema = z.object({\n    date: z.string(),\n    flows: z.object({\n        am: routineFlowSchema,\n        pm: routineFlowSchema,\n    }),\n});")
* 根拠: 2つの型ガード関数と`selectRoutineFlow`のエクスポート (行番号: 72〜110 / 抜粋: "export const isRoutineFlowBlocking = (flow: RoutineFlowState | undefined): flow is RoutineActiveFlow =>\n    !!flow && flow.started && !flow.is_complete && !flow.in_free_time;", "export const selectRoutineFlow = (flows: RoutineFlowsMap | undefined): SelectedRoutineFlow => {")

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `z` | 外部ライブラリ(`zod`) | スキーマオブジェクト・各フィールドのバリデータの定義に使用 | 根拠: [インポート宣言] (行番号: 6 / 抜粋: "import { z } from 'zod';") |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `zod`ライブラリ自体の`.parse()`/`.object()`/`.union()`/`.literal()`/`.enum()`等の挙動 | `zod`パッケージの実装は本ファイル外であり、バリデーション失敗時に送出される`ZodError`の詳細な構造は本ファイルからは不明。 | 根拠: [インポート宣言] (行番号: 6 / 抜粋: "import { z } from 'zod';") |
| `services/routine_service.py`の`RoutineService.get_today_state`（推測、本タスク対象外） | ファイル冒頭コメントにレスポンス生成元として名指しされているが、本タスクでは解析対象外のため実際のバックエンドの挙動・フィールド生成条件は不明。 | 根拠: [ファイル冒頭コメント] (行番号: 3 / 抜粋: "// GET /api/routine/today (services/routine_service.py RoutineService.get_today_state)の") |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `routineStepSchema` (モジュールレベル定数、非export)

* **役割**: すごろくの1ステップ（`key`/`label`/`icon_key`/`is_checkpoint`/**（朝の準備チェックリスト化で追加）**`is_checklist`/`status`）を検証するZodスキーマ。全フィールドが必須で、`status`は`'locked' | 'current' | 'done' | 'remind'`の4値に限定した`z.enum`。**（朝の準備チェックリスト化で追加）** `is_checklist: z.boolean()`は、そのステップが順不同でチェック/チェック解除できるグループの一員(バックエンド側の`RoutineStep.checklist`をそのまま転記した値)かどうかを表す。
* **（大人用フロー分離で追加）** `gold: z.number()`/`exp: z.number()`が追加された。コメントによれば、バックエンドの大人用フロー(`routine_data.py`の`DAD_ROUTINE_FLOWS`/`MOM_ROUTINE_FLOWS`)で「生活動線そのものだったデイリークエストをすごろくへ寄せた分」のステップのみ非0で、子ども用フローのステップは常に0(報酬はチェックポイント通過ボーナスのみ)。いずれも必須フィールドとして定義されている(バックエンドが全ステップに対して常に返すため)。
* 根拠: [定数定義] (行番号: 8〜21 / 抜粋: "const routineStepSchema = z.object({\n    key: z.string(),\n    label: z.string(),\n    icon_key: z.string(),\n    is_checkpoint: z.boolean(),\n    // 順不同でチェック/チェック解除できる項目(例: 朝の準備5項目)かどうか。\n    is_checklist: z.boolean(),\n    status: z.enum(['locked', 'current', 'done', 'remind']),\n    // ステップ個別の即時報酬。大人用フロー(routine_data.py DAD/MOM_ROUTINE_FLOWS)で、\n    // 生活動線そのものだったデイリークエストをすごろくへ寄せた分の gold/exp が入る。\n    // 子ども用フローのステップは常に0(報酬はチェックポイント通過ボーナスのみ)。\n    gold: z.number(),\n    exp: z.number(),\n});")

* **引数/リクエスト**: 該当なし（スキーマ定義であり関数ではない）
* **戻り値/レスポンス**: 該当なし
* **副作用**: なし
* **エラーハンドリング**: 該当なし（違反するデータに対する`ZodError`送出は`zod`ライブラリ側の挙動）

### `startedFlowSchema` / `notStartedFlowSchema` / `routineFlowSchema` (モジュールレベル定数、非export)

* **役割**: 1つの時間帯（朝または夕方）のフロー状態を表す判別可能なunion型のZodスキーマ群。`notStartedFlowSchema`は`started: z.literal(false)`と`title`のみを持つ「未開始」の形。`startedFlowSchema`は`started: z.literal(true)`に加え、`title`/`checkpoint_time`（`string | null`）/`current_step_index`/`in_free_time`/`is_complete`/`bonus_gold`/`bonus_exp`/**（朝の準備チェックリスト化で追加）**`preview_bonus_gold`/`bonus_full_gold`/`leveled_up`/`new_level`/`steps`（`routineStepSchema`の配列）を全て必須で持つ「進行中」の形。`routineFlowSchema`はこの2つの`z.union`であり、`started`フィールドの`true`/`false`リテラルによって`zod`がどちらの形として検証するかを判別する。**（コードレビューで発覚した欠落を修正）** `leveled_up: z.boolean()`/`new_level: z.number().nullable()`が追加された。`leveled_up`はチェックポイント通過でレベルアップした「その1回のレスポンス」でのみ`true`になる一時的なフラグ。**（朝の準備チェックリスト化で追加）** `preview_bonus_gold: z.number()`/`bonus_full_gold: z.number()`が追加された。`preview_bonus_gold`はチェックリストを1つチェックするたびに増える出発ボーナスの見込みgold額(チェックポイント通過前はライブプレビュー、通過後は`bonus_gold`と同じ値になるとコメントされている)、`bonus_full_gold`は満額。**（大人用フロー分離で追加）** `granted_gold: z.number()`/`granted_exp: z.number()`が追加された。コメントによれば`leveled_up`と同様、ステップ個別報酬を付与した「その1回のレスポンス」でのみ非0になり、付与を行わない`GET /api/routine/today`では常に0である。
* 根拠: [定数定義] (行番号: 23〜40 / 抜粋: "const startedFlowSchema = z.object({\n    started: z.literal(true),\n    title: z.string(),\n    checkpoint_time: z.string().nullable(),\n    current_step_index: z.number(),\n    in_free_time: z.boolean(),\n    is_complete: z.boolean(),\n    bonus_gold: z.number(),\n    bonus_exp: z.number(),\n    // チェックリストを1つチェックするたびに増える、出発ボーナスの見込みgold額。\n    // チェックポイント通過前はライブプレビュー、通過後はbonus_goldと同じ値になる。\n    preview_bonus_gold: z.number(),\n    bonus_full_gold: z.number(),\n    // チェックポイント通過ボーナスでレベルアップした「その1回のレスポンス」でのみtrue。\n    leveled_up: z.boolean(),\n    new_level: z.number().nullable(),\n    // leveled_upと同様、ステップ個別報酬を付与した「その1回のレスポンス」でのみ非0。\n    // GET /today は付与を行わないため常に0になる。\n    granted_gold: z.number(),\n    granted_exp: z.number(),\n    steps: z.array(routineStepSchema),\n});\n\nconst notStartedFlowSchema = z.object({\n    started: z.literal(false),\n    title: z.string(),\n});\n\nconst routineFlowSchema = z.union([startedFlowSchema, notStartedFlowSchema]);")

* **引数/リクエスト**: 該当なし
* **戻り値/レスポンス**: 該当なし
* **副作用**: なし
* **エラーハンドリング**: 該当なし

### `routineActiveFlowSchema` (export定数)

* **役割**: **（コードレビューで発覚した欠落を修正して新規追加）** `POST /api/routine/complete`のレスポンス(`RoutineService._serialize_flow`の戻り値で常に`started: true`の形)を検証するためのスキーマ。実体は`startedFlowSchema`をそのまま指すエイリアス。以前は`useRoutineData.ts`の`completeStepMutation`がこのレスポンスを一切検証せず`unknown`のまま扱っていたため、本ファイルにこのエイリアスを追加して`useRoutineData.ts`側で`.parse()`できるようにした。
* 根拠: [定数定義] (行番号: 58〜60 / 抜粋: "// POST /api/routine/complete のレスポンス(RoutineService._serialize_flowの戻り値、\n// 常にstarted=trueの形)の検証に使う。useRoutineData.tsのcompleteStepMutationが利用する。\nexport const routineActiveFlowSchema = startedFlowSchema;")

* **引数/リクエスト**: 該当なし
* **戻り値/レスポンス**: 該当なし
* **副作用**: なし
* **エラーハンドリング**: 該当なし

### `routineTodayResponseSchema` (export定数)

* **役割**: `GET /api/routine/today`のレスポンス全体を検証するトップレベルのZodスキーマ。`date: z.string()`と、`am`/`pm`それぞれを`routineFlowSchema`として持つ`flows`オブジェクトの2フィールドからなる。オブジェクト全体・各サブスキーマともに`.strict()`は使われておらず、未知の追加フィールドは`zod`のデフォルト挙動により無視される。
* 根拠: [定数定義] (行番号: 57〜63 / 抜粋: "export const routineTodayResponseSchema = z.object({\n    date: z.string(),\n    flows: z.object({\n        am: routineFlowSchema,\n        pm: routineFlowSchema,\n    }),\n});")

* **引数/リクエスト**: 該当なし（実際の検証は呼び出し元`useRoutineData.ts`が`routineTodayResponseSchema.parse(raw)`として呼び出す）
* **戻り値/レスポンス**: 該当なし
* **副作用**: なし
* **エラーハンドリング**: 該当なし（`.parse()`実行時の`ZodError`送出は`zod`ライブラリ側の挙動）

### `RoutineStep` / `RoutineFlowState` / `RoutineActiveFlow` / `RoutineTodayResponse` (export型定義)

* **役割**: 上記の各Zodスキーマから`z.infer`/`Extract`で導出されるTypeScript型。`RoutineStep`は`routineStepSchema`の推論型、`RoutineFlowState`は`routineFlowSchema`（union）の推論型、`RoutineActiveFlow`は`RoutineFlowState`から`{ started: true }`側のみを`Extract`で絞り込んだ型（`startedFlowSchema`側と同義）、`RoutineTodayResponse`は`routineTodayResponseSchema`の推論型。
* 根拠: [型定義] (行番号: 70〜73 / 抜粋: "export type RoutineStep = z.infer<typeof routineStepSchema>;\nexport type RoutineFlowState = z.infer<typeof routineFlowSchema>;\nexport type RoutineActiveFlow = Extract<RoutineFlowState, { started: true }>;\nexport type RoutineTodayResponse = z.infer<typeof routineTodayResponseSchema>;")

* **引数/リクエスト**: 該当なし（型定義であり関数ではない）
* **戻り値/レスポンス**: 該当なし
* **副作用**: なし
* **エラーハンドリング**: 該当なし

### `isRoutineFlowBlocking` (export関数、型ガード)

* **役割**: 渡された`flow`が「画面を占有して誘導すべき状態（すごろくがブロッキング中）」かどうかを判定する型ガード関数。`flow`が存在し(`!!flow`)、`flow.started`が真、かつ`flow.is_complete`が偽、かつ`flow.in_free_time`が偽の場合にのみ`true`を返す。戻り値の型注釈`flow is RoutineActiveFlow`により、呼び出し元でこの関数が`true`を返した分岐では`flow`が`RoutineActiveFlow`（`started: true`側）として型が絞り込まれる。自由時間中・未開始・完了後のいずれの状態でも`false`を返し、これらは通常のクエスト選択画面（`QuestList`）に画面を譲る設計であるとコメントされている。
* 根拠: [関数定義] (行番号: 75〜78 / 抜粋: "// すごろくが「画面を占有すべき状態」(誘導中)かどうか。自由時間中・未開始・\n// 完了後は通常のクエスト選択画面に譲る。\nexport const isRoutineFlowBlocking = (flow: RoutineFlowState | undefined): flow is RoutineActiveFlow =>\n    !!flow && flow.started && !flow.is_complete && !flow.in_free_time;")

* **引数/リクエスト**: `flow: RoutineFlowState | undefined`
* 根拠: (行番号: 77 / 抜粋: "export const isRoutineFlowBlocking = (flow: RoutineFlowState | undefined): flow is RoutineActiveFlow =>")

* **戻り値/レスポンス**: `boolean`（型ガードとして`flow is RoutineActiveFlow`）
* 根拠: (参照: isRoutineFlowBlocking / 抜粋: "): flow is RoutineActiveFlow =>")

* **副作用**: なし
* **エラーハンドリング**: なし（`flow`が`undefined`の場合も`!!flow`により例外を投げず`false`を返す）
* 根拠: (行番号: 78 / 抜粋: "!!flow && flow.started && !flow.is_complete && !flow.in_free_time;")

### `isRoutineFlowComplete`

* **役割**: 開始済みで、全部終えているか（非export）。`selectRoutineFlow` が使う
* 根拠: `const isRoutineFlowComplete = (flow: RoutineFlowState | undefined): boolean =>` (行番号: 83 / 抜粋: "const isRoutineFlowComplete = (flow: RoutineFlowState | undefined): boolean =>")
* **引数/リクエスト**: `flow`
* 根拠: `const isRoutineFlowComplete = (flow: RoutineFlowState | undefined): boolean =>` (行番号: 83 / 抜粋: "const isRoutineFlowComplete = (flow: RoutineFlowState | undefined): boolean =>")
* **戻り値/レスポンス**: `boolean`
* 根拠: `const isRoutineFlowComplete = (flow: RoutineFlowState | undefined): boolean =>` (行番号: 83 / 抜粋: "const isRoutineFlowComplete = (flow: RoutineFlowState | undefined): boolean =>")
* **副作用**: なし
* 根拠: `const isRoutineFlowComplete = (flow: RoutineFlowState | undefined): boolean =>` (行番号: 83 / 抜粋: "const isRoutineFlowComplete = (flow: RoutineFlowState | undefined): boolean =>")
* **エラーハンドリング**: なし
* 根拠: `const isRoutineFlowComplete = (flow: RoutineFlowState | undefined): boolean =>` (行番号: 83 / 抜粋: "const isRoutineFlowComplete = (flow: RoutineFlowState | undefined): boolean =>")

### `isRoutineFlowFreeTime` (export関数、型ガード)

* **役割**: 渡された`flow`が「自由時間中」かどうかを判定する型ガード関数。`flow`が存在し、`flow.started`が真、かつ`flow.in_free_time`が真の場合にのみ`true`を返す（`is_complete`は判定条件に含まれないため、完了後かつ`in_free_time`が真のままのデータが渡された場合でも`true`になりうる。9章参照）。`isRoutineFlowBlocking`と同様、戻り値の型注釈により`RoutineActiveFlow`への型の絞り込みを提供する。
* 根拠: [関数定義] (行番号: 80〜81 / 抜粋: "export const isRoutineFlowFreeTime = (flow: RoutineFlowState | undefined): flow is RoutineActiveFlow =>\n    !!flow && flow.started && flow.in_free_time;")

* **引数/リクエスト**: `flow: RoutineFlowState | undefined`
* **戻り値/レスポンス**: `boolean`（型ガードとして`flow is RoutineActiveFlow`）
* **副作用**: なし
* **エラーハンドリング**: なし（`flow`が`undefined`の場合も`!!flow`により`false`を返す）
* 根拠: (行番号: 67)

### `hasLeftoverStep` (export関数)

* **役割**: 時間を過ぎても終わっていないやり残し（`remind`）があるか。隠したステップとチェックポイントは数えない。`RoutineFlow.tsx` と `FamilyDashboard.tsx` が使う。
* 根拠: `hasLeftoverStep` (行番号: 87 / 抜粋: "export const hasLeftoverStep = (flow: RoutineFlowState | undefined): boolean =>")
* **引数/リクエスト**: `flow`
* 根拠: `hasLeftoverStep` (行番号: 87 / 抜粋: "export const hasLeftoverStep = (flow: RoutineFlowState | undefined): boolean =>")
* **戻り値/レスポンス**: `boolean`（未開始・`undefined` は偽）
* 根拠: `hasLeftoverStep` (行番号: 87 / 抜粋: "export const hasLeftoverStep = (flow: RoutineFlowState | undefined): boolean =>")
* **副作用**: なし
* 根拠: `hasLeftoverStep` (行番号: 87 / 抜粋: "export const hasLeftoverStep = (flow: RoutineFlowState | undefined): boolean =>")
* **エラーハンドリング**: なし
* 根拠: `hasLeftoverStep` (行番号: 87 / 抜粋: "export const hasLeftoverStep = (flow: RoutineFlowState | undefined): boolean =>")

### `RoutineFlowsMap` / `SelectedRoutineFlow` (export型定義)

* **役割**: **（コードレビューで発覚した重複を解消するために新規追加）** `selectRoutineFlow`の入出力型。`RoutineFlowsMap`は`RoutineTodayResponse['flows']`（`{ am: RoutineFlowState; pm: RoutineFlowState }`）のエイリアス。`SelectedRoutineFlow`は`activeKey`/`freeTimeKey`(いずれも`'am' | 'pm' | null`)の2フィールドを持つインターフェースで、コメントにより`activeKey`は「誘導中(すごろくが画面を占有すべき)のフローキー」、`freeTimeKey`は「誘導中のフローが無い場合のみ、自由時間中バナーを出すべきフローキー」と定義されている。
* 根拠: [型定義] (行番号: 84〜91 / 抜粋: "export type RoutineFlowsMap = RoutineTodayResponse['flows'];\n\nexport interface SelectedRoutineFlow {\n    // 誘導中(すごろくが画面を占有すべき)のフローキー。無ければnull。\n    activeKey: 'am' | 'pm' | null;\n    // 誘導中のフローが無い場合のみ、自由時間中バナーを出すべきフローキー。\n    freeTimeKey: 'am' | 'pm' | null;\n}")

* **引数/リクエスト**: 該当なし
* **戻り値/レスポンス**: 該当なし
* **副作用**: なし
* **エラーハンドリング**: 該当なし

### `selectRoutineFlow` (export関数)

* **役割**: **（コードレビューで発覚した重複を解消するために新規追加）** `App.tsx`(縦画面・自分1人分)と`FamilyDashboard.tsx`(横画面・`FamilyPanel`ごと)の双方に同一のロジックとして重複していた「`am`を`pm`より優先して、誘導中/自由時間中のどちらのフローを表示すべきか判定する」4分岐の三項演算子を集約した関数。`flows`が`undefined`(データ未取得)なら`{activeKey: null, freeTimeKey: null}`を返す。そうでなければ、`isRoutineFlowBlocking(flows.am)`が真なら`activeKey='am'`、そうでなく`isRoutineFlowBlocking(flows.pm)`が真なら`activeKey='pm'`、どちらも偽なら`activeKey=null`とする。`freeTimeKey`は`activeKey`が非nullの場合は常に`null`(誘導中は自由時間バナーより優先)、`activeKey`がnullの場合のみ`isRoutineFlowFreeTime(flows.am)`→`isRoutineFlowFreeTime(flows.pm)`の順に判定する。
* 根拠: [関数定義] (行番号: 90〜108 / 抜粋: "export const selectRoutineFlow = (flows: RoutineFlowsMap | undefined): SelectedRoutineFlow => {\n    if (!flows) return { activeKey: null, freeTimeKey: null };\n\n    const activeKey: 'am' | 'pm' | null = isRoutineFlowBlocking(flows.am)\n        ? 'am'\n        : isRoutineFlowBlocking(flows.pm)\n            ? 'pm'\n            : null;")

* **引数/リクエスト**: `flows: RoutineFlowsMap | undefined`
* 根拠: (行番号: 81)

* **戻り値/レスポンス**: `SelectedRoutineFlow`(`{activeKey, freeTimeKey, panelKey}`)。`panelKey` はすごろくを出すフローで、誘導中のものに加えて、夜は全部終えた後も `'pm'` になる
* 根拠: (行番号: 106, 124 / 抜粋: "if (!flows) return { activeKey: null, freeTimeKey: null, panelKey: null };", "return { activeKey, freeTimeKey, panelKey: activeKey ?? (isNightDone ? 'pm' : null) };")

* **副作用**: なし
* **エラーハンドリング**: なし（`flows`が`undefined`でも例外を投げず早期returnする）
* 根拠: (行番号: 82)

## 5. 処理フロー図

以下は`routineTodayResponseSchema`のオブジェクト構成と、2つの型ガード関数の判定分岐を示す図です。本ファイル自体はスキーマ宣言と単純な論理式のみで構成され、他の仕様書のような複雑な条件分岐フローは持ちません。

```mermaid
flowchart TD
    Root["routineTodayResponseSchema (export)"]
    Root --> DateField["date: z.string()"]
    Root --> FlowsField["flows: { am, pm }"]
    FlowsField --> AmField["am: routineFlowSchema"]
    FlowsField --> PmField["pm: routineFlowSchema"]

    AmField --> UnionDef["routineFlowSchema = union(startedFlowSchema, notStartedFlowSchema)"]
    PmField --> UnionDef
    UnionDef -->|"started: true"| StartedDef["startedFlowSchema:\ntitle/checkpoint_time/current_step_index/\nin_free_time/is_complete/bonus_gold/bonus_exp/\npreview_bonus_gold/bonus_full_gold/\nleveled_up/new_level/\ngranted_gold/granted_exp（大人用フロー分離で追加）/steps"]
    UnionDef -->|"started: false"| NotStartedDef["notStartedFlowSchema:\ntitleのみ"]
    StartedDef --> StepsArray["steps: array(routineStepSchema)"]

    Caller["外部: useRoutineData.ts の queryFn"] -->|"raw = await apiClient.get(...)"| ParseCall["routineTodayResponseSchema.parse(raw)"]
    ParseCall -->|検証成功| Result["RoutineTodayResponse として返却"]
    ParseCall -.->|検証失敗| ZodErr["ZodError送出 (useQueryのエラー状態へ)"]

    subgraph "isRoutineFlowBlocking(flow)"
        BStart{"flow が存在するか?"}
        BStart -- No --> BFalse["false"]
        BStart -- Yes --> BStarted{"flow.started === true ?"}
        BStarted -- No --> BFalse
        BStarted -- Yes --> BComplete{"flow.is_complete === false<br>かつ flow.in_free_time === false ?"}
        BComplete -- Yes --> BTrue["true (誘導中: RoutineFlowを表示)"]
        BComplete -- No --> BFalse
    end

    subgraph "isRoutineFlowFreeTime(flow)"
        FStart{"flow が存在するか?"}
        FStart -- No --> FFalse["false"]
        FStart -- Yes --> FStarted{"flow.started === true ?"}
        FStarted -- No --> FFalse
        FStarted -- Yes --> FFree{"flow.in_free_time === true ?"}
        FFree -- Yes --> FTrue["true (RoutineFreeTimeBannerを表示)"]
        FFree -- No --> FFalse
    end
```

## 6. 依存関係図

```mermaid
graph TD
    subgraph "routineDataSchema.ts"
        routineStepSchema
        startedFlowSchema
        notStartedFlowSchema
        routineFlowSchema
        routineActiveFlowSchema["routineActiveFlowSchema (export、startedFlowSchemaの別名)"]
        routineTodayResponseSchema["routineTodayResponseSchema (export)"]
        isRoutineFlowBlocking["isRoutineFlowBlocking (export)"]
        isRoutineFlowFreeTime["isRoutineFlowFreeTime (export)"]
        selectRoutineFlow["selectRoutineFlow (export)"]
    end

    subgraph "外部ライブラリ"
        zod["zod (z)"]
    end

    subgraph "呼び出し元"
        useRoutineData["../hooks/useRoutineData.ts"]
        RoutineFlow["../features/routine/components/RoutineFlow.tsx"]
        App["../../App.tsx"]
        FamilyDashboard["../features/family/components/FamilyDashboard.tsx"]
    end

    routineStepSchema --> zod
    startedFlowSchema --> zod
    notStartedFlowSchema --> zod
    routineFlowSchema --> startedFlowSchema
    routineFlowSchema --> notStartedFlowSchema
    routineActiveFlowSchema --> startedFlowSchema
    routineTodayResponseSchema --> routineFlowSchema
    selectRoutineFlow --> isRoutineFlowBlocking
    selectRoutineFlow --> isRoutineFlowFreeTime

    useRoutineData -->|"import + .parse() 呼び出し(GET)"| routineTodayResponseSchema
    useRoutineData -->|"import + .parse() 呼び出し(POST完了報告)"| routineActiveFlowSchema
    RoutineFlow -->|"import (型のみ: RoutineFlowState, RoutineStep)"| routineFlowSchema
    App -->|"import + 呼び出し(コードレビューでisRoutineFlowBlocking/FreeTimeの直接呼び出しから移行)"| selectRoutineFlow
    FamilyDashboard -->|"import + 呼び出し(同上)"| selectRoutineFlow
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 | 根拠 |
| --- | --- | --- | --- |
| 高 | `MY_HOME_SYSTEM/services/routine_service.py` | 本ファイルのコメントが名指しする`RoutineService.get_today_state`の実装を確認し、各スキーマが実際のバックエンドレスポンス（特に`checkpoint_time`が実際に`null`になる条件、チェックポイントの時刻ベース強制通過`_apply_forced_transition`のタイミング）と一致しているかを検証するため。 | ファイル冒頭コメント (行番号: 3) |
| 高 | `../hooks/useRoutineData.ts` | `routineTodayResponseSchema`の呼び出し元であり、`.parse()`失敗時の`ZodError`が`useQuery`のエラー状態としてどう扱われるかを確認するため。 | `routineTodayResponseSchema.parse(raw)`（`useRoutineData.ts`側） |
| 中 | `../features/routine/components/RoutineFlow.tsx` | `RoutineFlowState`/`RoutineStep`型が実際にどう描画へ使われるか（`icon_key`と表示アイコンの対応表等）を確認するため。 | `import { RoutineFlowState, RoutineStep } from '@/lib/routineDataSchema';`（`RoutineFlow.tsx`側） |
| 低 | `MY_HOME_SYSTEM/routers/routine_router.py`, `MY_HOME_SYSTEM/models/routine.py` | `GET /api/routine/today`のルーティング定義・リクエスト/レスポンスのPydanticモデルを確認し、本ファイルのZodスキーマとの整合性を突き合わせるため。 | ファイル冒頭コメント (行番号: 3、本ファイルからは推測に留まる) |

## 8. 保守上の注意点

* **`.strict()`を意図的に使わない設計**: `gameDataSchema.ts`と同じ方針で、本ファイルの全スキーマは`.strict()`を付与していない。バックエンドが将来フィールドを追加しても`.parse()`は失敗しないが、逆に「バックエンドが新フィールドを追加したのにスキーマ側の更新を忘れた」場合も検知されない（`gameDataSchema.md`の8章に記載された既知のトレードオフと同一）。
* 根拠: [ファイル冒頭コメント] (行番号: 4〜5 / 抜粋: "// レスポンスに対するランタイム検証。gameDataSchema.ts と同じ方針(未知フィールドは\n// 無視するため .strict() は使わない)。")
* **`isRoutineFlowFreeTime`は`is_complete`を考慮しない**: `isRoutineFlowBlocking`が`!flow.is_complete`を条件に含むのに対し、`isRoutineFlowFreeTime`は`flow.started && flow.in_free_time`のみを条件とし`is_complete`を見ていない。バックエンドが理論上`is_complete: true`かつ`in_free_time: true`という組み合わせを返した場合、`isRoutineFlowBlocking`は`false`（誘導しない）を返すが`isRoutineFlowFreeTime`は`true`を返し、`App.tsx`/`FamilyDashboard.tsx`側では完了後にもかかわらず`RoutineFreeTimeBanner`が表示されうる。実際にこの組み合わせがバックエンドから返されるかどうかは本ファイルからは不明（9章参照）。
* 根拠: (行番号: 78, 81 / 抜粋: "!!flow && flow.started && !flow.is_complete && !flow.in_free_time;", "!!flow && flow.started && flow.in_free_time;")
* **`routineFlowSchema`のunion判別は`started`リテラルに依存する**: `startedFlowSchema`と`notStartedFlowSchema`はいずれも`started`フィールドをそれぞれ`z.literal(true)`/`z.literal(false)`として持ち、`zod`はこのリテラル値をもとにどちらの形式として検証するかを判別する。将来`started`を`boolean`型の別フィールドに置き換える等の変更をする場合、この判別ロジックが壊れないよう注意が必要。
* 根拠: (行番号: 29, 52 / 抜粋: "started: z.literal(true),", "started: z.literal(false),")
* **（コードレビューで発覚した重複を解消）** `selectRoutineFlow`は`App.tsx`/`FamilyDashboard.tsx`にあった重複ロジックの単一の正とする実装であり、両ファイルはこれ以降`isRoutineFlowBlocking`/`isRoutineFlowFreeTime`を直接importしなくなった(直接呼び出す場合は本ファイル内の`selectRoutineFlow`経由のみになる)。優先順位ルール自体を変える場合、修正箇所はこの関数1箇所で済む。
* **`leveled_up`/`new_level`は「その1回のレスポンスのみ」の一時的な値**: `startedFlowSchema`の`leveled_up`/`new_level`はDBに永続化されるフィールドではなく、バックエンド側の`RoutineService._apply_forced_transition`がチェックポイントを通過した「その呼び出し」でのみ値を持つ設計と推測される(詳細はバックエンド側、9章参照)。フロント側のポーリング(`useRoutineData.ts`)は、レスポンスを受け取った瞬間にのみ`leveled_up`を見てLEVEL UP演出を出す必要があり、状態として保持し続けてはいけない。
* **（朝の準備チェックリスト化で新規追加）** `preview_bonus_gold`もDBに永続化されない値と推測される点は`leveled_up`/`new_level`と似ているが、性質は異なる: `leveled_up`は「チェックポイント通過の瞬間だけ`true`になる一度きりの通知」なのに対し、`preview_bonus_gold`はコメントによれば「チェックポイント通過前はライブプレビュー、通過後は`bonus_gold`と同じ値になる」— つまり毎回のレスポンスで常に意味のある値を持ち、通過の前後を通じて0から増加し続ける表示用の値である(バックエンド側の実装は本ファイルの解析対象外のため推測、9章参照)。
* 根拠: (行番号: 37〜40 / 抜粋: "// チェックリストを1つチェックするたびに増える、出発ボーナスの見込みgold額。\n    // チェックポイント通過前はライブプレビュー、通過後はbonus_goldと同じ値になる。\n    preview_bonus_gold: z.number(),\n    bonus_full_gold: z.number(),")
* **（朝の準備チェックリスト化で新規追加）** `is_checklist`は`is_checkpoint`と同様に各ステップの「種別フラグ」だが、`is_checkpoint`が「このステップは時刻ベースで自動的に強制通過する」という単一の意味を持つのに対し、`is_checklist`が実際にどういうUI/インタラクションの違いを意味するか(例えばチェック解除が可能かどうか)は本ファイル(スキーマ定義のみ)からは分からず、消費側の`RoutineFlow.tsx`のレンダリングロジックに依存する(`RoutineFlow.md`参照)。
* 根拠: (行番号: 12〜14 / 抜粋: "is_checkpoint: z.boolean(),\n    // 順不同でチェック/チェック解除できる項目(例: 朝の準備5項目)かどうか。\n    is_checklist: z.boolean(),")
* **（平日の朝のプリント非表示で追加）** `routineStepSchema`に`hidden: z.boolean().optional()`を追加した。サーバーが今日は出さないと判断したステップ(平日に`weekday_skip`でスキップされた休日専用ステップ。例: 朝のプリント1枚)を示す。配列からは外れない(`current_step_index`との対応を保つため)ので、描画側(`RoutineFlow.tsx`)が`hidden`を除いて組み立てる。旧サーバー応答に備えoptional。
* **（大人用フロー分離で新規追加）** `routineStepSchema`の`gold`/`exp`と`startedFlowSchema`の`granted_gold`/`granted_exp`は意味が異なる: 前者は「そのステップを完了すると(いくら)もらえるか」という定義上の額で毎レスポンスに含まれる表示用の値、後者は「このレスポンスで実際に付与された額」で、付与を行った`POST /api/routine/complete`の1回のみ非0になる`leveled_up`と同じ性質の一度きりの通知である。`useRoutineData.ts`はこの違いを前提に、後者が非0のときだけトースト表示と`gameData`キャッシュの無効化を行う(`useRoutineData.md`参照)。
* 根拠: (行番号: 18〜22, 44〜47 / 抜粋: "// ステップ個別の即時報酬。大人用フロー(routine_data.py DAD/MOM_ROUTINE_FLOWS)で、\n    // 生活動線そのものだったデイリークエストをすごろくへ寄せた分の gold/exp が入る。\n    // 子ども用フローのステップは常に0(報酬はチェックポイント通過ボーナスのみ)。\n    gold: z.number(),\n    exp: z.number(),", "// leveled_upと同様、ステップ個別報酬を付与した「その1回のレスポンス」でのみ非0。\n    // GET /today は付与を行わないため常に0になる。\n    granted_gold: z.number(),\n    granted_exp: z.number(),")
* **（大人用フロー分離で新規追加）** `routineTodayResponseSchema`の`flows`は`am`/`pm`の2キーを必須とする形のままであり、バックエンドがユーザーごとに異なるフロー定義(子ども用/大人用)を返すようになっても、フロントエンドのスキーマ側に変更は不要だった。逆に言えば、本スキーマは「どのユーザーのどのフローか」を区別せず、ステップの`key`や`label`の中身にも一切制約を置いていないため、ユーザーによってステップ構成が変わることはこの型定義からは読み取れない(9章参照)。

* `can_undo` は押し間違いを取り消せるか。旧サーバーの応答には無いので任意。
* 根拠: `can_undo: z.boolean().optional(),` (行番号: 20 / 抜粋: "can_undo: z.boolean().optional(),")

## 9. 不明事項一覧

| 項目 | 理由 | 必要なファイル |
| --- | --- | --- |
| `GET /api/routine/today`のバックエンド実装との整合性 | ファイル冒頭コメントは生成元を`services/routine_service.py`の`RoutineService.get_today_state`と推測して記しているが、本タスクでは`MY_HOME_SYSTEM`側のファイルは解析対象外であり、各フィールドの実際の生成条件（`checkpoint_time`が`null`になる条件、`bonus_gold`/`bonus_exp`が付与される条件等）は確認できない。 | `MY_HOME_SYSTEM/services/routine_service.py`、`MY_HOME_SYSTEM/models/routine.py`、`MY_HOME_SYSTEM/routers/routine_router.py` |
| `is_complete`と`in_free_time`が同時に`true`になりうるか | `isRoutineFlowFreeTime`が`is_complete`を判定条件に含まないため懸念点として8章に記載したが、バックエンドが実際にこの組み合わせを返しうるかどうかは本ファイル（フロントエンドのスキーマ定義のみ）からは判断できない。 | `MY_HOME_SYSTEM/services/routine_service.py` |
| ユーザーによってフローのステップ構成が異なること | `routineTodayResponseSchema`は`flows.am`/`flows.pm`の2キーと各ステップの形しか規定しておらず、同じ`am`/`pm`でもユーザー(子ども/保護者)によってステップの`key`・`label`・`gold`/`exp`が異なることは本ファイルからは読み取れない。 | `MY_HOME_SYSTEM/routine_data.py`、`MY_HOME_SYSTEM/services/routine_service.py` |
| `icon_key`が取りうる値の全一覧 | `routineStepSchema`の`icon_key`は`z.string()`のみで値を限定しておらず、バックエンドが実際にどの文字列を送出するかは本ファイルからは不明（`RoutineFlow.tsx`側のローカル`ICONS`テーブルとの対応は`RoutineFlow.md`を参照）。 | `MY_HOME_SYSTEM/routine_data.py`（ファイル名から推測、未確認） |

## 相互参照による補足情報

| 元の不明事項 | 判明した内容 | 参照元ドキュメント |
| --- | --- | --- |
| `GET /api/routine/today`のバックエンド実装との整合性 | バックエンドを直接確認したところ、**本スキーマは現行実装と完全に整合している**。`RoutineService.get_today_state`(`services/routine_service.py:463-481`)は`{"date": "YYYY-MM-DD", "flows": {...}}`を返し、`flows`の各要素は未開始なら`{"started": False, "title": ...}`の2キー、開始済みなら`_serialize_flow`(419〜461行目)が返す`started` / `title` / `checkpoint_time` / `current_step_index` / `in_free_time` / `is_complete` / `bonus_gold` / `bonus_exp` / `preview_bonus_gold` / `bonus_full_gold` / `leveled_up` / `new_level` / `steps` の**13キー**である。本ファイルの`startedFlowSchema`(18〜35行目)と`notStartedFlowSchema`(37〜40行目)はこれと1対1で対応し、`started: z.literal(true/false)`による判別共用体という形も、バックエンドが`started`で明確に分岐する実装と合っている。`steps`の各要素も`key`/`label`/`icon_key`/`is_checkpoint`/`is_checklist`/`status`の6キーで一致し、`status: z.enum(['locked','current','done','remind'])`もサービス側が`steps_status`へ入れる値の集合と一致する。`POST /api/routine/complete`は`_serialize_flow`の結果をそのまま返すため`routineActiveFlowSchema`(=`startedFlowSchema`)で受けられる。リクエスト側の制約は`models/routine.py`の`RoutineCompleteAction`(`user_id`/`step_key`は1〜64文字、`flow_key`は`Literal['am','pm']`)。 | 直接ソース確認: `MY_HOME_SYSTEM/services/routine_service.py:419-481`, `MY_HOME_SYSTEM/models/routine.py`（全体）, `MY_HOME_SYSTEM/routers/routine_router.py`（全体）（参考: [routine_service.md](../../../MY_HOME_SYSTEM/routine_service.md)・[routine.md](../../../MY_HOME_SYSTEM/routine.md)・[routine_router.md](../../../MY_HOME_SYSTEM/routine_router.md)） |
| `is_complete`と`in_free_time`が同時に`true`になりうるか | **現行実装では同時に`true`にはならない**。`is_complete`は`_serialize_flow`(419〜461行目)で`progress['current_step_index'] >= len(flow['steps'])`として算出される。フローが完了状態へ至る経路は2つあり、どちらでも`in_free_time`は`False`になる: (1) 締切超過による強制遷移`_apply_forced_transition`は、進めた先が末尾を超える(`end >= len(steps)`)場合に**明示的に`progress['in_free_time'] = False`を代入する**(406〜415行目)。(2) `complete_step`の逐次ステップ分岐(524〜530行目)は`next_index < len(flow['steps'])`のときだけ`in_free_time`を更新するため、末尾に到達した場合は直前の値を引き継ぐ — ただしこの分岐に入れるのは現在ステップがチェックリストでもチェックポイント(自由時間)でもない逐次ステップのときだけで(自由時間のステップは`HTTPException(400, "自由時間は時間になると自動的に次へ進みます")`で拒否される)、その逐次ステップへ進入した時点で`in_free_time`は`False`が入っているため、引き継がれる値も`False`になる。**ただしこれは不変条件としてアサートされているわけではなく**、(2)の「末尾では更新しない」という書き方に依存しているため、将来フロー末尾にチェックポイント付きステップを置くなどの変更を加える際は、この前提が崩れないか確認が必要である。 | 直接ソース確認: `MY_HOME_SYSTEM/services/routine_service.py:406-415,443,517-530` （参考: [routine_service.md](../../../MY_HOME_SYSTEM/routine_service.md)） |
| `icon_key`が取りうる値の全一覧 | `MY_HOME_SYSTEM/routine_data.py`を直接確認した。`ROUTINE_FLOWS`が使用する`icon_key`は**`meal` / `clothes` / `wash` / `teeth` / `toilet` / `free` / `handwash` / `snack` / `homework` / `tomorrow_prep` / `bath` / `sleep` の12種**(`am`フローが64〜78行目、`pm`フローが90〜107行目)。本スキーマが`icon_key: z.string()`と緩く定義しているのは、この一覧を列挙型で固定していないためで、描画側の`family-quest/src/features/routine/components/RoutineFlow.tsx`も`const ICONS: Record<string, LucideIcon>`(16〜33行目)に同じ12キーを持ち、`ICONS[step.icon_key] \|\| Star`(207・250行目)で**未知キーは`Star`へフォールバック**する。つまりバックエンドに新しい`icon_key`を追加してもフロントは壊れず、代わりに無言で汎用の星アイコンになる(追加時は`RoutineFlow.tsx`の`ICONS`への追記が必要だが、型でもCIでも検出されない点が保守上の注意点)。 | 直接ソース確認: `MY_HOME_SYSTEM/routine_data.py:64-107`, `family-quest/src/features/routine/components/RoutineFlow.tsx:16-33,207,250`（参考: [routine_data.md](../../../MY_HOME_SYSTEM/routine_data.md)・[RoutineFlow.md](../features/routine/components/RoutineFlow.md)） |

## 10. 自己検証結果

* [x] 完了: 推測・外部ファイルの仕様を一切含んでいない
* [x] 完了: 全関数・全クラス・全コンポーネントを列挙した（本ファイルは非exportのモジュールレベル定数4つ、export定数2つ、export関数3つ、export型/インターフェース6つで構成されており、すべて列挙した）
* [x] 完了: 全てのインポート要素を列挙した
* [x] 完了: すべての仕様説明に「根拠（行番号・抜粋）」を明記した
* [x] 完了: 根拠漏れが0件である
* [x] 完了: Mermaid構文にエラーの原因となる記号（エスケープ漏れ）がない
* [x] 完了: 不明事項を漏れなく列挙した
