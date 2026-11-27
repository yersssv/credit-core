from scp.config import policy
from scp.pipeline.policy import check_eligibility, decide, rate_for_pd
from scp.scoring.features import build_features

POL = policy()


def app_data(**kw):
    d = dict(avg_monthly_revenue=3_000_000, avg_monthly_expenses=1_800_000, existing_monthly_debt_payments=100_000,
             months_in_business=36, requested_amount=3_000_000, term_months=24, has_collateral=False, collateral_value=0,
             sector="retail", owner_age=35)
    d.update(kw)
    return d


def run(pd, flags=None, bureau=None, stmt=True, **kw):
    d = app_data(**kw)
    s = {"avg_monthly_inflow": d["avg_monthly_revenue"], "revenue_cv": 0.15, "zero_inflow_share": 0.1} if stmt else None
    f = build_features(d, bureau or {"score": 700, "delinquencies_12m": 0}, s, POL)
    return decide(d, f, pd, flags or ([] if stmt else ["NO_STATEMENT"]), [{"title": "risk", "advice": "fix"}], POL)


def test_rate_grid_is_monotone_and_capped():
    rates = [rate_for_pd(p, POL) for p in (0.01, 0.05, 0.1, 0.5)]
    assert rates == sorted(rates) and max(rates) <= POL["pricing"]["max_annual_rate"]


def test_eligibility_violations_listed_with_advice():
    v = check_eligibility(app_data(months_in_business=3, owner_age=70, requested_amount=50_000, term_months=100), POL)
    assert {x["code"] for x in v} == {"ELIG_TENURE", "ELIG_AGE", "ELIG_AMOUNT", "ELIG_TERM"}
    assert all(x["advice"] for x in v)


def test_eligibility_knockout_declines_even_with_great_pd():
    d = run(0.001, months_in_business=2)
    assert d.outcome == "decline" and d.reasons[0]["advice"]


def test_credit_history_knockout():
    d = run(0.01, bureau={"score": 480, "delinquencies_12m": 3})
    assert d.outcome == "decline" and "knockout: credit history" in d.rule_trace


def test_low_pd_auto_approves_full_amount():
    d = run(0.01)
    assert d.outcome == "approve" and not d.offer["reduced"] and d.offer["amount"] == 3_000_000


def test_grey_zone_goes_to_review():
    d = run(0.08)
    assert d.outcome == "review" and "PD_GREY_ZONE" in d.flags


def test_high_pd_declines_with_model_reasons():
    d = run(0.30)
    assert d.outcome == "decline" and d.reasons == [{"title": "risk", "advice": "fix"}]


def test_capacity_limited_counter_offer():
    d = run(0.01, requested_amount=12_000_000, avg_monthly_expenses=2_300_000, existing_monthly_debt_payments=250_000)
    assert d.outcome == "approve" and d.offer["reduced"] and d.offer["amount"] < 12_000_000


def test_no_capacity_declines():
    d = run(0.01, requested_amount=3_000_000, avg_monthly_expenses=2_950_000)
    assert d.outcome == "decline" and "запас" in d.reasons[0]["title"]


def test_no_statement_small_ticket_ok_large_ticket_reviewed():
    assert run(0.01, stmt=False, requested_amount=2_000_000).outcome == "approve"
    assert run(0.01, stmt=False, requested_amount=8_000_000).outcome == "review"


def test_high_exposure_always_reviewed():
    d = run(0.01, requested_amount=30_000_000, avg_monthly_revenue=20_000_000, avg_monthly_expenses=10_000_000)
    assert d.outcome == "review" and "HIGH_EXPOSURE" in d.flags


def test_tax_arrears_forces_review():
    assert run(0.01, flags=["TAX_ARREARS"]).outcome == "review"


def test_inconsistent_inputs_are_reviewed_instead_of_auto_declined():
    d = run(0.01, flags=["INCOME_MISMATCH"], requested_amount=3_000_000, avg_monthly_expenses=2_950_000)
    assert d.outcome == "review"
