"""Demand forecasting for one bin.

Input is a daily consumption series. Four models compete in a rolling back-test
and the one with the smallest error on this particular item wins:
moving average, simple exponential smoothing, Holt-Winters with a weekly
season, and gradient boosting on calendar and lag features.
"""
import warnings
from dataclasses import dataclass

import numpy as np

SEASON = 7


def moving_average(y, h, _dow):
    return np.full(h, y[-14:].mean())


def smoothing(y, h, _dow):
    best, level_best = np.inf, y.mean()
    for a in (0.05, 0.1, 0.2, 0.3, 0.5):
        level, err = y[: min(7, len(y))].mean(), 0.0
        for v in y:
            err += (v - level) ** 2
            level += a * (v - level)
        if err < best:
            best, level_best = err, level
    return np.full(h, level_best)


def holt_winters(y, h, _dow):
    from statsmodels.tsa.holtwinters import ExponentialSmoothing

    if len(y) < 4 * SEASON:
        raise ValueError("needs four weeks")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fit = ExponentialSmoothing(y, trend="add", damped_trend=True, seasonal="add", seasonal_periods=SEASON, initialization_method="estimated").fit()
        return np.asarray(fit.forecast(h))


def boosting(y, h, dow):
    from sklearn.ensemble import GradientBoostingRegressor

    if len(y) < 8 * SEASON:
        raise ValueError("needs eight weeks")
    n = len(y)
    days = (dow + np.arange(n + h)) % SEASON
    onehot = np.eye(SEASON)[days]
    buf = np.concatenate([y, np.zeros(h)])

    def row(i):
        return np.concatenate([onehot[i], [buf[i - 7], buf[i - 14], buf[i - 7:i].mean(), buf[i - 28:i].mean()]])

    X = np.array([row(i) for i in range(28, n)])
    m = GradientBoostingRegressor(n_estimators=60, max_depth=2, learning_rate=0.08, subsample=0.8, random_state=0).fit(X, y[28:])
    for i in range(n, n + h):  # feed each prediction back in as the next lag
        buf[i] = max(0.0, m.predict(row(i)[None])[0])
    return buf[n:]


MODELS = {"moving_average": moving_average, "exponential_smoothing": smoothing, "holt_winters": holt_winters, "gradient_boosting": boosting}


@dataclass
class Result:
    model: str
    mean: np.ndarray      # expected units per day
    sigma: float          # day-to-day standard deviation of the error
    error_pct: float | None  # back-test error of total demand over the test window
    scores: dict


def run(y, h: int, start_dow: int, fast=False) -> Result:
    """y: units used per day, oldest first. start_dow: weekday of y[0], Monday = 0."""
    y = np.asarray(y, float)
    if len(y) < 7 or y.sum() == 0:
        m = y.mean() if len(y) else 0.0
        return Result("moving_average", np.full(h, m), float(y.std()) if len(y) else 0.0, None, {})
    # A single extraordinary day (a theft, a bulk order) must not bend the whole forecast
    nz = y[y > 0]
    cap = np.median(nz) + 6 * max(1.4826 * np.median(np.abs(nz - np.median(nz))), 0.25 * np.median(nz))
    yc = np.minimum(y, cap)

    test = 14 if len(y) >= 42 else 7
    folds = [k for k in (0, 7, 14, 21) if len(y) - test - k >= 21]
    scores, resid = {}, {}
    names = list(MODELS) if not fast else ["moving_average", "exponential_smoothing", "holt_winters"]
    for name in names:
        errs, res = [], []
        try:
            for k in folds:
                cut = len(yc) - test - k
                p = np.maximum(MODELS[name](yc[:cut], test, start_dow), 0)
                a = yc[cut:cut + test]
                # Cumulative error is what moves a run-out date; daily error breaks ties
                errs.append(abs(p.sum() - a.sum()) / max(a.sum(), 1e-9) + 0.15 * np.abs(p - a).sum() / max(a.sum(), 1e-9))
                res.extend(a - p)
        except (ValueError, np.linalg.LinAlgError):
            continue
        if errs:
            scores[name], resid[name] = float(np.mean(errs)), np.array(res)
    if not scores:
        return Result("moving_average", np.full(h, yc[-14:].mean()), float(yc.std()), None, {})
    best = min(scores, key=scores.get)
    mean = np.maximum(MODELS[best](yc, h, start_dow), 0)
    ceiling = 3 * max(yc[-28:].mean(), 1e-9)
    mean = np.minimum(mean, ceiling)  # a runaway trend is never credible
    return Result(best, mean, float(resid[best].std()), round(scores[best] * 100, 1), {k: round(v * 100, 1) for k, v in scores.items()})


def runout(qty: float, mean: np.ndarray, sigma: float) -> tuple[float | None, float | None, float | None]:
    """Days until `qty` is used up: expected, early and late (10 % and 90 %). None = beyond the horizon."""
    def days(daily_cum):
        if qty <= 0:
            return 0.0
        i = int(np.searchsorted(daily_cum, qty))
        if i >= len(daily_cum):
            return None
        prev = daily_cum[i - 1] if i else 0.0
        step = daily_cum[i] - prev
        return round(i + (qty - prev) / step, 1) if step > 0 else float(i)

    cum = np.cumsum(mean)
    spread = 1.2816 * sigma * np.sqrt(np.arange(1, len(mean) + 1))
    return days(cum), days(np.maximum.accumulate(cum + spread)), days(np.maximum.accumulate(np.maximum(cum - spread, 0)))
