"""デイリールーティン(すごろく形式の生活導線UI)のフロー定義。

quest_master とは異なり、この内容は療育目的で固定された生活動線そのものであり
親が編集する対象ではないため、DBテーブルではなくこの定数として持つ
(migrations/README.md・0010_add_routine_progress.sql参照)。

Days Key: 0=月, 1=火, 2=水, 3=木, 4=金, 5=土, 6=日 (quest_data.pyと同じ規約)
"""
import datetime
from typing import List, Optional, Tuple, TypedDict

from core.jp_holidays import is_offday


class _RoutineStepBase(TypedDict):
    key: str
    label: str
    icon_key: str
    checkpoint_time: Optional[str]  # 'HH:MM' 形式。設定されたステップだけが強制切替の対象
    # 休日(土日・祝日・家の休み)はチェックポイント時刻だけ変える
    # (要件: フロー構成・ステップは平日と揃える)。
    # Noneなら平日と同じcheckpoint_timeをそのまま使う。
    weekend_checkpoint_time: Optional[str]
    # Trueなら休日はこのステップ自体をスキップする(要件: 休日PMはおやつ休憩から開始)。
    weekend_skip: bool
    # Trueならこのステップは日付をまたいで引き継ぐ(要件: 宿題は金曜終わっていれば
    # 土日は不要、土曜終わっていれば日曜は不要)。休日が連続する場合は直前の平日まで
    # 遡るため、祝日を含む連休にもそのまま効く。判定はroutine_service側で行う。
    weekend_carryover: bool
    # Trueならこのステップは同じフロー内の他のchecklist=Trueなステップと合わせて
    # 順不同でチェックできる「チェックリスト」グループの一員になる(要件: 朝の準備・
    # 寝る準備は順番を強制せず好きな順にチェックしたい)。フロー内でchecklist=Trueな
    # ステップは連続する一塊のみを想定している(get_checklist_range参照)。この塊は
    # フロー先頭(例: amの朝の準備5項目)・チェックポイント通過後(例: pmの寝る準備4項目)
    # のどちらにも置けるが、routine_service側はシーケンシャルな進行が塊の先頭indexに
    # 到達した時点で塊全体を一括'current'にする、という単一の仕組みで両対応している。
    checklist: bool


class RoutineStep(_RoutineStepBase, total=False):
    """任意フィールド(省略時はそれぞれ 0 / False)。

    `weekday_skip` は `weekend_skip` の逆で、Trueなら平日はこのステップ自体を
    スキップする(要件: パパの平日の昼は「お仕事」だけにし、キッチン/リビング
    リセットは休日にだけ出す)。`weekend_skip` と同じく判定は routine_service 側
    (_resolve_skip_keys)で行う。必須フィールド側に置かなかったのは、既存の全ステップ
    リテラルを書き換えずに済ませるため。

    `gold`/`exp` はステップ個別の即時報酬。

    大人用フロー(ROUTINE_FLOW_SETS)で、生活動線そのものだったデイリークエスト
    (例: ママの「夕食を作る」)を quest_data.QUESTS から「すごろく」側へ寄せる
    ために使う。指定したステップを順番どおり完了報告した時点で、元のクエストと
    同額の gold/exp をその場で付与する(get_step_reward参照)。省略時は0で、
    子ども用フローの全ステップは従来どおりチェックポイント通過ボーナス
    (FULL_BONUS_GOLD/EXPの按分)だけを報酬とする。
    """
    gold: int
    exp: int
    weekday_skip: bool
    # Trueなら、学校の長期休み(is_school_break)の間は weekend_carryover の繰り越しをせず毎日出す。
    school_break_daily: bool
    # Trueなら、翌日が登校日(休日でない日)の休日は weekend_carryover の繰り越しをせず必ず出す。
    before_school_day: bool
    # 平日の曜日(0=月〜4=金)ごとにチェックポイント締切だけを上書きする('HH:MM')。
    # 休日(is_offday)はweekend_checkpoint_timeが優先され、この上書きは見ない。
    # 例: 智矢は金曜に療育(あこーでぃおん)へ行き17:30過ぎに帰るため、金曜だけ
    # 夕方の自由時間の締切を19:00にする(要件確認済み、2026-11-21)。
    weekday_checkpoint_overrides: dict[int, str]


class _RoutineFlowBase(TypedDict):
    title: str
    day_of_week: List[int]
    start_trigger_time: str  # 'HH:MM'。この時刻を過ぎると当日分の進捗が開始する
    steps: List[RoutineStep]


class RoutineFlow(_RoutineFlowBase, total=False):
    # チェックリストを全部終えたときの報酬。省略時は0(get_clear_reward参照)。
    clear_gold: int
    clear_exp: int


# 夜のチェックリストを全部終えたときの報酬。退役した旧クエスト id=1105「【夜】就寝ミッション」
# (全部できたらクリア。家族全員が対象)と同じ額で、以前は最後の「就寝」ステップで渡していた。
NIGHT_CLEAR_GOLD = 70
NIGHT_CLEAR_EXP = 50

# やめたステップの表示名。過去の日の記録(冒険の記録)に出すためだけに使う。
RETIRED_STEP_LABELS: dict[str, str] = {'sleep': '就寝'}

ALL_DAYS = [0, 1, 2, 3, 4, 5, 6]
WEEKEND_DAYS = {5, 6}

# `weekend_*` という名前のフィールド(weekend_checkpoint_time / weekend_skip /
# weekend_carryover)と `weekday_skip` の適用可否は、曜日ではなく
# `core.jp_holidays.is_offday()`(土日 + 国民の祝日 + config.EXTRA_HOLIDAY_DATES)で
# 判定する。祝日を平日として扱っていたため、祝日でも朝の締切が7:50のままだったり
# パパの「お仕事」ステップが出たりしていた。フィールド名は互換のため据え置き、
# 意味だけを「土日」から「休日」へ広げている(WEEKEND_DAYSはクエストの曜日指定
# 判定側で今も土日そのものを表す定数として使う)。

# フロー完走ボーナスの満額 (Youtube 30分チケット(quest_data.py REWARDS id=11)と同額)。
# チェックポイント通過時、チェックポイントより前のステップの達成率に応じて按分する。
FULL_BONUS_GOLD = 150
FULL_BONUS_EXP = 30

# 子ども用の標準のフローセット(智矢・涼花には、これを元にした専用のものを出す)。大人には別セットを出す(ROUTINE_FLOW_SETS・
# get_flow_set参照)。get_flow_setのフォールバック先でもあるため名前は据え置く。
ROUTINE_FLOWS: dict[str, RoutineFlow] = {
    'am': {
        'title': '起きてから出発まで',
        # 土日も同じフローを使う(要件: なるべく平日と揃える)。チェックポイント時刻だけ
        # 'free'ステップのweekend_checkpoint_timeで土日用に上書きする。
        'day_of_week': ALL_DAYS,
        # 朝5:00を過ぎたら当日分のすごろくを開始する(それより前にアプリを開いても
        # 前日分の状態のまま)。土日も同じ(要件確認済み)。
        'start_trigger_time': '05:00',
        'steps': [
            # 朝の準備5項目は順番を強制しないチェックリスト(要件確認済み: 表示順は
            # 固定するが実施順は問わない)。5項目均等割りだと満額150Gold/30EXPを
            # ぴったり割り切れる(1項目=30Gold/6EXP相当)。
            {'key': 'meal', 'label': '朝ごはん', 'icon_key': 'meal', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': False, 'weekend_carryover': False, 'checklist': True},
            {'key': 'clothes', 'label': '着替える', 'icon_key': 'clothes', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': False, 'weekend_carryover': False, 'checklist': True},
            {'key': 'wash', 'label': '顔を洗う', 'icon_key': 'wash', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': False, 'weekend_carryover': False, 'checklist': True},
            {'key': 'teeth', 'label': '歯磨き', 'icon_key': 'teeth', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': False, 'weekend_carryover': False, 'checklist': True},
            {'key': 'toilet', 'label': 'トイレ', 'icon_key': 'toilet', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': False, 'weekend_carryover': False, 'checklist': True},
            # 休日(土日・祝日・家の休み)の朝だけ出る「朝のプリント1枚」(要件)。
            # 平日はweekday_skipで'done'扱い(按分の母数からも除外される)になるだけで、
            # 報酬も平日の按分も変わらない。休日は朝の準備が5項目→6項目になり、
            # 満額150Gold/30EXPを6等分して按分する。子ども用フロー限定(大人用には出さない)。
            {'key': 'print', 'label': '朝のプリント1枚', 'icon_key': 'print', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': False, 'weekend_carryover': False, 'checklist': True, 'weekday_skip': True},
            # 土日は学校が無いため、出発(チェックポイント通過)の締切を12:00に後ろ倒しする。
            # （画面非表示化で変更）以前はこの後に単なる「出発」表示用ステップ(leave、
            # タップ操作以外の意味を持たない)が続いていたが、削除した。'free'がこの
            # フローで最後(かつ唯一)のchecklist=Trueブロック直後のステップのため、
            # _apply_forced_transitionが締切通過時にnext_active_indexへ渡すindexが
            # len(steps)と一致し、is_complete=Trueへ直接遷移するようになる(要件:
            # 7:50を過ぎたら朝の準備の画面自体を表示しない。isRoutineFlowBlocking/
            # isRoutineFlowFreeTimeは共にis_complete=Trueで false になるため、
            # フロントエンド側の変更は不要)。
            {'key': 'free', 'label': '自由時間', 'icon_key': 'free', 'checkpoint_time': '07:50', 'weekend_checkpoint_time': '12:00', 'weekend_skip': False, 'weekend_carryover': False, 'checklist': False},
        ],
    },
    'pm': {
        'title': '帰ってから寝るまで',
        'clear_gold': NIGHT_CLEAR_GOLD,
        'clear_exp': NIGHT_CLEAR_EXP,
        # 土日も同じフローを使う(要件: なるべく平日と揃える)。休日は先頭の
        # handwash・snackをスキップし、宿題は未完了なら繰り越して出す(完了済みなら自由時間から開始)。
        'day_of_week': ALL_DAYS,
        # 実際の下校/帰宅時刻に合わせてユーザーが確定した値。土日も同じ14:00。
        'start_trigger_time': '14:00',
        'steps': [
            # 休日は手洗い・おやつ休憩をスキップする(宿題は下の繰り越し判定に従う)。
            {'key': 'handwash', 'label': '手洗い・うがい', 'icon_key': 'handwash', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': True, 'weekend_carryover': False, 'checklist': False},
            {'key': 'snack', 'label': 'おやつ休憩', 'icon_key': 'snack', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': True, 'weekend_carryover': False, 'checklist': False},
            # 宿題は休日に繰り越す(要件: 連休直前の登校日から休日の間に完了していれば不要、
            # 未完了なら完了するまで休日も出す。次の登校日になれば通常の宿題に戻る)。
            # weekend_skip=Falseにしておかないと_resolve_skip_keysが繰越判定まで見ない。
            # 冬休みなど学校の長期休みの間は、前の日に終えていても毎日出す(要件確認済み、2026-12-30)。
            {'key': 'homework', 'label': '宿題', 'icon_key': 'homework', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': False, 'weekend_carryover': True, 'checklist': False, 'school_break_daily': True},
            # 自由時間→寝る準備の締切は17:30(要件確認済み。以前は18:00だった)。
            # 休日(土日祝)は18:00まで(要件確認済み)。
            # 休日は手洗い・おやつ休憩をスキップし、宿題も完了済みなら14:00に開始した
            # 時点で自由時間に入る(未完了の宿題は繰り越して先に出る)。
            {'key': 'free', 'label': '自由時間', 'icon_key': 'free', 'checkpoint_time': '17:30', 'weekend_checkpoint_time': '18:00', 'weekend_skip': False, 'weekend_carryover': False, 'checklist': False},
            # 寝る準備4項目は朝の準備と同様、順番を強制しないチェックリスト
            # (要件確認済み)。チェックポイント(free)通過後に一括で'current'になる。
            {'key': 'dinner', 'label': '晩ごはん', 'icon_key': 'meal', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': False, 'weekend_carryover': False, 'checklist': True},
            {'key': 'bath', 'label': 'お風呂', 'icon_key': 'bath', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': False, 'weekend_carryover': False, 'checklist': True},
            {'key': 'nightclothes', 'label': '着替え', 'icon_key': 'clothes', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': False, 'weekend_carryover': False, 'checklist': True},
            {'key': 'nightteeth', 'label': '歯磨き', 'icon_key': 'teeth', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': False, 'weekend_carryover': False, 'checklist': True},
            # 明日の準備は「宿題の次」の一本道から寝る準備チェックリストへ移した
            # (要件確認済み: 智矢の「明日の準備は別枠にしてほしい」)。これにより
            # 自由時間(チェックポイント)に入る条件は手洗い・おやつ・宿題の3つだけになり、
            # 明日の準備は晩ごはん〜歯磨きと同じく順不同でチェックできる。繰越ルール
            # (金曜/土曜に完了していれば以降の土日は不要)は移設後もそのまま維持する。
            # ただし翌日が登校日の日(日曜・連休や長期休みの最終日)は、終えていても必ず出す
            # (要件確認済み、2026-12-30: 登校前日に準備が出てこないのを防ぐ)。
            {'key': 'tomorrow_prep', 'label': '明日の準備', 'icon_key': 'tomorrow_prep', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': False, 'weekend_carryover': True, 'checklist': True, 'before_school_day': True},
        ],
    },
}


# ==========================================
# 大人用フロー (パパ・ママ)
# ==========================================
# 以前は ROUTINE_FLOWS(子ども用)を全ユーザーで共用していたため、パパ・ママの画面にも
# 「宿題」「明日の準備」といった子ども専用のステップがそのまま表示されていた(要件:
# これを無くしたい)。ただし単に非表示にすると、すごろく画面を持つのが子どもだけになり
# 「大変なのは自分だけ」という見え方になってしまうため(要件)、代わりに大人にも同じ
# 路線図UIの大人版フローを持たせて左右対称にする。
#
# 骨格(朝の準備チェックリスト→自由時間チェックポイント→帰宅後の一本道→自由時間
# チェックポイント→寝る準備チェックリスト)は子ども用と意図的に揃えてあり、
# 一本道の「宿題」「明日の準備」の位置に、その人の実際の生活動線が入る。
# 報酬を持つステップ(gold/exp)は、同じ作業のデイリークエストを quest_data.QUESTS から
# 退役させて移設したものであり、二重計上にならないよう対で管理する。

# 朝は子どもと全く同じ5項目・同じ締切にする(大人側に固有の朝の家事は無いため)。
_ADULT_AM_CHECKLIST: List[RoutineStep] = [
    {'key': 'meal', 'label': '朝ごはん', 'icon_key': 'meal', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': False, 'weekend_carryover': False, 'checklist': True},
    {'key': 'clothes', 'label': '着替える', 'icon_key': 'clothes', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': False, 'weekend_carryover': False, 'checklist': True},
    {'key': 'wash', 'label': '顔を洗う', 'icon_key': 'wash', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': False, 'weekend_carryover': False, 'checklist': True},
    {'key': 'teeth', 'label': '歯磨き', 'icon_key': 'teeth', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': False, 'weekend_carryover': False, 'checklist': True},
    {'key': 'toilet', 'label': 'トイレ', 'icon_key': 'toilet', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': False, 'weekend_carryover': False, 'checklist': True},
]

# 寝る準備も子どもと同じ4項目。チェックポイント(17:30)通過後に一括で'current'になる。
_ADULT_PM_CHECKLIST: List[RoutineStep] = [
    {'key': 'dinner', 'label': '晩ごはん', 'icon_key': 'meal', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': False, 'weekend_carryover': False, 'checklist': True},
    {'key': 'bath', 'label': 'お風呂', 'icon_key': 'bath', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': False, 'weekend_carryover': False, 'checklist': True},
    {'key': 'nightclothes', 'label': '着替え', 'icon_key': 'clothes', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': False, 'weekend_carryover': False, 'checklist': True},
    {'key': 'nightteeth', 'label': '歯磨き', 'icon_key': 'teeth', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': False, 'weekend_carryover': False, 'checklist': True},
]


def _build_adult_flows(pm_path_steps: List[RoutineStep]) -> dict[str, RoutineFlow]:
    """大人1人分のam/pmフローを組み立てる。

    `pm_path_steps` は pm フローのチェックポイント(自由時間)より前の一本道を
    まるごと渡す。子ども用フローの「手洗い・うがい→おやつ休憩→宿題→明日の準備」に
    相当する区間で、その人の生活動線によって中身も並びも異なるため
    (パパは14:00時点でまだ勤務中なので先頭が「お仕事」、ママは帰宅済みなので
    「帰宅・手洗い」から始まる)、共通の前置きは持たせず呼び出し側に任せている。

    ここに置いたステップはチェックポイント(17:30)より前にあるため、出発ボーナスの
    按分対象になる(_eligible_done_ratio)。
    """
    return {
        'am': {
            'title': '起きてから出発まで',
            'day_of_week': ALL_DAYS,
            'start_trigger_time': '05:00',
            'steps': [*_ADULT_AM_CHECKLIST, {
                'key': 'free', 'label': '自由時間', 'icon_key': 'free',
                'checkpoint_time': '07:50', 'weekend_checkpoint_time': '12:00',
                'weekend_skip': False, 'weekend_carryover': False, 'checklist': False,
            }],
        },
        'pm': {
            'title': '帰ってから寝るまで',
            'clear_gold': NIGHT_CLEAR_GOLD,
            'clear_exp': NIGHT_CLEAR_EXP,
            'day_of_week': ALL_DAYS,
            'start_trigger_time': '14:00',
            'steps': [
                *pm_path_steps,
                {'key': 'free', 'label': '自由時間', 'icon_key': 'free', 'checkpoint_time': '17:30', 'weekend_checkpoint_time': '18:00', 'weekend_skip': False, 'weekend_carryover': False, 'checklist': False},
                *_ADULT_PM_CHECKLIST,
            ],
        },
    }


# パパ: 平日の昼は「お仕事」だけ(要件確認済み)。pmフローは14:00開始で、その時刻は
# まだ勤務中のため一本道の先頭に置く。旧デイリークエスト id=10「会社勤務(通常)」
# (平日のみ、exp200/gold100)は、同じことを2回押すことになるため quest_data.QUESTS から
# 退役させ、報酬をここへ移設した(要件確認済み、2026-12-30)。「帰宅・手洗い」「ひと休み」は置かない。
#
# 土日は勤務が無いので「お仕事」をスキップするが、それだけだとチェックポイントより
# 前のステップが0個になり、何もせずに満額ボーナスが入ってしまう(要件確認済み: 土日は
# 別のステップを出す)。そこで旧デイリークエスト id=12「キッチンリセット」・id=13
# 「リビングリセット」(どちらも土日のみ、exp80/gold50)を quest_data.QUESTS から
# 退役させてここへ移設し、weekday_skip=True で土日だけ出るようにした。
DAD_ROUTINE_FLOWS = _build_adult_flows([
    {'key': 'work', 'label': 'お仕事', 'icon_key': 'work', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': True, 'weekend_carryover': False, 'checklist': False, 'gold': 100, 'exp': 200},
    {'key': 'kitchen_reset', 'label': 'キッチンリセット', 'icon_key': 'kitchen', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': False, 'weekend_carryover': False, 'checklist': False, 'weekday_skip': True, 'gold': 50, 'exp': 80},
    {'key': 'living_reset', 'label': 'リビングリセット', 'icon_key': 'living', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': False, 'weekend_carryover': False, 'checklist': False, 'weekday_skip': True, 'gold': 50, 'exp': 80},
])

# ママ: 旧デイリークエスト id=21「夕食を作る」(exp150/gold150)を quest_data.QUESTS
# から退役させてここへ移設した(要件確認済み)。毎日行うため weekend_skip=False で、
# 元クエストに 'days' 指定が無かったことに対応する。昼食を作る(id=20)・ゴミ捨て
# (id=1000〜1002)・日中の家庭運営(id=23)は、曜日や時間帯で内容が変わるため
# デイリークエストのまま残す(すごろくには載せない)。
MOM_ROUTINE_FLOWS = _build_adult_flows([
    # 子ども用と同じく、土日は「帰宅・手洗い」をスキップしてひと休みから始める。
    {'key': 'handwash', 'label': '帰宅・手洗い', 'icon_key': 'handwash', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': True, 'weekend_carryover': False, 'checklist': False},
    {'key': 'snack', 'label': 'ひと休み', 'icon_key': 'snack', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': False, 'weekend_carryover': False, 'checklist': False},
    {'key': 'cook_dinner', 'label': '夕食を作る', 'icon_key': 'kitchen', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': False, 'weekend_carryover': False, 'checklist': False, 'gold': 150, 'exp': 150},
])

# 上記2人以外の大人(将来ユーザーが増えた場合)向け。固有タスクを持たない素の骨格。
ADULT_DEFAULT_ROUTINE_FLOWS = _build_adult_flows([
    {'key': 'handwash', 'label': '帰宅・手洗い', 'icon_key': 'handwash', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': True, 'weekend_carryover': False, 'checklist': False},
    {'key': 'snack', 'label': 'ひと休み', 'icon_key': 'snack', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': False, 'weekend_carryover': False, 'checklist': False},
])

# 智矢(son)用。子ども用フロー(ROUTINE_FLOWS)との違いは次の2点:
# - pmの帰宅後の一本道: 「手洗い・うがい → おやつ休憩 → 宿題」を「手洗い・うがい →
#   給食袋や体操服、親への連絡物を出す → 宿題」に変えた(要件)。学校の持ち物の話なので
#   休日はスキップする(手洗い・おやつと同じ。休日の宿題は従来どおり繰り越し判定に従う)。
# - amの休日だけ出る朝のプリント: 「1枚で100点をとる」まで表示名に入れた(要件)。
#   key('print')・報酬按分・平日スキップは子ども用と同一で、変えるのは label だけ
#   (進捗DBは key で保存しているため、既存の進捗はそのまま引き継がれる)。
# - 表示名はひらがなにする(要件確認済み、2026-12-31: 小1には読めない漢字が多かった)。_SON_LABELS が正。
# - pmの宿題のすぐ後に「ピアノの練習」を足した(要件確認済み、2026-12-30)。休日も毎日出し、
#   歯車で遊ぶ条件にも入れる(services/quest/gear_service.py)。とくべつガチャは宿題だけで引ける。
# 涼花は対象外(DAUGHTER_ROUTINE_FLOWS)。
_SON_LABELS: dict[str, str] = {
    'meal': 'あさごはん',
    'clothes': 'きがえる',
    'wash': 'かおを あらう',
    'teeth': 'はみがき',
    'print': 'あさの プリント 1まいで 100てんを とる',
    'free': 'じゆうじかん',
    'handwash': 'てあらい・うがい',
    'unpack': 'きゅうしょく ぶくろ・ たいそうふく・ おてがみを だす',
    'homework': 'しゅくだい',
    'piano': 'ピアノの れんしゅう',
    'dinner': 'ばんごはん',
    'bath': 'おふろ',
    'nightclothes': 'きがえ',
    'nightteeth': 'はみがき',
    'tomorrow_prep': 'あしたの じゅんび',
}


def _with_son_labels(steps: List[RoutineStep]) -> List[RoutineStep]:
    """智矢用の表示名に替える。表に無いステップ(トイレ等)は元の名前のまま。"""
    return [{**step, 'label': _SON_LABELS.get(step['key'], step['label'])} for step in steps]


_SON_AM_STEPS: List[RoutineStep] = _with_son_labels(ROUTINE_FLOWS['am']['steps'])
# 智矢は金曜に療育(あこーでぃおん)へ行き、締切の17:30を過ぎてから帰宅する。
# 平日と同じ17:30のままだと帰宅時点で寝る準備へ強制遷移済みで、自由時間(=YouTube券・
# TV解錠)に一度も入れないため、金曜(平日の場合)だけ締切を19:00にする(要件確認済み、
# 2026-11-21)。宿題などを終えてから自由時間に入る流れは他の平日と同じ。
SON_ACCORDION_WEEKDAY = 4  # 金曜
SON_ACCORDION_CHECKPOINT_TIME = '19:00'
_SON_PIANO_STEP: RoutineStep = {'key': 'piano', 'label': 'ピアノの練習', 'icon_key': 'piano', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': False, 'weekend_carryover': False, 'checklist': False}
_SON_PM_STEPS: List[RoutineStep] = _with_son_labels([
    {'key': 'unpack', 'label': '給食袋・体操服・連絡物を出す', 'icon_key': 'unpack', 'checkpoint_time': None, 'weekend_checkpoint_time': None, 'weekend_skip': True, 'weekend_carryover': False, 'checklist': False}
    if step['key'] == 'snack'
    else {**step, 'weekday_checkpoint_overrides': {SON_ACCORDION_WEEKDAY: SON_ACCORDION_CHECKPOINT_TIME}}
    if step['key'] == 'free'
    else step
    for base_step in ROUTINE_FLOWS['pm']['steps']
    for step in ([base_step, _SON_PIANO_STEP] if base_step['key'] == 'homework' else [base_step])
])
SON_ROUTINE_FLOWS: dict[str, RoutineFlow] = {
    'am': {**ROUTINE_FLOWS['am'], 'steps': _SON_AM_STEPS},
    'pm': {**ROUTINE_FLOWS['pm'], 'steps': _SON_PM_STEPS},
}

# 涼花(daughter)用。画面は絵で操作する(family-quest の PictureRoutine.tsx)。子ども用フローとの
# 違いはpmの2点だけ(要件確認済み、2026-12-30):
# - 「宿題」の表示名を「なぞり書き」にした。keyは'homework'のままで、とくべつガチャの条件も同じ。
# - 登校していないので「明日の準備」を無くした。
_DAUGHTER_PM_STEPS: List[RoutineStep] = [
    {**step, 'label': 'なぞり書き'} if step['key'] == 'homework' else step
    for step in ROUTINE_FLOWS['pm']['steps']
    if step['key'] != 'tomorrow_prep'
]
DAUGHTER_ROUTINE_FLOWS: dict[str, RoutineFlow] = {
    'am': ROUTINE_FLOWS['am'],
    'pm': {**ROUTINE_FLOWS['pm'], 'steps': _DAUGHTER_PM_STEPS},
}

# user_id → その人のフローセット。ここに無いユーザーは role で解決する(get_flow_set)。
ROUTINE_FLOW_SETS: dict[str, dict[str, RoutineFlow]] = {
    'dad': DAD_ROUTINE_FLOWS,
    'mom': MOM_ROUTINE_FLOWS,
    'son': SON_ROUTINE_FLOWS,
    'daughter': DAUGHTER_ROUTINE_FLOWS,
}

# user_id → {quest_id: そのクエストを満たすpmのステップ}。すごろくの宿題とクエストの宿題を別々に
# 押させないため、ステップが全部終わったらクエストも申請する(要件確認済み、2026-12-30)。
# クエスト側は画面に出さない(family-quest の lib/questTargeting.ts。id を変えるときは両方直す)。
# 休日の前の日は両方が対象になる。その日に終えた宿題は休日へ繰り越されて、もう押す機会が無いため。
STEP_LINKED_QUESTS: dict[str, dict[int, tuple[str, ...]]] = {
    'son': {
        1021: ('homework', 'tomorrow_prep'),  # 宿題と明日の準備(平日)
        1023: ('homework',),  # 土日の宿題
    },
}

ROLE_ADULT = 'role_adult'


def get_flow_set(user_id: str, role: Optional[str]) -> dict[str, RoutineFlow]:
    """そのユーザーに出すべきフローセット(flow_key -> RoutineFlow)を返す。

    user_id 固有の定義を最優先し、無ければ role で振り分ける。role が未設定
    (quest_users.role が NULL の旧データ等)の場合は従来どおり子ども用フローに
    フォールバックする。
    """
    if user_id in ROUTINE_FLOW_SETS:
        return ROUTINE_FLOW_SETS[user_id]
    if role == ROLE_ADULT:
        return ADULT_DEFAULT_ROUTINE_FLOWS
    return ROUTINE_FLOWS


def get_step_reward(step: RoutineStep) -> Tuple[int, int]:
    """ステップ個別の即時報酬 (gold, exp) を返す。未設定なら (0, 0)。"""
    return step.get('gold', 0), step.get('exp', 0)


def get_clear_reward(flow: RoutineFlow) -> tuple[int, int]:
    """チェックリストを全部終えたときの報酬 (gold, exp) を返す。未設定なら (0, 0)。"""
    return flow.get('clear_gold', 0), flow.get('clear_exp', 0)


def is_weekday_skip(step: RoutineStep) -> bool:
    """平日はこのステップをスキップするか(任意フィールド、未設定ならFalse)。"""
    return step.get('weekday_skip', False)


def get_checkpoint_index(flow: RoutineFlow) -> Optional[int]:
    """フロー内でチェックポイント(強制切替の境界)を持つステップのインデックスを返す。"""
    for idx, step in enumerate(flow['steps']):
        if step['checkpoint_time']:
            return idx
    return None


def get_checklist_range(flow: RoutineFlow) -> Optional[Tuple[int, int]]:
    """フロー内のchecklist=Trueな連続ブロックの(開始index, 終了index+1)を返す。

    checklist=Trueなステップが無ければNone。ブロックはフロー先頭(am)・
    チェックポイント通過後(pm)のどちらにも置けるが、単一の連続ブロックのみを
    想定している(routine_service側の初期化・トグル処理もこの前提で書かれている)。
    """
    indices = [idx for idx, step in enumerate(flow['steps']) if step['checklist']]
    if not indices:
        return None
    return indices[0], indices[-1] + 1


def get_effective_checkpoint_time(
    step: RoutineStep, now: datetime.datetime, user_id: Optional[str] = None
) -> Optional[str]:
    """`now`が休日か平日かに応じた、そのステップの実際のチェックポイント締切時刻を返す。

    休日(土日・国民の祝日・家の休み)はweekend_checkpoint_timeを使い、その上書きが
    無ければ平日のcheckpoint_timeをそのまま使う(例: 朝の出発締切は平日7:50・休日12:00)。
    平日は曜日ごとの上書き(weekday_checkpoint_overrides。例: 智矢の金曜は19:00)が
    あればそれを使う。休日は `user_id` の人にとっての休日で判定する。
    """
    if is_offday(now, user_id):
        if step['weekend_checkpoint_time']:
            return step['weekend_checkpoint_time']
        return step['checkpoint_time']
    if step['checkpoint_time']:
        override = step.get('weekday_checkpoint_overrides', {}).get(now.weekday())
        if override:
            return override
    return step['checkpoint_time']
