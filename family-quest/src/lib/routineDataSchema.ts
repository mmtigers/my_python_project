// family-quest/src/lib/routineDataSchema.ts
//
// GET /api/routine/today (services/routine_service.py RoutineService.get_today_state)の
// レスポンスに対するランタイム検証。gameDataSchema.ts と同じ方針(未知フィールドは
// 無視するため .strict() は使わない)。
import { z } from 'zod';

const routineStepSchema = z.object({
    key: z.string(),
    label: z.string(),
    icon_key: z.string(),
    is_checkpoint: z.boolean(),
    // 順不同でチェック/チェック解除できる項目(例: 朝の準備5項目)かどうか。
    is_checklist: z.boolean(),
    // 今日は表示しないステップ(平日にスキップされた休日専用ステップ。例: 朝のプリント1枚)。
    // 配列からは外れず(current_step_indexとの対応のため)、描画側が隠す。旧サーバー応答に備えoptional。
    hidden: z.boolean().optional(),
    status: z.enum(['locked', 'current', 'done', 'remind']),
    // 押し間違いを取り消せるか(POST /api/routine/undo)。旧サーバー応答に備えoptional。
    can_undo: z.boolean().optional(),
    // ステップ個別の即時報酬。大人用フロー(routine_data.py DAD/MOM_ROUTINE_FLOWS)で、
    // 生活動線そのものだったデイリークエストをすごろくへ寄せた分の gold/exp が入る。
    // 子ども用フローのステップは常に0(報酬はチェックポイント通過ボーナスのみ)。
    gold: z.number(),
    exp: z.number(),
});

const startedFlowSchema = z.object({
    started: z.literal(true),
    title: z.string(),
    checkpoint_time: z.string().nullable(),
    current_step_index: z.number(),
    in_free_time: z.boolean(),
    is_complete: z.boolean(),
    bonus_gold: z.number(),
    bonus_exp: z.number(),
    // チェックリストを1つチェックするたびに増える、出発ボーナスの見込みgold額。
    // チェックポイント通過前はライブプレビュー、通過後はbonus_goldと同じ値になる。
    preview_bonus_gold: z.number(),
    bonus_full_gold: z.number(),
    // チェックポイント通過ボーナスでレベルアップした「その1回のレスポンス」でのみtrue。
    leveled_up: z.boolean(),
    new_level: z.number().nullable(),
    // leveled_upと同様、ステップ個別報酬を付与した「その1回のレスポンス」でのみ非0。
    // GET /today は付与を行わないため常に0になる。
    granted_gold: z.number(),
    granted_exp: z.number(),
    steps: z.array(routineStepSchema),
});

const notStartedFlowSchema = z.object({
    started: z.literal(false),
    title: z.string(),
});

const routineFlowSchema = z.union([startedFlowSchema, notStartedFlowSchema]);

// POST /api/routine/complete のレスポンス(RoutineService._serialize_flowの戻り値、
// 常にstarted=trueの形)の検証に使う。useRoutineData.tsのcompleteStepMutationが利用する。
export const routineActiveFlowSchema = startedFlowSchema;

export const routineTodayResponseSchema = z.object({
    date: z.string(),
    flows: z.object({
        am: routineFlowSchema,
        pm: routineFlowSchema,
    }),
});

export type RoutineStep = z.infer<typeof routineStepSchema>;
export type RoutineFlowState = z.infer<typeof routineFlowSchema>;
export type RoutineActiveFlow = Extract<RoutineFlowState, { started: true }>;
export type RoutineTodayResponse = z.infer<typeof routineTodayResponseSchema>;

// すごろくが「画面を占有すべき状態」(誘導中)かどうか。自由時間中・未開始・
// 完了後は通常のクエスト選択画面に譲る。
export const isRoutineFlowBlocking = (flow: RoutineFlowState | undefined): flow is RoutineActiveFlow =>
    !!flow && flow.started && !flow.is_complete && !flow.in_free_time;

export const isRoutineFlowFreeTime = (flow: RoutineFlowState | undefined): flow is RoutineActiveFlow =>
    !!flow && flow.started && flow.in_free_time;

const isRoutineFlowComplete = (flow: RoutineFlowState | undefined): boolean =>
    !!flow && flow.started && flow.is_complete;

/** 時間を過ぎても終わっていない「やり残し」があるか。夜のタイルを全部終えた後も、残っていることがある。 */
export const hasLeftoverStep = (flow: RoutineFlowState | undefined): boolean =>
    !!flow && flow.started && flow.steps.some((step) => !step.hidden && !step.is_checkpoint && step.status === 'remind');

export type RoutineFlowsMap = RoutineTodayResponse['flows'];

export interface SelectedRoutineFlow {
    // 誘導中(すごろくが画面を占有すべき)のフローキー。無ければnull。
    activeKey: 'am' | 'pm' | null;
    // 誘導中のフローが無い場合のみ、自由時間中バナーを出すべきフローキー。
    freeTimeKey: 'am' | 'pm' | null;
    // すごろくを出すフローキー。誘導中のものに加えて、夜は全部終えた後も出し続ける。
    // 押し間違いを戻したり、昼のやり残しを終わらせたりできるようにするため。
    panelKey: 'am' | 'pm' | null;
}

// App.tsx(縦画面・自分1人分)とFamilyDashboard.tsx(横画面・FamilyPanelごと)の
// どちらも同じ「amをpmより優先する」判定を必要とするため、ここに集約する
// (元は両ファイルに同じ三項演算子の連鎖が重複していた)。
export const selectRoutineFlow = (flows: RoutineFlowsMap | undefined): SelectedRoutineFlow => {
    if (!flows) return { activeKey: null, freeTimeKey: null, panelKey: null };

    const activeKey: 'am' | 'pm' | null = isRoutineFlowBlocking(flows.am)
        ? 'am'
        : isRoutineFlowBlocking(flows.pm)
            ? 'pm'
            : null;

    const freeTimeKey: 'am' | 'pm' | null = activeKey
        ? null
        : isRoutineFlowFreeTime(flows.am)
            ? 'am'
            : isRoutineFlowFreeTime(flows.pm)
                ? 'pm'
                : null;

    const isNightDone = !freeTimeKey && isRoutineFlowComplete(flows.pm);

    return { activeKey, freeTimeKey, panelKey: activeKey ?? (isNightDone ? 'pm' : null) };
};
