import { render, screen, cleanup, fireEvent, act } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import QuestList from './QuestList';
import { getQuestProcessingKey } from '../hooks/useQuestStatus';
import { CompletedSignal, Quest, QuestHistory, User } from '@/types';

// #363: 横画面4人パネルでは App が管理する同じ completedSignal が全パネルの
// QuestList に渡される。無限クエスト(target all)を兄が完了したとき、兄のパネル
// だけがクールダウン("ちょっと まってね")に入り、他のメンバーのパネルは操作可能なままで
// あることを検証する(サーバー側のクールダウンは (user, quest) 単位)。

const son: User = { user_id: 'son', name: 'ともや', level: 1, exp: 0, gold: 0, role: 'role_child' };
const daughter: User = { user_id: 'daughter', name: 'ゆい', level: 1, exp: 0, gold: 0, role: 'role_child' };

const infiniteQuest: Quest = {
    quest_id: 10,
    title: '食器の片付け',
    quest_type: 'infinite',
    target_user: 'all',
    gold_gain: 5,
    icon_key: '🍽️',
};

const renderPanel = (user: User, signal: CompletedSignal | null) =>
    render(
        <QuestList
            quests={[infiniteQuest]}
            completedQuests={[]}
            pendingQuests={[]}
            currentUser={user}
            onQuestClick={vi.fn()}
            completedSignal={signal}
            panelMode
        />
    );

describe('QuestList completedSignal cooldown (#363)', () => {
    afterEach(() => {
        cleanup();
    });

    it('puts the completing user\'s own panel into cooldown', () => {
        const signal: CompletedSignal = { id: 10, userId: 'son', nonce: Date.now() };
        renderPanel(son, signal);
        expect(screen.getByText('ちょっと まってね')).toBeInTheDocument();
    });

    it('does NOT lock the same infinite quest on another member\'s panel', () => {
        const signal: CompletedSignal = { id: 10, userId: 'son', nonce: Date.now() };
        renderPanel(daughter, signal);
        expect(screen.queryByText('ちょっと まってね')).not.toBeInTheDocument();
    });

    it('ignores a signal for a different quest id even for the same user', () => {
        const signal: CompletedSignal = { id: 99, userId: 'son', nonce: Date.now() };
        renderPanel(son, signal);
        expect(screen.queryByText('ちょっと まってね')).not.toBeInTheDocument();
    });

    it('does nothing without a signal', () => {
        renderPanel(son, null);
        expect(screen.queryByText('ちょっと まってね')).not.toBeInTheDocument();
    });
});

describe('QuestList completedSignal cooldown edge cases (#567)', () => {
    afterEach(() => {
        cleanup();
    });

    it('does not lock when replaying a signal older than the cooldown window (stale prop on remount)', () => {
        // #567(b): タブ切替等での再マウント時、isCooldown(state)は初期化されるが
        // completedSignal(props)は完了時点のまま残る。nonceが60秒より前なら
        // クールダウンはとっくに終わっているはずで、再ロックしてはならない。
        const signal: CompletedSignal = { id: 10, userId: 'son', nonce: Date.now() - 70_000 };
        renderPanel(son, signal);
        expect(screen.queryByText('ちょっと まってね')).not.toBeInTheDocument();
    });

    it('clears cooldown when the panel switches away from the completing user', () => {
        // #567(a): 兄の完了でクールダウン中に、同じパネルの表示ユーザーを妹へ
        // 切り替えると、userId不一致のisCooldownが解除されず固着していた。
        const signal: CompletedSignal = { id: 10, userId: 'son', nonce: Date.now() };
        const { rerender } = render(
            <QuestList
                quests={[infiniteQuest]}
                completedQuests={[]}
                pendingQuests={[]}
                currentUser={son}
                onQuestClick={vi.fn()}
                completedSignal={signal}
                panelMode
            />
        );
        expect(screen.getByText('ちょっと まってね')).toBeInTheDocument();

        rerender(
            <QuestList
                quests={[infiniteQuest]}
                completedQuests={[]}
                pendingQuests={[]}
                currentUser={daughter}
                onQuestClick={vi.fn()}
                completedSignal={signal}
                panelMode
            />
        );
        expect(screen.queryByText('ちょっと まってね')).not.toBeInTheDocument();
    });
});

// #389: 長押し(取消)が閾値に達して取消APIが走り、その再取得で「完了済み」→「未完了」に
// 切り替わった直後、指を離した瞬間の click が同じカードの handleTapComplete に届いて
// 「完了確認モーダル」(onQuestClick)が開いてしまう競合の再現テスト。
describe('QuestList long-press cancel -> click race (#389)', () => {
    const dailyQuest: Quest = { quest_id: 20, title: '歯みがき', quest_type: 'daily', target_user: 'all', gold_gain: 3 };
    // 申請中(pending)のカードは折りたたまれず常時表示され、かつ長押し取消の対象になる
    const pending: QuestHistory = { id: 1, user_id: 'son', quest_id: 20, status: 'pending' };

    const renderList = (pendingRows: QuestHistory[], onQuestClick: (q: Quest) => void) => (
        <QuestList
            quests={[dailyQuest]}
            completedQuests={[]}
            pendingQuests={pendingRows}
            currentUser={son}
            onQuestClick={onQuestClick}
            completedSignal={null}
            panelMode
        />
    );

    beforeEach(() => {
        vi.useFakeTimers();
    });

    afterEach(() => {
        cleanup();
        vi.useRealTimers();
    });

    it('ignores the click that lands right after a long-press cancel, but accepts a later tap', () => {
        const onQuestClick = vi.fn();
        const { rerender } = render(renderList([pending], onQuestClick));
        const title = screen.getByText('歯みがき');

        // 1. 申請中カードを長押し → 550ms で取消(onQuestClick 1回目)が発火
        fireEvent.pointerDown(title);
        act(() => {
            vi.advanceTimersByTime(550);
        });
        expect(onQuestClick).toHaveBeenCalledTimes(1);

        // 2. 取消APIの応答と再取得が指を離すより先に終わり、カードが「未申請」に切り替わる
        rerender(renderList([], onQuestClick));

        // 3. 指を離した瞬間の pointerup → click が同じカードに届く
        fireEvent.pointerUp(title);
        fireEvent.click(title);
        // 修正前はここで完了確認(onQuestClick 2回目)が開いていた
        expect(onQuestClick).toHaveBeenCalledTimes(1);

        // 4. 直前のclickでの抑止時にclearFiredFlag()が消費済みのため、後続の通常タップは
        //    完了確認として受け付ける(#568: 取消成立後はcanCancelがfalseになり
        //    longPressHandlersが外れるため、次のpointerdownを待つだけでは
        //    フラグがリセットされない。抑止した側で明示的に消費する必要がある)
        fireEvent.click(title);
        expect(onQuestClick).toHaveBeenCalledTimes(2);
    });
});

// #391: 完了APIの送信中(processingQuestKeys に含まれる)カードは「送信中...」の
// オーバーレイを出し、再タップしても onQuestClick(確認モーダル)を呼ばない。
describe('QuestList in-flight processing overlay (#391)', () => {
    const dailyQuest: Quest = { quest_id: 30, title: 'おふろ', quest_type: 'daily', target_user: 'all', gold_gain: 3 };

    afterEach(() => {
        cleanup();
    });

    it('shows the busy overlay and ignores taps for the processing (user, quest) key only', () => {
        const onQuestClick = vi.fn();
        render(
            <QuestList
                quests={[dailyQuest]}
                completedQuests={[]}
                pendingQuests={[]}
                currentUser={son}
                onQuestClick={onQuestClick}
                completedSignal={null}
                processingQuestKeys={[getQuestProcessingKey('son', 30)]}
                panelMode
            />
        );
        expect(screen.getByText('送信中...')).toBeInTheDocument();
        fireEvent.click(screen.getByText('おふろ'));
        expect(onQuestClick).not.toHaveBeenCalled();
    });

    it('does not mark another user\'s panel as busy for the same quest', () => {
        const onQuestClick = vi.fn();
        render(
            <QuestList
                quests={[dailyQuest]}
                completedQuests={[]}
                pendingQuests={[]}
                currentUser={daughter}
                onQuestClick={onQuestClick}
                completedSignal={null}
                processingQuestKeys={[getQuestProcessingKey('son', 30)]}
                panelMode
            />
        );
        expect(screen.queryByText('送信中...')).not.toBeInTheDocument();
        fireEvent.click(screen.getByText('おふろ'));
        expect(onQuestClick).toHaveBeenCalledTimes(1);
    });
});

// 角度②: ACTIONABLE_CARD_LIMIT(3件)を超えた実行可能クエストは forceSlim として
// 縮小1行になるが、isDone/isLocked とは異なりまだ実行可能なままなので、完了済みと
// 混同されず(取り消し線なし)、タップで完了確認を開ける(handleTapComplete)必要がある。
describe('QuestList forceSlim rows (over ACTIONABLE_CARD_LIMIT)', () => {
    afterEach(() => {
        cleanup();
    });

    const overflowQuests: Quest[] = [1, 2, 3, 4].map((n) => ({
        quest_id: n,
        title: `クエスト${n}`,
        quest_type: 'daily',
        target_user: 'all',
        gold_gain: 3,
    }));

    it('renders the quest beyond the limit as a slim row without a completed-style strikethrough', () => {
        render(
            <QuestList
                quests={overflowQuests}
                completedQuests={[]}
                pendingQuests={[]}
                currentUser={son}
                onQuestClick={vi.fn()}
                completedSignal={null}
            />
        );
        const overflowRow = screen.getByText('クエスト4');
        expect(overflowRow.closest('div')).not.toHaveClass('line-through');
    });

    it('completes a forceSlim quest on tap, same as an actionable card', () => {
        const onQuestClick = vi.fn();
        render(
            <QuestList
                quests={overflowQuests}
                completedQuests={[]}
                pendingQuests={[]}
                currentUser={son}
                onQuestClick={onQuestClick}
                completedSignal={null}
            />
        );
        fireEvent.click(screen.getByText('クエスト4'));
        expect(onQuestClick).toHaveBeenCalledTimes(1);
        expect(onQuestClick.mock.calls[0][0]).toMatchObject({ quest_id: 4 });
    });
});

// 要件確認済み(2026-09-23): 常時表示は「毎日の必須クエスト」(required!==false)だけにし、
// 「ボーナスクエスト」(required===false)はクエストタブ内の折りたたみセクションへ分ける。
describe('QuestList required/bonus split', () => {
    afterEach(() => {
        cleanup();
    });

    const requiredQuest: Quest = {
        quest_id: 40, title: '朝ごはんを食べる', quest_type: 'daily', target_user: 'all', gold_gain: 10, required: true,
    };
    const bonusQuest: Quest = {
        quest_id: 41, title: 'おうちのおてつだい', quest_type: 'infinite', target_user: 'all', gold_gain: 20, required: false,
    };

    it('shows the required quest by default but keeps the bonus quest collapsed', () => {
        render(
            <QuestList
                quests={[requiredQuest, bonusQuest]}
                completedQuests={[]}
                pendingQuests={[]}
                currentUser={son}
                onQuestClick={vi.fn()}
                completedSignal={null}
            />
        );
        expect(screen.getByText('朝ごはんを食べる')).toBeInTheDocument();
        expect(screen.queryByText('おうちのおてつだい')).not.toBeInTheDocument();
        expect(screen.getByText('ボーナスクエスト (1件)')).toBeInTheDocument();
    });

    it('reveals the bonus quest after opening the collapsed section', () => {
        render(
            <QuestList
                quests={[requiredQuest, bonusQuest]}
                completedQuests={[]}
                pendingQuests={[]}
                currentUser={son}
                onQuestClick={vi.fn()}
                completedSignal={null}
            />
        );
        fireEvent.click(screen.getByText('ボーナスクエスト (1件)'));
        // 無限クエストは displayTitle に "(1回目)" のような周回数が付くため部分一致で見る。
        expect(screen.getByText(/おうちのおてつだい/)).toBeInTheDocument();
    });

    it('treats a quest without an explicit required field as required (defensive default)', () => {
        const legacyQuest: Quest = { quest_id: 42, title: '宿題', quest_type: 'daily', target_user: 'all', gold_gain: 5 };
        render(
            <QuestList
                quests={[legacyQuest]}
                completedQuests={[]}
                pendingQuests={[]}
                currentUser={son}
                onQuestClick={vi.fn()}
                completedSignal={null}
            />
        );
        expect(screen.getByText('宿題')).toBeInTheDocument();
        expect(screen.queryByText(/ボーナスクエスト/)).not.toBeInTheDocument();
    });
});

// #1284: 取り消しだけでなく、完了も Tab と Enter/Space で操作できること。
describe('QuestList keyboard completion (#1284)', () => {
    afterEach(() => {
        cleanup();
    });

    const quests: Quest[] = [1, 2, 3, 4].map((n) => ({
        quest_id: n,
        title: `クエスト${n}`,
        quest_type: 'daily',
        target_user: 'all',
        gold_gain: 3,
    }));

    const renderQuests = (props: Partial<React.ComponentProps<typeof QuestList>> = {}) => {
        const onQuestClick = vi.fn();
        const view = render(
            <QuestList
                quests={quests}
                completedQuests={[]}
                pendingQuests={[]}
                currentUser={son}
                onQuestClick={onQuestClick}
                completedSignal={null}
                {...props}
            />
        );
        return { onQuestClick, ...view };
    };

    it.each([
        ['カード', 'クエスト1', 1],
        ['縮小した行', 'クエスト4', 4],
    ])('%s は Tab で届くボタンで、Enter と Space で完了の確認を開く', (_kind, title, id) => {
        const { onQuestClick } = renderQuests();
        const button = screen.getByRole('button', { name: new RegExp(title) });
        expect(button).toHaveAttribute('tabindex', '0');

        fireEvent.keyDown(button, { key: 'Enter' });
        fireEvent.keyDown(button, { key: ' ' });
        fireEvent.keyDown(button, { key: 'a' });
        expect(onQuestClick).toHaveBeenCalledTimes(2);
        expect(onQuestClick.mock.calls[0][0]).toMatchObject({ quest_id: id });
    });

    it('押しっぱなしの連続入力では実行しない(取り消した直後に完了の確認が開かないように)', () => {
        const { onQuestClick } = renderQuests();
        fireEvent.keyDown(screen.getByRole('button', { name: /クエスト1/ }), { key: 'Enter', repeat: true });
        expect(onQuestClick).not.toHaveBeenCalled();
    });

    it.each<[string, Partial<React.ComponentProps<typeof QuestList>>, RegExp]>([
        ['送信中', { processingQuestKeys: [getQuestProcessingKey('son', 1)] }, /クエスト1/],
        ['クールダウン中', { quests: [infiniteQuest], completedSignal: { id: 10, userId: 'son', nonce: Date.now() + 1000 } }, /食器の片付け/],
        ['案内専用', { quests: [{ ...quests[0], _isFallback: true }] }, /クエスト1/],
    ])('%s のクエストは、押せないボタンとして伝わり、キーでも実行されない', (_state, props, name) => {
        const { onQuestClick } = renderQuests(props);
        const button = screen.getByRole('button', { name });
        expect(button).toHaveAttribute('tabindex', '-1');
        expect(button).toHaveAttribute('aria-disabled', 'true');

        fireEvent.keyDown(button, { key: 'Enter' });
        expect(onQuestClick).not.toHaveBeenCalled();
    });

    it('未開放のクエストはボタンにしない', () => {
        renderQuests({ quests: [quests[0], { ...quests[1], pre_requisite_quest_id: 1 }] });
        expect(screen.getByText('未開放')).toBeInTheDocument();
        expect(screen.queryByRole('button', { name: /クエスト2/ })).not.toBeInTheDocument();
    });
});

// #1290: 何件も同時に点滅させない。
describe('クエストの丸の点滅 (#1290)', () => {
    afterEach(() => cleanup());

    it('次にやる1件だけに付く', () => {
        const quests = [1, 2, 3].map(id => ({ ...infiniteQuest, quest_id: id, title: `クエスト${id}`, quest_type: 'daily' as const }));
        const { container } = render(
            <QuestList quests={quests} completedQuests={[]} pendingQuests={[]} currentUser={son} onQuestClick={vi.fn()} completedSignal={null} />
        );
        expect(container.querySelectorAll('.animate-pulse')).toHaveLength(1);
    });
});
