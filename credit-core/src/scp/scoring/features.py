import math

from scp import finance

FEATURES = [
    "months_in_business",
    "monthly_revenue_mln",
    "expense_ratio",
    "existing_debt_ratio",
    "new_payment_ratio",
    "loan_to_annual_revenue",
    "term_months",
    "revenue_cv",
    "zero_inflow_share",
    "statement_available",
    "delinquencies_12m",
    "bureau_score",
    "collateral_cover",
    "sector_risk",
]

MONOTONE = {
    "months_in_business": -1,
    "monthly_revenue_mln": 0,
    "expense_ratio": 1,
    "existing_debt_ratio": 1,
    "new_payment_ratio": 1,
    "loan_to_annual_revenue": 1,
    "term_months": 0,
    "revenue_cv": 1,
    "zero_inflow_share": 1,
    "statement_available": 0,
    "delinquencies_12m": 1,
    "bureau_score": -1,
    "collateral_cover": -1,
    "sector_risk": 1,
}

DEFAULT_CV = 0.35
DEFAULT_ZERO_SHARE = 0.25


def clip(x, low, high):
    return max(low, min(high, x))


def build_features(data, bureau, statement, cfg):
    has_statement = statement is not None
    revenue = statement["avg_monthly_inflow"] if has_statement else data["avg_monthly_revenue"]
    revenue = max(float(revenue), 1.0)
    amount = float(data["requested_amount"])
    term = int(data["term_months"])
    payment = finance.annuity_payment(amount, cfg["assumptions"]["advisor_default_rate"], term)
    collateral = float(data.get("collateral_value") or 0) if data.get("has_collateral") else 0.0

    return {
        "months_in_business": float(data["months_in_business"]),
        "monthly_revenue_mln": revenue / 1_000_000,
        "expense_ratio": clip(float(data["avg_monthly_expenses"]) / revenue, 0, 2),
        "existing_debt_ratio": clip(float(data["existing_monthly_debt_payments"]) / revenue, 0, 2),
        "new_payment_ratio": clip(payment / revenue, 0, 2),
        "loan_to_annual_revenue": clip(amount / (12 * revenue), 0, 5),
        "term_months": float(term),
        "revenue_cv": float(statement["revenue_cv"]) if has_statement else DEFAULT_CV,
        "zero_inflow_share": float(statement["zero_inflow_share"]) if has_statement else DEFAULT_ZERO_SHARE,
        "statement_available": 1.0 if has_statement else 0.0,
        "delinquencies_12m": float(bureau.get("delinquencies_12m", 0)),
        "bureau_score": float(bureau.get("score", 650)),
        "collateral_cover": clip(collateral / amount if amount > 0 else 0, 0, 3),
        "sector_risk": float(cfg["sector_risk"].get(data["sector"], 1)),
    }


def sigmoid(x):
    return 1 / (1 + math.exp(-x))
