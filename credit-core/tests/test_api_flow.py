from conftest import make_payload

GREY = dict(bin_iin="555456789012", months_in_business=8, sector="food", avg_monthly_revenue=3_000_000,
            avg_monthly_expenses=2_300_000, existing_monthly_debt_payments=450_000, requested_amount=8_000_000)
RISKY = dict(bin_iin="777456789012", months_in_business=12, sector="construction", avg_monthly_revenue=3_000_000,
             avg_monthly_expenses=2_500_000, existing_monthly_debt_payments=700_000, requested_amount=20_000_000,
             term_months=12)


def statuses(view):
    return [e["to_status"] for e in view["timeline"] if e["to_status"]]


def test_happy_path_auto_approve_accept_and_disburse(client, run_application):
    v = run_application(make_payload(), "healthy.csv")
    assert v["status"] == "OFFER_READY"
    assert statuses(v) == ["SUBMITTED", "VALIDATION",
                           "ENRICHMENT", "SCORING", "OFFER_READY"]
    assert v["offer"]["amount"] == 3_000_000 and not v["offer"]["reduced"]
    assert "scoring" not in v and "audit" not in v, "клиент не должен видеть внутренности модели"

    r = client.post(f"/api/applications/{v['id']}/accept")
    assert r.status_code == 200
    final = client.get(f"/api/applications/{v['id']}").json()
    assert final["status"] == "DISBURSED"
    assert statuses(final)[-2:] == ["ACCEPTED", "DISBURSED"]
    assert all(s["state"] == "done" for s in final["progress"])


def test_incomplete_application_returns_to_client_then_continues(client, run_application):
    bad = make_payload()
    bad.pop("company_name")
    bad["consent_bureau"] = False
    v = run_application(bad)
    assert v["status"] == "INFO_REQUIRED"
    assert {i["field"] for i in v["issues"]} == {
        "company_name", "consent_bureau"}
    assert all(i["label"] and i["message"] for i in v["issues"])

    r = client.put(f"/api/applications/{v['id']}", json={"payload": {
                   "company_name": "ТОО Бета", "consent_bureau": True}})
    assert r.status_code == 200
    assert client.post(
        f"/api/applications/{v['id']}/submit").status_code == 200
    final = client.get(f"/api/applications/{v['id']}").json()
    assert final["status"] == "OFFER_READY" and final["issues"] == []


def test_auto_decline_explains_reasons_and_human_review_flow(client, analyst, run_application):
    v = run_application(make_payload(**RISKY), "volatile.csv")
    assert v["status"] == "DECLINED"
    assert v["decline_reasons"] and all(
        r["title"] for r in v["decline_reasons"])
    assert v["can_request_review"] is True and v["offer"] is None

    r = client.post(f"/api/applications/{v['id']}/request-review")
    assert r.status_code == 200 and r.json()["status"] == "MANUAL_REVIEW"
    assert client.post(
        f"/api/applications/{v['id']}/request-review").status_code == 409

    assert v["id"] in [a["id"]
                       for a in analyst.get("/api/analyst/queue").json()]
    short = analyst.post(
        f"/api/applications/{v['id']}/review", json={"decision": "approve", "comment": "ok"})
    assert short.status_code == 409, "комментарий обязателен"

    ok = analyst.post(f"/api/applications/{v['id']}/review", json={
        "decision": "approve", "amount": 5_000_000, "comment": "Выручка подтверждена договорами и выпиской другого банка"})
    assert ok.status_code == 200
    final = client.get(f"/api/applications/{v['id']}").json()
    assert final["status"] == "OFFER_READY" and final["offer"]["amount"] == 5_000_000 and final["offer"]["reduced"]
    audit = ok.json()["audit"]
    assert any(e["type"] == "analyst_decision" and e["actor"].startswith(
        "analyst:") for e in audit)
    assert any(e["actor"] == "client" and "пересмотр" in e["message"]
               for e in audit)


def test_grey_zone_goes_to_analyst_with_explanations(client, analyst, run_application):
    v = run_application(make_payload(**GREY), "volatile.csv")
    assert v["status"] == "MANUAL_REVIEW" and v["offer"] is None
    view = analyst.get(f"/api/applications/{v['id']}").json()
    assert "PD_GREY_ZONE" in view["scoring"]["flags"]
    assert view["scoring"]["reasons"]["risk_up"], "аналитик должен видеть причины модели"
    assert view["offer_suggestion"]["amount"] > 0

    r = analyst.post(f"/api/applications/{v['id']}/review", json={"decision": "decline",
                     "comment": "Недостаточный стаж и высокая долговая нагрузка"})
    assert r.status_code == 200
    final = client.get(f"/api/applications/{v['id']}").json()
    assert final["status"] == "DECLINED"
    assert "Недостаточный стаж" in final["decline_reasons"][0]["title"]
    assert final["can_request_review"] is False, "решение уже принял человек"


def test_credit_history_knockout_and_eligibility(run_application):
    assert run_application(make_payload(bin_iin="999456789012"), "healthy.csv")[
        "status"] == "DECLINED"
    young = run_application(make_payload(months_in_business=3), "healthy.csv")
    assert young["status"] == "DECLINED" and "6 мес" in young["decline_reasons"][0]["title"]


def test_missing_statement_big_ticket_reviewed_small_ticket_automatic(run_application):
    assert run_application(make_payload(requested_amount=2_000_000))[
        "status"] == "OFFER_READY"
    assert run_application(make_payload(requested_amount=6_000_000))[
        "status"] == "MANUAL_REVIEW"


def test_income_mismatch_routes_to_human(analyst, run_application):
    v = run_application(make_payload(
        avg_monthly_revenue=9_000_000, avg_monthly_expenses=5_000_000), "healthy.csv")
    assert v["status"] == "MANUAL_REVIEW"
    assert "INCOME_MISMATCH" in analyst.get(
        f"/api/applications/{v['id']}").json()["scoring"]["flags"]


def test_tax_arrears_routes_to_human(run_application):
    assert run_application(make_payload(bin_iin="888456789012"), "healthy.csv")[
        "status"] == "MANUAL_REVIEW"


def test_cannot_edit_or_upload_after_submit_and_bad_statement_rejected(client, run_application):
    v = run_application(make_payload(), "healthy.csv")
    assert client.put(
        f"/api/applications/{v['id']}", json={"payload": {"term_months": 12}}).status_code == 409
    up = client.post(f"/api/applications/{v['id']}/statement",
                     files={"file": ("s.csv", b"a,b\n1,2", "text/csv")})
    assert up.status_code == 409
    draft = client.post("/api/applications", json={"payload": {}}).json()
    bad = client.post(f"/api/applications/{draft['id']}/statement", files={
                      "file": ("s.csv", b"a,b\n1,2", "text/csv")})
    assert bad.status_code == 422


def test_withdraw_and_cannot_accept_without_offer(client):
    d = client.post("/api/applications",
                    json={"payload": make_payload()}).json()
    assert client.post(
        f"/api/applications/{d['id']}/accept").status_code == 409
    assert client.post(
        f"/api/applications/{d['id']}/withdraw").json()["status"] == "WITHDRAWN"
    assert client.post(
        f"/api/applications/{d['id']}/submit").status_code == 409


def test_unknown_payload_keys_are_dropped(client):
    d = client.post("/api/applications",
                    json={"payload": {"company_name": "X1", "is_admin": True, "pd": 0.0}}).json()
    assert set(d["payload"]) == {"company_name"}


def test_access_control(client, other_client, analyst, asgi_app):
    from fastapi.testclient import TestClient
    mine = client.post("/api/applications",
                       json={"payload": make_payload()}).json()
    assert other_client.get(
        f"/api/applications/{mine['id']}").status_code == 404
    assert mine["id"] not in [a["id"]
                              for a in other_client.get("/api/applications").json()]
    assert client.get("/api/analyst/queue").status_code == 403
    assert client.post(f"/api/applications/{mine['id']}/review", json={
                       "decision": "approve", "comment": "x" * 20}).status_code == 403
    assert analyst.post("/api/applications",
                        json={"payload": {}}).status_code == 403
    assert analyst.get(f"/api/applications/{mine['id']}").status_code == 200
    anon = TestClient(asgi_app)
    assert anon.get("/api/applications").status_code == 401
    assert anon.post("/api/advisor", json={}).status_code == 401


def test_audit_log_is_append_only_and_ordered(analyst, run_application):
    v = run_application(make_payload(**GREY), "volatile.csv")
    audit = analyst.get(f"/api/applications/{v['id']}").json()["audit"]
    assert [e["ts"] for e in audit] == sorted(e["ts"] for e in audit)
    assert audit[0]["type"] == "created"
    scoring_event = next(e for e in audit if e["to"] == "MANUAL_REVIEW")
    assert {"pd", "model", "policy", "rules"} <= set(scoring_event["data"])


def test_status_events_are_published(client, run_application):
    from scp import events
    seen = []
    events.subscribe(seen.append)
    try:
        v = run_application(make_payload(), "healthy.csv")
    finally:
        events.clear_subscribers()
    mine = [e for e in seen if e["application_id"] == v["id"]]
    assert [e["to"] for e in mine] == ["SUBMITTED",
                                       "VALIDATION", "ENRICHMENT", "SCORING", "OFFER_READY"]


def test_broken_subscriber_does_not_break_pipeline(run_application):
    from scp import events

    def boom(_):
        raise RuntimeError("down")
    events.subscribe(boom)
    try:
        assert run_application(make_payload(), "healthy.csv")[
            "status"] == "OFFER_READY"
    finally:
        events.clear_subscribers()


def test_advisor_endpoint(client):
    r = client.post("/api/advisor", json={"purpose": "inventory", "requested_amount": 5_000_000, "term_months": 24,
                                          "avg_monthly_revenue": 3_000_000, "avg_monthly_expenses": 2_100_000,
                                          "months_in_business": 30})
    assert r.status_code == 200
    body = r.json()
    assert body["level"] in (
        "green", "yellow", "red") and body["explanation"] and body["products"]


def test_advisor_validation_errors_are_422(client):
    assert client.post(
        "/api/advisor", json={"purpose": "casino", "requested_amount": -5}).status_code == 422


def test_config_and_model_endpoints(client):
    cfg = client.get("/api/config").json()
    assert "inventory" in cfg["purposes"] and cfg["decision"]["approve_pd_max"] < cfg["decision"]["decline_pd_min"]
    model = client.get("/api/model").json()
    assert model["metrics"]["auc"] > 0.7 and "SYNTHETIC" in model["metrics"]["note"]
