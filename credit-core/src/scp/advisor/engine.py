import math

from scp import finance
from scp.schemas import PURPOSE_LABELS


def calc_capacity(req, rate, cfg):
    capacity = cfg["capacity"]
    payment = finance.annuity_payment(req.requested_amount, rate, req.term_months)
    income = finance.operating_income(req.avg_monthly_revenue, req.avg_monthly_expenses)
    stressed_income = finance.stressed_operating_income(
        req.avg_monthly_revenue, req.avg_monthly_expenses,
        capacity["stress_revenue_drop"], capacity["variable_cost_share"],
    )
    debt_service = req.existing_monthly_debt_payments + payment
    return {
        "payment_monthly": payment,
        "income_monthly": income,
        "income_stressed_monthly": stressed_income,
        "dscr": finance.dscr(income, debt_service),
        "dscr_stressed": finance.dscr(stressed_income, debt_service),
        "payment_share_of_revenue": payment / req.avg_monthly_revenue,
        "safe_amount": finance.safe_principal(
            stressed_income, req.existing_monthly_debt_payments,
            capacity["target_dscr"], rate, req.term_months),
    }


def check_product(req, product):
    reasons = []
    min_amount, max_amount = product["amount"]
    min_term, max_term = product["term_months"]
    if req.purpose not in product["purposes"]:
        reasons.append("Не подходит для выбранной цели")
    if req.requested_amount < min_amount:
        reasons.append(f"Сумма ниже минимума продукта ({finance.fmt_kzt(min_amount)})")
    if req.requested_amount > max_amount:
        reasons.append(f"Сумма выше максимума продукта ({finance.fmt_kzt(max_amount)})")
    if not min_term <= req.term_months <= max_term:
        reasons.append(f"Срок вне диапазона продукта ({min_term}–{max_term} мес.)")
    if req.months_in_business < product["min_months_in_business"]:
        reasons.append(f"Нужен стаж от {product['min_months_in_business']} мес.")
    if product["collateral_required"] and (not req.has_collateral or req.collateral_value < 0.8 * req.requested_amount):
        reasons.append("Требуется залог не менее 80% суммы")
    return reasons


def rank_products(req, cfg, catalogue):
    target_dscr = cfg["capacity"]["target_dscr"]
    ranked = []
    for product in catalogue:
        reasons = check_product(req, product)
        mid_rate = sum(product["indicative_rate"]) / 2
        capacity = calc_capacity(req, mid_rate, cfg)
        dscr_stressed = capacity["dscr_stressed"]
        eligible = not reasons
        affordable = dscr_stressed >= target_dscr
        ranked.append({
            "id": product["id"],
            "name": product["name"],
            "kind": product["kind"],
            "eligible": eligible,
            "affordable": affordable,
            "indicative_rate_min": product["indicative_rate"][0],
            "indicative_rate_max": product["indicative_rate"][1],
            "payment_monthly": capacity["payment_monthly"],
            "dscr_stressed": dscr_stressed if math.isfinite(dscr_stressed) else None,
            "speed": product["speed"],
            "not_eligible_reasons": reasons,
            "sort_key": (not eligible, not affordable, mid_rate, product["speed_rank"]),
        })

    ranked.sort(key=lambda p: p["sort_key"])
    recommended_found = False
    for item in ranked:
        del item["sort_key"]
        item["recommended"] = item["eligible"] and item["affordable"] and not recommended_found
        recommended_found = recommended_found or item["recommended"]
    return ranked


def advise(req, cfg, catalogue):
    rate = cfg["assumptions"]["advisor_default_rate"]
    target_dscr = cfg["capacity"]["target_dscr"]
    capacity = calc_capacity(req, rate, cfg)
    dscr_stressed = capacity["dscr_stressed"]
    payback = finance.payback_months(req.requested_amount, req.expected_extra_monthly_profit)

    messages = [
        f"Ежемесячный платёж ≈ {finance.fmt_kzt(capacity['payment_monthly'])} — это "
        f"{finance.fmt_pct(capacity['payment_share_of_revenue'])} вашей выручки."
    ]
    if math.isfinite(dscr_stressed):
        drop = finance.fmt_pct(cfg["capacity"]["stress_revenue_drop"])
        messages.append(f"Если выручка упадёт на {drop}, покрытие платежей составит "
                        f"{dscr_stressed:.2f} (комфортно от {target_dscr:.2f}).")
    if capacity["safe_amount"] < req.requested_amount:
        messages.append(f"Безопасная сумма на этот срок ≈ {finance.fmt_kzt(capacity['safe_amount'])}: "
                        "выше неё платёж становится рискованным при просадке выручки.")
    if payback is not None:
        messages.append(f"Если проект принесёт +{finance.fmt_kzt(req.expected_extra_monthly_profit)} "
                        f"прибыли в месяц, он окупится за {payback:.0f} мес. "
                        "Банк при оценке этот прогноз не учитывает.")
        if payback > req.term_months:
            messages.append("Окупаемость дольше срока кредита: возможен кассовый разрыв, "
                            "рассмотрите больший срок или меньшую сумму.")

    if not math.isfinite(dscr_stressed) or dscr_stressed >= target_dscr:
        level = "green"
    elif dscr_stressed >= 1.0:
        level = "yellow"
    else:
        level = "red"
    if level == "green" and payback is not None and payback > req.term_months:
        level = "yellow"

    return {
        "purpose": req.purpose,
        "purpose_label": PURPOSE_LABELS[req.purpose],
        "level": level,
        "assumed_rate": rate,
        "payment_monthly": capacity["payment_monthly"],
        "payment_share_of_revenue": capacity["payment_share_of_revenue"],
        "income_monthly": capacity["income_monthly"],
        "income_stressed_monthly": capacity["income_stressed_monthly"],
        "dscr": capacity["dscr"] if math.isfinite(capacity["dscr"]) else None,
        "dscr_stressed": dscr_stressed if math.isfinite(dscr_stressed) else None,
        "safe_amount": capacity["safe_amount"],
        "total_overpayment": finance.total_overpayment(req.requested_amount, rate, req.term_months),
        "payback_months": payback,
        "messages": messages,
        "products": rank_products(req, cfg, catalogue),
    }
