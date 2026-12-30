import React from 'react';
import { Gift } from 'lucide-react';
import { User } from '@/types';
import { useGearState } from '@/hooks/useGearState';

interface SouvenirLauncherProps {
    user: User;
    onOpen: (user: User) => void;
    // 横画面の4人パネル用に小さく表示する。
    compact?: boolean;
}

// 引けるようになるところ。判定はサーバー(gear_service.py の SOUVENIR_STEP_KEYS_BY_USER)が行う。
const DRAW_RULES: Record<string, string> = {
    dad: '朝が全部、「お仕事」（休日は「リビングリセット」）、夜が全部できたら1回ずつ',
    mom: '朝が全部、「夕食を作る」、夜が全部できたら1回ずつ',
};

/** 大人の「おみやげガチャ」の入口。引けない時も、集めたおみやげを見るために開ける。 */
const SouvenirLauncher: React.FC<SouvenirLauncherProps> = ({ user, onOpen, compact }) => {
    const gear = useGearState(user.user_id);
    if (!gear) return null;

    const hasDraw = gear.special_draws_left > 0;
    return (
        <button
            type="button"
            onClick={() => onOpen(user)}
            className={`w-full flex items-center text-left rounded-2xl border active:scale-[0.98] transition-transform ${compact ? 'gap-2 p-2 min-h-[48px]' : 'gap-3 p-3 min-h-[60px]'} ${hasDraw
                ? 'bg-orange-700 border-orange-300 text-white'
                : 'bg-gray-800 border-gray-600 text-gray-300'}`}
        >
            <Gift aria-hidden="true" size={compact ? 24 : 32} className={`shrink-0 ${hasDraw ? 'text-yellow-300' : 'text-gray-500'}`} />
            <span className="min-w-0">
                <span className={`block font-bold ${compact ? 'text-sm' : 'text-base'}`}>おみやげガチャ</span>
                <span className="block text-xs">{hasDraw ? 'ガチャが引けます' : DRAW_RULES[user.user_id] ?? '集めたおみやげを見る'}</span>
            </span>
        </button>
    );
};

export default SouvenirLauncher;
