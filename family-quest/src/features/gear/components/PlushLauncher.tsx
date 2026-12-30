import React from 'react';
import { User } from '@/types';
import { useGearState } from '@/hooks/useGearState';
import { readGearSecondsLeft } from '@/lib/gearStorage';
import { getPlayApp } from '@/lib/playApp';
import { getPicturesBeforePlay } from '@/lib/pictureUi';
import { RoutineFlowState } from '@/lib/routineDataSchema';
import { speak } from '@/lib/speech';
import StepPictureIcon from '@/features/routine/components/StepPictureIcon';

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
    else if (!gear.can_play) message = 'が おわったら';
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
            className={`w-full flex items-center justify-center rounded-3xl border-4 transition-transform ${compact ? 'gap-2 p-2 min-h-[72px]' : 'gap-4 p-4 min-h-[112px]'} ${isBright
                ? 'bg-pink-500 border-pink-200 text-white active:scale-[0.98]'
                : 'bg-gray-800 border-gray-600 text-gray-300'}`}
        >
            <span
                aria-hidden="true"
                className={`leading-none ${compact ? 'text-5xl' : 'text-7xl'} ${isBright ? 'animate-pulse motion-reduce:animate-none' : 'opacity-50 grayscale'}`}
            >
                {hasDraw ? '🎁' : '🧸'}
            </span>
            <span className="flex flex-col items-start gap-1">
                {!canOpen && (
                    <span className={`flex flex-wrap gap-1 ${compact ? 'text-xl' : 'text-3xl'}`}>
                        {getPicturesBeforePlay(pmFlow).map(({ emoji, word }) => <StepPictureIcon key={word} emoji={emoji} />)}
                    </span>
                )}
                <span className={`font-bold ${compact ? 'text-xs' : 'text-sm'}`}>{message}</span>
            </span>
        </button>
    );
};

export default PlushLauncher;
