"""Session bookkeeping for the timeline.

Each device has at most one ongoing `online` session and one ongoing
`blocked` session (end_ts IS NULL). Opening is idempotent; closing stamps
end_ts on whatever is currently open.
"""
from datetime import datetime

from sqlalchemy.orm import Session as OrmSession

from app.models import Session


def open_session(db: OrmSession, mac: str, kind: str):
    ongoing = (
        db.query(Session)
        .filter(Session.mac == mac, Session.kind == kind, Session.end_ts.is_(None))
        .first()
    )
    if ongoing:
        return
    db.add(Session(mac=mac, kind=kind, start_ts=datetime.utcnow()))


def close_session(db: OrmSession, mac: str, kind: str):
    now = datetime.utcnow()
    ongoing = (
        db.query(Session)
        .filter(Session.mac == mac, Session.kind == kind, Session.end_ts.is_(None))
        .all()
    )
    for s in ongoing:
        s.end_ts = now
