import { User } from '@/types';
import { RoutineFlowState } from './routineDataSchema';

// 文字がまだ読めない子の画面。すごろくと遊びの入口を、絵と声で操作できるようにする
// (要件確認済み、2026-12-30: 涼花だけ。ほかの人の画面は変えない)。
const PICTURE_UI_USER_IDS = ['daughter'];

export const isPictureUser = (user: Pick<User, 'user_id'>): boolean => PICTURE_UI_USER_IDS.includes(user.user_id);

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

const NIGHT: StepPicture = { art: 'night', word: 'よるの じゅんび' };

/** 遊べるようになるまでに残っているもの。なぞりがきが先で、終わったら夜のチェックリスト。 */
export const getPicturesBeforePlay = (pm: RoutineFlowState | undefined): StepPicture[] => {
    if (!pm?.started) return [NIGHT];
    const homework = pm.steps.filter((step) => step.key === 'homework' && step.status !== 'done');
    const night = pm.steps.filter((step) => step.is_checklist && step.status !== 'done');
    const isNight = night.some((step) => step.status !== 'locked');
    return (homework.length > 0 && !isNight ? homework : [...homework, ...night]).map(getStepPicture);
};
