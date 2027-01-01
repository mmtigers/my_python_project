import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { User } from '@/types';

const mocks = vi.hoisted(() => ({ gear: null as unknown }));
vi.mock('@/hooks/useGearState', () => ({ useGearState: () => mocks.gear }));

import GachaBar from './GachaBar';

const show = (user_id: string, draws: number | null, medal: { count?: number; leftToday?: number | null } = {}) => {
    mocks.gear = draws === null ? null
        : { date: '2026-11-10', can_play: true, daily_limit_seconds: 300, special_draws_left: draws, special_kinds: ['26n'], medal_draws_left_today: medal.leftToday };
    const user = { user_id, name: user_id, role: 'role_child', level: 1, exp: 0, gold: 0, medal_count: medal.count } as User;
    const onOpen = vi.fn();
    const onUseMedal = vi.fn();
    render(<GachaBar user={user} onOpen={onOpen} onUseMedal={onUseMedal} />);
    return { user, onOpen, onUseMedal };
};
afterEach(cleanup);

describe('GachaBar', () => {
    it.each(['dad', 'mom', 'son', 'daughter'])('%s が引けるときは、押すと開く', (userId) => {
        const { user, onOpen } = show(userId, 1);
        fireEvent.click(screen.getByRole('button', { name: 'ガチャが ひけるよ' }));
        expect(onOpen).toHaveBeenCalledWith(user);
    });

    it.each([
        ['dad', /お仕事/], ['mom', /夕食を作る/], ['son', /宿題/], ['daughter', /なぞりがき/],
    ])('%s が引けないときも出すが、押せない。いつ引けるかを書く', (userId, rule) => {
        const { onOpen } = show(userId, 0);
        const bar = screen.getByRole('button', { name: rule });
        expect(bar).toBeDisabled();
        fireEvent.click(bar);
        expect(onOpen).not.toHaveBeenCalled();
    });

    it('引ける分が無くてもメダルがあれば、押すとメダルの確認へ進む', () => {
        const { user, onOpen, onUseMedal } = show('son', 0, { count: 1, leftToday: 3 });
        fireEvent.click(screen.getByRole('button', { name: /^メダル ?1まいで ガチャが ひけるよ$/ }));
        expect(onUseMedal).toHaveBeenCalledWith(user);
        expect(onOpen).not.toHaveBeenCalled();
    });

    it('引ける分が残っていれば、メダルより先にそれを引く', () => {
        const { onOpen, onUseMedal } = show('son', 1, { count: 5, leftToday: 3 });
        fireEvent.click(screen.getByRole('button', { name: 'ガチャが ひけるよ' }));
        expect(onOpen).toHaveBeenCalled();
        expect(onUseMedal).not.toHaveBeenCalled();
    });

    it('今日の分のメダルを使いきったら、押せない。理由を書く', () => {
        show('son', 0, { count: 5, leftToday: 0 });
        expect(screen.getByRole('button', { name: /メダルは また あした/ })).toBeDisabled();
    });

    it.each([
        ['メダルが無い', { count: 0, leftToday: 3 }],
        ['全部そろった', { count: 5, leftToday: null }],
        ['古いサーバー', { count: 5 }],
    ])('%sときは、押せず、メダルのことも書かない', (_, medal) => {
        show('son', 0, medal);
        expect(screen.getByRole('button', { name: /まだ ひけないよ/ })).toBeDisabled();
        expect(screen.queryByText(/メダル/)).toBeNull();
    });

    it('状態が取れないときは「しらべているよ」と出し、押せない', () => {
        show('dad', null);
        expect(screen.getByRole('button', { name: /しらべているよ/ })).toBeDisabled();
    });
});
