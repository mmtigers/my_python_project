# family-quest 作業するAI向けの指示書

このフォルダを触るときに、ルートの [AGENTS.md](../AGENTS.md) と合わせて読む。どのAIでも同じ。

## コマンド

`family-quest/` から実行する:

```bash
npm run dev      # HMR付きVite開発サーバー
npm run build    # tsc -b && vite build -> dist/
npm run lint     # ESLint
```

ビルド成果物 `dist/` はバックエンドが直接配信する (`unified_server.py` が `QUEST_DIST_DIR`、デフォルトは `../family-quest/dist`、を `/quest` にマウントする) — **ビルド完了 = デプロイ完了**であり、別途のデプロイ/再起動手順は不要。`./deploy.sh` がビルドを実行し（`dist.next/` にビルドして検証し、成功時だけ `dist/` と rename で入れ替えるアトミック方式。ビルド中・失敗時も旧 `dist/` が配信され続ける — Issue #650。Node のメジャーが `package.json` の `engines` 範囲外なら失敗、`.nvmrc` と異なれば警告する）、成功時にビルド元のgitツリーハッシュを `dist/.built-tree` に記録する。`./deploy.sh --if-stale` はそのハッシュがHEADの `family-quest` ツリーと一致すればビルドをスキップする冪等モードで、リポジトリ管理の `deploy/git-hooks/post-merge` フック（`MY_HOME_SYSTEM/start_all.sh` が起動時に `core.hooksPath` として冪等に登録する。以前は `.git/hooks/` へのローカル設置でclone後に再設置が必要だった）が `git pull` のたびに、また `MY_HOME_SYSTEM/start_all.sh` がサーバー起動前に、これを呼び出す（`git reset --hard` 等のpull以外の経路で更新された場合でも、次のサーバー起動時にビルド漏れが回収される。2026-09-01のAPIスキーマ不整合障害の再発防止）。

## Family Quest (フロントエンド) の構造

**`family-quest/` の画面(見た目・文言・操作)を足す・直す・レビューするとき、また画面の Issue や設計案を書くときは、作業の前に必ず `.claude/rules/family-quest-ui.md`(ファミクエ UI/UX ルール)を読み、従うこと。** 対象ファイルを開くと自動で読み込まれるが、`sed` 等のシェル経由の変更や設計だけの作業では読み込まれないので、そのときは自分で開く。ルールを変えるときは同ファイルを直し、他の文書へ写しを作らない。

`src/App.tsx` はトップレベルのUI状態（`viewMode`、`activeTab`、`currentUserIdx`）を保持するルートコンポーネントであり、ルーターを使わず各タブごとに機能画面を直接マウントする。`src/features/{quest,family,shop,camera}/` は機能ごとのコンポーネント/フックをグループ化している。`src/hooks/useGameData.ts`（React Query）はバックエンドの `/api/quest/*` エンドポイントと通信するデータフェッチ層であり、フロントエンドが新しいAPIフィールドを必要とする際はまずここを確認すること。**OpenAPIからTSへの生成パイプラインは意図的に導入していない**（Issue #752/#470 で採否を検討し、現状維持を採用。`openapi-typescript` 等を入れると `npm ci` の依存が増え、Issue #757 で軽くしたばかりの実機ビルド時間に効くため）。代わりに契約の正は `MY_HOME_SYSTEM/models/quest.py` の `GameDataResponse`（`GET /api/quest/data` の `response_model`）にあり、その同期は `MY_HOME_SYSTEM/tests/test_quest_api_type_contract.py` が**Pydantic ↔ SQLiteのテーブル列 ↔ `src/lib/gameDataSchema.ts` の手書きZod**を突き合わせて検証する（バックエンドだけが持つフィールドは「フロントで使うならZodに追記」「使わないなら同テストに明記」のどちらかを強制され、どちらもせずには済ませられない）。したがってバックエンドのレスポンス形状を変えるときは、`models/quest.py` の View モデルと `gameDataSchema.ts` の両方を同じPRで更新すること — 片方だけではCIが落ちる。`src/context/` は横断的なUI状態（設定、トースト通知）を保持する。`public/gear/index.html`（智矢の「はぐるまで あそぶ」）と `public/nui/index.html`（涼花の「ぬいぐるみの おへや」）はReact化していない1ファイルの遊びで、`src/features/gear/` が iframe で開く。ビルドもlintも型検査も通らないため、変更したらブラウザで動かして確かめること。確認/アラートダイアログはアプリ独自の `ConfirmModal`/`MessageModal` コンポーネントを使うこと — `window.confirm()`/`alert()` はこれらに置き換えて完全に削除済みである。

注意: 古いドキュメントに記載されていた一部機能（ボス戦、装備、ギルド、マイレージ、週間ランキング）は、2026年8月のリファクタリングで意図的に削除されている（`docs/specifications/全体設計書.md` の改訂メモおよびコミット `d1599d6`/`ffdc8c2`/`1818d5a` を参照）。これらの機能を復活させたり、まだ存在するかのように参照しないこと。
