import React, { useEffect, useId, useRef } from "react";
import { X } from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "./Button";

// 開いているダイアログ(後ろほど手前)。重なったとき、キー操作を一番手前だけに効かせるために持つ。
// opener は、閉じたときにフォーカスを戻す先。
interface OpenDialog {
    element: HTMLElement;
    opener: Element | null;
}
const openDialogs: OpenDialog[] = [];

const getFrontmost = (): HTMLElement | undefined => openDialogs[openDialogs.length - 1]?.element;

// 無効なボタンにも tabindex が付く(framer-motion が付ける)ので、:disabled は全体から外す。
const FOCUSABLE = ':is(button, a[href], input, select, textarea, [tabindex]):not(:disabled, [tabindex="-1"])';

// 隠してあるファイル選択などは、Tab の行き先に数えない(checkVisibility の無い古い端末では数える)。
const getFocusable = (dialog: HTMLElement): HTMLElement[] =>
    [...dialog.querySelectorAll<HTMLElement>(FOCUSABLE)].filter((el) => el.checkVisibility?.() ?? true);

interface ModalProps {
    isOpen: boolean;
    onClose: () => void;
    title?: React.ReactNode;
    children: React.ReactNode;
    footer?: React.ReactNode;
    maxWidth?: "sm" | "md" | "lg" | "xl";
    // #394: 応答待ち中(購入/却下の確認APIを実行中等)は、背景タップ・ESC・×ボタンの
    // いずれでも閉じられないようにするためのフラグ。true の間、リクエストは継続したまま
    // モーダルだけが消えて「モーダルを残して再試行できるようにする」という設計意図が
    // 崩れるのを防ぐ。
    preventClose?: boolean;
}

export const Modal: React.FC<ModalProps> = ({
    isOpen,
    onClose,
    title,
    children,
    footer,
    maxWidth = "sm",
    preventClose = false,
}) => {
    const dialogRef = useRef<HTMLDivElement>(null);
    const titleId = useId();

    // #1287: 開いたらダイアログの枠へ、閉じたら元のボタンへフォーカスを移す。
    // 最初のフォーカスを「はい」などに置くと、Enter の押し間違いで実行されるので、枠に置く。
    useEffect(() => {
        const element = dialogRef.current;
        if (!isOpen || !element) return;
        const entry: OpenDialog = { element, opener: document.activeElement };
        openDialogs.push(entry);
        element.focus({ preventScroll: true });

        return () => {
            const index = openDialogs.indexOf(entry);
            openDialogs.splice(index, 1);
            const above = openDialogs[index];
            if (above) {
                // 後ろのダイアログが先に閉じた。手前のフォーカスは動かさず、戻り先だけ引き継ぐ。
                if (!above.opener?.isConnected || above.opener === document.body) above.opener = entry.opener;
                return;
            }
            const { opener } = entry;
            if (opener instanceof HTMLElement && opener.isConnected && opener !== document.body) {
                opener.focus({ preventScroll: true });
            } else {
                // 押したボタンが送信中で無効になっていたときなど。後ろにダイアログが残っていれば、そこへ戻す。
                getFrontmost()?.focus({ preventScroll: true });
            }
        };
    }, [isOpen]);

    // ESCキーで閉じる(#394: preventClose中は無効化する)。Tab は中だけを回る。
    // #1287: ダイアログが重なっているときは、一番手前だけが反応する。
    useEffect(() => {
        if (!isOpen) return;
        const handleKeyDown = (e: KeyboardEvent) => {
            const dialog = dialogRef.current;
            // 手前が閉じた直後に、同じ1回の ESC で後ろまで閉じないよう、処理済みの印(defaultPrevented)も見る。
            if (!dialog || e.defaultPrevented || getFrontmost() !== dialog) return;
            if (e.key === "Escape" && !preventClose) {
                e.preventDefault();
                onClose();
            }
            if (e.key === "Tab") {
                const focusable = getFocusable(dialog);
                const first = focusable[0] ?? dialog;
                const last = focusable[focusable.length - 1] ?? dialog;
                const active = document.activeElement;
                // 端(または枠・外)にいるときだけ反対の端へ送り、途中はブラウザに任せる。
                const isAtEdge = active === dialog || active === (e.shiftKey ? first : last);
                if (dialog.contains(active) && !isAtEdge) return;
                e.preventDefault();
                (e.shiftKey ? last : first).focus();
            }
        };
        window.addEventListener("keydown", handleKeyDown);
        return () => window.removeEventListener("keydown", handleKeyDown);
    }, [isOpen, preventClose, onClose]);

    if (!isOpen) return null;

    const maxWidthClasses = {
        sm: "max-w-sm",
        md: "max-w-md",
        lg: "max-w-lg",
        xl: "max-w-xl",
    };

    // #394: preventClose中は onClose 自体を渡さない(呼び出し元のクリックハンドラを
    // undefined にすることで、背景タップ/×ボタンのどちらからも閉じられなくする)。
    const handleClose = preventClose ? undefined : onClose;

    return (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 animate-in fade-in duration-200">
            {/* 背景 (Backdrop) */}
            <div
                className="absolute inset-0 bg-black/80 backdrop-blur-sm"
                onClick={handleClose}
            />

            {/* コンテンツ本体 */}
            {/* #1287: 画面より高いときは枠の中だけをスクロールし、見出し(×)とフッターは常に見せる。
                枠そのものをスクロールさせるのは、フォーカスが枠にあるまま矢印キーで読めるようにするため。 */}
            <div
                ref={dialogRef}
                role="dialog"
                aria-modal="true"
                aria-labelledby={title ? titleId : undefined}
                tabIndex={-1}
                className={cn(
                    "relative bg-slate-800 border-2 border-slate-600 rounded-lg shadow-2xl w-full max-h-full overflow-x-hidden overflow-y-auto overscroll-contain outline-none animate-in zoom-in-95 duration-200",
                    maxWidthClasses[maxWidth]
                )}>
                {/* ヘッダー */}
                {/* onCloseは必須propsなので常にヘッダーを表示、またはtitleがある時のみ表示など調整 */}
                {/* 下の文字が透けないよう、枠と同じ色を敷いてから半透明の色を重ねる */}
                <div className="sticky top-0 z-10 bg-slate-800">
                <div className="flex items-center justify-between p-4 border-b border-slate-700 bg-slate-900/50">
                    <h3 id={titleId} className="text-lg font-bold text-white flex-1">{title}</h3>
                    <Button variant="ghost" size="icon" onClick={handleClose} disabled={preventClose} aria-label="閉じる" className="h-8 w-8 -mr-2">
                        <X size={18} />
                    </Button>
                </div>
                </div>

                {/* ボディ */}
                <div className="p-6 text-slate-200">
                    {children}
                </div>

                {/* フッター */}
                {footer && (
                    <div className="sticky bottom-0 z-10 bg-slate-800">
                        <div className="p-4 bg-slate-900/50 border-t border-slate-700 flex justify-end gap-3">
                            {footer}
                        </div>
                    </div>
                )}
            </div>
        </div>
    );
};