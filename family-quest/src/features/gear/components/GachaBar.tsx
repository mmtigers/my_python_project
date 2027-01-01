import React from 'react';
import { Gift } from 'lucide-react';
import { User } from '@/types';
import { useGearState } from '@/hooks/useGearState';
import { isPictureUser } from '@/lib/pictureUi';

interface GachaBarProps {
    user: User;
    onOpen: (user: User) => void;
    // ちいさなメダルを使って引くとき。確認は呼び出し側が出す。
    onUseMedal: (user: User) => void;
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
 * 引ける分が無くても、ちいさなメダルがあれば1枚で1回引ける(同、2027-01-02)。 */
const GachaBar: React.FC<GachaBarProps> = ({ user, onOpen, onUseMedal, compact }) => {
    const gear = useGearState(user.user_id);
    const hasDraw = !!gear && gear.special_draws_left > 0;

    // null は全部そろった人、undefined は古いサーバー。どちらもメダルは使えない。
    const medalDrawsLeft = (user.medal_count ?? 0) > 0 ? gear?.medal_draws_left_today : undefined;
    const canUseMedal = !hasDraw && !!medalDrawsLeft;
    const isOpenable = hasDraw || canUseMedal;

    let title: React.ReactNode = 'ガチャは まだ ひけないよ';
    if (canUseMedal) title = <><span role="img" aria-label="メダル">🏅</span>1まいで ガチャが ひけるよ</>;
    else if (hasDraw) title = 'ガチャが ひけるよ';
    // 読み込み中と、通信できないとき。「引けない」とは言い切らない。
    else if (!gear) title = 'ガチャが ひけるか しらべているよ';

    return (
        <button
            type="button"
            disabled={!isOpenable}
            onClick={() => (canUseMedal ? onUseMedal : onOpen)(user)}
            className={`w-full min-h-[44px] flex items-center gap-2 text-left rounded-xl border px-3 py-1 ${isOpenable
                ? 'bg-orange-700 border-orange-300 text-white active:scale-[0.98] transition-transform'
                : 'bg-card border-gray-600 text-card-sub'}`}
        >
            {isPictureUser(user)
                ? <span aria-hidden="true" className={`shrink-0 leading-none ${compact ? 'text-2xl' : 'text-3xl'} ${isOpenable ? '' : 'grayscale opacity-60'}`}>🎁</span>
                : <Gift aria-hidden="true" size={compact ? 20 : 24} className={`shrink-0 ${isOpenable ? 'text-yellow-300' : 'text-gray-500'}`} />}
            <span className="min-w-0">
                <span className={`block font-bold ${compact || !isOpenable ? 'text-sm' : 'text-base'}`}>{title}</span>
                {gear && !isOpenable && DRAW_RULES[user.user_id] && <span className="block text-xs">{DRAW_RULES[user.user_id]}</span>}
                {!hasDraw && medalDrawsLeft === 0 && <span className="block text-xs">メダルは また あした つかえるよ</span>}
            </span>
        </button>
    );
};

export default GachaBar;
