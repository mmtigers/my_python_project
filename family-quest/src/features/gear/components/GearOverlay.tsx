import React, { useCallback, useEffect, useRef, useState } from 'react';
import { User } from '@/types';
import { useGearState } from '@/hooks/useGearState';

interface GearOverlayProps {
    user: User;
    onClose: () => void;
    // 遊んでいる途中で遊べる時間帯が終わったとき。
    onTimeUp: () => void;
}

const GEAR_URL = `${import.meta.env.BASE_URL}gear/index.html`;
// 歯車アプリから「ほぞんした」の返事が来ないときに、待たずに閉じるまでの時間。
const CLOSE_FALLBACK_MS = 1000;

const isGearMessage = (data: unknown, type: string): boolean =>
    typeof data === 'object' && data !== null &&
    (data as { gear?: unknown }).gear === 1 && (data as { t?: unknown }).t === type;

/**
 * 歯車アプリ(public/gear/index.html)を全画面の iframe で開く。
 * 設定は iframe の name で渡す。URLのクエリにすると Service Worker のプリキャッシュに
 * 一致せず、代わりにファミクエ本体の index.html が返ってしまうため使わない。
 */
const GearOverlay: React.FC<GearOverlayProps> = ({ user, onClose, onTimeUp }) => {
    const frameRef = useRef<HTMLIFrameElement>(null);
    const gear = useGearState(user.user_id);

    // 開いた時点の設定で固定する。遊んでいる途中で日付が変わっても iframe を作り直さない。
    const [frameName, setFrameName] = useState<string | null>(null);
    if (frameName === null && gear) {
        setFrameName(JSON.stringify({ u: user.user_id, day: gear.date, limit: gear.daily_limit_seconds }));
    }

    const canPlay = gear?.can_play ?? true;

    useEffect(() => {
        const handleMessage = (e: MessageEvent) => {
            if (e.origin !== window.location.origin || e.source !== frameRef.current?.contentWindow) return;
            if (isGearMessage(e.data, 'close')) onClose();
        };
        window.addEventListener('message', handleMessage);
        return () => window.removeEventListener('message', handleMessage);
    }, [onClose]);

    const requestClose = useCallback(() => {
        frameRef.current?.contentWindow?.postMessage({ gear: 1, t: 'save' }, window.location.origin);
        return window.setTimeout(onClose, CLOSE_FALLBACK_MS);
    }, [onClose]);

    useEffect(() => {
        if (canPlay) return;
        onTimeUp();
        const id = requestClose();
        return () => window.clearTimeout(id);
    }, [canPlay, onTimeUp, requestClose]);

    return (
        <div role="dialog" aria-modal="true" aria-label="はぐるまで あそぶ" className="fixed inset-0 z-50 bg-[#1f4fd1]">
            {frameName !== null && (
                <iframe
                    ref={frameRef}
                    title="ぐるぐるギア"
                    name={frameName}
                    src={GEAR_URL}
                    allow="autoplay"
                    className="block w-full h-full border-0"
                />
            )}
        </div>
    );
};

export default GearOverlay;
