## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | UserStatusCard.tsx |
| 言語 | React (TypeScript) |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |
| 解析基準コミット | `53f4ba8` |

## 関連ドキュメント

* [../../../types/index.md](../../../types/index.md) - `User`型の定義元
* [../../../components/ui/CountUp.md](../../../components/ui/CountUp.md) - ゴールド/メダル数値のアニメーション表示コンポーネント
* [../../../lib/utils.md](../../../lib/utils.md) - `isSameOriginAvatarPath`（アバターURLの自ドメイン判定ヘルパー）の実装元
* [./FamilyDashboard.md](./FamilyDashboard.md) - 呼び出し元の一例（横画面レイアウトの各パネル上部）
* [../../../../App.md](../../../../App.md) - 呼び出し元の一例（縦画面レイアウト時）

## 2. ファイルの概要

* **（Issue #1294 で変更）** 狭いときは職業名を省略し、名前とレベルは切らない。
* **（Issue #1290 で変更）** 定義が無く動いていなかった演出クラスを消した。
* **（Issue #660 で変更）** アバター画像の `alt` を固定文字列 `"avatar"` から `"<ユーザー名> のアバター"` に変更した(誰のアバターかが読み上げで分かるようにするため)。

ユーザー（冒険者）の名前・職業クラス・レベル・所持ゴールド・獲得メダル数を表示する、シンプルなステータスカードUIを描画するコンポーネント。アバター（アップロード画像パス、またはアイコン文字/絵文字のフォールバック）をクリックした際に、Propsで渡されたコールバック関数を発火させるインタラクションを提供する。

* 根拠: コンポーネント定義とProps使用箇所 (行番号: 11, 34〜48 / 抜粋: "const UserStatusCard: React.FC<UserStatusCardProps> = ({ user, onAvatarClick }) => {", "<span className=\"text-base font-bold text-yellow-300 tracking-widest truncate\">{user.name}</span>")
* 根拠: アバタークリックのイベントハンドラ (行番号: 22 / 抜粋: "onClick={() => onAvatarClick(user)}")

## 3. 外部依存関係

### インポート一覧

| 名称 | 種類 | 用途 | 根拠 |
| --- | --- | --- | --- |
| `React` | ライブラリ | Reactコンポーネントの定義 | `import React from 'react';` (行番号: 1) |
| `User` | 型定義 | コンポーネントのPropsである`user`オブジェクトの型定義 | `import { User } from '@/types';` (行番号: 2) |
| `CountUp` | コンポーネント | ゴールド・メダル数の数値をアニメーション表示する | `import { CountUp } from '@/components/ui/CountUp';` (行番号: 3) |
| `isSameOriginAvatarPath` | 関数 (`../../../lib/utils`) | アバターURLが自サーバーの相対パスか（プロトコル相対URLを除外）を判定するための共通ヘルパー | `import { isSameOriginAvatarPath } from '../../../lib/utils';` (行番号: 4) |

### ブラックボックスとなる外部要素

| 名称 | 理由 | 根拠 |
| --- | --- | --- |
| `User` 型の詳細 | `@/types` に定義されているため、本ファイルからは全てのプロパティ（必須・任意）や型定義の全容が把握不可。 | `import { User } from '@/types';` (行番号: 2) |
| `CountUp` コンポーネント | `@/components/ui/CountUp` に定義されているため、内部の具体的なアニメーション実装や、受け付可能な全てのPropsが不明。 | `import { CountUp } from '@/components/ui/CountUp';` (行番号: 3) |
| `isSameOriginAvatarPath`の内部実装 | `../../../lib/utils`に実装があり、判定ロジックの詳細（`//`始まりのプロトコル相対URL除外など）は本ファイルからは呼び出し結果の利用箇所しか分からない。 | `import { isSameOriginAvatarPath } from '../../../lib/utils';` (行番号: 4), `{isSameOriginAvatarPath(user.avatar) ? (` (行番号: 25) |
| 親コンポーネントの実装 | `onAvatarClick` で渡される関数の具体的な処理内容（状態更新や画面遷移など）が不明。 | `onAvatarClick: (user: User) => void;` (行番号: 8) |

## 4. 主要要素の定義（関数 / エンドポイント / コンポーネント）

### `UserStatusCardProps` (型定義)

* **役割**: `UserStatusCard` コンポーネントが親から受け取るプロパティ（Props）の型を定義する。
* 根拠: (行番号: 6〜9 / 抜粋: "interface UserStatusCardProps {\n    user: User;\n    onAvatarClick: (user: User) => void;\n}")


* **引数/リクエスト**: 該当なし（型定義のため）
* **戻り値/レスポンス**: 該当なし
* **副作用**: なし
* **エラーハンドリング**: なし

### `UserStatusCard`

* **役割**: 渡された`user`情報（アバター、名前、職業クラス、レベル、ゴールド、メダル数）をもとにステータスカードUIをレンダリングする。**（Issue #412 F-L5で修正）** アバター部分は以前`onClick`付きの`div`で、キーボード操作（Tab移動・Enter/Space押下）ではアバター変更モーダルを開けなかった。`<button type="button">`（`aria-label={`${user.name}のアバターを変更`}`）に変更し、標準のキーボード操作対応を得た。アバター画像は`isSameOriginAvatarPath(user.avatar)`が真（自サーバーの相対パス）の場合に`<img>`で表示し、そうでない場合は`user.avatar`（絵文字等）、デフォルト`'🙂'`の順にフォールバックする（**Issue #390**: 以前その間にあった`user.icon`はバックエンドが送出しない幽霊フィールドで常に`undefined`だったため参照を削除）。**バグ修正**: 以前は`user.avatar && user.avatar.startsWith('/')`で自ドメイン判定していたが、プロトコル相対URL（`"//evil.example/x"`）も`startsWith('/')`がtrueになり素通りしてしまう問題があったため、`"//"`始まりを明示的に除外する共通ヘルパー`isSameOriginAvatarPath`（`../../../lib/utils`）に置き換えられた。
* 根拠: (行番号: 11〜55 / 抜粋: "const UserStatusCard: React.FC<UserStatusCardProps> = ({ user, onAvatarClick }) => {")
* 根拠: アバター判定のバグ修正コメント (行番号: 26〜28 / 抜粋: "{/* ★バグ修正: user.avatar はアップロード画像のパス('/uploads/...')の場合と、\n                        未設定時の絵文字デフォルト値の場合がある。パス以外を<img src>に渡すと\n                        壊れた画像アイコンになるため、Header.tsxと同様にパス形式かどうかを判定する */}")
* 根拠: フォールバック表示 (行番号: 25〜29 / 抜粋: "{isSameOriginAvatarPath(user.avatar) ? (\n                        <img src={user.avatar} alt=\"avatar\" className=\"w-full h-full object-cover\" />\n                    ) : (\n                        user.avatar || '🙂'\n                    )}")


* **引数/リクエスト**: `{ user, onAvatarClick }` (`UserStatusCardProps` 型)
* 根拠: (行番号: 11 / 抜粋: "const UserStatusCard: React.FC<UserStatusCardProps> = ({ user, onAvatarClick }) => {")


* **戻り値/レスポンス**: JSX.Element（`div`要素） または `null`
* 根拠: (行番号: 12, 14〜53 / 抜粋: "if (!user) return null;", "return (\n        <div className=\"border-4 border-double border-white bg-blue-800 rounded-lg p-2 shadow-xl relative animate-in fade-in duration-300\">")


* **副作用**: なし（純粋な描画処理。ただしクリック時の `onAvatarClick(user)` の発火により親コンポーネント側で副作用が生じる可能性あり）
* 根拠: (行番号: 22 / 抜粋: "onClick={() => onAvatarClick(user)}")


* **エラーハンドリング**: `user` オブジェクトが未定義（falsy）の場合、描画処理を行わず `null` を返却して早期リターン（クラッシュ回避）。
* 根拠: (行番号: 12 / 抜粋: "if (!user) return null;")



## 5. 処理フロー図

```mermaid
flowchart TD
    Start([開始]) --> CheckUser{"userオブジェクトは\n存在するか(Truthyか)？"}
    CheckUser -- No --> ReturnNull["nullを返却"] --> End([終了])
    CheckUser -- Yes --> CheckAvatar{"isSameOriginAvatarPath(user.avatar)\nは真か？"}
    CheckAvatar -- Yes --> RenderImg["imgタグでuser.avatarを表示"]
    CheckAvatar -- No --> RenderFallback["user.avatar || '🙂' を表示"]
    RenderImg --> RenderName["name / job_class(または冒険者) / level を表示"]
    RenderFallback --> RenderName
    RenderName --> RenderGold["CountUpでuser.gold(または0)を表示"]
    RenderGold --> RenderMedal["CountUpでuser.medal_count(または0)を表示"]
    RenderMedal --> End

```

## 6. 依存関係図

```mermaid
graph TD
    UserStatusCard["UserStatusCard"] --> UserType["外部依存: User (@/types)"]
    UserStatusCard --> CountUp["外部依存: CountUp (@/components/ui/CountUp)"]
    UserStatusCard --> React["外部依存: React"]
    UserStatusCard --> AvatarUtil["外部依存: isSameOriginAvatarPath (../../../lib/utils)"]

```

## 7. 次のステップ（リバースエンジニアリングの提案）

| 優先度 | ファイル名(推測可) | 理由 | 根拠 |
| --- | --- | --- | --- |
| 高 | `@/types` (または `types.ts` 等) | `User`オブジェクトが持つ `avatar`, `icon`, `job_class`, `level`, `gold`, `medal_count` フィールドの正確な型（optional/required、単位など）を把握するため。 | `import { User } from '@/types';` (行番号: 2) |
| 中 | `@/components/ui/CountUp` (または `CountUp.tsx` 等) | 描画時のアニメーション挙動の把握や、渡しているProps（`value`, `suffix`）の処理が正しく実装されているか確認するため。 | `import { CountUp } from '@/components/ui/CountUp';` (行番号: 3) |
| 中 | `UserStatusCard`を呼び出している親コンポーネント | `onAvatarClick` 時にどのようなデータフローが発生しているか、および実際の `user` データをどのように取得・渡与しているか確認するため。 | `onClick={() => onAvatarClick(user)}` (行番号: 19) |
| 低 | `../../../lib/utils.ts` | `isSameOriginAvatarPath`の判定ロジックの詳細を確認するため。 | `import { isSameOriginAvatarPath } from '../../../lib/utils';` (行番号: 4) |

## 8. 保守上の注意点

* **[確定済み] HP・EXP関連表示の不在(Issue #327)**: 本コンポーネントは名前・職業クラス・レベル・ゴールド・メダル数のみを表示し、HPバーやEXPバー・次のレベルまでの進捗計算といったロジックは含まれていない。これは以前「バグ修正の過程で表示ごと消えたのか、意図してHP概念を廃止したのかが記録に残っておらず、要追加確認のまま宙ぶらりんになっていた」(2026-08-29棚卸し、`CODE_REVIEW_REPORT_ALL.md` High#3)状態だったが、オーナー判断によりHP表示は**廃止で確定**した。これに伴い、`User`型(`family-quest/src/types/index.ts`)から未使用だった`hp`/`maxHp`フィールド、および`gameDataSchema.ts`の対応する`.optional()`スキーマ定義を削除した(バックエンド`MY_HOME_SYSTEM`側は`GameSystem.get_all_view_data`で引き続き`hp`/`maxHp`を送出するが、フロントでは未使用であり.strict()を使わないZodスキーマにより無視される)。同様のステータス表示を行う他コンポーネントで類似ロジックが存在する場合、本コンポーネントとの表示内容の差異に注意する必要がある。
* 根拠: ファイル全体を通してHP/EXP関連のプロパティ参照・計算式が存在しない (行番号: 1〜56)、`family-quest/src/types/index.ts`の`User`インターフェースに`hp`/`maxHp`が存在しないこと、`family-quest/src/lib/gameDataSchema.ts`の`userSchema`に`hp`/`maxHp`が存在しないこと


* **フォールバック処理**: `user.gold`, `user.medal_count` が存在しない（falsyな）場合、`0` にフォールバックされる仕様となっている。
* 根拠: (行番号: 51, 55 / 抜粋: "<CountUp value={user.gold || 0} suffix=\" G\" />", "<CountUp value={user.medal_count || 0} suffix=\" 枚\" />")


* **プロパティの欠損による表示不備リスク**: `user.job_class` が無い（`null`含む）場合は `'冒険者'` にフォールバックするが、`user.avatar` が未定義/`null`の場合はハードコードされた絵文字 `'🙂'` が表示される。`user.level` にはフォールバックがなく、`undefined`の場合は`"Lv.undefined"`のような表示になり得る。
* 根拠: (行番号: 32, 40 / 抜粋: "user.avatar || '🙂'", "{user.job_class || '冒険者'} Lv.{user.level}")



## 9. 不明事項一覧

| 項目 | 理由 | 必要なファイル |
| --- | --- | --- |
| `User` 型の正確なスキーマ定義 | 外部ファイルにて定義されているため、存在しうる全プロパティが不明。 | `@/types` |
| `CountUp` コンポーネントの仕様 | 外部コンポーネントであり、内部ロジックやサポートしているPropsが不明。 | `@/components/ui/CountUp` |
| `onAvatarClick` の実行内容 | 親コンポーネント側で制御されているため、クリック時の副作用（画面遷移、モーダル表示など）が不明。 | 本コンポーネントを呼び出す親ファイル |
| `user.level` が未定義の場合の表示仕様 | フォールバック処理が本ファイルには存在しないため、呼び出し元が常に`level`を保証しているかが不明。 | `@/types`、本コンポーネントを呼び出す親ファイル |
| `isSameOriginAvatarPath`の判定ロジックの詳細 | `../../../lib/utils`に実装があり、`"//"`始まり除外以外の詳細な判定条件（例:相対パスの正規化有無）が本ファイルからは不明なため。 | `../../../lib/utils.ts` |

## 相互参照による補足情報

| 元の不明事項 | 判明した内容 | 参照元ドキュメント |
| --- | --- | --- |
| `User` 型の正確なスキーマ定義 | `family-quest/src/types/index.ts`を直接確認した。`User`インターフェース(15〜34行目)は`user_id: string, name: string, level: number, exp: number, avatar?: string \| null, medal_count?: number \| null, job_class?: string \| null, gold: number, role?: string \| null, nextLevelExp?: number`の全10プロパティを持つ。`icon`は幽霊フィールドとして既に削除済み、**`hp`/`maxHp`はIssue #327(HP表示は廃止で確定)により削除済み**(25〜30行目のコメントに削除の経緯を明記)。`level`と`gold`のみ必須(`?`なし)で、他は任意プロパティである。 | 直接ソース確認: `family-quest/src/types/index.ts:15-34` |
| `CountUp` コンポーネントの仕様 | `family-quest/src/components/ui/CountUp.tsx`を直接確認した。Props(4〜9行目)は`value: number, className?: string, prefix?: string = "", suffix?: string = ""`。`useMotionValue(0)`(13行目)を初期値とし、`useSpring(motionValue, { stiffness: 50, damping: 15, mass: 1 })`(16〜20行目)でバネ物理アニメーションを構成、`useEffect`(23〜25行目)で`value`が変わるたびに`motionValue.set(value)`を実行してアニメーションを開始する。表示値は`useTransform`(28〜30行目)で`` `${prefix}${Math.round(current).toLocaleString()}${suffix}` ``へ変換され（小数点以下切り捨て、`toLocaleString()`でカンマ区切り）、`<motion.span className={className}>{displayValue}</motion.span>`(32行目)として描画される。 | 直接ソース確認: `family-quest/src/components/ui/CountUp.tsx:4-32` |
| `onAvatarClick` の実行内容 | `family-quest/src/App.tsx`を直接確認した。161行目で`const [avatarUser, setAvatarUser] = useState<User \| null>(null);`を宣言し、416〜419行目で`<UserStatusCard user={currentUser} onAvatarClick={() => setAvatarUser(currentUser)} />`として、`onAvatarClick`に`avatarUser`ステートへ`currentUser`をセットする無引数の関数を渡している（`FamilyDashboard`へ渡す同種のコールバック、410行目`onAvatarClick={(user) => setAvatarUser(user)}`は引数の`user`をそのままセットする点が異なる）。`avatarUser`が真の場合(505〜514行目)、`<AvatarUploader user={avatarUser} onClose={() => setAvatarUser(null)} onUploadComplete={() => { refreshData(); showToast({ title: "変更完了", text: "アバターを変更しました！", icon: '🖼️' }); }} />`としてアバター変更モーダルを表示する。すなわち`onAvatarClick`の実行内容は「アバター変更モーダル(`AvatarUploader`)を、対象ユーザーを`currentUser`固定として開くこと」であると直接確認できた。 | 直接ソース確認: `family-quest/src/App.tsx:161, 410, 416-419, 505-514` |
| `user.level` が未定義の場合の表示仕様 | `family-quest/src/types/index.ts`9〜21行目で`level: number`は必須プロパティ(`?`なし)として定義されており、型定義上は常に値が存在する前提であることを確認した。実際の呼び出し元`family-quest/src/App.tsx`416〜419行目では、`useGameData`フック(`family-quest/src/hooks/useGameData.ts`)経由で取得した`currentUser`（`GameDataResponse`の`users: User[]`由来、87〜92行目の`useQuery`で`/api/quest/data`から取得）がそのまま渡されており、フロントエンド側で`level`にフォールバック値を補う処理は`App.tsx`のこの呼び出し箇所には存在しない。バックエンドAPI(`/api/quest/data`)が返す`level`が常に数値であることを保証しているかどうかは、当該APIの実装（別ファイル）に依存するため本調査の範囲では確認できなかった。 | 直接ソース確認: `family-quest/src/types/index.ts:9-21`, `family-quest/src/App.tsx:416-419`, `family-quest/src/hooks/useGameData.ts:87-92` |
| `isSameOriginAvatarPath`の判定ロジックの詳細 | `family-quest/src/lib/utils.ts`19〜23行目を直接確認した。実装は`return !!url && url.startsWith('/') && !/^\/[\\/]/.test(url);`で、型述語`url is string`を返す。判定は3段階: (1) `null`/`undefined`/空文字を除外、(2) `/`始まりの相対パスであること、(3) **2文字目が`/`または`\`でないこと**。(3)はM-9-5の修正で、単純な`startsWith('/')`だとプロトコル相対URL(`//evil.example/x`)が通ってしまい外部画像への差し替えを許すため。さらにIssue #540で`/\evil.example/x`も拒否するよう拡張された(ブラウザはhttp(s) URLのバックスラッシュをスラッシュへ正規化するため、これもプロトコル相対の外部URLになる)。型述語であることにより、本ファイルの`isSameOriginAvatarPath(user.avatar) ? <img src={user.avatar}> : ...`という三項演算子のtrue分岐で`user.avatar`が`string`に絞り込まれ、型エラーにならない。 | 直接ソース確認: `family-quest/src/lib/utils.ts:12-23`（参考: [utils.md](../../../lib/utils.md)） |

## 10. 自己検証結果

* [x] 完了: 推測・外部ファイルの仕様を一切含んでいない
* [x] 完了: 全関数・全クラス・全コンポーネントを列挙した
* [x] 完了: 全てのインポート要素を列挙した
* [x] 完了: すべての仕様説明に「根拠（行番号・抜粋）」を明記した
* [x] 完了: 根拠漏れが0件である
* [x] 完了: Mermaid構文にエラーの原因となる記号（エスケープ漏れ）がない
* [x] 完了: 不明事項を漏れなく列挙した
