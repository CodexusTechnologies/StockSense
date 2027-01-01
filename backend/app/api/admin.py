"""Sign-in, people, sites, items, bins, nodes, cards and firmware."""
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import mqtt, schemas
from ..alerts import channel_status
from ..config import settings
from ..db import get_db
from ..models import AuditLog, Badge, Bin, Command, Device, Firmware, Forecast, Item, Site, Tenant, User
from ..security import Limiter, audit, claim_hash, current_user, hash_password, make_token, need, new_claim, ota_public_key, sign_image, verify_password
from .stock import bin_json, device_json, own

r = APIRouter()
UTC = timezone.utc
login_limit, claim_limit = Limiter(8, 300), Limiter(10, 600)
MAX_IMAGE = 1_638_400  # size of an application slot in firmware/partitions.csv


def save(db: Session, what="record"):
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(409, f"That {what} already exists or is still in use") from e


def me_json(u: User, db: Session) -> dict:
    t = db.get(Tenant, u.tenant_id)
    return {"id": u.id, "email": u.email, "name": u.name, "role": u.role, "language": u.language, "phone": u.phone, "notify_email": u.notify_email, "notify_sms": u.notify_sms,
            "notify_whatsapp": u.notify_whatsapp, "notify_min": u.notify_min, "company": t.name, "currency": t.currency, "channels": channel_status()}


@r.post("/auth/login")
def login(x: schemas.Login, req: Request, db: Session = Depends(get_db)):
    key = f"{req.client.host}|{x.email}"
    login_limit.hit(key)
    u = db.scalar(select(User).where(User.email == x.email))
    if not verify_password(u.password_hash if u else None, x.password) or not u.active:
        raise HTTPException(401, "E-mail or password is not right")
    login_limit.clear(key)
    return {"token": make_token(u), "user": me_json(u, db)}


@r.get("/me")
def me(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return me_json(u, db)


@r.patch("/me")
def patch_me(x: schemas.MePatch, u: User = Depends(current_user), db: Session = Depends(get_db)):
    d = x.model_dump(exclude_none=True)
    old, new = d.pop("current_password", None), d.pop("new_password", None)
    token = None
    if new:
        if not verify_password(u.password_hash, old or ""):
            raise HTTPException(403, "The current password is not right")
        u.password_hash = hash_password(new)
        u.token_version += 1
        token = make_token(u)
    for k, v in d.items():
        setattr(u, k, v)
    db.commit()
    return {**me_json(u, db), **({"token": token} if token else {})}


# --------------------------------------------------------------------- people
def user_json(u: User):
    return {"id": u.id, "email": u.email, "name": u.name, "role": u.role, "active": u.active}


@r.get("/users")
def users(u: User = Depends(need("admin")), db: Session = Depends(get_db)):
    return [user_json(x) for x in db.scalars(select(User).where(User.tenant_id == u.tenant_id).order_by(User.name))]


@r.post("/users", status_code=201)
def add_user(x: schemas.UserIn, u: User = Depends(need("admin")), db: Session = Depends(get_db)):
    n = User(tenant_id=u.tenant_id, email=x.email, name=x.name, role=x.role, password_hash=hash_password(x.password))
    db.add(n)
    audit(db, u, "add user", x.email)
    save(db, "e-mail address")
    return user_json(n)


@r.patch("/users/{user_id}")
def edit_user(user_id: int, x: schemas.UserPatch, u: User = Depends(need("admin")), db: Session = Depends(get_db)):
    t = own(db, User, user_id, u)
    d = x.model_dump(exclude_none=True)
    if t.id == u.id and (d.get("role", "admin") != "admin" or d.get("active") is False):
        raise HTTPException(409, "You cannot remove your own admin access")
    if "password" in d:
        t.password_hash = hash_password(d.pop("password"))
        t.token_version += 1
    for k, v in d.items():
        setattr(t, k, v)
    audit(db, u, "edit user", t.email)
    db.commit()
    return user_json(t)


# ------------------------------------------------------------ sites and items
def row(x, *skip):
    return {c.name: getattr(x, c.name) for c in x.__table__.columns if c.name not in ("tenant_id", *skip)}


def resend(db: Session, device_ids):
    for i in set(device_ids):
        mqtt.push_config(i)


@r.get("/sites")
def sites(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return [row(x) for x in db.scalars(select(Site).where(Site.tenant_id == u.tenant_id).order_by(Site.id))]


@r.post("/sites", status_code=201)
def add_site(x: schemas.SiteIn, u: User = Depends(need("admin")), db: Session = Depends(get_db)):
    s = Site(tenant_id=u.tenant_id, **x.model_dump())
    db.add(s)
    audit(db, u, "add site", x.name)
    save(db, "site code")
    return row(s)


@r.put("/sites/{site_id}")
def edit_site(site_id: int, x: schemas.SiteIn, u: User = Depends(need("admin")), db: Session = Depends(get_db)):
    s = own(db, Site, site_id, u)
    if x.slug != s.slug and db.scalar(select(func.count()).select_from(Device).where(Device.site_id == s.id)):
        raise HTTPException(409, "The site code is part of every node's address and cannot change while nodes are installed")
    for k, v in x.model_dump().items():
        setattr(s, k, v)
    save(db, "site code")
    resend(db, db.scalars(select(Device.id).where(Device.site_id == s.id)))
    return row(s)


@r.get("/items")
def items(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return [row(x) for x in db.scalars(select(Item).where(Item.tenant_id == u.tenant_id).order_by(Item.name))]


@r.post("/items", status_code=201)
def add_item(x: schemas.ItemIn, u: User = Depends(need("manager")), db: Session = Depends(get_db)):
    i = Item(tenant_id=u.tenant_id, **x.model_dump())
    db.add(i)
    audit(db, u, "add item", x.sku)
    save(db, "SKU")
    return row(i)


@r.put("/items/{item_id}")
def edit_item(item_id: int, x: schemas.ItemIn, u: User = Depends(need("manager")), db: Session = Depends(get_db)):
    i = own(db, Item, item_id, u)
    for k, v in x.model_dump().items():
        setattr(i, k, v)
    audit(db, u, "edit item", x.sku)
    save(db, "SKU")
    resend(db, db.scalars(select(Bin.device_id).where(Bin.item_id == i.id)))
    return row(i)


@r.delete("/items/{item_id}", status_code=204)
def delete_item(item_id: int, u: User = Depends(need("admin")), db: Session = Depends(get_db)):
    i = own(db, Item, item_id, u)
    if db.scalar(select(func.count()).select_from(Bin).where(Bin.item_id == i.id)):
        raise HTTPException(409, "Take this item out of its bins first")
    db.delete(i)
    audit(db, u, "delete item", i.sku)
    db.commit()


# ----------------------------------------------------------------------- bins
def _bin(db: Session, x: schemas.BinIn, u: User) -> dict:
    own(db, Device, x.device_id, u)
    if x.item_id:
        own(db, Item, x.item_id, u)
    return x.model_dump()


@r.post("/bins", status_code=201)
def add_bin(x: schemas.BinIn, u: User = Depends(need("manager")), db: Session = Depends(get_db)):
    b = Bin(tenant_id=u.tenant_id, **_bin(db, x, u))
    db.add(b)
    audit(db, u, "add bin", x.label)
    save(db, "channel on this node")
    resend(db, [b.device_id])
    return bin_json(b)


@r.put("/bins/{bin_id}")
def edit_bin(bin_id: int, x: schemas.BinIn, u: User = Depends(need("manager")), db: Session = Depends(get_db)):
    b = own(db, Bin, bin_id, u)
    old = b.device_id
    if x.item_id != b.item_id:  # new contents: old counts and forecast no longer apply
        b.qty = b.book_qty = None
        f = db.get(Forecast, b.id)
        if f:
            db.delete(f)
    for k, v in _bin(db, x, u).items():
        setattr(b, k, v)
    audit(db, u, "edit bin", x.label)
    save(db, "channel on this node")
    db.refresh(b)
    resend(db, [old, b.device_id])
    return bin_json(b)


@r.delete("/bins/{bin_id}", status_code=204)
def delete_bin(bin_id: int, u: User = Depends(need("admin")), db: Session = Depends(get_db)):
    b = own(db, Bin, bin_id, u)
    d = b.device_id
    db.delete(b)
    audit(db, u, "delete bin", b.label)
    db.commit()
    resend(db, [d])


# ---------------------------------------------------------------- staff cards
@r.get("/badges")
def badges(u: User = Depends(need("manager")), db: Session = Depends(get_db)):
    return [row(x) for x in db.scalars(select(Badge).where(Badge.tenant_id == u.tenant_id).order_by(Badge.holder))]


@r.post("/badges", status_code=201)
def add_badge(x: schemas.BadgeIn, u: User = Depends(need("manager")), db: Session = Depends(get_db)):
    b = Badge(tenant_id=u.tenant_id, **x.model_dump())
    db.add(b)
    audit(db, u, "add card", x.holder)
    save(db, "card")
    resend(db, db.scalars(select(Device.id).where(Device.tenant_id == u.tenant_id)))
    return row(b)


@r.delete("/badges/{badge_id}", status_code=204)
def delete_badge(badge_id: int, u: User = Depends(need("manager")), db: Session = Depends(get_db)):
    b = own(db, Badge, badge_id, u)
    db.delete(b)
    audit(db, u, "remove card", b.holder)
    db.commit()
    resend(db, db.scalars(select(Device.id).where(Device.tenant_id == u.tenant_id)))


# ---------------------------------------------------------------------- nodes
@r.get("/devices")
def devices(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return [device_json(d) for d in db.scalars(select(Device).where(Device.tenant_id == u.tenant_id).order_by(Device.id))]


@r.post("/devices", status_code=201)
def add_device(x: schemas.DeviceIn, u: User = Depends(need("admin")), db: Session = Depends(get_db)):
    own(db, Site, x.site_id, u)
    code = new_claim()
    d = Device(tenant_id=u.tenant_id, **x.model_dump(), claim_hash=claim_hash(code), claim_expires=datetime.now(UTC) + timedelta(days=7))
    db.add(d)
    audit(db, u, "add node", x.device_id)
    save(db, "node")
    db.refresh(d)
    return {**device_json(d), "claim_code": code}


@r.patch("/devices/{pk}")
def edit_device(pk: int, x: schemas.DevicePatch, u: User = Depends(need("manager")), db: Session = Depends(get_db)):
    d = own(db, Device, pk, u)
    for k, v in x.model_dump(exclude_none=True).items():
        setattr(d, k, v)
    db.commit()
    resend(db, [d.id])
    return device_json(d)


@r.post("/devices/{pk}/claim")
def new_claim_code(pk: int, u: User = Depends(need("admin")), db: Session = Depends(get_db)):
    """A fresh code, for example after a factory reset."""
    d = own(db, Device, pk, u)
    code = new_claim()
    d.claim_hash, d.claim_expires = claim_hash(code), datetime.now(UTC) + timedelta(days=7)
    audit(db, u, "new claim code", d.device_id)
    db.commit()
    return {"claim_code": code}


@r.delete("/devices/{pk}", status_code=204)
def delete_device(pk: int, u: User = Depends(need("admin")), db: Session = Depends(get_db)):
    d = own(db, Device, pk, u)
    name = d.device_id
    db.delete(d)
    audit(db, u, "delete node", name)
    db.commit()
    mqtt.delete_login(name)


@r.post("/devices/{pk}/command")
def command(pk: int, x: schemas.CommandIn, req: Request, u: User = Depends(need("manager")), db: Session = Depends(get_db)):
    d = own(db, Device, pk, u)
    p: dict = {}
    if x.action in ("TARE_SCALE", "CALIBRATE"):
        if not x.channel:
            raise HTTPException(422, "Choose a bin")
        p["channel"] = x.channel
        if x.action == "CALIBRATE":
            if not x.known_reference_weight_g:
                raise HTTPException(422, "Enter the reference weight")
            p["known_reference_weight_g"] = x.known_reference_weight_g
    if x.action == "OTA_UPDATE":
        if u.role != "admin":
            raise HTTPException(403, "This needs the admin role")
        f = own(db, Firmware, x.firmware_id or 0, u)
        p = {"version": f.version, "url": f"{settings.public_url}/api/v1/firmware/file/{f.path}", "sha256": f.sha256, "signature": f.signature}
    audit(db, u, x.action, d.device_id)
    c = mqtt.send_command(db, d, x.action, p, u.name)
    return {"id": c.id, "status": c.status, "detail": c.detail}


@r.get("/devices/{pk}/commands")
def commands(pk: int, u: User = Depends(current_user), db: Session = Depends(get_db)):
    d = own(db, Device, pk, u)
    return [row(c) for c in db.scalars(select(Command).where(Command.device_id == d.id).order_by(Command.time.desc()).limit(20))]


@r.post("/provision")
def provision(x: schemas.Provision, req: Request, db: Session = Depends(get_db)):
    """Called by a new node: trades its one-time claim code for its own broker login."""
    claim_limit.hit(req.client.host)
    d = db.scalar(select(Device).where(Device.device_id == x.device_id).with_for_update(of=Device))
    if not d or not d.claim_hash or not secrets.compare_digest(d.claim_hash, claim_hash(x.claim_code)) or d.claim_expires < datetime.now(UTC):
        raise HTTPException(403, "Unknown node or claim code")
    claim_limit.refund(req.client.host)  # only wrong codes count, so a shop can install many nodes at once
    user, pw = mqtt.create_login(db, d)
    d.claim_hash = d.claim_expires = None
    d.firmware = x.firmware_version
    db.commit()
    ca = None
    if settings.mqtt_ca:
        from pathlib import Path

        ca = Path(settings.mqtt_ca).read_text()
    return {"tenant": db.get(Tenant, d.tenant_id).slug, "site": d.site.slug, "ca_pem": ca, "ota_public_key": ota_public_key(),
            "mqtt": {"host": settings.mqtt_public_host or settings.mqtt_host, "port": settings.mqtt_public_port, "username": user, "password": pw}}


# ------------------------------------------------------------------- firmware
@r.get("/firmware")
def firmware(u: User = Depends(need("admin")), db: Session = Depends(get_db)):
    return [row(f, "path", "signature") for f in db.scalars(select(Firmware).where(Firmware.tenant_id == u.tenant_id).order_by(Firmware.time.desc()))]


@r.post("/firmware", status_code=201)
async def upload_firmware(version: str = Form(pattern=r"^\d+\.\d+\.\d+$"), notes: str = Form("", max_length=500), image: UploadFile = File(), u: User = Depends(need("admin")), db: Session = Depends(get_db)):
    data = await image.read(MAX_IMAGE + 1)
    if len(data) > MAX_IMAGE:
        raise HTTPException(413, "The image does not fit the node's update slot")
    if len(data) < 1024 or data[0] != 0xE9:  # ESP32 image magic byte
        raise HTTPException(422, "This is not an ESP32 firmware image")
    sha, sig = sign_image(data)
    name = secrets.token_urlsafe(24) + ".bin"
    folder = settings.data_dir / "firmware"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(data)
    f = Firmware(tenant_id=u.tenant_id, version=version, notes=notes, path=name, size=len(data), sha256=sha, signature=sig)
    db.add(f)
    audit(db, u, "upload firmware", version)
    db.commit()
    return row(f, "path", "signature")


@r.get("/firmware/file/{name}")
def firmware_file(name: str, db: Session = Depends(get_db)):
    f = db.scalar(select(Firmware).where(Firmware.path == name))  # only names we issued
    if not f:
        raise HTTPException(404, "Not found")
    return FileResponse(settings.data_dir / "firmware" / f.path, media_type="application/octet-stream")


@r.get("/audit")
def audit_list(u: User = Depends(need("admin")), db: Session = Depends(get_db)):
    return [row(a) for a in db.scalars(select(AuditLog).where(AuditLog.tenant_id == u.tenant_id).order_by(AuditLog.time.desc()).limit(200))]
