# MY_HOME_SYSTEM/routers/lab_router.py
"""わが家の研究所の画面と記録のAPI。

- `GET {DASHBOARD_BASE_PATH}/lab`: 研究所の画面(今週の問い・実験・今週の家の記録・研究速報)。
- `POST /api/lab/questions`: 今週の問いを出す。`POST /api/lab/questions/{id}/close`: 問いを終わりにする。
- `POST /api/lab/experiments`: 実験(仮説とやり方)をはじめる。`POST /api/lab/experiments/{id}/result`: 結果を書く。
- `POST /api/lab/reports`: 先週(または `week`)の速報の下書きを作る。
- `GET /api/lab/weekly-summary?week=YYYY-MM-DD`: 速報の材料(日ごとの集計のJSON)。
- `POST /api/lab/measurements`: 研究所が自分で測った値を足す(空の写真の明るさなど。将来の計測器用)。

ロジックは `services/lab_service.py`。家の既存の記録(室温・電気・天気)は読むだけ。
"""
from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

import config
from services import dashboard_page_service, lab_page_service, lab_service

router = APIRouter()

_API = "/api/lab"


class QuestionIn(BaseModel):
    question: str = Field(..., max_length=lab_service.QUESTION_MAX_LEN)
    asked_by: str = Field(..., max_length=20)


class ExperimentIn(BaseModel):
    question_id: int
    hypothesis: str = Field(..., max_length=lab_service.TEXT_MAX_LEN)
    method: str = Field(..., max_length=lab_service.TEXT_MAX_LEN)
    analysis: str | None = Field(None, max_length=40)


class ResultIn(BaseModel):
    result: str = Field(..., max_length=lab_service.TEXT_MAX_LEN)
    outcome: str = Field(..., max_length=20)


class ReportIn(BaseModel):
    week: str | None = Field(None, max_length=10)
    overwrite: bool = False


class WrittenReportIn(BaseModel):
    week: str = Field(..., max_length=10)
    title: str = Field(..., max_length=lab_service.QUESTION_MAX_LEN)
    body: str = Field(..., max_length=10000)
    source: str = Field(..., max_length=20)


class MeasurementIn(BaseModel):
    kind: str = Field(..., max_length=40)
    value: float
    unit: str | None = Field(None, max_length=20)
    note: str | None = Field(None, max_length=lab_service.TEXT_MAX_LEN)
    measured_at: str | None = Field(None, max_length=40)


def _bad_request(exc: Exception) -> HTTPException:
    return HTTPException(status_code=400, detail=str(exc))


def _week_or_400(value: str | None):
    if value is None:
        return None
    week = lab_service.parse_week_start(value)
    if week is None:
        raise HTTPException(status_code=400, detail="週は YYYY-MM-DD で書いてください")
    return week


@router.get(f"{config.DASHBOARD_BASE_PATH}/lab", include_in_schema=False)
def lab_page() -> HTMLResponse:
    today = lab_service.today_jst()
    last_week = lab_service.last_completed_week_start(today)
    question = lab_service.current_question()
    experiments = lab_service.list_experiments(question["id"]) if question else []
    days = lab_service.this_week_rows(today)
    body = lab_page_service.render_lab_body(
        question=question,
        experiments=experiments,
        this_week_days=days,
        reports=lab_service.list_reports(),
        questions=lab_service.list_questions(),
        last_week=last_week,
        has_last_week=lab_service.get_report(last_week) is not None,
        api_base=_API,
    )
    return HTMLResponse(
        dashboard_page_service.render_lab_page(body, dashboard_path=f"{config.DASHBOARD_BASE_PATH}/"),
        headers={"Cache-Control": "no-cache"},
    )


@router.post(f"{_API}/questions", tags=["lab"])
def add_question(body: QuestionIn) -> dict:
    try:
        return {"id": lab_service.add_question(body.question, body.asked_by)}
    except ValueError as exc:
        raise _bad_request(exc) from exc


@router.post(f"{_API}/questions/{{question_id}}/close", tags=["lab"])
def close_question(question_id: int) -> dict:
    if not lab_service.set_question_status(question_id, "closed"):
        raise HTTPException(status_code=404, detail="その問いはありません")
    return {"ok": True}


@router.post(f"{_API}/experiments", tags=["lab"])
def add_experiment(body: ExperimentIn) -> dict:
    try:
        return {"id": lab_service.add_experiment(body.question_id, body.hypothesis, body.method, body.analysis or None)}
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise _bad_request(exc) from exc


@router.post(f"{_API}/experiments/{{experiment_id}}/result", tags=["lab"])
def record_result(experiment_id: int, body: ResultIn) -> dict:
    try:
        found = lab_service.record_result(experiment_id, body.result, body.outcome)
    except ValueError as exc:
        raise _bad_request(exc) from exc
    if not found:
        raise HTTPException(status_code=404, detail="その実験はありません")
    return {"ok": True}


@router.post(f"{_API}/reports", tags=["lab"])
def make_report(body: ReportIn) -> dict:
    try:
        report = lab_service.generate_weekly_report(_week_or_400(body.week), overwrite=body.overwrite)
    except ValueError as exc:
        raise _bad_request(exc) from exc
    return {"week_start": report["week_start"], "title": report["title"], "body": report["body"]}


@router.post(f"{_API}/reports/written", tags=["lab"])
def save_written_report(body: WrittenReportIn) -> dict:
    """Claude や家族が書き直した速報を保存する(自動の下書きとは別に残る)。"""
    week = _week_or_400(body.week)
    assert week is not None
    try:
        report = lab_service.save_written_report(week, body.title, body.body, body.source)
    except ValueError as exc:
        raise _bad_request(exc) from exc
    return {"week_start": report["week_start"], "title": report["title"], "source": report["source"]}


@router.get(f"{_API}/weekly-summary", tags=["lab"])
def weekly_summary(week: str | None = None) -> dict:
    target = _week_or_400(week) or lab_service.last_completed_week_start()
    return lab_service.build_weekly_summary(target)


@router.post(f"{_API}/measurements", tags=["lab"])
def add_measurement(body: MeasurementIn) -> dict:
    try:
        return {"id": lab_service.add_measurement(
            body.kind, body.value, unit=body.unit, note=body.note, measured_at=body.measured_at,
        )}
    except ValueError as exc:
        raise _bad_request(exc) from exc
