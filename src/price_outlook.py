"""Module 4a: forecast the market indices that drive contract prices, and prove the forecast with a backtest.

Method (no machine learning needed):
  1. Five simple models, from the simplest to a smoothed trend.
  2. Rolling-origin backtest: pretend it is month X, forecast 1-6 months ahead, compare with what really happened.
     Repeat for every month X from Jan 2024. Error = MAPE (mean absolute % error).
  3. Pick the model with the lowest error, but only trust it if it beats the naive model ("next month = this month").
  4. Forecast Dec 2026 - May 2027 with an 80% range taken from the backtest errors.
Writes core.index_forecast and mart.forecast_backtest.
"""

import numpy as np
import pandas as pd

from src.load_raw import eng

HORIZON = 6                       # forecast 6 months ahead
FIRST_ORIGIN = "2024-01"          # first month we pretend to stand in
INDICES = ["PROP_CFR_SEA", "RESIN_FS_IDX", "BUAC_CFR_ASIA", "FRT_IA_40FT"]


# ---------- the five models: each takes the history (oldest first) and returns h future values ----------
def naive(y, h):                          # next months = last value
    return np.repeat(y[-1], h)

def seasonal_naive(y, h):                 # next months = same months last year
    return np.array([y[-12 + (i % 12)] for i in range(h)])

def moving_avg_3(y, h):                   # next months = average of the last 3
    return np.repeat(y[-3:].mean(), h)

def drift_12(y, h):                       # continue the average monthly change of the last 12 months
    step = (y[-1] - y[-13]) / 12
    return y[-1] + step * np.arange(1, h + 1)

def holt(y, h, alpha=0.5, beta=0.2, damp=0.9):
    """Damped trend smoothing: a level and a trend, both updated each month; the trend fades out."""
    level, trend = y[0], y[1] - y[0]
    for v in y[1:]:
        prev = level
        level = alpha * v + (1 - alpha) * (level + damp * trend)
        trend = beta * (level - prev) + (1 - beta) * damp * trend
    return level + trend * np.cumsum(damp ** np.arange(1, h + 1))

MODELS = {"naive": naive, "seasonal naive": seasonal_naive, "3-month average": moving_avg_3,
          "12-month drift": drift_12, "damped trend": holt}


def load_indices():
    df = pd.read_sql("select month, index_code, value from raw.market_index_monthly", eng)
    df["value"] = df["value"].astype(float)
    return df.pivot(index="month", columns="index_code", values="value").sort_index()


def backtest(series):
    """Rolling origin: for each month, forecast the next 1-6 months using only data up to that month."""
    rows = []
    months = list(series.index)
    for o in range(months.index(FIRST_ORIGIN), len(months) - 1):
        history = series.iloc[: o + 1].to_numpy()
        actual = series.iloc[o + 1: o + 1 + HORIZON].to_numpy()        # what really happened next
        for name, model in MODELS.items():
            fc = model(history, len(actual))
            for h, (f, a) in enumerate(zip(fc, actual), start=1):
                rows.append({"model": name, "horizon": h, "ape": abs(f - a) / a})
    return pd.DataFrame(rows)


def main():
    idx = load_indices()
    last = pd.Period(idx.index[-1], "M")
    future = [str(last + i) for i in range(1, HORIZON + 1)]             # Dec 2026 ... May 2027
    bt_all, fc_all = [], []

    for code in INDICES:
        s = idx[code].dropna()
        bt = backtest(s)
        score = (bt.groupby(["model", "horizon"]).ape.agg(mape="mean", n="size").reset_index())
        score.insert(0, "index_code", code)
        bt_all.append(score)

        avg = score.groupby("model").mape.mean()                         # one error per model, horizons 1-6
        best = avg.idxmin()
        skill = 1 - avg[best] / avg["naive"]                             # >0 means better than naive

        # 80% range: the 80th percentile of the best model's past % errors, per horizon
        p80 = bt[bt.model == best].groupby("horizon").ape.quantile(0.8)
        fc = MODELS[best](s.to_numpy(), HORIZON)
        for h, (m, v) in enumerate(zip(future, fc), start=1):
            fc_all.append({"index_code": code, "month": m, "model": best, "forecast": round(v, 1),
                           "low": round(v * (1 - p80[h]), 1), "high": round(v * (1 + p80[h]), 1)})

        print(f"   {code:14} best: {best:15} error {avg[best]:.1%} vs naive {avg['naive']:.1%} "
              f"(skill {skill:+.0%}); {future[0]} forecast {fc[0]:,.1f}, {future[-1]} {fc[-1]:,.1f}")

    pd.concat(bt_all).to_sql("forecast_backtest", eng, schema="mart", if_exists="replace", index=False)
    pd.DataFrame(fc_all).to_sql("index_forecast", eng, schema="core", if_exists="replace", index=False)
    print("   saved core.index_forecast and mart.forecast_backtest")


if __name__ == "__main__":
    main()
