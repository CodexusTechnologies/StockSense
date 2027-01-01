"""Forecast, reorder and anomaly logic, without a server."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[1]))
from app.analytics import anomaly, forecast, reorder  # noqa: E402


def test_constant_demand():
    r = forecast.run([10] * 60, 30, 0)
    assert abs(r.mean.mean() - 10) < 0.1 and r.error_pct < 1
    exp, early, late = forecast.runout(95, r.mean, r.sigma)
    assert 9.4 <= exp <= 9.6 and early <= exp <= (late or 99)


def test_weekly_pattern_is_learned():
    rng = np.random.default_rng(1)
    week = np.array([20, 20, 20, 20, 20, 8, 0])
    y = rng.poisson(np.tile(week, 12))
    r = forecast.run(y, 14, 0)
    assert r.model in ("holt_winters", "gradient_boosting")
    assert r.mean[6] < 4 and r.mean[0] > 15


def test_one_theft_does_not_bend_the_forecast():
    y = [10.0] * 60
    y[55] = 400
    assert forecast.run(y, 7, 0).mean.mean() < 15


def test_edges():
    assert forecast.run([], 10, 0).mean.sum() == 0
    assert forecast.run([0] * 30, 10, 0).mean.sum() == 0
    assert forecast.runout(5, np.zeros(10), 0) == (None, None, None)
    assert forecast.runout(0, np.ones(10), 0)[0] == 0
    assert len(forecast.run([3, 4, 5], 10, 0).mean) == 10


def test_reorder_rules():
    d = np.full(90, 10.0)
    p = reorder.plan(200, d, 2, 7, 21, 0.95, 50)
    assert p["reorder_point"] == 80 + p["safety_stock"] and not p["order_now"]
    assert p["order_qty"] % 50 == 0
    low = reorder.plan(60, d, 2, 7, 21, 0.95, 50)
    assert low["order_now"] and low["order_qty"] >= 220 and low["order_in_days"] == 0
    assert not reorder.plan(60, d, 2, 7, 21, 0.95, 50, on_order=250)["order_now"]
    assert reorder.plan(0, np.zeros(90), 0, 7, 21, 0.95, 1)["order_qty"] == 0
    assert reorder.plan(60, d, 2, 7, 21, 0.99, 1)["safety_stock"] > reorder.plan(60, d, 2, 7, 21, 0.9, 1)["safety_stock"]


def test_removal_limit():
    rng = np.random.default_rng(3)
    s = rng.integers(1, 6, 100)
    assert 6 < anomaly.robust_limit(s) < 20
