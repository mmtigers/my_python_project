import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiClient } from '../lib/apiClient';
import type { GearState } from '../lib/gameDataSchema';
import { GEAR_POLL_INTERVAL_MS } from '../lib/uiConstants';

// 残り秒数は受け取った時点のものなので、ここで終わりの時刻(ミリ秒)に直す。使う側で今の時刻に足すと、そのぶん後ろにずれる。
const withPlayEnd = (state: GearState) => {
    const secondsLeft = state.seconds_until_play_end;
    return { ...state, playEndsAt: secondsLeft == null ? null : Date.now() + secondsLeft * 1000 };
};

// 歯車・ぬいぐるみで今遊べるか(宿題と夜のすごろくが全部終わったか)・今日の持ち時間・とくべつガチャの状態。判定はサーバーが行う。
// 取得できないとき(オフライン・旧サーバー)は null のままで、入口のカードを出さない。
export function useGearState(userId: string | undefined) {
    const { data } = useQuery({
        queryKey: ['gearState', userId],
        enabled: !!userId,
        queryFn: async () => withPlayEnd(await apiClient.fetchGearState(userId!)),
        refetchInterval: GEAR_POLL_INTERVAL_MS,
    });
    return data ?? null;
}

// ちいさなメダルを1枚使い、ガチャを1回引けるようにする。
export function useMedalForGear(userId: string) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: () => apiClient.useMedalForGear(userId),
        // すぐ後に開くガチャの画面が古い回数を読まないよう、返ってきた状態をそのまま入れる。
        onSuccess: (state) => queryClient.setQueryData(['gearState', userId], withPlayEnd(state)),
        // 返事だけが届かなかったときは、もう使えている。取り直して、画面を実際の状態に合わせる。
        onError: () => { void queryClient.invalidateQueries({ queryKey: ['gearState', userId] }); },
        onSettled: () => { void queryClient.invalidateQueries({ queryKey: ['gameData'] }); },
    });
}
