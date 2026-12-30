import { User } from '@/types';

// 文字がまだ読めない子の画面。すごろくと遊びの入口を、絵と声で操作できるようにする
// (要件確認済み、2026-12-30: 涼花だけ。ほかの人の画面は変えない)。
const PICTURE_UI_USER_IDS = ['daughter'];

export const isPictureUser = (user: Pick<User, 'user_id'>): boolean => PICTURE_UI_USER_IDS.includes(user.user_id);

// 昼のすごろくを「道のりと、いまやること1つ」、夜を大きなタイルで見せる人(要件確認済み、2026-12-30: 智矢とパパ・ママ)。
// 文字は読めるので、絵ではなくマークと名前で出す(RoutineFlow.tsx の RoutineRoad・RoutineNight)。
// 夜のタイルは、絵のファイルを置けば絵に変わる(features/routine/routineArt.ts)。
const ROAD_UI_USER_IDS = ['son', 'dad', 'mom'];

export const isRoadUser = (user: Pick<User, 'user_id'>): boolean => ROAD_UI_USER_IDS.includes(user.user_id);

export interface StepPicture {
    // 絵の名前(StepArt.tsx の ART)。
    art: string;
    // おうちの人用の小さな文字と、読み上げる言葉。
    word: string;
}

const STEP_WORDS: Record<string, string> = {
    meal: 'あさごはん',
    clothes: 'おきがえ',
    wash: 'かおを あらう',
    teeth: 'はみがき',
    toilet: 'トイレ',
    print: 'プリント',
    handwash: 'てを あらう',
    snack: 'おやつ',
    homework: 'なぞりがき',
    free: 'じゆうじかん',
    dinner: 'ばんごはん',
    bath: 'おふろ',
    nightclothes: 'パジャマ',
    nightteeth: 'はみがき',
    sleep: 'ねんね',
};

/** ステップの絵と言葉。あとから増えたステップは、絵が無くても星と元の名前で押せる。 */
export const getStepPicture = (step: { key: string; label: string }): StepPicture =>
    ({ art: step.key, word: STEP_WORDS[step.key] ?? step.label });
