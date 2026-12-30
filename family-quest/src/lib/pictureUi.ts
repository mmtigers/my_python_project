import { User } from '@/types';
import { RoutineFlowState } from './routineDataSchema';

// 文字がまだ読めない子の画面。すごろくと遊びの入口を、絵と声で操作できるようにする
// (要件確認済み、2026-12-30: 涼花だけ。ほかの人の画面は変えない)。
const PICTURE_UI_USER_IDS = ['daughter'];

export const isPictureUser = (user: Pick<User, 'user_id'>): boolean => PICTURE_UI_USER_IDS.includes(user.user_id);

export interface StepPicture {
    // 歯ブラシ(🪥)は新しい絵文字で、古い端末では四角になる。'toothbrush' は自前の絵で描く。
    emoji: string;
    // おうちの人用の小さな文字と、読み上げる言葉。
    word: string;
}

const STEP_PICTURES: Record<string, StepPicture> = {
    meal: { emoji: '🍚', word: 'あさごはん' },
    clothes: { emoji: '👕', word: 'おきがえ' },
    wash: { emoji: '🧼', word: 'かおを あらう' },
    teeth: { emoji: 'toothbrush', word: 'はみがき' },
    toilet: { emoji: '🚽', word: 'トイレ' },
    print: { emoji: '🖍️', word: 'プリント' },
    handwash: { emoji: '💧', word: 'てを あらう' },
    snack: { emoji: '🍪', word: 'おやつ' },
    homework: { emoji: '✏️', word: 'なぞりがき' },
    free: { emoji: '⭐', word: 'じゆうじかん' },
    dinner: { emoji: '🍛', word: 'ばんごはん' },
    bath: { emoji: '🛁', word: 'おふろ' },
    nightclothes: { emoji: '🌙', word: 'パジャマ' },
    nightteeth: { emoji: 'toothbrush', word: 'はみがき' },
    sleep: { emoji: '🛏️', word: 'ねんね' },
};

/** ステップの絵。あとから増えたステップは、絵が無くても星と元の名前で押せる。 */
export const getStepPicture = (step: { key: string; label: string }): StepPicture =>
    STEP_PICTURES[step.key] ?? { emoji: '⭐', word: step.label };

const NIGHT: StepPicture = { emoji: '🌃', word: 'よるの じゅんび' };

/** 遊べるようになるまでに残っているもの。なぞりがきが先で、終わったら夜のチェックリスト。 */
export const getPicturesBeforePlay = (pm: RoutineFlowState | undefined): StepPicture[] => {
    if (!pm?.started) return [NIGHT];
    const homework = pm.steps.filter((step) => step.key === 'homework' && step.status !== 'done');
    const night = pm.steps.filter((step) => step.is_checklist && step.status !== 'done');
    const isNight = night.some((step) => step.status !== 'locked');
    return (homework.length > 0 && !isNight ? homework : [...homework, ...night]).map(getStepPicture);
};
