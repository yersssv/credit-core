from typing import Any, Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from scp.advisor.engine import advise
from scp.assistant import handle_message
from scp.advisor.explainer import get_explainer
from scp.api.deps import current_user, require_analyst, require_client
from scp.api.views import application_view, list_item
from scp.cashflow import StatementError, parse_statement
from scp.config import policy, products
from scp.db import Application, ApplicationEvent, AssistantConversation, get_session, utcnow
from scp.pipeline import engine as pipeline
from scp.pipeline.engine import BusinessError
from scp.pipeline.states import IllegalTransition, Status
from scp.schemas import PURPOSE_LABELS, SECTOR_LABELS, AdvisorRequest, ApplicationData

router = APIRouter(prefix="/api")

EDITABLE_STATUSES = {Status.DRAFT.value, Status.INFO_REQUIRED.value}
ALLOWED_FIELDS = set(ApplicationData.model_fields)
MAX_STATEMENT_SIZE = 5 * 1024 * 1024


def get_app_or_404(session, app_id, user):
    app = session.get(Application, app_id)
    if app is None or (user["role"] == "client" and app.owner != user["user"]):
        raise HTTPException(status_code=404, detail="Заявка не найдена")
    return app


def load_events(session, app_id):
    query = select(ApplicationEvent).where(ApplicationEvent.application_id == app_id).order_by(ApplicationEvent.id)
    return list(session.exec(query))


def run_action(action, *args):
    try:
        return action(*args)
    except (BusinessError, IllegalTransition) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


def filter_payload(payload):
    return {k: v for k, v in payload.items() if k in ALLOWED_FIELDS and v not in (None, "")}


def client_view(session, app):
    return application_view(app, load_events(session, app.id), "client")


@router.get("/config")
def get_config(_=Depends(current_user)):
    cfg = policy()
    return {
        "purposes": PURPOSE_LABELS,
        "sectors": SECTOR_LABELS,
        "limits": cfg["eligibility"],
        "decision": cfg["decision"],
        "policy_version": cfg["version"],
    }


@router.get("/model")
def model_info(_=Depends(current_user)):
    from scp.scoring.model import get_model
    meta = get_model().meta
    keys = ("model_version", "trained_at", "features", "monotone_constraints", "metrics", "rows")
    return {key: meta[key] for key in keys}


@router.post("/advisor")
def advisor(req: AdvisorRequest, _=Depends(current_user)):
    result = advise(req, policy(), products())
    result["explanation"] = get_explainer().explain(result)
    return result


class DraftBody(BaseModel):
    payload: dict[str, Any] = Field(default_factory=dict)


@router.post("/applications", status_code=201)
def create_application(body: DraftBody, user=Depends(require_client), session: Session = Depends(get_session)):
    app = Application(owner=user["user"], payload=filter_payload(body.payload))
    session.add(app)
    session.commit()
    session.refresh(app)
    pipeline.record(session, app, "created", "Черновик заявки создан", "client")
    session.commit()
    return client_view(session, app)


@router.get("/applications")
def list_applications(user=Depends(current_user), session: Session = Depends(get_session)):
    query = select(Application).order_by(Application.updated_at.desc())
    if user["role"] == "client":
        query = query.where(Application.owner == user["user"])
    return [list_item(app) for app in session.exec(query)]


@router.get("/applications/{app_id}")
def get_application(app_id: str, user=Depends(current_user), session: Session = Depends(get_session)):
    app = get_app_or_404(session, app_id, user)
    return application_view(app, load_events(session, app.id), user["role"])


@router.put("/applications/{app_id}")
def update_application(app_id: str, body: DraftBody, user=Depends(require_client),
                       session: Session = Depends(get_session)):
    app = get_app_or_404(session, app_id, user)
    if app.status not in EDITABLE_STATUSES:
        raise HTTPException(status_code=409, detail="Заявку нельзя редактировать на этом этапе")
    app.payload = {**app.payload, **filter_payload(body.payload)}
    app.updated_at = utcnow()
    session.add(app)
    session.commit()
    session.refresh(app)
    return client_view(session, app)


@router.post("/applications/{app_id}/statement")
async def upload_statement(app_id: str, file: UploadFile = File(...), user=Depends(require_client),
                           session: Session = Depends(get_session)):
    app = get_app_or_404(session, app_id, user)
    if app.status not in EDITABLE_STATUSES:
        raise HTTPException(status_code=409, detail="Выписку нельзя загрузить на этом этапе")
    raw = await file.read()
    if len(raw) > MAX_STATEMENT_SIZE:
        raise HTTPException(status_code=413, detail="Файл больше 5 МБ")
    try:
        features = parse_statement(raw)
    except StatementError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    app.statement = features.to_dict()
    app.updated_at = utcnow()
    session.add(app)
    pipeline.record(session, app, "statement_uploaded", f"Загружена выписка за {features.months_covered} мес.", "client")
    session.commit()
    session.refresh(app)
    return client_view(session, app)


@router.post("/applications/{app_id}/submit")
def submit_application(app_id: str, background: BackgroundTasks, user=Depends(require_client),
                       session: Session = Depends(get_session)):
    app = get_app_or_404(session, app_id, user)
    run_action(pipeline.submit, session, app)
    background.add_task(pipeline.run_automated, app.id)
    return client_view(session, app)


@router.post("/applications/{app_id}/withdraw")
def withdraw_application(app_id: str, user=Depends(require_client), session: Session = Depends(get_session)):
    app = get_app_or_404(session, app_id, user)
    run_action(pipeline.withdraw, session, app)
    return client_view(session, app)


@router.post("/applications/{app_id}/accept")
def accept_offer(app_id: str, background: BackgroundTasks, user=Depends(require_client),
                 session: Session = Depends(get_session)):
    app = get_app_or_404(session, app_id, user)
    run_action(pipeline.accept_offer, session, app)
    background.add_task(pipeline.run_automated, app.id)
    return client_view(session, app)


@router.post("/applications/{app_id}/request-review")
def request_review(app_id: str, user=Depends(require_client), session: Session = Depends(get_session)):
    app = get_app_or_404(session, app_id, user)
    run_action(pipeline.request_human_review, session, app)
    return client_view(session, app)


class ReviewBody(BaseModel):
    decision: Literal["approve", "decline"]
    comment: str
    amount: Optional[float] = Field(default=None, gt=0)
    rate: Optional[float] = Field(default=None, gt=0, lt=1)


@router.get("/analyst/queue")
def analyst_queue(_=Depends(require_analyst), session: Session = Depends(get_session)):
    query = select(Application).where(Application.status == Status.MANUAL_REVIEW.value).order_by(Application.updated_at)
    return [list_item(app) for app in session.exec(query)]


@router.post("/applications/{app_id}/review")
def analyst_review(app_id: str, body: ReviewBody, user=Depends(require_analyst),
                   session: Session = Depends(get_session)):
    app = get_app_or_404(session, app_id, user)
    run_action(pipeline.analyst_decide, session, app, user["user"], body.decision, body.comment, body.amount, body.rate)
    return application_view(app, load_events(session, app.id), "analyst")


class AssistantMessage(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class AssistantDraftBody(BaseModel):
    confirmed: bool
    company_name: str = Field(min_length=2, max_length=200)
    bin_iin: str = Field(pattern=r"^\d{12}$")
    legal_form: Literal["IP", "TOO"]
    sector: str
    tax_regime: Literal["simplified", "general"]
    owner_age: int = Field(ge=18, le=100)
    consent_data_processing: bool
    consent_bureau: bool


@router.get("/assistant/session")
def assistant_session(user=Depends(require_client), session: Session = Depends(get_session)):
    conversation = session.get(AssistantConversation, user["user"])
    if conversation is None:
        return {"messages": [], "profile": {}, "last_advice": None}
    return {"messages": conversation.messages, "profile": conversation.profile,
            "last_advice": conversation.last_advice}


@router.post("/assistant/chat")
def assistant_chat(body: AssistantMessage, user=Depends(require_client),
                   session: Session = Depends(get_session)):
    conversation = session.get(AssistantConversation, user["user"])
    if conversation is None:
        conversation = AssistantConversation(owner=user["user"])
    result = handle_message(body.message.strip(), conversation)
    conversation.updated_at = utcnow()
    session.add(conversation)
    session.commit()
    return result


@router.post("/assistant/create-draft", status_code=201)
def assistant_create_draft(body: AssistantDraftBody, user=Depends(require_client),
                            session: Session = Depends(get_session)):
    if body.confirmed is not True:
        raise HTTPException(status_code=400, detail="Нужно отдельное подтверждение создания черновика")
    conversation = session.get(AssistantConversation, user["user"])
    if conversation is None or not conversation.last_advice:
        raise HTTPException(status_code=409, detail="Сначала завершите финансовую консультацию")
    profile = dict(conversation.profile or {})
    payload = {**profile, **body.model_dump(exclude={"confirmed"})}
    try:
        validated = ApplicationData.model_validate(payload)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    app = Application(owner=user["user"], payload=validated.model_dump())
    session.add(app)
    session.commit()
    session.refresh(app)
    pipeline.record(session, app, "created", "Черновик создан с помощью ИИ-помощника", "client")
    session.commit()
    return client_view(session, app)
