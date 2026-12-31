import React, { useState } from 'react';
import { VIEW_SWIPE_THRESHOLD_PX } from '../../../lib/uiConstants';
import { motion } from 'framer-motion';
import { History, Clock } from 'lucide-react';
import { ChronicleItem } from '@/hooks/useGameData';
import { User } from '@/types';
import { StatusView } from '@/components/ui/StatusView';
import { isSameOriginAvatarPath } from '../../../lib/utils';

interface FamilyLogProps {
    chronicle: ChronicleItem[];
    users: User[];
    // スマホ幅(1カラム表示)で最初に選ぶユーザー。他画面で選択中のユーザーを想定し、
    // 省略時はusersの先頭を使う。
    initialUserId?: string;
}

// 時刻フォーマット関数
const formatTime = (ts: string | number | undefined) => {
    if (!ts) return '';
    const date = new Date(ts);
    return date.toLocaleTimeString('ja-JP', { hour: '2-digit', minute: '2-digit' });
};

// 冒険の記録(タイムライン)1人分のカラム。ホーム画面(横画面の4人並びパネル)と同様に、
// タブで選ばせるのではなく最初から全員分を並べて表示する。
const UserLogColumn: React.FC<{ user: User; entries: ChronicleItem[] }> = ({ user, entries }) => {

    // 日付ごとにログをグループ化
    const groupedChronicle = entries.reduce((groups: Record<string, ChronicleItem[]>, item: ChronicleItem) => {
        const date = item.dateStr || '----/--/--';
        if (!groups[date]) groups[date] = [];
        groups[date].push(item);
        return groups;
    }, {});

    return (
        <div className="bg-black/20 border border-gray-700 rounded-xl p-3 space-y-3 min-w-0">
            <div className="flex items-center gap-2 border-b border-gray-700 pb-2">
                <span className="w-7 h-7 rounded-full overflow-hidden flex items-center justify-center bg-gray-800 text-sm flex-shrink-0">
                    {isSameOriginAvatarPath(user.avatar) ? (
                        <img src={user.avatar} alt={user.name} className="w-full h-full object-cover" />
                    ) : (
                        user.avatar || '🙂'
                    )}
                </span>
                <h3 className="font-bold text-white text-sm truncate">{user.name}</h3>
            </div>

            {entries.length === 0 && (
                <StatusView kind="empty" icon="📜" title="まだ記録がありません" />
            )}

            {Object.entries(groupedChronicle).map(([date, logs]: [string, ChronicleItem[]]) => (
                <div key={date} className="relative pl-3 border-l-2 border-gray-700">
                    <div className="absolute -left-[7px] top-0 w-3 h-3 rounded-full bg-blue-500 border-2 border-black"></div>
                    <div className="text-xs text-gray-300 mb-1.5 font-bold">{date}</div>

                    <div className="space-y-1.5">
                        {/* #412(F-L2): timestampが同秒のイベントが複数あるとkeyが衝突するため、
                            リスト内の位置も組み合わせて一意にする。 */}
                        {logs.map((log: ChronicleItem, i: number) => (
                            <div key={`${log.timestamp}-${i}`} className="bg-blue-950/30 p-1.5 rounded border border-blue-900/50">
                                <div className="flex items-center gap-1 text-xs sm:text-[10px] text-gray-300 mb-0.5">
                                    <Clock size={9} />
                                    {formatTime(log.timestamp)}
                                </div>

                                <div className="text-sm sm:text-xs text-white leading-snug">
                                    {log.text}
                                </div>
                                {/* すごろく(朝のじゅんび等)のまとめ行は、できた項目を小さく添える */}
                                {log.type === 'routine' && log.detail && (
                                    <div className="text-xs sm:text-[10px] text-gray-300 leading-snug mt-0.5">
                                        {log.detail}
                                    </div>
                                )}
                                <div className="flex gap-1.5 mt-0.5">
                                    {log.type === 'routine' && (
                                        <span className="text-xs sm:text-[10px] font-bold px-1 rounded text-emerald-300 bg-emerald-900/30">
                                            ✅ すごろく
                                        </span>
                                    )}
                                    {/* アイテム(ごほうび券)を使った記録。ゴールド・経験値は動かないので印だけ付ける */}
                                    {log.type === 'item' && (
                                        <span className="text-xs sm:text-[10px] font-bold px-1 rounded text-sky-300 bg-sky-900/30">
                                            🎫 つかった
                                        </span>
                                    )}
                                    {(log.gold || 0) > 0 && (
                                        // M-6-4バグ修正: 報酬購入(type='reward')はゴールドを消費した記録のため
                                        // "-N G"、クエスト達成(type='quest')は獲得のため"+N G"と表示する。
                                        // 以前は購入も一律"+N G"(獲得)表示になっていた。
                                        <span
                                            className={`text-xs sm:text-[10px] font-bold px-1 rounded ${log.type === 'reward'
                                                ? 'text-red-400 bg-red-900/30'
                                                : 'text-yellow-400 bg-yellow-900/30'
                                                }`}
                                        >
                                            {log.type === 'reward' ? '-' : '+'}{(log.gold ?? 0).toLocaleString()} G
                                        </span>
                                    )}
                                </div>
                            </div>
                        ))}
                    </div>
                </div>
            ))}
        </div>
    );
};

// ★バグ修正: 冒険の記録は以前タブで1人ずつ切り替える形式だったが、ホーム画面(横画面の
// 4人並びパネル)と同様に、最初から全員分を並べて表示する。家族の総力(パーティランク・
// 総レベルなど)の集計表示は不要とのことなので廃止した。
//
// ★改善: スマホ幅(sm未満)では上記の並列表示が1カラムに潰れ、目的の人の記録を見るのに
// 大量スクロールが必要という指摘を受け、スマホ幅限定で「名前タブで1人だけ表示」に変更した
// (sm以上のタブレット/PC幅は従来通り全員並列表示のまま)。
//
// ★改善: 名前タブのタップに加え、メイン画面(App.tsx)のユーザー切替・タブ切替と同様の
// 左右スワイプでも1人表示を切り替えられるようにした。末尾/先頭では折り返さない(他画面の
// スワイプ切替と同じ挙動に揃える)。
const FamilyLog: React.FC<FamilyLogProps> = ({ chronicle, users, initialUserId }) => {
    const [selectedUserId, setSelectedUserId] = useState(
        () => initialUserId ?? users[0]?.user_id
    );

    if (!chronicle) return <StatusView kind="loading" title="よみこみちゅう…" />;

    const selectedIndex = users.findIndex(user => user.user_id === selectedUserId);
    const handleSwipe = (offsetX: number) => {
        // sm以上(640px、Tailwindのsmブレークポイントと同じ)では全員並列表示に戻るため、
        // グリッド上のマウスドラッグ(ログ本文のテキスト選択等)でユーザーが誤って切り替わらないよう、
        // スマホ幅でのみスワイプ判定を行う(App.tsxのlayoutMode==='portrait'限定のスワイプと同じ考え方)。
        if (typeof window !== 'undefined' && window.matchMedia('(min-width: 640px)').matches) return;
        if (selectedIndex === -1) return;
        if (offsetX < -VIEW_SWIPE_THRESHOLD_PX && selectedIndex < users.length - 1) {
            setSelectedUserId(users[selectedIndex + 1].user_id);
        } else if (offsetX > VIEW_SWIPE_THRESHOLD_PX && selectedIndex > 0) {
            setSelectedUserId(users[selectedIndex - 1].user_id);
        }
    };

    return (
        <div className="space-y-3 pb-6">
            <div className="flex items-center gap-2 text-white border-b border-gray-700 pb-2">
                <History className="text-blue-400" />
                <h2 className="font-bold text-lg">冒険の記録</h2>
            </div>

            {/* スマホ幅専用の名前タブ。sm以上は全員並列表示になるため不要で隠す。 */}
            <div className="flex gap-1.5 sm:hidden">
                {users.map(user => (
                    <button
                        key={user.user_id}
                        onClick={() => setSelectedUserId(user.user_id)}
                        aria-pressed={user.user_id === selectedUserId}
                        className={`flex-1 min-h-[44px] px-1 rounded-lg text-xs font-bold truncate transition-colors ${user.user_id === selectedUserId
                            ? 'bg-purple-600 text-white shadow-md'
                            : 'bg-gray-800 text-gray-300'
                            }`}
                    >
                        {user.name}
                    </button>
                ))}
            </div>

            <motion.div
                className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3"
                onPanEnd={(_e, info) => handleSwipe(info.offset.x)}
            >
                {users.map(user => (
                    <div
                        key={user.user_id}
                        className={user.user_id === selectedUserId ? 'block' : 'hidden sm:block'}
                    >
                        <UserLogColumn
                            user={user}
                            entries={chronicle.filter(item => item.userId === user.user_id)}
                        />
                    </div>
                ))}
            </motion.div>
        </div>
    );
};

export default FamilyLog;
