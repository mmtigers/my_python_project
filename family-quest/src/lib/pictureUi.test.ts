import { expect, it } from 'vitest';
import { getStepPicture } from './pictureUi';
import { getPlayApp } from './playApp';
import type { User } from '@/types';

const appOf = (user_id: string, role: string) => getPlayApp({ user_id, role } as User).path;

it('絵の無い新しいステップも、元の名前で出す', () => {
    expect(getStepPicture({ key: 'new_step', label: '新しいこと' })).toEqual({ art: 'new_step', word: '新しいこと' });
});

it('遊びのアプリは、涼花がぬいぐるみ、智矢が歯車、大人がおみやげガチャ', () => {
    expect(appOf('daughter', 'role_child')).toBe('nui/index.html');
    expect(appOf('son', 'role_child')).toBe('gear/index.html');
    expect(appOf('mom', 'role_adult')).toBe('omiyage/index.html');
});
