import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { RoutineActiveFlow, RoutineStep } from '@/lib/routineDataSchema';

const mocks = vi.hoisted(() => ({ speak: vi.fn(), prepareSpeech: vi.fn() }));
vi.mock('@/lib/speech', () => ({ speak: mocks.speak, prepareSpeech: mocks.prepareSpeech }));

import PictureRoutine from './PictureRoutine';

const step = (key: string, status: RoutineStep['status'], extra: Partial<RoutineStep> = {}): RoutineStep => ({
    key, label: key, icon_key: key, is_checkpoint: false, is_checklist: false, status, gold: 0, exp: 0, ...extra,
});
const flow = (steps: RoutineStep[]): RoutineActiveFlow => ({
    started: true, title: '帰ってから寝るまで', checkpoint_time: '17:30', current_step_index: 0, in_free_time: false,
    is_complete: false, bonus_gold: 0, bonus_exp: 0, preview_bonus_gold: 0, bonus_full_gold: 150,
    leveled_up: false, new_level: null, granted_gold: 0, granted_exp: 0, steps,
});
const free = (status: RoutineStep['status']) => step('free', status, { is_checkpoint: true });
const night = (...statuses: RoutineStep['status'][]) =>
    ['dinner', 'bath', 'nightteeth'].map((key, i) => step(key, statuses[i], { is_checklist: true, can_undo: statuses[i] === 'done' }));

// 声は、記録の結果を待ってから出る。
const settle = () => act(async () => { await Promise.resolve(); });

beforeEach(() => { vi.useFakeTimers(); mocks.speak.mockClear(); });
afterEach(() => { cleanup(); vi.useRealTimers(); });

describe('PictureRoutine', () => {
    it('昼は今やるもの1つだけを押せて、押すと声でほめる', async () => {
        const onCompleteStep = vi.fn();
        render(<PictureRoutine
            flow={flow([step('handwash', 'done'), step('homework', 'current'), free('locked'), ...night('locked', 'locked', 'locked')])}
            onCompleteStep={onCompleteStep}
        />);
        expect(screen.getAllByRole('button')).toHaveLength(1);
        fireEvent.click(screen.getByRole('button', { name: 'なぞりがき' }));
        expect(onCompleteStep).toHaveBeenCalledWith('homework');
        await settle();
        expect(mocks.speak).toHaveBeenCalledWith('なぞりがき、できたね！');
    });

    it('自由時間のあいだは道のりだけで、押すものは無い', () => {
        render(<PictureRoutine flow={flow([step('homework', 'done'), free('current'), ...night('locked', 'locked', 'locked')])} onCompleteStep={vi.fn()} />);
        expect(screen.queryByRole('button')).not.toBeInTheDocument();
    });

    it('夜は全部の絵を好きな順に押せて、昼にやり残したものも押せる', async () => {
        const onCompleteStep = vi.fn();
        const onUndoStep = vi.fn();
        render(<PictureRoutine
            flow={flow([step('homework', 'remind'), free('remind'), ...night('done', 'done', 'current'), step('sleep', 'locked')])}
            onCompleteStep={onCompleteStep}
            onUndoStep={onUndoStep}
        />);
        expect(screen.getAllByRole('button').map((b) => b.getAttribute('aria-label')))
            .toEqual(['ばんごはん', 'おふろ', 'はみがき', 'なぞりがき']);
        fireEvent.click(screen.getByRole('button', { name: 'はみがき' }));
        await settle();
        expect(mocks.speak).toHaveBeenCalledWith('はみがき、できたね！ ぜんぶ できた！');
        vi.advanceTimersByTime(1000);
        fireEvent.click(screen.getByRole('button', { name: 'ばんごはん' })); // 花丸を外すときは、ほめない
        expect(onCompleteStep.mock.calls).toEqual([['nightteeth']]);
        expect(onUndoStep.mock.calls).toEqual([['dinner']]);
        await settle();
        expect(mocks.speak).toHaveBeenCalledTimes(1);
    });

    it('なぞりがきが残っているあいだは「ねんね」を出さない(押すと、その日はもう遊べなくなるため)', () => {
        const at = (homework: RoutineStep['status']) => (
            <PictureRoutine
                flow={flow([step('homework', homework), free('remind'), ...night('done', 'done', 'done'), step('sleep', 'current')])}
                onCompleteStep={vi.fn()}
            />
        );
        const { rerender } = render(at('remind'));
        expect(screen.queryByRole('button', { name: 'ねんね' })).not.toBeInTheDocument();
        expect(screen.getByRole('button', { name: 'なぞりがき' })).toBeInTheDocument();
        rerender(at('done'));
        expect(screen.getByRole('button', { name: 'ねんね' })).toBeInTheDocument();
    });

    it('間違えて押したら、道のりの花丸の絵を押して戻せる', async () => {
        const onCompleteStep = vi.fn();
        const onUndoStep = vi.fn();
        render(<PictureRoutine
            flow={flow([step('handwash', 'done', { can_undo: true }), step('homework', 'current'), free('locked'), ...night('locked', 'locked', 'locked')])}
            onCompleteStep={onCompleteStep}
            onUndoStep={onUndoStep}
        />);
        fireEvent.click(screen.getByRole('button', { name: 'てを あらう（もどす）' }));
        expect(onUndoStep).toHaveBeenCalledWith('handwash');
        expect(onCompleteStep).not.toHaveBeenCalled();
        await settle();
        expect(mocks.speak).toHaveBeenCalledWith('てを あらう、もどしたよ');
    });

    it('夜に押した昼のやり残しは残り、もう一度押すと戻せる', () => {
        const onUndoStep = vi.fn();
        const at = (homework: RoutineStep) => (
            <PictureRoutine flow={flow([homework, free('remind'), ...night('done', 'current', 'current')])} onCompleteStep={vi.fn()} onUndoStep={onUndoStep} />
        );
        const { rerender } = render(at(step('homework', 'remind')));
        fireEvent.click(screen.getByRole('button', { name: 'なぞりがき' }));
        rerender(at(step('homework', 'done', { can_undo: true })));
        vi.advanceTimersByTime(1000);
        fireEvent.click(screen.getByRole('button', { name: 'なぞりがき' }));
        expect(onUndoStep).toHaveBeenCalledWith('homework');
    });

    it('連打しても1回だけ数える', () => {
        const onCompleteStep = vi.fn();
        const { rerender } = render(<PictureRoutine flow={flow([step('handwash', 'current'), step('snack', 'locked'), free('locked')])} onCompleteStep={onCompleteStep} />);
        fireEvent.click(screen.getByRole('button'));
        // 同じ場所に出た次の絵を、同じ勢いで押してしまわない
        rerender(<PictureRoutine flow={flow([step('handwash', 'done'), step('snack', 'current'), free('locked')])} onCompleteStep={onCompleteStep} />);
        fireEvent.click(screen.getByRole('button'));
        expect(onCompleteStep).toHaveBeenCalledTimes(1);
        vi.advanceTimersByTime(1000);
        fireEvent.click(screen.getByRole('button'));
        expect(onCompleteStep).toHaveBeenLastCalledWith('snack');
    });

    it('今日は出さないステップを隠す', () => {
        const checklist = { is_checklist: true };
        render(<PictureRoutine flow={flow([step('meal', 'current', checklist), step('print', 'done', { ...checklist, hidden: true }), free('locked')])} onCompleteStep={vi.fn()} compact />);
        expect(screen.getAllByRole('button')).toHaveLength(1);
    });

    it('記録に失敗したら、ほめずに、もう一度押してもらう', async () => {
        render(<PictureRoutine
            flow={flow([step('homework', 'current'), free('locked'), ...night('locked', 'locked', 'locked')])}
            onCompleteStep={() => Promise.resolve({ success: false })}
        />);
        fireEvent.click(screen.getByRole('button', { name: 'なぞりがき' }));
        await settle();
        expect(mocks.speak.mock.calls).toEqual([['もういちど おしてね']]);
    });

    it('「ねんね」を押した後は花丸の絵だけが残り、押すと戻せる', () => {
        const onUndoStep = vi.fn();
        const done = { ...flow([step('homework', 'done'), free('done'), ...night('done', 'done', 'done'), step('sleep', 'done', { can_undo: true })]), is_complete: true };
        render(<PictureRoutine flow={done} onCompleteStep={vi.fn()} onUndoStep={onUndoStep} />);
        expect(screen.getAllByRole('button')).toHaveLength(1);
        fireEvent.click(screen.getByRole('button', { name: 'ねんね（もどす）' }));
        expect(onUndoStep).toHaveBeenCalledWith('sleep');
    });
});
