from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]{1,38}$")]
Uid = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^([0-9A-Fa-f]{2}){4,7}$")]
Email = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)]
Phone = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^(\+\d{8,15})?$")]


class In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(In):
    email: Email
    password: str = Field(max_length=200)


class SiteIn(In):
    slug: Slug
    name: Name
    address: str = Field("", max_length=200)
    timezone: str = "Asia/Colombo"
    open_hour: int | None = Field(None, ge=0, le=23)
    close_hour: int | None = Field(None, ge=0, le=24)
    temp_max_c: float = Field(35, ge=-40, le=85)
    hum_max_pct: float = Field(75, ge=10, le=100)

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v):
        from zoneinfo import ZoneInfo

        try:
            ZoneInfo(v)
        except Exception as e:
            raise ValueError("unknown time zone") from e
        return v


class ItemIn(In):
    sku: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
    name: Name
    name_si: str = Field("", max_length=120)
    name_ta: str = Field("", max_length=120)
    unit: str = Field("pcs", max_length=20)
    unit_weight_g: float = Field(gt=0, le=50000)
    unit_price: float = Field(0, ge=0)
    supplier: str = Field("", max_length=120)
    lead_time_days: int = Field(7, ge=0, le=180)
    cover_days: int = Field(21, ge=1, le=180)
    pack_size: int = Field(1, ge=1, le=100000)
    service_level: float = Field(0.95, ge=0.5, le=0.999)


class BinIn(In):
    device_id: int
    channel: int = Field(ge=1, le=3)
    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
    item_id: int | None = None
    tag_uid: Uid | Literal[""] = ""
    capacity_g: float = Field(5000, gt=0, le=200000)
    full_qty: int = Field(0, ge=0)
    min_qty: int = Field(0, ge=0)
    bulk_qty: int = Field(0, ge=0)
    batch_no: str = Field("", max_length=40)
    expiry_date: date | None = None


class DeviceIn(In):
    device_id: Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z0-9_-]{4,31}$")]
    name: Name
    site_id: int
    interval_s: int = Field(30, ge=5, le=3600)


class DevicePatch(In):
    name: Name | None = None
    interval_s: int | None = Field(None, ge=5, le=3600)


class BadgeIn(In):
    uid: Uid
    holder: Name
    active: bool = True


class UserIn(In):
    email: Email
    name: Name
    role: Literal["viewer", "manager", "admin"] = "viewer"
    password: str = Field(min_length=10, max_length=200)


class UserPatch(In):
    name: Name | None = None
    role: Literal["viewer", "manager", "admin"] | None = None
    active: bool | None = None
    password: str | None = Field(None, min_length=10, max_length=200)


class MePatch(In):
    name: Name | None = None
    language: Literal["en", "si", "ta"] | None = None
    phone: Phone | None = None
    notify_email: bool | None = None
    notify_sms: bool | None = None
    notify_whatsapp: bool | None = None
    notify_min: Literal["INFO", "MEDIUM", "HIGH"] | None = None
    current_password: str | None = Field(None, max_length=200)
    new_password: str | None = Field(None, min_length=10, max_length=200)


class CommandIn(In):
    action: Literal["TARE_SCALE", "CALIBRATE", "IDENTIFY", "REBOOT", "OTA_UPDATE"]
    channel: int | None = Field(None, ge=1, le=3)
    known_reference_weight_g: float | None = Field(None, gt=0, le=200000)
    firmware_id: int | None = None


class ResolveIn(In):
    resolution: Literal["fixed", "legitimate", "loss"]
    note: str = Field("", max_length=300)


class OrderIn(In):
    bin_id: int
    qty: int = Field(gt=0, le=1000000)


class OrderPatch(In):
    status: Literal["received", "cancelled"]


class CountIn(In):
    qty: int = Field(ge=0, le=1000000)
    note: str = Field("", max_length=300)


class Provision(In):
    device_id: str = Field(max_length=40)
    claim_code: str = Field(max_length=40)
    firmware_version: str = Field("", max_length=20)
