// 文字が読めない子の画面で使う読み上げ。声の出ない端末では何もしない(絵だけで使える)。
export function speak(text: string): void {
    try {
        const synth = window.speechSynthesis;
        if (!synth || !window.SpeechSynthesisUtterance) return;
        synth.cancel();
        const utterance = new SpeechSynthesisUtterance(text);
        utterance.lang = 'ja-JP';
        synth.speak(utterance);
    } catch {
        // 読み上げに失敗しても、操作は続けられるようにする。
    }
}

/** 通信を待ってから話したいときに、押したその場で呼ぶ。押した直後でないと最初の声が出ない端末(iPad等)があるため。 */
export const prepareSpeech = (): void => speak('');
