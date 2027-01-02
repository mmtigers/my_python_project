## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `services/escape_game_service.py` |
| 言語 | Python |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [escape_game_router.md](./escape_game_router.md) - 画面(`/dashboard/escape`)と答え合わせAPIを提供する呼び出し元
* [config.md](./config.md) - `ESCAPE_GAME_ENABLED`(ゲームを開けるかのフラグ。既定false)

## 2. ファイルの概要

家族で遊ぶ脱出ゲーム「ギアロボの研究所から脱出せよ」の答え合わせと、ゲームを開くスイッチを担うモジュール。答え合わせはDB・通知に一切触れない(家族のクエストやゴールドの記録は変わらない)。書くのはスイッチの期限のファイル(`STATE_FILE`)だけ。進み具合は遊ぶ端末のブラウザ(`localStorage`)だけに残る。答えは印刷物(問題のカード)と組で決めてあり、問題を差し替えるときは印刷物と`LOCKS`・`FINAL_ANSWER`を一緒に直す。
* 根拠: `def check_lock(lock_id: str, answer: str) -> CheckResult | None:` (行番号: 88)

## 3. 外部依存関係

| 名称 | 種類 | 用途 |
| --- | --- | --- |
| `unicodedata` | 標準ライブラリ | 入力のNFKC正規化(全角/半角のゆれ) |
| `re` | 標準ライブラリ | 空白・句読点・記号の除去 |
| `config.BASE_DIR`・`config.ESCAPE_GAME_ENABLED` | 内部 | スイッチのファイルの置き場所と、`.env` で常に開くフラグ |
| `core.state_file` | 内部 | スイッチの期限の読み書き(flock + 原子的な書き込み。失敗しても例外を出さない) |

## 4. 主要要素の定義

* `MAX_ANSWER_LEN`(40): これより長い入力は照合せずに不正解にする。
* `Lock`(frozen dataclass): `lock_id`・`title`・`answers`(正規化後の文字列のタプル)・`piece_no`(さいごの合言葉での番号1〜4)・`piece`(解除時に見せる言葉)。
* `LOCKS`: 遊ぶ流れの順に`color`(いろ・涼花)・`cipher`(あんごう・智矢)・`logic`(ぶひんだな・大人)・`gear`(はぐるま・大人と智矢)の4つ。
* `FINAL_ANSWER`: 4つのかけらを番号順に並べた「まわれまわれぎんのはぐるま」。
* `normalize_answer(text)`: NFKC→前後の空白を除く→小文字化→空白・句読点・中黒・長音・感嘆符などを除く→カタカナ(ァ〜ヶ)をひらがなへ。文字列以外は空文字。
* `CheckResult`(frozen dataclass): `ok`と、正解時だけの`piece_no`・`piece`。
* `check_lock(lock_id, answer)`: 無いロックは`None`。文字列でない・長すぎる入力は不正解。正規化して`answers`に含まれれば、かけらを付けて正解を返す。
* `check_final(answer)`: 正規化して`FINAL_ANSWER`と一致するか。
* `lock_ids()`: `LOCKS`のキーを遊ぶ流れの順で返す。
* `STATE_FILE`(`BASE_DIR/escape_game_state.json`、gitignore済み)・`SWITCH_HOURS`(6): スマホのスイッチを入れると、今から6時間後の期限を`{"enabled_until": UNIX時刻}`として書く。切ると0を書く。
* `SwitchState`(frozen dataclass): `enabled`・`by_env`(`.env`の`ESCAPE_GAME_ENABLED=true`で開いている。スイッチでは切れない)・`until`(スイッチで開いているときの期限。閉じていれば`None`)。
* `get_switch_state(now=None)`: `.env`のフラグか、期限が`now`より後なら開いている。ファイルが無い・壊れている・数値でない・辞書でないときは閉じているとみなす。
* `is_enabled(now=None)`: `get_switch_state(now).enabled`。ルーターが画面と答え合わせの可否に使う。
* `set_switch(on, now=None)`: 期限を書き、`(書けたか, 書いたあとの状態)`を返す。再起動は要らない(読むたびにファイルを見る)。

## 5. 保守上の注意点

* 答えを変えたら、印刷物(手引き・カード)とテスト(`tests/test_escape_game.py`)も一緒に直すこと。かけらの番号は1〜4がそろい、番号順に並べると`FINAL_ANSWER`になることをテストが固定している。
* リポジトリは公開されているため、答えはだれでも読める。家族の遊び用で、守るべき秘密ではない前提。
