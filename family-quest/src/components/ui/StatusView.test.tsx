import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { StatusView } from './StatusView';

describe('StatusView (#1293)', () => {
    afterEach(() => cleanup());

    it('読み込み中と空は、通知として伝える', () => {
        render(<StatusView kind="loading" title="よみこみちゅう…" />);
        expect(screen.getByRole('status')).toHaveTextContent('よみこみちゅう…');
        expect(screen.queryByRole('button')).toBeNull();
    });

    it('エラーは警告として伝え、やり直せる', () => {
        const onRetry = vi.fn();
        render(<StatusView kind="error" icon="📡" title="よみこめませんでした" text="通信を確かめてね" onRetry={onRetry} />);
        expect(screen.getByRole('alert')).toHaveTextContent('通信を確かめてね');
        fireEvent.click(screen.getByRole('button', { name: 'もう一度ためす' }));
        expect(onRetry).toHaveBeenCalledTimes(1);
    });
});
