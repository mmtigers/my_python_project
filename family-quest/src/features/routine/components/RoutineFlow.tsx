// family-quest/src/features/routine/components/RoutineFlow.tsx
//
// 「きょうのすごろく」— 平日の朝/夕方の生活動線を、縦一列のすごろく/路線図として
// 常時全ステップ表示するUI(療育目的: 現在地と見通しを常に見せる)。
// 自由時間の終了(チェックポイント)だけはサーバー側で時刻ベースに強制通過させる
// (services/routine_service.py)ため、このコンポーネントには手動で進める手段を
// 持たせず、現在のステップの完了報告のみを行う。
import React, { useEffect, useRef } from 'react';
import { Bell, Check, Clock, Coins, LucideIcon } from 'lucide-react';
import {
    Droplet, UtensilsCrossed, Shirt, Sparkles, Star,
    Waves, Cookie, Pencil, BedDouble, Bath, ShowerHead, Backpack,
    CookingPot, Briefcase, Sofa, FileText, PackageOpen, Music,
} from 'lucide-react';
import { RoutineActiveFlow, RoutineFlowState, RoutineStep } from '@/lib/routineDataSchema';
import { getStepArt } from '../routineArt';

const ICONS: Record<string, LucideIcon> = {
    wash: Droplet,
    meal: UtensilsCrossed,
    clothes: Shirt,
    teeth: Sparkles,
    toilet: Bath,
    free: Star,
    handwash: Waves,
    snack: Cookie,
    homework: Pencil,
    // 「明日の準備」(要件: 宿題の次に追加)。
    tomorrow_prep: Backpack,
    // 「お風呂」(要件: 寝る準備を晩ごはん/お風呂/着替え/歯磨きに分割)。
    // トイレはlucide-reactに専用アイコンが無いため既にBathを転用しており、
    // 実際の入浴と見分けが付くようShowerHeadを充てる。
    bath: ShowerHead,
    sleep: BedDouble,
    // 大人用フロー(routine_data.py DAD/MOM_ROUTINE_FLOWS)のタスクステップ。
    // 'meal'(UtensilsCrossed)は「食べる」側で使っているため、ママの「夕食を作る」は
    // 調理器具のCookingPotで「作る」側と見分けが付くようにする。
    kitchen: CookingPot,
    // パパの土日ステップ(キッチンリセットは上の'kitchen'を共用し、リビングはSofa)。
    living: Sofa,
    work: Briefcase,
    // 休日の朝だけ出る「朝のプリント1枚」(子ども用am。routine_data.py参照)。
    print: FileText,
    // 智矢の午後の「給食袋・体操服・連絡物を出す」(routine_data.py SON_ROUTINE_FLOWS)。
    unpack: PackageOpen,
    // 智矢の宿題の後の「ピアノの練習」(同上)。
    piano: Music,
};

const THEME = {
    am: {
        text: 'text-yellow-400',
        chip: 'bg-yellow-900/40 text-yellow-300 border-yellow-500',
        node: 'bg-gradient-to-br from-yellow-300 to-yellow-500 text-yellow-950 border-yellow-300',
        nodeDone: 'bg-yellow-900/40 border-yellow-500 text-yellow-300',
        seg: 'bg-yellow-500',
        spotlight: 'bg-gradient-to-br from-yellow-900/50 to-yellow-900/10 border-yellow-500/60',
        btn: 'bg-gradient-to-r from-yellow-300 to-yellow-500 text-yellow-950 shadow-yellow-500/40',
        banner: 'bg-yellow-900/30 border-yellow-500/50',
    },
    pm: {
        text: 'text-purple-400',
        chip: 'bg-purple-900/40 text-purple-300 border-purple-500',
        node: 'bg-gradient-to-br from-purple-300 to-purple-500 text-purple-950 border-purple-300',
        nodeDone: 'bg-purple-900/40 border-purple-500 text-purple-300',
        seg: 'bg-purple-500',
        spotlight: 'bg-gradient-to-br from-purple-900/50 to-purple-900/10 border-purple-500/60',
        btn: 'bg-gradient-to-r from-purple-300 to-purple-500 text-white shadow-purple-500/40',
        banner: 'bg-purple-900/30 border-purple-500/50',
    },
} as const;

interface RoutineFlowProps {
    flowKey: 'am' | 'pm';
    flow: RoutineFlowState;
    onCompleteStep: (stepKey: string) => void;
    /** 押し間違えた完了を取り消す。 */
    onUndoStep?: (stepKey: string) => void;
    isCompleting?: boolean;
    compact?: boolean;
    /** Issue #718: 大人(role_adult)には「まだだよ」を出さない。
     *
     * 「まだだよ」は締切までに終わらなかったステップを咎めずに示す療育目的の表示で、
     * 対象は子ども。大人のフローでは締切(17:30)に間に合うことが実質なく
     * (パパは20時まで勤務、ママの「夕食を作る」は元クエストが16:00〜20:00)、
     * 毎平日かならずオレンジの警告が並ぶだけで意味を持たない。
     *
     * **表示だけを抑える。** サーバー側の状態は 'remind' のままにする必要がある:
     * 追いつき完了(#672)の可否は、フロント側がこのボタンを出す条件と
     * サーバー側 `routine_service.complete_step` の `is_catch_up` 判定の
     * **両方が status === 'remind' を見ている**ため、状態を変えると
     * 「帰宅後に『いまやった！』を押す」経路ごと壊れ、ママの「夕食を作る」の
     * 個別報酬(150G/150EXP)も受け取れなくなる。 */
    isAdult?: boolean;
    /** 昼(自由時間が終わるまで)を、道のりと「いまやること1つ」だけで、夜を大きなタイルで見せる
     * (lib/pictureUi.ts の isRoadUser)。 */
    road?: boolean;
    /** 夜のタイルに、この人(user_id)の絵を使う。絵の無いステップはマークで出す(../routineArt.ts)。 */
    artOwner?: string;
}

// 自由時間中は別画面(既存のクエスト選択UI)に任せ、ここでは現在地バナーだけを表示する。
const UndoButton: React.FC<{ step: RoutineStep; onUndo: (stepKey: string) => void; disabled: boolean }> = ({ step, onUndo, disabled }) => (
    <button
        type="button"
        aria-label={`${step.label}を もどす`}
        onClick={() => onUndo(step.key)}
        disabled={disabled}
        className="ml-auto flex-none rounded-full border border-gray-500 bg-gray-800/60 px-3 py-1 text-[11px] font-bold text-gray-200 disabled:opacity-50"
    >
        もどす
    </button>
);

// 続けて押したとき、同じ場所に出た次のステップまで終わらせてしまわないための間隔。
const REPEAT_TAP_MS = 800;

const isDaytimePm = (flowKey: 'am' | 'pm', flow: RoutineActiveFlow): boolean =>
    flowKey === 'pm' && flow.current_step_index <= flow.steps.findIndex((step) => step.is_checkpoint);

const StepIcon: React.FC<{ iconKey: string; className: string }> = ({ iconKey, className }) => {
    const Icon = ICONS[iconKey] || Star;
    return <Icon aria-hidden="true" className={className} />;
};

/** 昼の道のりと、いまやること1つ。終わったマークを押すと取り消せる(PictureRoutine の昼の画面と同じ形)。 */
const RoutineRoad: React.FC<{
    flow: RoutineActiveFlow;
    onCompleteStep?: (stepKey: string) => void;
    onUndoStep?: (stepKey: string) => void;
    isCompleting: boolean;
    compact: boolean;
}> = ({ flow, onCompleteStep, onUndoStep, isCompleting, compact }) => {
    const lastTapRef = useRef(-REPEAT_TAP_MS);
    const checkpointIndex = flow.steps.findIndex((step) => step.is_checkpoint);
    // 済みなのに取り消せないのは、今日は出番の無いもの(休日の手洗い・給食袋、繰り越した宿題)。やったように見えるので出さない。
    const steps = flow.steps.slice(0, checkpointIndex + 1)
        .filter((step) => !step.hidden && (step.status !== 'done' || step.can_undo));
    const current = steps.find((step) => step.status === 'current');

    const tap = (event: React.MouseEvent, action: ((stepKey: string) => void) | undefined, step: RoutineStep) => {
        if (event.timeStamp - lastTapRef.current < REPEAT_TAP_MS) return;
        lastTapRef.current = event.timeStamp;
        action?.(step.key);
    };

    return (
        <div className={`rounded-2xl border border-purple-700 bg-purple-950/50 ${compact ? 'p-2' : 'px-3 py-4'}`}>
            <div className="flex items-center justify-center gap-1.5">
                {steps.map((step, index) => {
                    const isDone = step.status === 'done';
                    return (
                        <React.Fragment key={step.key}>
                            {index > 0 && <span aria-hidden="true" className="h-1 w-2 flex-none rounded bg-gray-500" />}
                            <button
                                type="button"
                                aria-label={step.can_undo ? `${step.label}を もどす` : step.label}
                                disabled={isCompleting || !step.can_undo}
                                onClick={(event) => tap(event, onUndoStep, step)}
                                className={`relative flex aspect-square min-w-0 flex-1 items-center justify-center rounded-full ${compact ? 'max-w-10' : 'max-w-16'} ${{
                                    done: 'bg-purple-700 text-white',
                                    current: 'bg-yellow-400 text-yellow-950 ring-4 ring-yellow-200',
                                    remind: 'bg-gray-700 text-gray-400',
                                    locked: 'bg-gray-700 text-gray-400',
                                }[step.status]}`}
                            >
                                <StepIcon iconKey={step.icon_key} className="h-1/2 w-1/2" />
                                {isDone && (
                                    <span className={`absolute -right-1 -top-1 flex items-center justify-center rounded-full bg-green-500 ${compact ? 'h-4 w-4' : 'h-5 w-5'}`}>
                                        <Check aria-hidden="true" size={compact ? 11 : 14} />
                                    </span>
                                )}
                            </button>
                        </React.Fragment>
                    );
                })}
            </div>

            {current && (
                <div className={`text-center text-white ${compact ? 'mt-2' : 'mt-5'}`}>
                    <StepIcon iconKey={current.icon_key} className={`mx-auto text-yellow-400 ${compact ? 'h-9 w-9' : 'h-[72px] w-[72px]'}`} />
                    <div className={`font-black ${compact ? 'text-base' : 'mt-1 text-2xl'}`}>{current.label}</div>
                    <div className="mt-1 flex justify-center empty:hidden"><RoutineStepRewardChip flowKey="pm" step={current} /></div>
                    {current.is_checkpoint ? (
                        flow.checkpoint_time && <div className={`text-purple-200 ${compact ? 'text-xs' : 'text-base'}`}>{flow.checkpoint_time} まで</div>
                    ) : (
                        <button
                            type="button"
                            onClick={(event) => tap(event, onCompleteStep, current)}
                            disabled={isCompleting}
                            className={`w-full rounded-full font-black shadow-lg disabled:opacity-50 ${compact ? 'mt-2 py-2' : 'mt-3 py-3 text-lg'} ${THEME.pm.btn}`}
                        >
                            完了！
                        </button>
                    )}
                </div>
            )}
        </div>
    );
};

/** 順番の無い項目を押したときの動き。押すと完了、済みのものは押すと戻る。
 *
 * 続けて2回押したとき、付けたばかりのチェックを外さない(返事が届いてからも同じ間隔だけ待つ)。
 * `layout` が変わったとき(「就寝」のタイルが出入りして並びがずれたとき)は、ずれて同じ場所に来た
 * 別の項目を押さないよう、どの項目も同じ間隔だけ受け付けない。 */
const useChecklistTap = (
    isCompleting: boolean,
    onCompleteStep: (stepKey: string) => void,
    onUndoStep: ((stepKey: string) => void) | undefined,
    layout = '',
) => {
    const lastTapRef = useRef<{ key: string | null; at: number; layout: string }>({ key: '', at: 0, layout });
    useEffect(() => {
        const last = lastTapRef.current;
        if (last.layout !== layout) lastTapRef.current = { key: null, at: performance.now(), layout };
        else if (!isCompleting) last.at = performance.now();
    }, [isCompleting, layout]);

    return (event: React.MouseEvent, step: RoutineStep) => {
        const last = lastTapRef.current;
        if ((last.key === null || last.key === step.key) && event.timeStamp - last.at < REPEAT_TAP_MS) return;
        lastTapRef.current = { ...last, key: step.key, at: event.timeStamp };
        if (step.status !== 'done') onCompleteStep(step.key);
        else if (step.can_undo) onUndoStep?.(step.key);
    };
};

const NightTile: React.FC<{
    step: RoutineStep;
    artOwner?: string;
    hero?: boolean;
    disabled: boolean;
    compact: boolean;
    onTap: (event: React.MouseEvent, step: RoutineStep) => void;
}> = ({ step, artOwner, hero, disabled, compact, onTap }) => {
    const isDone = step.status === 'done';
    const art = artOwner && getStepArt(step.key, artOwner);
    const minHeight = hero ? 'min-h-32' : 'min-h-24';
    const iconSize = hero ? 'h-14 w-14' : 'h-10 w-10';
    return (
        <button
            type="button"
            aria-pressed={isDone}
            disabled={disabled}
            onClick={(event) => onTap(event, step)}
            className={`relative flex flex-col items-center justify-center gap-1.5 rounded-3xl border-[3px] p-1.5 text-white transition-transform active:scale-95 ${hero ? 'mx-auto w-3/5' : 'w-full'} ${compact ? 'min-h-16' : minHeight} ${isDone
                ? 'border-purple-500 bg-purple-800'
                : `bg-gray-800 ${hero ? 'border-yellow-400' : 'border-gray-600'}`}`}
        >
            {art
                ? <img src={art} alt="" draggable={false} className="block aspect-square w-full rounded-2xl object-cover" />
                : <StepIcon iconKey={step.icon_key} className={`${compact ? 'h-6 w-6' : iconSize} ${isDone ? 'text-white' : 'text-yellow-400'}`} />}
            <span className={`flex flex-wrap items-center justify-center gap-x-1.5 font-bold leading-tight ${compact ? 'text-xs' : hero ? 'text-xl' : 'text-base'}`}>
                {step.label}
                <RoutineStepRewardChip flowKey="pm" step={step} />
            </span>
            {isDone && (
                <span className={`absolute -right-1.5 -top-2 flex items-center justify-center rounded-full bg-green-500 ${compact ? 'h-5 w-5' : 'h-8 w-8'}`}>
                    <Check aria-hidden="true" size={compact ? 14 : 22} />
                </span>
            )}
        </button>
    );
};

/** 夜の、順番のない大きなタイル(PictureRoutine の夜の画面と同じ形)。昼のやり残しも同じ並びで終わらせられる。
 * 昼に終えたものも、押し間違いに気づいたときに戻せるよう、済みのタイルで残す。 */
const RoutineNight: React.FC<{
    flow: RoutineActiveFlow;
    onCompleteStep: (stepKey: string) => void;
    onUndoStep?: (stepKey: string) => void;
    isCompleting: boolean;
    compact: boolean;
    artOwner?: string;
}> = ({ flow, onCompleteStep, onUndoStep, isCompleting, compact, artOwner }) => {
    const steps = flow.steps.filter((step) => !step.hidden);
    const daytime = steps.slice(0, steps.findIndex((step) => step.is_checkpoint))
        .filter((step) => step.status === 'remind' || step.can_undo);
    // 寝る準備がぜんぶ終わると出る「就寝」。
    const last = steps.find((step) => !step.is_checklist && step.status === 'current');
    const tap = useChecklistTap(isCompleting, onCompleteStep, onUndoStep, last?.key);
    const tile = (step: RoutineStep, hero = false) => (
        <NightTile key={step.key} step={step} artOwner={artOwner} hero={hero} disabled={isCompleting} compact={compact} onTap={tap} />
    );
    return (
        <div className={`flex flex-col rounded-2xl border border-purple-700 bg-purple-950/50 ${compact ? 'gap-2 p-2' : 'gap-3 p-3'}`}>
            {last && tile(last, true)}
            <div className={`grid grid-cols-2 ${compact ? 'gap-2' : 'gap-3'}`}>
                {[...steps.filter((step) => step.is_checklist), ...daytime].map((step) => tile(step))}
            </div>
        </div>
    );
};

export const RoutineFreeTimeBanner: React.FC<{
    flowKey: 'am' | 'pm';
    flow: RoutineFlowState;
    onUndoStep?: (stepKey: string) => void;
    isCompleting?: boolean;
    road?: boolean;
    compact?: boolean;
}> = ({ flowKey, flow, onUndoStep, isCompleting, road, compact }) => {
    if (!flow.started || !flow.in_free_time) return null;
    if (road && isDaytimePm(flowKey, flow)) {
        return <RoutineRoad flow={flow} onUndoStep={onUndoStep} isCompleting={!!isCompleting} compact={!!compact} />;
    }
    const theme = THEME[flowKey];
    // 最後の1つを押し間違えると一覧が閉じてしまうので、ここからも戻せるようにする。
    const undoable = flow.steps.filter((step) => step.can_undo);
    const last = undoable[undoable.length - 1];
    return (
        <div className={`flex items-center gap-2 rounded-xl border px-3 py-2 text-xs ${theme.banner}`}>
            <Star size={16} className={theme.text} />
            <div className="flex-1 min-w-0">
                <div className={`font-bold ${theme.text}`}>自由時間中</div>
                {flow.checkpoint_time && (
                    <div className="text-gray-300 truncate">{flow.checkpoint_time} になったら次へ進むよ</div>
                )}
            </div>
            {last && onUndoStep && <UndoButton step={last} onUndo={onUndoStep} disabled={!!isCompleting} />}
        </div>
    );
};

/** 「就寝」を押した後の帯。押し間違いや、やり残しに気づいたときに、ここから戻せる。 */
export const RoutineDoneBanner: React.FC<{
    flow: RoutineFlowState;
    onUndoStep: (stepKey: string) => void;
    isCompleting?: boolean;
    isAdult?: boolean;
}> = ({ flow, onUndoStep, isCompleting, isAdult }) => {
    const sleep = flow.started && flow.is_complete && flow.steps.find((step) => step.key === 'sleep' && step.can_undo);
    if (!sleep) return null;
    const left = isAdult ? [] : flow.steps.filter((step) => step.status === 'remind' && !step.is_checkpoint && !step.hidden);
    return (
        <div className={`flex items-center gap-2 rounded-xl border px-3 py-2 text-xs ${THEME.pm.banner}`}>
            <div className="flex-1 min-w-0">
                <div className={`font-bold ${THEME.pm.text}`}>{sleep.label}・完了！</div>
                {left.length > 0 && (
                    <div className="text-gray-300">まだ：{left.map((step) => step.label).join('、')}（「もどす」で つづきが できるよ）</div>
                )}
            </div>
            <UndoButton step={sleep} onUndo={onUndoStep} disabled={!!isCompleting} />
        </div>
    );
};

const RoutineFlow: React.FC<RoutineFlowProps> = ({ flowKey, flow, onCompleteStep, onUndoStep, isCompleting, compact, isAdult, road, artOwner }) => {
    if (!flow.started) return null;
    const theme = THEME[flowKey];

    if (flow.is_complete) {
        return (
            <div className={`rounded-2xl border p-5 text-center ${theme.spotlight}`}>
                <div className="text-3xl mb-1">🎉</div>
                <div className={`font-bold ${theme.text}`}>{flow.title}・完了！</div>
            </div>
        );
    }

    if (flow.in_free_time) {
        return <RoutineFreeTimeBanner flowKey={flowKey} flow={flow} onUndoStep={onUndoStep} isCompleting={isCompleting} road={road} compact={compact} />;
    }

    if (road && isDaytimePm(flowKey, flow)) {
        return <RoutineRoad flow={flow} onCompleteStep={onCompleteStep} onUndoStep={onUndoStep} isCompleting={!!isCompleting} compact={!!compact} />;
    }

    if (road && flowKey === 'pm') {
        return <RoutineNight flow={flow} onCompleteStep={onCompleteStep} onUndoStep={onUndoStep} isCompleting={!!isCompleting} compact={!!compact} artOwner={artOwner} />;
    }

    // チェックリスト項目(順不同でチェックできる、例: 朝の準備5項目・寝る準備4項目)は
    // フロー内で連続する一塊(routine_data.py get_checklist_range参照)。すごろく/
    // 路線図の一本道には乗せず、専用のチェックボックスUIとしてひとまとめに表示するが、
    // ブロックの位置自体はamなら先頭、pmならチェックポイント通過後と実際のflow.steps
    // 上の並び順が異なるため、単純に「チェックリスト→残りの一本道」の順で並べると
    // pmでは表示順が生活動線と逆転してしまう。そのためflow.steps全体を1回だけ走査し、
    // チェックリストに差し掛かった位置でブロックを1つだけ差し込む形で組み立てる。
    // 今日は出さないステップ(平日の朝のプリント等。hidden)は、以降の組み立てから外す。
    const visibleSteps = flow.steps.filter((step) => !step.hidden);
    const checklistSteps = visibleSteps.filter((step) => step.is_checklist);
    const pathSteps = visibleSteps.filter((step) => !step.is_checklist);
    const lastPathKey = pathSteps.length > 0 ? pathSteps[pathSteps.length - 1].key : null;
    // 出発ボーナス(preview_bonus_gold)はチェックポイントより前のステップの達成率で
    // 決まる(routine_service._eligible_done_ratio)。チェックリストがチェックポイントの
    // 「後」にある場合(例: pmの寝る準備4項目)は、その時点でボーナスは既に確定済みで
    // チェックしても金額は変わらないため、ボーナス表示自体を出さない(要件確認済みの
    // 範囲外だが、出しっぱなしだと「チェックすると増える」ように誤解させてしまうため)。
    const checkpointIndex = visibleSteps.findIndex((step) => step.is_checkpoint);
    const checklistStartIndex = visibleSteps.findIndex((step) => step.is_checklist);
    const checklistAffectsBonus = checkpointIndex === -1 || checklistStartIndex < checkpointIndex;

    // チェックリストのブロックは、最初のチェックリスト項目の位置に1回だけ差し込む。
    // (以前は外側の `let checklistRendered` を reduce の中で書き換えていたが、
    //  eslint-plugin-react-hooks 7 の immutability ルールが「描画後の再代入」として禁じる。
    //  位置は checklistStartIndex で既に分かっているので、それと比べれば足りる)
    const rows = visibleSteps.reduce<React.ReactNode[]>((acc, step, index) => {
        if (step.is_checklist) {
            if (index === checklistStartIndex) {
                acc.push(
                    <RoutineChecklistBlock
                        key="checklist-block"
                        flowKey={flowKey}
                        steps={checklistSteps}
                        previewBonusGold={checklistAffectsBonus ? flow.preview_bonus_gold : null}
                        fullBonusGold={flow.bonus_full_gold}
                        onCompleteStep={onCompleteStep}
                        onUndoStep={onUndoStep}
                        isCompleting={!!isCompleting}
                        compact={!!compact}
                        isAdult={!!isAdult}
                    />
                );
            }
            return acc;
        }
        acc.push(
            <RoutineStepRow
                key={step.key}
                flowKey={flowKey}
                step={step}
                checkpointTime={flow.checkpoint_time}
                isLast={step.key === lastPathKey}
                onComplete={() => onCompleteStep(step.key)}
                onUndo={onUndoStep}
                isCompleting={!!isCompleting}
                compact={!!compact}
                isAdult={!!isAdult}
            />
        );
        return acc;
    }, []);

    return <div className="flex flex-col">{rows}</div>;
};

// 朝の準備等、順不同でチェックできる項目をまとめて表示するブロック。チェックポイント
// より前のチェックリスト(例: 朝の準備)ではチェックのたびに出発ボーナスの見込み額
// (preview_bonus_gold)が増えていく様子も併せて見せる(要件: 1つチェックすると出発
// ゴールドが増え、それが画面で分かるようにしたい)。previewBonusGoldがnullの場合
// (チェックポイント後のチェックリスト、例: pmの寝る準備4項目)はボーナス表示自体を省く
// (ボーナスは既に確定済みでチェックしても金額が変わらないため、誤解を避ける)。
const RoutineChecklistBlock: React.FC<{
    flowKey: 'am' | 'pm';
    steps: RoutineStep[];
    previewBonusGold: number | null;
    fullBonusGold: number;
    onCompleteStep: (stepKey: string) => void;
    onUndoStep?: (stepKey: string) => void;
    isCompleting: boolean;
    compact: boolean;
    isAdult: boolean;
}> = ({ flowKey, steps, previewBonusGold, fullBonusGold, onCompleteStep, onUndoStep, isCompleting, compact, isAdult }) => {
    const theme = THEME[flowKey];
    const tap = useChecklistTap(isCompleting, onCompleteStep, onUndoStep);

    return (
        <div className={`rounded-2xl border p-4 mb-4 ${theme.spotlight}`}>
            <div className="flex items-center justify-between gap-2 mb-3">
                <span className={`text-xs font-bold ${theme.text}`}>できたらチェック！(じゅんばんは自由だよ)</span>
                {previewBonusGold !== null && (
                    <span className={`flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-bold whitespace-nowrap ${theme.chip}`}>
                        <Coins size={12} />出発ボーナス {previewBonusGold} / {fullBonusGold}
                    </span>
                )}
            </div>
            <div className="flex flex-col gap-2">
                {steps.map((step) => (
                    <RoutineChecklistItem
                        key={step.key}
                        flowKey={flowKey}
                        step={step}
                        onTap={(event) => tap(event, step)}
                        isCompleting={isCompleting}
                        compact={compact}
                        isAdult={isAdult}
                    />
                ))}
            </div>
        </div>
    );
};

const RoutineChecklistItem: React.FC<{
    flowKey: 'am' | 'pm';
    step: RoutineStep;
    onTap: (event: React.MouseEvent) => void;
    isCompleting: boolean;
    compact: boolean;
    isAdult: boolean;
}> = ({ flowKey, step, onTap, isCompleting, compact, isAdult }) => {
    const theme = THEME[flowKey];
    const Icon = ICONS[step.icon_key] || Star;
    const checked = step.status === 'done';
    // Issue #718: 状態は 'remind' のまま扱い、**大人には見せない**だけにする。
    const remind = step.status === 'remind' && !isAdult;
    const iconSize = compact ? 14 : 18;

    let boxClass = 'border-gray-500 text-gray-400';
    if (checked) boxClass = theme.node;
    if (remind) boxClass = 'border-orange-500 text-orange-300';

    let rowClass = 'border-gray-600 bg-gray-800/60';
    if (checked) rowClass = theme.nodeDone;
    if (remind) rowClass = 'bg-orange-900/40 border-orange-500';

    return (
        <button
            type="button"
            onClick={onTap}
            disabled={isCompleting}
            className={`flex items-center gap-3 w-full rounded-xl border px-3 py-2.5 text-left transition-colors disabled:opacity-50 ${rowClass}`}
        >
            <span className={`flex items-center justify-center rounded-full border-2 flex-none ${compact ? 'w-7 h-7' : 'w-9 h-9'} ${boxClass}`}>
                {checked ? <Check size={iconSize} /> : remind ? <Bell size={iconSize} /> : <Icon size={iconSize} />}
            </span>
            <span className={`flex-1 font-bold ${compact ? 'text-sm' : 'text-base'} ${checked ? theme.text : remind ? 'text-orange-300' : 'text-gray-200'}`}>
                {step.label}
            </span>
            {remind && (
                <span className="rounded-full bg-orange-900/40 text-orange-300 text-[10px] font-bold px-2 py-0.5 flex-none">まだだよ</span>
            )}
        </button>
    );
};

// ステップ個別の即時報酬(大人用フローに寄せたデイリークエスト相当)の表示。
// 子ども用フローのステップは gold/exp とも0のため、何も描画しない。
const RoutineStepRewardChip: React.FC<{ flowKey: 'am' | 'pm'; step: RoutineStep }> = ({ flowKey, step }) => {
    if (!step.gold && !step.exp) return null;
    return (
        <span className={`flex items-center gap-0.5 rounded-full border px-2 py-0.5 text-[10px] font-bold whitespace-nowrap flex-none ${THEME[flowKey].chip}`}>
            <Coins size={10} />{step.gold}
        </span>
    );
};

const RoutineStepRow: React.FC<{
    flowKey: 'am' | 'pm';
    step: RoutineStep;
    checkpointTime: string | null;
    isLast: boolean;
    onComplete: () => void;
    onUndo?: (stepKey: string) => void;
    isCompleting: boolean;
    compact: boolean;
    isAdult: boolean;
}> = ({ flowKey, step, checkpointTime, isLast, onComplete, onUndo, isCompleting, compact, isAdult }) => {
    const theme = THEME[flowKey];
    const Icon = ICONS[step.icon_key] || Star;
    // Issue #718: 追いつき完了の可否は status === 'remind' のまま(catchUp)。
    // 咎める見た目(オレンジ・ベル・「まだだよ」)だけを大人では出さない(showRemind)。
    const catchUp = step.status === 'remind';
    const showRemind = catchUp && !isAdult;
    const nodeSize = compact ? 'w-8 h-8' : (step.status === 'current' ? 'w-14 h-14' : 'w-11 h-11');
    const iconSize = compact ? 14 : (step.status === 'current' ? 24 : 18);

    let nodeClass = 'border-gray-600 bg-gray-800 text-gray-500';
    if (step.status === 'done') nodeClass = theme.nodeDone;
    if (step.status === 'current') nodeClass = `${theme.node} ${!compact ? 'animate-pulse' : ''}`;
    if (showRemind) nodeClass = 'bg-orange-900/40 border-orange-500 text-orange-300';

    return (
        <div className="flex gap-3">
            <div className="flex flex-col items-center flex-none" style={{ width: compact ? 32 : 44 }}>
                <div className={`rounded-full border-2 flex items-center justify-center flex-none transition-all ${nodeClass} ${nodeSize}`}>
                    {step.status === 'done' ? <Check size={iconSize} /> : showRemind ? <Bell size={iconSize} /> : <Icon size={iconSize} />}
                </div>
                {step.is_checkpoint ? (
                    // チェックポイントの時刻表示は「次のステップへの接続線」ではなく
                    // 「この時刻に自動で進む/完了する」という告知のため、そのステップが
                    // フロー最後(isLast)でも出し続ける(例: amは'free'がチェックポイント
                    // 兼フロー最後のステップ、画面非表示化で'leave'廃止のため)。
                    <span className={`my-1 flex items-center gap-1 rounded-full border border-dashed px-2 py-0.5 text-[10px] font-bold whitespace-nowrap ${theme.chip}`}>
                        <Clock size={10} />{checkpointTime}
                    </span>
                ) : (
                    !isLast && (
                        <div className={`w-[3px] flex-1 min-h-[16px] rounded-full ${step.status === 'done' ? theme.seg : 'bg-gray-700'}`} />
                    )
                )}
            </div>

            <div className={`flex-1 min-w-0 ${compact ? 'pb-2' : 'pb-5'}`}>
                {step.status === 'current' ? (
                    <div className={`rounded-2xl border p-4 ${theme.spotlight}`}>
                        <div className={`flex items-center gap-1 text-xs font-bold mb-1 ${theme.text}`}>🌟 今ここ</div>
                        <div className="flex items-center gap-2 mb-3">
                            <div className="text-xl font-black text-white min-w-0">{step.label}</div>
                            <RoutineStepRewardChip flowKey={flowKey} step={step} />
                        </div>
                        <button
                            type="button"
                            onClick={onComplete}
                            disabled={isCompleting}
                            className={`w-full rounded-full py-3 font-black shadow-lg disabled:opacity-50 ${theme.btn}`}
                        >
                            完了！
                        </button>
                    </div>
                ) : (
                    <div className={`flex items-center gap-1.5 h-full ${compact ? 'text-xs' : 'text-sm'} ${step.status === 'locked' ? 'text-gray-500' : 'text-gray-300'}`}>
                        {showRemind && <span className="rounded-full bg-orange-900/40 text-orange-300 text-[10px] font-bold px-2 py-0.5 flex-none">まだだよ</span>}
                        <span className="min-w-0">{step.label}</span>
                        <RoutineStepRewardChip flowKey={flowKey} step={step} />
                        {/* 締切を過ぎて「まだだよ」になった一本道のステップは、後から
                            終わらせれば完了報告できる(サーバー側の追いつき完了)。
                            チェックポイント(自由時間)自体はタップ対象ではないので出さない。 */}
                        {catchUp && !step.is_checkpoint && (
                            <button
                                type="button"
                                onClick={onComplete}
                                disabled={isCompleting}
                                className={`ml-auto flex-none rounded-full border px-3 py-1 text-[11px] font-bold disabled:opacity-50 ${
                                    showRemind
                                        ? 'border-orange-500 bg-orange-900/40 text-orange-200'
                                        : 'border-gray-500 bg-gray-800/60 text-gray-200'
                                }`}
                            >
                                いまやった！
                            </button>
                        )}
                        {step.can_undo && onUndo && <UndoButton step={step} onUndo={onUndo} disabled={isCompleting} />}
                    </div>
                )}
            </div>
        </div>
    );
};

export default RoutineFlow;
