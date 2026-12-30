import { useQuery } from '@tanstack/react-query';
import { apiClient } from '../lib/apiClient';
import { GEAR_POLL_INTERVAL_MS } from '../lib/uiConstants';

// 歯車・ぬいぐるみで今遊べるか(宿題と夜のすごろくが全部終わったか)・今日の持ち時間・とくべつガチャの状態。判定はサーバーが行う。
// 取得できないとき(オフライン・旧サーバー)は null のままで、入口のカードを出さない。
export function useGearState(userId: string | undefined) {
    const { data } = useQuery({
        queryKey: ['gearState', userId],
        enabled: !!userId,
        queryFn: () => apiClient.fetchGearState(userId!),
        refetchInterval: GEAR_POLL_INTERVAL_MS,
    });
    return data ?? null;
}
