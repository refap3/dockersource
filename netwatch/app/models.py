from datetime import datetime
from sqlalchemy import Boolean, Column, DateTime, Integer, Text
from app.database import Base


class Device(Base):
    __tablename__ = "devices"

    mac = Column(Text, primary_key=True)
    ip = Column(Text)
    hostname = Column(Text)
    vendor = Column(Text)
    category = Column(Text, default="unknown")
    category_source = Column(Text, default="auto")   # "auto" | "manual" | "config"
    name = Column(Text)
    first_seen = Column(DateTime, default=datetime.utcnow)
    last_seen = Column(DateTime, default=datetime.utcnow)
    online = Column(Boolean, default=True)
    known = Column(Boolean, default=False)            # whitelist / authorized flag
    notify_online = Column(Boolean, default=True)
    notify_offline = Column(Boolean, default=False)
    known_ips = Column(Text, default="[]")            # JSON list of all IPs ever seen
    note = Column(Text, default="")

    # ── fingbox additions ──────────────────────────────────────────────
    user_id = Column(Integer, index=True)             # owning user (fk users.id), nullable
    protected = Column(Boolean, default=False)        # never blocked (infra / gateway / self)
    blocked = Column(Boolean, default=False)          # current effective block state (cache)
    block_reason = Column(Text, default="")           # why currently blocked
    hw_guess = Column(Text, default="")               # fingerprinted hardware
    os_guess = Column(Text, default="")               # fingerprinted OS
    fp_confidence = Column(Integer, default=0)         # 0-100 fingerprint confidence
    dhcp_fingerprint = Column(Text, default="")        # raw DHCP opt55 list / vendor class


class Event(Base):
    __tablename__ = "events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    mac = Column(Text, index=True)
    # new_device | came_online | went_offline | ip_changed
    # blocked | unblocked | schedule_start | schedule_end | admin_action
    event_type = Column(Text)
    detail = Column(Text)       # JSON string
    ts = Column(DateTime, default=datetime.utcnow)
    notified = Column(Boolean, default=False)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(Text)
    color = Column(Text, default="#7dd3fc")
    email = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)


class Schedule(Base):
    __tablename__ = "schedules"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(Text)
    action = Column(Text, default="block")   # "block" | "allow"
    weekday_mask = Column(Integer, default=127)   # bitmask Mon=1<<0 .. Sun=1<<6; 127 = every day
    start_min = Column(Integer, default=0)        # minutes since midnight (local tz)
    end_min = Column(Integer, default=0)          # if end<=start the window crosses midnight
    enabled = Column(Boolean, default=True)
    valid_from = Column(DateTime)                 # optional date window
    valid_until = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)


class ScheduleTarget(Base):
    __tablename__ = "schedule_targets"

    id = Column(Integer, primary_key=True, autoincrement=True)
    schedule_id = Column(Integer, index=True)
    kind = Column(Text)        # "user" | "device"
    target_id = Column(Text)   # users.id (as str) or devices.mac


class Override(Base):
    __tablename__ = "overrides"

    id = Column(Integer, primary_key=True, autoincrement=True)
    kind = Column(Text)        # "user" | "device"
    target_id = Column(Text)   # users.id (as str) or devices.mac
    action = Column(Text)      # "block" | "allow"
    until = Column(DateTime)   # NULL = indefinite
    reason = Column(Text, default="")
    created_by = Column(Text, default="admin")   # "admin" | "link"
    created_at = Column(DateTime, default=datetime.utcnow)


class Session(Base):
    """Online / blocked periods per device — source for the timeline."""
    __tablename__ = "sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    mac = Column(Text, index=True)
    kind = Column(Text, index=True)   # "online" | "blocked"
    start_ts = Column(DateTime, default=datetime.utcnow)
    end_ts = Column(DateTime)          # NULL = still ongoing
