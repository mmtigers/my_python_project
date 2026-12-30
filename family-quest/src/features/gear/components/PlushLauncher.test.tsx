import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { User } from '@/types';
import type { GearState } from '@/lib/gameDataSchema';

const mocks = vi.hoisted(() => ({ gear: null as unknown }));
vi.mock('@/hooks/useGearState', () => ({ useGearState: () => mocks.gear }));

import PlushLauncher from './PlushLauncher';

const DAUGHTER = { user_id: 'daughter', name: 'daughter', role: 'role_child', level: 1, exp: 0, gold: 0 } as User;
const OPEN: GearState = { date: '2026-11-10', can_play: true, daily_limit_seconds: 300, special_draws_left: 0, special_kinds: [] };
const show = (gear: GearState | null) => {
    mocks.gear = gear;
    const onOpen = vi.fn();
    const view = render(<PlushLauncher user={DAUGHTER} onOpen={onOpen} />);
    return { onOpen, ...view };
};

afterEach(() => { cleanup(); window.localStorage.clear(); });

describe('PlushLauncher', () => {
    it('遊べるときと、ガチャが引けるときに開く', () => {
        const first = show(OPEN);
        fireEvent.click(screen.getByRole('button', { name: 'ぬいぐるみと あそぶ' }));
        expect(first.onOpen).toHaveBeenCalledWith(DAUGHTER);
        cleanup();
        const second = show({ ...OPEN, can_play: false, special_draws_left: 1 });
        fireEvent.click(screen.getByRole('button', { name: 'ガチャが ひけるよ' }));
        expect(second.onOpen).toHaveBeenCalledTimes(1);
    });

    it('まだ遊べず、ガチャも引けないときは何も出さない', () => {
        expect(show({ ...OPEN, can_play: false }).container).toBeEmptyDOMElement();
    });

    it('使いきった後は「また あした」にする。歯車で遊んだ記録とは混ざらない', () => {
        window.localStorage.setItem('famiq-gear-v1-daughter', JSON.stringify({ d: '2026-11-10', ps: 300 }));
        show(OPEN);
        expect(screen.getByText('ぬいぐるみと あそぶ')).toBeInTheDocument();
        cleanup();
        window.localStorage.setItem('famiq-nui-v1-daughter', JSON.stringify({ d: '2026-11-10', ps: 300 }));
        show(OPEN);
        expect(screen.getByText('つづきは また あした')).toBeInTheDocument();
    });

    it('状態が取れないときは何も出さない', () => {
        expect(show(null).container).toBeEmptyDOMElement();
    });
});
