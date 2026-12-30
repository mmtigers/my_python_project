// 遊びのアプリ(public/gear/index.html・public/nui/index.html)が localStorage に残す記録のうち、
// 入口のカードに出す「きょうの残り時間」だけを読む。書き込みはアプリ側だけが行う。
// キーの形(lib/playApp.ts)と d/ps/ex の意味は、各アプリの KEY・load() と揃えること。

/** その人が今日あと何秒遊べるか。記録が無い・読めない・前の日のものなら、まるごと残っている。 */
export function readGearSecondsLeft(saveKeyPrefix: string, userId: string, date: string, dailyLimitSeconds: number): number {
    try {
        const raw = window.localStorage.getItem(`${saveKeyPrefix}${userId}`);
        const save = raw ? JSON.parse(raw) : null;
        if (!save || typeof save.d !== 'string' || date > save.d) return dailyLimitSeconds;
        const played = Number(save.ps) || 0;
        const extended = Number(save.ex) || 0;
        return Math.max(0, dailyLimitSeconds + extended - played);
    } catch {
        return dailyLimitSeconds;
    }
}
