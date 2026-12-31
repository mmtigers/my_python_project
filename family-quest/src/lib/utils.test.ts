import { describe, expect, it } from 'vitest';
import { cn, isSameOriginAvatarPath } from './utils';

describe('cn', () => {
    it('merges class names and drops conflicting Tailwind utilities', () => {
        const isTrue: boolean = true;
        expect(cn('bg-red-500', isTrue && 'p-4', 'p-2')).toBe('bg-red-500 p-2');
    });

    it('drops falsy values', () => {
        const isFalse: boolean = false;
        expect(cn('a', isFalse && 'b', undefined, null, 'c')).toBe('a c');
    });
});

describe('isSameOriginAvatarPath', () => {
    it('accepts a same-origin relative path', () => {
        expect(isSameOriginAvatarPath('/uploads/avatar123.png')).toBe(true);
    });

    it('rejects a protocol-relative URL (M-9-5)', () => {
        expect(isSameOriginAvatarPath('//evil.example/x.png')).toBe(false);
        // Issue #540: ブラウザは '/\\' を '//' に正規化するため同様に拒否する
        expect(isSameOriginAvatarPath('/\\evil.example/x.png')).toBe(false);
        expect(isSameOriginAvatarPath('/\\\\evil.example/x.png')).toBe(false);
    });

    it('rejects an absolute external URL', () => {
        expect(isSameOriginAvatarPath('https://evil.example/x.png')).toBe(false);
    });

    it('rejects a path without a leading slash', () => {
        expect(isSameOriginAvatarPath('uploads/avatar123.png')).toBe(false);
    });

    it('rejects undefined, null, and empty string', () => {
        expect(isSameOriginAvatarPath(undefined)).toBe(false);
        expect(isSameOriginAvatarPath(null)).toBe(false);
        expect(isSameOriginAvatarPath('')).toBe(false);
    });
});

// #1285: 役割の名前の色も「色」として扱われ、後に書いたほうが勝つこと。
describe('cn と役割の色 (#1285)', () => {
    it('背景・文字・枠の色を、後のものが上書きする', () => {
        expect(cn('bg-primary', 'bg-slate-700')).toBe('bg-slate-700');
        expect(cn('bg-blue-600', 'bg-primary')).toBe('bg-primary');
        expect(cn('hover:bg-primary-hover', 'hover:bg-danger-hover')).toBe('hover:bg-danger-hover');
        expect(cn('text-dialog-ink', 'text-card-sub')).toBe('text-card-sub');
    });

    it('文字の大きさ・枠の太さは消さない', () => {
        expect(cn('text-sm', 'text-primary-ink')).toBe('text-sm text-primary-ink');
        expect(cn('border-2', 'border-danger')).toBe('border-2 border-danger');
    });
});
