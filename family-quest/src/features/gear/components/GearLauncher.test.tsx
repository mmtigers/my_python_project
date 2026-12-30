import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { User } from '@/types';
import type { GearState } from '@/lib/gameDataSchema';

const mocks = vi.hoisted(() => ({ gear: null as unknown }));
vi.mock('@/hooks/useGearState', () => ({
    useGearState: (userId?: string) => (userId ? mocks.gear : null),
}));

import GearLauncher from './GearLauncher';

const SON = { user_id: 'son', name: 'son', role: 'role_child', level: 1, exp: 0, gold: 0 } as User;
const MOM = { ...SON, user_id: 'mom', role: 'role_adult' } as User;
const OPEN: GearState = { date: '2026-11-10', can_play: true, daily_limit_seconds: 300, special_draws_left: 0, special_kinds: [] };

beforeEach(() => { mocks.gear = OPEN; });
afterEach(() => { cleanup(); window.localStorage.clear(); });

describe('GearLauncher', () => {
    it('遊べるときは残り時間を出し、押すと開く', () => {
        const onOpen = vi.fn();
        render(<GearLauncher user={SON} onOpen={onOpen} />);
        expect(screen.getByText('きょうは あと 5ふん あそべるよ')).toBeInTheDocument();
        fireEvent.click(screen.getByRole('button'));
        expect(onOpen).toHaveBeenCalledWith(SON);
    });

    it('大人の画面と、状態が取れないときは何も出さない', () => {
        const { container, rerender } = render(<GearLauncher user={MOM} onOpen={vi.fn()} />);
        expect(container).toBeEmptyDOMElement();
        mocks.gear = null;
        rerender(<GearLauncher user={SON} onOpen={vi.fn()} />);
        expect(container).toBeEmptyDOMElement();
    });

    it('遊べない時間は押せず、理由を出す', () => {
        mocks.gear = { ...OPEN, can_play: false };
        const { rerender } = render(<GearLauncher user={SON} onOpen={vi.fn()} homeworkPending />);
        expect(screen.getByRole('button')).toBeDisabled();
        expect(screen.getByText('しゅくだいが おわったら ガチャが ひけるよ')).toBeInTheDocument();

        rerender(<GearLauncher user={SON} onOpen={vi.fn()} compact />);
        expect(screen.getByText('よるの すごろくが ぜんぶ おわったら あそべるよ')).toBeInTheDocument();
    });

    it('とくべつガチャが引けるときは、遊べない時間でも開ける', () => {
        mocks.gear = { ...OPEN, can_play: false, special_draws_left: 1 };
        render(<GearLauncher user={SON} onOpen={vi.fn()} />);
        expect(screen.getByText('とくべつガチャが ひけるよ')).toBeInTheDocument();
        expect(screen.getByRole('button')).toBeEnabled();
    });

    it('使いきった後も、おうちの人が延ばせるように開ける', () => {
        window.localStorage.setItem('famiq-gear-v1-son', JSON.stringify({ d: '2026-11-10', ps: 300 }));
        render(<GearLauncher user={SON} onOpen={vi.fn()} />);
        expect(screen.getByText('きょうは おしまい。つづきは また あした')).toBeInTheDocument();
        expect(screen.getByRole('button')).toBeEnabled();
    });
});
