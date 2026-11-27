def test_assistant_persists_context_and_creates_draft_only_after_confirmation(client):
    response = client.post("/api/assistant/chat", json={
        "message": "Нужно 5 млн на закупку товара на 24 месяца, выручка 3 млн, расходы 2 млн, стаж бизнеса 30 мес."
    })
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["advice"] is not None
    assert {"calculate_payment", "stress_test", "rank_products"} <= set(data["tools_used"])

    saved = client.get("/api/assistant/session").json()
    assert len(saved["messages"]) == 2
    assert saved["profile"]["requested_amount"] == 5_000_000

    draft = client.post("/api/assistant/create-draft", json={
        "confirmed": True,
        "company_name": "ТОО Демонстрация",
        "bin_iin": "123456789012",
        "legal_form": "TOO",
        "sector": "retail",
        "tax_regime": "simplified",
        "owner_age": 34,
        "consent_data_processing": True,
        "consent_bureau": True,
    })
    assert draft.status_code == 201, draft.text
    assert draft.json()["status"] == "DRAFT"


def test_assistant_cannot_create_draft_without_confirmation(client):
    response = client.post("/api/assistant/create-draft", json={
        "confirmed": False,
        "company_name": "ТОО Демонстрация",
        "bin_iin": "123456789012",
        "legal_form": "TOO",
        "sector": "retail",
        "tax_regime": "simplified",
        "owner_age": 34,
        "consent_data_processing": True,
        "consent_bureau": True,
    })
    assert response.status_code == 400
