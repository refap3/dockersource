"""Signed unblock-link tokens.

A token binds a MAC + action + expiry with an HMAC-SHA256 signature keyed by
`link_secret`. Links are meant to be opened over Tailscale, so the secret never
leaves the tailnet; without it a token cannot be forged. Tokens expire after
`link_ttl_hours`; re-use is idempotent (applying the same allow twice is a
no-op), which is acceptable for the small set of actions offered.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import time

from app.config import get_config

# Actions offered in the e-mail.
ACTIONS = {
    "allow_1h":   ("Allow for 1 hour", 1),
    "allow_today": ("Allow until tonight", None),   # until local 23:59
    "authorize":  ("Authorize permanently", 0),
    "keep":       ("Keep blocked", 0),
}


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    pad = "=" * (-len(s) % 4)
    return base64.urlsafe_b64decode(s + pad)


def make_token(mac: str, action: str, ttl_hours: int | None = None) -> str:
    cfg = get_config()
    if ttl_hours is None:
        ttl_hours = cfg.link_ttl_hours
    exp = int(time.time()) + ttl_hours * 3600
    payload = f"{mac.lower()}|{action}|{exp}"
    sig = hmac.new(cfg.link_secret.encode(), payload.encode(), hashlib.sha256).digest()
    return f"{_b64(payload.encode())}.{_b64(sig)}"


def verify_token(token: str) -> dict | None:
    cfg = get_config()
    try:
        payload_b64, sig_b64 = token.split(".", 1)
        payload = _unb64(payload_b64)
        sig = _unb64(sig_b64)
    except Exception:
        return None

    expect = hmac.new(cfg.link_secret.encode(), payload, hashlib.sha256).digest()
    if not hmac.compare_digest(sig, expect):
        return None

    try:
        mac, action, exp = payload.decode().split("|")
        exp = int(exp)
    except Exception:
        return None

    if time.time() > exp:
        return None
    if action not in ACTIONS:
        return None
    return {"mac": mac, "action": action, "exp": exp}


def action_url(mac: str, action: str) -> str:
    cfg = get_config()
    tok = make_token(mac, action)
    return f"{cfg.base_url}/unblock?token={tok}"
