"""Turns node messages into database rows. Called for every MQTT message."""
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from . import live
from .alerts import close_alerts, raise_alert
from .analytics.anomaly import unusual_removal
from .models import Badge, Bin, Command, Device, EnvReading, Movement, Reading, SeenMessage

log = logging.getLogger("stocksense.ingest")
MOVES = {"STOCK_ADDED", "STOCK_REMOVED", "ANOMALY_UNAUTHENTICATED_REMOVAL", "ANOMALY_BULK_REMOVAL", "ANOMALY_OFF_HOURS_REMOVAL"}
UTC = timezone.utc


class BadMessage(ValueError):
    pass


def _time(msg) -> datetime:
    t = datetime.fromisoformat(msg["timestamp"].replace("Z", "+00:00"))
    now = datetime.now(UTC)
    # A node that has never seen a time server can be wrong: never store the future
    return now if t > now + timedelta(minutes=5) else t


def _num(v, lo, hi):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi else None


def _round(v):
    return round(v, 1) if isinstance(v, (int, float)) else None


def handle(db: Session, topic: str, msg: dict):
    parts = topic.split("/")
    if len(parts) < 5 or parts[0] != "stocksense" or not isinstance(msg, dict):
        raise BadMessage("unexpected topic or payload")
    tenant, site, dev_id, kind = parts[1], parts[2], parts[3], "/".join(parts[4:])
    d = db.scalar(select(Device).where(Device.device_id == dev_id))
    if not d or d.site.slug != site:
        raise BadMessage(f"unknown device {dev_id}")
    from .models import Tenant

    if db.get(Tenant, d.tenant_id).slug != tenant:
        raise BadMessage("device belongs to another tenant")
    {"telemetry": telemetry, "events": event, "status": status, "cmd/response": response}.get(kind, lambda *a: None)(db, d, msg)


def _first_time(db: Session, d: Device, msg) -> bool:
    seq = msg.get("seq")
    if not isinstance(seq, int):
        raise BadMessage("no sequence number")
    new = db.scalar(insert(SeenMessage).values(device_id=d.id, seq=seq).on_conflict_do_nothing().returning(SeenMessage.seq))
    return new is not None


def _common(db: Session, d: Device, msg, t: datetime):
    """Update the live state of the node, unless this is old data from its offline queue."""
    came_back = not d.online
    d.online = True
    if d.last_seen and t < d.last_seen:
        return False
    d.last_seen = t
    d.firmware = str(msg.get("firmware_version", ""))[:20]
    env, pw, link = msg.get("environment") or {}, msg.get("power") or {}, msg.get("link") or {}
    d.temperature_c, d.humidity_pct = _num(env.get("temperature_c"), -40, 125), _num(env.get("humidity_pct"), 0, 100)
    d.mains = bool(pw.get("mains_connected", True))
    b = _num(pw.get("battery_percentage"), 0, 100)
    d.battery_pct = int(b) if b is not None else None
    d.rssi, d.queued = link.get("rssi_dbm"), int(link.get("queued") or 0)
    if came_back:
        close_alerts(db, ("DEVICE_OFFLINE",), device_id=d.id)
    return True


def telemetry(db: Session, d: Device, msg):
    if not _first_time(db, d, msg):
        return
    t = _time(msg)
    fresh = _common(db, d, msg, t)
    env, pw = msg.get("environment") or {}, msg.get("power") or {}
    db.execute(insert(EnvReading).values(device_id=d.id, time=t, temperature_c=_num(env.get("temperature_c"), -40, 125), humidity_pct=_num(env.get("humidity_pct"), 0, 100),
                                         battery_pct=d.battery_pct if fresh else None, mains=pw.get("mains_connected")).on_conflict_do_nothing())
    bins = {b.channel: b for b in db.scalars(select(Bin).where(Bin.device_id == d.id))}
    out = []
    for s in msg.get("bins", []):
        b = bins.get(s.get("channel"))
        g = _num(s.get("net_weight_g"), -1e6, 1e6)
        if not b or g is None:
            continue
        q = s.get("quantity")
        db.execute(insert(Reading).values(bin_id=b.id, time=t, net_g=g, qty=q).on_conflict_do_nothing())
        if fresh and not (b.state_time and t < b.state_time):
            b.net_g, b.fault, b.state_time = g, bool(s.get("fault")), t
            if s.get("stable") and not b.fault and q is not None:
                if b.qty is not None and q != b.qty:
                    _unexplained(db, b, q, t)
                b.qty = q
                if b.book_qty is None:
                    b.book_qty = q
                _stock_level(db, b, t)
            out.append({"id": b.id, "qty": b.qty, "net_g": b.net_g, "fault": b.fault})
    if fresh:
        _later(db, d.tenant_id, "state", device={"id": d.id, "online": True, "temperature_c": d.temperature_c, "humidity_pct": d.humidity_pct, "mains": d.mains,
                                                 "battery_pct": d.battery_pct, "queued": d.queued, "last_seen": d.last_seen}, bins=out)


def _unexplained(db: Session, b: Bin, q: int, t: datetime):
    """The count changed but no movement was reported, for example while the node was unplugged."""
    diff = q - b.qty
    if abs(diff) < max(2, round(0.02 * max(b.qty, q))):
        return  # one unit of rounding is not stock
    m = Movement(tenant_id=b.tenant_id, bin_id=b.id, item_id=b.item_id, time=t, event="UNEXPLAINED", delta_qty=diff, qty_after=q,
                 delta_g=diff * (b.item.unit_weight_g if b.item else 0), authorised=diff > 0, value=abs(diff) * (b.item.unit_price if b.item else 0))
    db.add(m)
    db.flush()
    if diff < 0:
        raise_alert(db, "DISCREPANCY", None, b, t, movement_id=m.id, qty=q, book=b.book_qty)


def _stock_level(db: Session, b: Bin, t: datetime):
    if b.qty is None or not b.item:
        return
    if b.qty <= 0:
        raise_alert(db, "STOCK_OUT", None, b, t, qty=0)
    elif b.qty <= b.min_qty:
        raise_alert(db, "STOCK_LOW", None, b, t, qty=b.qty)
        close_alerts(db, ("STOCK_OUT",), bin_id=b.id)
    else:
        close_alerts(db, ("STOCK_LOW", "STOCK_OUT", "PREDICTED_STOCKOUT"), bin_id=b.id)


def event(db: Session, d: Device, msg):
    if not _first_time(db, d, msg):
        return
    t, e, data = _time(msg), msg.get("event_type"), msg.get("data") or {}
    fresh = _common(db, d, msg, t)
    ch = msg.get("channel") or 0
    b = db.scalar(select(Bin).where(Bin.device_id == d.id, Bin.channel == ch)) if ch else None
    uid = data.get("rfid_uid") or ""
    if e in MOVES and b:
        dq, qa = int(data.get("quantity_delta", 0)), int(data.get("quantity_after", 0))
        badge = db.scalar(select(Badge).where(Badge.tenant_id == d.tenant_id, Badge.uid == uid)) if uid else None
        ok = e != "ANOMALY_UNAUTHENTICATED_REMOVAL"
        m = Movement(tenant_id=d.tenant_id, bin_id=b.id, item_id=b.item_id, time=t, event=e, delta_qty=dq, qty_after=qa, delta_g=float(data.get("delta_weight_g", 0)),
                     badge_uid=uid, holder=badge.holder if badge else "", authorised=ok, value=abs(dq) * (b.item.unit_price if b.item else 0))
        db.add(m)
        db.flush()
        if ok:
            b.book_qty = (b.book_qty if b.book_qty is not None else qa - dq) + dq
        if not (b.state_time and t < b.state_time):
            b.qty, b.net_g, b.state_time = qa, float(data.get("weight_after_g", b.net_g)), t
            _stock_level(db, b, t)
        common = dict(movement_id=m.id, taken=-dq, qty=qa, who=badge.holder if badge else None)
        if e.startswith("ANOMALY"):
            raise_alert(db, e, None, b, t, **common)
        elif dq < 0:
            usual = unusual_removal(db, b, m)
            if usual is not None:
                raise_alert(db, "UNUSUAL_REMOVAL", None, b, t, usual=usual, **common)
        _later(db, d.tenant_id, "movement", id=m.id, bin_id=b.id, qty=b.qty, net_g=b.net_g, delta=dq, authorised=ok)
    elif e == "BADGE_SCAN":
        known = db.scalar(select(Badge).where(Badge.tenant_id == d.tenant_id, Badge.uid == uid))
        bin_tag = None if known else db.scalar(select(Bin).where(Bin.tenant_id == d.tenant_id, Bin.tag_uid == uid, Bin.tag_uid != ""))
        _later(db, d.tenant_id, "badge", uid=uid, holder=known.holder if known else None, bin_id=bin_tag.id if bin_tag else None, device_id=d.id)
    elif e in ("OVER_TEMPERATURE", "HIGH_HUMIDITY", "POWER_OUTAGE", "LOW_BATTERY", "SENSOR_FAULT", "OVERLOAD"):
        env, pw = msg.get("environment") or {}, msg.get("power") or {}
        raise_alert(db, e, d, b, t, temp=_round(env.get("temperature_c")), hum=_round(env.get("humidity_pct")), batt=pw.get("battery_percentage"))
        if b and fresh and e == "SENSOR_FAULT":
            b.fault = True
    elif e == "ENV_NORMAL":
        close_alerts(db, ("OVER_TEMPERATURE", "HIGH_HUMIDITY"), device_id=d.id)
    elif e == "POWER_RESTORED":
        close_alerts(db, ("POWER_OUTAGE", "LOW_BATTERY"), device_id=d.id)
    elif e == "SENSOR_RECOVERED" and b:
        b.fault = False
        close_alerts(db, ("SENSOR_FAULT",), bin_id=b.id)
    # STOCK_LOW and STOCK_OUT from the node are confirmed here by _stock_level()


def status(db: Session, d: Device, msg):
    online = msg.get("status") == "online"
    d.online = online
    if online:
        d.firmware = str(msg.get("firmware_version", d.firmware))[:20]
        d.last_seen = d.last_seen or datetime.now(UTC).replace(microsecond=0)  # node clocks count whole seconds
        close_alerts(db, ("DEVICE_OFFLINE",), device_id=d.id)
        from .mqtt import push_config

        db.info.setdefault("after_commit", []).append(lambda i=d.id: push_config(i))
    else:
        raise_alert(db, "DEVICE_OFFLINE", d, None, datetime.now(UTC))
    _later(db, d.tenant_id, "state", device={"id": d.id, "online": online}, bins=[])


def response(db: Session, d: Device, msg):
    c = db.get(Command, str(msg.get("command_id", "")))
    if c and c.device_id == d.id:
        c.status, c.detail = "ok" if msg.get("status") == "ok" else "error", str(msg.get("detail", ""))[:300]
        _later(db, d.tenant_id, "command", id=c.id, action=c.action, status=c.status, detail=c.detail, device_id=d.id)


def _later(db: Session, tenant: int, kind: str, **data):
    db.info.setdefault("after_commit", []).append(lambda: live.publish(tenant, kind, **data))
