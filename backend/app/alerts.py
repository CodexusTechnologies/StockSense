"""Opening, closing and sending alerts."""
import logging
import queue
import smtplib
import ssl
import threading
from datetime import datetime, timezone
from email.message import EmailMessage

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import live
from .config import settings
from .db import session
from .messages import render
from .models import Alert, Bin, Device, Notification, User

log = logging.getLogger("stocksense.alerts")
LEVEL = {"INFO": 0, "MEDIUM": 1, "HIGH": 2}
SEVERITY = {"STOCK_LOW": "MEDIUM", "POWER_OUTAGE": "MEDIUM", "OVER_TEMPERATURE": "MEDIUM", "HIGH_HUMIDITY": "MEDIUM", "LOW_BATTERY": "MEDIUM",
            "UNUSUAL_REMOVAL": "MEDIUM", "PREDICTED_STOCKOUT": "MEDIUM", "EXPIRY_SOON": "MEDIUM", "DEVICE_OFFLINE": "MEDIUM", "DISCREPANCY": "MEDIUM"}
# One removal is one incident. Everything else is a state, open at most once.
INCIDENTS = {"ANOMALY_UNAUTHENTICATED_REMOVAL", "ANOMALY_BULK_REMOVAL", "ANOMALY_OFF_HOURS_REMOVAL", "UNUSUAL_REMOVAL"}

_outbox: queue.Queue = queue.Queue()


def item_names(b: Bin | None) -> dict:
    return {"en": b.item.name, "si": b.item.name_si, "ta": b.item.name_ta} if b and b.item else {}


def describe(a: Alert, lang="en") -> str:
    return render(a.type, a.params or {}, lang, item_names(a.bin))


def raise_alert(db: Session, type_: str, device: Device | None, bin_: Bin | None, when: datetime, movement_id=None, **params) -> Alert | None:
    tenant_id = (bin_ or device).tenant_id
    device = device or bin_.device
    if type_ not in INCIDENTS:
        open_ = db.scalar(select(Alert).where(Alert.tenant_id == tenant_id, Alert.type == type_, Alert.status != "resolved",
                                              Alert.device_id == device.id, Alert.bin_id == (bin_.id if bin_ else None)).limit(1))
        if open_:
            return None
    params.setdefault("node", device.name)
    if bin_:
        params.setdefault("bin", bin_.label)
        params.setdefault("item", bin_.item.name if bin_.item else None)
    a = Alert(tenant_id=tenant_id, device_id=device.id, bin_id=bin_.id if bin_ else None, movement_id=movement_id, type=type_,
              severity=SEVERITY.get(type_, "HIGH"), time=when, params=params)
    db.add(a)
    db.flush()
    db.info.setdefault("after_commit", []).append(lambda aid=a.id, t=tenant_id, ty=type_, s=a.severity: (live.publish(t, "alert", id=aid, type=ty, severity=s), _outbox.put(aid)))
    return a


def close_alerts(db: Session, types: tuple[str, ...], device_id=None, bin_id=None):
    q = select(Alert).where(Alert.type.in_(types), Alert.status != "resolved")
    q = q.where(Alert.bin_id == bin_id) if bin_id else q.where(Alert.device_id == device_id, Alert.bin_id.is_(None))
    for a in db.scalars(q).unique():
        a.status, a.resolution, a.resolved_at = "resolved", "auto", datetime.now(timezone.utc)


def after_commit(db: Session):
    for f in db.info.pop("after_commit", []):
        f()


# ------------------------------------------------------------------- channels
def send_email(to: str, subject: str, body: str):
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = settings.smtp_from, to, subject
    m.set_content(body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as s:
        if settings.smtp_tls:
            s.starttls(context=ssl.create_default_context())
        if settings.smtp_user:
            s.login(settings.smtp_user, settings.smtp_password)
        s.send_message(m)


def send_sms(to: str, _subject: str, body: str):
    unicode_ = {} if body.isascii() else {"type": "unicode"}
    r = httpx.post(settings.sms_url, timeout=10, data={"user_id": settings.sms_user_id, "api_key": settings.sms_api_key,
                                                       "sender_id": settings.sms_sender_id, "to": to.lstrip("+"), "message": body, **unicode_})
    r.raise_for_status()


def send_whatsapp(to: str, _subject: str, body: str):
    # WhatsApp only allows business-initiated messages through an approved template
    r = httpx.post(f"{settings.whatsapp_url}/{settings.whatsapp_phone_id}/messages", timeout=10, headers={"Authorization": f"Bearer {settings.whatsapp_token}"},
                   json={"messaging_product": "whatsapp", "to": to.lstrip("+"), "type": "template",
                         "template": {"name": settings.whatsapp_template, "language": {"code": "en"},
                                      "components": [{"type": "body", "parameters": [{"type": "text", "text": body}]}]}})
    r.raise_for_status()


CHANNELS = {
    "email": (send_email, lambda: bool(settings.smtp_host)),
    "sms": (send_sms, lambda: bool(settings.sms_api_key)),
    "whatsapp": (send_whatsapp, lambda: bool(settings.whatsapp_token and settings.whatsapp_phone_id)),
}


def channel_status() -> dict[str, bool]:
    return {k: ready() for k, (_, ready) in CHANNELS.items()}


def deliver(alert_id: int):
    with session() as db:
        a = db.get(Alert, alert_id)
        if not a:
            return
        for u in db.scalars(select(User).where(User.tenant_id == a.tenant_id, User.active)):
            if LEVEL[a.severity] < LEVEL.get(u.notify_min, 2):
                continue
            text = describe(a, u.language)
            for ch, on, to in (("email", u.notify_email, u.email), ("sms", u.notify_sms, u.phone), ("whatsapp", u.notify_whatsapp, u.phone)):
                if not on or not to:
                    continue
                fn, ready = CHANNELS[ch]
                n = Notification(alert_id=a.id, channel=ch, target=to, status="not_set_up")
                if ready():
                    try:
                        fn(to, f"StockSense: {text}", text)
                        n.status = "sent"
                    except Exception as e:
                        n.status, n.detail = "failed", f"{type(e).__name__}: {e}"[:300]
                        log.warning("%s to user %s failed: %s", ch, u.id, type(e).__name__)
                db.add(n)


def _worker():
    while True:
        aid = _outbox.get()
        if aid is None:
            return
        try:
            deliver(aid)
        except Exception:
            log.exception("could not deliver alert %s", aid)


def start_worker():
    threading.Thread(target=_worker, name="alerts", daemon=True).start()


def stop_worker():
    _outbox.put(None)
