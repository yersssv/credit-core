import io
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

MIN_MONTHS = 3


class StatementError(ValueError):
    pass


@dataclass
class StatementFeatures:
    months_covered: int
    avg_monthly_inflow: float
    avg_monthly_outflow: float
    revenue_cv: float
    zero_inflow_share: float
    tx_count: int

    def to_dict(self):
        return asdict(self)


def parse_statement(raw):
    text = raw.decode("utf-8-sig") if isinstance(raw, bytes) else raw
    try:
        df = pd.read_csv(io.StringIO(text))
    except Exception as exc:
        raise StatementError(f"Не удалось прочитать CSV: {exc}") from exc

    df.columns = [str(c).strip().lower() for c in df.columns]
    if not {"date", "amount"} <= set(df.columns):
        raise StatementError("В выписке должны быть колонки: date, amount")

    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
    df = df.dropna(subset=["date", "amount"])
    if df.empty:
        raise StatementError("Выписка пуста или содержит некорректные строки")

    df["month"] = df["date"].dt.to_period("M")
    months = sorted(df["month"].unique())
    if len(months) < MIN_MONTHS:
        raise StatementError(f"Нужна выписка минимум за {MIN_MONTHS} месяца, получено: {len(months)}")

    income = df[df["amount"] > 0]
    spending = df[df["amount"] < 0]
    monthly_in = income.groupby("month")["amount"].sum().reindex(months, fill_value=0.0)
    monthly_out = (-spending["amount"]).groupby(spending["month"]).sum().reindex(months, fill_value=0.0)

    avg_in = float(monthly_in.mean())
    if avg_in <= 0:
        raise StatementError("В выписке нет поступлений")

    all_days = pd.date_range(df["date"].min().normalize(), df["date"].max().normalize(), freq="D")
    days_with_income = set(income["date"].dt.normalize())
    empty_days = np.mean([day not in days_with_income for day in all_days])

    return StatementFeatures(
        months_covered=len(months),
        avg_monthly_inflow=avg_in,
        avg_monthly_outflow=float(monthly_out.mean()),
        revenue_cv=float(monthly_in.std(ddof=0) / avg_in),
        zero_inflow_share=float(empty_days),
        tx_count=len(df),
    )
