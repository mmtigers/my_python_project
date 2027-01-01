import { cleanup, renderHook, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { ReactNode } from 'react';
import { useGearState } from './useGearState';

const STATE = { date: '2026-11-10', can_play: true, daily_limit_seconds: 300, special_draws_left: 1, special_kinds: ['pizza'] };

const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        {children}
    </QueryClientProvider>
);

afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe('useGearState', () => {
    it('その人の状態を取得する', async () => {
        const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify(STATE), { status: 200 }));
        vi.stubGlobal('fetch', fetchMock);
        const { result } = renderHook(() => useGearState('son'), { wrapper });
        await waitFor(() => expect(result.current).toEqual({ ...STATE, playEndsAt: null }));
        expect(fetchMock.mock.calls[0][0]).toContain('/api/quest/gear/son');
    });

    it('終わりの時刻は受け取った時点で決め、あとから使っても後ろにずれない', async () => {
        const now = vi.spyOn(Date, 'now').mockReturnValue(1_000_000);
        vi.stubGlobal('fetch', vi.fn().mockResolvedValue(
            new Response(JSON.stringify({ ...STATE, seconds_until_play_end: 120 }), { status: 200 }),
        ));
        const { result, rerender } = renderHook(() => useGearState('son'), { wrapper });
        await waitFor(() => expect(result.current?.playEndsAt).toBe(1_120_000));
        now.mockReturnValue(1_015_000);
        rerender();
        expect(result.current?.playEndsAt).toBe(1_120_000);
    });

    it('人が決まっていなければ問い合わせず、旧サーバーの404ではnullのまま', async () => {
        const fetchMock = vi.fn().mockResolvedValue(new Response('{}', { status: 404 }));
        vi.stubGlobal('fetch', fetchMock);
        vi.spyOn(console, 'error').mockImplementation(() => {});
        expect(renderHook(() => useGearState(undefined), { wrapper }).result.current).toBeNull();
        expect(fetchMock).not.toHaveBeenCalled();

        const { result } = renderHook(() => useGearState('son'), { wrapper });
        await waitFor(() => expect(fetchMock).toHaveBeenCalled());
        expect(result.current).toBeNull();
    });
});
