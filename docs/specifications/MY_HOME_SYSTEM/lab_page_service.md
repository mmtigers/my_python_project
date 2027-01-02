## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `services/lab_page_service.py` |
| 言語 | Python |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [lab_service.md](./lab_service.md) - 記録と集計
* [lab_router.md](./lab_router.md) - 呼び出し元
* [dashboard_page_service.md](./dashboard_page_service.md) - ページの外枠(`render_lab_page`)

## 2. ファイルの概要

わが家の研究所の画面(`/dashboard/lab`)の中身のHTMLを作る。表示だけで、DBには書かない。入力のフォームは `data-lab-form`(`question`/`close`/`experiment`/`result`/`report`)を持ち、`static/dashboard/lab.js` が `/api/lab/...` へ送る。利用者の入力はすべて `html.escape` する。

## 3. 主な関数

| 関数 | 内容 |
| --- | --- |
| `render_lab_body` | 見出し・研究所の決まり(`LAB_RULES`)・今週の問い・実験・今週の家の記録・研究速報・これまでの問い。 |
| `render_question_section` | 今週の問い(出した人は役割で表示)と、問いを出す・終わりにするフォーム。 |
| `render_experiment_section` | 問いの実験の一覧と、実験をはじめるフォーム。結果が無い実験には結果を書くフォーム。 |
| `render_week_table` | 日ごとの集計の表。昼の電気はマイナスを「売」、プラスを「買」で出す。 |
| `render_reports_section` | 速報の一覧(いちばん新しい1枚を開いておく)と、材料のJSONへのリンク。先週の分が無ければ「先週の速報をつくる」。 |
| `render_past_questions` | 終わりにした問いの一覧(無ければ空)。 |
