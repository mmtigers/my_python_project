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
