import React, { useState, useRef, useMemo } from 'react';
import HlsPlayer from '../../../components/ui/HlsPlayer';
import { Button } from '../../../components/ui/Button';
import { CameraConfig } from '../types';
import { apiClient } from '@/lib/apiClient';
import { RecordInfo, recordPositionForTime } from '../recordTimeline';

interface RecordViewProps {
    cameras: CameraConfig[];
}

// color-scheme を暗くしないと、カレンダーと時計のマークが黒いままで見えない。
const INPUT_CLASS = 'p-2 min-h-[44px] border border-gray-500 rounded bg-page text-page-ink [color-scheme:dark]';

const RecordView: React.FC<RecordViewProps> = ({ cameras }) => {
    const [targetDate, setTargetDate] = useState<string>('');
    const [targetTime, setTargetTime] = useState<string>('');
    const [playUrlSuffix, setPlayUrlSuffix] = useState<string | null>(null);
    const [startOffsets, setStartOffsets] = useState<{ [key: string]: number }>({});
    const [validationError, setValidationError] = useState<string | null>(null);
    // #392(F-L4): 「再生開始」押下後、各カメラのオフセット取得(API)が終わるまでの busy 状態。
    // 以前は表示が変わらず、連打すると同じ取得が並行して走っていた。
    const [isPreparing, setIsPreparing] = useState(false);
    const timeInputRef = useRef<HTMLInputElement>(null); // ★追加: input要素への参照用

    const videoRefs = useRef<{ [key: string]: HTMLVideoElement | null }>({});
    // ★変更: HlsPlayer に渡す onVideoRef はカメラごとに参照を安定させる。
    // (毎レンダー新規のインライン関数を渡すと、HlsPlayer 側の useEffect の依存配列に
    //  onVideoRef を含めた際に再レンダーのたびに HLS.js のセットアップがやり直されてしまう)
    //
    // 以前は ref のキャッシュ(videoRefSetters.current)に描画中に書き込んで遅延生成していたが、
    // eslint-plugin-react-hooks 7 の refs ルールが「描画中の ref への書き込み」を禁じる。
    // カメラ ID の並びが変わらない限り同じ関数オブジェクトを返せば足りるので、
    // ID の並びをキーにメモ化する(cameras 配列そのものを依存にすると、親の再描画で
    // 配列が作り直されるたびに関数が変わり、上記の HLS.js 再セットアップが起きる)。
    const cameraIdsKey = cameras.map((camera) => camera.id).join('\n');
    const videoRefSetters = useMemo(() => {
        const setters: { [key: string]: (el: HTMLVideoElement | null) => void } = {};
        for (const cameraId of cameraIdsKey.split('\n')) {
            setters[cameraId] = (el: HTMLVideoElement | null) => {
                videoRefs.current[cameraId] = el;
            };
        }
        return setters;
    }, [cameraIdsKey]);

    const handlePlay = async () => {
        if (isPreparing) return;
        if (!targetDate || !targetTime) {
            // ★変更: 素の alert() を廃止し、入力欄付近にインラインでエラーを表示する
            setValidationError("日付と時刻を指定してください");
            return;
        }
        setValidationError(null);
        setIsPreparing(true);

        const dateStr = targetDate.replace(/-/g, '');
        const [hours, minutes] = targetTime.split(':').map(Number);
        const totalSeconds = hours * 3600 + minutes * 60;

        try {
            // 各カメラごとにAPIから録画の時刻とプレイリスト上の位置の対応表を取得し、シーク位置を計算する。
            // Issue #1091: 録画が欠けている時間帯はプレイリスト上で詰まるため、対応表で変換する。
            // #392(F-L4): 以前はカメラ数分を直列に await していたため待ち時間がカメラ数に
            // 比例していた。互いに独立した取得なので並列に投げる。
            const entries = await Promise.all(cameras.map(async (camera) => {
                try {
                    const data = await apiClient.get<RecordInfo>(`/api/cameras/record/${camera.id}/${dateStr}/info`);
                    return [camera.id, recordPositionForTime(data, totalSeconds)] as const;
                } catch (err) {
                    console.error("Failed to fetch offset", err);
                    return [camera.id, totalSeconds] as const;
                }
            }));
            const offsets: { [key: string]: number } = Object.fromEntries(entries);

            setStartOffsets(offsets);
            // バックエンドのプレイリストのURL (record_YYYYMMDD.m3u8)
            setPlayUrlSuffix(`${dateStr}/record_${dateStr}.m3u8`);
        } finally {
            setIsPreparing(false);
        }
    };

    const handleGlobalPlay = () => Object.values(videoRefs.current).forEach(v => v?.play());
    const handleGlobalPause = () => Object.values(videoRefs.current).forEach(v => v?.pause());
    const handleGlobalRateChange = (rate: number) => {
        Object.values(videoRefs.current).forEach(v => {
            if (v) v.playbackRate = rate;
        });
    };

    return (
        <div className="w-full">
            <div className="bg-card border border-gray-700 p-4 rounded-lg mb-4 flex flex-wrap gap-4 items-end shadow">
                <div>
                    <label htmlFor="record-date" className="block text-sm font-bold text-card-ink mb-1">日付</label>
                    <input id="record-date" type="date" className={INPUT_CLASS} value={targetDate} onChange={e => setTargetDate(e.target.value)} />
                </div>
                <div>
                    <label htmlFor="record-time" className="block text-sm font-bold text-card-ink mb-1">時刻</label>
                    <input
                        id="record-time"
                        type="time"
                        ref={timeInputRef} // ★追加
                        className={INPUT_CLASS}
                        value={targetTime}
                        onChange={e => {
                            setTargetTime(e.target.value);
                            // ★追加: 値が入力されたらフォーカスを外し、プルダウンを強制的に閉じる
                            if (e.target.value) {
                                timeInputRef.current?.blur();
                            }
                        }}
                    />
                </div>
                <Button silent onClick={handlePlay} disabled={isPreparing} aria-busy={isPreparing}>
                    {isPreparing ? '準備中...' : '再生開始'}
                </Button>
            </div>

            {validationError && (
                <div className="text-sm text-red-400 text-center bg-red-950/40 border border-red-700 rounded px-3 py-2 mb-4">
                    {validationError}
                </div>
            )}

            {playUrlSuffix && (
                <div className="flex flex-wrap gap-2 mb-4 justify-center bg-gray-800 p-2 rounded">
                    <Button silent onClick={handleGlobalPlay}>▶ 同期再生</Button>
                    <Button silent variant="secondary" onClick={handleGlobalPause}>⏸ 同期一時停止</Button>
                    <div className="w-px bg-gray-500 mx-2"></div>
                    <Button silent variant="secondary" onClick={() => handleGlobalRateChange(1)}>1x</Button>
                    <Button silent variant="secondary" onClick={() => handleGlobalRateChange(2)}>2x</Button>
                    <Button silent variant="secondary" onClick={() => handleGlobalRateChange(4)}>4x</Button>
                </div>
            )}

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {cameras.map(camera => (
                    <div key={camera.id} className="border border-gray-700 rounded overflow-hidden shadow-md">
                        <div className="bg-gray-800 text-white p-1 text-center text-xs tracking-wider">{camera.name}</div>
                        <div className="aspect-video bg-black relative">
                            {playUrlSuffix ? (
                                <HlsPlayer
                                    streamUrl={`/api/cameras/record/${camera.id}/${playUrlSuffix}`}
                                    autoPlay={true}
                                    muted={true}
                                    startPosition={startOffsets[camera.id] || 0}
                                    onVideoRef={videoRefSetters[camera.id]}
                                />
                            ) : (
                                <div className="absolute inset-0 flex items-center justify-center text-gray-300">待機中</div>
                            )}
                        </div>
                    </div>
                ))}
            </div>
        </div>
    );
};

export default RecordView;