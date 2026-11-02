"""Decide the effective state (allow / block) of a device or user.

Priority, highest first:
  1. manual override on the device
  2. manual override on the device's owning user
  3. active schedules on the device or its user   (block beats allow)
  4. whitelist default: authorized (known) -> allow, unknown -> block
Protected devices are never actually blocked; that guard lives in the
block manager, but resolve() still reports what the policy would be.

A user is online if any of their devices is online, and blocked if the
policy blocks any of their devices.
"""
from datetime import datetime

from sqlalchemy.orm import Session as OrmSession

from app.config import get_config
from app.models import Device, Override, Schedule, ScheduleTarget

ALLOW = "allow"
BLOCK = "block"


def _schedule_active(sched: Schedule, now_local: datetime, now_utc: datetime) -> bool:
    if not sched.enabled:
        return False
    if sched.valid_from and now_utc < sched.valid_from:
        return False
    if sched.valid_until and now_utc > sched.valid_until:
        return False

    minute = now_local.hour * 60 + now_local.minute
    today = now_local.weekday()            # Mon=0 .. Sun=6
    yesterday = (today - 1) % 7

    def day_on(d: int) -> bool:
        return bool(sched.weekday_mask & (1 << d))

    start, end = sched.start_min, sched.end_min
    if end > start:
        # Same-day window.
        return day_on(today) and start <= minute < end
    else:
        # Crosses midnight: owned by its start day.
        return (day_on(today) and minute >= start) or (day_on(yesterday) and minute < end)


def _override_active(o: Override, now_utc: datetime) -> bool:
    return o.until is None or now_utc < o.until


def _latest_override(db: OrmSession, kind: str, target_id: str, now_utc: datetime):
    rows = (
        db.query(Override)
        .filter(Override.kind == kind, Override.target_id == str(target_id))
        .order_by(Override.created_at.desc())
        .all()
    )
    for o in rows:
        if _override_active(o, now_utc):
            return o
    return None


def _schedule_ids_for(db: OrmSession, kind: str, target_id: str) -> list[int]:
    rows = (
        db.query(ScheduleTarget.schedule_id)
        .filter(ScheduleTarget.kind == kind, ScheduleTarget.target_id == str(target_id))
        .all()
    )
    return [r[0] for r in rows]


def resolve_mac(db: OrmSession, device: Device) -> tuple[str, str]:
    """Return (action, reason) for a device."""
    cfg = get_config()
    now_utc = datetime.utcnow()
    now_local = datetime.now()

    # 1. device override
    o = _latest_override(db, "device", device.mac, now_utc)
    if o:
        return o.action, f"device override ({o.reason or 'manual'})"

    # 2. user override
    if device.user_id is not None:
        o = _latest_override(db, "user", device.user_id, now_utc)
        if o:
            return o.action, f"user override ({o.reason or 'manual'})"

    # 3. schedules on device or user
    sched_ids = set(_schedule_ids_for(db, "device", device.mac))
    if device.user_id is not None:
        sched_ids |= set(_schedule_ids_for(db, "user", device.user_id))

    if sched_ids:
        scheds = db.query(Schedule).filter(Schedule.id.in_(sched_ids)).all()
        active = [s for s in scheds if _schedule_active(s, now_local, now_utc)]
        if any(s.action == BLOCK for s in active):
            s = next(s for s in active if s.action == BLOCK)
            return BLOCK, f"schedule '{s.name}'"
        if any(s.action == ALLOW for s in active):
            s = next(s for s in active if s.action == ALLOW)
            return ALLOW, f"schedule '{s.name}'"

    # 4. whitelist default
    if device.known:
        return ALLOW, "authorized"
    if cfg.block_unknown:
        return BLOCK, "not on whitelist"
    return ALLOW, "unknown (block disabled)"


def user_state(db: OrmSession, user_id: int) -> dict:
    """Aggregate online/blocked state for a user across their devices."""
    devices = db.query(Device).filter(Device.user_id == user_id).all()
    online = any(d.online for d in devices)
    blocked = False
    for d in devices:
        action, _ = resolve_mac(db, d)
        if action == BLOCK and not d.protected:
            blocked = True
            break
    return {
        "online": online,
        "blocked": blocked,
        "device_count": len(devices),
        "online_count": sum(1 for d in devices if d.online),
    }
