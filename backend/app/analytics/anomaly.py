"""Spots removals that are far larger than normal for the bin, even with a valid card."""
import numpy as np
from sqlalchemy import select

from ..models import Movement


def robust_limit(sizes) -> float:
    """Median plus six robust standard deviations of past removal sizes."""
    s = np.asarray(sizes, float)
    med = np.median(s)
    mad = 1.4826 * np.median(np.abs(s - med))
    return float(med + 6 * max(mad, 0.25 * med, 1.0))


def unusual_removal(db, b, m) -> int | None:
    """Returns the normal removal size when `m` is unusual, otherwise None."""
    past = list(db.scalars(select(Movement.delta_qty).where(Movement.bin_id == b.id, Movement.id != m.id, Movement.item_id == b.item_id, Movement.delta_qty < 0, Movement.authorised)
                           .order_by(Movement.time.desc()).limit(200)))
    if len(past) < 20:
        return None  # not enough history to judge
    sizes = [-x for x in past]
    return round(float(np.median(sizes))) if -m.delta_qty > robust_limit(sizes) else None
