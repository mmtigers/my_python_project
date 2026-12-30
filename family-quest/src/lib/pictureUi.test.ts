import { describe, expect, it } from 'vitest';
import type { RoutineActiveFlow, RoutineStep } from './routineDataSchema';
import { getPicturesBeforePlay, getStepPicture } from './pictureUi';
import { getPlayApp } from './playApp';

const step = (key: string, status: RoutineStep['status'], is_checklist = false) => ({ key, label: key, status, is_checklist });
const words = (...steps: ReturnType<typeof step>[]) =>
    getPicturesBeforePlay({ started: true, steps } as unknown as RoutineActiveFlow).map((p) => p.word);

describe('getPicturesBeforePlay', () => {
    it('朝は夜の絵、昼はなぞりがき、終わったら夜の残りを出す', () => {
        expect(getPicturesBeforePlay({ started: false, title: '' }).map((p) => p.word)).toEqual(['よるの じゅんび']);
        expect(words(step('homework', 'current'), step('dinner', 'locked', true))).toEqual(['なぞりがき']);
        expect(words(step('homework', 'done'), step('dinner', 'locked', true), step('bath', 'locked', true))).toEqual(['ばんごはん', 'おふろ']);
    });

    it('夜になってもなぞりがきが残っていれば、両方出す', () => {
        expect(words(step('homework', 'remind'), step('dinner', 'done', true), step('bath', 'current', true))).toEqual(['なぞりがき', 'おふろ']);
    });
});

it('絵の無い新しいステップも、元の名前で出す', () => {
    expect(getStepPicture({ key: 'new_step', label: '新しいこと' })).toEqual({ emoji: '⭐', word: '新しいこと' });
});

it('涼花だけがぬいぐるみで、ほかは歯車', () => {
    expect(getPlayApp({ user_id: 'daughter' }).path).toBe('nui/index.html');
    expect(getPlayApp({ user_id: 'son' }).path).toBe('gear/index.html');
});
