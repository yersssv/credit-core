import numpy as np
import pandas as pd

from scp import finance
from scp.scoring.features import DEFAULT_CV, DEFAULT_ZERO_SHARE, FEATURES

ASSUMED_RATE = 0.26


def sigmoid(z):
    return 1 / (1 + np.exp(-z))


def generate(n=20000, seed=42, target_default_rate=0.07):
    rng = np.random.default_rng(seed)

    months = np.clip(np.exp(rng.normal(3.2, 0.8, n)), 3, 240).round()
    revenue = np.clip(np.exp(rng.normal(np.log(2_000_000), 0.9, n)), 200_000, 60_000_000)
    expense_ratio = np.clip(rng.normal(0.65, 0.15, n), 0.2, 1.3)
    has_debt = rng.random(n) < 0.6
    debt_ratio = np.where(has_debt, np.clip(np.exp(rng.normal(np.log(0.12), 0.7, n)), 0, 1.5), 0.0)
    loan_ratio = np.clip(np.exp(rng.normal(np.log(0.35), 0.7, n)), 0.02, 3.0)
    term = rng.choice([6, 12, 18, 24, 36, 48, 60], size=n, p=[0.08, 0.25, 0.12, 0.25, 0.15, 0.08, 0.07])
    sector = rng.choice([0, 1, 2], size=n, p=[0.35, 0.45, 0.20])
    cv = np.clip(rng.normal(0.30, 0.15, n) + 0.04 * sector, 0.03, 1.2)
    zero_share = np.clip(rng.beta(2, 6, n), 0, 0.9)
    delinq = np.clip(rng.poisson(0.25, n), 0, 6)
    bureau = np.clip(rng.normal(650, 90, n) - 40 * delinq, 300, 900)
    has_collateral = rng.random(n) > 0.55
    collateral_cover = np.where(has_collateral, np.clip(rng.normal(1.2, 0.5, n), 0.1, 3.0), 0.0)

    amount = loan_ratio * 12 * revenue
    payments = [finance.annuity_payment(a, ASSUMED_RATE, int(t)) for a, t in zip(amount, term)]
    payment_ratio = np.clip(np.array(payments) / revenue, 0, 2.0)
    noise = rng.normal(0, 0.5, n)

    def risk_logit(intercept):
        return (intercept
                - 0.015 * (np.minimum(months, 120) - 24)
                + 2.2 * (expense_ratio - 0.65)
                + 2.0 * debt_ratio
                + 3.5 * payment_ratio
                + 0.35 * loan_ratio
                + 1.6 * (cv - 0.30)
                + 1.8 * (zero_share - 0.20)
                + 0.45 * delinq
                - 0.006 * (bureau - 650)
                - 0.5 * np.minimum(collateral_cover, 1.5)
                + 0.25 * sector
                + noise)

    low, high = -12.0, 4.0
    for _ in range(40):
        mid = (low + high) / 2
        if sigmoid(risk_logit(mid)).mean() > target_default_rate:
            high = mid
        else:
            low = mid
    prob = sigmoid(risk_logit((low + high) / 2))
    default = (rng.random(n) < prob).astype(int)

    has_statement = rng.random(n) < 0.7
    df = pd.DataFrame({
        "months_in_business": months,
        "monthly_revenue_mln": revenue / 1e6,
        "expense_ratio": expense_ratio,
        "existing_debt_ratio": debt_ratio,
        "new_payment_ratio": payment_ratio,
        "loan_to_annual_revenue": loan_ratio,
        "term_months": term.astype(float),
        "revenue_cv": np.where(has_statement, cv, DEFAULT_CV),
        "zero_inflow_share": np.where(has_statement, zero_share, DEFAULT_ZERO_SHARE),
        "statement_available": has_statement.astype(float),
        "delinquencies_12m": delinq.astype(float),
        "bureau_score": bureau,
        "collateral_cover": collateral_cover,
        "sector_risk": sector.astype(float),
        "default": default,
    })
    return df[FEATURES + ["default"]]
