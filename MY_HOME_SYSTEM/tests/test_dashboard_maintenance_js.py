# MY_HOME_SYSTEM/tests/test_dashboard_maintenance_js.py
"""`static/dashboard/maintenance.js` の「システム再起動」の結果表示を、node で実際に動かして確かめる。

サーバーが応答して断った(再起動コマンドの失敗で500など)ときに、「落ちて戻ってきた」と
取り違えて「✅ 再起動が完了しました」と出していた(2027-01-02 総点検)。DOM と fetch は
最小限の作り物に置き換える。node が無い環境ではスキップする(CI には入っている)。
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from services import dashboard_page_service as dps

_SCRIPT = Path(dps._STATIC_DIR) / "maintenance.js"

_HARNESS = r"""
// usage: node restart_harness.js <maintenance.js> <status> <detail>
const fs = require("fs");
const [src, status, detail] = process.argv.slice(2);
const els = {};
function el(id) { return els[id] || (els[id] = { id, textContent: "", disabled: false, checked: true, className: "", classList: { add() {} }, appendChild() {}, setAttribute() {} }); }
const KNOWN = ["restartResult", "restartBtn", "restartConfirm"];
global.document = { getElementById: (id) => (KNOWN.includes(id) ? el(id) : null), createElement: () => el("tmp" + Math.random()), body: { appendChild() {} }, addEventListener() {} };
let polls = 0;
global.fetch = function (url) {
  if (url.indexOf("/api/system/deploy/status") >= 0) { polls += 1; return Promise.resolve({ ok: true, json: () => Promise.resolve({}) }); }
  return Promise.resolve({ ok: Number(status) < 400, status: Number(status), json: () => Promise.resolve({ detail }) });
};
var __n = 0; global.setTimeout = function (fn) { if (++__n < 5) { Promise.resolve().then(fn); } };
eval(fs.readFileSync(src, "utf8"));
dashboardRestart(false);
new Promise(r => setImmediate(r)).then(() => new Promise(r => setImmediate(r))).then(() => new Promise(r => setImmediate(r))).then(() => {
  process.stdout.write(JSON.stringify({ text: el("restartResult").textContent, polls, disabled: el("restartBtn").disabled }));
});
"""

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node が無い環境ではスキップする")


def _run(tmp_path, status, detail):
    harness = tmp_path / "harness.js"
    harness.write_text(_HARNESS, encoding="utf-8")
    result = subprocess.run(
        ["node", str(harness), str(_SCRIPT), str(status), detail], capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_server_refusal_is_shown_as_failure_not_completion(tmp_path):
    out = _run(tmp_path, 500, "systemctl failed")
    assert out["text"] == "❌ 再起動できませんでした: systemctl failed"
    assert out["polls"] == 0  # 戻りを待たない
    assert out["disabled"] is False  # もう一度押せる


def test_accepted_restart_waits_for_the_server_to_go_down(tmp_path):
    out = _run(tmp_path, 200, "")
    assert "完了" not in out["text"]  # 一度も止まっていないので完了とは言わない
    assert out["polls"] > 0
