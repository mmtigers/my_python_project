# .github/scripts/test_docs_links.py
"""リポジトリ内の Markdown の相対リンクが、実在するファイルを指しているかの検証。

ファイルの移動・廃止のときにリンクの直し忘れが起き、2026-12-31 の監査で 1,703件中5件が
切れていた(いずれも廃止・改名・階層の数え間違い)。`check_spec_drift.py` は仕様書とソースの
対応だけを見るため、文書どうしのリンクはどのチェックも見ていなかった。

見るもの: git 管理下の `.md` の `[文字](相対パス)`。
見ないもの: 外部URL・ページ内リンク(`#見出し`)の実在・コードブロックとインラインコードの中。

失敗したときは、リンク先を今の場所に直す。廃止されたファイルなら、リンクを外して
ファイル名だけを残す。CI では lint ジョブの `pytest .github/scripts/` で実行される。
"""
import re
import subprocess
import urllib.parse
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

_FENCE_RE = re.compile(r"^([ \t]*)(```|~~~).*?^[ \t]*\2[ \t]*$", re.MULTILINE | re.DOTALL)
_INLINE_CODE_RE = re.compile(r"(`+)(?!`).+?(?<!`)\1(?!`)")
# リンク先のあとに続けられるのは、引用符で囲んだ題名だけ(`[種別](行番号 / 抜粋)` のような書き方はリンクではない)。
_LINK_RE = re.compile(r"""\]\(\s*(<[^>\n]+>|[^)\s]+)(?:\s+(?:"[^"\n]*"|'[^'\n]*'))?\s*\)""")
_EXTERNAL_RE = re.compile(r"^(?:[a-zA-Z][a-zA-Z0-9+.\-]*:|//|#)")


def find_broken_links(text: str, base_dir: Path, root: Path) -> list[str]:
    """`base_dir` にある Markdown の本文から、実在しない相対リンクを返す。"""
    text = _INLINE_CODE_RE.sub("", _FENCE_RE.sub("", text))
    broken = []
    for match in _LINK_RE.finditer(text):
        target = match.group(1).strip("<>")
        if _EXTERNAL_RE.match(target):
            continue
        path = urllib.parse.unquote(target.split("#")[0].split("?")[0])
        if not path:
            continue
        resolved = root / path.lstrip("/") if path.startswith("/") else base_dir / path
        if not resolved.exists():
            broken.append(target)
    return broken


def test_finds_broken_relative_links(tmp_path):
    """検知できること・誤検知しないことを、小さな例で固定する。"""
    (tmp_path / "あり.md").write_text("", encoding="utf-8")
    text = (
        "[ok](あり.md) [ok](./あり.md#見出し) [外部](https://example.com/x) [中](#x)\n"
        "[切れ](なし.md)\n"
        "`[コード](code.md)`\n"
        "```\n[ブロック](block.md)\n```\n"
        "[後ろ](../なし2.md) [題名つき](なし3.md \"題名\") [種別](行番号 / 抜粋)\n"
    )
    assert find_broken_links(text, tmp_path, tmp_path) == ["なし.md", "../なし2.md", "なし3.md"]


def test_no_broken_relative_links_in_repo():
    """git 管理下の全 Markdown に、切れた相対リンクが無いこと。"""
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--", "*.md"],
        cwd=REPO_ROOT, capture_output=True, text=True, check=True,
    ).stdout
    files = [REPO_ROOT / name for name in listed.split("\0") if name]
    assert files, "Markdown が1件も見つかりません(チェック自体が空振りしています)"
    broken = [
        f"{path.relative_to(REPO_ROOT)} → {target}"
        for path in files if path.exists()
        for target in find_broken_links(path.read_text(encoding="utf-8"), path.parent, REPO_ROOT)
    ]
    assert not broken, "切れたリンクがあります:\n" + "\n".join(broken)
