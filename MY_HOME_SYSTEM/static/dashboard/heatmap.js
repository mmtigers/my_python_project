// #1231: くらしのヒートマップ。マスをタップ(クリック)すると、その日時と値をヒートマップの上の1行
// (.climate-readout)に出す。以前はマスの title にしか値が無く、スマホ・タブレットでは確かめられなかった。
// マスは data-tip に「12/3 14時台: 21.3℃」の形で値を持つ(サーバー側の _heat_cell)。
(function () {
    function show(cell) {
        var box = cell.closest(".climate");
        var out = box ? box.querySelector(".climate-readout") : null;
        if (!out) { return; }
        var picked = box.querySelector(".climate-cell.is-picked");
        if (picked) { picked.classList.remove("is-picked"); }
        cell.classList.add("is-picked");
        out.textContent = cell.getAttribute("data-tip");
    }

    document.addEventListener("click", function (event) {
        var target = event.target;
        var cell = target && target.closest ? target.closest(".climate-cell[data-tip]") : null;
        if (cell) { show(cell); }
    });
})();
