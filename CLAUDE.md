@AGENTS.md

## Claude Code だけの補足

ルールの正本は `AGENTS.md`。ここには、Claude Code でしか使わないことだけを書く。

- `.claude/rules/` のルールは、対象ファイルを開くと自動で読み込まれる。読み込まれない場合の扱いは `family-quest/AGENTS.md` の「Family Quest (フロントエンド) の構造」に従う。
- `MY_HOME_SYSTEM/`・`family-quest/`・`DDD/` の `CLAUDE.md` は、同じフォルダの `AGENTS.md` を読み込むだけのもの。中身は書き足さない。
- `.claude/settings.json` の hooks は補助。動かない環境がある(`AGENTS.md` の「仕様書ドリフト規約」)。
