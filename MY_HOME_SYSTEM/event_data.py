"""ファミクエの季節イベント(期間限定クエスト)の年間カレンダー。

アイデア「自動運営されるファミクエ」の最初の版。ゲームのライブ運営のように、
毎月ひとつ季節のイベントが自動で始まり、期間が過ぎると自動で消える。
だれかが毎月クエストを書き足さなくても、カレンダーが毎年くり返し回る。

しくみ:

- 各イベントは「毎年くり返す期間」を 'MM-DD' で持つ。`build_event_quests()` が
  イベントごとの期間限定クエスト(quest_type='limited')を組み立て、
  `quest_data.QUESTS` の末尾に足す。表示・完了の可否は
  `services/quest/quest_service.py` の `_is_quest_currently_active` が
  'MM-DD' を「毎年のその期間」として判定する。
- 1回のイベントで1回だけクリアできるよう、`reset_period='monthly'` にする。
  そのため、イベントの期間は1つの月の中に収める(月をまたぐと、後ろの月で
  もう一度クリアできてしまう)。
- クエストは1イベントにつき、智矢(son)・涼花(daughter)・ふたりいっしょ
  (siblings、どちらかが報告すれば2人とも報酬)の3つまで。涼花にも出る言葉は
  ひらがなにする(.claude/rules/family-quest-ui.md の5章)。

報酬が膨らむことへの備え(アイデアの「実現の障壁」):

- 1クエストのゴールドは `EVENT_QUEST_GOLD_MAX` まで。
- 1人が1回のイベントで得られるゴールドの合計(siblings の分を含む)は
  `EVENT_GOLD_BUDGET_PER_CHILD` まで。平日の「宿題と明日の準備」(170G)1〜2日分で、
  YouTube 60分券(300G)を超えない額にしてある。
- 決まりを破るイベントは `build_event_quests()` が丸ごと外し、ログに残す。
  ほかのクエストの同期は止めない。決まりは tests/test_event_data.py でも固定する。

クエストIDは `EVENT_QUEST_ID_BASE + イベント番号 * 10 + 枠`(枠: 1=son, 2=daughter,
3=siblings)で決まり、年をまたいでも変わらない。既存クエストのID(〜1041)とは
重ならない。
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, TypedDict

logger = logging.getLogger(__name__)

# 期間限定クエストのIDの起点。イベント番号(1〜)× 10 + 枠(1〜3)を足す。
EVENT_QUEST_ID_BASE = 8000

# 報酬の上限(「報酬が膨らむ」への備え)。
EVENT_QUEST_GOLD_MAX = 150
EVENT_GOLD_BUDGET_PER_CHILD = 250

# 枠 → (クエストIDの末尾, quest_master.target_user)
_SLOTS = {
    'son': (1, 'son'),
    'daughter': (2, 'daughter'),
    'siblings': (3, 'siblings'),
}
# siblings の報酬は2人ともが受け取るため、両方の予算に数える。
_BUDGET_SHARES = {
    'son': ('son',),
    'daughter': ('daughter',),
    'siblings': ('son', 'daughter'),
}


class EventQuest(TypedDict):
    title: str
    desc: str
    icon: str
    exp: int
    gold: int


class SeasonalEvent(TypedDict, total=False):
    no: int            # イベント番号(1〜)。クエストIDの元になるので、決めたら変えない
    name: str          # イベント名(説明文の頭に付く)
    icon: str
    start: str         # 'MM-DD'(毎年)
    end: str           # 'MM-DD'(毎年、start と同じ月)
    son: EventQuest
    daughter: EventQuest
    siblings: EventQuest


def _q(title: str, desc: str, icon: str, gold: int, exp: int = 50) -> EventQuest:
    return {'title': title, 'desc': desc, 'icon': icon, 'exp': exp, 'gold': gold}


# ==========================================
# 年間のイベントカレンダー(毎年くり返す)
# ==========================================
SEASONAL_EVENTS: List[SeasonalEvent] = [
    {
        'no': 1, 'name': 'おしょうがつ', 'icon': '🎍', 'start': '01-02', 'end': '01-15',
        'son': _q('書き初めをする', '今年がんばりたいことを、大きく書いてみよう', '🖌️', 100),
        'daughter': _q('おしょうがつの うたを うたう', 'もういくつねると…を いっしょに うたおう', '🎵', 100),
        'siblings': _q('ふくわらいで あそぶ', 'めかくしして かおを つくろう。わらったら かち', '😄', 100),
    },
    {
        'no': 2, 'name': 'せつぶん', 'icon': '👹', 'start': '02-01', 'end': '02-10',
        'son': _q('豆まきで鬼をやっつける', '「おにはそと、ふくはうち」と大きな声で言おう', '🫘', 100),
        'daughter': _q('おにの おめんを つくる', 'かみに おにの かおを かいて おめんに しよう', '👺', 100),
        'siblings': _q('おにごっこを する', 'おにを こうたいで やろう', '🏃', 100),
    },
    {
        'no': 3, 'name': 'ひなまつり', 'icon': '🎎', 'start': '03-01', 'end': '03-10',
        'son': _q('ひなまつりの絵をかく', 'おだいりさまと おひなさまを かいてみよう', '🖍️', 100),
        'daughter': _q('おひなさまに あいさつ', 'おひなさまに「こんにちは」を いおう', '🎎', 100),
        'siblings': _q('ひなあられを わけっこ', 'ふたりで なかよく わけて たべよう', '🍡', 100),
    },
    {
        'no': 4, 'name': 'はるの おさんぽ', 'icon': '🌸', 'start': '04-01', 'end': '04-15',
        'son': _q('春の生きものを3つ見つける', '虫や花など、春に出てくる生きものをさがそう', '🐞', 100),
        'daughter': _q('さくらの はなびらを ひろう', 'おさんぽで ピンクの はなびらを みつけよう', '🌸', 100),
        'siblings': _q('こうえんで おはなみ', 'さくらの したで おやつを たべよう', '🍙', 100),
    },
    {
        'no': 5, 'name': 'こどもの日', 'icon': '🎏', 'start': '05-01', 'end': '05-10',
        'son': _q('こいのぼりを作る', '紙や袋で、自分のこいのぼりを作ろう', '🎏', 100),
        'daughter': _q('しんぶんの かぶとを かぶる', 'おうちの ひとと かぶとを おって かぶろう', '🪖', 100),
        'siblings': _q('せいくらべを する', 'はしらや かべで せの たかさを はかろう', '📏', 100),
    },
    {
        'no': 6, 'name': 'つゆ', 'icon': '☔', 'start': '06-05', 'end': '06-25',
        'son': _q('てるてる坊主を作る', '晴れますようにと、てるてる坊主をつるそう', '⛅', 100),
        'daughter': _q('かたつむりを さがす', 'あめの あとに かたつむりを さがそう', '🐌', 100),
        'siblings': _q('ながぐつで おさんぽ', 'ながぐつと かさで あめの ひの おさんぽ', '👢', 100),
    },
    {
        'no': 7, 'name': 'たなばた', 'icon': '🎋', 'start': '07-01', 'end': '07-07',
        'son': _q('たんざくに願いを書く', 'かなえたいことを、たんざくに書こう', '🎋', 100),
        'daughter': _q('ほしの かざりを つくる', 'かみで ほしを つくって かざろう', '⭐', 100),
        'siblings': _q('よぞらの ほしを さがす', 'よるに そとで ほしを みつけよう', '🌠', 100),
    },
    {
        'no': 8, 'name': 'なつやすみ', 'icon': '🌻', 'start': '08-01', 'end': '08-20',
        'son': _q('夏の日記を1ページ書く', '夏休みにしたことを、絵と文で書こう', '📔', 100),
        'daughter': _q('おはなに みずやり', 'じょうろで おはなに みずを あげよう', '🪴', 100),
        'siblings': _q('はなびを みる', 'おうちの ひとと はなびを みよう', '🎆', 100),
    },
    {
        'no': 9, 'name': 'おつきみ', 'icon': '🌕', 'start': '09-10', 'end': '09-25',
        'son': _q('月の形を絵にかく', '今日の月がどんな形か、見て絵にかこう', '🌙', 100),
        'daughter': _q('おだんごを ならべる', 'おつきみの おだんごを おさらに ならべよう', '🍡', 100),
        'siblings': _q('おつきみを する', 'ふたりで おつきさまを みあげよう', '🌕', 100),
    },
    {
        'no': 10, 'name': 'ハロウィン', 'icon': '🎃', 'start': '10-20', 'end': '10-31',
        'son': _q('おばけの工作をする', '紙やふくろで、おばけやかぼちゃを作ろう', '👻', 100),
        'daughter': _q('へんしんして ポーズ', 'すきな ものに へんしんして ポーズ', '🧙', 100),
        'siblings': _q('トリック・オア・トリート', 'ふたりで いっしょに いって おかしを もらおう', '🍬', 100),
    },
    {
        'no': 11, 'name': 'あきの たからさがし', 'icon': '🍁', 'start': '11-01', 'end': '11-20',
        'son': _q('どんぐりを10こ集める', '公園でどんぐりを10こ見つけよう', '🌰', 100),
        'daughter': _q('あかい はっぱを ひろう', 'きれいな あかい はっぱを みつけよう', '🍁', 100),
        'siblings': _q('おちばで あそぶ', 'おちばを あつめて ふわっと とばそう', '🍂', 100),
    },
    {
        'no': 12, 'name': 'おおそうじと クリスマス', 'icon': '🎄', 'start': '12-10', 'end': '12-25',
        'son': _q('自分の机を大そうじ', 'いらない物をすてて、机をぴかぴかにしよう', '🧹', 100),
        'daughter': _q('おもちゃを おかたづけ', 'おもちゃを もとの ばしょに もどそう', '🧸', 100),
        'siblings': _q('クリスマスの かざりつけ', 'ふたりで ツリーや へやを かざろう', '🎄', 100),
    },
]


def _parse_mmdd(value: Any) -> Optional[tuple[int, int]]:
    """'MM-DD' を (月, 日) にする。形が違う・ありえない日付なら None。

    2月29日は毎年は来ないため、イベントの期間には使えないものとして扱う。
    """
    if not isinstance(value, str) or len(value) != 5 or value[2] != '-':
        return None
    try:
        month, day = int(value[:2]), int(value[3:])
    except ValueError:
        return None
    days_in_month = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    if not 1 <= month <= 12 or not 1 <= day <= days_in_month[month - 1]:
        return None
    return month, day


def validate_event(event: SeasonalEvent) -> List[str]:
    """1イベントが決まりを守っているかを調べ、守れていない点を文で返す(空なら問題なし)。"""
    problems: List[str] = []
    no = event.get('no')
    if not isinstance(no, int) or not 1 <= no <= 99:
        problems.append(f"イベント番号 {no!r} は1〜99の整数にしてください")
    start, end = _parse_mmdd(event.get('start')), _parse_mmdd(event.get('end'))
    if start is None or end is None:
        problems.append("start/end は 'MM-DD' の形の、毎年ある日付にしてください")
    elif start[0] != end[0] or start[1] > end[1]:
        problems.append(
            "期間は1つの月の中に収めてください(reset_period='monthly' で1回だけにしているため)"
        )

    budget = {'son': 0, 'daughter': 0}
    has_quest = False
    for slot in _SLOTS:
        quest = event.get(slot)
        if quest is None:
            continue
        has_quest = True
        gold, exp = quest.get('gold'), quest.get('exp')
        if not isinstance(gold, int) or not 0 <= gold <= EVENT_QUEST_GOLD_MAX:
            problems.append(f"{slot} のゴールド {gold!r} は0〜{EVENT_QUEST_GOLD_MAX}にしてください")
            continue
        if not isinstance(exp, int) or exp < 0:
            problems.append(f"{slot} の経験値 {exp!r} は0以上の整数にしてください")
        if not quest.get('title') or not quest.get('icon'):
            problems.append(f"{slot} に title と icon を入れてください")
        for child in _BUDGET_SHARES[slot]:
            budget[child] += gold
    if not has_quest:
        problems.append("クエストが1つもありません")
    for child, total in budget.items():
        if total > EVENT_GOLD_BUDGET_PER_CHILD:
            problems.append(
                f"{child} が1回のイベントで得るゴールドが {total}G で、"
                f"上限 {EVENT_GOLD_BUDGET_PER_CHILD}G を超えています"
            )
    return problems


def build_event_quests(events: Optional[List[SeasonalEvent]] = None) -> List[Dict[str, Any]]:
    """イベントカレンダーから、quest_data.QUESTS と同じ形のクエストの一覧を作る。

    決まりを破るイベントと、番号が重なるイベントは丸ごと外してログに残す
    (ほかのクエストの同期は止めない)。
    """
    events = SEASONAL_EVENTS if events is None else events
    quests: List[Dict[str, Any]] = []
    seen_numbers: set[int] = set()
    for event in events:
        problems = validate_event(event)
        if event.get('no') in seen_numbers:
            problems.append(f"イベント番号 {event.get('no')} が重なっています")
        if problems:
            logger.error(
                f"季節イベント {event.get('name')!r} を外しました: " + " / ".join(problems)
            )
            continue
        seen_numbers.add(event['no'])
        for slot, (suffix, target) in _SLOTS.items():
            quest = event.get(slot)
            if quest is None:
                continue
            quests.append({
                'id': EVENT_QUEST_ID_BASE + event['no'] * 10 + suffix,
                'title': quest['title'],
                'type': 'limited',
                'target': target,
                'category': 'event',
                'exp': quest['exp'],
                'gold': quest['gold'],
                'icon': quest['icon'],
                'start_date': event['start'],
                'end_date': event['end'],
                'reset_period': 'monthly',
                'desc': f"{event['icon']} {event['name']}のきかんげんてい！ {quest['desc']}",
            })
    return quests
