import { User } from '@/types';
import { isPictureUser } from './pictureUi';
import { isParentUser } from './userRole';

// すごろくのあとの遊び。どれも public/ の1ファイルのアプリで、GearOverlay が iframe で開く。
// 受け渡しの形(window.name・postMessage・記録の d/ps/ex)は同じ。大人のおみやげガチャは時間の制限が無く、端末に記録しない。
export interface PlayApp {
    title: string;
    path: string;
    // 端末に残す記録のキー。後ろに user_id が付く(各アプリの KEY と揃えること)。
    saveKeyPrefix: string;
    closedToast: { title: string; icon: string };
}

const GEAR_APP: PlayApp = {
    title: 'はぐるまで あそぶ',
    path: 'gear/index.html',
    saveKeyPrefix: 'famiq-gear-v1-',
    closedToast: { title: 'はぐるまは ここまで', icon: '⚙️' },
};

const PLUSH_APP: PlayApp = {
    title: 'ぬいぐるみの おへや',
    path: 'nui/index.html',
    saveKeyPrefix: 'famiq-nui-v1-',
    closedToast: { title: 'ぬいぐるみは ここまで', icon: '🧸' },
};

const SOUVENIR_APP: PlayApp = {
    title: 'おみやげガチャ',
    path: 'omiyage/index.html',
    saveKeyPrefix: 'famiq-omiyage-v1-',
    closedToast: { title: 'おみやげガチャは ここまで', icon: '🎁' },
};

export const getPlayApp = (user: User): PlayApp => {
    if (isParentUser(user)) return SOUVENIR_APP;
    return isPictureUser(user) ? PLUSH_APP : GEAR_APP;
};
