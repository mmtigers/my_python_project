// 「きょうのすごろく」の、文字が読めない子用の画面。すすみ方は RoutineFlow と同じで、見せ方だけを
// 「大きな絵を押すと、花丸が付いて声が出る」に変えている。
import React, { useRef, useState } from 'react';
import { RoutineActiveFlow, RoutineFlowState, RoutineStep } from '@/lib/routineDataSchema';
import { getStepPicture } from '@/lib/pictureUi';
import { prepareSpeech, speak } from '@/lib/speech';
import StepArt from './StepArt';

type SendStep = (stepKey: string) => void | Promise<{ success: boolean }>;

interface PictureRoutineProps {
    flow: RoutineFlowState;
    onCompleteStep: SendStep;
    // 押し間違えた完了を取り消す。
    onUndoStep?: SendStep;
    isCompleting?: boolean;
    // 横画面の4人パネル用に小さく表示する。
    compact?: boolean;
}

// 続けて押したときに、付けたばかりの花丸を外したり、同じ場所に出た次の絵まで押したりしないための間隔。
const REPEAT_TAP_MS = 800;

const PictureTile: React.FC<{
    step: RoutineStep;
    size: 'normal' | 'compact' | 'hero';
    disabled: boolean;
    onTap: (step: RoutineStep) => void;
}> = ({ step, size, disabled, onTap }) => {
    const { art, word } = getStepPicture(step);
    const isDone = step.status === 'done';
    return (
        <button
            type="button"
            aria-label={word}
            aria-pressed={isDone}
            disabled={disabled}
            onClick={() => onTap(step)}
            className={`relative block w-full rounded-3xl border-4 p-1 transition-transform active:scale-95 ${size === 'hero' ? 'mx-auto max-w-[15rem]' : ''} ${isDone
                ? 'bg-amber-200 border-yellow-400'
                : 'bg-amber-50 border-white'}`}
        >
            <span className="block aspect-square overflow-hidden rounded-2xl"><StepArt name={art} /></span>
            <span className="block py-0.5 text-xs font-bold text-gray-600">{word}</span>
            {isDone && (
                <span aria-hidden="true" className={`absolute right-0 top-0 leading-none ${size === 'compact' ? 'text-4xl' : 'text-6xl'}`}>💮</span>
            )}
        </button>
    );
};

/** 昼の道のり。どこまで来たかと、次に何があるかを小さな絵で見せる。何の絵か分かるよう、まだのものも色は残す。
 * 花丸の付いた絵は、押すと取り消せる。 */
const PictureRoad: React.FC<{
    steps: RoutineStep[];
    compact: boolean;
    disabled: boolean;
    onUndo: (step: RoutineStep) => void;
}> = ({ steps, compact, disabled, onUndo }) => (
    <div className="flex items-center justify-center gap-1.5">
        {steps.map((step, index) => (
            <React.Fragment key={step.key}>
                {index > 0 && <span aria-hidden="true" className="h-1 w-2 rounded bg-gray-500" />}
                <button
                    type="button"
                    aria-label={`${getStepPicture(step).word}（もどす）`}
                    aria-hidden={!step.can_undo}
                    disabled={disabled || !step.can_undo}
                    onClick={() => onUndo(step)}
                    className={`relative block ${compact ? 'h-10 w-10' : 'h-16 w-16'} ${{
                        done: '',
                        current: 'rounded-2xl ring-4 ring-yellow-400',
                        remind: 'opacity-50',
                        locked: 'opacity-50',
                    }[step.status]}`}
                >
                    <span className="block h-full overflow-hidden rounded-2xl"><StepArt name={getStepPicture(step).art} /></span>
                    {step.status === 'done' && (
                        <span className={`absolute -right-1.5 -top-1.5 leading-none ${compact ? 'text-xl' : 'text-3xl'}`}>💮</span>
                    )}
                </button>
            </React.Fragment>
        ))}
    </div>
);

const praise = (flow: RoutineActiveFlow, step: RoutineStep): string => {
    const done = `${getStepPicture(step).word}、できたね！`;
    if (step.key === 'sleep') return 'おやすみなさい';
    const rest = flow.steps.filter((s) => s.is_checklist && s.key !== step.key && s.status !== 'done');
    if (step.is_checklist && rest.length === 0) return `${done} ぜんぶ できた！`;
    return done;
};

const PictureRoutine: React.FC<PictureRoutineProps> = ({ flow, onCompleteStep, onUndoStep, isCompleting, compact = false }) => {
    const lastTapRef = useRef(0);
    // 夜に押した昼のやり残し。押しても絵を残しておき、間違えたときにもう一度押して戻せるようにする。
    const [caughtUpKeys, setCaughtUpKeys] = useState<string[]>([]);
    if (!flow.started) return null;

    const steps = flow.steps.filter((step) => !step.hidden);
    const checklist = steps.filter((step) => step.is_checklist);
    const isChecklistOpen = checklist.some((step) => step.status !== 'locked');
    const current = steps.find((step) => !step.is_checklist && step.status === 'current');
    const checkpointIndex = steps.findIndex((step) => step.is_checkpoint);

    // 声は、記録できたのを確かめてから出す。先にほめると、通信に失敗しても「できた」と思ってしまう。
    const send = async (action: SendStep, step: RoutineStep, message?: string) => {
        prepareSpeech();
        const result = await action(step.key);
        lastTapRef.current = Date.now();
        if (result && !result.success) speak('もういちど おしてね');
        else if (message) speak(message);
    };

    const handleTap = (step: RoutineStep) => {
        const now = Date.now();
        if (now - lastTapRef.current < REPEAT_TAP_MS) return;
        lastTapRef.current = now;
        if (step.status === 'done') {
            // 夜と朝の絵は、花丸が消えるのが目の前で見えるので、声は出さない。
            const message = step.is_checklist ? undefined : `${getStepPicture(step).word}、もどしたよ`;
            if (onUndoStep && step.can_undo) void send(onUndoStep, step, message);
            return;
        }
        if (step.status === 'remind' && !step.is_checklist) setCaughtUpKeys((keys) => [...keys, step.key]);
        void send(onCompleteStep, step, praise(flow, step));
    };

    // 「ねんね」を押し終えたら、その絵だけを残す。押し間違いは、ここから戻せる。
    if (flow.is_complete) {
        const sleep = steps.filter((step) => step.key === 'sleep' && step.can_undo);
        return sleep.length > 0 ? <PictureRoad steps={sleep} compact={compact} disabled={!!isCompleting} onUndo={handleTap} /> : null;
    }

    // 「ねんね」を押すとこの画面は終わる。なぞりがきが残ったまま押すと、その日はもう遊べなくなるので、先に終わらせてもらう。
    const isSleepTooEarly = current?.key === 'sleep' && steps.some((step) => step.key === 'homework' && step.status !== 'done');
    const hero = current && !current.is_checkpoint && !isSleepTooEarly && (
        <PictureTile key={current.key} step={current} size="hero" disabled={!!isCompleting} onTap={handleTap} />
    );

    // 昼は、道のりと「いま やるもの」を1つだけ。自由時間に入ったら道のりだけを残す。
    if (!isChecklistOpen) {
        return (
            <div className="flex flex-col gap-3 rounded-2xl border border-purple-700 bg-purple-950/50 p-3">
                <PictureRoad steps={steps.slice(0, checkpointIndex + 1)} compact={compact} disabled={!!isCompleting} onUndo={handleTap} />
                {hero}
            </div>
        );
    }

    // 朝と夜は、順番のない絵を並べる。昼にやり残したもの(remind)も、ここで終わらせられる。
    const leftovers = steps.filter((step) => !step.is_checklist && !step.is_checkpoint
        && (step.status === 'remind' || (step.can_undo && caughtUpKeys.includes(step.key))));
    return (
        <div className="flex flex-col gap-3 rounded-2xl border border-yellow-700 bg-yellow-950/40 p-3">
            {hero}
            <div className={`grid grid-cols-2 ${compact ? 'gap-2' : 'gap-3'}`}>
                {[...checklist, ...leftovers].map((step) => (
                    <PictureTile
                        key={step.key}
                        step={step}
                        size={compact ? 'compact' : 'normal'}
                        disabled={!!isCompleting}
                        onTap={handleTap}
                    />
                ))}
            </div>
        </div>
    );
};

export default PictureRoutine;
