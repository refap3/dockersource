import json
import socket
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.responses import JSONResponse, HTMLResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    Device, Event, User, Schedule, ScheduleTarget, Override,
    Session as DeviceSession,
)
from app.schemas import (
    DeviceOut, DeviceUpdate, EventOut,
    UserIn, UserOut, ScheduleIn, ScheduleOut, ScheduleTargetIn, OverrideIn,
)
from app.policy import user_state, resolve_mac, _schedule_active
from app.web.links import verify_token, ACTIONS

router = APIRouter()


@router.get("/api/devices", response_model=list[DeviceOut])
def list_devices(db: Session = Depends(get_db)):
    return db.query(Device).order_by(Device.last_seen.desc()).all()


@router.get("/api/devices/{mac}", response_model=DeviceOut)
def get_device(mac: str, db: Session = Depends(get_db)):
    device = db.get(Device, mac.lower())
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    return device


@router.put("/api/devices/{mac}", response_model=DeviceOut)
def update_device(mac: str, update: DeviceUpdate, db: Session = Depends(get_db)):
    device = db.get(Device, mac.lower())
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    if update.name is not None:
        device.name = update.name
    if update.category is not None:
        device.category = update.category
        device.category_source = "manual"
    if update.known is not None:
        device.known = update.known
    if update.notify_online is not None:
        device.notify_online = update.notify_online
    if update.notify_offline is not None:
        device.notify_offline = update.notify_offline
    if update.note is not None:
        device.note = update.note[:40]
    if update.user_id is not None:
        device.user_id = update.user_id or None
    if update.protected is not None:
        device.protected = update.protected
    db.commit()
    db.refresh(device)
    return device


@router.get("/api/events", response_model=list[EventOut])
def list_events(limit: int = 100, db: Session = Depends(get_db)):
    rows = db.query(Event, Device.category, Device.note)\
             .outerjoin(Device, Event.mac == Device.mac)\
             .order_by(Event.ts.desc()).limit(limit).all()
    result = []
    for event, category, note in rows:
        out = EventOut.model_validate(event)
        out.category = category
        out.note = note
        result.append(out)
    return result


@router.post("/api/scan")
async def manual_scan():
    from app.scanner.engine import trigger_sweep
    count = await trigger_sweep()
    return {"found": count}


@router.post("/api/check-status")
async def check_all_status(db: Session = Depends(get_db)):
    """Ping every known device concurrently and update online/offline immediately."""
    import asyncio
    from concurrent.futures import ThreadPoolExecutor
    from datetime import datetime
    import nmap

    devices = db.query(Device).filter(Device.ip != None).all()  # noqa: E711
    executor = ThreadPoolExecutor(max_workers=20)
    loop = asyncio.get_event_loop()

    def ping_one(ip):
        try:
            nm = nmap.PortScanner()
            nm.scan(hosts=ip, arguments="-sn --host-timeout 5s")
            return ip, ip in nm.all_hosts() and nm[ip].state() == "up"
        except Exception:
            return ip, False

    results = await asyncio.gather(
        *[loop.run_in_executor(executor, ping_one, d.ip) for d in devices]
    )

    now = datetime.utcnow()
    went_offline = went_online = 0
    ip_map = {d.ip: d for d in devices}
    for ip, up in results:
        device = ip_map.get(ip)
        if not device:
            continue
        if up and not device.online:
            device.online = True
            device.last_seen = now
            went_online += 1
        elif not up and device.online:
            device.online = False
            went_offline += 1
        elif up:
            device.last_seen = now

    db.commit()
    return {"checked": len(devices), "went_online": went_online, "went_offline": went_offline}


@router.post("/api/ping/{ip}")
async def ping_host(ip: str, db: Session = Depends(get_db)):
    import asyncio
    from concurrent.futures import ThreadPoolExecutor
    from datetime import datetime
    import nmap

    loop = asyncio.get_event_loop()

    def do_ping():
        nm = nmap.PortScanner()
        nm.scan(hosts=ip, arguments="-sn --host-timeout 5s")
        up = ip in nm.all_hosts() and nm[ip].state() == "up"
        return up

    up = await loop.run_in_executor(ThreadPoolExecutor(max_workers=1), do_ping)

    device = db.query(Device).filter(Device.ip == ip).order_by(Device.last_seen.desc()).first()
    if device:
        now = datetime.utcnow()
        if up:
            device.online = True
            device.last_seen = now
        else:
            device.online = False
        db.commit()
        db.refresh(device)
        return {"online": up, "mac": device.mac, "ip": ip, "name": device.name, "hostname": device.hostname}

    return {"online": up, "mac": None, "ip": ip, "name": None, "hostname": None}


@router.get("/api/export")
def export_db(db: Session = Depends(get_db)):
    """Export all devices and events as a JSON file download."""
    def _ser(obj):
        if isinstance(obj, datetime):
            return obj.isoformat()
        raise TypeError

    def dump(model, order=None):
        q = db.query(model)
        if order is not None:
            q = q.order_by(order)
        return [{c.name: getattr(r, c.name) for c in model.__table__.columns} for r in q.all()]

    payload = json.dumps(
        {
            "exported_at": datetime.utcnow().isoformat(),
            "devices": dump(Device),
            "events": dump(Event, Event.ts.asc()),
            "users": dump(User),
            "schedules": dump(Schedule),
            "schedule_targets": dump(ScheduleTarget),
            "overrides": dump(Override),
            "sessions": dump(DeviceSession, DeviceSession.start_ts.asc()),
        },
        default=_ser,
        indent=2,
    )
    ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    try:
        host = open('/etc/host_hostname').read().strip()
    except Exception:
        host = socket.gethostname()
    return JSONResponse(
        content=json.loads(payload),
        headers={"Content-Disposition": f"attachment; filename=netwatch_{host}_{ts}.json"},
    )


@router.post("/api/import")
async def import_db(file: UploadFile = File(...), db: Session = Depends(get_db)):
    """Replace all devices and events with the contents of an uploaded JSON export."""
    raw = await file.read()
    try:
        data = json.loads(raw)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON file")

    if "devices" not in data or "events" not in data:
        raise HTTPException(status_code=400, detail="File missing 'devices' or 'events' keys")

    def _parse_dt(v):
        if isinstance(v, str):
            try:
                return datetime.fromisoformat(v)
            except ValueError:
                pass
        return v

    # (model, json key, datetime columns). Order matters: wipe reverse, load forward.
    TABLES = [
        (Device, "devices", {"first_seen", "last_seen"}),
        (Event, "events", {"ts"}),
        (User, "users", {"created_at"}),
        (Schedule, "schedules", {"valid_from", "valid_until", "created_at"}),
        (ScheduleTarget, "schedule_targets", set()),
        (Override, "overrides", {"until", "created_at"}),
        (DeviceSession, "sessions", {"start_ts", "end_ts"}),
    ]

    # Wipe existing data (children first).
    for model, _key, _dt in reversed(TABLES):
        db.query(model).delete()
    db.commit()

    counts = {}
    for model, key, dt_cols in TABLES:
        cols = {c.name for c in model.__table__.columns}
        rows = data.get(key, []) or []
        for row in rows:
            filtered = {k: v for k, v in row.items() if k in cols}
            for col in dt_cols:
                if col in filtered:
                    filtered[col] = _parse_dt(filtered[col])
            db.add(model(**filtered))
        counts[key] = len(rows)

    db.commit()
    return {"imported": counts}


# ── users ────────────────────────────────────────────────────────────────
def _user_out(db: Session, u: User) -> UserOut:
    out = UserOut.model_validate(u)
    st = user_state(db, u.id)
    out.online = st["online"]
    out.blocked = st["blocked"]
    out.device_count = st["device_count"]
    out.online_count = st["online_count"]
    return out


@router.get("/api/users", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db)):
    return [_user_out(db, u) for u in db.query(User).order_by(User.name).all()]


@router.post("/api/users", response_model=UserOut)
def create_user(body: UserIn, db: Session = Depends(get_db)):
    u = User(name=body.name, color=body.color or "#7dd3fc", email=body.email or "")
    db.add(u)
    db.commit()
    db.refresh(u)
    return _user_out(db, u)


@router.put("/api/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserIn, db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    u.name = body.name
    u.color = body.color or u.color
    u.email = body.email or ""
    db.commit()
    db.refresh(u)
    return _user_out(db, u)


@router.delete("/api/users/{user_id}")
def delete_user(user_id: int, db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    # Unassign devices and drop the user's schedule targets + overrides.
    for d in db.query(Device).filter(Device.user_id == user_id).all():
        d.user_id = None
    db.query(ScheduleTarget).filter(
        ScheduleTarget.kind == "user", ScheduleTarget.target_id == str(user_id)
    ).delete()
    db.query(Override).filter(
        Override.kind == "user", Override.target_id == str(user_id)
    ).delete()
    db.delete(u)
    db.commit()
    return {"deleted": user_id}


# ── schedules ──────────────────────────────────────────────────────────────
def _schedule_out(db: Session, s: Schedule) -> ScheduleOut:
    targets = db.query(ScheduleTarget).filter(ScheduleTarget.schedule_id == s.id).all()
    out = ScheduleOut.model_validate(s)
    out.targets = [ScheduleTargetIn(kind=t.kind, target_id=t.target_id) for t in targets]
    out.active = _schedule_active(s, datetime.now(), datetime.utcnow())
    return out


@router.get("/api/schedules", response_model=list[ScheduleOut])
def list_schedules(db: Session = Depends(get_db)):
    return [_schedule_out(db, s) for s in db.query(Schedule).order_by(Schedule.name).all()]


@router.post("/api/schedules", response_model=ScheduleOut)
def create_schedule(body: ScheduleIn, db: Session = Depends(get_db)):
    s = Schedule(
        name=body.name, action=body.action, weekday_mask=body.weekday_mask,
        start_min=body.start_min, end_min=body.end_min, enabled=body.enabled,
        valid_from=body.valid_from, valid_until=body.valid_until,
    )
    db.add(s)
    db.commit()
    db.refresh(s)
    for t in body.targets:
        db.add(ScheduleTarget(schedule_id=s.id, kind=t.kind, target_id=t.target_id))
    db.commit()
    return _schedule_out(db, s)


@router.put("/api/schedules/{sid}", response_model=ScheduleOut)
def update_schedule(sid: int, body: ScheduleIn, db: Session = Depends(get_db)):
    s = db.get(Schedule, sid)
    if not s:
        raise HTTPException(status_code=404, detail="Schedule not found")
    s.name = body.name
    s.action = body.action
    s.weekday_mask = body.weekday_mask
    s.start_min = body.start_min
    s.end_min = body.end_min
    s.enabled = body.enabled
    s.valid_from = body.valid_from
    s.valid_until = body.valid_until
    db.query(ScheduleTarget).filter(ScheduleTarget.schedule_id == sid).delete()
    for t in body.targets:
        db.add(ScheduleTarget(schedule_id=sid, kind=t.kind, target_id=t.target_id))
    db.commit()
    return _schedule_out(db, s)


@router.delete("/api/schedules/{sid}")
def delete_schedule(sid: int, db: Session = Depends(get_db)):
    s = db.get(Schedule, sid)
    if not s:
        raise HTTPException(status_code=404, detail="Schedule not found")
    db.query(ScheduleTarget).filter(ScheduleTarget.schedule_id == sid).delete()
    db.delete(s)
    db.commit()
    return {"deleted": sid}


# ── overrides (manual block / allow, timed or indefinite) ───────────────────
@router.get("/api/overrides")
def list_overrides(db: Session = Depends(get_db)):
    now = datetime.utcnow()
    rows = db.query(Override).order_by(Override.created_at.desc()).all()
    return [
        {
            "id": o.id, "kind": o.kind, "target_id": o.target_id, "action": o.action,
            "until": o.until.isoformat() if o.until else None,
            "reason": o.reason, "created_by": o.created_by,
            "active": o.until is None or now < o.until,
        }
        for o in rows
    ]


@router.post("/api/overrides")
def create_override(body: OverrideIn, db: Session = Depends(get_db)):
    until = None
    if body.minutes:
        until = datetime.utcnow() + timedelta(minutes=body.minutes)
    o = Override(
        kind=body.kind, target_id=str(body.target_id), action=body.action,
        until=until, reason=body.reason or "", created_by="admin",
    )
    db.add(o)
    db.commit()
    db.refresh(o)
    return {"id": o.id, "until": o.until.isoformat() if o.until else None}


@router.delete("/api/overrides/{oid}")
def delete_override(oid: int, db: Session = Depends(get_db)):
    o = db.get(Override, oid)
    if not o:
        raise HTTPException(status_code=404, detail="Override not found")
    db.delete(o)
    db.commit()
    return {"deleted": oid}


# ── dashboard summary ───────────────────────────────────────────────────────
@router.get("/api/summary")
def summary(db: Session = Depends(get_db)):
    from app.config import get_config
    from app.block.manager import get_manager
    cfg = get_config()
    mgr = get_manager()
    devices = db.query(Device).all()
    users = db.query(User).all()
    learning = mgr.in_learning(cfg.learning_hours) if cfg.block_enabled else False
    ends = mgr.learning_ends_at(cfg.learning_hours)
    return {
        "devices": len(devices),
        "online": sum(1 for d in devices if d.online),
        "blocked": sum(1 for d in devices if d.blocked),
        "authorized": sum(1 for d in devices if d.known),
        "users": len(users),
        "users_online": sum(1 for u in users if user_state(db, u.id)["online"]),
        "active_schedules": sum(
            1 for s in db.query(Schedule).all()
            if _schedule_active(s, datetime.now(), datetime.utcnow())
        ),
        "blocking_enabled": cfg.block_enabled,
        "learning": learning,
        "learning_ends": ends.isoformat() if ends else None,
    }


# ── timeline ────────────────────────────────────────────────────────────────
@router.get("/api/timeline")
def timeline(hours: int = 48, db: Session = Depends(get_db)):
    since = datetime.utcnow() - timedelta(hours=hours)
    rows = (
        db.query(DeviceSession)
        .filter((DeviceSession.end_ts.is_(None)) | (DeviceSession.end_ts >= since))
        .order_by(DeviceSession.start_ts.asc())
        .all()
    )
    dev_names = {d.mac: (d.name or d.hostname or d.mac) for d in db.query(Device).all()}
    dev_user = {d.mac: d.user_id for d in db.query(Device).all()}
    return [
        {
            "mac": s.mac,
            "name": dev_names.get(s.mac, s.mac),
            "user_id": dev_user.get(s.mac),
            "kind": s.kind,
            "start": s.start_ts.isoformat() if s.start_ts else None,
            "end": s.end_ts.isoformat() if s.end_ts else None,
        }
        for s in rows
    ]


# ── unblock landing page (opened from e-mail over Tailscale) ────────────────
_PAGE = """<!DOCTYPE html><html><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>fingbox — device access</title>
<style>body{{font-family:sans-serif;background:#0f1117;color:#e2e8f0;
padding:40px;max-width:560px;margin:auto}}h1{{color:#7dd3fc}}
.ok{{color:#22c55e}}.bad{{color:#f87171}}
.card{{background:#1a1d2e;border:1px solid #2d3148;border-radius:8px;padding:20px;margin-top:16px}}
code{{color:#94a3b8}}</style></head><body>{body}</body></html>"""


@router.get("/unblock", response_class=HTMLResponse)
def unblock(token: str, db: Session = Depends(get_db)):
    data = verify_token(token)
    if not data:
        return HTMLResponse(_PAGE.format(
            body="<h1 class=bad>Invalid or expired link</h1>"
                 "<p>Request a fresh alert or open the dashboard.</p>"), status_code=400)

    mac, action = data["mac"], data["action"]
    device = db.get(Device, mac)
    label = (device.name or device.hostname or mac) if device else mac
    verb, _ = ACTIONS[action]

    if action == "keep":
        msg = f"<h1>Kept blocked</h1><p><strong>{label}</strong> (<code>{mac}</code>) stays blocked.</p>"
    elif action == "authorize":
        if device:
            device.known = True
        db.add(Override(kind="device", target_id=mac, action="allow",
                        until=None, reason="authorized via link", created_by="link"))
        db.commit()
        msg = f"<h1 class=ok>Authorized</h1><p><strong>{label}</strong> is now on the whitelist.</p>"
    else:
        if action == "allow_1h":
            until = datetime.utcnow() + timedelta(hours=1)
        else:  # allow_today → until local end of day
            now_local = datetime.now()
            eod = now_local.replace(hour=23, minute=59, second=0, microsecond=0)
            until = datetime.utcnow() + (eod - now_local)
        db.add(Override(kind="device", target_id=mac, action="allow",
                        until=until, reason=f"{action} via link", created_by="link"))
        db.commit()
        msg = (f"<h1 class=ok>Access granted</h1><p><strong>{label}</strong> allowed "
               f"until <code>{until.isoformat(timespec='minutes')} UTC</code>.</p>")

    return HTMLResponse(_PAGE.format(
        body=f"<div class=card>{msg}</div>"
             f"<p style='color:#64748b;margin-top:20px'>Action: {verb}. "
             f"Changes apply within ~30 seconds.</p>"))
