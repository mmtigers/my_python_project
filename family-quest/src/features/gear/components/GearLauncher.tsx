import React from 'react';
import { Cog } from 'lucide-react';
import { User } from '@/types';
import { isParentUser } from '@/lib/userRole';
import { useGearState } from '@/hooks/useGearState';
import { readGearSecondsLeft } from '@/lib/gearStorage';
import { getPlayApp } from '@/lib/playApp';

interface GearLauncherProps {
    user: User;
    onOpen: (user: User) => void;
    // 横画面の4人パネル用に小さく表示する。
    compact?: boolean;
}

const formatLeft = (seconds: number) =>
    seconds < 60 ? `${Math.ceil(seconds)}びょう` : `${Math.ceil(seconds / 60)}ふん`;

/** 「はぐるまで あそぶ」の入口。子どもの画面にだけ出す(涼花は PlushLauncher)。
 * ガチャも遊びもできないときは出さない(要件確認済み、2026-12-30)。 */
const GearLauncher: React.FC<GearLauncherProps> = ({ user, onOpen, compact }) => {
    const isParent = isParentUser(user);
    const gear = useGearState(isParent ? undefined : user.user_id);
    if (isParent || !gear) return null;

    // とくべつガチャは遊べる時間とは別枠。遊べない時間に開いたら、ガチャだけ引いて閉じる。
    const hasSpecialDraw = gear.special_draws_left > 0;
    if (!hasSpecialDraw && !gear.can_play) return null;

    // 持ち時間が残っていても、21時までの時間より長くは出さない。
    const secondsLeft = Math.min(
        readGearSecondsLeft(getPlayApp(user).saveKeyPrefix, user.user_id, gear.date, gear.daily_limit_seconds),
        gear.seconds_until_play_end ?? Infinity,
    );
    const isBright = hasSpecialDraw || secondsLeft > 0;

    let message: string;
    if (hasSpecialDraw) message = 'とくべつガチャが ひけるよ';
    else if (secondsLeft <= 0) message = 'きょうは おしまい。つづきは また あした';
    else message = `きょうは あと ${formatLeft(secondsLeft)} あそべるよ`;

    return (
        <button
            type="button"
            // 使いきった後も開ける(「きょうは ここまで」の画面に、おうちの人用の延長があるため)。
            onClick={() => onOpen(user)}
            className={`w-full flex items-center text-left rounded-2xl border transition-transform ${compact ? 'gap-2 p-2.5 min-h-[56px]' : 'gap-3 p-4 min-h-[84px]'} ${isBright
                ? 'bg-blue-700 border-blue-400 text-white active:scale-[0.98]'
                : 'bg-gray-800 border-gray-600 text-gray-300'}`}
        >
            <Cog
                aria-hidden="true"
                size={compact ? 32 : 52}
                className={`shrink-0 ${isBright ? 'play-motion text-yellow-300 animate-spin [animation-duration:9s] motion-reduce:animate-none' : 'text-gray-500'}`}
            />
            <span className="min-w-0">
                <span className={`block font-bold ${compact ? 'text-sm' : 'text-xl'}`}>はぐるまで あそぶ</span>
                <span className={`block ${compact ? 'text-xs' : 'text-sm mt-0.5'}`}>{message}</span>
            </span>
        </button>
    );
};

export default GearLauncher;
