import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { User } from '@/types';

vi.mock('@/hooks/useGearState', () => ({
    useGearState: () => ({ date: '2026-11-10', can_play: true, daily_limit_seconds: 300, special_draws_left: 1, special_kinds: [] }),
}));

import PlayLauncher from './PlayLauncher';

const show = (user_id: string, role: string) =>
    render(<PlayLauncher user={{ user_id, name: user_id, role, level: 1, exp: 0, gold: 0 } as User} onOpen={vi.fn()} />);
afterEach(cleanup);

describe('PlayLauncher', () => {
    it('子どもの入口は、智矢が歯車、涼花がぬいぐるみ', () => {
        show('son', 'role_child');
        expect(screen.getByText('はぐるまで あそぶ')).toBeInTheDocument();
        cleanup();
        show('daughter', 'role_child');
        expect(screen.getByText('ぬいぐるみと あそぶ')).toBeInTheDocument();
    });

    it('大人には遊びが無いので出さない', () => {
        expect(show('dad', 'role_adult').container).toBeEmptyDOMElement();
    });
});
