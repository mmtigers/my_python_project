# master を守る設定と、緊急時の戻し方(runbook)

`master` には必須チェックが4つある(`Lint`・`Test + Coverage`・`Security Scan`・`Frontend Build (family-quest)`)。
2027-01-02 に所有者が、**管理者にも適用する**と決めた(Issue #1336)。開発AIは所有者の権限で動くので、
管理者を例外にすると歯止めが無くなるため。

## 設定する(1回だけ。所有者が画面で行う)

1. リポジトリの **Settings → Branches** で、`master` のルールの **Edit** を押す
2. **Do not allow bypassing the above settings** にチェックを入れる
3. 画面の下の **Save changes** を押す

以後は、チェックが通っていない変更を、所有者もAIも `master` に入れられない(直接の push も止まる)。
ラズパイの夜間の自動更新は、取り込む(pull)だけなので影響しない。

## 緊急時に、一時的に迂回する

**先に、迂回しなくて済まないかを見る。**

- チェックがたまたま落ちた → Actions の画面で「Re-run failed jobs」
- 家のシステムが壊れた → 実機で前の版へ戻す([nightly_update](nightly_update.md))。マージは要らない

それでも要るときだけ、**所有者が**画面で行う。AIに設定を変えさせない。

1. **Do not allow bypassing the above settings** のチェックを外して保存する
   (必須チェックそのものは残る。管理者だけが、落ちたままでもマージできるようになる)
2. 該当の PR をマージする
3. **すぐに** **Do not allow bypassing the above settings** にチェックを入れ直して保存する
4. 何を・なぜ迂回したかを、その PR のコメントに残す

## 気をつけること

必須チェックの名前は `.github/workflows/test.yml` のジョブ名(`name:`)。名前を変えたり、`paths` や `branches` で起動条件を絞ったりすると、
チェックが永遠に「待ち」になり、どの PR もマージできなくなる。変えるときは、同じ日に GitHub の設定と、
同じ名前を前提にしている `.github/workflows/dependabot-auto-merge.yml` も直す。
