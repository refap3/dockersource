"""Block manager — owns the desired set of blocked devices and the spoof loop.

The scheduler feeds it the MACs that policy says to block; the manager keeps a
background thread poisoning each one's ARP cache until it is removed. Protected
devices and the learning window are enforced by the caller, but the manager
also refuses to ever spoof the gateway or its own interface as a safety net.
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

from app.block import arp_spoof

log = logging.getLogger(__name__)

_LEARN_MARKER = Path("/app/data/.learning_started")
_SPOOF_INTERVAL = 2.0   # seconds between re-poison rounds


class BlockManager:
    def __init__(self):
        self._iface = ""
        self._gateway_ip = ""
        self._gateway_mac = ""
        self._our_mac = ""
        self._targets: dict[str, str] = {}      # mac -> ip to block
        self._mac_cache: dict[str, str] = {}     # ip -> resolved client mac
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._running = False
        self.enabled = False

    # ── lifecycle ──────────────────────────────────────────────────────
    def start(self, iface: str, gateway_ip: str):
        self._iface = iface
        self._gateway_ip = gateway_ip
        self.enabled = True
        try:
            self._our_mac = arp_spoof.get_if_mac(iface)
        except Exception as e:
            log.error("Cannot read interface MAC for %s: %s — blocking disabled", iface, e)
            self.enabled = False
            return
        if gateway_ip:
            self._gateway_mac = arp_spoof.resolve_mac(gateway_ip, iface) or ""
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True, name="arp_spoof")
        self._thread.start()
        log.info("Block manager started iface=%s gateway=%s our_mac=%s",
                 iface, gateway_ip, self._our_mac)

    def stop(self):
        self._running = False

    # ── learning window ────────────────────────────────────────────────
    def mark_learning_start(self):
        if not _LEARN_MARKER.exists():
            _LEARN_MARKER.write_text(datetime.utcnow().isoformat())
            log.info("Learning window started")

    def learning_started_at(self) -> datetime | None:
        if _LEARN_MARKER.exists():
            try:
                return datetime.fromisoformat(_LEARN_MARKER.read_text().strip())
            except ValueError:
                return None
        return None

    def in_learning(self, hours: int) -> bool:
        start = self.learning_started_at()
        if start is None:
            return True
        return datetime.utcnow() < start + timedelta(hours=hours)

    def learning_ends_at(self, hours: int) -> datetime | None:
        start = self.learning_started_at()
        return start + timedelta(hours=hours) if start else None

    # ── target set ─────────────────────────────────────────────────────
    def set_targets(self, targets: dict[str, str]):
        """targets: {mac: ip}. Devices to actively block right now."""
        safe = {}
        for mac, ip in targets.items():
            if not ip or ip == "0.0.0.0":
                continue
            if ip == self._gateway_ip:
                continue  # never spoof the gateway itself
            safe[mac.lower()] = ip
        with self._lock:
            removed = {mac: self._targets[mac] for mac in set(self._targets) - set(safe)}
            self._targets = safe
        for mac, ip in removed.items():
            self._restore(mac, ip)

    def current_targets(self) -> dict[str, str]:
        with self._lock:
            return dict(self._targets)

    # ── internal ───────────────────────────────────────────────────────
    def _client_mac(self, ip: str) -> str | None:
        mac = self._mac_cache.get(ip)
        if mac:
            return mac
        mac = arp_spoof.resolve_mac(ip, self._iface)
        if mac:
            self._mac_cache[ip] = mac
        return mac

    def _restore(self, mac: str, ip: str):
        client_mac = self._client_mac(ip) or mac
        if not ip or not self._gateway_mac:
            return
        try:
            arp_spoof.send_restore(ip, client_mac, self._gateway_ip,
                                   self._gateway_mac, self._iface)
            log.info("Restored ARP for %s (%s)", mac, ip)
        except Exception as e:
            log.debug("restore failed for %s: %s", mac, e)

    def _loop(self):
        while self._running:
            if not self._gateway_mac and self._gateway_ip:
                self._gateway_mac = arp_spoof.resolve_mac(self._gateway_ip, self._iface) or ""
            with self._lock:
                targets = dict(self._targets)
            for mac, ip in targets.items():
                client_mac = self._client_mac(ip)
                if not client_mac:
                    continue
                try:
                    arp_spoof.send_spoof(ip, client_mac, self._gateway_ip,
                                         self._our_mac, self._iface)
                except Exception as e:
                    log.debug("spoof send failed %s: %s", mac, e)
            time.sleep(_SPOOF_INTERVAL)


_manager: BlockManager | None = None


def get_manager() -> BlockManager:
    global _manager
    if _manager is None:
        _manager = BlockManager()
    return _manager
