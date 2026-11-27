import json
from types import SimpleNamespace

from scp.advisor.engine import advise
from scp.advisor.explainer import LLMExplainer, TemplateExplainer, is_grounded
from scp.config import policy, products
from scp.schemas import AdvisorRequest


def req(**kw):
    base = dict(purpose="inventory", requested_amount=5_000_000, term_months=24, avg_monthly_revenue=3_000_000,
                avg_monthly_expenses=2_100_000, existing_monthly_debt_payments=100_000, months_in_business=30,
                expected_extra_monthly_profit=300_000)
    base.update(kw)
    return AdvisorRequest(**base)


def test_comfortable_request_is_green_with_recommendation():
    r = advise(req(), policy(), products())
    assert r["level"] == "green"
    assert any(p["recommended"] for p in r["products"])
    assert r["payback_months"] == 5_000_000 / 300_000


def test_oversized_request_is_red_and_safe_amount_is_smaller():
    r = advise(req(requested_amount=40_000_000,
               term_months=12), policy(), products())
    assert r["level"] == "red"
    assert r["safe_amount"] < 40_000_000
    assert any("Безопасная сумма" in m for m in r["messages"])


def test_payback_longer_than_term_warns():
    r = advise(req(requested_amount=3_000_000, term_months=6,
               expected_extra_monthly_profit=100_000), policy(), products())
    assert any("кассовый разрыв" in m for m in r["messages"])
    assert r["level"] != "green"


def test_state_program_requires_equipment_and_collateral():
    r = advise(req(purpose="inventory"), policy(), products())
    sp = next(p for p in r["products"] if p["id"] == "state_program")
    assert not sp["eligible"]
    r2 = advise(req(purpose="equipment", has_collateral=True,
                collateral_value=6_000_000, term_months=36), policy(), products())
    sp2 = next(p for p in r2["products"] if p["id"] == "state_program")
    assert sp2["eligible"]


def test_young_business_not_eligible_for_line():
    r = advise(req(months_in_business=7), policy(), products())
    line = next(p for p in r["products"] if p["id"] == "credit_line")
    assert not line["eligible"] and any(
        "стаж" in x for x in line["not_eligible_reasons"])


def test_at_most_one_recommended_and_eligible_first():
    r = advise(req(), policy(), products())
    assert sum(p["recommended"] for p in r["products"]) <= 1
    flags = [p["eligible"] for p in r["products"]]
    assert flags == sorted(flags, reverse=True)


def test_no_existing_debt_and_no_forecast():
    r = advise(req(existing_monthly_debt_payments=0,
               expected_extra_monthly_profit=0), policy(), products())
    assert r["payback_months"] is None


def test_template_explainer_mentions_numbers_from_result():
    r = advise(req(), policy(), products())
    text = TemplateExplainer().explain(r)
    assert "Ежемесячный платёж" in text and "Подходящий вариант" in text


def test_grounding_accepts_known_numbers_and_rejects_invented_ones():
    facts = {"payment_monthly": 281_240.3, "share": 0.094}
    assert is_grounded("Платёж около 281 240 ₸, это 9% выручки.", facts)
    assert not is_grounded("Платёж около 555 555 ₸.", facts)


class FakeClient:
    def __init__(self, text=None, boom=False):
        self.text, self.boom = text, boom
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        if self.boom:
            raise RuntimeError("provider down")
        assert kwargs["system"] and json.loads(
            kwargs["messages"][0]["content"])
        return SimpleNamespace(content=[SimpleNamespace(text=self.text)])


def test_llm_explainer_uses_grounded_text():
    r = advise(req(), policy(), products())
    good = f"Платёж составит {round(r['payment_monthly']):,} ₸ в месяц.".replace(
        ",", " ")
    assert LLMExplainer(FakeClient(good), "m").explain(r) == good


def test_llm_explainer_falls_back_on_invented_numbers():
    r = advise(req(), policy(), products())
    out = LLMExplainer(FakeClient(
        "Вы заработаете 99 999 999 ₸ уже в первый месяц."), "m").explain(r)
    assert out == TemplateExplainer().explain(r)


def test_llm_explainer_falls_back_on_provider_error():
    r = advise(req(), policy(), products())
    assert LLMExplainer(FakeClient(boom=True), "m").explain(
        r) == TemplateExplainer().explain(r)
