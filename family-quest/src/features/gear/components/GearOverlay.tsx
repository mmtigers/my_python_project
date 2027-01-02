import React, { useCallback, useEffect, useRef, useState } from 'react';
import { User } from '@/types';
import { useQueryClient } from '@tanstack/react-query';
import { apiClient } from '@/lib/apiClient';
import { useGearState } from '@/hooks/useGearState';
import { getPlayApp } from '@/lib/playApp';
import { holdReload } from '@/lib/updateReload';

interface GearOverlayProps {
    user: User;
    // 今のメダルの枚数。user は開いた時点のもので、引いている間に変わるため別に受け取る。
    medalCount: number;
    onClose: () => void;
    // 引き終わった画面で「もう1かい」を押したとき。確認は呼び出し側が出す。
    onUseMedal: (user: User) => void;
    // 中身が開けなかったとき。
    onLoadError: () => void;
    // 遊んでいる途中で遊べなくなったとき(すごろくのチェックを外した・日付が変わった)。
    onTimeUp: () => void;
}

// 歯車アプリから「ほぞんした」の返事が来ないときに、待たずに閉じるまでの時間。
const CLOSE_FALLBACK_MS = 1000;

// 中身の読み込みを待つ時間。通信が返ってこないと、読み込み中の画面のまま止まるため。
const LOAD_TIMEOUT_MS = 15 * 1000;

// 同じファイルを Service Worker のスコープ(/quest/)の外で配るパス(unified_server.py の /quest_static)。
const DIRECT_BASE_URL = '/quest_static/';

const isGearMessage = (data: unknown, type: string): boolean =>
    typeof data === 'object' && data !== null &&
    (data as { gear?: unknown }).gear === 1 && (data as { t?: unknown }).t === type;

/**
 * 遊びのアプリ(歯車は public/gear/、ぬいぐるみは public/nui/)を全画面の iframe で開く。
 * 設定は iframe の name で渡す。URLのクエリにすると Service Worker のプリキャッシュに
 * 一致せず、代わりにファミクエ本体の index.html が返ってしまうため使わない。
 */
const GearOverlay: React.FC<GearOverlayProps> = ({ user, medalCount, onClose, onUseMedal, onLoadError, onTimeUp }) => {
    const frameRef = useRef<HTMLIFrameElement>(null);
    const gear = useGearState(user.user_id);
    const app = getPlayApp(user);
    // 普段のURLで開けなかったときに、代わりに開く直接のURL(nullなら普段のURL)。
    const [directSrc, setDirectSrc] = useState<string | null>(null);

    // 開いた時点の設定で固定する。遊んでいる途中で日付が変わっても iframe を作り直さない。
    const [frame, setFrame] = useState<{ name: string; canPlay: boolean } | null>(null);
    if (frame === null && gear) {
        setFrame({
            name: JSON.stringify({
                u: user.user_id, day: gear.date, limit: gear.daily_limit_seconds, play: gear.can_play,
                // 遊べる終わりの時刻(ミリ秒)。遊びの中の残り時間も、ここまでにする。無ければ null。
                end: gear.playEndsAt,
                sp: { left: gear.special_draws_left, owned: gear.special_kinds },
            }),
            canPlay: gear.can_play,
        });
    }

    // 遊べない時間にとくべつガチャだけ引きに来たときは、時間切れで閉じない。
    const isTimeUp = frame?.canPlay === true && gear?.can_play === false;

    const queryClient = useQueryClient();
    const userId = user.user_id;
    const drawSpecial = useCallback(async () => {
        const kind = await apiClient.drawSpecialGear(userId).catch(() => null);
        frameRef.current?.contentWindow?.postMessage({ gear: 1, t: 'drawn', k: kind }, window.location.origin);
        queryClient.invalidateQueries({ queryKey: ['gearState', userId] });
    }, [queryClient, userId]);

    useEffect(() => {
        const handleMessage = (e: MessageEvent) => {
            if (e.origin !== window.location.origin || e.source !== frameRef.current?.contentWindow) return;
            if (isGearMessage(e.data, 'close')) onClose();
            if (isGearMessage(e.data, 'draw')) void drawSpecial();
            if (isGearMessage(e.data, 'medal')) onUseMedal(user);
        };
        window.addEventListener('message', handleMessage);
        return () => window.removeEventListener('message', handleMessage);
    }, [onClose, onUseMedal, user, drawSpecial]);

    // 更新前の Service Worker が残っていると、遊びの代わりにファミクエ本体が返る。入れ替わるまで何度押しても
    // 開かないので、一度だけ Service Worker を通さずサーバーから直接開き直す(どの遊びも、もどるボタンの id は bk)。
    // それでも開けないとき(通信できないなど)は閉じる。
    const handleOpenFailed = useCallback(() => {
        if (directSrc === null) {
            // クエリは、ブラウザに残った古いファイルを使わせないため。
            setDirectSrc(`${DIRECT_BASE_URL}${app.path}?t=${Date.now()}`);
            return;
        }
        onLoadError();
        onClose();
    }, [directSrc, app.path, onLoadError, onClose]);

    const [isLoaded, setIsLoaded] = useState(false);
    const handleLoad = () => {
        if (frameRef.current?.contentDocument?.getElementById('bk')) setIsLoaded(true);
        else handleOpenFailed();
    };

    // 引ける分を全部引き終わって、メダルでもう1回引けるか。遊びの中の「もう1かい」は、これに合わせて出し消しする。
    // medal_draws_left_today は、全部そろった人は null、古いサーバーでは undefined で、どちらも使えない。
    const canUseMedal = gear?.special_draws_left === 0 && !!gear.medal_draws_left_today && medalCount > 0;
    useEffect(() => {
        if (!isLoaded) return;
        frameRef.current?.contentWindow?.postMessage({ gear: 1, t: 'medal', on: canUseMedal }, window.location.origin);
    }, [isLoaded, canUseMedal]);

    useEffect(() => {
        if (isLoaded) return;
        const id = window.setTimeout(handleOpenFailed, LOAD_TIMEOUT_MS);
        return () => window.clearTimeout(id);
    }, [isLoaded, handleOpenFailed]);

    // 遊んでいる途中で新しい版が入っても、閉じるまで読み直さない。
    useEffect(() => holdReload(), []);

    const requestClose = useCallback(() => {
        frameRef.current?.contentWindow?.postMessage({ gear: 1, t: 'save' }, window.location.origin);
        return window.setTimeout(onClose, CLOSE_FALLBACK_MS);
    }, [onClose]);

    useEffect(() => {
        if (!isTimeUp) return;
        onTimeUp();
        const id = requestClose();
        return () => window.clearTimeout(id);
    }, [isTimeUp, onTimeUp, requestClose]);

    return (
        <div role="dialog" aria-modal="true" aria-label={app.title} className="fixed inset-0 z-50 bg-[#1f4fd1]">
            {/* #1293: 中身が開くまで「もどる」が無かった。開いた後は中身の「もどる」に任せて消す。 */}
            {!isLoaded && (
                <div role="status" className="absolute inset-0 z-10 flex flex-col items-center justify-center gap-4 text-white">
                    <button
                        type="button"
                        onClick={onClose}
                        className="absolute top-2 left-3 min-h-[48px] px-4 rounded-full bg-white text-blue-900 font-bold"
                    >
                        ‹ もどる
                    </button>
                    <div aria-hidden="true" className="w-14 h-14 rounded-full border-[6px] border-white/30 border-t-white animate-spin" />
                    <p className="text-2xl font-bold">よみこみちゅう</p>
                </div>
            )}
            {frame !== null && (
                <iframe
                    // src だけ替えると端末の「戻る」の履歴が増えるので、作り直す。
                    key={directSrc ?? 'default'}
                    ref={frameRef}
                    title={app.title}
                    name={frame.name}
                    src={directSrc ?? `${import.meta.env.BASE_URL}${app.path}`}
                    allow="autoplay"
                    onLoad={handleLoad}
                    className="block w-full h-full border-0"
                />
            )}
        </div>
    );
};

export default GearOverlay;
