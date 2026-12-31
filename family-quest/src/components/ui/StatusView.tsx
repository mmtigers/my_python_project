import React from 'react';
import { Loader2 } from 'lucide-react';
import { Button } from './Button';

interface StatusViewProps {
    kind: 'loading' | 'empty' | 'error';
    title: string;
    text?: React.ReactNode;
    // 読み込み中は回転を出すので使わない。
    icon?: string;
    onRetry?: () => void;
}

/** 読み込み中・空・エラーの表示。画面ごとに言葉や形が変わらないよう、ここにまとめる(#1293)。 */
export const StatusView: React.FC<StatusViewProps> = ({ kind, title, text, icon, onRetry }) => (
    <div
        role={kind === 'error' ? 'alert' : 'status'}
        className="flex flex-col items-center text-center gap-2 py-10 px-6 rounded-xl border-2 border-dashed border-gray-700 text-page-ink"
    >
        {kind === 'loading'
            ? <Loader2 aria-hidden="true" size={40} className="animate-spin text-yellow-400" />
            : icon && <div aria-hidden="true" className="text-5xl">{icon}</div>}
        <p className="text-lg font-bold">{title}</p>
        {text && <p className="text-sm text-gray-300">{text}</p>}
        {onRetry && <Button className="mt-2" onClick={onRetry}>もう一度ためす</Button>}
    </div>
);
