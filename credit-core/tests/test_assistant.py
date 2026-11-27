from types import SimpleNamespace

from scp.assistant import extract_profile, handle_message, missing_fields


def test_extracts_profile_from_natural_language():
    profile = extract_profile(
        "Нужно 15 млн на оборудование на 36 месяцев. Выручка 8 млн в месяц, расходы 5 млн, бизнесу 4 года.",
        {},
    )
    assert profile["purpose"] == "equipment"
    assert profile["requested_amount"] == 15_000_000
    assert profile["term_months"] == 36
    assert profile["avg_monthly_revenue"] == 8_000_000
    assert profile["avg_monthly_expenses"] == 5_000_000
    assert profile["months_in_business"] == 48


def test_missing_fields_are_asked_one_at_a_time():
    assert missing_fields({"purpose": "equipment"})[0] == "requested_amount"


def test_assistant_uses_tools_after_profile_is_complete():
    conversation = SimpleNamespace(profile={}, messages=[], last_advice=None)
    response = handle_message(
        "Нужно 5 млн на закупку товара на 24 месяца, выручка 3 млн, расходы 2 млн, стаж бизнеса 30 мес.",
        conversation,
    )
    assert response["advice"] is not None
    assert "calculate_payment" in response["tools_used"]
    assert conversation.last_advice is not None


def test_amount_with_space_separated_thousands():
    profile = extract_profile("Нужно 15 000 000 на товар", {})
    assert profile["requested_amount"] == 15_000_000


def test_months_are_not_mistaken_for_amount():
    profile = extract_profile("хочу кредит 12 месяцев", {})
    assert "requested_amount" not in profile
    assert profile["term_months"] == 12


def test_tiny_bare_number_is_not_an_amount():
    assert "requested_amount" not in extract_profile("нужно 5 на товар", {})
