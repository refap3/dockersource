"""HTML e-mail alert for a new / blocked device, with action links.

Sent to the single admin address configured under notifications.smtp. The
action links point at the Tailscale base_url and carry signed tokens, so the
admin can allow or authorise the device straight from the e-mail without
opening the dashboard.
"""
import asyncio
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from app.models import Device
from app.web.links import action_url, ACTIONS

_BTN = (
    "display:inline-block;margin:4px 6px;padding:10px 16px;border-radius:6px;"
    "font-family:sans-serif;font-size:14px;text-decoration:none;"
)
_COLORS = {
    "allow_1h": "#3b82f6",
    "allow_today": "#6366f1",
    "authorize": "#22c55e",
    "keep": "#ef4444",
}


def _html(device: Device) -> str:
    label = device.name or device.hostname or device.mac
    rows = [
        ("MAC", device.mac),
        ("IP", device.ip or "—"),
        ("Vendor", device.vendor or "—"),
        ("Hardware", device.hw_guess or "—"),
        ("OS", f"{device.os_guess or '—'} ({device.fp_confidence}% conf.)"),
        ("Category", device.category or "—"),
        ("First seen", device.first_seen.isoformat() if device.first_seen else "—"),
    ]
    table = "".join(
        f"<tr><td style='padding:4px 12px 4px 0;color:#64748b'>{k}</td>"
        f"<td style='padding:4px 0;font-family:monospace'>{v}</td></tr>"
        for k, v in rows
    )
    buttons = "".join(
        f"<a href='{action_url(device.mac, act)}' "
        f"style='{_BTN}background:{_COLORS[act]};color:#fff'>{ACTIONS[act][0]}</a>"
        for act in ("allow_1h", "allow_today", "authorize", "keep")
    )
    return f"""\
<div style="font-family:sans-serif;max-width:560px">
  <h2 style="color:#0f172a">New device on your network</h2>
  <p style="font-size:16px"><strong>{label}</strong> joined and is
     <strong style="color:#ef4444">blocked</strong> because it is not on the whitelist.</p>
  <table style="border-collapse:collapse;font-size:14px">{table}</table>
  <p style="margin-top:18px">{buttons}</p>
  <p style="color:#94a3b8;font-size:12px;margin-top:16px">
     Links work over Tailscale and expire. Opening one does not require a login.</p>
</div>"""


def _send_sync(subject: str, html: str, cfg: dict):
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = cfg["from_addr"]
    msg["To"] = cfg["to_addr"]
    msg.attach(MIMEText("New blocked device — open in an HTML mail client.", "plain"))
    msg.attach(MIMEText(html, "html"))
    with smtplib.SMTP(cfg["host"], int(cfg["port"])) as s:
        s.starttls()
        s.login(cfg["username"], cfg["password"])
        s.sendmail(cfg["from_addr"], [cfg["to_addr"]], msg.as_string())


async def send_new_device_alert(device: Device, cfg: dict):
    label = device.name or device.hostname or device.mac
    subject = f"New device blocked: {label}"
    html = _html(device)
    await asyncio.to_thread(_send_sync, subject, html, cfg)
