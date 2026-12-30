// すごろくの絵(文字が読めない子用)。女の子がその動作をしているところを、1枚 200x200 で描く。
import React from 'react';

const LINE = '#5b4037';
const SKIN = '#ffe0c7';
const HAIR = '#5a3a2e';
const PINK = '#ff8fab';
const CHEEK = '#ff9d9d';

type Mouth = 'smile' | 'open' | 'eat' | 'sleep' | 'teeth';

/** 女の子の顔。(0,0) が顔の中心で、幅はおよそ100。 */
const Face: React.FC<{ x: number; y: number; size?: number; mouth?: Mouth; closed?: boolean }> = ({ x, y, size = 1, mouth = 'smile', closed }) => (
    <g transform={`translate(${x} ${y}) scale(${size})`} stroke={LINE} strokeWidth="4" strokeLinecap="round" strokeLinejoin="round">
        <path d="M-50 8C-56-34-32-56 0-56S56-34 50 8q2 24-8 34h-84q-10-10-8-34z" fill={HAIR} />
        <ellipse cx="-43" cy="8" rx="8" ry="10" fill={SKIN} />
        <ellipse cx="43" cy="8" rx="8" ry="10" fill={SKIN} />
        <path d="M-42 0C-42-34-26-42 0-42S42-34 42 0 24 42 0 42-42 34-42 0z" fill={SKIN} />
        <path d="M-44-2C-46-40-24-50 0-50s46 10 44 48Q34-12 30-26 12-12-8-14q6-4 8-10-16 14-34 12-4 6-10 10z" fill={HAIR} stroke="none" />
        <path d="M28-46l-16-12q-6 14 2 22zM30-46l18-8q4 14-6 20z" fill={PINK} strokeWidth="3" />
        <circle cx="29" cy="-45" r="5" fill="#ffc2d1" strokeWidth="3" />
        <g stroke="none">
            <ellipse cx="-27" cy="17" rx="8" ry="5" fill={CHEEK} opacity=".75" />
            <ellipse cx="27" cy="17" rx="8" ry="5" fill={CHEEK} opacity=".75" />
        </g>
        {closed ? (
            <path d="M-24 5q7 7 14 0M10 5q7 7 14 0" fill="none" />
        ) : (
            <g stroke="none">
                <ellipse cx="-17" cy="4" rx="5.5" ry="7.5" fill="#3b2a25" />
                <ellipse cx="17" cy="4" rx="5.5" ry="7.5" fill="#3b2a25" />
                <circle cx="-15" cy="1" r="2.2" fill="#fff" />
                <circle cx="19" cy="1" r="2.2" fill="#fff" />
            </g>
        )}
        {mouth === 'smile' && <path d="M-9 20q9 10 18 0" fill="none" />}
        {mouth === 'open' && <path d="M-11 18h22q-1 16-11 16t-11-16z" fill="#d9485f" strokeWidth="3" />}
        {mouth === 'eat' && <ellipse cx="0" cy="25" rx="9" ry="8" fill="#d9485f" strokeWidth="3" />}
        {mouth === 'sleep' && <ellipse cx="0" cy="24" rx="4" ry="4" fill="#d9485f" strokeWidth="3" />}
        {mouth === 'teeth' && (
            <g strokeWidth="3">
                <rect x="-17" y="15" width="34" height="18" rx="8" fill="#fff" />
                <path d="M-17 24h34M-7 15v18M6 15v18" strokeWidth="1.8" />
            </g>
        )}
    </g>
);

const G: React.FC<React.PropsWithChildren<{ w?: number }>> = ({ w = 4, children }) => (
    <g stroke={LINE} strokeWidth={w} strokeLinecap="round" strokeLinejoin="round">{children}</g>
);
const Day = () => <rect width="200" height="200" fill="#d9f1ff" />;
const Night = () => (
    <>
        <rect width="200" height="200" fill="#3d4a8f" />
        <path d="M172 14a22 22 0 1 0 14 34 19 19 0 0 1-14-34z" fill="#ffe27a" />
        <g fill="#fff3b8">
            <circle cx="22" cy="28" r="3.5" /><circle cx="46" cy="14" r="2.5" /><circle cx="14" cy="66" r="2.5" /><circle cx="184" cy="84" r="3" />
        </g>
    </>
);
const Sun = () => (
    <g stroke="#f59e0b" strokeWidth="5" strokeLinecap="round">
        <circle cx="30" cy="30" r="15" fill="#ffc940" stroke="none" />
        <path d="M30 4v5M30 51v5M4 30h5M51 30h5M12 12l3 3M45 45l3 3M48 12l-3 3M15 45l-3 3" />
    </g>
);
const Bubbles: React.FC<{ at: [number, number, number][] }> = ({ at }) => (
    <g stroke="#7cc4ea" strokeWidth="2.5">
        {at.map(([x, y, r]) => (
            <React.Fragment key={`${x}-${y}`}>
                <circle cx={x} cy={y} r={r} fill="#fff" fillOpacity=".92" />
                <path d={`M${x - r * 0.5} ${y - r * 0.1}q${r * 0.1}-${r * 0.4} ${r * 0.45}-${r * 0.45}`} fill="none" />
            </React.Fragment>
        ))}
    </g>
);
const Drops: React.FC<{ at: [number, number][] }> = ({ at }) => (
    <g fill="#4db5ee" stroke="#2f8fc9" strokeWidth="2">
        {at.map(([x, y]) => <path key={`${x}-${y}`} d={`M${x} ${y}q9 12 0 17-9-5 0-17z`} />)}
    </g>
);
/** 握った手。袖口は下向き。 */
const Hand: React.FC<{ x: number; y: number }> = ({ x, y }) => <G><circle cx={x} cy={y} r="12" fill={SKIN} /></G>;

const Meal: React.FC<{ night?: boolean }> = ({ night }) => (
    <>
        {night ? <Night /> : <><Day /><Sun /></>}
        <G><path d="M52 158q2-46 48-46t48 46z" fill={night ? '#a78bfa' : '#ffd166'} /></G>
        <Face x={100} y={78} mouth="eat" />
        <G>
            <rect x="-6" y="152" width="212" height="54" fill="#d99a5b" />
            {night ? (
                <>
                    <ellipse cx="88" cy="160" rx="54" ry="18" fill="#fff" />
                    <path d="M50 156q8-26 36-22 6 14-2 28-22 4-34-6z" fill="#fff" />
                    <path d="M84 162q-4-22 16-26 32 2 30 20-18 12-46 6z" fill="#b8651f" />
                    <path d="M100 146l9-2 1 9-9 1zM116 150l8 1-2 7-8-1z" fill="#ff9142" strokeWidth="2.5" />
                </>
            ) : (
                <>
                    <path d="M44 146q6-24 32-24t32 24z" fill="#fff" />
                    <path d="M40 146h72q-2 32-24 36H64q-22-4-24-36z" fill="#4f8fe0" />
                    <path d="M52 160q24 8 48 0" fill="none" stroke="#fff" />
                    <path d="M62 134l5-3M74 130l5 2M86 135l5-2M70 140l5-1M82 141h4" stroke="#c9c2bb" strokeWidth="3" />
                    <path d="M60 114q-6-7 0-13t0-13M78 112q-6-7 0-13" fill="none" stroke="#a9b6c4" />
                </>
            )}
            <path d="M150 140L122 108" fill="none" strokeWidth="11" />
            <path d="M150 140L122 108" fill="none" stroke="#cfd8e3" strokeWidth="5" />
            <ellipse cx="116" cy="102" rx="13" ry="9" transform="rotate(46 116 102)" fill="#e6ecf3" />
            <ellipse cx="115" cy="100" rx="8" ry="5" transform="rotate(46 115 100)" fill={night ? '#b8651f' : '#fff'} strokeWidth="2" />
        </G>
        <Hand x={150} y={142} />
    </>
);

const Teeth: React.FC<{ night?: boolean }> = ({ night }) => (
    <>
        {night ? <Night /> : <><Day /><Sun /></>}
        <G><path d="M34 206q4-54 66-54t66 54z" fill={night ? '#8ea2ff' : '#ffd166'} /></G>
        <Face x={96} y={92} size={1.32} mouth="teeth" />
        <g transform="translate(10 19)" stroke={LINE} strokeWidth="4" strokeLinecap="round" strokeLinejoin="round">
            <path d="M104 118L186 138" fill="none" strokeWidth="17" />
            <path d="M104 118L186 138" fill="none" stroke="#25b7a0" strokeWidth="9" />
            <path d="M88 105l28 7-3 13-28-7z" fill="#25b7a0" strokeWidth="3" />
            <path d="M91 95l27 7-3 11-27-7z" fill="#fff" strokeWidth="3" />
            <path d="M98 98l-2 9M105 99l-2 10M112 101l-2 10" strokeWidth="2" />
        </g>
        <Bubbles at={[[70, 140, 8], [82, 148, 6], [64, 126, 5], [58, 146, 4]]} />
        <Hand x={174} y={153} />
    </>
);

const Paper: React.FC<React.PropsWithChildren> = ({ children }) => (
    <>
        <rect width="200" height="200" fill="#e8b77d" />
        <path d="M0 60h200M0 140h200" stroke="#d9a466" strokeWidth="4" />
        <G>{children}</G>
    </>
);
/** 鉛筆(またはクレヨン)を持った手。先は (0,0)。 */
const Writing: React.FC<{ x: number; y: number; color: string }> = ({ x, y, color }) => (
    <G>
        <g transform={`translate(${x} ${y})`}>
            <path d="M44 66L104 92 92 132 20 96z" fill={PINK} />
            <path d="M0 0l22 8L82-54 62-74 4-18z" fill={color} />
            <path d="M0 0l22 8-18-26z" fill="#ffe6c4" />
            <path d="M0 0l8 3-6-10z" fill={LINE} />
            <path d="M22 30q-10-18 6-24l24-12q14 0 10 14 14 4 10 18 10 10-4 34L40 70Q22 56 22 30z" fill={SKIN} />
            <path d="M34 16l24-8M40 32l30-6M42 48l28-6" fill="none" strokeWidth="3" />
        </g>
    </G>
);

const ART: Record<string, React.ReactNode> = {
    meal: <Meal />,
    dinner: <Meal night />,
    teeth: <Teeth />,
    nightteeth: <Teeth night />,
    clothes: (
        <>
            <Day /><Sun />
            <G>
                <path d="M76 196v-34h48v34z" fill={SKIN} />
                <path d="M22 60l18-12 24 44 16 8h40l16-8 24-44 18 12-24 70-20 6v44H66v-44l-20-6z" fill="#ff7f6e" />
                <path d="M71 134h58M71 151h58M71 168h58" stroke="#fff" strokeWidth="7" />
                <path d="M66 136v44h68v-44" fill="none" />
            </G>
            <Face x={100} y={72} size={0.92} mouth="open" />
            <Hand x={28} y={48} /><Hand x={172} y={48} />
        </>
    ),
    wash: (
        <>
            <Day />
            <G><path d="M44 206q4-54 56-54t56 54z" fill="#ffd166" /></G>
            <Face x={100} y={84} size={1.25} closed />
            <G>
                <path d="M46 176q-12-46 2-66 8-10 14 0l8 30-6 36zM154 176q12-46-2-66-8-10-14 0l-8 30 6 36z" fill={SKIN} />
                <path d="M54 112l6 24M146 112l-6 24" fill="none" strokeWidth="3" />
                <path d="M-6 170h212v36H-6z" fill="#fff" />
                <path d="M16 170h168q-8 20-34 20H50q-26 0-34-20z" fill="#8fd6f7" />
            </G>
            <Bubbles at={[[66, 100, 12], [80, 114, 10], [62, 118, 9], [134, 100, 12], [120, 114, 10], [138, 118, 9], [100, 64, 8], [112, 58, 6]]} />
            <Drops at={[[24, 104], [176, 104], [30, 138], [170, 138]]} />
        </>
    ),
    toilet: (
        <>
            <rect width="200" height="200" fill="#ffeef3" />
            <rect y="172" width="200" height="28" fill="#f6c9d4" />
            <G>
                <rect x="54" y="78" width="92" height="58" rx="10" fill="#fff" />
                <path d="M48 134h104q0 26-26 34l4 22H70l4-22q-26-8-26-34z" fill="#fff" />
                <path d="M70 132q0-34 30-34t30 34z" fill="#ffd166" />
                <path d="M64 130h72q6 0 6 8t-8 8H66q-8 0-8-8t6-8z" fill="#ffc2d1" />
                <path d="M76 126h20v38q0 8-10 8t-10-8zM104 126h20v38q0 8-10 8t-10-8z" fill={SKIN} />
                <path d="M74 162h22v14H70q-2-10 4-14zM104 162h22q6 4 4 14h-26z" fill="#ff7f6e" />
                <rect x="160" y="96" width="34" height="8" rx="4" fill="#b9c3cf" />
                <path d="M164 104h26v24h-26z" fill="#fff" />
                <path d="M164 128h26v20q-7 5-13 0t-13 0z" fill="#fff" />
            </G>
            <Face x={100} y={62} size={0.9} />
        </>
    ),
    print: (
        <Paper>
            <path d="M22 18h136v170H22z" fill="#fff" />
            <circle cx="56" cy="54" r="18" fill="#ffd166" />
            <path d="M96 36h38v36H96z" fill="#8fd6f7" />
            <path d="M56 94l20 36H36z" fill="#ff9db0" />
            <path d="M38 158h44" strokeWidth="5" stroke="#b9c3cf" />
            <path d="M96 118q8-22 18-4" fill="none" stroke="#e5484d" strokeWidth="7" />
            <Writing x={110} y={118} color="#e5484d" />
        </Paper>
    ),
    homework: (
        <Paper>
            <path d="M18 14h146v174H18z" fill="#fff" />
            <g fill="none" stroke="#b8c2cf" strokeWidth="9" strokeDasharray="1 15">
                <path d="M40 46h100M40 92q18-32 36 0t36 0 32 0M40 142q20-34 40 0t40 0" />
            </g>
            <path d="M40 46h100M40 92q18-32 36 0 8 12 16 12" fill="none" stroke="#3b82f6" strokeWidth="9" />
            <Writing x={93} y={105} color="#ffc940" />
        </Paper>
    ),
    handwash: (
        <>
            <Day />
            <G>
                <path d="M150-6h30v40q0 12-12 12h-46v18H92V40q0-16 16-16h42z" fill="#c4ced9" />
                <path d="M94 62h26v50H94z" fill="#7fd0f7" stroke="#2f8fc9" />
                <path d="M102 70v34M112 74v28" stroke="#fff" />
                <path d="M-6 172h212v34H-6z" fill="#fff" />
                <path d="M14 172h172q-10 20-36 20H50q-26 0-36-20z" fill="#8fd6f7" />
                <path d="M-6 118l30-12 10 40-40 22z" fill={PINK} />
                <path d="M206 118l-30-12-10 40 40 22z" fill={PINK} />
                <path d="M26 108q22-14 46-10l40 6q10 4 4 13l-28 1 34 6q8 6 0 13l-32 1 20 5q5 8-4 11l-42 2q-20 0-32-10z" fill={SKIN} />
                <path d="M174 108q-18-16-38-12l-30 12q-8 8 2 14l22-2-28 14q-4 10 6 12l28-8-16 14q0 9 10 8l34-14z" fill={SKIN} />
            </G>
            <Bubbles at={[[84, 106, 13], [104, 98, 11], [122, 108, 13], [70, 120, 9], [98, 126, 15], [126, 132, 11], [78, 142, 11], [106, 150, 9], [50, 78, 9], [38, 58, 6], [144, 76, 8], [62, 54, 5]]} />
            <Drops at={[[60, 152], [140, 154]]} />
        </>
    ),
    snack: (
        <>
            <rect width="200" height="200" fill="#fff0c9" />
            <G><path d="M52 160q2-48 48-48t48 48z" fill="#7dd3a8" /></G>
            <Face x={92} y={78} mouth="eat" />
            <G>
                <rect x="-6" y="154" width="212" height="54" fill="#d99a5b" />
                <ellipse cx="66" cy="170" rx="52" ry="15" fill="#fff" />
                <circle cx="44" cy="156" r="17" fill="#d99548" /><circle cx="86" cy="156" r="17" fill="#d99548" /><circle cx="65" cy="146" r="17" fill="#e2a55c" />
                <path d="M144 126h40l-5 50h-30z" fill="#fff" />
                <path d="M172 126l8-26" fill="none" stroke="#ff7f6e" strokeWidth="6" />
                <circle cx="112" cy="112" r="19" fill="#e2a55c" />
            </G>
            <g fill="#6b3f22">
                <circle cx="38" cy="154" r="3" /><circle cx="49" cy="162" r="3" /><circle cx="60" cy="142" r="3" /><circle cx="71" cy="150" r="3" /><circle cx="83" cy="162" r="3" /><circle cx="94" cy="153" r="3" />
                <circle cx="106" cy="106" r="3.4" /><circle cx="118" cy="107" r="3.4" /><circle cx="108" cy="119" r="3.4" />
            </g>
            <Hand x={128} y={124} />
        </>
    ),
    free: (
        <>
            <rect width="200" height="200" fill="#c9f0d6" />
            <G>
                <path d="M60 178q-2-62 40-62t40 62z" fill="#ff9db0" />
                <path d="M66 138L34 104M134 138l32-34" fill="none" strokeWidth="19" />
                <path d="M66 138L34 104M134 138l32-34" fill="none" stroke={SKIN} strokeWidth="11" />
                <circle cx="42" cy="164" r="25" fill="#fff" />
                <path d="M42 139q-14 24 0 50M42 139q14 24 0 50M18 158q24 12 48 0" fill="#ff7f6e" />
                <rect x="124" y="152" width="34" height="34" rx="4" fill="#ffd166" /><rect x="160" y="152" width="34" height="34" rx="4" fill="#6bb8f0" /><path d="M142 150l18-28 18 28z" fill="#ef6f6c" />
            </G>
            <Face x={100} y={78} mouth="open" />
            <Hand x={32} y={100} /><Hand x={168} y={100} />
        </>
    ),
    bath: (
        <>
            <rect width="200" height="200" fill="#d7f3f5" />
            <path d="M0 40h200M0 80h200M0 120h200M50 0v140M100 0v140M150 0v140" stroke="#bfe6ea" strokeWidth="3" />
            <G>
                <path d="M190 100V32q0-14-14-14h-8" fill="none" strokeWidth="10" />
                <path d="M190 100V32q0-14-14-14h-8" fill="none" stroke="#c4ced9" strokeWidth="4" />
                <path d="M172 10l-24 8 12 22 18-18z" fill="#c4ced9" />
            </G>
            <Drops at={[[146, 38], [134, 52], [152, 58]]} />
            <G><path d="M52 142q4-32 42-32t42 32z" fill={SKIN} /></G>
            <Face x={94} y={78} size={0.95} closed mouth="open" />
            <G>
                <path d="M10 126h180v16q0 46-44 46H54q-44 0-44-46z" fill="#fff" />
                <path d="M46 186l-8 14M154 186l8 14" />
                <path d="M4 122h192q4 0 4 7t-4 7H4q-4 0-4-7t4-7z" fill="#ff9db0" />
                <path d="M144 116q0-14 14-14 2-14 14-12 12 2 10 14-2 6-6 6 2 14-16 14-16 0-16-8z" fill="#ffd23f" />
                <path d="M182 98l10 3-10 6z" fill="#ff8a3d" strokeWidth="3" />
            </G>
            <circle cx="174" cy="98" r="2.6" fill="#3b2a25" />
            <Bubbles at={[[26, 112, 14], [48, 116, 11], [124, 116, 9], [92, 24, 12], [76, 32, 9], [108, 32, 9], [20, 88, 6], [38, 74, 8]]} />
        </>
    ),
    nightclothes: (
        <>
            <Night />
            <G>
                <path d="M74 186v-22h22v22zM104 186v-22h22v22z" fill="#a9c4ff" />
                <path d="M58 172q-2-56 42-56t42 56z" fill="#a9c4ff" />
                <path d="M66 134L36 150M134 134l30 16" fill="none" strokeWidth="25" />
                <path d="M66 134L36 150M134 134l30 16" fill="none" stroke="#a9c4ff" strokeWidth="17" />
                <path d="M84 118q16 14 32 0l6 10q-22 16-44 0z" fill="#fff" />
                <path d="M100 134v36" fill="none" strokeWidth="3" />
                <circle cx="108" cy="144" r="3" fill="#fff" strokeWidth="2.5" /><circle cx="108" cy="160" r="3" fill="#fff" strokeWidth="2.5" />
            </G>
            <g fill="#ffe27a">
                <path d="M76 142l3 6 6 1-5 4 2 7-6-4-6 4 2-7-5-4 6-1zM128 146l3 6 6 1-5 4 2 7-6-4-6 4 2-7-5-4 6-1z" />
            </g>
            <Face x={100} y={80} size={0.95} />
            <G>
                <path d="M54 58Q62 14 108 12q42 0 56 46-10-8-18-8v12q-46-20-92-4z" fill="#a9c4ff" />
                <path d="M52 52q48-18 96 2l-3 13q-46-18-90-2z" fill="#fff" />
                <circle cx="164" cy="62" r="10" fill="#fff" />
            </G>
            <Hand x={30} y={154} /><Hand x={170} y={154} />
        </>
    ),
    sleep: (
        <>
            <Night />
            <G>
                <path d="M12 74h16v116H12zM172 100h16v90h-16z" fill="#c98d4f" />
                <path d="M20 118h160v58H20z" fill="#fff" />
                <rect x="28" y="70" width="92" height="66" rx="24" fill="#fff" />
            </G>
            <Face x={78} y={100} size={0.92} closed mouth="sleep" />
            <G>
                <path d="M24 134q54-18 152 0v46H24z" fill="#ff9db0" />
                <path d="M24 134q54-18 152 0v13q-98-18-152 0z" fill="#ffe3ea" />
            </G>
            <g fill="#fff" opacity=".85"><circle cx="54" cy="162" r="5" /><circle cx="92" cy="156" r="5" /><circle cx="130" cy="164" r="5" /><circle cx="158" cy="158" r="5" /></g>
            <G w={6}><path d="M126 78h14l-14 16h14M146 54h18l-18 20h18" fill="none" stroke="#fff" /></G>
        </>
    ),
    // 遊べるようになる前の「夜の準備ぜんぶ」。
    night: (
        <>
            <Night />
            <G>
                <path d="M30 96l70-56 70 56v92H30z" fill="#ffe9c9" />
                <path d="M16 104l84-68 84 68" fill="none" stroke={LINE} strokeWidth="14" /><path d="M16 104l84-68 84 68" fill="none" stroke="#ef6f6c" strokeWidth="7" />
                <rect x="52" y="112" width="38" height="34" rx="4" fill="#ffd23f" /><path d="M71 112v34M52 129h38" />
                <path d="M112 188v-60q0-8 8-8h20q8 0 8 8v60z" fill="#c98d4f" />
            </G>
        </>
    ),
};

/** ステップの絵。まわりの枠いっぱいに広がる。絵の無い(あとから増えた)ステップは星にする。 */
const StepArt: React.FC<{ name: string }> = ({ name }) => (
    <svg aria-hidden="true" viewBox="0 0 200 200" className="block h-full w-full">
        {ART[name] ?? (
            <>
                <rect width="200" height="200" fill="#fff0c9" />
                <G w={6}><path d="M100 30l21 45 49 6-36 34 9 49-43-24-43 24 9-49-36-34 49-6z" fill="#ffd23f" /></G>
            </>
        )}
    </svg>
);

export default StepArt;
