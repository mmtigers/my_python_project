import { describe, expect, it } from 'vitest';
import type { Quest, QuestHistory, User } from '@/types';
import { hasRemainingQuest } from './useQuestStatus';

const son = { user_id: 'son', name: 'ともや', level: 1, exp: 0, gold: 0, role: 'role_child' } as User;
const quest = (over: Partial<Quest> = {}): Quest => ({ quest_id: 1, title: 'a', quest_type: 'daily', target_user: 'son', ...over }) as Quest;
const history = (status: string) => [{ id: 1, user_id: 'son', quest_id: 1, status }] as QuestHistory[];

describe('hasRemainingQuest', () => {
    it('まだ終えていないクエストがあれば真', () => {
        expect(hasRemainingQuest([quest()], son, [], [])).toBe(true);
    });

    it('完了・申請中・未開放・何度でもできるもの・ほかの人のものは数えない', () => {
        expect(hasRemainingQuest([quest()], son, history('approved'), [])).toBe(false);
        expect(hasRemainingQuest([quest()], son, [], history('pending'))).toBe(false);
        expect(hasRemainingQuest([quest({ pre_requisite_quest_id: 9 })], son, [], [])).toBe(false);
        expect(hasRemainingQuest([quest({ quest_type: 'infinite' })], son, [], [])).toBe(false);
        expect(hasRemainingQuest([quest({ target_user: 'mom' })], son, [], [])).toBe(false);
    });
});
