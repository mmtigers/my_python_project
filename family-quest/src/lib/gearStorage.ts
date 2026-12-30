// 「はぐるまで あそぶ」(public/gear/index.html)が localStorage に残す記録のうち、
// 入口のカードに出す「きょうの残り時間」だけを読む。書き込みは歯車アプリ側だけが行う。
// キーの形と d/ps/ex の意味は public/gear/index.html の KEY・load() と揃えること。
const GEAR_SAVE_KEY_PREFIX = 'famiq-gear-v1-';

/** その人が今日あと何秒遊べるか。記録が無い・読めない・前の日のものなら、まるごと残っている。 */
export function readGearSecondsLeft(userId: string, date: string, dailyLimitSeconds: number): number {
    try {
        const raw = window.localStorage.getItem(`${GEAR_SAVE_KEY_PREFIX}${userId}`);
        const save = raw ? JSON.parse(raw) : null;
        if (!save || typeof save.d !== 'string' || date > save.d) return dailyLimitSeconds;
        const played = Number(save.ps) || 0;
        const extended = Number(save.ex) || 0;
        return Math.max(0, dailyLimitSeconds + extended - played);
    } catch {
        return dailyLimitSeconds;
    }
}
