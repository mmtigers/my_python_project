import React from 'react';
import { User } from '@/types';
import { useGearState } from '@/hooks/useGearState';
import { readGearSecondsLeft } from '@/lib/gearStorage';
import { getPlayApp } from '@/lib/playApp';

interface PlushLauncherProps {
    user: User;
    onOpen: (user: User) => void;
    // 横画面の4人パネル用に小さく表示する。
    compact?: boolean;
}

/** 「ぬいぐるみの おへや」の入口。GearLauncher の、文字が読めない子用。遊べる条件は同じ。
 * まだ遊べないときは、何のことか伝わりにくいので出さない(要件確認済み、2026-12-30)。 */
const PlushLauncher: React.FC<PlushLauncherProps> = ({ user, onOpen, compact }) => {
    const gear = useGearState(user.user_id);
    const hasDraw = !!gear && gear.special_draws_left > 0;
    if (!gear || !(hasDraw || gear.can_play)) return null;

    const hasTime = readGearSecondsLeft(getPlayApp(user).saveKeyPrefix, user.user_id, gear.date, gear.daily_limit_seconds) > 0;
    const isBright = hasDraw || hasTime;

    let message: string;
    if (hasDraw) message = 'ガチャが ひけるよ';
    else message = hasTime ? 'ぬいぐるみと あそぶ' : 'つづきは また あした';

    return (
        <button
            type="button"
            aria-label={message}
            onClick={() => onOpen(user)}
            className={`w-full flex items-center justify-center rounded-3xl border-4 transition-transform ${compact ? 'gap-2 p-2 min-h-[72px]' : 'gap-4 p-3 min-h-[112px]'} ${isBright
                ? 'bg-pink-500 border-pink-200 text-white active:scale-[0.98]'
                : 'bg-gray-800 border-gray-600 text-gray-300'}`}
        >
            <span className="flex shrink-0 flex-col items-center gap-1">
                <span
                    aria-hidden="true"
                    className={`leading-tight ${compact ? 'text-4xl' : 'text-6xl'} ${isBright ? 'play-motion animate-pulse motion-reduce:animate-none' : 'opacity-60'}`}
                >
                    {hasDraw ? '🎁' : '🧸'}
                </span>
                <span className="text-xs font-bold">{message}</span>
            </span>
        </button>
    );
};

export default PlushLauncher;
