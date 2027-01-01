from datetime import date, datetime, timezone

from sqlalchemy import JSON, BigInteger, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

now = lambda: datetime.now(timezone.utc)
TS = DateTime(timezone=True)


class Tenant(Base):
    __tablename__ = "tenants"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    currency: Mapped[str] = mapped_column(String(3), default="LKR")


class Site(Base):
    __tablename__ = "sites"
    __table_args__ = (UniqueConstraint("tenant_id", "slug"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    slug: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(120))
    address: Mapped[str] = mapped_column(String(200), default="")
    timezone: Mapped[str] = mapped_column(String(40), default="Asia/Colombo")
    open_hour: Mapped[int | None] = mapped_column(Integer)
    close_hour: Mapped[int | None] = mapped_column(Integer)
    temp_max_c: Mapped[float] = mapped_column(Float, default=35)
    hum_max_pct: Mapped[float] = mapped_column(Float, default=75)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    email: Mapped[str] = mapped_column(String(200), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(10), default="viewer")  # viewer, manager, admin
    password_hash: Mapped[str] = mapped_column(String(200))
    language: Mapped[str] = mapped_column(String(2), default="en")
    phone: Mapped[str] = mapped_column(String(20), default="")
    notify_email: Mapped[bool] = mapped_column(Boolean, default=False)
    notify_sms: Mapped[bool] = mapped_column(Boolean, default=False)
    notify_whatsapp: Mapped[bool] = mapped_column(Boolean, default=False)
    notify_min: Mapped[str] = mapped_column(String(6), default="HIGH")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    token_version: Mapped[int] = mapped_column(Integer, default=0)  # raised to sign out everywhere


class Item(Base):
    __tablename__ = "items"
    __table_args__ = (UniqueConstraint("tenant_id", "sku"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    sku: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(120))
    name_si: Mapped[str] = mapped_column(String(120), default="")
    name_ta: Mapped[str] = mapped_column(String(120), default="")
    unit: Mapped[str] = mapped_column(String(20), default="pcs")
    unit_weight_g: Mapped[float] = mapped_column(Float)
    unit_price: Mapped[float] = mapped_column(Float, default=0)
    supplier: Mapped[str] = mapped_column(String(120), default="")
    lead_time_days: Mapped[int] = mapped_column(Integer, default=7)
    cover_days: Mapped[int] = mapped_column(Integer, default=21)  # how long an order should last
    pack_size: Mapped[int] = mapped_column(Integer, default=1)
    service_level: Mapped[float] = mapped_column(Float, default=0.95)


class Device(Base):
    __tablename__ = "devices"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id"))
    device_id: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    claim_hash: Mapped[str | None] = mapped_column(String(64))
    claim_expires: Mapped[datetime | None] = mapped_column(TS)
    online: Mapped[bool] = mapped_column(Boolean, default=False)
    last_seen: Mapped[datetime | None] = mapped_column(TS)
    firmware: Mapped[str] = mapped_column(String(20), default="")
    temperature_c: Mapped[float | None] = mapped_column(Float)
    humidity_pct: Mapped[float | None] = mapped_column(Float)
    mains: Mapped[bool] = mapped_column(Boolean, default=True)
    battery_pct: Mapped[int | None] = mapped_column(Integer)
    rssi: Mapped[int | None] = mapped_column(Integer)
    queued: Mapped[int] = mapped_column(Integer, default=0)
    interval_s: Mapped[int] = mapped_column(Integer, default=30)
    site: Mapped[Site] = relationship(lazy="joined")


class Bin(Base):
    __tablename__ = "bins"
    __table_args__ = (UniqueConstraint("device_id", "channel"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"))
    channel: Mapped[int] = mapped_column(Integer)
    label: Mapped[str] = mapped_column(String(40))
    tag_uid: Mapped[str] = mapped_column(String(20), default="")
    item_id: Mapped[int | None] = mapped_column(ForeignKey("items.id", ondelete="SET NULL"))
    capacity_g: Mapped[float] = mapped_column(Float, default=5000)
    full_qty: Mapped[int] = mapped_column(Integer, default=0)  # what "100 %" means on screen
    min_qty: Mapped[int] = mapped_column(Integer, default=0)
    bulk_qty: Mapped[int] = mapped_column(Integer, default=0)
    batch_no: Mapped[str] = mapped_column(String(40), default="")
    expiry_date: Mapped[date | None] = mapped_column(Date)
    net_g: Mapped[float] = mapped_column(Float, default=0)
    qty: Mapped[int | None] = mapped_column(Integer)
    book_qty: Mapped[int | None] = mapped_column(Integer)  # what authorised movements say should be there
    fault: Mapped[bool] = mapped_column(Boolean, default=False)
    state_time: Mapped[datetime | None] = mapped_column(TS)
    device: Mapped[Device] = relationship(lazy="joined")
    item: Mapped[Item | None] = relationship(lazy="joined")


class Badge(Base):
    __tablename__ = "badges"
    __table_args__ = (UniqueConstraint("tenant_id", "uid"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    uid: Mapped[str] = mapped_column(String(20))
    holder: Mapped[str] = mapped_column(String(120))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Reading(Base):
    __tablename__ = "readings"
    bin_id: Mapped[int] = mapped_column(ForeignKey("bins.id", ondelete="CASCADE"), primary_key=True)
    time: Mapped[datetime] = mapped_column(TS, primary_key=True)
    net_g: Mapped[float] = mapped_column(Float)
    qty: Mapped[int | None] = mapped_column(Integer)


class EnvReading(Base):
    __tablename__ = "env_readings"
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"), primary_key=True)
    time: Mapped[datetime] = mapped_column(TS, primary_key=True)
    temperature_c: Mapped[float | None] = mapped_column(Float)
    humidity_pct: Mapped[float | None] = mapped_column(Float)
    battery_pct: Mapped[int | None] = mapped_column(Integer)
    mains: Mapped[bool | None] = mapped_column(Boolean)


class SeenMessage(Base):
    """Sequence numbers already stored, so an MQTT redelivery is never counted twice."""

    __tablename__ = "seen_messages"
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"), primary_key=True)
    seq: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    time: Mapped[datetime] = mapped_column(TS, default=now, index=True)


class Movement(Base):
    __tablename__ = "movements"
    __table_args__ = (Index("ix_mov_bin_time", "bin_id", "time"), Index("ix_mov_tenant_time", "tenant_id", "time"))
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
    bin_id: Mapped[int] = mapped_column(ForeignKey("bins.id", ondelete="CASCADE"))
    item_id: Mapped[int | None] = mapped_column(ForeignKey("items.id", ondelete="SET NULL"))
    time: Mapped[datetime] = mapped_column(TS)
    event: Mapped[str] = mapped_column(String(40))
    delta_qty: Mapped[int] = mapped_column(Integer)
    qty_after: Mapped[int] = mapped_column(Integer)
    delta_g: Mapped[float] = mapped_column(Float)
    badge_uid: Mapped[str] = mapped_column(String(20), default="")
    holder: Mapped[str] = mapped_column(String(120), default="")
    authorised: Mapped[bool] = mapped_column(Boolean, default=True)
    value: Mapped[float] = mapped_column(Float, default=0)
    bin: Mapped[Bin] = relationship(lazy="joined")


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (Index("ix_alert_open", "tenant_id", "status", "time"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
    device_id: Mapped[int | None] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"))
    bin_id: Mapped[int | None] = mapped_column(ForeignKey("bins.id", ondelete="CASCADE"))
    movement_id: Mapped[int | None] = mapped_column(ForeignKey("movements.id", ondelete="SET NULL"))
    type: Mapped[str] = mapped_column(String(40))
    severity: Mapped[str] = mapped_column(String(6))
    time: Mapped[datetime] = mapped_column(TS)
    received: Mapped[datetime] = mapped_column(TS, default=now)
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(10), default="open")  # open, seen, resolved
    resolution: Mapped[str] = mapped_column(String(20), default="")  # fixed, legitimate, loss, auto
    note: Mapped[str] = mapped_column(String(300), default="")
    handled_by: Mapped[str] = mapped_column(String(120), default="")
    resolved_at: Mapped[datetime | None] = mapped_column(TS)
    bin: Mapped[Bin | None] = relationship(lazy="joined")
    device: Mapped[Device | None] = relationship(lazy="joined")


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.id", ondelete="CASCADE"), index=True)
    time: Mapped[datetime] = mapped_column(TS, default=now)
    channel: Mapped[str] = mapped_column(String(10))
    target: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(10))  # sent, failed, not_set_up
    detail: Mapped[str] = mapped_column(String(300), default="")


class Command(Base):
    __tablename__ = "commands"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"), index=True)
    time: Mapped[datetime] = mapped_column(TS, default=now)
    action: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(10), default="sent")  # sent, ok, error
    detail: Mapped[str] = mapped_column(String(300), default="")
    issued_by: Mapped[str] = mapped_column(String(120), default="system")


class Firmware(Base):
    __tablename__ = "firmware"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
    version: Mapped[str] = mapped_column(String(20))
    notes: Mapped[str] = mapped_column(String(500), default="")
    path: Mapped[str] = mapped_column(String(80), unique=True)  # unguessable file name
    size: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    signature: Mapped[str] = mapped_column(String(200))
    time: Mapped[datetime] = mapped_column(TS, default=now)


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    bin_id: Mapped[int | None] = mapped_column(ForeignKey("bins.id", ondelete="SET NULL"))
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"))
    qty: Mapped[int] = mapped_column(Integer)
    cost: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(10), default="ordered")  # ordered, received, cancelled
    time: Mapped[datetime] = mapped_column(TS, default=now)
    created_by: Mapped[str] = mapped_column(String(120), default="")
    item: Mapped[Item] = relationship(lazy="joined")
    bin: Mapped[Bin | None] = relationship(lazy="joined")


class Forecast(Base):
    __tablename__ = "forecasts"
    bin_id: Mapped[int] = mapped_column(ForeignKey("bins.id", ondelete="CASCADE"), primary_key=True)
    time: Mapped[datetime] = mapped_column(TS, default=now)
    data: Mapped[dict] = mapped_column(JSON)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    time: Mapped[datetime] = mapped_column(TS, default=now)
    user: Mapped[str] = mapped_column(String(120))
    action: Mapped[str] = mapped_column(String(60))
    detail: Mapped[str] = mapped_column(String(300), default="")
