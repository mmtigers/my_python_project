import React from 'react';

/** すごろくの絵。大きさは font-size で決まる。 */
const StepPictureIcon: React.FC<{ emoji: string }> = ({ emoji }) => {
    if (emoji !== 'toothbrush') return <span aria-hidden="true" className="leading-tight">{emoji}</span>;
    return (
        <svg aria-hidden="true" viewBox="0 0 100 100" width="1.15em" height="1.15em" className="inline-block">
            <g transform="rotate(-45 50 50)" stroke="#475569" strokeWidth="3" strokeLinejoin="round">
                <rect x="4" y="48" width="92" height="13" rx="6.5" fill="#38bdf8" />
                <path d="M66 48V33h26v15z" fill="#fff" />
                <path d="M72.5 34v13M79 34v13M85.5 34v13" strokeWidth="2" />
                <path d="M64 33q-3-9 6-10 4-8 11-3 10-3 11 5 6 3 2 8z" fill="#bae6fd" />
            </g>
        </svg>
    );
};

export default StepPictureIcon;
