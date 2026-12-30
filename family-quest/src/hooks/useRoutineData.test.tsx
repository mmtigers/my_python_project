import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, renderHook, waitFor } from '@testing-library/react';
import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { useRoutineData } from './useRoutineData';
import { apiClient } from '../lib/apiClient';

// コードレビューで発覚: チェックポイント通過ボーナスのレベルアップは、本人が
// ステップを完了した「その場」だけでなく、何も操作せず自由時間中に締切時刻を
// 過ぎた場合はポーリング(GET /today)側で受動的に起こる
// (services/routine_service.py._apply_forced_transitionがGET経路からも呼ばれる、
// MY_HOME_SYSTEM/tests/test_routine_service.py::test_checkpoint_bonus_level_up_is_reported_in_response
// が検証する経路と同じ)。以前はcompleteStepMutationのonSuccessでしかonLevelUpを
// 呼んでおらず、この経路のレベルアップはサーバー側で起きているのにトーストが
// 一切出なかった。

vi.mock('../lib/apiClient', () => ({
    apiClient: {
        get: vi.fn(),
        post: vi.fn(),
    },
}));

function makeFlow(overrides: Record<string, unknown> = {}) {
    return {
        started: true,
        title: '起きてから出発まで',
        checkpoint_time: '07:50',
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
        steps: [],
        ...overrides,
    };
}

function makeTodayResponse(amOverrides: Record<string, unknown> = {}) {
    return {
        date: '2024-01-01',
        flows: {
            am: makeFlow(amOverrides),
            pm: { started: false, title: '帰ってから寝るまで' },
        },
    };
}

function createWrapper() {
    const queryClient = new QueryClient({
        defaultOptions: { queries: { retry: false } },
    });
    return function Wrapper({ children }: { children: React.ReactNode }) {
        return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
    };
}

describe('useRoutineData announces level-ups discovered by polling (code review finding)', () => {
    afterEach(() => {
        vi.restoreAllMocks();
    });

    it('calls onLevelUp when a GET /today poll reports a passively-granted level-up', async () => {
        const getMock = vi.mocked(apiClient.get);
        getMock.mockResolvedValue(makeTodayResponse({ leveled_up: true, new_level: 2 }));

        const onLevelUp = vi.fn();
        const wrapper = createWrapper();
        renderHook(() => useRoutineData('daughter', onLevelUp), { wrapper });

        await waitFor(() => expect(onLevelUp).toHaveBeenCalledWith({ newLevel: 2 }));
        expect(onLevelUp).toHaveBeenCalledTimes(1);
    });

    it('does not call onLevelUp when no flow reports a level-up', async () => {
        const getMock = vi.mocked(apiClient.get);
        getMock.mockResolvedValue(makeTodayResponse());

        const onLevelUp = vi.fn();
        const wrapper = createWrapper();
        const { result } = renderHook(() => useRoutineData('daughter', onLevelUp), { wrapper });

        await waitFor(() => expect(result.current.flows?.am).toBeDefined());
        expect(onLevelUp).not.toHaveBeenCalled();
    });

    it('does not announce the same level-up event twice on a re-render with unchanged data', async () => {
        const getMock = vi.mocked(apiClient.get);
        getMock.mockResolvedValue(makeTodayResponse({ leveled_up: true, new_level: 2 }));

        const onLevelUp = vi.fn();
        const wrapper = createWrapper();
        const { rerender } = renderHook(() => useRoutineData('daughter', onLevelUp), { wrapper });

        await waitFor(() => expect(onLevelUp).toHaveBeenCalledTimes(1));

        rerender();
        await Promise.resolve();

        expect(onLevelUp).toHaveBeenCalledTimes(1);
    });
});

// コードレビューで発覚: 完了報告失敗時のエラートースト表示ロジック(旧handleRoutineStepComplete)
// がApp.tsx・FamilyDashboard.tsxの両方に一字一句同じ形で重複していた。onLevelUpと同様に
// onErrorコールバックとしてこのフック自体に集約し、呼び出し元は自前でtry/catch相当を
// 書かなくてよくなったことを確認する。
describe('useRoutineData calls onError on a failed completeStep (code review finding: duplicated error toast logic)', () => {
    afterEach(() => {
        vi.restoreAllMocks();
    });

    it('calls onError with the failure detail when POST /complete rejects', async () => {
        const getMock = vi.mocked(apiClient.get);
        getMock.mockResolvedValue(makeTodayResponse());
        const postMock = vi.mocked(apiClient.post);
        postMock.mockRejectedValue(new Error('表示が古いようです。再読み込みしてください'));

        const onError = vi.fn();
        const wrapper = createWrapper();
        const { result } = renderHook(() => useRoutineData('daughter', undefined, onError), { wrapper });

        await waitFor(() => expect(result.current.flows?.am).toBeDefined());

        const outcome = await result.current.completeStep('am', 'wash');

        expect(outcome).toEqual({ success: false, detail: '表示が古いようです。再読み込みしてください' });
        expect(onError).toHaveBeenCalledWith('表示が古いようです。再読み込みしてください');
    });

    it('does not call onError when completeStep succeeds', async () => {
        const getMock = vi.mocked(apiClient.get);
        getMock.mockResolvedValue(makeTodayResponse());
        const postMock = vi.mocked(apiClient.post);
        postMock.mockResolvedValue(makeFlow());

        const onError = vi.fn();
        const wrapper = createWrapper();
        const { result } = renderHook(() => useRoutineData('daughter', undefined, onError), { wrapper });

        await waitFor(() => expect(result.current.flows?.am).toBeDefined());

        const outcome = await result.current.completeStep('am', 'wash');

        expect(outcome).toEqual({ success: true });
        expect(onError).not.toHaveBeenCalled();
    });
});

// 大人用フロー(routine_data.py DAD/MOM_ROUTINE_FLOWS)で、デイリークエストから
// すごろくへ寄せたステップを完了したときの即時報酬(granted_gold/granted_exp)。
describe('useRoutineData reports step rewards granted by POST /complete', () => {
    afterEach(() => {
        vi.restoreAllMocks();
    });

    it('calls onStepReward with the granted amounts', async () => {
        const getMock = vi.mocked(apiClient.get);
        getMock.mockResolvedValue(makeTodayResponse());
        const postMock = vi.mocked(apiClient.post);
        postMock.mockResolvedValue(makeFlow({ granted_gold: 150, granted_exp: 150 }));

        const onStepReward = vi.fn();
        const wrapper = createWrapper();
        const { result } = renderHook(
            () => useRoutineData('mom', undefined, undefined, onStepReward),
            { wrapper },
        );

        await waitFor(() => expect(result.current.flows?.am).toBeDefined());
        await result.current.completeStep('pm', 'cook_dinner');

        expect(onStepReward).toHaveBeenCalledWith({ gold: 150, exp: 150 });
    });

    it('does not call onStepReward for steps without a reward', async () => {
        const getMock = vi.mocked(apiClient.get);
        getMock.mockResolvedValue(makeTodayResponse());
        const postMock = vi.mocked(apiClient.post);
        postMock.mockResolvedValue(makeFlow());

        const onStepReward = vi.fn();
        const wrapper = createWrapper();
        const { result } = renderHook(
            () => useRoutineData('daughter', undefined, undefined, onStepReward),
            { wrapper },
        );

        await waitFor(() => expect(result.current.flows?.am).toBeDefined());
        await result.current.completeStep('am', 'wash');

        expect(onStepReward).not.toHaveBeenCalled();
    });
});

describe('useRoutineData applies the completion response right away', () => {
    afterEach(() => {
        vi.restoreAllMocks();
    });

    it('取り直しが返る前でも、押した結果が画面に出る(もう一度押されてチェックが外れるのを防ぐ)', async () => {
        const steps = (status: string) => [{ key: 'meal', label: 'ごはん', icon_key: 'meal', is_checkpoint: false, is_checklist: true, status, gold: 0, exp: 0 }];
        vi.mocked(apiClient.get)
            .mockResolvedValueOnce(makeTodayResponse({ steps: steps('current') }))
            .mockReturnValue(new Promise(() => {})); // 取り直しは返ってこない
        vi.mocked(apiClient.post).mockResolvedValue(makeFlow({ steps: steps('done'), leveled_up: true, new_level: 3 }));

        const onLevelUp = vi.fn();
        const { result } = renderHook(() => useRoutineData('daughter', onLevelUp), { wrapper: createWrapper() });
        await waitFor(() => expect(result.current.flows?.am).toBeDefined());
        await act(async () => { await result.current.completeStep('am', 'meal'); });

        await waitFor(() => {
            const am = result.current.flows?.am;
            expect(am?.started && am.steps[0].status).toBe('done');
        });
        expect(onLevelUp).toHaveBeenCalledTimes(1);
    });
});
