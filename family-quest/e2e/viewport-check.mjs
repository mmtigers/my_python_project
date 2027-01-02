// UI ルール(.claude/rules/family-quest-ui.md)6章の大きさで主な画面を開き、横のはみ出しと
// ダイアログの閉じるボタンを確かめて、画像を残す(Issue #1297)。
//
// `npm run build` の成果物(dist/)を読み、API は下の仮データで返すので、サーバーは要らない。
//   npm run build && node e2e/viewport-check.mjs [画像を置くフォルダ]
// playwright は package.json に入れていない(実機のビルドを重くしないため)。CI では
// .github/workflows/family-quest-viewport.yml がこのジョブの中だけで入れる。
import { createRequire } from 'node:module';
import fs from 'node:fs';
import path from 'node:path';

const { chromium } = createRequire(import.meta.url)('playwright');
const DIST = path.resolve(import.meta.dirname, '../dist');
const OUT = path.resolve(process.argv[2] ?? 'viewport-screenshots');
const ORIGIN = 'http://app.test';
const SIZES = [[320, 568], [390, 844], [844, 390], [768, 1024], [1280, 800], [1920, 1080]];
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.webp': 'image/webp', '.png': 'image/png', '.ico': 'image/x-icon' };

const user = (user_id, name, role, avatar, job_class) => ({ user_id, name, role, avatar, job_class, level: 12, exp: 10, nextLevelExp: 100, gold: 12000, medal_count: 30 });
const USERS = [
    user('dad', 'おとうさん', 'role_adult', '👨', '会社員'), user('mom', 'おかあさん', 'role_adult', '👩', '専業主婦'),
    user('son', 'おにいちゃん', 'role_child', '👦', 'ピカピカの1年生'), user('daughter', 'いもうと', 'role_child', '👧', '遊び人'),
];
const LONG = 'とても長い題名でも画面からはみ出さないことを確かめるためのおてつだい';
const quest = (quest_id, title, extra) => ({ quest_id, title, description: 'つかったものを もとのばしょに もどす', exp_gain: 10, gold_gain: 1200, bonus_gold: 10, quest_type: 'daily', icon_key: '🧹', target_user: 'all', ...extra });
const pending = (id, user_id) => ({ id, user_id, quest_id: id, quest_title: LONG, status: 'pending', gold_earned: 50 });
const GAME = {
    users: USERS,
    quests: [quest(1, LONG), quest(2, 'かたづけ'), quest(3, 'おふろそうじ'), quest(4, 'ほんを よむ'), quest(5, 'みずやり')],
    rewards: [{ reward_id: 1, title: LONG, icon_key: '🍪', cost_gold: 100, description: LONG, category: 'x', target: 'all' }, { reward_id: 2, title: 'ゲーム', icon_key: '🎮', cost_gold: 99999, description: 'x', category: 'x', target: 'all' }],
    completedQuests: [], pendingQuests: [pending(91, 'son'), pending(92, 'daughter')],
};
const item = (id, title, extra) => ({ id, reward_id: id, title, icon: '🍪', desc: LONG, status: 'owned', purchased_at: '2026-12-30T10:00:00', is_youtube_reward: false, youtube_duration_minutes: null, ...extra });
const INVENTORY = {
    items: [item(1, LONG), item(2, 'YouTube 10分', { is_youtube_reward: true, youtube_duration_minutes: 10 })],
    youtube_cooldown_remaining_seconds: 0, youtube_daily_limit_minutes: null, youtube_daily_used_minutes: 0, youtube_cooldown_announcement: null,
    youtube_daily_limit_announcement: null, youtube_extension: null, is_in_free_time: false, nap_block_ends_at: null, tv_block: null, youtube_block: null,
};
const step = (key, status, extra) => ({ key, label: '明日の準備をする', icon_key: key, is_checkpoint: false, is_checklist: false, status, can_undo: status === 'done', gold: 150, exp: 0, ...extra });
const ROUTINE = {
    date: '2026-12-30',
    flows: {
        am: { started: false, title: '朝' },
        pm: {
            started: true, title: 'きょうの すごろく', checkpoint_time: '17:30', current_step_index: 2, in_free_time: false, is_complete: false, bonus_gold: 0, bonus_exp: 0,
            preview_bonus_gold: 30, bonus_full_gold: 50, leveled_up: false, new_level: null, granted_gold: 0, granted_exp: 0,
            steps: [step('handwash', 'done'), step('snack', 'remind'), step('homework', 'current'), step('free', 'locked', { is_checkpoint: true })],
        },
    },
};
// 絵のある本物のステップで、夜(順番の無い絵の並び)を見る。
const NIGHT = [['dinner', '晩ごはん'], ['bath', 'お風呂'], ['nightclothes', '着替え'], ['nightteeth', '歯磨き']]
    .map(([key, label], i) => step(key, i % 2 ? 'current' : 'done', { label, is_checklist: true, gold: 0 }));
const DONE_BY_DAY = [['kitchen_reset', 'キッチンリセット'], ['living_reset', 'リビングリセット']].map(([key, label]) => step(key, 'done', { label, gold: 50 }));
const NIGHT_ROUTINE = { ...ROUTINE, flows: { ...ROUTINE.flows, pm: { ...ROUTINE.flows.pm, current_step_index: 3, steps: [...DONE_BY_DAY, step('free', 'done', { is_checkpoint: true, can_undo: false }), ...NIGHT] } } };
const gear = draws => ({ date: '2026-12-30', can_play: true, daily_limit_seconds: 600, seconds_until_play_end: 7200, special_draws_left: draws, special_kinds: [], medal_draws_left_today: 3 });
const CHRONICLE = { chronicle: USERS.map(u => ({ type: 'quest', timestamp: '2026-12-30T18:20:00+09:00', dateStr: '2026/12/30', userId: u.user_id, text: `「${LONG}」をクリアした！`, gold: 1200 })) };

const respond = (pathname, scene) => {
    if (pathname === '/api/quest/data') return scene.fail ? null : GAME;
    // ガチャを引くと、引ける回数が1つ減る(scene は場面ごとの写しなので、ほかの場面には響かない)。
    if (/^\/api\/quest\/gear\/[^/]+\/draw$/.test(pathname)) { scene.draws -= 1; return { kind: scene.kind }; }
    if (pathname.startsWith('/api/quest/gear/')) return gear(scene.draws ?? 0);
    if (pathname === '/api/quest/approve') return { status: 'success', leveledUp: false, newLevel: 12, earnedGold: 50, earnedExp: 0, earnedMedals: 1 };
    if (pathname === '/api/routine/today' && scene.night) return NIGHT_ROUTINE;
    if (pathname === '/api/routine/today') return scene.routine ? ROUTINE : { date: 'x', flows: { am: { started: false, title: 'x' }, pm: { started: false, title: 'x' } } };
    if (pathname.includes('/inventory/')) return INVENTORY;
    if (pathname.includes('chronicle')) return CHRONICLE;
    if (pathname === '/api/cameras/settings') return ['玄関', '庭'].map((name, order) => ({ id: `cam${order}`, name, order, enabled: true }));
    return null;
};

const press = name => async page => { await page.getByRole('button', { name, exact: true }).last().click(); };
const tap = text => async page => { await page.getByText(text).first().click(); };
/** 遊びのアプリが window.name で受け取る設定(src/lib/playApp.ts)。 */
const PLAY = { u: 'e2e', play: true, limit: 600, day: '2027-01-01', sp: { left: 1, owned: [] } };
const MEDAL_BUTTON = 'メダル 1まいで もう1かい ひけるよ';
/** ホームからガチャを開き、1回引いて、結果の「もう1かい」が出るまで待つ。panel は4人パネルでの並び順。 */
const drawGacha = (panel, ...presses) => async page => {
    const bars = page.getByRole('button', { name: 'ガチャが ひけるよ' });
    await bars.nth(await bars.count() > 1 ? panel : 0).click();
    for (const selector of presses) await page.frameLocator('iframe').locator(selector).click();
    await page.frameLocator('iframe').getByRole('button', { name: MEDAL_BUTTON }).waitFor();
    await page.waitForTimeout(600);
};

const SCENES = {
    'クエスト': {},
    'すごろく': { routine: true },
    'すごろく子ども': { routine: true, user: 'son' },
    '夜': { night: true, draws: 1 },
    '夜子ども': { night: true, user: 'son' },
    '夜の絵': { night: true, user: 'daughter' },
    'ごほうび': { user: 'son', act: press('ごほうび') },
    'もちもの': { user: 'son', act: press('もちもの') },
    '記録': { act: press('記録') },
    '通信エラー': { fail: true },
    '設定': { dialog: true, act: press('表示せってい') },
    'アップデート': { dialog: true, act: async page => { await page.getByRole('button', { name: /^アップデートのれきし/ }).click(); } },
    '完了の確認': { dialog: true, act: tap('かたづけ') },
    '承認一覧': { act: tap('承認待ちのアクション') },
    'メダルの確認': { dialog: true, user: 'daughter', draws: 1, kind: 'neko', act: async page => {
        await drawGacha(3, '.big[aria-label="まわす"]', '.big[aria-label="あける"]')(page);
        await page.frameLocator('iframe').getByRole('button', { name: MEDAL_BUTTON }).click();
    } },
    '引き終わり歯車': { user: 'son', draws: 1, kind: 'pizza', act: drawGacha(2, '#spin', '#spin:text-is("あける")') },
    '引き終わりぬいぐるみ': { user: 'daughter', draws: 1, kind: 'neko', act: drawGacha(3, '.big[aria-label="まわす"]', '.big[aria-label="あける"]') },
    '引き終わりおみやげ': { draws: 1, kind: '01n', act: drawGacha(0, '#gb', '.go:text-is("あける")') },
    'メダルのお知らせ': { act: async page => { await tap('承認待ちのアクション')(page); await page.getByRole('button', { name: '承認', exact: true }).first().click(); } },
    '却下の確認': { dialog: true, act: async page => { await tap('承認待ちのアクション')(page); await page.getByRole('button', { name: /を却下$/ }).first().click(); } },
    'カメラ録画': { url: '/camera', act: tap('録画再生') },
    // 「とくべつガチャ」が1回残っている状態で開くと、ガチャの画面になる。絵は public/gacha/
    '歯車ガチャ': { url: '/quest/gear/index.html', play: PLAY },
    'ぬいぐるみガチャ': { url: '/quest/nui/index.html', play: PLAY },
    'おみやげガチャ': { url: '/quest/omiyage/index.html', play: PLAY, act: async page => { await page.locator('#gb').click(); } },
    '歯車': { url: '/quest/gear/index.html' },
    'ぬいぐるみ': { url: '/quest/nui/index.html' },
    'おみやげ': { url: '/quest/omiyage/index.html' },
};

/** ページの中で動く。画面からはみ出した箇所を文で返す。 */
const findProblems = isDialog => {
    const found = [];
    const over = document.documentElement.scrollWidth - innerWidth;
    if (over > 0) found.push(`画面が横に ${over}px はみ出し`);
    for (const button of document.querySelectorAll('button, [role="button"], input')) {
        const box = button.getBoundingClientRect();
        if (box.width === 0 || getComputedStyle(button).visibility === 'hidden') continue;
        // 横に送れる一覧の中は、はみ出していてよい。
        let right = innerWidth, left = 0, scrolls = false;
        for (let e = button.parentElement; e && e !== document.body; e = e.parentElement) {
            const overflow = getComputedStyle(e).overflowX;
            if ((overflow === 'auto' || overflow === 'scroll') && e.scrollWidth > e.clientWidth && !isDialog) scrolls = true;
            if (overflow === 'hidden') { const b = e.getBoundingClientRect(); right = Math.min(right, b.right); left = Math.max(left, b.left); }
        }
        if (!scrolls && (box.right > right + 1 || box.left < left - 1)) found.push(`ボタンが切れている:「${(button.getAttribute('aria-label') || button.textContent).trim().slice(0, 16)}」`);
    }
    if (isDialog) {
        const dialog = [...document.querySelectorAll('[role="dialog"]')].pop();
        const box = dialog?.getBoundingClientRect();
        const close = dialog?.querySelector('[aria-label="閉じる"]')?.getBoundingClientRect();
        if (!box) found.push('ダイアログが開かない');
        else if (box.top < 0 || box.bottom > innerHeight + 1) found.push('ダイアログが画面の上下に出ている');
        if (close && (close.top < 0 || close.bottom > innerHeight)) found.push('閉じるボタンが画面の外');
    }
    return [...new Set(found)];
};

const check = async (browser, sceneName, [width, height]) => {
    const scene = { ...SCENES[sceneName] };
    const context = await browser.newContext({ viewport: { width, height }, serviceWorkers: 'block', locale: 'ja-JP', timezoneId: 'Asia/Tokyo' });
    const page = await context.newPage();
    page.setDefaultTimeout(8000);
    const problems = [];
    page.on('pageerror', e => problems.push(`JSエラー: ${e.message}`));
    await page.addInitScript(id => localStorage.setItem('familyQuest.currentUserId.v1', id), scene.user ?? 'dad');
    if (scene.play) await page.addInitScript(config => { window.name = config; }, JSON.stringify(scene.play));
    await page.route('**/*', route => {
        const { pathname } = new URL(route.request().url());
        if (pathname.startsWith('/api/')) {
            const json = respond(pathname, scene);
            return route.fulfill(json ? { json } : { status: 500, json: { detail: 'サーバーに接続できません' } });
        }
        let file = path.join(DIST, pathname.replace(/^\/quest\/?/, ''));
        if (!fs.existsSync(file) || fs.statSync(file).isDirectory()) file = path.join(DIST, 'index.html');
        return route.fulfill({ body: fs.readFileSync(file), contentType: TYPES[path.extname(file)] ?? 'application/octet-stream' });
    });
    try {
        await page.goto(ORIGIN + (scene.url ?? '/quest/'));
        if (scene.fail) await page.getByRole('alert').waitFor();
        else if (!scene.url) await page.getByText(scene.routine ? '明日の準備をする' : 'かたづけ').first().waitFor();
        await page.waitForTimeout(400);
        if (scene.act) await scene.act(page);
        await page.waitForTimeout(500);
        // 遊びは iframe の中なので、そこも見る。
        for (const frame of page.frames()) problems.push(...await frame.evaluate(findProblems, !!scene.dialog));
    } catch (e) {
        problems.push(`確認できなかった: ${e.message.split('\n')[0]}`);
    }
    await page.screenshot({ path: path.join(OUT, `${sceneName}-${width}x${height}.png`) });
    await context.close();
    return problems.map(p => `${sceneName} ${width}x${height}: ${p}`);
};

fs.mkdirSync(OUT, { recursive: true });
const browser = await chromium.launch();
const jobs = Object.keys(SCENES).flatMap(name => SIZES.map(size => [name, size]));
const total = jobs.length;
const problems = [];
await Promise.all([1, 2, 3, 4].map(async () => {
    for (let job = jobs.shift(); job; job = jobs.shift()) problems.push(...await check(browser, ...job));
}));
await browser.close();

// ::warning は、GitHub の PR 画面に注意として出る書き方。
for (const problem of problems.sort()) console.log(`${process.env.GITHUB_ACTIONS ? '::warning title=画面幅の確認::' : '✗ '}${problem}`);
console.log(`${total}枚を確認、問題 ${problems.length}件。画像: ${OUT}`);
process.exitCode = problems.length > 0 ? 1 : 0;
