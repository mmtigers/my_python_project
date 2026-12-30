import React from 'react';
import { User } from '@/types';
import { useGearState } from '@/hooks/useGearState';
import { readGearSecondsLeft } from '@/lib/gearStorage';
import { getPlayApp } from '@/lib/playApp';
import { getPicturesBeforePlay } from '@/lib/pictureUi';
import { RoutineFlowState } from '@/lib/routineDataSchema';
import { speak } from '@/lib/speech';
import StepArt from '@/features/routine/components/StepArt';

interface PlushLauncherProps {
    user: User;
    onOpen: (user: User) => void;
    pmFlow: RoutineFlowState | undefined;
    // 横画面の4人パネル用に小さく表示する。
    compact?: boolean;
}

/** 「ぬいぐるみの おへや」の入口。GearLauncher の、文字が読めない子用。遊べる条件は同じ。 */
const PlushLauncher: React.FC<PlushLauncherProps> = ({ user, onOpen, pmFlow, compact }) => {
    const gear = useGearState(user.user_id);
    if (!gear) return null;

    const hasDraw = gear.special_draws_left > 0;
    const hasTime = readGearSecondsLeft(getPlayApp(user).saveKeyPrefix, user.user_id, gear.date, gear.daily_limit_seconds) > 0;
    const canOpen = hasDraw || gear.can_play;
    const isBright = hasDraw || (gear.can_play && hasTime);

    let message: string;
    if (hasDraw) message = 'ガチャが ひけるよ';
    else if (!gear.can_play) message = 'おわったら あそべるよ';
    else message = hasTime ? 'ぬいぐるみと あそぶ' : 'つづきは また あした';

    const handleTap = () => {
        if (canOpen) onOpen(user);
        // 押しても何も起きないと、壊れたのか分からない。声で理由を伝える。
        else speak('えの ところが おわったら あそべるよ');
    };

    return (
        <button
            type="button"
            aria-disabled={!canOpen}
            aria-label={canOpen ? message : 'ぬいぐるみは まだ'}
            onClick={handleTap}
            className={`w-full flex items-center justify-center rounded-3xl border-4 transition-transform ${compact ? 'gap-2 p-2 min-h-[72px]' : 'gap-4 p-3 min-h-[112px]'} ${isBright
                ? 'bg-pink-500 border-pink-200 text-white active:scale-[0.98]'
                : 'bg-gray-800 border-gray-600 text-gray-300'}`}
        >
            {!canOpen && (
                <>
                    <span className="flex flex-wrap justify-end gap-1.5">
                        {getPicturesBeforePlay(pmFlow).map(({ art }) => (
                            <span key={art} className={`overflow-hidden rounded-xl ${compact ? 'h-9 w-9' : 'h-16 w-16'}`}><StepArt name={art} /></span>
                        ))}
                    </span>
                    <span aria-hidden="true" className={`font-bold text-yellow-300 ${compact ? 'text-xl' : 'text-4xl'}`}>➜</span>
                </>
            )}
            <span className="flex shrink-0 flex-col items-center gap-1">
                <span
                    aria-hidden="true"
                    className={`leading-tight ${compact ? 'text-4xl' : 'text-6xl'} ${isBright ? 'animate-pulse motion-reduce:animate-none' : 'opacity-60'}`}
                >
                    {hasDraw ? '🎁' : '🧸'}
                </span>
                <span className="text-xs font-bold">{message}</span>
            </span>
        </button>
    );
};

export default PlushLauncher;
