from datetime import datetime
from typing import Optional
from pydantic import BaseModel


class DeviceOut(BaseModel):
    mac: str
    ip: Optional[str]
    hostname: Optional[str]
    vendor: Optional[str]
    category: str
    category_source: str
    name: Optional[str]
    first_seen: Optional[datetime]
    last_seen: Optional[datetime]
    online: bool
    known: bool
    notify_online: bool
    notify_offline: bool
    note: Optional[str]
    user_id: Optional[int] = None
    protected: bool = False
    blocked: bool = False
    block_reason: Optional[str] = ""
    hw_guess: Optional[str] = ""
    os_guess: Optional[str] = ""
    fp_confidence: Optional[int] = 0

    class Config:
        from_attributes = True


class DeviceUpdate(BaseModel):
    name: Optional[str] = None
    category: Optional[str] = None
    known: Optional[bool] = None
    notify_online: Optional[bool] = None
    notify_offline: Optional[bool] = None
    note: Optional[str] = None
    user_id: Optional[int] = None
    protected: Optional[bool] = None


class EventOut(BaseModel):
    id: int
    mac: str
    event_type: str
    detail: Optional[str]
    ts: datetime
    notified: bool
    category: Optional[str] = None
    note: Optional[str] = None

    class Config:
        from_attributes = True


# ── users ──────────────────────────────────────────────────────────────
class UserIn(BaseModel):
    name: str
    color: Optional[str] = "#7dd3fc"
    email: Optional[str] = ""


class UserOut(BaseModel):
    id: int
    name: str
    color: str
    email: Optional[str]
    online: bool = False
    blocked: bool = False
    device_count: int = 0
    online_count: int = 0

    class Config:
        from_attributes = True


# ── schedules ──────────────────────────────────────────────────────────
class ScheduleTargetIn(BaseModel):
    kind: str          # "user" | "device"
    target_id: str


class ScheduleIn(BaseModel):
    name: str
    action: str = "block"
    weekday_mask: int = 127
    start_min: int = 0
    end_min: int = 0
    enabled: bool = True
    valid_from: Optional[datetime] = None
    valid_until: Optional[datetime] = None
    targets: list[ScheduleTargetIn] = []


class ScheduleOut(BaseModel):
    id: int
    name: str
    action: str
    weekday_mask: int
    start_min: int
    end_min: int
    enabled: bool
    valid_from: Optional[datetime]
    valid_until: Optional[datetime]
    targets: list[ScheduleTargetIn] = []
    active: bool = False

    class Config:
        from_attributes = True


# ── overrides ──────────────────────────────────────────────────────────
class OverrideIn(BaseModel):
    kind: str          # "user" | "device"
    target_id: str
    action: str        # "block" | "allow"
    minutes: Optional[int] = None   # None = indefinite
    reason: Optional[str] = ""
