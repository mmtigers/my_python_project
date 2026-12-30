import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { User } from '@/types';

const mocks = vi.hoisted(() => ({ gear: null as unknown }));
vi.mock('@/hooks/useGearState', () => ({ useGearState: () => mocks.gear }));

import PlayLauncher from './PlayLauncher';

const show = (user_id: string, role: string, draws: number | null) => {
    mocks.gear = draws === null ? null
        : { date: '2026-11-10', can_play: true, daily_limit_seconds: 300, special_draws_left: draws, special_kinds: ['26n'] };
    const user = { user_id, name: user_id, role, level: 1, exp: 0, gold: 0 } as User;
    const onOpen = vi.fn();
    const view = render(<PlayLauncher user={user} onOpen={onOpen} pmFlow={undefined} />);
    return { user, onOpen, ...view };
};
afterEach(cleanup);

describe('PlayLauncher', () => {
    it('大人にはおみやげガチャを出し、引けない時も図鑑を開ける', () => {
        const dad = show('dad', 'role_adult', 0);
        expect(screen.getByText(/お仕事/)).toBeInTheDocument();
        fireEvent.click(screen.getByRole('button', { name: /おみやげガチャ/ }));
        expect(dad.onOpen).toHaveBeenCalledWith(dad.user);
        cleanup();
        show('mom', 'role_adult', 1);
        expect(screen.getByText('ガチャが引けます')).toBeInTheDocument();
    });

    it('子どもの入口は、智矢が歯車、涼花がぬいぐるみ', () => {
        show('son', 'role_child', 0);
        expect(screen.getByText('はぐるまで あそぶ')).toBeInTheDocument();
        cleanup();
        show('daughter', 'role_child', 0);
        expect(screen.getByText('ぬいぐるみと あそぶ')).toBeInTheDocument();
    });

    it('大人も、状態が取れないときは何も出さない', () => {
        expect(show('dad', 'role_adult', null).container).toBeEmptyDOMElement();
    });
});
