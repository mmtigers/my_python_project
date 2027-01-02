// わが家の研究所(/dashboard/lab): 問い・実験・結果・速報づくりのフォームを /api/lab/... へ送る。
// 送れたらページを読み直して、新しい記録を出す。失敗したら、そのフォームの下に理由を出す。
(function () {
    var page = document.querySelector(".lab-page");
    if (!page) { return; }
    var api = page.dataset.api || "/api/lab";

    function value(form, name) {
        var field = form.elements[name];
        return field ? field.value.trim() : "";
    }

    function request(form) {
        var kind = form.dataset.labForm;
        if (kind === "question") {
            return ["/questions", { question: value(form, "question"), asked_by: value(form, "asked_by") }];
        }
        if (kind === "close") {
            return ["/questions/" + form.dataset.questionId + "/close", {}];
        }
        if (kind === "experiment") {
            return ["/experiments", {
                question_id: Number(form.dataset.questionId),
                hypothesis: value(form, "hypothesis"),
                method: value(form, "method"),
                analysis: value(form, "analysis") || null,
            }];
        }
        if (kind === "result") {
            return ["/experiments/" + form.dataset.experimentId + "/result", {
                result: value(form, "result"), outcome: value(form, "outcome"),
            }];
        }
        if (kind === "report") {
            return ["/reports", { week: form.dataset.week }];
        }
        return null;
    }

    function showError(form, text) {
        var box = form.querySelector(".lab-error");
        if (!box) { window.alert(text); return; }
        box.textContent = text;
        box.hidden = false;
    }

    page.addEventListener("submit", function (event) {
        var form = event.target;
        var req = request(form);
        if (!req) { return; }
        event.preventDefault();
        var button = form.querySelector("button[type=submit]");
        if (button) { button.disabled = true; }
        fetch(api + req[0], {
            method: "POST",
            credentials: "same-origin",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(req[1]),
        }).then(function (res) {
            if (res.ok) { window.location.reload(); return null; }
            return res.json().catch(function () { return {}; }).then(function (data) {
                var detail = data && data.detail;
                showError(form, typeof detail === "string" ? detail : "送れませんでした。入力を確かめてください。");
            });
        }).catch(function () {
            showError(form, "送れませんでした。通信を確かめて、もう一度押してください。");
        }).then(function () {
            if (button) { button.disabled = false; }
        });
    });
})();
