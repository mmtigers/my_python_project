import { afterEach, describe, expect, it } from 'vitest';
import { readGearSecondsLeft } from './gearStorage';

const KEY = 'famiq-gear-v1-son';
const save = (value: unknown) => window.localStorage.setItem(KEY, JSON.stringify(value));

afterEach(() => window.localStorage.clear());

describe('readGearSecondsLeft', () => {
    it('記録が無ければ1日分まるごと残っている', () => {
        expect(readGearSecondsLeft('famiq-gear-v1-', 'son', '2026-11-10', 300)).toBe(300);
    });

    it('今日遊んだ分を引き、延長した分を足す', () => {
        save({ d: '2026-11-10', ps: 120, ex: 0 });
        expect(readGearSecondsLeft('famiq-gear-v1-', 'son', '2026-11-10', 300)).toBe(180);
        save({ d: '2026-11-10', ps: 310, ex: 300 });
        expect(readGearSecondsLeft('famiq-gear-v1-', 'son', '2026-11-10', 300)).toBe(290);
    });

    it('使いきったら0で、マイナスにはならない', () => {
        save({ d: '2026-11-10', ps: 300.4 });
        expect(readGearSecondsLeft('famiq-gear-v1-', 'son', '2026-11-10', 300)).toBe(0);
    });

    it('次の日になったら戻る。きょうだいの記録は混ざらない', () => {
        save({ d: '2026-11-10', ps: 300 });
        expect(readGearSecondsLeft('famiq-gear-v1-', 'son', '2026-11-11', 300)).toBe(300);
        expect(readGearSecondsLeft('famiq-gear-v1-', 'daughter', '2026-11-10', 300)).toBe(300);
    });

    it('壊れた記録でも落ちない', () => {
        window.localStorage.setItem(KEY, '{');
        expect(readGearSecondsLeft('famiq-gear-v1-', 'son', '2026-11-10', 300)).toBe(300);
    });
});
