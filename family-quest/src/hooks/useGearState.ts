import { useQuery } from '@tanstack/react-query';
import { apiClient } from '../lib/apiClient';
import { GEAR_POLL_INTERVAL_MS } from '../lib/uiConstants';

// 歯車で今遊べるか(YouTube券と同じ時間帯の判定)と、今日の持ち時間。判定はサーバーが行う。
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
