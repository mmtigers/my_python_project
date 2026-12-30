// すごろくの絵(文字が読めない子用)。絵の置き場所は ../routineArt.ts を参照。
import React from 'react';
import { getStepArt } from '../routineArt';

/** ステップの絵。まわりの枠いっぱいに広がる。絵の無い(あとから増えた)ステップは星にする。 */
const StepArt: React.FC<{ name: string }> = ({ name }) => {
    const src = getStepArt(name);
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
