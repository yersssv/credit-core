import math

import pytest

from scp import finance


def test_annuity_known_value():
    assert finance.annuity_payment(
        1_000_000, 0.24, 12) == pytest.approx(94_559.6, abs=0.1)


def test_zero_rate_is_linear():
    assert finance.annuity_payment(
        1_200_000, 0.0, 12) == pytest.approx(100_000)


def test_round_trip_payment_to_principal():
    pay = finance.annuity_payment(5_000_000, 0.26, 36)
    assert finance.max_principal(
        pay, 0.26, 36) == pytest.approx(5_000_000, rel=1e-9)


def test_overpayment_positive():
    assert finance.total_overpayment(1_000_000, 0.24, 12) > 0


def test_stressed_income_is_lower_than_base():
    base = finance.operating_income(3_000_000, 2_000_000)
    stressed = finance.stressed_operating_income(
        3_000_000, 2_000_000, 0.2, 0.6)
    assert stressed < base


def test_stressed_income_exact():
    assert finance.stressed_operating_income(
        1_000_000, 600_000, 0.2, 0.6) == pytest.approx(272_000)


def test_dscr_without_debt_is_infinite():
    assert math.isinf(finance.dscr(100.0, 0.0))


def test_safe_principal_never_negative():
    assert finance.safe_principal(100_000, 500_000, 1.3, 0.26, 12) == 0.0


def test_safe_principal_respects_target_dscr():
    safe = finance.safe_principal(1_000_000, 100_000, 1.3, 0.26, 24)
    pay = finance.annuity_payment(safe, 0.26, 24)
    assert finance.dscr(1_000_000, 100_000 +
                        pay) == pytest.approx(1.3, rel=1e-6)


def test_payback():
    assert finance.payback_months(3_000_000, 250_000) == 12
    assert finance.payback_months(3_000_000, 0) is None


def test_invalid_months():
    with pytest.raises(ValueError):
        finance.annuity_payment(1000, 0.2, 0)
