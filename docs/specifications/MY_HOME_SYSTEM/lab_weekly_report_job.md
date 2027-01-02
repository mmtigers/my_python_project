## 1. 解析メタ情報

| 項目 | 内容 |
| --- | --- |
| 対象ファイル | `monitors/lab_weekly_report_job.py` |
| 言語 | Python |
| 解析対象 | 提供されたコードのみ |
| 推測・補完 | 一切なし |

## 関連ドキュメント

* [lab_service.md](./lab_service.md) - 速報づくり(`generate_weekly_report`)
* [scheduler_boot.md](./scheduler_boot.md) - 1時間ごとに起動する呼び出し元

## 2. ファイルの概要

先週の研究速報の下書き(`source='auto'`)がまだ無いときだけ作る。`scheduler_boot.py` から1時間ごとに起動され、月曜0時を過ぎた最初の実行で先週の分ができ、その週の残りは何もしない。作れなくても終了コードは0(警告ログを残し、次の実行で作り直す)。書くのは `lab_reports` だけで、`quest_users` には触れない。
