// すごろくの絵のファイルを探す。../routine/art/ に「ステップの key.webp」を置くと涼花の画面で、
// 「art/<user_id>/<ステップの key>.webp」(例: art/son/dinner.webp)を置くとその人の夜のタイルで使われる。
// 後のほうは、絵の無いステップだけマークのまま残るので、1枚ずつ足していける。
const ART = import.meta.glob<string>('./art/**/*.webp', { eager: true, query: '?url', import: 'default' });

export const getStepArt = (name: string, owner?: string): string | undefined =>
    ART[owner ? `./art/${owner}/${name}.webp` : `./art/${name}.webp`];
