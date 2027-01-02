/*
 * ガチャの機械とカプセルの絵。はぐるま(gear)・ぬいぐるみ(nui)・おみやげ(omiyage)の3つで共通に使う。動きは gacha.css。
 * 絵は同じフォルダの webp。本体(red / purple / pink / japan)・つまみ(dial-*)・ドームのガラス(glass)・カプセル(c-*)に分けてあり、ここで重ねる。
 * 座標は本体の画像(880x1168)のもの。絵が1枚でも読めないときは ready を false にして onfail を呼ぶので、各ページは前の簡単な絵に戻す。
 */
(() => {
    const DIR = new URL('.', document.currentScript.src).href;
    const SVG = 'viewBox="0 0 200 265.5" aria-hidden="true" style="overflow:visible"';
    // dome: ドームの中心と半径 / dial: つまみの中心と半径 / out: 取り出し口に出るカプセルの中心と半径 / r: 中の玉の半径
    // back・front: 玉の位置(ドームの中心から)。奥の段と手前の段
    const COIN = {
        dome: [440, 408, 248], dial: [357, 768, 83], out: [527, 858, 56], r: 45, balls: ['blue', 'red', 'gold', 'green', 'purple', 'orange'],
        back: [[55, -58], [126, -2], [0, 13], [-100, 20], [71, 69], [-171, 76], [171, 76], [-45, 91], [-116, 147], [116, 147], [26, 147]],
        front: [[-131, -40], [58, -24], [-32, -23], [186, -14], [-184, 33], [-95, 42], [82, 63], [-7, 64], [171, 75], [-147, 115], [117, 146], [27, 147], [-63, 147]],
    };
    const KINDS = {
        red: { ...COIN, dialArt: 'red' },
        purple: { ...COIN, dialArt: 'red' },
        pink: {
            dome: [441, 447, 287], dial: [325, 881, 99], out: [551, 912, 64], r: 56, balls: ['yellow', 'pink', 'sky', 'lavender', 'peach', 'mint'], dialArt: 'pink',
            back: [[2, -7], [-111, -6], [152, 29], [-205, 55], [-54, 90], [58, 90], [158, 141], [-148, 152], [64, 202], [-48, 202]],
            front: [[-147, -50], [147, -50], [0, -9], [-207, 44], [207, 44], [96, 49], [-96, 49], [0, 108], [-156, 144], [156, 144], [60, 202], [-60, 202]],
        },
        japan: {
            dome: [439, 440, 261], dial: [337, 785, 85], out: [543, 888, 62], r: 37, balls: ['navy', 'silver', 'gilt'], dialArt: 'japan',
            back: [[37, -50], [-37, -50], [80, 10], [156, 11], [-74, 14], [0, 14], [-117, 74], [43, 74], [117, 74], [193, 75], [-37, 78], [-154, 138], [6, 138], [-80, 138], [154, 138], [80, 138]],
            front: [[-113, -49], [156, 11], [-156, 11], [-74, 14], [0, 14], [117, 74], [-117, 74], [43, 74], [-193, 75], [-37, 78], [-80, 138], [-154, 138], [80, 138], [6, 138], [154, 138]],
        },
    };
    const img = (name, x, y, w, h, more = '') => `<image href="${DIR}${name}.webp" x="${x}" y="${y}" width="${w}" height="${h}" preserveAspectRatio="none" ${more}/>`;
    const disc = (name, [x, y, r]) => img(name, x - r, y - r, r * 2, r * 2);
    const shadow = (x, y, rx, ry) => `<ellipse cx="${x}" cy="${y}" rx="${rx}" ry="${ry}" fill="url(#gmSh)"/>`;
    const DEFS = '<defs><radialGradient id="gmSh"><stop offset="0" stop-color="#1c0f14" stop-opacity=".5"/><stop offset=".6" stop-color="#1c0f14" stop-opacity=".28"/><stop offset="1" stop-color="#1c0f14" stop-opacity="0"/></radialGradient>'
        + '<radialGradient id="gmGl"><stop offset="0" stop-color="#fff" stop-opacity=".5"/><stop offset=".55" stop-color="#fff" stop-opacity=".22"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient></defs>';

    const Gacha = {
        ready: true,
        onfail: null,
        /** 機械。cap を渡すと、取り出し口からカプセルが転がり出る。 */
        machine(kind, cap) {
            const k = KINDS[kind], [cx, cy, r] = k.dome;
            const ball = ([x, y], i, row) => `<g class="bl" style="animation-delay:${-(i * 7 % 10) * .045}s"><g transform="rotate(${(i * 53 + row * 31) % 70 - 35} ${cx + x} ${cy + y})">${disc('c-' + k.balls[(i * 5 + row * 2 + (i / k.balls.length | 0)) % k.balls.length], [cx + x, cy + y, k.r * 1.08])}</g></g>`;
            return `<svg ${SVG}>${DEFS}<g transform="scale(.22727)"><ellipse cx="440" cy="600" rx="560" ry="640" fill="url(#gmGl)"/>${shadow(440, 1098, 390, 46)}`
                + `<circle cx="${cx}" cy="${cy}" r="${r * .985}" fill="#eef5fb" opacity=".34"/>${k.back.map((p, i) => ball(p, i, 0)).join('')}${k.front.map((p, i) => ball(p, i, 1)).join('')}`
                + `${disc('glass', [cx, cy, r * 280 / 248])}<circle cx="${cx}" cy="${cy}" r="${r * .985}" fill="none" stroke="#fff" stroke-width="5" opacity=".4"/>`
                + `${img(kind, 0, 0, 880, 1168)}<g class="kn">${disc('dial-' + k.dialArt, k.dial)}</g></g>`
                + `${cap ? `<g class="dr"><g class="rl"><g transform="scale(.22727)">${disc('c-' + cap, k.out)}</g></g></g>` : ''}</svg>`;
        },
        /** 大きなカプセル。上(up)と下(lo)に分かれて開く。 */
        ball(cap) {
            const heart = KINDS.pink.balls.includes(cap), y = heart ? -1 : 4, sag = heart ? 11.5 : 15;
            const half = (cls, d) => `<clipPath id="gm-${cls}"><path d="${d}"/></clipPath><g class="${cls}"><g clip-path="url(#gm-${cls})">${img('c-' + cap, -80, -84, 160, 168)}</g></g>`;
            // 合わせ目の曲線。下の半分には、開いたときに見える内側を先に描く
            const seam = `M-81 ${y}A81 ${sag} 0 0 0 81 ${y}`;
            return `<svg viewBox="-110 -110 220 220" aria-hidden="true" style="overflow:visible">${DEFS}<g class="lo">${shadow(0, 84, 86, 13)}</g>`
                + `<g class="lo"><ellipse cx="0" cy="${y}" rx="78" ry="${sag}" fill="#cfc6bd"/><ellipse cx="0" cy="${y + 2}" rx="72" ry="${sag - 3}" fill="#8f8480"/></g>`
                + `${half('lo', seam + 'V90H-81Z')}${half('up', seam + 'V-90H-81Z')}</svg>`;
        },
        /** 使う絵を先に読む。 */
        load(...kinds) {
            const names = new Set(['glass']);
            for (const kind of kinds) for (const n of [kind, 'dial-' + KINDS[kind].dialArt, ...KINDS[kind].balls.map(b => 'c-' + b), ...(KINDS[kind].balls === COIN.balls ? ['c-rainbow'] : [])]) names.add(n);
            Gacha.keep = [...names].map(n => {
                const i = new Image();
                i.onerror = () => { if (Gacha.ready) { Gacha.ready = false; Gacha.onfail?.(); } };
                i.src = `${DIR}${n}.webp`;
                return i;
            });
        },
    };
    window.Gacha = Gacha;
})();
