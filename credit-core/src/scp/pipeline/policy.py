import math
from dataclasses import dataclass, field

from scp import finance

FLAG_TEXT = {
    "NO_STATEMENT": "не загружена выписка, сумма выше лимита автоматического решения без выписки",
    "INCOME_MISMATCH": "заявленная выручка существенно расходится с выпиской",
    "TAX_ARREARS": "обнаружена налоговая задолженность",
    "HIGH_EXPOSURE": "сумма выше лимита автоматического решения",
    "PD_GREY_ZONE": "оценка риска в «серой зоне»",
}

REVIEW_FLAGS = ("INCOME_MISMATCH", "TAX_ARREARS", "HIGH_EXPOSURE", "NO_STATEMENT")


@dataclass
class Decision:
    outcome: str
    offer: dict = None
    reasons: list = field(default_factory=list)
    flags: list = field(default_factory=list)
    rule_trace: list = field(default_factory=list)
    capacity: dict = field(default_factory=dict)


def rate_for_pd(pd, cfg):
    for band in cfg["pricing"]["grid"]:
        if pd <= band["pd_max"]:
            return min(band["rate"], cfg["pricing"]["max_annual_rate"])
    return cfg["pricing"]["max_annual_rate"]


def check_eligibility(data, cfg):
    rules = cfg["eligibility"]
    problems = []

    if data["months_in_business"] < rules["min_months_in_business"]:
        months_left = rules["min_months_in_business"] - data["months_in_business"]
        problems.append({
            "code": "ELIG_TENURE",
            "title": f"Стаж бизнеса меньше {rules['min_months_in_business']} мес.",
            "advice": f"Вы сможете подать заявку примерно через {months_left} мес.",
        })
    if not rules["min_owner_age"] <= data["owner_age"] <= rules["max_owner_age"]:
        problems.append({
            "code": "ELIG_AGE",
            "title": "Возраст руководителя вне допустимого диапазона продукта",
            "advice": f"Допустимый возраст: {rules['min_owner_age']}–{rules['max_owner_age']} лет. "
                      "Возможно, подойдёт другая форма участия (например, созаёмщик), уточните у банка.",
        })
    if not rules["min_amount"] <= data["requested_amount"] <= rules["max_amount"]:
        problems.append({
            "code": "ELIG_AMOUNT",
            "title": "Сумма вне диапазона продукта",
            "advice": f"Допустимо от {finance.fmt_kzt(rules['min_amount'])} "
                      f"до {finance.fmt_kzt(rules['max_amount'])}.",
        })
    if not rules["min_term_months"] <= data["term_months"] <= rules["max_term_months"]:
        problems.append({
            "code": "ELIG_TERM",
            "title": "Срок вне диапазона продукта",
            "advice": f"Допустимый срок: {rules['min_term_months']}–{rules['max_term_months']} мес.",
        })
    return problems


def check_credit_history(features, cfg):
    rules = cfg["knockout"]
    problems = []
    if features["delinquencies_12m"] > rules["max_delinquencies_12m"]:
        problems.append({
            "title": f"Просрочки по кредитам за последние 12 мес.: {features['delinquencies_12m']:.0f}",
            "advice": "Погасите просрочки и поддерживайте своевременные платежи: через несколько месяцев "
                      "история улучшится и можно подать заявку снова.",
        })
    if features["bureau_score"] < rules["min_bureau_score"]:
        problems.append({
            "title": f"Кредитный рейтинг ниже минимального ({features['bureau_score']:.0f})",
            "advice": "Рейтинг растёт при своевременных платежах и снижении долговой нагрузки.",
        })
    return problems


def build_offer(amount, term, rate, requested):
    payment = finance.annuity_payment(amount, rate, term)
    return {
        "amount": round(amount),
        "requested_amount": round(requested),
        "term_months": term,
        "annual_rate": rate,
        "payment_monthly": round(payment),
        "total_overpayment": round(payment * term - amount),
        "reduced": amount < requested - 1,
    }


@dataclass
class Capacity:
    rate: float
    payment: float
    dscr_stressed: float
    safe_amount: float
    stressed_income: float

    def as_dict(self):
        return {
            "rate": self.rate,
            "payment_monthly": round(self.payment),
            "dscr_stressed": None if math.isinf(self.dscr_stressed) else round(self.dscr_stressed, 3),
            "safe_amount": round(self.safe_amount),
            "income_stressed_monthly": round(self.stressed_income),
        }


def assess_capacity(data, features, pd, cfg):
    stress = cfg["capacity"]
    amount = float(data["requested_amount"])
    term = int(data["term_months"])
    rate = rate_for_pd(pd, cfg)
    debt = float(data["existing_monthly_debt_payments"])
    income = finance.stressed_operating_income(
        features["monthly_revenue_mln"] * 1_000_000,
        float(data["avg_monthly_expenses"]),
        stress["stress_revenue_drop"],
        stress["variable_cost_share"],
    )
    payment = finance.annuity_payment(amount, rate, term)
    return Capacity(
        rate=rate,
        payment=payment,
        dscr_stressed=finance.dscr(income, debt + payment),
        safe_amount=finance.safe_principal(income, debt, stress["target_dscr"], rate, term),
        stressed_income=income,
    )


def apply_amount_flags(flags, amount, limits):
    flags = list(flags)
    if amount > limits["auto_limit_amount"]:
        flags.append("HIGH_EXPOSURE")
    if "NO_STATEMENT" in flags and amount <= limits["no_statement_auto_limit"]:
        flags.remove("NO_STATEMENT")
    return flags


def knockout_decision(data, features, flags, cfg):
    problems = check_eligibility(data, cfg)
    if problems:
        codes = ", ".join(p["code"] for p in problems)
        reasons = [{"title": p["title"], "advice": p["advice"]} for p in problems]
        return Decision("decline", reasons=reasons, flags=flags, rule_trace=["eligibility: " + codes])

    history = check_credit_history(features, cfg)
    if history:
        return Decision("decline", reasons=history, flags=flags, rule_trace=["knockout: credit history"])
    return None


def decide_by_risk(pd, amount, term, cap, flags, trace, model_reasons, limits):
    if pd >= limits["decline_pd_min"]:
        trace.append("rule: pd above decline threshold")
        reasons = model_reasons or [{"title": "Высокий кредитный риск", "advice": ""}]
        return Decision("decline", reasons=reasons, flags=flags, rule_trace=trace, capacity=cap.as_dict())

    if pd > limits["approve_pd_max"]:
        flags.append("PD_GREY_ZONE")
        trace.append("rule: pd in grey zone -> manual review")
        counter = cap.safe_amount >= limits["min_counter_offer_amount"]
        suggested = min(amount, cap.safe_amount) if counter else amount
        offer = build_offer(suggested, term, cap.rate, amount)
        return Decision("review", offer=offer, flags=flags, rule_trace=trace, capacity=cap.as_dict())
    return None


def decide_by_capacity(amount, term, cap, flags, trace, limits):
    capacity = cap.as_dict()
    if cap.dscr_stressed >= limits["min_dscr_auto"]:
        offer = build_offer(amount, term, cap.rate, amount)
    elif cap.safe_amount >= limits["min_counter_offer_amount"]:
        offer = build_offer(cap.safe_amount, term, cap.rate, amount)
        trace.append("rule: capacity-limited counter-offer")
    elif "INCOME_MISMATCH" in flags:
        trace.append("rule: capacity insufficient but inputs inconsistent -> manual review")
        return Decision("review", flags=flags, rule_trace=trace, capacity=capacity)
    else:
        trace.append("rule: insufficient repayment capacity")
        reasons = [{
            "title": "Недостаточный запас по платежам при снижении выручки",
            "advice": "Уменьшите сумму, увеличьте срок или снизьте текущие долговые платежи.",
        }]
        return Decision("decline", reasons=reasons, flags=flags, rule_trace=trace, capacity=capacity)

    if any(f in flags for f in REVIEW_FLAGS):
        trace.append("rule: review flags -> " + ",".join(flags))
        return Decision("review", offer=offer, flags=flags, rule_trace=trace, capacity=capacity)

    trace.append("rule: auto-approve")
    return Decision("approve", offer=offer, flags=flags, rule_trace=trace, capacity=capacity)


def decide(data, features, pd, flags, model_reasons, cfg):
    limits = cfg["decision"]
    knockout = knockout_decision(data, features, flags, cfg)
    if knockout:
        return knockout

    amount = float(data["requested_amount"])
    term = int(data["term_months"])
    cap = assess_capacity(data, features, pd, cfg)
    trace = [
        f"pd={pd:.4f} approve<={limits['approve_pd_max']} decline>={limits['decline_pd_min']}",
        f"stressed_dscr={cap.as_dict()['dscr_stressed']} min_auto={limits['min_dscr_auto']} "
        f"safe_amount={round(cap.safe_amount)}",
    ]
    flags = apply_amount_flags(flags, amount, limits)

    by_risk = decide_by_risk(pd, amount, term, cap, flags, trace, model_reasons, limits)
    return by_risk or decide_by_capacity(amount, term, cap, flags, trace, limits)
