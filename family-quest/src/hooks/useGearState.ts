import { useQuery } from '@tanstack/react-query';
import { apiClient } from '../lib/apiClient';
import { GEAR_POLL_INTERVAL_MS } from '../lib/uiConstants';

// 歯車・ぬいぐるみで今遊べるか(宿題と夜のすごろくが全部終わったか)・今日の持ち時間・とくべつガチャの状態。判定はサーバーが行う。
// 取得できないとき(オフライン・旧サーバー)は null のままで、入口のカードを出さない。
export function useGearState(userId: string | undefined) {
    const { data } = useQuery({
        queryKey: ['gearState', userId],
        enabled: !!userId,
        queryFn: async () => {
            const state = await apiClient.fetchGearState(userId!);
            // 残り秒数は受け取った時点のものなので、ここで終わりの時刻(ミリ秒)に直す。使う側で今の時刻に足すと、そのぶん後ろにずれる。
            const secondsLeft = state.seconds_until_play_end;
            return { ...state, playEndsAt: secondsLeft == null ? null : Date.now() + secondsLeft * 1000 };
        },
        refetchInterval: GEAR_POLL_INTERVAL_MS,
    });
    return data ?? null;
}
