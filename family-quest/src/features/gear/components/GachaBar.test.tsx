import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { User } from '@/types';

const mocks = vi.hoisted(() => ({ gear: null as unknown }));
vi.mock('@/hooks/useGearState', () => ({ useGearState: () => mocks.gear }));

import GachaBar from './GachaBar';

const show = (user_id: string, draws: number | null) => {
    mocks.gear = draws === null ? null
        : { date: '2026-11-10', can_play: true, daily_limit_seconds: 300, special_draws_left: draws, special_kinds: ['26n'], medal_draws_left_today: 3 };
    const user = { user_id, name: user_id, role: 'role_child', level: 1, exp: 0, gold: 0, medal_count: 5 } as User;
    const onOpen = vi.fn();
    render(<GachaBar user={user} onOpen={onOpen} />);
    return { user, onOpen };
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

    it('引けないときは、メダルがあっても押せず、メダルのことも書かない', () => {
        show('son', 0);
        expect(screen.getByRole('button', { name: /まだ ひけないよ/ })).toBeDisabled();
        expect(screen.queryByText(/メダル|🏅/)).toBeNull();
    });

    it('状態が取れないときは「しらべているよ」と出し、押せない', () => {
        show('dad', null);
        expect(screen.getByRole('button', { name: /しらべているよ/ })).toBeDisabled();
    });
});
