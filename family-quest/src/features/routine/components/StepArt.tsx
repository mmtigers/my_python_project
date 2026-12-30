// すごろくの絵(文字が読めない子用)。../art/ に「ステップの key.webp」を置くだけで使われる。
import React from 'react';

const ART = import.meta.glob<string>('../art/*.webp', { eager: true, query: '?url', import: 'default' });

/** ステップの絵。まわりの枠いっぱいに広がる。絵の無い(あとから増えた)ステップは星にする。 */
const StepArt: React.FC<{ name: string }> = ({ name }) => {
    const src = ART[`../art/${name}.webp`];
    if (src) return <img src={src} alt="" draggable={false} className="block h-full w-full object-cover" />;
    return (
        <svg aria-hidden="true" viewBox="0 0 200 200" className="block h-full w-full">
            <rect width="200" height="200" fill="#fff0c9" />
            <path
                d="M100 30l21 45 49 6-36 34 9 49-43-24-43 24 9-49-36-34 49-6z"
                fill="#ffd23f" stroke="#5b4037" strokeWidth="6" strokeLinejoin="round"
            />
        </svg>
    );
};

export default StepArt;
