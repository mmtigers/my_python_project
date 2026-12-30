// 新しい版が入ったときの自動の読み直し(main.tsx の controllerchange)を、途中で消えると困る操作のあいだだけ待たせる。
// 待たせないと、遊んでいる最中やガチャを引いた直後に画面が読み直され、勝手に閉じてしまう。

// 開きっぱなしの端末が古い版のまま残らないよう、待たせるのはこの時間まで(1日に遊べる時間より長くする)。
export const MAX_HOLD_MS = 30 * 60 * 1000;

let holdCount = 0;
let pendingReload: (() => void) | null = null;

/** 読み直しを頼む。待たせている操作が無ければすぐ、あれば終わってから読み直す。 */
export function requestReload(reload: () => void = () => window.location.reload()): void {
    if (holdCount === 0) reload();
    else pendingReload = reload;
}

/** 読み直しを待たせる。返り値を呼ぶと解除する(useEffect の後片付けにそのまま返せる)。 */
export function holdReload(): () => void {
    holdCount += 1;
    let released = false;
    const release = () => {
        if (released) return;
        released = true;
        window.clearTimeout(timer);
        holdCount -= 1;
        if (holdCount > 0 || !pendingReload) return;
        const reload = pendingReload;
        pendingReload = null;
        reload();
    };
    const timer = window.setTimeout(release, MAX_HOLD_MS);
    return release;
}
