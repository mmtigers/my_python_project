import { render, screen, cleanup, fireEvent } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import MessageModal from './MessageModal';
import { Modal } from './Modal';

// #394: preventClose の間は背景タップ/ESC/×ボタンのいずれでも閉じられないこと、
// preventClose 解除後は従来通り閉じられることを検証する。あわせて role="dialog" /
// aria-modal が常に付与されることを確認する。

describe('Modal (#394)', () => {
    afterEach(() => {
        cleanup();
    });

    it('exposes role="dialog" and aria-modal="true"', () => {
        render(<Modal isOpen onClose={vi.fn()} title="タイトル">本文</Modal>);
        const dialog = screen.getByRole('dialog');
        expect(dialog).toHaveAttribute('aria-modal', 'true');
    });

    it('closes on backdrop click and Escape by default', () => {
        const onClose = vi.fn();
        const { container } = render(<Modal isOpen onClose={onClose}>本文</Modal>);

        const backdrop = container.querySelector('.absolute.inset-0.bg-black\\/80') as HTMLElement;
        fireEvent.click(backdrop);
        expect(onClose).toHaveBeenCalledTimes(1);

        fireEvent.keyDown(window, { key: 'Escape' });
        expect(onClose).toHaveBeenCalledTimes(2);
    });

    it('does not close on backdrop click, Escape, or the close button while preventClose is true', () => {
        const onClose = vi.fn();
        const { container } = render(
            <Modal isOpen onClose={onClose} preventClose title="確認">本文</Modal>
        );

        const backdrop = container.querySelector('.absolute.inset-0.bg-black\\/80') as HTMLElement;
        fireEvent.click(backdrop);
        fireEvent.keyDown(window, { key: 'Escape' });
        const closeButton = screen.getByRole('button');
        expect(closeButton).toBeDisabled();
        fireEvent.click(closeButton);

        expect(onClose).not.toHaveBeenCalled();
    });

    it('closes again once preventClose is lifted', () => {
        const onClose = vi.fn();
        const { rerender, container } = render(
            <Modal isOpen onClose={onClose} preventClose>本文</Modal>
        );
        fireEvent.keyDown(window, { key: 'Escape' });
        expect(onClose).not.toHaveBeenCalled();

        rerender(<Modal isOpen onClose={onClose}>本文</Modal>);
        const backdrop = container.querySelector('.absolute.inset-0.bg-black\\/80') as HTMLElement;
        fireEvent.click(backdrop);
        expect(onClose).toHaveBeenCalledTimes(1);
    });
});

// #660: アイコンのみの閉じるボタンにアクセシブルな名前が無く、スクリーンリーダーでは
// 「ボタン」としか読み上げられなかった。並行セッションからの指摘で、修正(aria-label 付与)は
// 入れたのに回帰テストが無いことが分かったため取り込む。
describe('Modal a11y (#660)', () => {
    afterEach(() => {
        cleanup();
    });

    it('閉じるボタンがアクセシブルな名前を持つ', () => {
        render(<Modal isOpen onClose={vi.fn()} title="タイトル">本文</Modal>);
        expect(screen.getByRole('button', { name: '閉じる' })).toBeInTheDocument();
    });

    it('閉じるボタンの名前でクリックできる', () => {
        const onClose = vi.fn();
        render(<Modal isOpen onClose={onClose} title="タイトル">本文</Modal>);
        fireEvent.click(screen.getByRole('button', { name: '閉じる' }));
        expect(onClose).toHaveBeenCalledTimes(1);
    });
});

// #1287: フォーカスの移動・復帰、Tab の循環、重なったときの ESC、読み上げ用の名前。
describe('Modal のキーボード操作と名前 (#1287)', () => {
    afterEach(() => {
        cleanup();
    });

    const focusOpener = () => {
        render(<button>ひらく</button>);
        const opener = screen.getByRole('button', { name: 'ひらく' });
        opener.focus();
        return opener;
    };

    it('開くと枠へフォーカスが移り、閉じると元のボタンへ戻る', () => {
        const opener = focusOpener();
        const { rerender } = render(<Modal isOpen onClose={vi.fn()} title="確認"><button>はい</button></Modal>);
        expect(screen.getByRole('dialog')).toHaveFocus();
        rerender(<Modal isOpen={false} onClose={vi.fn()} title="確認"><button>はい</button></Modal>);
        expect(opener).toHaveFocus();
    });

    it('開いている間に再描画しても、フォーカスを枠へ戻さない', () => {
        const { rerender } = render(<Modal isOpen onClose={vi.fn()} title="確認"><button>はい</button></Modal>);
        screen.getByRole('button', { name: 'はい' }).focus();
        rerender(<Modal isOpen onClose={vi.fn()} title="確認" preventClose><button>はい</button></Modal>);
        expect(screen.getByRole('button', { name: 'はい' })).toHaveFocus();
    });

    it('Tab は中だけを回る', () => {
        render(<Modal isOpen onClose={vi.fn()} title="確認"><button>はい</button></Modal>);
        const close = screen.getByRole('button', { name: '閉じる' });
        const yes = screen.getByRole('button', { name: 'はい' });
        yes.focus();
        fireEvent.keyDown(yes, { key: 'Tab' });
        expect(close).toHaveFocus();
        fireEvent.keyDown(close, { key: 'Tab', shiftKey: true });
        expect(yes).toHaveFocus();
        screen.getByRole('dialog').focus();
        fireEvent.keyDown(screen.getByRole('dialog'), { key: 'Tab', shiftKey: true });
        expect(yes).toHaveFocus();
    });

    it('押せるものが無い間は、Tab で後ろの画面へ抜けない', () => {
        focusOpener();
        render(<Modal isOpen onClose={vi.fn()} title="確認" preventClose>送信中</Modal>);
        const dialog = screen.getByRole('dialog');
        expect(fireEvent.keyDown(dialog, { key: 'Tab' })).toBe(false);
        expect(dialog).toHaveFocus();
    });

    it('重なっているときの ESC は、一番手前だけを閉じる', () => {
        const closeBack = vi.fn();
        const closeFront = vi.fn();
        const back = (onClose: () => void) => <Modal isOpen onClose={onClose} title="確認">本文</Modal>;
        const { rerender } = render(back(closeBack));
        const front = render(<Modal isOpen onClose={closeFront} title="エラー">本文</Modal>);
        // 後ろの onClose が変わると、キーの受け付けは後ろのほうが後に登録される。
        const newCloseBack = vi.fn();
        rerender(back(newCloseBack));
        closeFront.mockImplementation(() => front.unmount());

        fireEvent.keyDown(window, { key: 'Escape' });
        expect(closeFront).toHaveBeenCalledTimes(1);
        expect(closeBack).not.toHaveBeenCalled();
        expect(newCloseBack).not.toHaveBeenCalled();

        fireEvent.keyDown(window, { key: 'Escape' });
        expect(newCloseBack).toHaveBeenCalledTimes(1);
    });

    it('手前が閉じられない間は、ESC で後ろも閉じない', () => {
        const closeBack = vi.fn();
        render(<Modal isOpen onClose={closeBack} title="確認">本文</Modal>);
        render(<Modal isOpen onClose={vi.fn()} title="送信中" preventClose>本文</Modal>);
        fireEvent.keyDown(window, { key: 'Escape' });
        expect(closeBack).not.toHaveBeenCalled();
    });

    it('手前が閉じて戻り先が無いときは、後ろのダイアログへ戻る', () => {
        render(<Modal isOpen onClose={vi.fn()} title="確認">本文</Modal>);
        (document.activeElement as HTMLElement).blur();
        const front = render(<Modal isOpen onClose={vi.fn()} title="エラー">本文</Modal>);
        front.unmount();
        expect(screen.getByRole('dialog', { name: '確認' })).toHaveFocus();
    });

    it('後ろが先に閉じても、手前のフォーカスを動かさず、最後は元のボタンへ戻る', () => {
        const opener = focusOpener();
        const back = render(<Modal isOpen onClose={vi.fn()} title="確認">本文</Modal>);
        const front = render(<Modal isOpen onClose={vi.fn()} title="エラー">本文</Modal>);
        back.unmount();
        expect(screen.getByRole('dialog', { name: 'エラー' })).toHaveFocus();
        front.unmount();
        expect(opener).toHaveFocus();
    });

    it('題名が文字列でなくても、読み上げ用の名前が付く', () => {
        render(<MessageModal title="通信エラー" message="もう一度お試しください" onClose={vi.fn()} />);
        expect(screen.getByRole('dialog', { name: '通信エラー' })).toBeInTheDocument();
    });
});
