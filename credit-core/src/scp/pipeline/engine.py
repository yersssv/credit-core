import time
from datetime import timedelta

from sqlmodel import Session

from scp import events
from scp.adapters import get_adapters
from scp.config import policy, settings
from scp.db import Application, ApplicationEvent, engine, utcnow
from scp.pipeline import policy as rules
from scp.pipeline.states import IllegalTransition, Status, check_transition
from scp.schemas import ApplicationData, validation_issues
from scp.scoring.features import build_features
from scp.scoring.model import get_model
from scp.scoring.reasons import explain


class BusinessError(Exception):
    pass


def record(session, app, event_type, message, actor="system", from_status=None, to_status=None, data=None):
    session.add(ApplicationEvent(
        application_id=app.id, type=event_type, from_status=from_status, to_status=to_status,
        actor=actor, message=message, data=data or {},
    ))


def transition(session, app, new_status, actor, message, data=None):
    old_status = Status(app.status)
    check_transition(old_status, new_status)
    app.status = new_status.value
    app.updated_at = utcnow()
    session.add(app)
    record(session, app, "status_changed", message, actor, old_status.value, new_status.value, data)
    session.commit()
    session.refresh(app)
    events.publish({
        "type": "status_changed", "application_id": app.id, "from": old_status.value, "to": new_status.value,
        "actor": actor, "message": message, "ts": utcnow().isoformat(),
    })


def pause():
    if settings.step_delay > 0:
        time.sleep(settings.step_delay)


def offer_expiry(cfg):
    return (utcnow() + timedelta(days=cfg["offer"]["valid_days"])).date().isoformat()


def submit(session, app):
    if Status(app.status) not in (Status.DRAFT, Status.INFO_REQUIRED):
        raise BusinessError("Отправить можно только черновик или заявку, ожидающую уточнений")
    transition(session, app, Status.SUBMITTED, "client", "Клиент отправил заявку")


def withdraw(session, app):
    try:
        transition(session, app, Status.WITHDRAWN, "client", "Заявка отозвана")
    except IllegalTransition as exc:
        raise BusinessError("На этом этапе заявку отозвать нельзя") from exc


def accept_offer(session, app):
    if Status(app.status) != Status.OFFER_READY:
        raise BusinessError("Принять можно только готовое предложение")
    valid_until = (app.decision or {}).get("offer", {}).get("valid_until")
    if valid_until and valid_until < utcnow().date().isoformat():
        raise BusinessError("Срок действия предложения истёк")
    transition(session, app, Status.ACCEPTED, "client", "Клиент принял предложение")


def request_human_review(session, app):
    decision = app.decision or {}
    if Status(app.status) != Status.DECLINED:
        raise BusinessError("Пересмотр можно запросить только после отказа")
    if decision.get("review_requested"):
        raise BusinessError("Пересмотр уже запрашивался по этой заявке")
    app.decision = {**decision, "review_requested": True}
    transition(session, app, Status.MANUAL_REVIEW, "client",
               "Клиент запросил пересмотр решения специалистом (человек в контуре)")


def analyst_decide(session, app, analyst, decision, comment, amount=None, rate=None):
    if Status(app.status) != Status.MANUAL_REVIEW:
        raise BusinessError("Заявка не находится на проверке специалистом")
    comment = (comment or "").strip()
    if len(comment) < 10:
        raise BusinessError("Комментарий обязателен (не короче 10 символов): он попадает в журнал и к клиенту")

    cfg = policy()
    actor = f"analyst:{analyst}"
    base = {"review_requested": True, "decided_by": actor, "comment": comment}

    if decision == "decline":
        reasons = [{"title": comment, "advice": "Вы можете подать новую заявку с обновлёнными данными."}]
        app.decision = {**base, "outcome": "decline", "offer": None, "reasons": reasons}
        record(session, app, "analyst_decision", f"Аналитик отклонил заявку: {comment}", actor,
               data={"decision": "decline"})
        transition(session, app, Status.DECLINED, actor, "Решение специалиста: отказ")
        return

    if decision != "approve":
        raise BusinessError("Решение должно быть approve или decline")

    requested = float(app.payload["requested_amount"])
    pd = (app.scoring or {}).get("pd", 0.1)
    final_amount = min(float(amount) if amount else requested, requested)
    final_rate = float(rate) if rate else rules.rate_for_pd(pd, cfg)
    if final_rate > cfg["pricing"]["max_annual_rate"]:
        raise BusinessError("Ставка превышает допустимый максимум политики")

    offer = rules.build_offer(final_amount, int(app.payload["term_months"]), final_rate, requested)
    offer["valid_until"] = offer_expiry(cfg)
    app.decision = {**base, "outcome": "approve", "offer": offer, "reasons": []}
    record(session, app, "analyst_decision", f"Аналитик одобрил заявку: {comment}", actor,
           data={"decision": "approve", "amount": offer["amount"], "rate": final_rate})
    transition(session, app, Status.OFFER_READY, actor, "Решение специалиста: предложение сформировано")


def validate_step(session, app):
    transition(session, app, Status.VALIDATION, "system", "Проверяем полноту и корректность данных")
    pause()
    app.issues = validation_issues(app.payload)
    session.add(app)
    session.commit()
    if app.issues:
        transition(session, app, Status.INFO_REQUIRED, "system", f"Нужны уточнения: {len(app.issues)} поле(й)",
                   {"fields": [issue["field"] for issue in app.issues]})
    else:
        transition(session, app, Status.ENRICHMENT, "system", "Данные полные и корректные")


def enrich_step(session, app):
    pause()
    adapters = get_adapters()
    bin_iin = app.payload["bin_iin"]
    bureau = adapters.bureau.fetch(bin_iin)
    tax = adapters.tax.fetch(bin_iin)
    app.enrichment = {"bureau": bureau, "tax": tax}
    session.add(app)
    record(session, app, "enrichment", "Получены данные кредитного бюро и налоговой службы", "system",
           data={"bureau_source": bureau.get("source"), "tax_source": tax.get("source")})
    session.commit()
    transition(session, app, Status.SCORING, "system", "Данные получены, оцениваем риск")


def find_flags(data, statement, tax, cfg):
    flags = []
    if statement is None:
        flags.append("NO_STATEMENT")
    else:
        declared = float(data["avg_monthly_revenue"])
        gap = abs(statement["avg_monthly_inflow"] - declared) / declared
        if gap > cfg["decision"]["consistency_tolerance"]:
            flags.append("INCOME_MISMATCH")
    if tax.get("tax_arrears"):
        flags.append("TAX_ARREARS")
    return flags


def score_step(session, app):
    pause()
    cfg = policy()
    data = ApplicationData.model_validate(app.payload).model_dump()
    bureau = app.enrichment.get("bureau", {})
    tax = app.enrichment.get("tax", {})

    features = build_features(data, bureau, app.statement, cfg)
    prediction = get_model().predict(features)
    reasons = explain(prediction.contributions, features)
    flags = find_flags(data, app.statement, tax, cfg)
    decision = rules.decide(data, features, prediction.pd, flags, reasons["risk_up"], cfg)

    app.scoring = {
        "pd": round(prediction.pd, 5),
        "model_version": prediction.model_version,
        "policy_version": cfg["version"],
        "features": {k: round(v, 4) for k, v in features.items()},
        "contributions": {k: round(v, 4) for k, v in prediction.contributions.items()},
        "reasons": reasons,
        "flags": decision.flags,
        "capacity": decision.capacity,
        "rule_trace": decision.rule_trace,
    }
    offer = decision.offer
    if offer is not None:
        offer = {**offer, "valid_until": offer_expiry(cfg)}
    app.decision = {
        "outcome": decision.outcome,
        "offer": offer,
        "reasons": decision.reasons,
        "decided_by": "system",
        "comment": None,
        "review_requested": bool((app.decision or {}).get("review_requested")),
    }
    session.add(app)
    session.commit()

    trace = {"pd": round(prediction.pd, 4), "model": prediction.model_version,
             "policy": cfg["version"], "rules": decision.rule_trace}
    if decision.outcome == "approve":
        transition(session, app, Status.OFFER_READY, "system", "Автоматическое решение: предложение сформировано", trace)
    elif decision.outcome == "decline":
        transition(session, app, Status.DECLINED, "system", "Автоматическое решение: отказ (причины доступны клиенту)", trace)
    else:
        why = "; ".join(rules.FLAG_TEXT.get(f, f) for f in decision.flags) or "требуется экспертная оценка"
        transition(session, app, Status.MANUAL_REVIEW, "system", f"Передано специалисту: {why}", trace)


def disburse_step(session, app):
    pause()
    transition(session, app, Status.DISBURSED, "system", "Средства зачислены на счёт (симуляция выдачи)")


def run_automated(app_id):
    with Session(engine) as session:
        app = session.get(Application, app_id)
        if app is None:
            return
        if app.status == Status.SUBMITTED.value:
            validate_step(session, app)
        if app.status == Status.ENRICHMENT.value:
            enrich_step(session, app)
        if app.status == Status.SCORING.value:
            score_step(session, app)
        if app.status == Status.ACCEPTED.value:
            disburse_step(session, app)
