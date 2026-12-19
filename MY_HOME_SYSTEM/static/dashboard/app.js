// 全ページ共通: 表示テーマ(自動/暗い/明るい)の切り替えと、オフライン画面用のService Workerの登録。
// 保存済みテーマの適用そのものは、最初の描画より前に行う必要があるためページ側のインラインにある。
(function () {
    var KEY = "dashTheme";
    var ORDER = ["auto", "dark", "light"];
    var LABELS = { auto: "自動", dark: "暗い", light: "明るい" };
    // このスクリプトは defer で読まれるので、実行時に currentScript が取れる。
    var base = (document.currentScript && document.currentScript.dataset.base) || "/dashboard";

    function currentTheme() {
        var t = document.documentElement.getAttribute("data-theme");
        return t === "dark" || t === "light" ? t : "auto";
    }

    function applyTheme(theme) {
        if (theme === "auto") {
            document.documentElement.removeAttribute("data-theme");
        } else {
            document.documentElement.setAttribute("data-theme", theme);
        }
        try {
            if (theme === "auto") { window.localStorage.removeItem(KEY); } else { window.localStorage.setItem(KEY, theme); }
        } catch (e) {}
        var label = document.getElementById("themeToggleLabel");
        if (label) { label.textContent = LABELS[theme]; }
    }

    function init() {
        var button = document.getElementById("themeToggle");
        if (button) {
            applyTheme(currentTheme());
            button.addEventListener("click", function () {
                applyTheme(ORDER[(ORDER.indexOf(currentTheme()) + 1) % ORDER.length]);
            });
        }
        openTargetDetails();
        window.addEventListener("hashchange", openTargetDetails);
    }

    // 折りたたみ(<details>)の中の場所へ #id で飛んだときは、開いてから見せる。
    function openTargetDetails() {
        var id = window.location.hash ? window.location.hash.slice(1) : "";
        var target = id ? document.getElementById(id) : null;
        var opened = false;
        for (var node = target; node; node = node.parentElement) {
            if (node.tagName === "DETAILS" && !node.open) { node.open = true; opened = true; }
        }
        if (opened && target) { target.scrollIntoView(); }
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", init);
    } else {
        init();
    }

    // #1224: ホーム以外のカードのあるページ(<body data-auto-reload-sec>)は、表示から一定時間たって
    // 画面に戻ったら取り直す。スマホのホーム画面から開く(standalone)と、アプリを切り替えて戻っても
    // 何時間も前の見守りページがそのまま出ていたため。取れなければ古い表示であることを出す
    // (文言・見た目はホームの #status.stale と同じ)。入力・選択の途中のページは消さないよう取り直さない。
    var loadedAt = Date.now();
    var edited = false;
    var reloading = false;
    document.addEventListener("input", function () { edited = true; });
    document.addEventListener("change", function () { edited = true; });

    function showStale() {
        if (document.getElementById("pageStale")) { return; }
        var note = document.createElement("p");
        note.id = "pageStale";
        note.className = "alerts alerts-bad page-stale";
        note.setAttribute("role", "status");
        note.textContent = "⚠️ 更新できていません(表示は最後に取得できた内容です)";
        var head = document.querySelector("h1");
        if (head && head.parentNode) {
            head.parentNode.insertBefore(note, head.nextSibling);
        } else {
            document.body.insertBefore(note, document.body.firstChild);
        }
    }

    function reloadIfOld() {
        var sec = parseInt(document.body && document.body.getAttribute("data-auto-reload-sec"), 10);
        if (!sec || document.hidden || edited || reloading) { return; }
        if (Date.now() - loadedAt < sec * 1000) { return; }
        reloading = true;
        fetch(window.location.href, { credentials: "same-origin", cache: "no-store" })
            .then(function (res) {
                if (!res.ok) { throw new Error("status " + res.status); }
                window.location.reload();
            })
            .catch(function () {
                reloading = false;
                loadedAt = Date.now();  // 失敗が続いても、戻るたびに何度も問い合わせない
                showStale();
            });
    }

    document.addEventListener("visibilitychange", reloadIfOld);
    // 戻る操作でキャッシュ(bfcache)から表示されたときも、同じように古さを確かめる。
    window.addEventListener("pageshow", function (event) {
        if (event.persisted) { reloadIfOld(); }
    });

    // サーバーに繋がらないとき、ブラウザのエラー画面の代わりに案内を出す(sw.js)。
    if ("serviceWorker" in navigator) {
        navigator.serviceWorker.register(base + "/sw.js", { scope: base + "/" }).catch(function () {});
    }
})();
