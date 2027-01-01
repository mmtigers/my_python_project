"""AI向けの指示書(AGENTS.md)の置き方と大きさを固定する(Issue #1331・#1332)。

- 正本は AGENTS.md。Claude Code は CLAUDE.md を読むので、同じフォルダの CLAUDE.md が
  `@AGENTS.md` で読み込む。外れてもエラーは出ず、ルールが渡らなくなるだけなので検査する。
- Codex は、ルートから作業フォルダまでの AGENTS.md を合計 32KiB までしか読まない(既定)。
  超えた分は黙って切れるので、上限を検査する。
"""

from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
MAX_CHAIN_BYTES = 32 * 1024
MAX_ROOT_BYTES = 16 * 1024
# 依存パッケージ等に含まれる AGENTS.md は対象外。
_IGNORED_DIRS = {"node_modules", ".venv", "venv", ".git", "dist", "dist.next"}


def _instruction_files(root: Path) -> list[Path]:
    return sorted(
        p for p in root.rglob("AGENTS.md")
        if not _IGNORED_DIRS & set(p.relative_to(root).parts)
    )


def _chain_bytes(path: Path, root: Path) -> int:
    """root から path のフォルダまでにある AGENTS.md の合計バイト数。"""
    total = 0
    folder = path.parent
    while True:
        candidate = folder / "AGENTS.md"
        if candidate.is_file():
            total += candidate.stat().st_size
        if folder == root:
            return total
        folder = folder.parent


def test_expected_instruction_files_exist():
    found = {str(p.relative_to(REPO_ROOT)) for p in _instruction_files(REPO_ROOT)}
    assert {
        "AGENTS.md", "MY_HOME_SYSTEM/AGENTS.md", "family-quest/AGENTS.md", "DDD/AGENTS.md",
    } <= found


def test_chain_counts_every_level(tmp_path):
    nested = tmp_path / "a" / "b"
    nested.mkdir(parents=True)
    (tmp_path / "AGENTS.md").write_bytes(b"x" * 10)
    (nested / "AGENTS.md").write_bytes(b"x" * 5)
    assert _chain_bytes(nested / "AGENTS.md", tmp_path) == 15


@pytest.mark.parametrize(
    "path", _instruction_files(REPO_ROOT), ids=lambda p: str(p.relative_to(REPO_ROOT))
)
def test_instructions_fit_and_are_imported_by_claude_md(path):
    size = _chain_bytes(path, REPO_ROOT)
    assert size < MAX_CHAIN_BYTES, (
        f"ルートから {path.relative_to(REPO_ROOT)} までの合計が {size} バイトで、上限 "
        f"{MAX_CHAIN_BYTES} 以上です。詳細を docs/ の文書へ移し、案内だけを残してください。"
    )
    claude_md = path.with_name("CLAUDE.md")
    assert claude_md.is_file(), f"{claude_md.relative_to(REPO_ROOT)} がありません"
    assert "@AGENTS.md" in claude_md.read_text(encoding="utf-8").splitlines(), (
        f"{claude_md.relative_to(REPO_ROOT)} に `@AGENTS.md` の行がありません"
    )


def test_root_instructions_stay_small():
    size = (REPO_ROOT / "AGENTS.md").stat().st_size
    assert size <= MAX_ROOT_BYTES, (
        f"ルートの AGENTS.md が {size} バイトです(目標 {MAX_ROOT_BYTES} 以下)。"
        "どの作業でも必要なルールだけを残し、詳細は各フォルダの AGENTS.md か docs/ へ移してください。"
    )
