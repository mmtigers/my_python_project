import { User } from '@/types';
import { isPictureUser } from './pictureUi';

// すごろくのあとの遊び。どちらも public/ の1ファイルのアプリで、GearOverlay が iframe で開く。
// 受け渡しの形(window.name・postMessage・記録の d/ps/ex)は同じ。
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

export const getPlayApp = (user: Pick<User, 'user_id'>): PlayApp => (isPictureUser(user) ? PLUSH_APP : GEAR_APP);
