import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { User } from '@/types';
import type { GearState } from '@/lib/gameDataSchema';

const mocks = vi.hoisted(() => ({ gear: null as unknown, draw: vi.fn(), invalidate: vi.fn() }));
vi.mock('@/hooks/useGearState', () => ({ useGearState: () => mocks.gear }));
vi.mock('@/lib/apiClient', () => ({ apiClient: { drawSpecialGear: mocks.draw } }));
vi.mock('@tanstack/react-query', () => ({ useQueryClient: () => ({ invalidateQueries: mocks.invalidate }) }));

import { requestReload } from '@/lib/updateReload';
import GearOverlay from './GearOverlay';

const SON = { user_id: 'son', name: 'son', role: 'role_child', level: 1, exp: 0, gold: 0 } as User;
const OPEN: GearState & { playEndsAt: number | null } = { date: '2026-11-10', can_play: true, daily_limit_seconds: 300, special_draws_left: 0, special_kinds: [], playEndsAt: null };
const frame = () => screen.getByTitle('はぐるまで あそぶ') as HTMLIFrameElement;
const post = (init: MessageEventInit) => act(() => { window.dispatchEvent(new MessageEvent('message', init)); });

beforeEach(() => { mocks.gear = OPEN; });
afterEach(() => { cleanup(); vi.useRealTimers(); });

describe('GearOverlay', () => {
    it('設定を name で渡し、日付が変わっても遊びの途中では作り直さない', () => {
        const props = { user: SON, medalCount: 0, onUseMedal: vi.fn(), onClose: vi.fn(), onLoadError: vi.fn(), onTimeUp: vi.fn() };
        const { rerender } = render(<GearOverlay {...props} />);
        expect(JSON.parse(frame().name)).toEqual({
            u: 'son', day: '2026-11-10', limit: 300, play: true, end: null, sp: { left: 0, owned: [] },
        });
        // クエリ付きURLだと Service Worker が本体の index.html を返してしまう
        expect(frame().getAttribute('src')).not.toContain('?');

        const before = frame();
        mocks.gear = { ...OPEN, date: '2026-11-11', daily_limit_seconds: 900 };
        rerender(<GearOverlay {...props} />);
        expect(frame()).toBe(before);
        expect(JSON.parse(frame().name).day).toBe('2026-11-10');
    });

    it('遊べる終わりの時刻を、開いた時刻に関係なくそのまま渡す', () => {
        vi.useFakeTimers({ now: 1_015_000 });
        mocks.gear = { ...OPEN, seconds_until_play_end: 120, playEndsAt: 1_120_000 };
        render(<GearOverlay user={SON} medalCount={0} onUseMedal={vi.fn()} onClose={vi.fn()} onLoadError={vi.fn()} onTimeUp={vi.fn()} />);
        expect(JSON.parse(frame().name).end).toBe(1_120_000);
    });

    it('読み込み中は「もどる」で閉じられ、中身が開いたら消える (#1293)', () => {
        const onClose = vi.fn();
        render(<GearOverlay user={SON} medalCount={0} onUseMedal={vi.fn()} onClose={onClose} onLoadError={vi.fn()} onTimeUp={vi.fn()} />);
        fireEvent.click(screen.getByRole('button', { name: /もどる/ }));
        expect(onClose).toHaveBeenCalledTimes(1);

        const content = document.implementation.createHTMLDocument();
        content.body.innerHTML = '<button id="bk"></button>';
        const spy = vi.spyOn(HTMLIFrameElement.prototype, 'contentDocument', 'get').mockImplementation(() => content);
        fireEvent.load(frame());
        expect(screen.queryByRole('button', { name: /もどる/ })).toBeNull();
        spy.mockRestore();
    });

    it('歯車アプリからの「とじて」だけで閉じる', () => {
        const onClose = vi.fn();
        render(<GearOverlay user={SON} medalCount={0} onUseMedal={vi.fn()} onClose={onClose} onLoadError={vi.fn()} onTimeUp={vi.fn()} />);
        const data = { gear: 1, t: 'close' };
        const source = frame().contentWindow;
        post({ data, origin: 'https://example.com', source });
        post({ data, origin: window.location.origin, source: window });
        post({ data: 'close', origin: window.location.origin, source });
        expect(onClose).not.toHaveBeenCalled();
        post({ data, origin: window.location.origin, source });
        expect(onClose).toHaveBeenCalledTimes(1);
    });

    it('引ける分が無くなり、メダルを使えるときだけ、中身に「もう1かい」を出させる', () => {
        const props = { user: SON, medalCount: 1, onUseMedal: vi.fn(), onClose: vi.fn(), onLoadError: vi.fn(), onTimeUp: vi.fn() };
        mocks.gear = { ...OPEN, special_draws_left: 1, medal_draws_left_today: 3 };
        const { rerender } = render(<GearOverlay {...props} />);
        const content = document.implementation.createHTMLDocument();
        content.body.innerHTML = '<button id="bk"></button>';
        const spy = vi.spyOn(HTMLIFrameElement.prototype, 'contentDocument', 'get').mockImplementation(() => content);
        const send = vi.spyOn(frame().contentWindow!, 'postMessage').mockImplementation(() => {});
        fireEvent.load(frame());
        spy.mockRestore();
        const expectLast = (on: boolean) => expect(send).toHaveBeenLastCalledWith({ gear: 1, t: 'medal', on }, window.location.origin);
        expectLast(false);
        const update = (gear: Partial<GearState>, medalCount = 1) => {
            mocks.gear = { ...OPEN, ...gear };
            rerender(<GearOverlay {...props} medalCount={medalCount} />);
        };
        update({ medal_draws_left_today: 3 });
        expectLast(true);
        update({ medal_draws_left_today: 3 }, 0); // メダルが無い
        expectLast(false);
        update({ medal_draws_left_today: 1 });
        expectLast(true);
        update({ medal_draws_left_today: 0 }); // 今日の分を使いきった
        expectLast(false);
        update({ medal_draws_left_today: 1 });
        expectLast(true);
        update({ medal_draws_left_today: null }); // 全部そろった
        expectLast(false);
    });

    it('中身の「もう1かい」が押されたら、メダルの確認を頼む', () => {
        const onUseMedal = vi.fn();
        render(<GearOverlay user={SON} medalCount={1} onUseMedal={onUseMedal} onClose={vi.fn()} onLoadError={vi.fn()} onTimeUp={vi.fn()} />);
        post({ data: { gear: 1, t: 'medal' }, origin: window.location.origin, source: frame().contentWindow });
        expect(onUseMedal).toHaveBeenCalledWith(SON);
    });

    it('遊べる時間帯が終わったら、保存を頼んでから閉じる', () => {
        vi.useFakeTimers();
        const onClose = vi.fn();
        const onTimeUp = vi.fn();
        const { rerender } = render(<GearOverlay user={SON} medalCount={0} onUseMedal={vi.fn()} onClose={onClose} onLoadError={vi.fn()} onTimeUp={onTimeUp} />);
        const send = vi.spyOn(frame().contentWindow!, 'postMessage').mockImplementation(() => {});

        mocks.gear = { ...OPEN, can_play: false };
        rerender(<GearOverlay user={SON} medalCount={0} onUseMedal={vi.fn()} onClose={onClose} onLoadError={vi.fn()} onTimeUp={onTimeUp} />);
        expect(onTimeUp).toHaveBeenCalledTimes(1);
        expect(send).toHaveBeenCalledWith({ gear: 1, t: 'save' }, window.location.origin);
        expect(onClose).not.toHaveBeenCalled();
        act(() => { vi.advanceTimersByTime(1000); });
        expect(onClose).toHaveBeenCalledTimes(1);
    });

    it('中身が開けなかったら Service Worker を通さず開き直し、それでもだめなら閉じる', () => {
        const onClose = vi.fn();
        const onLoadError = vi.fn();
        render(<GearOverlay user={SON} medalCount={0} onUseMedal={vi.fn()} onClose={onClose} onLoadError={onLoadError} onTimeUp={vi.fn()} />);
        const content = document.implementation.createHTMLDocument();
        content.body.innerHTML = '<button id="bk"></button>';
        const spy = vi.spyOn(HTMLIFrameElement.prototype, 'contentDocument', 'get').mockImplementation(() => content);
        fireEvent.load(frame());
        expect(frame().getAttribute('src')).toBe(`${import.meta.env.BASE_URL}gear/index.html`);

        content.body.innerHTML = '';
        const name = frame().name;
        fireEvent.load(frame());
        expect(frame().getAttribute('src')).toMatch(/^\/quest_static\/gear\/index\.html\?t=\d+$/);
        expect(frame().name).toBe(name);
        expect(onLoadError).not.toHaveBeenCalled();
        expect(onClose).not.toHaveBeenCalled();

        fireEvent.load(frame());
        spy.mockRestore();
        expect(onClose).toHaveBeenCalledTimes(1);
        expect(onLoadError).toHaveBeenCalledTimes(1);
    });

    it('読み込みが終わらないときも、開き直してから閉じる', () => {
        vi.useFakeTimers();
        const onClose = vi.fn();
        const onLoadError = vi.fn();
        render(<GearOverlay user={SON} medalCount={0} onUseMedal={vi.fn()} onClose={onClose} onLoadError={onLoadError} onTimeUp={vi.fn()} />);
        act(() => { vi.advanceTimersByTime(15000); });
        expect(frame().getAttribute('src')).toContain('/quest_static/');
        expect(onClose).not.toHaveBeenCalled();
        act(() => { vi.advanceTimersByTime(15000); });
        expect(onLoadError).toHaveBeenCalledTimes(1);
        expect(onClose).toHaveBeenCalledTimes(1);
    });

    it('開けたあとは、時間がたっても閉じず、更新の読み直しは閉じるまで待つ', () => {
        vi.useFakeTimers();
        const onClose = vi.fn();
        const reload = vi.fn();
        const { unmount } = render(<GearOverlay user={SON} medalCount={0} onUseMedal={vi.fn()} onClose={onClose} onLoadError={vi.fn()} onTimeUp={vi.fn()} />);
        const content = document.implementation.createHTMLDocument();
        content.body.innerHTML = '<button id="bk"></button>';
        vi.spyOn(frame(), 'contentDocument', 'get').mockImplementation(() => content);
        fireEvent.load(frame());
        requestReload(reload);
        act(() => { vi.advanceTimersByTime(60000); });
        expect(onClose).not.toHaveBeenCalled();
        expect(reload).not.toHaveBeenCalled();
        unmount();
        expect(reload).toHaveBeenCalledTimes(1);
    });

    it('とくべつガチャを引き、結果(だめなら null)を歯車アプリへ返す', async () => {
        render(<GearOverlay user={SON} medalCount={0} onUseMedal={vi.fn()} onClose={vi.fn()} onLoadError={vi.fn()} onTimeUp={vi.fn()} />);
        const source = frame().contentWindow!;
        const send = vi.spyOn(source, 'postMessage').mockImplementation(() => {});
        const draw = () => act(async () => {
            window.dispatchEvent(new MessageEvent('message', { data: { gear: 1, t: 'draw' }, origin: window.location.origin, source }));
        });

        mocks.draw.mockResolvedValueOnce('pizza');
        await draw();
        expect(mocks.draw).toHaveBeenCalledWith('son');
        expect(send).toHaveBeenLastCalledWith({ gear: 1, t: 'drawn', k: 'pizza' }, window.location.origin);
        expect(mocks.invalidate).toHaveBeenCalledWith({ queryKey: ['gearState', 'son'] });

        mocks.draw.mockRejectedValueOnce(new Error('409'));
        await draw();
        expect(send).toHaveBeenLastCalledWith({ gear: 1, t: 'drawn', k: null }, window.location.origin);
    });

    it('遊べない時間にガチャだけ引きに来たときは、時間切れで閉じない', () => {
        mocks.gear = { ...OPEN, can_play: false, special_draws_left: 1 };
        const onTimeUp = vi.fn();
        render(<GearOverlay user={SON} medalCount={0} onUseMedal={vi.fn()} onClose={vi.fn()} onLoadError={vi.fn()} onTimeUp={onTimeUp} />);
        expect(JSON.parse(frame().name).play).toBe(false);
        expect(onTimeUp).not.toHaveBeenCalled();
    });
});
