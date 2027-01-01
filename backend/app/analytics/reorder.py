"""When to order and how much."""
import math
from statistics import NormalDist

import numpy as np


def plan(qty: int, mean: np.ndarray, sigma: float, lead_days: int, cover_days: int, service: float, pack: int, on_order: int = 0) -> dict:
    """Periodic daily review.

    safety stock   z x sigma x sqrt(lead + 1)
    reorder point  demand over (lead + 1) days + safety stock
    order size     enough to last lead + cover days, plus safety stock, less what is here or coming
    """
    service = min(max(service, 0.5), 0.999)
    L = lead_days + 1
    safety = NormalDist().inv_cdf(service) * sigma * math.sqrt(L)
    need = float(mean[:L].sum())
    point = math.ceil(need + safety)
    position = max(qty, 0) + on_order
    target = float(mean[: lead_days + cover_days].sum()) + safety
    pack = max(1, pack)
    order = math.ceil(max(0.0, target - position) / pack) * pack
    # First day on which stock in hand would fall to the reorder point
    left = position - np.cumsum(mean)
    below = np.nonzero(left <= point)[0]
    days = 0 if position <= point else (int(below[0]) + 1 if len(below) else None)
    return {"safety_stock": math.ceil(safety), "reorder_point": point, "order_qty": order, "order_in_days": days, "order_now": position <= point and order > 0}
