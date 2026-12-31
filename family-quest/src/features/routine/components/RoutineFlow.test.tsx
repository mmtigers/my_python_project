import { render, screen, cleanup, fireEvent } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import RoutineFlow, { RoutineFreeTimeBanner } from './RoutineFlow';
import { RoutineActiveFlow, RoutineStep } from '@/lib/routineDataSchema';
import { getStepArt } from '../routineArt';

vi.mock('../routineArt', () => ({ getStepArt: vi.fn() }));

const amFlow: RoutineActiveFlow = {
    started: true,
    title: '起きてから出発まで',
    checkpoint_time: '07:50',
    current_step_index: 0,
    in_free_time: false,
    is_complete: false,
    bonus_gold: 0,
    bonus_exp: 0,
    preview_bonus_gold: 50,
    bonus_full_gold: 150,
    leveled_up: false,
    new_level: null,
    granted_gold: 0,
    granted_exp: 0,
    steps: [
        { key: 'wash', label: '顔を洗う', icon_key: 'wash', is_checkpoint: false, is_checklist: true, status: 'done', can_undo: true, gold: 0, exp: 0 },
        { key: 'meal', label: '朝ごはん', icon_key: 'meal', is_checkpoint: false, is_checklist: true, status: 'current', gold: 0, exp: 0 },
        { key: 'clothes', label: '着替える', icon_key: 'clothes', is_checkpoint: false, is_checklist: true, status: 'remind', gold: 0, exp: 0 },
        { key: 'free', label: '自由時間', icon_key: 'free', is_checkpoint: true, is_checklist: false, status: 'locked', gold: 0, exp: 0 },
    ],
};

describe('RoutineFlow', () => {
    afterEach(() => cleanup());

    it('renders checklist items as tappable rows that call onCompleteStep with their key', () => {
        const onCompleteStep = vi.fn();
        render(<RoutineFlow flowKey="am" flow={amFlow} onCompleteStep={onCompleteStep} />);

        expect(screen.getByText('朝ごはん')).toBeInTheDocument();
        fireEvent.click(screen.getByRole('button', { name: /朝ごはん/ }));
        expect(onCompleteStep).toHaveBeenCalledWith('meal');
    });

    it('lets an already-checked checklist item be tapped again to toggle it off', () => {
        const onCompleteStep = vi.fn();
        const onUndoStep = vi.fn();
        render(<RoutineFlow flowKey="am" flow={amFlow} onCompleteStep={onCompleteStep} onUndoStep={onUndoStep} />);

        fireEvent.click(screen.getByRole('button', { name: /顔を洗う/ }));
        expect(onUndoStep).toHaveBeenCalledWith('wash');
        expect(onCompleteStep).not.toHaveBeenCalled();
    });

    it('続けて2回押しても、付けたばかりのチェックを外さない(少し待てば外せる)', () => {
        let now = 10_000;
        const clock = vi.spyOn(performance, 'now').mockImplementation(() => now);
        const onCompleteStep = vi.fn();
        const onUndoStep = vi.fn();
        const checked: RoutineActiveFlow = {
            ...amFlow,
            steps: amFlow.steps.map((s) => (s.key === 'meal' ? { ...s, status: 'done', can_undo: true } : s)),
        };
        const view = (flow: RoutineActiveFlow, busy: boolean) =>
            <RoutineFlow flowKey="am" flow={flow} onCompleteStep={onCompleteStep} onUndoStep={onUndoStep} isCompleting={busy} />;
        const tapMeal = () => {
            const event = new MouseEvent('click', { bubbles: true });
            Object.defineProperty(event, 'timeStamp', { value: now });
            fireEvent(screen.getByRole('button', { name: /朝ごはん/ }), event);
        };
        const { rerender } = render(view(amFlow, false));
        tapMeal();
        rerender(view(amFlow, true));
        now += 2000; // 返事が遅れて届く
        rerender(view(checked, false));
        now += 400;
        tapMeal();
        expect(onCompleteStep).toHaveBeenCalledTimes(1);
        expect(onUndoStep).not.toHaveBeenCalled();
        now += 800;
        tapMeal();
        expect(onUndoStep).toHaveBeenCalledWith('meal');
        clock.mockRestore();
    });

    it('hides a step the server marked hidden (weekday-skipped holiday-only item)', () => {
        const flow: RoutineActiveFlow = {
            ...amFlow,
            steps: [
                ...amFlow.steps.slice(0, 3),
                { key: 'print', label: '朝のプリント1枚', icon_key: 'print', is_checkpoint: false, is_checklist: true, hidden: true, status: 'done', gold: 0, exp: 0 },
                amFlow.steps[3],
            ],
        };
        render(<RoutineFlow flowKey="am" flow={flow} onCompleteStep={vi.fn()} />);
        expect(screen.queryByText('朝のプリント1枚')).not.toBeInTheDocument();
        expect(screen.getByText('朝ごはん')).toBeInTheDocument();
    });

    it('shows the live departure-bonus preview alongside the checklist', () => {
        render(<RoutineFlow flowKey="am" flow={amFlow} onCompleteStep={vi.fn()} />);
        expect(screen.getByText('ボーナス 50 / 150')).toBeInTheDocument();
    });

    it('shows the gentle "まだだよ" reminder for a forced-skipped step instead of a penalty', () => {
        render(<RoutineFlow flowKey="am" flow={amFlow} onCompleteStep={vi.fn()} />);
        expect(screen.getByText('まだだよ')).toBeInTheDocument();
        expect(screen.getByText('着替える')).toBeInTheDocument();
    });

    it('shows the checkpoint time on the checkpoint segment', () => {
        render(<RoutineFlow flowKey="am" flow={amFlow} onCompleteStep={vi.fn()} />);
        expect(screen.getByText('07:50')).toBeInTheDocument();
    });

    it('renders nothing once the flow has not started today', () => {
        const { container } = render(
            <RoutineFlow flowKey="am" flow={{ started: false, title: '起きてから出発まで' }} onCompleteStep={vi.fn()} />
        );
        expect(container).toBeEmptyDOMElement();
    });

    it('shows a completion card once every step is done', () => {
        render(<RoutineFlow flowKey="am" flow={{ ...amFlow, is_complete: true }} onCompleteStep={vi.fn()} />);
        expect(screen.getByText('起きてから出発まで・完了！')).toBeInTheDocument();
    });

    it('hands off to the free-time banner during in_free_time instead of showing the rail', () => {
        render(<RoutineFlow flowKey="am" flow={{ ...amFlow, in_free_time: true }} onCompleteStep={vi.fn()} />);
        expect(screen.getByText('自由時間中')).toBeInTheDocument();
        expect(screen.queryByText('着替える')).not.toBeInTheDocument();
    });
});

// 寝る準備(晩ごはん・お風呂・着替え・歯磨き)はチェックポイント(自由時間)より後に
// 置かれたチェックリスト。amの朝の準備(チェックポイントより前)と異なり、出発
// ボーナスとは無関係になるため、ボーナス表示チップが出ないことも合わせて確認する。
const pmFlow: RoutineActiveFlow = {
    started: true,
    title: '帰ってから寝るまで',
    checkpoint_time: '17:30',
    current_step_index: 5,
    in_free_time: false,
    is_complete: false,
    bonus_gold: 150,
    bonus_exp: 30,
    preview_bonus_gold: 150,
    bonus_full_gold: 150,
    leveled_up: false,
    new_level: null,
    granted_gold: 0,
    granted_exp: 0,
    steps: [
        { key: 'handwash', label: '手洗い・うがい', icon_key: 'handwash', is_checkpoint: false, is_checklist: false, status: 'done', gold: 0, exp: 0 },
        { key: 'snack', label: 'おやつ休憩', icon_key: 'snack', is_checkpoint: false, is_checklist: false, status: 'done', gold: 0, exp: 0 },
        { key: 'homework', label: '宿題', icon_key: 'homework', is_checkpoint: false, is_checklist: false, status: 'done', gold: 0, exp: 0 },
        { key: 'tomorrow_prep', label: '明日の準備', icon_key: 'tomorrow_prep', is_checkpoint: false, is_checklist: false, status: 'done', gold: 0, exp: 0 },
        { key: 'free', label: '自由時間', icon_key: 'free', is_checkpoint: true, is_checklist: false, status: 'done', gold: 0, exp: 0 },
        { key: 'dinner', label: '晩ごはん', icon_key: 'meal', is_checkpoint: false, is_checklist: true, status: 'current', gold: 0, exp: 0 },
        { key: 'bath', label: 'お風呂', icon_key: 'bath', is_checkpoint: false, is_checklist: true, status: 'done', gold: 0, exp: 0 },
        { key: 'nightclothes', label: '着替え', icon_key: 'clothes', is_checkpoint: false, is_checklist: true, status: 'current', gold: 0, exp: 0 },
        { key: 'nightteeth', label: '歯磨き', icon_key: 'teeth', is_checkpoint: false, is_checklist: true, status: 'current', gold: 0, exp: 0 },
    ],
};

describe('RoutineFlow (pm evening checklist)', () => {
    afterEach(() => cleanup());

    it('renders the checklist block after the preceding path steps, not always first', () => {
        render(<RoutineFlow flowKey="pm" flow={pmFlow} onCompleteStep={vi.fn()} />);
        const labels = screen.getAllByText(/手洗い・うがい|自由時間|晩ごはん/).map((el) => el.textContent);
        // '自由時間'(チェックポイント直前の一本道)は寝る準備チェックリストより前に描画される。
        expect(labels.indexOf('自由時間')).toBeLessThan(labels.indexOf('晩ごはん'));
    });

    it('lets night checklist items be tapped in any order', () => {
        const onCompleteStep = vi.fn();
        render(<RoutineFlow flowKey="pm" flow={pmFlow} onCompleteStep={onCompleteStep} />);
        fireEvent.click(screen.getByRole('button', { name: /歯磨き/ }));
        expect(onCompleteStep).toHaveBeenCalledWith('nightteeth');
    });

    it('does not show a departure-bonus chip for a checklist positioned after the checkpoint', () => {
        render(<RoutineFlow flowKey="pm" flow={pmFlow} onCompleteStep={vi.fn()} />);
        expect(screen.queryByText(/ボーナス/)).not.toBeInTheDocument();
    });
});

describe('RoutineFreeTimeBanner', () => {
    afterEach(() => cleanup());

    it('shows the checkpoint time as the next transition', () => {
        render(<RoutineFreeTimeBanner flowKey="am" flow={{ ...amFlow, in_free_time: true }} />);
        expect(screen.getByText('07:50 になったら つぎへ すすむよ')).toBeInTheDocument();
    });

    it('renders nothing when not currently in free time', () => {
        const { container } = render(<RoutineFreeTimeBanner flowKey="am" flow={amFlow} />);
        expect(container).toBeEmptyDOMElement();
    });
});

// 大人用フロー(routine_data.py DAD/MOM_ROUTINE_FLOWS)では、デイリークエストから
// すごろくへ寄せたステップだけが個別の即時報酬(gold/exp)を持つ。ここではママの
// 「夕食を作る」(旧クエスト id=21 から移設)を持つpmフローを使う。
const momPmFlow: RoutineActiveFlow = {
    started: true,
    title: '帰ってから寝るまで',
    checkpoint_time: '17:30',
    current_step_index: 2,
    in_free_time: false,
    is_complete: false,
    bonus_gold: 0,
    bonus_exp: 0,
    preview_bonus_gold: 75,
    bonus_full_gold: 150,
    leveled_up: false,
    new_level: null,
    granted_gold: 0,
    granted_exp: 0,
    steps: [
        { key: 'handwash', label: '帰宅・手洗い', icon_key: 'handwash', is_checkpoint: false, is_checklist: false, status: 'done', gold: 0, exp: 0 },
        { key: 'snack', label: 'ひと休み', icon_key: 'snack', is_checkpoint: false, is_checklist: false, status: 'done', gold: 0, exp: 0 },
        { key: 'cook_dinner', label: '夕食を作る', icon_key: 'kitchen', is_checkpoint: false, is_checklist: false, status: 'current', gold: 150, exp: 150 },
        { key: 'free', label: '自由時間', icon_key: 'free', is_checkpoint: true, is_checklist: false, status: 'locked', gold: 0, exp: 0 },
    ],
};

describe('RoutineFlow step rewards (adult flows)', () => {
    afterEach(() => cleanup());

    it('shows the step reward next to steps that carry one', () => {
        render(<RoutineFlow flowKey="pm" flow={momPmFlow} onCompleteStep={vi.fn()} />);

        // 報酬チップを持つのは「今ここ」の夕食を作るのみ。
        expect(screen.getAllByText('150')).toHaveLength(1);
    });

    it('shows no reward chip for steps without a step reward', () => {
        render(<RoutineFlow flowKey="pm" flow={momPmFlow} onCompleteStep={vi.fn()} />);

        expect(screen.getByText('ひと休み')).toBeInTheDocument();
        expect(screen.queryByText('0')).not.toBeInTheDocument();
    });

    it('still reports completion of a rewarded step through onCompleteStep', () => {
        const onCompleteStep = vi.fn();
        render(<RoutineFlow flowKey="pm" flow={momPmFlow} onCompleteStep={onCompleteStep} />);

        fireEvent.click(screen.getByRole('button', { name: '完了！' }));
        expect(onCompleteStep).toHaveBeenCalledWith('cook_dinner');
    });

    // 締切を過ぎて「まだだよ」になった一本道のステップは、後から終わらせれば
    // 完了報告できる(サーバー側の追いつき完了)。
    const catchUpFlow: RoutineActiveFlow = {
        ...pmFlow,
        current_step_index: 3,
        steps: [
            { key: 'handwash', label: '手洗い・うがい', icon_key: 'handwash', is_checkpoint: false, is_checklist: false, status: 'done', gold: 0, exp: 0 },
            { key: 'homework', label: '宿題', icon_key: 'homework', is_checkpoint: false, is_checklist: false, status: 'remind', gold: 0, exp: 0 },
            { key: 'free', label: '自由時間', icon_key: 'free', is_checkpoint: true, is_checklist: false, status: 'remind', gold: 0, exp: 0 },
            { key: 'dinner', label: '晩ごはん', icon_key: 'meal', is_checkpoint: false, is_checklist: true, status: 'current', gold: 0, exp: 0 },
        ],
    };

    it('offers a catch-up button on a reminded step and reports it with its key', () => {
        const onCompleteStep = vi.fn();
        render(<RoutineFlow flowKey="pm" flow={catchUpFlow} onCompleteStep={onCompleteStep} />);

        fireEvent.click(screen.getByRole('button', { name: 'いまやった！' }));
        expect(onCompleteStep).toHaveBeenCalledWith('homework');
    });

    it('does not offer a catch-up button on the checkpoint step itself', () => {
        render(<RoutineFlow flowKey="pm" flow={catchUpFlow} onCompleteStep={vi.fn()} />);

        // 「まだだよ」は宿題と自由時間の2つに付くが、ボタンは宿題の1つだけ。
        expect(screen.getAllByText('まだだよ')).toHaveLength(2);
        expect(screen.getAllByRole('button', { name: 'いまやった！' })).toHaveLength(1);
    });

    // Issue #718: 大人(role_adult)には「まだだよ」を出さない。
    // 大人のフローは締切(17:30)に間に合うことが実質なく(パパは20時まで勤務)、
    // 毎平日かならずオレンジの警告が並ぶだけになるため。
    it('hides the "まだだよ" reminder for an adult', () => {
        render(<RoutineFlow flowKey="pm" flow={catchUpFlow} onCompleteStep={vi.fn()} isAdult />);
        expect(screen.queryByText('まだだよ')).not.toBeInTheDocument();
    });

    it('still offers the catch-up button to an adult', () => {
        // ★これが本 Issue で最も壊しやすい点。サーバー側 complete_step の
        // is_catch_up 判定も status === 'remind' を見ているため、状態そのものを
        // 変えて「まだだよ」を消すと、帰宅後に「いまやった！」を押す経路ごと壊れ、
        // ママの「夕食を作る」の個別報酬(150G/150EXP)も受け取れなくなる。
        // 表示だけを抑える実装であることをここで固定する。
        const onCompleteStep = vi.fn();
        render(<RoutineFlow flowKey="pm" flow={catchUpFlow} onCompleteStep={onCompleteStep} isAdult />);

        fireEvent.click(screen.getByRole('button', { name: 'いまやった！' }));
        expect(onCompleteStep).toHaveBeenCalledWith('homework');
    });

    it('still shows the "まだだよ" reminder for a child (default)', () => {
        // isAdult を省略したときに子ども向けの挙動が既定であること(退行防止)。
        render(<RoutineFlow flowKey="pm" flow={catchUpFlow} onCompleteStep={vi.fn()} />);
        expect(screen.getAllByText('まだだよ')).toHaveLength(2);
    });
});

describe('押し間違いを戻す', () => {
    const step = (key: string, over: Partial<RoutineStep>): RoutineStep => ({
        key, label: key, icon_key: key, is_checkpoint: false, is_checklist: false, status: 'done', gold: 0, exp: 0, ...over,
    });

    it('終えたステップの「もどす」と、自由時間中の「もどす」(最後の1つ)から戻せる', () => {
        const onUndoStep = vi.fn();
        const steps = [
            step('handwash', { can_undo: true }), step('homework', { can_undo: true }), step('snack', { can_undo: false }),
            step('piano', { status: 'current' }), step('free', { is_checkpoint: true, status: 'locked' }),
        ];
        const { rerender } = render(<RoutineFlow flowKey="pm" flow={{ ...amFlow, steps }} onCompleteStep={vi.fn()} onUndoStep={onUndoStep} />);
        expect(screen.getAllByRole('button', { name: /もどす$/ })).toHaveLength(2);
        fireEvent.click(screen.getByRole('button', { name: 'handwashを もどす' }));
        rerender(<RoutineFreeTimeBanner flowKey="pm" flow={{ ...amFlow, steps, in_free_time: true }} onUndoStep={onUndoStep} />);
        fireEvent.click(screen.getByRole('button', { name: 'homeworkを もどす' }));
        expect(onUndoStep.mock.calls).toEqual([['handwash'], ['homework']]);
    });

});

describe('RoutineFlow (road: 昼の道のり)', () => {
    afterEach(() => cleanup());

    const step = (key: string, over: Partial<RoutineStep>): RoutineStep => ({
        key, label: key, icon_key: key, is_checkpoint: false, is_checklist: false, status: 'done', gold: 0, exp: 0, ...over,
    });
    // 休日。手洗いは出番が無くて最初から済みで、明日の準備も繰り越しで済みになっている。
    const steps = [
        step('handwash', {}), step('homework', { label: '宿題', can_undo: true }), step('piano', { label: 'ピアノの練習', status: 'current' }),
        step('free', { label: '自由時間', is_checkpoint: true, status: 'locked' }),
        step('dinner', { label: '晩ごはん', is_checklist: true, status: 'locked' }), step('tomorrow_prep', { label: '明日の準備', is_checklist: true }),
    ];
    const day: RoutineActiveFlow = { ...pmFlow, checkpoint_time: '18:00', current_step_index: 2, steps };

    it('昼は今やること1つだけを出し、続けて押しても1回しか送らない', () => {
        const onCompleteStep = vi.fn();
        render(<RoutineFlow road flowKey="pm" flow={day} onCompleteStep={onCompleteStep} />);
        expect(screen.getByText('ピアノの練習')).toBeInTheDocument();
        expect(screen.queryByText('宿題')).not.toBeInTheDocument();
        expect(screen.queryByText('明日の準備')).not.toBeInTheDocument();
        expect(screen.queryByRole('button', { name: /handwash/ })).not.toBeInTheDocument();
        fireEvent.click(screen.getByRole('button', { name: 'できた！' }));
        fireEvent.click(screen.getByRole('button', { name: 'できた！' }));
        expect(onCompleteStep.mock.calls).toEqual([['piano']]);
    });

    it('自由時間は終わりの時刻を出し、終わったマークから戻せる', () => {
        const onUndoStep = vi.fn();
        const free = steps.map((s) => (s.key === 'piano' ? { ...s, status: 'done' as const, can_undo: true } : s.key === 'free' ? { ...s, status: 'current' as const } : s));
        render(<RoutineFreeTimeBanner road flowKey="pm" flow={{ ...day, steps: free, current_step_index: 3, in_free_time: true }} onUndoStep={onUndoStep} />);
        expect(screen.getByText('18:00 まで')).toBeInTheDocument();
        expect(screen.queryByRole('button', { name: 'できた！' })).not.toBeInTheDocument();
        fireEvent.click(screen.getByRole('button', { name: '宿題を もどす' }));
        expect(onUndoStep).toHaveBeenCalledWith('homework');
    });

    it('その場でもらえるゴールドがあるステップは、金額も出す(ママの「夕食を作る」)', () => {
        const paid = steps.map((s) => (s.key === 'piano' ? { ...s, label: '夕食を作る', gold: 150 } : s));
        render(<RoutineFlow road isAdult flowKey="pm" flow={{ ...day, steps: paid }} onCompleteStep={vi.fn()} />);
        expect(screen.getByText('夕食を作る')).toBeInTheDocument();
        expect(screen.getByText('150')).toBeInTheDocument();
    });

    it('朝は、今までどおりのチェックリスト', () => {
        render(<RoutineFlow road flowKey="am" flow={amFlow} onCompleteStep={vi.fn()} />);
        expect(screen.getByText(/できたらチェック/)).toBeInTheDocument();
    });
});

describe('RoutineFlow (road: 夜のタイル)', () => {
    afterEach(() => cleanup());

    // 宿題はやり残し、おやつ休憩は昼に終えたもの、手洗いは今日は出番の無いもの。
    const nightSteps = (patch: Record<string, Partial<RoutineStep>> = {}): RoutineStep[] => pmFlow.steps.map((s) => ({
        ...s,
        ...{ snack: { can_undo: true }, homework: { status: 'remind' as const }, bath: { can_undo: true } }[s.key],
        ...patch[s.key],
    }));
    const night: RoutineActiveFlow = { ...pmFlow, steps: nightSteps() };
    const names = () => screen.getAllByRole('button').map((b) => b.textContent);

    it('寝る準備と昼のやり残しを同じ並びで出し、押すと完了・済みは押すと戻る', () => {
        const onCompleteStep = vi.fn();
        const onUndoStep = vi.fn();
        render(<RoutineFlow road flowKey="pm" flow={night} onCompleteStep={onCompleteStep} onUndoStep={onUndoStep} artOwner="son" />);

        expect(names()).toEqual(['晩ごはん', 'お風呂', '着替え', '歯磨き', '宿題', 'おやつ休憩']);
        expect(screen.queryByText(/まだだよ/)).toBeNull();
        expect(screen.queryByText('自由時間')).toBeNull();

        fireEvent.click(screen.getByRole('button', { name: /宿題/ }));
        expect(onCompleteStep).toHaveBeenCalledWith('homework');
        const bath = screen.getByRole('button', { name: /お風呂/ });
        expect(bath).toHaveAttribute('aria-pressed', 'true');
        fireEvent.click(bath);
        expect(onUndoStep).toHaveBeenCalledWith('bath');
        expect(onCompleteStep).toHaveBeenCalledTimes(1);
    });

    it('全部終えた後もタイルが残り、続けて2回押しても付けたばかりのチェックを外さない', () => {
        let now = 10_000;
        const clock = vi.spyOn(performance, 'now').mockImplementation(() => now);
        const onCompleteStep = vi.fn();
        const onUndoStep = vi.fn();
        const done = { status: 'done' as const, can_undo: true };
        const view = (teeth: Partial<RoutineStep>, is_complete: boolean) => (
            <RoutineFlow
                road flowKey="pm" onCompleteStep={onCompleteStep} onUndoStep={onUndoStep}
                flow={{ ...night, is_complete, steps: nightSteps({ dinner: done, nightclothes: done, nightteeth: teeth }) }}
            />
        );
        const tap = (name: RegExp) => {
            const event = new MouseEvent('click', { bubbles: true });
            Object.defineProperty(event, 'timeStamp', { value: now });
            fireEvent(screen.getByRole('button', { name }), event);
        };
        const { rerender } = render(view({}, false));
        now += 1000;
        tap(/歯磨き/);
        expect(onCompleteStep.mock.calls).toEqual([['nightteeth']]);
        rerender(view(done, true));
        expect(names()).toEqual(['晩ごはん', 'お風呂', '着替え', '歯磨き', '宿題', 'おやつ休憩']);
        now += 400;
        tap(/歯磨き/);
        expect(onUndoStep).not.toHaveBeenCalled();
        now += 800;
        tap(/歯磨き/);
        tap(/宿題/);
        expect(onUndoStep.mock.calls).toEqual([['nightteeth']]);
        expect(onCompleteStep).toHaveBeenLastCalledWith('homework');
        clock.mockRestore();
    });

    it('やり残しを押しても並びは動かず、人を切り替えたらその人の並びになる', () => {
        const view = (owner: string, flow: RoutineActiveFlow) => (
            <RoutineFlow road flowKey="pm" flow={flow} onCompleteStep={vi.fn()} onUndoStep={vi.fn()} artOwner={owner} />
        );
        const { rerender } = render(view('son', night));
        const before = names();
        rerender(view('son', { ...night, steps: nightSteps({ homework: { status: 'done', can_undo: true } }) }));
        expect(names()).toEqual(before);

        rerender(view('mom', { ...night, steps: nightSteps({
            snack: { status: 'remind', can_undo: false }, homework: { status: 'done', can_undo: true },
        }) }));
        expect(names()).toEqual(['晩ごはん', 'お風呂', '着替え', '歯磨き', 'おやつ休憩', '宿題']);
    });

    it('やり残しも全部終えたときだけ「ぜんぶ できた！」を出す', () => {
        const done = { status: 'done' as const, can_undo: true };
        const allNight = { dinner: done, nightclothes: done, nightteeth: done };
        const view = (steps: RoutineStep[], is_complete: boolean) => (
            <RoutineFlow road flowKey="pm" flow={{ ...night, is_complete, steps }} onCompleteStep={vi.fn()} artOwner="son" />
        );
        const { rerender } = render(view(nightSteps(), false));
        expect(screen.queryByText(/ぜんぶ できた/)).toBeNull();
        rerender(view(nightSteps(allNight), true));
        expect(screen.queryByText(/ぜんぶ できた/)).toBeNull();
        rerender(view(nightSteps({ ...allNight, homework: done }), true));
        expect(screen.getByRole('status')).toHaveTextContent('ぜんぶ できた！');
    });

    it('全部終えた直後は、並びが下がっても隣のチェックを外さない', () => {
        const onUndoStep = vi.fn();
        const clock = vi.spyOn(performance, 'now').mockReturnValue(10_000);
        const done = { status: 'done' as const, can_undo: true };
        const steps = nightSteps({ dinner: done, nightclothes: done, nightteeth: done, homework: done });
        const view = (isCompleting: boolean) => (
            <RoutineFlow road flowKey="pm" flow={{ ...night, is_complete: true, steps }} onCompleteStep={vi.fn()} onUndoStep={onUndoStep} isCompleting={isCompleting} artOwner="son" />
        );
        const { rerender } = render(view(true));
        rerender(view(false));
        const tap = (at: number) => {
            const event = new MouseEvent('click', { bubbles: true });
            Object.defineProperty(event, 'timeStamp', { value: at });
            fireEvent(screen.getByRole('button', { name: /お風呂/ }), event);
        };
        tap(10_300);
        expect(onUndoStep).not.toHaveBeenCalled();
        tap(11_000);
        expect(onUndoStep).toHaveBeenCalledWith('bath');
        clock.mockRestore();
    });

    it('その人の絵のファイルがあるステップだけ、マークの代わりに絵を出す', () => {
        vi.mocked(getStepArt).mockImplementation((name, owner) => (owner === 'son' && name === 'dinner' ? '/son-dinner.webp' : undefined));
        const { container } = render(<RoutineFlow road flowKey="pm" flow={night} onCompleteStep={vi.fn()} artOwner="son" />);
        const images = [...container.querySelectorAll('img')];
        expect(images.map((img) => img.getAttribute('src'))).toEqual(['/son-dinner.webp']);
        expect(screen.getByRole('button', { name: /晩ごはん/ })).toContainElement(images[0]);
        vi.mocked(getStepArt).mockReset();
    });
});
