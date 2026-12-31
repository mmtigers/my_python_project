import React from "react";
import { Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { motion, HTMLMotionProps } from "framer-motion";
import { useSound } from "@/hooks/useSound";

type ButtonVariant = "primary" | "secondary" | "danger" | "success" | "warning" | "ghost" | "outline";
type ButtonSize = "sm" | "md" | "lg" | "icon";

interface ButtonProps extends Omit<HTMLMotionProps<"button">, "ref"> {
    variant?: ButtonVariant;
    size?: ButtonSize;
    isLoading?: boolean;
    // 押しても音を鳴らさない(カメラの画面用。#1298)
    silent?: boolean;
    children?: React.ReactNode;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
    ({ className, variant = "primary", size = "md", isLoading, silent, children, disabled, onClick, ...props }, ref) => {
        const { play } = useSound();

        // ベーススタイル（共通）
        const baseStyles = "inline-flex items-center justify-center rounded font-bold transition-all focus:outline-none focus:ring-2 focus:ring-offset-2 disabled:opacity-50 disabled:pointer-events-none";

        // バリエーション（色・見た目）
        const variants = {
            primary: "bg-primary text-primary-ink border-2 border-blue-400 hover:bg-primary-hover shadow-lg shadow-blue-900/50",
            secondary: "bg-slate-700 text-slate-200 border-2 border-slate-500 hover:bg-slate-600",
            success: "bg-success text-success-ink border-2 border-green-400 hover:bg-success-hover shadow-lg shadow-green-900/50",
            danger: "bg-danger text-danger-ink border-2 border-red-400 hover:bg-danger-hover shadow-lg shadow-red-900/50",
            warning: "bg-amber-700 text-white border-2 border-amber-300 hover:bg-amber-800 shadow-lg shadow-amber-900/50",
            ghost: "bg-transparent text-slate-300 hover:text-white hover:bg-slate-800",
            outline: "bg-transparent border-2 border-slate-600 text-slate-300 hover:border-slate-400 hover:text-white",
        };

        // サイズ。どれも押せる範囲を44px以上にする(#1291)
        const sizes = {
            sm: "min-h-[44px] px-3 text-xs",
            md: "min-h-[44px] px-4 py-2 text-sm",
            lg: "h-12 px-6 text-base",
            icon: "h-11 w-11",
        };

        // ★ラップ関数: 音を鳴らしてから元のonClickを実行
        const handleClick = (e: React.MouseEvent<HTMLButtonElement>) => {
            if (!disabled && !isLoading && !silent) {
                play('tap');
            }
            if (onClick) {
                onClick(e);
            }
        };

        return (
            <motion.button
                ref={ref}
                className={cn(baseStyles, variants[variant], sizes[size], className)}
                disabled={disabled || isLoading}
                whileTap={{ scale: 0.95 }}
                transition={{ type: "spring", stiffness: 400, damping: 17 }}
                onClick={handleClick}
                {...props}


            >
                {isLoading && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                {children}
            </motion.button>
        );
    }
);

Button.displayName = "Button";