"""Everything about stock: overview, bins, movements, alerts, climate, forecasts, orders, reports."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from .. import live, reports, schemas
from ..alerts import after_commit, close_alerts, describe
from ..analytics import service
from ..db import get_db
from ..models import Alert, Bin, Device, EnvReading, Forecast, Movement, PurchaseOrder, Site, User
from ..security import audit, current_user, need

r = APIRouter()
UTC = timezone.utc


def own(db: Session, model, pk, u: User):
    x = db.get(model, pk)
    if not x or x.tenant_id != u.tenant_id:
        raise HTTPException(404, "Not found")
    return x


def bin_json(b: Bin, fc: dict | None = None) -> dict:
    i, d = b.item, b.device
    full = b.full_qty or max(b.min_qty * 4, b.qty or 0, 1)
    level = "fault" if b.fault else "empty" if b.qty is not None and b.qty <= 0 and i else "low" if i and b.qty is not None and b.qty <= b.min_qty else "ok"
    return {"id": b.id, "label": b.label, "channel": b.channel, "device_id": d.id, "node": d.name, "site_id": d.site_id, "site": d.site.name, "online": d.online, "tag_uid": b.tag_uid,
            "item": {"id": i.id, "sku": i.sku, "name": i.name, "name_si": i.name_si, "name_ta": i.name_ta, "unit": i.unit, "unit_weight_g": i.unit_weight_g, "unit_price": i.unit_price,
                     "supplier": i.supplier, "lead_time_days": i.lead_time_days} if i else None,
            "qty": b.qty, "book_qty": b.book_qty, "net_g": round(b.net_g, 1), "full_qty": full, "min_qty": b.min_qty, "bulk_qty": b.bulk_qty, "capacity_g": b.capacity_g, "fill": round(min(1, max(0, (b.qty or 0) / full)), 3),
            "level": level, "batch_no": b.batch_no, "expiry_date": b.expiry_date, "state_time": b.state_time,
            "days_left": (fc or {}).get("days_left"), "runout_date": (fc or {}).get("runout_date"), "per_day": (fc or {}).get("per_day")}


def alert_json(a: Alert, lang: str) -> dict:
    return {"id": a.id, "type": a.type, "severity": a.severity, "time": a.time, "status": a.status, "resolution": a.resolution, "note": a.note, "handled_by": a.handled_by, "resolved_at": a.resolved_at,
            "text": describe(a, lang), "bin_id": a.bin_id, "bin": a.bin.label if a.bin else None, "node": a.device.name if a.device else None, "site": a.device.site.name if a.device else None,
            "delay_s": round((a.received - a.time).total_seconds(), 1)}


@r.get("/overview")
def overview(site_id: int | None = None, u: User = Depends(current_user), db: Session = Depends(get_db)):
    bins = [b for b in db.scalars(select(Bin).where(Bin.tenant_id == u.tenant_id)) if site_id in (None, b.device.site_id)]
    fc = {f.bin_id: f.data for f in db.scalars(select(Forecast).where(Forecast.bin_id.in_([b.id for b in bins])))}
    devs = [d for d in db.scalars(select(Device).where(Device.tenant_id == u.tenant_id).order_by(Device.id)) if site_id in (None, d.site_id)]
    start = datetime.now(UTC) - timedelta(days=30)
    rep = reports.build(db, u.tenant_id, start, datetime.now(UTC), site_id)
    alerts = [a for a in db.scalars(select(Alert).where(Alert.tenant_id == u.tenant_id, Alert.status != "resolved").order_by(Alert.time.desc()).limit(200)) if site_id in (None, a.device.site_id if a.device else None)]
    out = [bin_json(b, fc.get(b.id)) for b in bins]
    out.sort(key=lambda b: (b["site"], b["node"], b["channel"]))
    return {"bins": out, "devices": [device_json(d) for d in devs], "alerts": [alert_json(a, u.language) for a in alerts[:30]], "daily": rep["daily"], "totals": rep["totals"],
            "open_alerts": len(alerts), "high_alerts": sum(a.severity == "HIGH" for a in alerts), "currency": rep["currency"],
            "reorder_now": sum(bool((fc.get(b.id) or {}).get("order_now")) for b in bins)}


def device_json(d: Device) -> dict:
    return {"id": d.id, "device_id": d.device_id, "name": d.name, "site_id": d.site_id, "site": d.site.name, "online": d.online, "last_seen": d.last_seen, "firmware": d.firmware,
            "temperature_c": d.temperature_c, "humidity_pct": d.humidity_pct, "mains": d.mains, "battery_pct": d.battery_pct, "rssi": d.rssi, "queued": d.queued, "interval_s": d.interval_s,
            "waiting_for_claim": d.claim_hash is not None, "temp_max_c": d.site.temp_max_c, "hum_max_pct": d.site.hum_max_pct}


@r.get("/bins/{bin_id}")
def bin_detail(bin_id: int, hours: int = Query(168, ge=1, le=8760), u: User = Depends(current_user), db: Session = Depends(get_db)):
    b = own(db, Bin, bin_id, u)
    f = db.get(Forecast, b.id)
    # About 300 points whatever the period, so a year loads as fast as a day
    bucket = max(60, hours * 3600 // 300)
    rows = db.execute(text("""SELECT to_timestamp(floor(extract(epoch FROM time) / :w) * :w) AS t, (array_agg(qty ORDER BY time DESC))[1] AS qty, avg(net_g) AS g
                              FROM readings WHERE bin_id = :b AND time > :s GROUP BY 1 ORDER BY 1"""), {"w": bucket, "b": b.id, "s": datetime.now(UTC) - timedelta(hours=hours)})
    return {**bin_json(b, f.data if f else None), "series": [{"time": t, "qty": q, "net_g": round(float(g), 1)} for t, q, g in rows], "forecast": f.data if f else None}


@r.post("/bins/{bin_id}/count")
def stock_count(bin_id: int, c: schemas.CountIn, u: User = Depends(need("manager")), db: Session = Depends(get_db)):
    """A person counted the bin. Makes the record match and closes open differences."""
    b = own(db, Bin, bin_id, u)
    old, b.book_qty = b.book_qty, c.qty
    close_alerts(db, ("DISCREPANCY",), bin_id=b.id)
    audit(db, u, "stock count", f"{b.label}: record {old} -> {c.qty}. {c.note}")
    db.commit()
    return {"counted": c.qty, "measured": b.qty, "difference": (b.qty or 0) - c.qty}


@r.get("/movements")
def movements(bin_id: int | None = None, site_id: int | None = None, kind: str = Query("all", pattern="^(all|in|out|unauthorised)$"), days: int = Query(30, ge=1, le=3650),
              before: int | None = None, limit: int = Query(100, ge=1, le=500), u: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(Movement).where(Movement.tenant_id == u.tenant_id, Movement.time > datetime.now(UTC) - timedelta(days=days))
    if bin_id:
        q = q.where(Movement.bin_id == bin_id)
    if site_id:
        q = q.join(Bin, Bin.id == Movement.bin_id).join(Device, Device.id == Bin.device_id).where(Device.site_id == site_id)
    q = {"in": q.where(Movement.delta_qty > 0), "out": q.where(Movement.delta_qty < 0), "unauthorised": q.where(Movement.authorised.is_(False))}.get(kind, q)
    if before:
        b = own(db, Movement, before, u)
        q = q.where((Movement.time < b.time) | ((Movement.time == b.time) & (Movement.id < b.id)))
    rows = list(db.scalars(q.order_by(Movement.time.desc(), Movement.id.desc()).limit(limit + 1)).unique())
    return {"rows": [{"id": m.id, "time": m.time, "event": m.event, "bin_id": m.bin_id, "bin": m.bin.label, "site": m.bin.device.site.name, "item": bin_json(m.bin)["item"], "delta_qty": m.delta_qty, "qty_after": m.qty_after,
                      "delta_g": m.delta_g, "holder": m.holder, "badge_uid": m.badge_uid, "authorised": m.authorised, "value": m.value} for m in rows[:limit]], "more": len(rows) > limit}


@r.get("/alerts")
def alerts(status: str = Query("open", pattern="^(open|resolved|all)$"), limit: int = Query(200, ge=1, le=500), u: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(Alert).where(Alert.tenant_id == u.tenant_id)
    q = q.where(Alert.status != "resolved") if status == "open" else q.where(Alert.status == "resolved") if status == "resolved" else q
    return [alert_json(a, u.language) for a in db.scalars(q.order_by(Alert.time.desc()).limit(limit)).unique()]


@r.post("/alerts/{alert_id}/seen")
def seen(alert_id: int, u: User = Depends(need("manager")), db: Session = Depends(get_db)):
    a = own(db, Alert, alert_id, u)
    if a.status == "open":
        a.status, a.handled_by = "seen", u.name
        db.commit()
        live.publish(u.tenant_id, "alert", id=a.id)
    return alert_json(a, u.language)


@r.post("/alerts/{alert_id}/resolve")
def resolve(alert_id: int, x: schemas.ResolveIn, u: User = Depends(need("manager")), db: Session = Depends(get_db)):
    a = own(db, Alert, alert_id, u)
    if a.status == "resolved":
        raise HTTPException(409, "This alert is already closed")
    a.status, a.resolution, a.note, a.handled_by, a.resolved_at = "resolved", x.resolution, x.note, u.name, datetime.now(UTC)
    m = db.get(Movement, a.movement_id) if a.movement_id else None
    if m and not m.authorised and a.bin and a.bin.book_qty is not None:
        # Either way the units are no longer expected in the bin. "loss" keeps them in the loss figures.
        a.bin.book_qty += m.delta_qty
    audit(db, u, "close alert", f"{a.type} #{a.id}: {x.resolution}")
    db.commit()
    live.publish(u.tenant_id, "alert", id=a.id)
    return alert_json(a, u.language)


@r.get("/environment")
def environment(hours: int = Query(24, ge=1, le=2160), u: User = Depends(current_user), db: Session = Depends(get_db)):
    bucket = max(60, hours * 3600 // 200)
    out = []
    for d in db.scalars(select(Device).where(Device.tenant_id == u.tenant_id).order_by(Device.id)):
        rows = db.execute(text("""SELECT to_timestamp(floor(extract(epoch FROM time) / :w) * :w) AS t, avg(temperature_c), avg(humidity_pct), max(temperature_c), max(humidity_pct)
                                  FROM env_readings WHERE device_id = :d AND time > :s GROUP BY 1 ORDER BY 1"""), {"w": bucket, "d": d.id, "s": datetime.now(UTC) - timedelta(hours=hours)}).all()
        n = lambda v: None if v is None else round(float(v), 1)
        over = db.scalar(select(func.count()).select_from(EnvReading).where(EnvReading.device_id == d.id, EnvReading.time > datetime.now(UTC) - timedelta(hours=hours),
                                                                            (EnvReading.temperature_c > d.site.temp_max_c) | (EnvReading.humidity_pct > d.site.hum_max_pct)))
        total = db.scalar(select(func.count()).select_from(EnvReading).where(EnvReading.device_id == d.id, EnvReading.time > datetime.now(UTC) - timedelta(hours=hours)))
        out.append({**device_json(d), "series": [{"time": t, "temp": n(a), "hum": n(b)} for t, a, b, _, _ in rows], "peak_temp": n(max((x[3] for x in rows if x[3] is not None), default=None)),
                    "peak_hum": n(max((x[4] for x in rows if x[4] is not None), default=None)), "over_limit_pct": round(100 * over / total, 1) if total else 0})
    return out


@r.get("/reorder")
def reorder_list(u: User = Depends(current_user), db: Session = Depends(get_db)):
    out = []
    for b in db.scalars(select(Bin).where(Bin.tenant_id == u.tenant_id, Bin.item_id.is_not(None))):
        f = db.get(Forecast, b.id)
        if f:
            k = {x: f.data[x] for x in ("per_day", "days_left", "runout_date", "runout_early", "runout_late", "reorder_point", "safety_stock", "order_qty", "order_in_days", "order_by", "order_now", "on_order", "model", "error_pct")}
            out.append({**bin_json(b), **k, "cost": round(k["order_qty"] * b.item.unit_price, 2)})
    return sorted(out, key=lambda x: (not x["order_now"], x["order_in_days"] if x["order_in_days"] is not None else 999))


@r.post("/forecast/run")
def run_forecasts(u: User = Depends(need("manager")), db: Session = Depends(get_db)):
    n = 0
    for b in list(db.scalars(select(Bin).where(Bin.tenant_id == u.tenant_id))):
        n += service.compute(db, b) is not None
    db.commit()
    after_commit(db)
    return {"updated": n}


def order_json(o: PurchaseOrder) -> dict:
    return {"id": o.id, "time": o.time, "item": o.item.name, "sku": o.item.sku, "supplier": o.item.supplier, "bin": o.bin.label if o.bin else None, "bin_id": o.bin_id, "qty": o.qty, "cost": o.cost, "status": o.status, "created_by": o.created_by}


@r.get("/orders")
def orders(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return [order_json(o) for o in db.scalars(select(PurchaseOrder).where(PurchaseOrder.tenant_id == u.tenant_id).order_by(PurchaseOrder.time.desc()).limit(200))]


@r.post("/orders", status_code=201)
def create_order(x: schemas.OrderIn, u: User = Depends(need("manager")), db: Session = Depends(get_db)):
    """Records an order the business has placed. StockSense does not contact the supplier."""
    b = own(db, Bin, x.bin_id, u)
    if not b.item:
        raise HTTPException(409, "This bin has no item")
    o = PurchaseOrder(tenant_id=u.tenant_id, bin_id=b.id, item_id=b.item_id, qty=x.qty, cost=round(x.qty * b.item.unit_price, 2), created_by=u.name)
    db.add(o)
    db.flush()
    audit(db, u, "order", f"{x.qty} x {b.item.sku}")
    service.compute(db, b)
    db.commit()
    after_commit(db)
    return order_json(o)


@r.patch("/orders/{order_id}")
def update_order(order_id: int, x: schemas.OrderPatch, u: User = Depends(need("manager")), db: Session = Depends(get_db)):
    o = own(db, PurchaseOrder, order_id, u)
    if o.status != "ordered":
        raise HTTPException(409, f"This order is already {o.status}")
    o.status = x.status
    db.flush()
    if o.bin:
        service.compute(db, o.bin)
    db.commit()
    after_commit(db)
    return order_json(o)


@r.get("/reports/stock")
def stock_report(start: str | None = Query(None, pattern=r"^\d{4}-\d\d-\d\d$"), end: str | None = Query(None, pattern=r"^\d{4}-\d\d-\d\d$"), site_id: int | None = None,
                 format: str = Query("json", pattern="^(json|csv|xlsx|pdf)$"), u: User = Depends(current_user), db: Session = Depends(get_db)):
    if site_id:
        own(db, Site, site_id, u)
    try:
        s, e = reports.period(start, end)
    except ValueError as x:
        raise HTTPException(422, "Not a calendar date") from x
    if s >= e:
        raise HTTPException(422, "The start date must be before the end date")
    rep = reports.build(db, u.tenant_id, s, e, site_id)
    if format == "json":
        return rep
    fn, mime = {"csv": (reports.to_csv, "text/csv"), "xlsx": (reports.to_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"), "pdf": (reports.to_pdf, "application/pdf")}[format]
    return Response(fn(rep), media_type=mime, headers={"Content-Disposition": f'attachment; filename="stock-report-{s.date()}.{format}"'})
