import React from 'react';
import { Gift } from 'lucide-react';
import { User } from '@/types';
import { useGearState } from '@/hooks/useGearState';
import { isPictureUser } from '@/lib/pictureUi';

interface GachaBarProps {
    user: User;
    onOpen: (user: User) => void;
    // 横画面の4人パネル用に小さく表示する。
    compact?: boolean;
}

// 引けるようになるところ。判定はサーバー(gear_service.py の _undrawn_dates)が行う。
const DRAW_RULES: Record<string, string> = {
    dad: '朝の全部・お仕事（休日はリビングリセット）・夜の全部で、1回ずつ',
    mom: '朝の全部・夕食を作る・夜の全部で、1回ずつ',
    son: '朝の全部・宿題・夜の全部で、1回ずつ',
    daughter: '☀️あさ ✏️なぞりがき 🌙よる が おわったら',
};

/** ガチャが引けるかを、ゴールドのカードのすぐ下にいつも出す帯。引けないときはグレーで、
 * 押せない(要件確認済み、2027-01-01。大人が集めたおみやげを見られるのも、引けるときだけ)。
 * ちいさなメダルで引けることは、ここには出さず、引き終わった画面で知らせる(同、2027-01-02)。 */
const GachaBar: React.FC<GachaBarProps> = ({ user, onOpen, compact }) => {
    const gear = useGearState(user.user_id);
    const hasDraw = !!gear && gear.special_draws_left > 0;

    let title = 'ガチャは まだ ひけないよ';
    if (hasDraw) title = 'ガチャが ひけるよ';
    // 読み込み中と、通信できないとき。「引けない」とは言い切らない。
    else if (!gear) title = 'ガチャが ひけるか しらべているよ';

    return (
        <button
            type="button"
            disabled={!hasDraw}
            onClick={() => onOpen(user)}
            className={`w-full min-h-[44px] flex items-center gap-2 text-left rounded-xl border px-3 py-1 ${hasDraw
                ? 'bg-orange-700 border-orange-300 text-white active:scale-[0.98] transition-transform'
                : 'bg-card border-gray-600 text-card-sub'}`}
        >
            {isPictureUser(user)
                ? <span aria-hidden="true" className={`shrink-0 leading-none ${compact ? 'text-2xl' : 'text-3xl'} ${hasDraw ? '' : 'grayscale opacity-60'}`}>🎁</span>
                : <Gift aria-hidden="true" size={compact ? 20 : 24} className={`shrink-0 ${hasDraw ? 'text-yellow-300' : 'text-gray-500'}`} />}
            <span className="min-w-0">
                <span className={`block font-bold ${compact || !hasDraw ? 'text-sm' : 'text-base'}`}>{title}</span>
                {gear && !hasDraw && DRAW_RULES[user.user_id] && <span className="block text-xs">{DRAW_RULES[user.user_id]}</span>}
            </span>
        </button>
    );
};

export default GachaBar;
