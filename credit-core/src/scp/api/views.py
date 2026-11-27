from scp.pipeline.states import LABELS, Status, progress

OFFER_VISIBLE = {Status.OFFER_READY, Status.ACCEPTED, Status.DISBURSED}


def iso(dt):
    return dt.isoformat(timespec="seconds") if dt else ""


def application_view(app, events, role):
    status = Status(app.status)
    label, waiting_on, hint = LABELS[status]
    decision = app.decision or {}

    view = {
        "id": app.id,
        "company": app.payload.get("company_name") or "Без названия",
        "status": status.value,
        "status_label": label,
        "waiting_on": waiting_on,
        "status_hint": hint,
        "progress": progress(status),
        "created_at": iso(app.created_at),
        "updated_at": iso(app.updated_at),
        "payload": app.payload,
        "issues": app.issues if status == Status.INFO_REQUIRED else [],
        "has_statement": app.statement is not None,
        "statement": app.statement,
        "offer": decision.get("offer") if status in OFFER_VISIBLE else None,
        "decline_reasons": decision.get("reasons", []) if status == Status.DECLINED else [],
        "can_request_review": status == Status.DECLINED and not decision.get("review_requested"),
        "timeline": [
            {"ts": iso(e.ts), "message": e.message, "actor": e.actor, "to_status": e.to_status}
            for e in events if e.type in ("status_changed", "analyst_decision")
        ],
    }

    if role == "analyst":
        view["scoring"] = app.scoring
        view["decision"] = decision
        view["enrichment"] = app.enrichment
        view["audit"] = [
            {"ts": iso(e.ts), "type": e.type, "actor": e.actor, "message": e.message,
             "from": e.from_status, "to": e.to_status, "data": e.data}
            for e in events
        ]
        if status == Status.MANUAL_REVIEW:
            view["offer_suggestion"] = decision.get("offer")
    return view


def list_item(app):
    label, waiting_on, _ = LABELS[Status(app.status)]
    scoring = app.scoring or {}
    return {
        "id": app.id,
        "company": app.payload.get("company_name") or "Без названия",
        "status": app.status,
        "status_label": label,
        "waiting_on": waiting_on,
        "amount": app.payload.get("requested_amount"),
        "term_months": app.payload.get("term_months"),
        "updated_at": iso(app.updated_at),
        "pd": scoring.get("pd"),
        "flags": scoring.get("flags", []),
    }
