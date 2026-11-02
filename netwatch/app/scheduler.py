"""Policy evaluation loop.

Every tick it resolves every device's effective state, reconciles the block
manager's target set, records block/unblock transitions as events + sessions,
and during the learning window auto-authorises everything it finds (and marks
infrastructure protected) without blocking anyone.
"""
import asyncio
import json
import logging
from datetime import datetime

from app.config import get_config
from app.database import SessionLocal
from app.block.manager import get_manager
from app.models import Device, Event
from app.policy import resolve_mac, BLOCK
from app.timeline import open_session, close_session

log = logging.getLogger(__name__)

_TICK_SECONDS = 30


def _emit(db, mac: str, event_type: str, detail: dict):
    db.add(Event(mac=mac, event_type=event_type,
                 detail=json.dumps(detail), ts=datetime.utcnow(), notified=True))


def evaluate_once(db) -> dict[str, str]:
    """Resolve all devices, apply transitions, return {mac: ip} to block."""
    cfg = get_config()
    mgr = get_manager()
    learning = mgr.in_learning(cfg.learning_hours)
    targets: dict[str, str] = {}

    for d in db.query(Device).all():
        # Gateway is always protected.
        if cfg.gateway_ip and d.ip == cfg.gateway_ip and not d.protected:
            d.protected = True

        if learning:
            if not d.known:
                d.known = True
            if d.category in cfg.protect_categories and not d.protected:
                d.protected = True
            if d.blocked:
                d.blocked = False
                d.block_reason = ""
                close_session(db, d.mac, "blocked")
            continue

        action, reason = resolve_mac(db, d)
        effective = (action == BLOCK) and not d.protected

        if effective and d.ip:
            targets[d.mac] = d.ip

        if effective != bool(d.blocked):
            d.blocked = effective
            d.block_reason = reason if effective else ""
            if effective:
                _emit(db, d.mac, "blocked", {"ip": d.ip, "reason": reason})
                open_session(db, d.mac, "blocked")
                log.info("BLOCK %s (%s) — %s", d.mac, d.ip, reason)
            else:
                _emit(db, d.mac, "unblocked", {"ip": d.ip, "reason": reason})
                close_session(db, d.mac, "blocked")
                log.info("UNBLOCK %s (%s) — %s", d.mac, d.ip, reason)

    db.commit()
    return targets


async def run_policy_loop():
    cfg = get_config()
    mgr = get_manager()
    mgr.mark_learning_start()

    if cfg.block_enabled:
        mgr.start(cfg.interface, cfg.gateway_ip)
        end = mgr.learning_ends_at(cfg.learning_hours)
        log.info("Blocking enabled (mode=%s). Learning until %s",
                 cfg.block_mode, end.isoformat() if end else "n/a")
    else:
        log.info("Blocking disabled — monitor only")

    loop = asyncio.get_event_loop()
    while True:
        await asyncio.sleep(_TICK_SECONDS)
        try:
            def work():
                db = SessionLocal()
                try:
                    return evaluate_once(db)
                finally:
                    db.close()
            targets = await loop.run_in_executor(None, work)
            if cfg.block_enabled and mgr.enabled and not mgr.in_learning(cfg.learning_hours):
                mgr.set_targets(targets)
        except Exception as e:
            log.error("Policy loop error: %s", e)
