# コードレビューの観点

PR の差分をレビューする人と AI のための観点。特定の AI に依存しない書き方にしてあり、自動レビュー(`.github/workflows/claude-review.yml`)もこの文書を読む。**観点を変えるときはここだけを直し、ワークフローや他の文書へ写しを作らない**(Issue #1337)。

規約そのものの正は [AGENTS.md](../AGENTS.md)。ここには、レビューで見落としやすい点だけを挙げる。

## 見る点

1. **正しさ・バグ**
   - ロジックの誤り、境界条件・エラーハンドリングの見落とし
   - `MY_HOME_SYSTEM` で生の `sqlite3.connect()` を直接開いていないか(標準は `core/database.py` の `get_db_cursor()`)
   - 新しいマイグレーション(`migrations/NNNN_*.sql`)は、`ALTER TABLE ... ADD COLUMN` が先頭にあり、適用済みの DB に再実行しても安全か([migrations/README](../MY_HOME_SYSTEM/migrations/README.md))
2. **レイヤリング**
   - `routers/*.py` にロジックを直接書かず、`services/*.py` に任せているか
   - `config.py` だけが持つべき設定(CORS の許可オリジン等)を、別の場所にも書いていないか
   - `family-quest` で `window.confirm()`/`alert()` を使っていないか(`ConfirmModal`/`MessageModal` を使う)
   - 削除済みの機能(ボス戦・装備・ギルド・マイレージ・週間ランキング)を復活させたり、ある前提で参照したりしていないか
3. **設定・認証情報**
   - 新しい外部連携は、`config.py` の番号付きセクションに従い、`.env.example` にもプレースホルダーを足しているか
   - シークレットや認証情報を直接書いていないか
4. **テスト**
   - 新しいテストは `tests/conftest.py` の `isolated_db`/`api_client` を使っているか
   - 通知の経路のテストで、`conftest.py` の「Webhook・トークンを空にする」仕組みを回避していないか
5. **その他**
   - 既存の Python・シェルスクリプトのコメントと docstring は日本語か
   - 仕様書(`docs/specifications/`)のあるソースを変えたとき、同じ PR で仕様書も直しているか(検査は非ブロッキング。無くても致命的ではないと書き添える)
   - 不要な抽象化、先回りの作り込み、目的外のリファクタが混ざっていないか

## 指摘の書き方

- 具体的な行に付け、全体の所見は1つにまとめる。
- 実際にバグや規約違反になる箇所を優先し、好みの範囲の細かい指摘を増やさない。
- 問題が無ければ、その旨を一言で書く。

## 自動レビューの AI を替えるとき

1. 新しい AI の自動レビューが、この文書を読むように設定する。
2. 動くことを1つの PR で確かめてから、`claude-review.yml` を削除する。2つの AI で同時にレビューする状態を続けない。
3. Secret `CLAUDE_CODE_OAUTH_TOKEN` を GitHub から消し、ルートの `README.md` のワークフロー一覧を直す。

このレビューは必須チェックではないので、止まっていてもマージはできる。
