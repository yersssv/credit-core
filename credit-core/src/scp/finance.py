import math


def annuity_payment(principal, annual_rate, months):
    if months <= 0:
        raise ValueError("months must be positive")
    if principal <= 0:
        return 0.0
    r = annual_rate / 12
    if r == 0:
        return principal / months
    return principal * r / (1 - (1 + r) ** -months)


def max_principal(payment, annual_rate, months):
    if payment <= 0 or months <= 0:
        return 0.0
    r = annual_rate / 12
    if r == 0:
        return payment * months
    return payment * (1 - (1 + r) ** -months) / r


def total_overpayment(principal, annual_rate, months):
    return annuity_payment(principal, annual_rate, months) * months - principal


def operating_income(revenue, expenses):
    return revenue - expenses


def stressed_operating_income(revenue, expenses, revenue_drop, variable_cost_share):
    new_revenue = revenue * (1 - revenue_drop)
    new_expenses = expenses * (1 - revenue_drop * variable_cost_share)
    return new_revenue - new_expenses


def dscr(income, debt_service):
    if debt_service <= 0:
        return math.inf
    return income / debt_service


def payback_months(amount, extra_monthly_profit):
    if not extra_monthly_profit or extra_monthly_profit <= 0:
        return None
    return amount / extra_monthly_profit


def safe_principal(stressed_income, existing_debt_service, target_dscr, annual_rate, months):
    max_payment = stressed_income / target_dscr - existing_debt_service
    return max(0.0, max_principal(max_payment, annual_rate, months))


def fmt_kzt(value):
    return f"{round(value):,}".replace(",", "\u00a0") + "\u00a0₸"


def fmt_pct(value, digits=0):
    return f"{value * 100:.{digits}f}%"
