// 再起動は、送信して終わりにせず「止まった → 戻ってきた」まで見届けて結果を出す。
// 一度も止まらないまま時間が過ぎた場合は、完了とは言わず確認を促す。
var RESTART_POLL_MS = 4000;
var RESTART_MAX_POLLS = 75; // 約5分
function restartPoll(box, sawDown, count) {
    fetch("/api/system/deploy/status", { credentials: "same-origin", cache: "no-store" })
        .then(function (res) { if (!res.ok) { throw new Error("HTTP " + res.status); } return true; })
        .catch(function () { return false; })
        .then(function (up) {
            if (up && sawDown) {
                box.textContent = "✅ 再起動が完了しました。ページを再読み込みすると新しい画面になります。";
                dashboardToast("✅ 再起動が完了しました", true);
                return;
            }
            if (count >= RESTART_MAX_POLLS) {
                box.textContent = sawDown
                    ? "❌ サーバーが長時間応答しません。実機の状態を確認してください。"
                    : "再起動を確認できませんでした。しばらくしてからページを再読み込みしてください。";
                return;
            }
            box.textContent = (sawDown || !up)
                ? "サーバーを再起動しています。しばらくお待ちください..."
                : "再起動を待っています...";
            setTimeout(function () { restartPoll(box, sawDown || !up, count + 1); }, RESTART_POLL_MS);
        });
}
// #1143: 起動直後(120秒以内)や「最新に更新して再起動」の実行中は、サーバーが 409 で断る。
// これは「サーバーが落ちた」ではないので、戻りを待たずに理由を出す。起動直後の拒否だけは
// 「待たずに再起動」(force)で明示的に回避できる。
function restartShowRejected(box, btn, detail) {
    box.textContent = "⚠️ " + (detail.message || "今は再起動できません");
    btn.disabled = !document.getElementById("restartConfirm").checked;
    if (!detail.can_force) { return; }
    var force = document.createElement("button");
    force.type = "button";
    force.className = "danger";
    force.textContent = "待たずに再起動";
    force.onclick = function () { dashboardRestart(true); };
    box.appendChild(document.createElement("br"));
    box.appendChild(force);
}
function dashboardRestart(force) {
    var box = document.getElementById("restartResult");
    var btn = document.getElementById("restartBtn");
    btn.disabled = true;
    box.textContent = "再起動コマンドを送信しています...";
    var url = force === true ? "/api/system/restart?force=true" : "/api/system/restart";
    fetch(url, { method: "POST", credentials: "same-origin" })
        .then(function (res) { return res.json().then(function (d) { return { ok: res.ok, status: res.status, data: d }; }); })
        .then(function (r) {
            if (r.status === 409 && r.data.detail && typeof r.data.detail === "object") {
                restartShowRejected(box, btn, r.data.detail);
                return;
            }
            if (!r.ok) {
                // サーバーが応答して断った(再起動コマンドの失敗など)。落ちてはいないので戻りを待たない。
                var err = new Error(r.data.detail || "開始できませんでした");
                err.fromServer = true;
                throw err;
            }
            box.textContent = r.data.message || "再起動を開始しました";
            setTimeout(function () { restartPoll(box, false, 0); }, RESTART_POLL_MS);
        })
        .catch(function (e) {
            if (e && e.fromServer) {
                box.textContent = "❌ 再起動できませんでした: " + e.message;
                dashboardToast("❌ 再起動できませんでした", false);
                btn.disabled = !document.getElementById("restartConfirm").checked;
                return;
            }
            // 送信直後にサーバーが落ちて応答を受け取れないこともある(その場合も戻りを待つ)。
            box.textContent = "サーバーを再起動しています。しばらくお待ちください...";
            setTimeout(function () { restartPoll(box, true, 0); }, RESTART_POLL_MS);
        });
}

var backupPollTimer = null;
function dashboardToast(text, ok) {
    var el = document.createElement("div");
    el.className = "dashboard-toast " + (ok ? "ok" : "ng");
    el.setAttribute("role", "alert");
    el.textContent = text;
    document.body.appendChild(el);
    setTimeout(function () { el.classList.add("hide"); }, 5000);
    setTimeout(function () { if (el.parentNode) { el.parentNode.removeChild(el); } }, 5600);
}
function backupFormatTime(iso) {
    var m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(iso || "");
    return m ? (m[2] + "/" + m[3] + " " + m[4] + ":" + m[5]) : "";
}
function backupSetBusy(busy) {
    var btn = document.getElementById("backupBtn");
    btn.disabled = busy;
    btn.textContent = busy ? "⏳ バックアップ中..." : "📦 今すぐバックアップ";
}
function backupShowLatest(info) {
    var box = document.getElementById("backupLatest");
    if (!info) { box.textContent = "最新のバックアップ: 見つかりません"; return; }
    box.textContent = "最新のバックアップ: " + backupFormatTime(info.created_at) + " (" + info.size_mb + "MB)";
}
function backupFetchStatus() {
    return fetch("/api/system/backup/status", { credentials: "same-origin" })
        .then(function (res) { if (!res.ok) { throw new Error("HTTP " + res.status); } return res.json(); });
}
function backupPoll(runId) {
    backupFetchStatus().then(function (st) {
        backupShowLatest(st.latest_backup);
        if (st.running) { backupPollTimer = setTimeout(function () { backupPoll(runId); }, 2000); return; }
        backupSetBusy(false);
        var box = document.getElementById("backupResult");
        var last = st.last_result;
        if (last && (runId === null || last.run_id === runId)) {
            var ok = last.success;
            var text = ok ? "✅ バックアップが完了しました (" + last.size_mb + "MB)" : "❌ バックアップに失敗しました: " + last.message;
            box.textContent = text;
            dashboardToast(text, ok);
        } else {
            box.textContent = "";
        }
    }).catch(function (e) {
        // 一時的な通信エラーでは諦めず、少し待って再確認する(結果はサーバー側に残る)。
        backupPollTimer = setTimeout(function () { backupPoll(runId); }, 4000);
    });
}
function dashboardBackup() {
    var box = document.getElementById("backupResult");
    backupSetBusy(true);
    box.textContent = "バックアップを開始しています...";
    fetch("/api/system/backup", { method: "POST", credentials: "same-origin" })
        .then(function (res) { return res.json().then(function (d) { return { ok: res.ok, data: d }; }); })
        .then(function (r) {
            if (!r.ok) { throw new Error(r.data.detail || "開始できませんでした"); }
            box.textContent = "バックアップ中です。完了までお待ちください...";
            backupPoll(r.data.run_id);
        })
        .catch(function (e) {
            backupSetBusy(false);
            box.textContent = "❌ " + e.message;
            dashboardToast("❌ バックアップを開始できませんでした: " + e.message, false);
        });
}
var deployFailCount = 0;
function deploySetBusy(busy) {
    var btn = document.getElementById("deployBtn");
    var chk = document.getElementById("deployConfirm");
    if (busy) {
        btn.disabled = true;
        btn.textContent = "⏳ 更新中...";
    } else {
        btn.textContent = "⬇️ 最新に更新して再起動";
        btn.disabled = !chk.checked;
    }
}
function deployPoll(runId) {
    var box = document.getElementById("deployResult");
    fetch("/api/system/deploy/status", { credentials: "same-origin" })
        .then(function (res) { if (!res.ok) { throw new Error("HTTP " + res.status); } return res.json(); })
        .then(function (st) {
            deployFailCount = 0;
            if (st.running) {
                box.textContent = "更新中です。完了までお待ちください...";
                setTimeout(function () { deployPoll(runId); }, 3000);
                return;
            }
            deploySetBusy(false);
            var last = st.last_result;
            if (last && (runId === null || last.run_id === runId)) {
                var text = (last.success ? "✅ " : "❌ ") + last.message;
                // Issue #1158: 再起動の後、カメラ監視・Scheduler が動き出したかの確認結果
                var check = last.post_check;
                var checkText = check ? " " + (check.state === "ng" ? "⚠️ " : "") + check.text : "";
                box.textContent = (last.success ? text + " ページを再読み込みすると新しい画面になります。" : text) + checkText;
                if (!check || check.state !== "pending") {
                    dashboardToast(text + checkText, last.success && !(check && check.state === "ng"));
                }
                if (check && check.state === "pending") {
                    setTimeout(function () { deployPoll(runId); }, 10000);
                }
            } else {
                box.textContent = "";
            }
        })
        .catch(function () {
            // 再起動中はサーバーが応答しない。諦めず待つ(結果は状態ファイルに残る)。
            deployFailCount += 1;
            if (deployFailCount > 200) {
                deploySetBusy(false);
                box.textContent = "❌ サーバーが長時間応答しません。実機の状態を確認してください。";
                return;
            }
            box.textContent = "サーバーを再起動しています。しばらくお待ちください...";
            setTimeout(function () { deployPoll(runId); }, 4000);
        });
}
function dashboardDeploy() {
    var box = document.getElementById("deployResult");
    deploySetBusy(true);
    box.textContent = "更新を開始しています...";
    fetch("/api/system/deploy", { method: "POST", credentials: "same-origin" })
        .then(function (res) { return res.json().then(function (d) { return { ok: res.ok, data: d }; }); })
        .then(function (r) {
            if (!r.ok) { throw new Error(r.data.detail || "開始できませんでした"); }
            box.textContent = "更新中です。完了までお待ちください...";
            deployPoll(r.data.run_id);
        })
        .catch(function (e) {
            deploySetBusy(false);
            box.textContent = "❌ " + e.message;
            dashboardToast("❌ 更新を開始できませんでした: " + e.message, false);
        });
}
document.addEventListener("DOMContentLoaded", function () {
    // バックアップ(システムの「📦 バックアップ」画面)と更新・再起動(「🛠️ 管理者向け」画面)は
    // 別の画面にあるので、その画面にあるボタンの分だけ状態を取りに行く。
    if (document.getElementById("deployBtn")) {
        // 更新の実行中にページを開き直した場合は、結果を待つ表示に戻す。
        fetch("/api/system/deploy/status", { credentials: "same-origin" })
            .then(function (res) { return res.ok ? res.json() : null; })
            .then(function (st) { if (st && st.running) { deploySetBusy(true); deployPoll(null); } })
            .catch(function () {});
    }
    if (!document.getElementById("backupBtn")) { return; }
    // ページを開いた時点で実行中なら、スピナー表示に戻して結果を待つ。
    backupFetchStatus().then(function (st) {
        backupShowLatest(st.latest_backup);
        if (st.running) { backupSetBusy(true); backupPoll(null); }
    }).catch(function () {
        document.getElementById("backupLatest").textContent = "最新のバックアップ: 取得できませんでした";
    });
});

// #1237: ログのダウンロード。1つも選んでいない・合計が上限を超えたときはボタンを押せなくし、
// 選んだ合計と理由を出す(以前は押した後に400/413のエラー画面になるまで分からなかった)。
// 見積もり(data-bytes)と上限(data-max-bytes)はサーバーの判定と同じ値。
function logDownloadUpdate() {
    var form = document.getElementById("logDownloadForm");
    var btn = document.getElementById("logDownloadBtn");
    var out = document.getElementById("logDownloadTotal");
    if (!form || !btn || !out) { return; }
    var max = parseInt(form.getAttribute("data-max-bytes"), 10) || 0;
    var total = 0;
    var count = 0;
    var boxes = form.querySelectorAll('input[name="group"]');
    for (var i = 0; i < boxes.length; i++) {
        if (boxes[i].checked) {
            count += 1;
            total += parseInt(boxes[i].getAttribute("data-bytes"), 10) || 0;
        }
    }
    // 0.1MB未満を「0.0MB」と出すと、何も選んでいないように読めるため「0.1MB未満」にする。
    var mb = function (bytes) {
        if (bytes > 0 && bytes < 104858) { return "0.1MB未満"; }
        return (bytes / 1048576).toFixed(1) + "MB";
    };
    if (count === 0) {
        btn.disabled = true;
        out.textContent = "ダウンロードするログを選んでください(合計の上限 " + mb(max) + ")";
    } else if (max && total > max) {
        btn.disabled = true;
        out.textContent = "⚠️ 選んだ合計 " + mb(total) + " が上限 " + mb(max) + " を超えています。選択を減らしてください";
    } else {
        btn.disabled = false;
        out.textContent = count + "件・合計 " + mb(total) + "(上限 " + mb(max) + ")";
    }
}
(function () {
    function init() {
        var form = document.getElementById("logDownloadForm");
        if (!form) { return; }
        form.addEventListener("change", logDownloadUpdate);
        logDownloadUpdate();
    }
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", init);
    } else {
        init();
    }
})();
