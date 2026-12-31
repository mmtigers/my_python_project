import React from 'react';
import { User } from '@/types';
import { Scroll, Settings, Home, History } from 'lucide-react';
import { isSameOriginAvatarPath } from '../../lib/utils';

interface HeaderProps {
    users: User[];
    currentUserIdx: number;
    viewMode: 'user' | 'familyLog';
    onUserSwitch: (idx: number) => void;
    onLogSwitch: () => void;
    onSettingsClick: () => void;
    // トップ右上の「アップデートのれきし」ボタン(表示せっていボタンの左隣)。
    onChangelogClick: () => void;
    // 見ていないアップデートがあるとき、履歴ボタンに「NEW」バッジを付ける(省略時はfalse)。
    hasNewUpdate?: boolean;
    // 記録ボタンの横の空きスペース(xl以上の幅)に出すおしらせ(休日のテレビおやすみ・アップデート)。
    // xl未満では空きが無いため、ボタン行の下に縦に並べる。中身が空なら何も描画しない。
    notices?: React.ReactNode;
    // #479: hideUserSwitcher/hideLogSwitcher(省略時=表示)とshowBackToMain
    // (省略時=非表示)とで既定値の方向が非対称だったため、全てshow*系・
    // 「省略時の意味」をprop名から読み取れる向きに統一する。
    //
    // 横画面(4人常時表示レイアウト)では、各ユーザーのアバターは既にメイン画面の
    // パネルに常時表示されているため、ヘッダー側のユーザー切替行は冗長になる。
    // false の場合はユーザー切替行を省略し、タイトルと記録ボタンのみを表示する。
    // 省略時はtrue(表示)扱い。
    showUserSwitcher?: boolean;
    // 縦画面ではフッターナビ(BottomNav)に「記録」タブが統合されたため、
    // ヘッダー側の記録ボタンは二重導線になる。false の場合は非表示にする。
    // 省略時はtrue(表示)扱い。
    showLogSwitcher?: boolean;
    // ★バグ修正: 横画面(4人並び)で記録画面を表示中は、ユーザー切替行の代わりに
    // 単一の「ホームに戻る」ボタンを表示する。以前はユーザー切替行をそのまま
    // 出していたため、4人分のボタンが並んでしまい「ホームに戻る」という意図が
    // 伝わらなかった。
    showBackToMain?: boolean;
    onBackToMain?: () => void;
}

const Header: React.FC<HeaderProps> = ({
    users,
    currentUserIdx,
    viewMode,
    onUserSwitch,
    onLogSwitch,
    onSettingsClick,
    onChangelogClick,
    hasNewUpdate = false,
    notices,
    showUserSwitcher = true,
    showLogSwitcher = true,
    showBackToMain,
    onBackToMain,
}) => {
    return (
        <header className="bg-gradient-to-b from-gray-900 to-black border-b-4 border-gray-800 pb-4 shadow-2xl relative z-20">

            {/* アップデートのれきし / 表示せっていボタン */}
            <div className="absolute top-2 right-2 flex gap-1 z-30">
                <button
                    onClick={onChangelogClick}
                    aria-label={hasNewUpdate ? 'アップデートのれきし(新しいおしらせあり)' : 'アップデートのれきし'}
                    className="relative w-10 h-10 min-w-[44px] min-h-[44px] flex items-center justify-center rounded-full bg-gray-800/80 border border-gray-600 text-gray-300 hover:text-white hover:bg-gray-700 transition-colors"
                >
                    <History size={18} />
                    {hasNewUpdate && (
                        <span className="absolute -top-1 -right-1 px-1 rounded-full bg-red-600 text-white text-[10px] font-black leading-4 border border-white">
                            NEW
                        </span>
                    )}
                </button>
                <button
                    onClick={onSettingsClick}
                    aria-label="表示せってい"
                    className="w-10 h-10 min-w-[44px] min-h-[44px] flex items-center justify-center rounded-full bg-gray-800/80 border border-gray-600 text-gray-300 hover:text-white hover:bg-gray-700 transition-colors"
                >
                    <Settings size={18} />
                </button>
            </div>

            {/* Title Area */}
            {/* 狭い画面(〜sm)では右上のボタン2つ(44px×2+余白)と重ならないよう、右側にその分の余白を取って
                タイトルを左寄せ気味に収め、文字サイズも一段下げる */}
            <div className="pt-4 pb-2 text-center relative pl-3 pr-24 sm:px-0">
                {/* #412(F-L9): 'Press Start 2P' はどこにも読込設定が無く一度も読み込まれない
                    ままだった(常にcursiveフォールバックで描画されている死んだ指定)。
                    実際に使われているフォールバックのみを指定する。 */}
                <h1 className="text-xl sm:text-2xl font-black text-yellow-500 tracking-widest drop-shadow-[0_2px_2px_rgba(0,0,0,0.8)]" style={{ fontFamily: 'cursive, sans-serif' }}>
                    FAMILY QUEST
                </h1>
                <p className="text-[10px] text-gray-400 font-mono">我が家の冒険譚</p>
            </div>

            {/* Unified Navigation Area (Users + Log) */}
            {/* #412(F-L5): ホーム/ユーザー切替/記録の各ボタンは選択状態を持つ
                トグルであるため aria-pressed で状態をスクリーンリーダーに伝える */}
            {/* xl以上は「左の余白 | ボタン行 | おしらせ」の3列にして、ボタン行を中央に保ったまま
                右の空きスペースにおしらせを置く。xl未満はおしらせがボタン行の下に並ぶ。 */}
            <div className="xl:grid xl:grid-cols-[1fr_auto_1fr] xl:items-center xl:gap-6 xl:px-6">
            <div aria-hidden="true" className="hidden xl:block" />
            <div className="flex flex-wrap justify-center items-end gap-2 max-[359px]:gap-1 sm:gap-4 px-2 max-[359px]:px-1 mt-2">

                {/* 1. ホームボタン(横画面のみ)。トップ画面でも表示して統一感を持たせる
                    (トップ画面では押しても画面遷移は起きない: 既にメイン画面のため)。
                    ★バグ修正: 以前はスタイルが常に「選択中」固定だったため、記録画面に
                    遷移したあともホームボタンだけフォーカスされたままに見えていた。
                    他のボタン同様、viewMode に応じて選択中/非選択を切り替える */}
                {showBackToMain && (
                    <button
                        onClick={onBackToMain}
                        aria-pressed={viewMode === 'user'}
                        aria-label="ホーム"
                        className={`relative transition-all duration-300 flex flex-col items-center group p-1 ${viewMode === 'user' ? 'scale-110 -translate-y-1 z-10' : 'scale-95 hover:scale-100'
                            }`}
                    >
                        <div className={`w-16 h-16 max-[359px]:w-14 max-[359px]:h-14 sm:w-20 sm:h-20 rounded-full border-4 shadow-lg flex items-center justify-center relative transition-colors ${viewMode === 'user'
                            ? 'border-yellow-400 ring-4 ring-yellow-500/30 bg-gray-800 text-yellow-400'
                            : 'border-gray-600 bg-gray-900 text-gray-400 opacity-70'
                            }`}>
                            <Home size={32} />
                        </div>
                        <div className={`mt-2 px-3 max-[359px]:px-1.5 py-1 rounded-full text-[10px] sm:text-xs font-bold shadow-md transition-colors whitespace-nowrap ${viewMode === 'user'
                            ? 'bg-yellow-600 text-yellow-950 border border-yellow-300 transform scale-110'
                            : 'bg-gray-800 text-gray-300 border border-gray-600'
                            }`}>
                            ホーム
                        </div>
                        {viewMode === 'user' && (
                            <div className="absolute -bottom-2 text-yellow-400 text-xs">▲</div>
                        )}
                    </button>
                )}

                {/* 2. Users */}
                {showUserSwitcher && users.map((user, idx) => {
                    const isActive = viewMode === 'user' && currentUserIdx === idx;
                    return (
                        <button
                            key={user.user_id}
                            onClick={() => onUserSwitch(idx)}
                            aria-pressed={isActive}
                            aria-label={user.name}
                            className={`relative transition-all duration-300 flex flex-col items-center group p-1 ${isActive ? 'scale-110 -translate-y-1 z-10' : 'scale-95 hover:scale-100'
                                }`}
                        >
                            {/* Avatar Circle */}
                            <div className={`
                w-16 h-16 max-[359px]:w-14 max-[359px]:h-14 sm:w-20 sm:h-20 rounded-full border-4 shadow-lg overflow-hidden relative transition-colors
                ${isActive
                                    ? 'border-yellow-400 ring-4 ring-yellow-500/30 bg-gray-800'
                                    : 'border-gray-600 bg-gray-900 opacity-60'}
              `}>
                                {isSameOriginAvatarPath(user.avatar) ? (
                                    <img src={user.avatar} alt={user.name} className="w-full h-full object-cover" />
                                ) : (
                                    <div className="w-full h-full flex items-center justify-center text-3xl">
                                        {user.avatar || '🙂'}
                                    </div>
                                )}
                            </div>

                            {/* Name Badge */}
                            <div className={`
                mt-2 px-3 max-[359px]:px-1.5 py-1 rounded-full text-[10px] sm:text-xs font-bold shadow-md transition-colors whitespace-nowrap
                ${isActive
                                    ? 'bg-yellow-600 text-yellow-950 border border-yellow-300 transform scale-110'
                                    : 'bg-gray-800 text-gray-300 border border-gray-600'}
              `}>
                                {user.name}
                            </div>

                            {isActive && (
                                <div className="absolute -bottom-2 text-yellow-400 text-xs">▲</div>
                            )}
                        </button>
                    );
                })}

                {/* Divider (PCのみ表示) */}
                {(showUserSwitcher || showBackToMain) && showLogSwitcher && (
                    <div className="w-px h-12 bg-gray-700 mx-1 self-center hidden sm:block"></div>
                )}

                {/* 3. Log Button (縦画面ではフッターナビに統合済みのため非表示) */}
                {showLogSwitcher && (
                    <button
                        onClick={onLogSwitch}
                        aria-pressed={viewMode === 'familyLog'}
                        aria-label="記録"
                        className={`relative transition-all duration-300 flex flex-col items-center group p-1 ${viewMode === 'familyLog' ? 'scale-110 -translate-y-1 z-10' : 'scale-95 hover:scale-100'
                            }`}
                    >
                        <div className={`
                w-16 h-16 max-[359px]:w-14 max-[359px]:h-14 sm:w-20 sm:h-20 rounded-full border-4 shadow-lg flex items-center justify-center relative transition-colors
                ${viewMode === 'familyLog'
                                ? 'border-purple-400 ring-4 ring-purple-500/30 bg-gray-800 text-purple-400'
                                : 'border-gray-600 bg-gray-900 text-gray-400 opacity-70'}
              `}>
                            <Scroll size={32} />
                        </div>
                        <div className={`
                mt-2 px-3 max-[359px]:px-1.5 py-1 rounded-full text-[10px] sm:text-xs font-bold shadow-md transition-colors whitespace-nowrap
                ${viewMode === 'familyLog'
                                ? 'bg-purple-600 text-white border border-purple-300 transform scale-110'
                                : 'bg-gray-800 text-gray-300 border border-gray-600'}
              `}>
                            記録
                        </div>
                        {viewMode === 'familyLog' && (
                            <div className="absolute -bottom-2 text-purple-400 text-xs">▲</div>
                        )}
                    </button>
                )}

            </div>

            <div className="empty:hidden flex flex-col gap-2 min-w-0 w-full max-w-md mx-auto px-3 mt-3 xl:mt-2 xl:max-w-lg xl:mx-0 xl:px-0">
                {notices}
            </div>
            </div>
        </header>
    );
};

export default Header;
