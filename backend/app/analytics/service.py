"""Reads history from the database, runs the models and stores the result."""
import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..alerts import after_commit, close_alerts, raise_alert
from ..db import SessionLocal
from ..models import Bin, Forecast, Movement, PurchaseOrder
from . import forecast, reorder

log = logging.getLogger("stocksense.analytics")
HORIZON = 90


def daily_use(db: Session, b: Bin, days=180) -> tuple[list[float], "datetime.date"]:
    """Units taken per local day, whole days only, today excluded. Theft counts: the stock is gone either way."""
    tz = b.device.site.timezone
    today = datetime.now(ZoneInfo(tz)).date()
    day = func.date(func.timezone(tz, Movement.time))
    rows = dict(db.execute(select(day, func.sum(-Movement.delta_qty)).where(Movement.bin_id == b.id, Movement.item_id == b.item_id, Movement.delta_qty < 0,
                                                                           Movement.time > datetime.now(timezone.utc) - timedelta(days=days)).group_by(day)).all())
    if not rows:
        return [], today
    first = min(rows)
    n = (today - first).days
    return [float(rows.get(first + timedelta(days=i), 0)) for i in range(n)], first


def compute(db: Session, b: Bin) -> dict | None:
    if not b.item or b.qty is None:
        return None
    y, first = daily_use(db, b)
    tz = ZoneInfo(b.device.site.timezone)
    today = datetime.now(tz).date()
    r = forecast.run(y, HORIZON, first.weekday())
    exp, early, late = forecast.runout(b.qty, r.mean, r.sigma)
    on_order = db.scalar(select(func.coalesce(func.sum(PurchaseOrder.qty), 0)).where(PurchaseOrder.bin_id == b.id, PurchaseOrder.status == "ordered"))
    it = b.item
    p = reorder.plan(b.qty, r.mean, r.sigma, it.lead_time_days, it.cover_days, it.service_level, it.pack_size, int(on_order))
    on = lambda d: (today + timedelta(days=int(d))).isoformat() if d is not None else None
    data = {
        "model": r.model, "error_pct": r.error_pct, "scores": r.scores, "history_days": len(y),
        "per_day": round(float(r.mean[:14].mean()), 2), "days_left": exp, "runout_date": on(exp), "runout_early": on(early), "runout_late": on(late),
        "history": [{"date": (first + timedelta(days=i)).isoformat(), "used": v} for i, v in enumerate(y)][-60:],
        "forecast": [{"date": (today + timedelta(days=i)).isoformat(), "used": round(float(v), 2), "stock": round(max(0.0, b.qty - float(c)), 1),
                      "low": round(max(0.0, b.qty - float(c) - 1.2816 * r.sigma * (i + 1) ** 0.5), 1), "high": round(max(0.0, min(b.qty, b.qty - float(c) + 1.2816 * r.sigma * (i + 1) ** 0.5)), 1)}
                     for i, (v, c) in enumerate(zip(r.mean[:30], np.cumsum(r.mean[:30])))],
        "on_order": int(on_order), "order_by": on(p["order_in_days"]), **p,
    }
    f = db.get(Forecast, b.id) or Forecast(bin_id=b.id)
    f.time, f.data = datetime.now(timezone.utc), data
    db.add(f)
    if exp is not None and len(y) >= 14 and b.qty > b.min_qty and exp < it.lead_time_days and not on_order:
        raise_alert(db, "PREDICTED_STOCKOUT", None, b, datetime.now(timezone.utc), date=on(exp), qty=b.qty)
    elif exp is None or exp > it.lead_time_days + 1 or on_order:
        close_alerts(db, ("PREDICTED_STOCKOUT",), bin_id=b.id)
    return data


def compute_all():
    with SessionLocal() as db:
        ids = list(db.scalars(select(Bin.id)))
    for i in ids:
        with SessionLocal() as db:
            try:
                b = db.get(Bin, i)
                if b:
                    compute(db, b)
                    db.commit()
                    after_commit(db)
            except Exception:
                db.rollback()
                log.exception("forecast for bin %s failed", i)
