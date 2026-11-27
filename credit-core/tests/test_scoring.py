import pytest

from scp.config import policy
from scp.scoring.features import FEATURES, MONOTONE, build_features
from scp.scoring.model import get_model
from scp.scoring.reasons import explain

BUREAU_OK = {"score": 700, "delinquencies_12m": 0}
STMT = {"avg_monthly_inflow": 3_000_000, "revenue_cv": 0.15, "zero_inflow_share": 0.1}


def data(**kw):
    d = dict(avg_monthly_revenue=3_000_000, avg_monthly_expenses=1_900_000, existing_monthly_debt_payments=100_000,
             months_in_business=24, requested_amount=5_000_000, term_months=24, has_collateral=False,
             collateral_value=0, sector="retail")
    d.update(kw)
    return d


def pd_of(bureau=BUREAU_OK, stmt=STMT, **kw):
    f = build_features(data(**kw), bureau, stmt, policy())
    return get_model().predict(f).pd


def test_feature_vector_is_complete():
    f = build_features(data(), BUREAU_OK, STMT, policy())
    assert list(f) == FEATURES and set(MONOTONE) == set(FEATURES)


def test_pd_is_probability_and_contributions_sum_to_logit():
    import math
    f = build_features(data(), BUREAU_OK, STMT, policy())
    p = get_model().predict(f)
    assert 0 < p.pd < 1
    assert p.pd == pytest.approx(1 / (1 + math.exp(-(p.base_logit + sum(p.contributions.values())))))


def test_monotonicity_higher_loan_means_not_lower_risk():
    assert pd_of(requested_amount=20_000_000) >= pd_of(requested_amount=3_000_000)


def test_monotonicity_delinquencies_raise_risk():
    assert pd_of(bureau={"score": 700, "delinquencies_12m": 2}) >= pd_of()


def test_monotonicity_longer_history_lowers_risk():
    assert pd_of(months_in_business=60) <= pd_of(months_in_business=8)


def test_collateral_lowers_risk():
    assert pd_of(has_collateral=True, collateral_value=6_000_000) <= pd_of()


def test_risky_profile_gets_reasons_with_advice():
    f = build_features(data(months_in_business=8, existing_monthly_debt_payments=700_000, requested_amount=18_000_000),
                       {"score": 520, "delinquencies_12m": 2}, None, policy())
    reasons = explain(get_model().predict(f).contributions, f)
    assert reasons["risk_up"], "нет причин, повышающих риск"
    assert all(r["title"] and r["advice"] for r in reasons["risk_up"])
    assert all(r["advice"] == "" for r in reasons["risk_down"])


def test_missing_statement_is_blamed_on_the_statement_not_on_imputed_values():
    f = build_features(data(), BUREAU_OK, None, policy())
    assert f["statement_available"] == 0.0
    reasons = explain(get_model().predict(f).contributions, f)
    assert "revenue_cv" not in {r["feature"] for r in reasons["risk_up"] + reasons["risk_down"]}


def test_model_metadata_present_and_documents_synthetic_data():
    meta = get_model().meta
    assert meta["metrics"]["auc"] > 0.7
    assert "SYNTHETIC" in meta["metrics"]["note"]
