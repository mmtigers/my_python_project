# .github/scripts/test_pip_audit_workflow.py
"""pip-audit 週次監査ワークフローが Issue 本文上限で失敗しないことの検証。

pip-audit の全文レポート(--desc の説明文つき)は検知件数が多いと GitHub の
Issue 本文上限(65,536文字)を超え、issues.create/update がバリデーション
エラーで失敗して監査結果自体が残らなくなる。全文はアーティファクトに保存し、
Issue 本文には説明文列を除いた要約だけを載せ、組み立て後にも上限チェックを
かける形を固定する。

CI では test.yml の lint ジョブから `pytest .github/scripts/` で実行される。
"""
import json
import re
import shutil
import subprocess
import textwrap
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "pip-audit-weekly-audit.yml"
ISSUE_BODY_LIMIT = 65536


def _steps():
    workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    return workflow["jobs"]["audit"]["steps"]


def _issue_script():
    for step in _steps():
        script = (step.get("with") or {}).get("script")
        if script and "pip-audit 定期監査" in script:
            return script
    raise AssertionError("Issue 起票ステップのスクリプトが見つからない")


def test_full_report_is_uploaded_as_artifact():
    uploads = [s for s in _steps() if str(s.get("uses", "")).startswith("actions/upload-artifact@")]
    assert uploads, "全文レポートのアーティファクト保存ステップが無い"
    paths = [(s.get("with") or {}).get("path", "") for s in uploads]
    assert any("pip-audit-report.md" in p for p in paths)


def test_issue_body_is_summarized_and_capped():
    script = _issue_script()
    assert "そのまま載せる" not in script
    assert "summarizeReport(raw)" in script
    match = re.search(r"const MAX_BODY = (\d+);", script)
    assert match, "本文上限 MAX_BODY が無い"
    # 省略注記を足しても GitHub の上限に収まる余裕があること
    assert int(match.group(1)) < ISSUE_BODY_LIMIT - 1000
    assert "body.length > MAX_BODY" in script


@pytest.mark.skipif(shutil.which("node") is None, reason="node が無い環境では JS を実行できない")
def test_summarize_report_stays_under_limit_for_huge_report(tmp_path):
    script = _issue_script()
    start = script.index("function summarizeReport")
    end = script.index("// Issue #366")
    function_js = textwrap.dedent(script[start:end]).rstrip()
    assert function_js.endswith("}")

    rows = ["Name | Version | ID | Fix Versions | Description", "--- | --- | --- | --- | ---"]
    rows += [
        f"pkg{i % 7} | 1.0 | PYSEC-2026-{i} | 1.1 | " + "長い説明文。" * 200
        for i in range(5000)
    ]
    report = tmp_path / "report.md"
    report.write_text("\n".join(rows), encoding="utf-8")

    harness = tmp_path / "harness.js"
    harness.write_text(
        "const fs = require('fs');\n"
        "const context = { runId: 123 };\n"
        "const runUrl = 'https://example.invalid/runs/123';\n"
        "const MAX_BODY = 60000;\n"
        + function_js
        + "\nconst out = summarizeReport(fs.readFileSync(process.argv[2], 'utf8'));\n"
        "console.log(JSON.stringify({ length: out.length, head: out.slice(0, 200) }));\n",
        encoding="utf-8",
    )
    result = subprocess.run(
        ["node", str(harness), str(report)], capture_output=True, text=True, timeout=60
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["length"] < ISSUE_BODY_LIMIT
    assert "検知: 5000件" in payload["head"]
    assert "長い説明文" not in payload["head"]
