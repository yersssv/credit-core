import pytest

from scp.cashflow import StatementError, parse_statement
from conftest import SAMPLES


def _csv(rows):
    return "date,amount\n" + "\n".join(f"{d},{a}" for d, a in rows)


def test_healthy_sample_is_stable():
    f = parse_statement((SAMPLES / "healthy.csv").read_bytes())
    assert f.months_covered >= 6
    assert 2_000_000 < f.avg_monthly_inflow < 4_500_000
    assert f.revenue_cv < 0.25


def test_volatile_sample_is_riskier_than_healthy():
    h = parse_statement((SAMPLES / "healthy.csv").read_bytes())
    v = parse_statement((SAMPLES / "volatile.csv").read_bytes())
    assert v.revenue_cv > h.revenue_cv
    assert v.zero_inflow_share > h.zero_inflow_share


def test_exact_monthly_inflow():
    rows = [("2026-01-05", 100), ("2026-02-05", 100), ("2026-03-05", 100), ("2026-03-06", -40)]
    f = parse_statement(_csv(rows))
    assert f.avg_monthly_inflow == pytest.approx(100)
    assert f.avg_monthly_outflow == pytest.approx(40 / 3)
    assert f.revenue_cv == pytest.approx(0.0)


def test_too_short_statement_rejected():
    with pytest.raises(StatementError, match="минимум"):
        parse_statement(_csv([("2026-01-05", 100), ("2026-02-05", 100)]))


def test_missing_columns_rejected():
    with pytest.raises(StatementError, match="date, amount"):
        parse_statement("a,b\n1,2")


def test_no_inflows_rejected():
    rows = [("2026-01-05", -10), ("2026-02-05", -10), ("2026-03-05", -10)]
    with pytest.raises(StatementError, match="нет поступлений"):
        parse_statement(_csv(rows))


def test_garbage_rows_ignored():
    rows = [("2026-01-05", 100), ("bad-date", 5), ("2026-02-05", 100), ("2026-03-05", "x"), ("2026-03-07", 100)]
    assert parse_statement(_csv(rows)).months_covered == 3
