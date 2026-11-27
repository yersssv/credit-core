CATALOG = {
    "months_in_business": (
        lambda f: f"Короткая история бизнеса: {f['months_in_business']:.0f} мес.",
        "Чем дольше история, тем надёжнее оценка. Можно подать заявку позже или добавить залог.",
    ),
    "monthly_revenue_mln": (
        lambda f: "Невысокий уровень выручки",
        "Подтвердите всю выручку выпиской по счетам, в том числе в других банках.",
    ),
    "expense_ratio": (
        lambda f: f"Расходы составляют {f['expense_ratio']:.0%} выручки",
        "Снижение постоянных расходов увеличивает запас на платежи по кредиту.",
    ),
    "existing_debt_ratio": (
        lambda f: f"Действующие платежи по долгам — {f['existing_debt_ratio']:.0%} выручки",
        "Погасите часть текущих обязательств или рассмотрите рефинансирование.",
    ),
    "new_payment_ratio": (
        lambda f: f"Платёж по новому кредиту — около {f['new_payment_ratio']:.0%} выручки",
        "Уменьшите сумму или увеличьте срок, чтобы платёж стал комфортнее.",
    ),
    "loan_to_annual_revenue": (
        lambda f: f"Запрошенная сумма — {f['loan_to_annual_revenue']:.0%} годовой выручки",
        "Запросите меньшую сумму или разделите проект на этапы.",
    ),
    "term_months": (
        lambda f: f"Срок кредита: {f['term_months']:.0f} мес.",
        "Подберите срок, при котором платёж остаётся комфортным.",
    ),
    "revenue_cv": (
        lambda f: f"Выручка заметно колеблется по месяцам (разброс {f['revenue_cv']:.0%})",
        "Стабильные поступления повышают шансы. Сезонность можно пояснить в заявке.",
    ),
    "zero_inflow_share": (
        lambda f: f"В {f['zero_inflow_share']:.0%} дней не было поступлений",
        "Регулярные поступления повышают оценку; объясните паузы (сезон, отпуск, ремонт).",
    ),
    "statement_available": (
        lambda f: "Не загружена выписка по счёту: стабильность выручки оценить не удалось",
        "Загрузите выписку минимум за 3 месяца (лучше за 6–12): оценка по реальным поступлениям точнее.",
    ),
    "delinquencies_12m": (
        lambda f: f"Просрочки по кредитам за последние 12 мес.: {f['delinquencies_12m']:.0f}",
        "Погасите просрочки и поддерживайте своевременные платежи — история улучшается со временем.",
    ),
    "bureau_score": (
        lambda f: f"Невысокий кредитный рейтинг ({f['bureau_score']:.0f})",
        "Рейтинг растёт при своевременных платежах и снижении долговой нагрузки.",
    ),
    "collateral_cover": (
        lambda f: "Нет залога или он покрывает кредит не полностью",
        "Залог снижает риск банка и может улучшить условия.",
    ),
    "sector_risk": (
        lambda f: "Отрасль с повышенной волатильностью спроса",
        "Подтвердите контракты, постоянных клиентов или портфель заказов.",
    ),
}

STATEMENT_FEATURES = ("revenue_cv", "zero_inflow_share", "statement_available")
MIN_IMPACT = 0.02


def merge_statement_effect(contributions, features):
    if features.get("statement_available", 1.0) >= 1.0:
        return contributions
    merged = dict(contributions)
    merged["statement_available"] = sum(contributions[name] for name in STATEMENT_FEATURES)
    merged["revenue_cv"] = 0.0
    merged["zero_inflow_share"] = 0.0
    return merged


def explain(contributions, features, top_k=3):
    contrib = merge_statement_effect(contributions, features)
    ranked = sorted(contrib.items(), key=lambda item: item[1], reverse=True)

    def describe(name, impact):
        title, advice = CATALOG[name]
        return {"feature": name, "impact": round(impact, 3), "title": title(features), "advice": advice}

    risk_up = [describe(name, v) for name, v in ranked if v > MIN_IMPACT][:top_k]
    risk_down = [describe(name, v) for name, v in reversed(ranked) if v < -MIN_IMPACT][:top_k]
    for item in risk_down:
        item["advice"] = ""
    return {"risk_up": risk_up, "risk_down": risk_down}
