from datetime import date, timedelta
from pathlib import Path

import numpy as np

OUT_DIR = Path(__file__).resolve(
).parents[1] / "src" / "scp" / "web" / "static" / "samples"


def make_statement(path, monthly_inflow, volatility, quiet_day_share, months=8, seed=1):
    rng = np.random.default_rng(seed)
    start = date(2026, 3, 1)
    month_factor = {}
    rows = ["date,amount,description"]

    for offset in range(months * 30):
        day = start + timedelta(days=offset)
        key = day.year * 12 + day.month
        month_factor.setdefault(key, max(0.2, rng.normal(1.0, volatility)))
        if rng.random() < quiet_day_share:
            continue
        daily_mean = monthly_inflow / 30 / (1 - quiet_day_share)
        sale = max(0.0, rng.normal(daily_mean, monthly_inflow / 90)
                   ) * month_factor[key]
        if sale > 0:
            rows.append(f"{day.isoformat()},{sale:.0f}, Поступление от продаж")
        if rng.random() < 0.4:
            rows.append(
                f"{day.isoformat()},-{sale * 0.55:.0f}, Закупка и расходы")

    path.write_text("\n".join(rows), encoding="utf-8")


if __name__ == "__main__":
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    make_statement(OUT_DIR / "healthy.csv", 3_000_000,
                   volatility=0.08, quiet_day_share=0.10, seed=1)
    make_statement(OUT_DIR / "volatile.csv", 3_000_000,
                   volatility=0.55, quiet_day_share=0.45, seed=2)
