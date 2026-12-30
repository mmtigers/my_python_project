import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { holdReload, MAX_HOLD_MS, requestReload } from './updateReload';

beforeEach(() => { vi.useFakeTimers(); });
afterEach(() => { vi.useRealTimers(); });

describe('updateReload', () => {
    it('待たせていなければ、すぐ読み直す', () => {
        const reload = vi.fn();
        requestReload(reload);
        expect(reload).toHaveBeenCalledTimes(1);
    });

    it('待たせているあいだは読み直さず、全部終わったら1回だけ読み直す', () => {
        const reload = vi.fn();
        const releaseA = holdReload();
        const releaseB = holdReload();
        requestReload(reload);
        requestReload(reload);
        releaseA();
        releaseA();
        expect(reload).not.toHaveBeenCalled();
        releaseB();
        expect(reload).toHaveBeenCalledTimes(1);
    });

    it('開きっぱなしでも、上限の時間で読み直す', () => {
        const reload = vi.fn();
        holdReload();
        requestReload(reload);
        vi.advanceTimersByTime(MAX_HOLD_MS);
        expect(reload).toHaveBeenCalledTimes(1);
    });
});
