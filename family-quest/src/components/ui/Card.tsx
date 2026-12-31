import React from 'react';
import { cn } from '@/lib/utils';

interface CardProps extends React.HTMLAttributes<HTMLDivElement> {
    // item: 押せる品物 / disabled: 持っているが今は使えない・買えない品物
    variant?: 'item' | 'disabled';
    children: React.ReactNode;
}

const VARIANT_CLASSES = {
    item: 'border-white bg-blue-900/80 text-white',
    disabled: 'border-gray-700 bg-card text-gray-300 cursor-not-allowed',
};

// ごほうび・もちものの品物1つ分のカード。色は variant で選び、呼び出し側の className では変えない(#1288)。
export const Card: React.FC<CardProps> = ({ variant = 'item', className, children, onClick, onKeyDown, ...props }) => {
    const isDisabled = variant === 'disabled';

    // #412(F-L5): onClickを持つCardはRewardList/InventoryListで
    // 広く使われているが、以前はただのdivだったためキーボード操作(Tab移動・
    // Enter/Space押下)で選択・操作できなかった。onClickがある場合のみ
    // role="button"・tabIndex・Enter/Space→onClickのキーボードハンドラを付与する。
    const handleKeyDown = onClick
        ? (e: React.KeyboardEvent<HTMLDivElement>) => {
            if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                onClick(e as unknown as React.MouseEvent<HTMLDivElement>);
            }
            onKeyDown?.(e);
        }
        : onKeyDown;

    return (
        <div
            {...props}
            onClick={onClick}
            onKeyDown={handleKeyDown}
            role={onClick ? (props.role ?? 'button') : props.role}
            // #660: 押せないことを支援技術にも伝える。
            aria-disabled={onClick ? isDisabled : undefined}
            tabIndex={onClick ? (isDisabled ? -1 : props.tabIndex ?? 0) : props.tabIndex}
            className={cn(
                'border p-2 rounded flex justify-between items-center transition-all relative overflow-hidden select-none',
                VARIANT_CLASSES[variant],
                onClick && !isDisabled && 'cursor-pointer hover:bg-blue-800 active:scale-[0.98]',
                className,
            )}
        >
            {children}
        </div>
    );
};
