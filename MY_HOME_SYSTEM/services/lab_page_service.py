# MY_HOME_SYSTEM/services/lab_page_service.py
"""わが家の研究所の画面(`/dashboard/lab`)の中身のHTML。

ページの外枠(下部ナビ・テーマ切替)は `dashboard_page_service.render_lab_page` が付ける。
入力(問い・実験・結果・速報づくり)は `static/dashboard/lab.js` が `/api/lab/...` へ送る。
ここは表示だけで、DBには書かない。
"""
from __future__ import annotations

import html
from datetime import date
from typing import Any

from services import lab_service

# 画面の上に常に出す、研究所の決まり(計画の「監視に近づく」への備え)。
LAB_RULES: tuple[str, ...] = (
    "測るのは、家と空と植物だけ。人は測らない。",
    "名前・顔・学校は記録しない。問いを出した人は「こども」「おとな」で書く。",
    "問いは子どもが決め、おとなは測り方を手伝う。",
    "外れた仮説も消さずに残す。外れは次の問いのたね。",
)


def _esc(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def _md(day_text: str) -> str:
    d = date.fromisoformat(day_text)
    return f"{d.month}/{d.day}({'月火水木金土日'[d.weekday()]})"


def _fmt(value: Any, unit: str) -> str:
    return "—" if value is None else f"{value:g}{unit}"


def _watts(value: Any) -> str:
    if value is None:
        return "—"
    return f"売 {abs(value):,.0f}W" if value < 0 else f"買 {value:,.0f}W"


def _asked_by_options() -> str:
    return "".join(f'<option value="{_esc(k)}">{_esc(v)}</option>' for k, v in lab_service.ASKED_BY_LABELS.items())


def _analysis_options() -> str:
    opts = ['<option value="">なし(手で確かめる)</option>']
    opts += [f'<option value="{_esc(a.key)}">{_esc(a.label)}</option>' for a in lab_service.ANALYSES.values()]
    return "".join(opts)


def _outcome_options() -> str:
    return "".join(f'<option value="{_esc(k)}">{_esc(v)}</option>' for k, v in lab_service.OUTCOME_LABELS.items())


def render_question_section(question: dict[str, Any] | None) -> str:
    if question:
        who = lab_service.ASKED_BY_LABELS.get(question["asked_by"], question["asked_by"])
        current = (
            f'<p class="lab-question">「{_esc(question["question"])}」</p>'
            f'<p class="meta">{_esc(who)}が{_esc(_md(question["asked_on"]))}に出した問い</p>'
            f'<form class="lab-form lab-inline" data-lab-form="close" data-question-id="{int(question["id"])}">'
            '<button type="submit">この問いを終わりにする</button></form>'
        )
    else:
        current = '<p class="meta">まだ問いがありません。下から出してください。</p>'
    return (
        '<section class="lab-section" id="lab-question"><h2>❓ 今週の問い</h2>'
        f"{current}"
        '<form class="lab-form" data-lab-form="question">'
        '<label>新しい問い<textarea name="question" rows="2" maxlength="200" required'
        ' placeholder="れい: おうちの太陽光は、雲がある日にどれくらい減る?"></textarea></label>'
        f'<label>出した人<select name="asked_by">{_asked_by_options()}</select></label>'
        '<button type="submit" class="primary">問いを出す</button>'
        '<p class="lab-error" role="alert" hidden></p></form></section>'
    )


def _render_experiment(exp: dict[str, Any]) -> str:
    analysis = lab_service.ANALYSES.get(exp.get("analysis") or "")
    auto = f'<div class="meta">自動で調べる: {_esc(analysis.label)}</div>' if analysis else ""
    if exp.get("outcome"):
        outcome = lab_service.OUTCOME_LABELS.get(exp["outcome"], exp["outcome"])
        tail = (
            f'<div class="lab-result lab-outcome-{_esc(exp["outcome"])}"><b>{_esc(outcome)}</b>'
            f' {_esc(exp.get("result"))}</div>'
        )
    else:
        tail = (
            f'<form class="lab-form" data-lab-form="result" data-experiment-id="{int(exp["id"])}">'
            '<label>わかったこと<textarea name="result" rows="2" maxlength="500" required></textarea></label>'
            f'<label>仮説は<select name="outcome">{_outcome_options()}</select></label>'
            '<button type="submit">結果を書く</button>'
            '<p class="lab-error" role="alert" hidden></p></form>'
        )
    return (
        '<li class="lab-experiment">'
        f'<div><b>仮説:</b> {_esc(exp["hypothesis"])}</div>'
        f'<div><b>やり方:</b> {_esc(exp["method"])}</div>'
        f"{auto}{tail}</li>"
    )


def render_experiment_section(question: dict[str, Any] | None, experiments: list[dict[str, Any]]) -> str:
    if not question:
        return (
            '<section class="lab-section" id="lab-experiments"><h2>🧪 実験</h2>'
            '<p class="meta">問いを出すと、ここで「こうなると思う」(仮説)と確かめ方を書けます。</p></section>'
        )
    items = "".join(_render_experiment(e) for e in experiments)
    listing = f'<ul class="lab-list">{items}</ul>' if items else '<p class="meta">まだ実験がありません。</p>'
    return (
        '<section class="lab-section" id="lab-experiments"><h2>🧪 実験</h2>'
        f"{listing}"
        f'<form class="lab-form" data-lab-form="experiment" data-question-id="{int(question["id"])}">'
        '<label>仮説(こうなると思う)<textarea name="hypothesis" rows="2" maxlength="500" required'
        ' placeholder="れい: くもりの日は、晴れの日の半分も電気を売れない"></textarea></label>'
        '<label>やり方(どうやって確かめる)<textarea name="method" rows="2" maxlength="500" required'
        ' placeholder="れい: 1週間、毎日の天気と昼の電気をくらべる"></textarea></label>'
        f'<label>家のデータで自動で調べる<select name="analysis">{_analysis_options()}</select></label>'
        '<button type="submit" class="primary">実験をはじめる</button>'
        '<p class="lab-error" role="alert" hidden></p></form></section>'
    )


def render_week_table(days: list[dict[str, Any]], *, title: str) -> str:
    rows = "".join(
        "<tr>"
        f"<td>{_esc(_md(d['date']))}</td>"
        f"<td>{_esc(d['weather'] or '—')}</td>"
        f"<td>{_esc(_fmt(d['out_max_c'], '℃'))}</td>"
        f"<td>{_esc(_fmt(d['in_mean_c'], '℃'))} / {_esc(_fmt(d['in_max_c'], '℃'))}</td>"
        f"<td>{_esc(_fmt(d['in_humidity_pct'], '%'))}</td>"
        f"<td>{_esc(_watts(d['midday_grid_w']))}</td>"
        "</tr>"
        for d in days
    )
    return (
        f'<section class="lab-section" id="lab-week"><h2>📈 {_esc(title)}</h2>'
        '<div class="lab-table-wrap"><table class="simple-table lab-table"><thead><tr>'
        "<th>日</th><th>天気</th><th>外の最高</th><th>家の中 平均/最高</th><th>湿度</th><th>昼の電気</th>"
        f"</tr></thead><tbody>{rows}</tbody></table></div>"
        '<p class="meta">家の中は伊丹の室温計、昼の電気は10時〜14時のメーターの平均です。'
        "「売」は太陽光で作った電気が家で使う分より多く、外へ売っていたことを表します。</p></section>"
    )


def render_reports_section(reports: list[dict[str, Any]], *, last_week: date, has_last_week: bool,
                           api_base: str) -> str:
    items = []
    for i, r in enumerate(reports):
        source = "" if r["source"] == "auto" else f"({'Claude' if r['source'] == 'claude' else '家族'}が書いた版)"
        items.append(
            f'<details class="lab-report"{" open" if i == 0 else ""}><summary>{_esc(r["title"])}{_esc(source)}</summary>'
            f'<pre class="lab-report-body">{_esc(r["body"])}</pre>'
            f'<a class="lab-link" href="{_esc(api_base)}/weekly-summary?week={_esc(r["week_start"])}">'
            "材料のデータ(JSON)</a></details>"
        )
    make = "" if has_last_week else (
        f'<form class="lab-form lab-inline" data-lab-form="report" data-week="{_esc(last_week.isoformat())}">'
        f'<button type="submit" class="primary">先週({_esc(_md(last_week.isoformat()))}から)の速報をつくる</button>'
        '<p class="lab-error" role="alert" hidden></p></form>'
    )
    listing = "".join(items) or '<p class="meta">まだ速報がありません。月曜日の朝に、先週の分が自動でできます。</p>'
    return (
        '<section class="lab-section" id="lab-reports"><h2>📰 研究速報</h2>'
        f"{make}{listing}</section>"
    )


def render_past_questions(questions: list[dict[str, Any]]) -> str:
    closed = [q for q in questions if q["status"] == "closed"]
    if not closed:
        return ""
    items = "".join(
        f"<li>{_esc(_md(q['asked_on']))} 「{_esc(q['question'])}」"
        f"({_esc(lab_service.ASKED_BY_LABELS.get(q['asked_by'], q['asked_by']))})</li>"
        for q in closed
    )
    return f'<section class="lab-section"><h2>📚 これまでの問い</h2><ul class="lab-list">{items}</ul></section>'


def render_lab_body(
    *,
    question: dict[str, Any] | None,
    experiments: list[dict[str, Any]],
    this_week_days: list[dict[str, Any]],
    reports: list[dict[str, Any]],
    questions: list[dict[str, Any]],
    last_week: date,
    has_last_week: bool,
    api_base: str = "/api/lab",
) -> str:
    rules = "".join(f"<li>{_esc(rule)}</li>" for rule in LAB_RULES)
    return (
        f'<div class="lab-page" data-api="{_esc(api_base)}">'
        "<h1>🔬 わが家の研究所</h1>"
        '<p class="meta">家を実験場にして、家族で毎週「問い → 実験 → 速報」をまわします。</p>'
        f'<details class="lab-rules"><summary>研究所の決まり</summary><ul>{rules}</ul></details>'
        f"{render_question_section(question)}"
        f"{render_experiment_section(question, experiments)}"
        f"{render_week_table(this_week_days, title='今週の家の記録')}"
        f"{render_reports_section(reports, last_week=last_week, has_last_week=has_last_week, api_base=api_base)}"
        f"{render_past_questions(questions)}"
        "</div>"
    )
