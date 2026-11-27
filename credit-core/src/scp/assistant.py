import re

from scp.advisor.engine import advise
from scp.advisor.explainer import get_explainer
from scp.config import policy, products
from scp.schemas import AdvisorRequest

REQUIRED = ("purpose", "requested_amount", "term_months", "avg_monthly_revenue",
            "avg_monthly_expenses", "months_in_business")
PURPOSES = {
    "inventory": ("товар", "сырь", "закуп"),
    "equipment": ("оборуд", "расшир", "развити", "станок", "техник"),
    "working_capital": ("оборот", "кассов", "пополн"),
    "marketing": ("маркет", "реклам", "продвиж"),
    "refinance": ("рефинанс", "перекредит"),
}
NUM = (
    r"(\d{1,3}(?:[ \u00a0]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?)"
    r"(?!\s*(?:мес|год|лет|дн))\s*(млрд|миллиард\w*|млн|миллион\w*|тыс|тысяч\w*|k|m)?"
)
MIN_PLAUSIBLE_AMOUNT = 1000

def _amount(raw):
    m = re.search(NUM, raw.lower())
    if not m:
        return None
    value = float(re.sub(r"[ \u00a0]", "", m.group(1)).replace(",", "."))
    unit = (m.group(2) or "").lower()
    if unit.startswith(("млрд", "миллиард")):
        value *= 1_000_000_000
    elif unit.startswith(("млн", "миллион", "m")):
        value *= 1_000_000
    elif unit.startswith(("тыс", "тысяч", "k")):
        value *= 1_000
    return value

def _capture(text, patterns):
    for pattern in patterns:
        match = re.search(pattern + r"\s*(?:[:=—-]\s*)?" + NUM, text, re.I)
        if not match:
            continue
        value = _amount(match.group(1) + " " + (match.group(2) or ""))
        if value is not None and (match.group(2) or value >= MIN_PLAUSIBLE_AMOUNT):
            return value
    return None

def extract_profile(text, profile):
    t = text.lower().replace("\u00a0", " ")
    for key, words in PURPOSES.items():
        if any(w in t for w in words):
            profile["purpose"] = key
            break

    amount = _capture(t, [r"(?:нужно|нужны|хочу|запрос|сумма|кредит|финансировани[ея])"])
    if amount is not None:
        profile["requested_amount"] = amount
    revenue = _capture(t, [r"(?:выручка|оборот|доход)\s*(?:в месяц|ежемесячн\w*)?"])
    if revenue is not None:
        profile["avg_monthly_revenue"] = revenue
    expenses = _capture(t, [r"(?:расходы|затраты)\s*(?:в месяц|ежемесячн\w*)?"])
    if expenses is not None:
        profile["avg_monthly_expenses"] = expenses
    debt = _capture(t, [r"(?:платежи по долгам|действующ\w* кредит\w*|долгов\w* платеж\w*)"])
    if debt is not None:
        profile["existing_monthly_debt_payments"] = debt
    profit = _capture(t, [r"(?:дополнительн\w* прибыль|доп\.?\s*прибыль|ожидаем\w* прибыль)"])
    if profit is not None:
        profile["expected_extra_monthly_profit"] = profit

    term = re.search(r"(\d{1,3})\s*(?:мес(?:яц(?:ев|а)?)?|месяца)", t)
    if term and any(w in t for w in ("срок", "на ", "кредит", "месяц")):
        profile["term_months"] = int(term.group(1))
    tenure = re.search(r"(?:стаж(?: бизнеса)?|бизнесу|работает|работаем|работаю)\s*(\d{1,3})\s*(?:мес(?:яц(?:ев|а)?)?|месяц)", t)
    if tenure:
        profile["months_in_business"] = int(tenure.group(1))
    else:
        years = re.search(r"(?:бизнесу|работает|работаем|работаю|стаж(?: бизнеса)?)\s*(\d{1,2})\s*(?:год(?:а|ов)?|лет)", t)
        if years:
            profile["months_in_business"] = int(years.group(1)) * 12

    if any(w in t for w in ("есть залог", "залог имеется", "могу предоставить залог")):
        profile["has_collateral"] = True
        cv = _capture(t, [r"(?:залог|стоимость залога|оценка залога)"])
        if cv is not None:
            profile["collateral_value"] = cv
    if any(w in t for w in ("без залога", "залога нет", "нет залога")):
        profile.update(has_collateral=False, collateral_value=0)
    profile.setdefault("existing_monthly_debt_payments", 0)
    profile.setdefault("expected_extra_monthly_profit", 0)
    profile.setdefault("has_collateral", False)
    profile.setdefault("collateral_value", 0)
    return profile

def missing_fields(profile):
    return [key for key in REQUIRED if key not in profile]

QUESTIONS = {
    "purpose": "На что нужны деньги: закупка товара, оборудование, оборотные средства, маркетинг или рефинансирование?",
    "requested_amount": "Какую сумму хотите привлечь? Например: 15 млн ₸.",
    "term_months": "На какой срок рассматриваете финансирование? Укажите количество месяцев.",
    "avg_monthly_revenue": "Какая средняя выручка бизнеса за месяц?",
    "avg_monthly_expenses": "Сколько в среднем составляют ежемесячные расходы без платежей по кредитам?",
    "months_in_business": "Сколько месяцев работает бизнес?",
}

TOOLS_NOTE = "\n\nЯ использовал расчёт аннуитетного платежа, стресс-тест денежного потока и проверку соответствия продуктам."
RECOMMENDATION = "\nРекомендованный по текущим вводным продукт: {name}. Это предварительная рекомендация, не одобрение банка."
DRAFT_OFFER = (
    "\n\nМогу подготовить черновик заявки на основе этих данных. "
    "Он будет создан только после вашего отдельного подтверждения."
)


def handle_message(text, conversation):
    profile = dict(conversation.profile or {})
    conversation.last_advice = None
    extract_profile(text, profile)
    conversation.profile = profile
    messages = list(conversation.messages or [])
    messages.append({"role": "user", "content": text})
    missing = missing_fields(profile)
    if missing:
        answer = QUESTIONS[missing[0]]
        if len(missing) < len(REQUIRED):
            answer = "Записал данные. " + answer
        result = {"reply": answer, "profile": profile, "advice": None,
                  "missing_fields": missing, "tools_used": []}
    else:
        try:
            request = AdvisorRequest(**{k: profile[k] for k in AdvisorRequest.model_fields if k in profile})
            advice = advise(request, policy(), products())
            explanation = get_explainer().explain(advice)
            advice["explanation"] = explanation
            conversation.last_advice = advice
            best = next((p for p in advice["products"] if p["recommended"]), None)
            tool_names = ["calculate_payment", "stress_test", "rank_products"]
            answer = explanation + TOOLS_NOTE
            if best:
                answer += RECOMMENDATION.format(name=best["name"])
            answer += DRAFT_OFFER
            result = {"reply": answer, "profile": profile, "advice": advice,
                      "missing_fields": [], "tools_used": tool_names}
        except Exception as exc:
            result = {"reply": f"Не получилось выполнить расчёт: {exc}. Проверьте значения и попробуйте ещё раз.",
                      "profile": profile, "advice": None, "missing_fields": [], "tools_used": []}
    messages.append({"role": "assistant", "content": result["reply"]})
    conversation.messages = messages[-40:]
    return result
