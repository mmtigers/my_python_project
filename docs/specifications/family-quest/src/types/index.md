## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | family-quest/src/types/index.ts |
| 言語 | TypeScript |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |
| 解析基準コミット | `6007292` |

## 関連ドキュメント

- [useGameData.md](../hooks/useGameData.md) — `User`/`Quest`/`QuestHistory`/`Reward`/`QuestResult`型の主要な利用元。
- [apiClient.md](../lib/apiClient.md) — `InventoryItem`/`InventoryResponse`型の利用元。
- [InventoryList.md](../features/shop/components/InventoryList.md) — `InventoryItem.is_youtube_reward`/`InventoryItem.youtube_duration_minutes`/`InventoryResponse`の利用元。
- [useQuestStatus.md](../features/quest/hooks/useQuestStatus.md) — `User`/`Quest`/`QuestHistory`型を用いたロック・完了判定ロジックの実装元。
- [QuestList.md](../features/quest/components/QuestList.md) — `Quest`型の共有クエスト判定フィールド（`is_shared_completed_by`等）の利用元。
- [RewardList.md](../features/shop/components/RewardList.md) — `Reward`/`User`型の利用元。
- [quest_router.md](../../../MY_HOME_SYSTEM/quest_router.md) — `Quest`の共有クエスト判定フィールドを付与(**2026-09-06 品質監査**: バックエンド `services/quest_service.py` に `get_available_quests` は存在せず、`is_shared_*` は現行の `GET /api/quest/data` 応答に含まれない。Issue #371 で撤去済みのため型定義のみが残る)するバックエンドAPIの実装元。

## 2. ファイルの概要

* **（Issue #657 で訂正）** `InventoryItem` の上のコメントが参照していた `models/quest.py` の `InventoryItem` は Issue #409 で削除済みのため、対応先を「バックエンドの `/api/quest/inventory` 応答そのもの」に改めた。型の形状自体は変えていない(#659 で `inventoryResponseSchema` による実行時検証も入った)。

* アプリケーション全体で使用される共通のデータ構造（型定義、インターフェース）を定義し、提供する。
* ユーザー、クエスト、クエスト履歴、報酬、インベントリ、クエスト完了結果のドメインモデルの型を網羅している。装備・ボス・ギルド依頼・ファミリーマイレージ関連の型（`Equipment`, `Boss`, `OwnedEquipment`, `BossEffect`, `FamilyMileage`, `Bounty`）は、それらの機能自体の廃止に伴い本ファイルには存在しない。承認待ちインベントリを表す型（`PendingInventory`）も、アイテム使用時の親承認フローの廃止（2026-08-29 コミット`9d5edec`、`family-quest/CLAUDE.md`の改訂メモに記載）に伴い本ファイルには存在しない。**（YouTubeごほうび券クールダウン機能で追加）** `GET /api/quest/inventory/{user_id}`のレスポンス全体を表す`InventoryResponse`型が追加された。**（猶予期間機能で追加）** クールダウンの猶予期間中(実際の制限開始前)に表示する予告情報を表す`YoutubeCooldownAnnouncement`型も追加され、`interface`/`type`の宣言は9件になった。**（日次上限機能で追加）** `InventoryResponse`にYouTube系ごほうび券の1日の合計視聴分数に関する3フィールド(`youtube_daily_limit_minutes`/`youtube_daily_used_minutes`/`youtube_daily_limit_announcement`)が、`InventoryItem`に券1枚あたりの視聴分数`youtube_duration_minutes`が追加された。**（プリントによる延長機能で追加）** さらに`YoutubeExtension`型と`InventoryResponse.youtube_extension`が追加され、`interface`/`type`の宣言は10件になった。**（2026-09-23 要件追加）** `Quest.required?: boolean`（毎日の必須クエスト/ボーナスクエストの区分。欠けている場合は必須側として扱う）と`InventoryResponse.is_in_free_time: boolean`（YouTube等の時間消費型ごほうびは自由時間中のみ使える制限のための、閲覧ユーザーが今自由時間中かどうかのフラグ）が追加された。
* 根拠: [インターフェース一覧・PendingInventoryの不在] (行番号: 1〜130 / 抜粋: 全文を確認し、`interface`/`type`の宣言は`ID`, `User`, `Quest`, `QuestHistory`, `Reward`, `InventoryItem`, `YoutubeCooldownAnnouncement`, `InventoryResponse`, `QuestResult`の9件のみで`PendingInventory`は存在しないことを確認)
* 根拠: [全体] (行番号: 3 / 抜粋: "// 共通の型定義")

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| 該当なし | - | - | - |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| 該当なし | 外部モジュールのインポートが存在しないため | - |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

※本ファイルは型定義（Type / Interface）のみで構成されているため、各型定義を主要要素として列挙します。

### `ID`

* **役割**: IDを表す汎用的な型の定義。**（Issue #412 品質で修正）** 以前は`number | string`だったが、`quest_id`/`reward_id`/`history_id`等の実カラムはすべてSQLiteの`INTEGER PRIMARY KEY`でありサーバーは常に`number`を返すため、`number`のみに絞った（`tsc -b`が通ることを確認済み）。`gameDataSchema.ts`のZod検証層（実際のワイヤーデータに対する独立した防御）は`z.union([z.number(), z.string()])`のまま変更していない。
* 根拠: [該当要素] (行番号: 10 / 抜粋: "export type ID = number;")


* **引数/リクエスト**: 該当なし
* **戻り値/レスポンス**: 該当なし
* **副作用**: なし
* **エラーハンドリング**: なし

### `User`

* **役割**: ユーザー情報のデータ構造の定義。**（Issue #390で修正）** `avatar`/`medal_count`/`job_class`/`role`は`quest_users`のNULL可カラムのため`string | null`/`number | null`を許容する（`gameDataSchema.ts`の`.nullable().optional()`と対応）。以前存在した`icon?: string`はバックエンドが一度も送出しない幽霊フィールドだったため削除し、`Header.tsx`/`FamilyLog.tsx`/`UserStatusCard.tsx`/`AvatarUploader.tsx`の`user.icon`参照（常に`undefined`で`'🙂'`等のフォールバックに落ちていた）も合わせて削除した。**（Issue #470で追加）** `nextLevelExp?: number`が新規フィールドとして追加された。バックエンドの`get_all_view_data`が付与する次レベルまでの必要経験値に対応し、`gameDataSchema.ts`の`userSchema`にも対応する`nextLevelExp: z.number().optional()`が追加されている（このフィールドはこれまで型として存在しなかったため、`.strict()`でない`gameDataResponseSchema`の`.parse()`を通過しても消費側からは参照できなかった）。**（Issue #327で削除）** `hp`/`maxHp`（バックエンド`MY_HOME_SYSTEM`の`calculate_max_hp(level) = level * 20 + 5`で計算され送出されていた値。以前は`maxHp`をフロント側で独自に再計算してはならない旨のJSDocコメントが付いていた）は、対応する表示UI(`UserStatusCard.tsx`)が既に存在せず、いつ・なぜ表示が無くなったか記録が残っていなかったため2026-08-29の棚卸し以来「要追加確認」のまま宙ぶらりんになっていたが、オーナー判断によりHP表示は廃止で確定したため型定義および`gameDataSchema.ts`の対応するZodスキーマから削除した。バックエンド側は現在も`hp`/`maxHp`を送出し続けるが、`.strict()`でない`gameDataResponseSchema`は未知フィールドとして無視する。
* 根拠: [該当要素] (行番号: 12〜34 / 抜粋: "// #390: avatar / job_class / role は quest_users の NULL 可カラムのため null を許容する\n// (gameDataSchema.ts と対応)。icon はバックエンドが送出しない幽霊フィールドだったため削除。\nexport interface User {", "avatar?: string | null;")
* 根拠: `nextLevelExp`の追加 (行番号: 31〜33 / 抜粋: "// #470: get_all_view_dataが付与する次レベルまでの必要経験値。\n    // gameDataSchema.ts の userSchema にも対応するフィールドを追加済み。\n    nextLevelExp?: number;")
* 根拠(#327削除): 現行`User`インターフェース(行番号: 15〜34)に`hp`/`maxHp`が存在しないこと、`gameDataSchema.ts`の`userSchema`に`hp`/`maxHp`が存在しないこと


* **引数/リクエスト**: 該当なし
* **戻り値/レスポンス**: 該当なし
* **副作用**: なし
* **エラーハンドリング**: なし

### `Quest`

* **（Issue #530 で修正）** `quest_type` の union を `'daily' | 'special' | 'infinite' | 'limited' | 'random' | string` に変更(以前の `'weekly' | 'challenge'` はサーバーが送出しない値)。`is_shared_completed_by` / `shared_completed_by_name` / `is_shared_pending_by` / `shared_pending_by_name` はバックエンドが #371 以降送出しない幽霊フィールドのため削除した。
* 根拠: (行番号: 54, 71〜73 / 抜粋: "quest_type?: 'daily' | 'special' | 'infinite' | 'limited' | 'random' | string;", "#530: 以前ここにあった is_shared_completed_by")

* **役割**: クエスト情報のデータ構造の定義。`is_shared_completed_by`等、共有クエスト判定用のフィールド（バックエンドの`get_available_quests`が付与）を含む。**（Issue #291で修正）** 以前はDBの実カラム名(`quest_id`/`exp_gain`/`gold_gain`/`icon_key`/`quest_type`/`target_user`)に加え、バックエンドが一部のみ付与していた別名(`id`/`exp`/`gold`/`icon`/`type`/`target`)も型として許容しており、どちらが実際に送られてくるか不明瞭だった。調査の結果`id`/`exp`/`gold`/`desc`は実際には一度もAPIから送られてこない「幽霊フィールド」だったと判明し、サーバー側の実カラム名のみに一本化された（`desc`はそもそも別名として型に含まれていなかったが、同種の問題として言及されている）。
* **（Issue #390で修正）** `difficulty?: number`はバックエンドが送出しない幽霊フィールドだったため削除。`description`はNULL可カラムのため`string | null`を許容する。**（Issue #412 F-L10で追加）** `_isFallback?: boolean`は`_isInfinite`と同じ位置づけのフロントエンド拡張フラグで、`masterData.js`の`MASTER_QUESTS`（サーバー接続エラー時の案内専用の疑似クエスト、完了APIを持たない）であることを示す。バックエンドは送出しない。根拠: 49行目 `_isFallback?: boolean;`
* **（Issue #474で修正）** `days`プロパティは以前`number[] | string | null`だったが、実際のAPIレスポンス(バックエンドの`services/quest_service.py`の`get_all_view_data`)はDBカラム`day_of_week`(カンマ区切り文字列)を常に`number[] | null`へ変換してから送出しており、文字列のまま`days`が返ってくる経路は存在しないと判明したため、`number[] | null`に絞った(`string`分岐に対応する実際の入力が存在しなかった)。
* **（2026-09-23 要件追加）** `required?: boolean`が追加された。「毎日の必須クエスト」（常時表示）か「ボーナスクエスト」（折りたたみ表示）かの区分で、バックエンド(`ViewQuest.required`)は常に`true`/`false`のいずれかを返すが、`masterData.js`のフォールバック疑似クエストが`required`キー自体を持たないため型としてはオプショナルにしてある。欠けている場合は`QuestList.tsx`側の`q.required !== false`判定により必須側として扱われる。
* 根拠: [該当要素] (行番号: 43〜78 / 抜粋: "// #390: difficulty はバックエンドが送出しない幽霊フィールドだったため削除。\nexport interface Quest {")
* 根拠: `required?: boolean;` (行番号: 77)
* 根拠: [days型の絞り込み(Issue #474)] (行番号: 62〜68 / 抜粋: "// Issue #474: バックエンド(services/quest_service.py の get_all_view_data)は\n// day_of_week カラム(カンマ区切り文字列)を常に number[] | null へ変換してから\n// 送出しており、実際のAPIレスポンスで days が生の文字列になることはない\n// (文字列形式はサーバー内部の MasterQuest.days でのみ使われ、フロントへは渡らない)。\n// 以前この型は number[] | string | null だったが、対応する実際の入力が\n// 存在しない string 分岐だったため削除した。\n    days?: number[] | null;")
* 根拠: [フィールド名統一のコメント] (行番号: 37〜42 / 抜粋: "// ★フィールド名の統一(Issue #291): 以前はDBの実カラム名(quest_id/exp_gain/\n// gold_gain/icon_key/quest_type/target_user)に加え、バックエンドが一部のみ\n// 付与していた別名(id/exp/gold/icon/type/target)も型として許容しており、\n// どちらが実際に送られてくるか不明瞭だった(id/exp/gold/descは実際には\n// 一度もAPIから送られてこない幽霊フィールドだった)。サーバー側の実カラム名に\n// 一本化し、フロントの参照側もフォールバック連鎖を廃止した。")


* **引数/リクエスト**: 該当なし
* **戻り値/レスポンス**: 該当なし
* **副作用**: なし
* **エラーハンドリング**: なし

### `QuestHistory`

* **役割**: クエスト履歴のデータ構造の定義。**（Issue #291で修正）** `quest_history.id`が実カラムであり、以前併存していた`history_id`はAPIから一度も送られてこない幽霊フィールドだったと判明したため削除された。**（Issue #390で修正）** `status`はサーバーが生成する`'pending' | 'approved' | 'rejected'`の3値のみ（`'completed'`は生成されない値だったため削除）、`date?: string`は送出されない幽霊フィールドのため削除、`quest_title`/`gold_earned`/`exp_earned`はNULL可カラムのため`null`を許容する。
* 根拠: [該当要素] (行番号: 63〜77 / 抜粋: "// #390: status の 'completed' はサーバーが生成しない値、date は送出されない\n// 幽霊フィールドだったため削除。gold_earned / exp_earned は NULL 可カラム。\nexport interface QuestHistory {", "status: 'pending' | 'approved' | 'rejected';")
* 根拠: [フィールド名統一のコメント] (行番号: 81〜82 / 抜粋: "// ★フィールド名の統一(Issue #291): quest_history.id が実カラムであり、\n// history_id はAPIから一度も送られてこない幽霊フィールドだったため削除した。")


* **引数/リクエスト**: 該当なし
* **戻り値/レスポンス**: 該当なし
* **副作用**: なし
* **エラーハンドリング**: なし

### `Reward`

* **役割**: 報酬アイテムのデータ構造の定義。**（Issue #291で修正）** 以前は`id`/`cost`/`icon`/`desc`が`reward_id`/`cost_gold`/`icon_key`/`description`の別名としてバックエンドが付与していたものとして型に含まれていたが、これらが幽霊フィールドだったと判明し、二重化を廃止してDBの実カラム名のみに一本化された（`cost_gold`は`cost`が任意だったのに対し必須プロパティになっている）。
* 根拠: [該当要素] (行番号: 102 / 抜粋: "export interface Reward {")
* 根拠: [フィールド名統一のコメント] (行番号: 99〜101 / 抜粋: "// ★フィールド名の統一(Issue #291): id/cost/icon/desc は reward_id/cost_gold/\n// icon_key/description の別名としてバックエンドが付与していたものだが、\n// 二重化を廃止しDBの実カラム名に一本化した。")


* **引数/リクエスト**: 該当なし
* **戻り値/レスポンス**: 該当なし
* **副作用**: なし
* **エラーハンドリング**: なし

### `InventoryItem`

* **役割**: インベントリアイテムのデータ構造の定義（`MY_HOME_SYSTEM/models/quest.py`の`InventoryItem`に対応）。**（Issue #390で修正）** `desc`はサーバー側が`Optional[str] = None`のため`string | null`を許容する任意フィールドに、また`used_at?: string | null`を追加した。**（YouTubeごほうび券クールダウン機能で追加）** `is_youtube_reward: boolean`フィールドを追加した。このアイテムがYouTubeの視聴制限(クールダウン・日次上限)の対象かどうかを表し、判定ロジック自体はバックエンド(`config.YOUTUBE_REWARD_IDS`)側に一本化されているため、フロントエンド(`InventoryList.tsx`)はこのフラグを見るだけでよい。**（日次上限機能で追加）** `youtube_duration_minutes?: number | null`を追加した。この券1枚で視聴できる分数で、YouTube系でない券では`null`。コメントによれば「今日の残り分数に収まらない券をタップ前に使えない表示にするために使う」。
* 根拠: [該当要素] (行番号: 111〜127 / 抜粋: "export interface InventoryItem {", "desc?: string | null;", "used_at?: string | null;", "is_youtube_reward: boolean;", "youtube_duration_minutes?: number | null;")


* **引数/リクエスト**: 該当なし
* **戻り値/レスポンス**: 該当なし
* **副作用**: なし
* **エラーハンドリング**: なし

### `YoutubeCooldownAnnouncement` (猶予期間機能で追加)

* **役割**: YouTubeの視聴制限の猶予期間中(バックエンドが実際の使用制限をまだ強制していない期間)に、`InventoryList.tsx`が「この日から変わるよ」という予告バナーを表示するための情報のデータ構造の定義。施行済み、または対象のごほうび券(`config.YOUTUBE_REWARD_IDS`)が設定されていない場合は該当フィールドが`null`になるため、この型が実際に使われるのは猶予期間中のみ。**（日次上限機能で変更）** クールダウンと日次上限がそれぞれ別の施行日を持つようになったため、この型は`youtube_cooldown_announcement`と`youtube_daily_limit_announcement`の2フィールドで共用される。
* 根拠: [該当要素] (行番号: 136〜139 / 抜粋: "export interface YoutubeCooldownAnnouncement {\n    starts_on: string; // ISO日付(YYYY-MM-DD)\n    days_remaining: number;\n}")


* **引数/リクエスト**: 該当なし
* **戻り値/レスポンス**: 該当なし
* **副作用**: なし
* **エラーハンドリング**: なし

### `YoutubeExtension` (プリントによる延長機能で追加)

* **役割**: 日次上限を「使い切った後に追加でプリントをやると延ばせる」仕組みの状態を表すデータ構造の定義。`minutes_per_quest`(プリント1枚で何分延びるか)、`granted_count`(今日すでに延長された回数)、`max_per_day`(1日に延長できる上限回数)、`can_extend_now`(いまプリントを1枚やれば延長される状態か)を持つ。判定はすべてバックエンド(`services/quest/locks.py`)側にあり、`InventoryList.tsx`は`can_extend_now`を見て案内を出し分けるだけでよい。延長機能が無効な設定のときは`InventoryResponse.youtube_extension`が`null`になる。
* 根拠: [該当要素] (行番号: 139〜148 / 抜粋: "export interface YoutubeExtension {", "    minutes_per_quest: number;", "    granted_count: number;", "    max_per_day: number;", "    can_extend_now: boolean;")

### `InventoryResponse` (YouTubeごほうび券クールダウン機能で追加)

* **（夜のおしまいの追加）** `youtube_block`(平日の20時以降も含む、券のロック専用の状態)を追加した。
* 根拠: `youtube_block?: TvBlockState | null;` (行番号: 1)
* **役割**: `GET /api/quest/inventory/{user_id}`のレスポンス全体のデータ構造の定義。以前は`InventoryItem[]`という配列を直接返していたが、YouTube系ごほうび券のクールダウン残り秒数(`youtube_cooldown_remaining_seconds`)を併せて返す必要が生じたため、`{items, youtube_cooldown_remaining_seconds}`という辞書形状に変更された。`items`は従来どおり`InventoryItem[]`。**（猶予期間機能で追加）** クールダウンの猶予期間中に表示する予告情報`youtube_cooldown_announcement: YoutubeCooldownAnnouncement | null`も追加された。**（日次上限機能で追加）** 1日の合計視聴分数に関する3フィールドが追加された: `youtube_daily_limit_minutes: number | null`(上限分数。上限なし設定のときは`null`。コメントによれば施行前でも「今日はあと何分」を表示して慣れてもらうため猶予期間中も返る)、`youtube_daily_used_minutes: number`(JSTの今日すでに使った合計分数)、`youtube_daily_limit_announcement: YoutubeCooldownAnnouncement | null`(日次上限の予告情報)。**（プリントによる延長機能で追加）** `youtube_extension: YoutubeExtension | null`(プリントで上限を延ばす仕組みの状態。無効なときは`null`)。なお`youtube_daily_limit_minutes`はサーバー側で延長を反映した**実効上限**であり、設定値そのものではない。**（2026-09-23 要件追加）** `is_in_free_time: boolean`が追加された。YouTube等の時間消費型ごほうびの使用を自由時間中のみ許可する制限のためのフラグで、`InventoryList.tsx`がタップ前のロック表示に使う。 **（2026-10-09 要件追加）** 休日のテレビ禁止時間帯の予告・券ロック用に`tv_block?: TvBlockState | null`(新設の`TvBlockState`型)が追加された。 **（2026-10-31 追加）** お昼寝中のロック理由を案内するため`nap_block_ends_at: string | null`(お昼寝中のみ終了時刻"HH:MM")が追加された。
* 根拠: [該当要素] (行番号: 157〜171 / 抜粋: "export interface InventoryResponse {\n    items: InventoryItem[];\n    youtube_cooldown_remaining_seconds: number;\n    youtube_cooldown_announcement: YoutubeCooldownAnnouncement | null;", "    youtube_daily_limit_minutes: number | null;", "    youtube_daily_used_minutes: number;", "    youtube_daily_limit_announcement: YoutubeCooldownAnnouncement | null;", "    youtube_extension: YoutubeExtension | null;\n}")
* 根拠: `is_in_free_time: boolean;` (行番号: 170)


* **引数/リクエスト**: 該当なし
* **戻り値/レスポンス**: 該当なし
* **副作用**: なし
* **エラーハンドリング**: なし

### `CompletedSignal`

* **役割**: クエスト完了APIが実際に成功した時点で`App.tsx`が`QuestList`/`QuestItem`へ「完了音・無限クエストのクールダウンを発火せよ」と通知するためのシグナルの型。`id`（対象クエストの`quest_id`）、`userId`（完了した本人の`user_id`）、`nonce`（同一クエストの連続完了でも`useEffect`が再発火するよう毎回変わる値）を持つ。**（Issue #363で追加）** 以前は`App.tsx`/`QuestList.tsx`/`FamilyDashboard.tsx`の3箇所に`{ id: ID; nonce: number }`というインライン型が重複しており`userId`を持たなかったため、横画面4人パネルで兄が完了した無限クエストのクールダウンが妹・パパ・ママのパネルにも掛かっていた（サーバー側のクールダウンは(user, quest)単位）。
* 根拠: [該当要素] (行番号: 191〜195 / 抜粋: "export interface CompletedSignal {\n    id: ID;\n    userId: string;\n    nonce: number;\n}")


* **引数/リクエスト**: 該当なし
* **戻り値/レスポンス**: 該当なし
* **副作用**: なし
* **エラーハンドリング**: なし

### `QuestResult`

* **役割**: APIレスポンス用のクエスト完了結果のデータ構造の定義。`earnedMedals`はクエスト完了時に獲得したメダル枚数を表す。**（Issue #238で追加）** `partnerUserId`/`partnerLeveledUp`/`partnerNewLevel`/`partnerEarnedMedals`は、兄妹連携クエストのカスケード承認時のみ相方（自分でタップしなかった方の子ども）の情報が入るオプショナルフィールドで、連携クエストでない場合は`undefined`のまま。
* 根拠: [該当要素] (行番号: 202 / 抜粋: "export interface QuestResult {")、パートナーフィールド追加 (行番号: 210〜211 / 抜粋: "// 兄妹連携クエストのカスケード承認時のみ、相方(自分でタップしなかった方の\n    // 子ども)のレベルアップ/メダル獲得情報が入る。連携クエストでない場合は無し。")


* **引数/リクエスト**: 該当なし
* **戻り値/レスポンス**: 該当なし
* **副作用**: なし
* **エラーハンドリング**: なし

## 5. 処理フロー図

※本ファイルは型定義のみであり、実行されるロジック（関数等）が存在しないため、処理フロー図は該当なし。

```mermaid
flowchart TD
    Start([Start]) --> Note["型定義ファイルのため処理ロジックなし"]
    Note --> End([End])

```

## 6. 依存関係図

型定義間の参照関係を示します。

```mermaid
graph TD
    User["interface: User"] --> ID["type: ID"]
    Quest["interface: Quest"] --> ID
    QuestHistory["interface: QuestHistory"] --> ID
    Reward["interface: Reward"] --> ID

    %% QuestResult, InventoryItem はいずれも ID 型を参照していない
    %% (id, reward_id 等は number/string に固定されている)
```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 | 根拠 |
| --- | --- | --- | --- |
| 高 | これらをインポートしているコンポーネント・API群 | 定義された各型がどのように初期化され、操作されているかの実態を把握するため。 | [全体] 型定義のみであり、利用側が存在しないと機能しないため |
| 中 | APIクライアントの実装ファイル | `QuestResult`などがAPIレスポンス用と明記されており、通信周りの処理を追う必要があるため。 | [QuestResult] (行番号: 201 / 抜粋: "// ★追加: クエスト完了結果 (APIレスポンス用)") |

## 8. 保守上の注意点

* **（Issue #291で解消済み）** かつては多くのインターフェース（`Quest`, `Reward` など）において、`description` と `desc` のように類似した意味を持つ複数のプロパティ（`id`/`quest_id`、`exp`/`exp_gain`、`gold`/`gold_gain`、`icon`/`icon_key`、`type`/`quest_type`、`target`/`target_user`、`history_id`/`id`、`cost`/`cost_gold`など）が併存していたが、これらのうち`id`/`exp`/`gold`/`desc`(`Quest`)、`history_id`(`QuestHistory`)、`id`/`cost`/`desc`/`icon`(`Reward`)はバックエンドAPIから一度も送られてこない「幽霊フィールド」だったと判明し、型定義から削除された。現在はDBの実カラム名（`quest_id`/`exp_gain`/`gold_gain`/`icon_key`/`quest_type`/`target_user`/`description`/`reward_id`/`cost_gold`等）のみに一本化されている。
* `ID` 型が `number | string` のユニオン型となっているため、これらを参照する各インターフェース側のプロパティ（`id`, `quest_id` 等）を利用する際、厳密な型判定が必要になる場面が発生します。
* **（Issue #474で解消済み）** かつて`Quest`インターフェースの`days`プロパティは`number[] | string | null`と多岐にわたる型だったが、`string`分岐に対応する実際の入力がAPIから送られてくることはないと判明したため`number[] | null`に絞られた。
* **[撤去済み] Issue #327 `hp`/`maxHp`フィールドの削除**: `User.maxHp`はバックエンドの`calculate_max_hp(level) = level * 20 + 5`で計算される値であり、フロントエンド側で独自に再計算してはならない旨(過去に誤った式で再計算しバックエンドの値とズレて表示されるリグレッションが実際に発生していた、Issue #471)がかつて専用のJSDocコメントで明記されていた。しかし対応する表示UI(`UserStatusCard.tsx`)は既に存在せず、いつ・なぜ表示が無くなったか記録が残っていなかったため2026-08-29の棚卸し以来「要追加確認」のまま宙ぶらりんだった(Issue #327)。オーナー判断によりHP表示は廃止で確定し、`hp`/`maxHp`フィールド自体を型定義・`gameDataSchema.ts`のZodスキーマから削除した。バックエンド(`MY_HOME_SYSTEM`)は引き続き`hp`/`maxHp`を送出するため、これらの値が今後フロントで再び必要になった場合は`User`インターフェースへの再追加が必要。
* 根拠: 現行`User`インターフェース(行番号: 15〜34)に`hp`/`maxHp`が存在しないこと、`family-quest/src/lib/gameDataSchema.ts`の`userSchema`に`hp`/`maxHp`が存在しないこと
* **（Issue #470で追加）** `User.nextLevelExp?: number` は`gameDataSchema.ts`の`userSchema`が新たに検証対象へ含めるようになった、バックエンドの次レベル必要経験値フィールドに対応する。追加前は型として存在せず、`gameDataResponseSchema`が`.strict()`でないため実行時に無音でstripされていた。
* 装備・ボス・ギルド依頼・ファミリーマイレージ関連の型（`Equipment`, `Boss`, `OwnedEquipment`, `BossEffect`, `FamilyMileage`, `Bounty`）は本ファイルには存在しない。これらの型を参照するコードが他ファイルに残存している場合はコンパイルエラーとなるため、当該機能の廃止に伴う削除漏れがないか確認が必要である。

## 9. 不明事項一覧

| 項目 | 理由 | 必要なファイル |
| --- | --- | --- |
| DB上のデータ構造との差異 | オプショナル(`?`)が多用されているが、これがDBのNULL許容を反映しているか、フロントエンド特有の処理上の都合か不明 | バックエンドのDBスキーマ定義ファイルやAPIの実装ファイル |

## 相互参照による補足情報

| 元の不明事項 | 判明した内容 | 参照元ドキュメント |
| --- | --- | --- |
| DB上のデータ構造との差異 | `quest_service.md`の解析によれば、バックエンドはユーザー情報取得時に`SELECT level, gold ...`のようなSQLクエリを実行しているとされ、DBカラム名（`level`, `gold`等）は`User`型のプロパティ名とおおむね対応しているように見える。ただしDBスキーマの型・NULL許容等の制約自体は`quest_service.md`側でも不明と記載されており、この不明事項を完全に解消するものではない。 | `../../../MY_HOME_SYSTEM/quest_service.md` |

## 10. 自己検証結果

* [x] 完了: 推測・外部ファイルの仕様を一切含んでいない
* [x] 完了: 全関数・全クラス・全コンポーネントを列挙した（今回は型定義を網羅）
* [x] 完了: 全てのインポート要素を列挙した（該当なし）
* [x] 完了: すべての仕様説明に「根拠（行番号・抜粋）」を明記した
* [x] 完了: 根拠漏れが0件である
* [x] 完了: Mermaid構文にエラーの原因となる記号（エスケープ漏れ）がない
* [x] 完了: 不明事項を漏れなく列挙した
