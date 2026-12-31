// 「📲 アプリと通知」ページ: インストールのボタンと、この端末の通知のオン/オフ。
(function () {
    var base = (document.currentScript && document.currentScript.dataset.base) || "/dashboard";
    function byId(id) { return document.getElementById(id); }

    // --- インストール ---
    var installPrompt = null;
    var installButton = byId("installButton");
    function installed(text) {
        byId("installState").textContent = text;
        installButton.hidden = true;
    }
    if (window.matchMedia("(display-mode: standalone)").matches) {
        installed("✅ いまアプリとして開いています。");
    }
    window.addEventListener("beforeinstallprompt", function (event) {
        event.preventDefault();
        installPrompt = event;
        installButton.hidden = false;
    });
    window.addEventListener("appinstalled", function () { installed("✅ インストールしました。"); });
    installButton.addEventListener("click", function () {
        if (!installPrompt) { return; }
        installPrompt.prompt();
        installPrompt = null;
        installButton.hidden = true;
    });

    // --- 通知 ---
    var state = byId("pushState");
    var buttons = { on: byId("pushOn"), test: byId("pushTest"), off: byId("pushOff") };

    function show(text, on) {
        state.textContent = text;
        buttons.on.hidden = on !== false;
        buttons.test.hidden = on !== true;
        buttons.off.hidden = on !== true;
        Object.keys(buttons).forEach(function (k) { buttons[k].disabled = false; });
    }

    function post(path, body) {
        return fetch(base + "/push/" + path, {
            method: "POST",
            credentials: "same-origin",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
        }).then(function (res) {
            if (!res.ok) { throw new Error("status " + res.status); }
        });
    }

    function keyBytes(key) {
        var raw = atob(key.replace(/-/g, "+").replace(/_/g, "/"));
        return Uint8Array.from(raw, function (c) { return c.charCodeAt(0); });
    }

    function subscription() {
        return navigator.serviceWorker.ready.then(function (reg) { return reg.pushManager.getSubscription(); });
    }

    function refresh() {
        if (!("serviceWorker" in navigator) || !("PushManager" in window) || !("Notification" in window)) {
            show("このブラウザでは通知を使えません(https で開いた Chrome などで使えます)。", null);
            return;
        }
        if (Notification.permission === "denied") {
            show("通知がブロックされています。スマホの設定で、このアプリ(またはサイト)の通知を許可してください。", null);
            return;
        }
        subscription().then(function (sub) {
            if (!sub) { show("このスマホの通知はオフです。", false); return; }
            // サーバー側の登録が消えていても直るよう、開くたびに登録し直す。
            return post("subscribe", sub.toJSON()).then(function () {
                show("✅ このスマホの通知はオンです。", true);
            });
        }).catch(function () {
            show("通知の状態を確認できませんでした。画面を読み込み直してください。", null);
        });
    }

    function run(button, action, failed) {
        button.disabled = true;
        action().catch(function () {
            button.disabled = false;
            state.textContent = failed;
        });
    }

    buttons.on.addEventListener("click", function () {
        run(buttons.on, function () {
            return Notification.requestPermission().then(function (permission) {
                if (permission !== "granted") { refresh(); return; }
                return fetch(base + "/push/key", { credentials: "same-origin", cache: "no-store" })
                    .then(function (res) {
                        if (!res.ok) { throw new Error("status " + res.status); }
                        return res.json();
                    })
                    .then(function (data) {
                        return navigator.serviceWorker.ready.then(function (reg) {
                            return reg.pushManager.subscribe({
                                userVisibleOnly: true,
                                applicationServerKey: keyBytes(data.key),
                            });
                        });
                    })
                    .then(refresh);
            });
        }, "通知をオンにできませんでした。少し待ってから、もう一度お試しください。");
    });

    buttons.test.addEventListener("click", function () {
        run(buttons.test, function () {
            return subscription().then(function (sub) { return post("test", { endpoint: sub.endpoint }); })
                .then(function () {
                    buttons.test.disabled = false;
                    state.textContent = "テスト通知を送りました。";
                });
        }, "テスト通知を送れませんでした。一度オフにしてから、オンにし直してください。");
    });

    buttons.off.addEventListener("click", function () {
        run(buttons.off, function () {
            return subscription().then(function (sub) {
                if (!sub) { return; }
                return post("unsubscribe", { endpoint: sub.endpoint }).then(function () { return sub.unsubscribe(); });
            }).then(refresh);
        }, "通知をオフにできませんでした。もう一度お試しください。");
    });

    refresh();
})();
