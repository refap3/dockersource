"""Best-effort hardware / OS fingerprinting from passive signals.

Signals, cheapest first:
  - vendor OUI (already looked up for the catalog)
  - hostname hints
  - DHCP vendor class (option 60) and parameter request list (option 55)
An optional single `nmap -O` pass can refine the OS guess for a new device
but is not required and is never run against known devices.
"""
from __future__ import annotations

# DHCP option-60 vendor class identifier → (hw, os)
VENDOR_CLASS_HINTS: list[tuple[str, tuple[str, str]]] = [
    ("android-dhcp", ("Android phone/tablet", "Android")),
    ("msft 5.0", ("PC", "Windows")),
    ("msft", ("PC", "Windows")),
    ("dhcpcd", ("Linux device", "Linux")),
    ("udhcp", ("Embedded Linux", "Linux")),
    ("ubnt", ("Ubiquiti device", "Linux")),
]

# hostname substring → (hw, os)
HOST_HINTS: list[tuple[str, tuple[str, str]]] = [
    ("iphone", ("iPhone", "iOS")),
    ("ipad", ("iPad", "iPadOS")),
    ("macbook", ("MacBook", "macOS")),
    ("imac", ("iMac", "macOS")),
    ("macmini", ("Mac mini", "macOS")),
    ("appletv", ("Apple TV", "tvOS")),
    ("android", ("Android phone/tablet", "Android")),
    ("galaxy", ("Samsung Galaxy", "Android")),
    ("pixel", ("Google Pixel", "Android")),
    ("raspberrypi", ("Raspberry Pi", "Linux")),
    ("ubuntu", ("PC", "Linux (Ubuntu)")),
    ("windows", ("PC", "Windows")),
    ("desktop-", ("PC", "Windows")),
    ("synology", ("Synology NAS", "DSM (Linux)")),
    ("roku", ("Roku", "Roku OS")),
    ("firetv", ("Fire TV", "Fire OS")),
    ("chromecast", ("Chromecast", "Google Cast")),
]

# vendor OUI substring → (hw, os) when hostname gives nothing
VENDOR_HINTS: list[tuple[str, tuple[str, str]]] = [
    ("apple", ("Apple device", "Apple OS")),
    ("samsung", ("Samsung device", "Android")),
    ("google", ("Google device", "Android/Cast")),
    ("raspberry", ("Raspberry Pi", "Linux")),
    ("synology", ("Synology NAS", "DSM (Linux)")),
    ("espressif", ("ESP IoT module", "RTOS")),
    ("shelly", ("Shelly IoT", "RTOS")),
    ("intel", ("PC", "")),
    ("dell", ("Dell PC", "")),
    ("lenovo", ("Lenovo PC", "")),
    ("tp-link", ("TP-Link router/AP", "Linux")),
    ("ubiquiti", ("Ubiquiti device", "Linux")),
    ("avm", ("FRITZ!Box", "FRITZ!OS")),
]


def fingerprint(vendor: str, hostname: str | None,
                dhcp_vendor_class: str = "", dhcp_opt55: str = "") -> dict:
    hw = os = ""
    conf = 0
    h = (hostname or "").lower().replace("-", "").replace("_", "").replace(" ", "")
    v = (vendor or "").lower()
    vc = (dhcp_vendor_class or "").lower()

    # DHCP vendor class is the strongest passive signal.
    for key, (hw_, os_) in VENDOR_CLASS_HINTS:
        if key in vc:
            hw, os, conf = hw_, os_, 80
            break

    # Hostname refines / overrides.
    for key, (hw_, os_) in HOST_HINTS:
        if key in h:
            hw, os = hw_, os_
            conf = max(conf, 70)
            break

    # Vendor fills any gaps.
    if not hw or not os:
        for key, (hw_, os_) in VENDOR_HINTS:
            if key in v:
                hw = hw or hw_
                os = os or os_
                conf = max(conf, 40)
                break

    if not hw:
        hw = "unknown"
    if not os:
        os = "unknown"
    return {"hw_guess": hw, "os_guess": os, "fp_confidence": conf}
