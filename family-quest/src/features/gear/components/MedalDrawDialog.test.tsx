import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { User } from '@/types';

vi.mock('@/hooks/useSound', () => ({ useSound: () => ({ play: vi.fn() }) }));

import MedalDrawDialog from './MedalDrawDialog';

const USER = { user_id: 'son', name: 'ともや', role: 'role_child', level: 1, exp: 0, gold: 0, medal_count: 1 } as User;
const AFTER = { date: '2027-01-02', can_play: false, daily_limit_seconds: 300, special_draws_left: 1, special_kinds: [], medal_draws_left_today: 2 };

const show = (response: Response) => {
    const fetchMock = vi.fn().mockResolvedValue(response);
    vi.stubGlobal('fetch', fetchMock);
    const queryClient = new QueryClient();
    const onClose = vi.fn();
    const onExchanged = vi.fn();
    render(
        <QueryClientProvider client={queryClient}>
            <MedalDrawDialog user={USER} onClose={onClose} onExchanged={onExchanged} />
        </QueryClientProvider>,
    );
    return { fetchMock, queryClient, onClose, onExchanged };
};
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe('MedalDrawDialog', () => {
    it('「はい」を続けて押しても1枚だけ使い、ガチャを開く前に引ける回数を新しくする', async () => {
        const { fetchMock, queryClient, onExchanged } = show(new Response(JSON.stringify(AFTER), { status: 200 }));
        const yes = screen.getByRole('button', { name: 'はい' });
        fireEvent.click(yes);
        await waitFor(() => expect(yes).toBeDisabled());
        fireEvent.click(yes);
        await waitFor(() => expect(onExchanged).toHaveBeenCalledWith(USER));
        expect(fetchMock).toHaveBeenCalledTimes(1);
        expect(fetchMock.mock.calls[0][0]).toContain('/api/quest/gear/son/medal');
        expect(queryClient.getQueryData(['gearState', 'son'])).toMatchObject({ special_draws_left: 1 });
    });

    it('使えなかったときは理由を出し、ガチャを開かない', async () => {
        vi.spyOn(console, 'error').mockImplementation(() => {});
        const { onExchanged } = show(new Response(JSON.stringify({ detail: 'ちいさなメダルが たりません' }), { status: 409 }));
        fireEvent.click(screen.getByRole('button', { name: 'はい' }));
        expect(await screen.findByRole('alert')).toHaveTextContent('ちいさなメダルが たりません');
        expect(onExchanged).not.toHaveBeenCalled();
    });

    it('キャンセルでは何も使わない', () => {
        const { fetchMock, onClose } = show(new Response('{}'));
        fireEvent.click(screen.getByRole('button', { name: 'キャンセル' }));
        expect(onClose).toHaveBeenCalled();
        expect(fetchMock).not.toHaveBeenCalled();
    });
});
