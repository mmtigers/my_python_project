## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `services/lab_service.py` |
| 言語 | Python |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [lab_router.md](./lab_router.md) - 画面とAPI(呼び出し元)
* [lab_page_service.md](./lab_page_service.md) - 画面の中身のHTML
* [lab_weekly_report_job.md](./lab_weekly_report_job.md) - 先週の速報を自動で作る定期実行
* [home_status_service.md](./home_status_service.md) - 室温の拠点の判定(`climate_location`)・乾燥の目安(`CLIMATE_DRY_PCT`)

## 2. ファイルの概要

わが家の研究所の記録と、週の研究速報の下書き作り。家を実験場にして、子どもが「今週の問い」を出し、家族が「実験」(仮説とやり方)で確かめ、週に1枚の「研究速報」にまとめる。

* 研究所の記録は `lab_questions`・`lab_experiments`・`lab_reports`・`lab_measurements`(`migrations/0031_add_home_lab.sql`)。書くのはこの4つの表だけ。
* 家の既存の記録(伊丹の室温 `switchbot_meter_logs`、伊丹のスマートメーター `power_usage` の `device_category='smart_meter'`、伊丹の天気 `weather_history`)は `core.database.get_ro_connection` で **読むだけ**。読めないとき(表が無い等)は警告ログを出して空として扱い、画面と速報を止めない。
* 問いを出した人は名前ではなく役割(`ASKED_BY_LABELS`: `kodomo`/`otona`/`claude`)で持つ。子どもの名前・顔・学校は記録しない。

## 3. 主な関数

| 関数 | 内容 |
| --- | --- |
| `today_jst` / `week_start_of` / `last_completed_week_start` / `parse_week_start` | 週は月曜はじまり。`parse_week_start` は `YYYY-MM-DD` をその週の月曜にそろえ、不正なら None。 |
| `add_question` / `set_question_status` / `list_questions` / `current_question` | 問い(200字まで)。`current_question` はいちばん新しい `open` の問い。 |
| `add_experiment` / `record_result` / `list_experiments` | 実験は仮説・やり方(500字まで)と、任意で自動の調べ方(`ANALYSES` のキー)。無い問いには `LookupError`。結果は `OUTCOME_LABELS`(`hit`/`miss`/`unclear`)で、外れも残す。 |
| `add_measurement` | 研究所が自分で測った値(空の写真の明るさなど)。数値でない・NaN・無限大・不正な時刻は `ValueError`。 |
| `load_indoor_climate` / `load_meter_power` / `load_weather` | 家の記録を読む。拠点は `LAB_SITE`(伊丹)。室温計は `home_status_service.climate_location`、メーターは `devices.json` の拠点か保存名の先頭(`伊丹_`)で判定する。 |
| `build_daily_rows` | 週の7日分の日ごとの集計(天気・外の最高/最低・家の中の平均/最低/最高・湿度の平均・10時〜14時のメーターの平均と売電の割合・件数)。湿度0は「湿度なし」の保存値なので捨てる。時刻ごとの値は持たない。 |
| `this_week_rows` | 今週の月曜から今日まで(画面の表)。 |
| `analyze_sun_vs_cloud` / `analyze_in_vs_out` / `analyze_dryness` | 自動の調べ方。天気(`SKY_GROUPS`)ごとの昼の電気、外と家の中の最高気温(3日以上・外の差2℃以上で傾き)、乾燥した日。 |
| `build_weekly_summary` | 速報の材料。日ごとの集計・調べ方の結果・その週の問いと実験。外に出してよい形(時刻ごとの値・機器の名前とID・子どもの名前を入れない)。 |
| `render_report` | 題(「研究速報 第N号(M/D〜M/D)」)と本文。問い・仮説とやり方・やったこと・結果(実験にひも付けた調べ方を先に)・外れた仮説・次の問い(`next_question_ideas`)の順。 |
| `generate_weekly_report` | その週(既定は先週)の `source='auto'` の下書きを作って保存する。あればそのまま返し、`overwrite` なら作り直す。終わっていない週は `ValueError`。 |
| `save_written_report` | Claude や家族が書き直した版(`source` は `claude`/`person`)。自動の下書きとは別の行に残る。 |
| `get_report` / `list_reports` | 速報を読む。同じ週に書き直した版があれば先に並べる。 |

## 4. 保守上の注意点

* 家の既存の表へは書かない。書き込みが要る計測は `lab_measurements` に足す。
* `build_weekly_summary` に時刻ごとの値(在宅が分かる値)・名前を足さない。材料のJSONは外(Claude の定期実行など)へ渡すことを想定している。
* `quest_users` には触れない(単一プロセス前提の対象外)。
