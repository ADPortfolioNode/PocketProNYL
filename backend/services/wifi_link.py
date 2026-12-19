"""WiFi phone link: this computer's LAN address, for the in-app header link.

start.sh detects the host LAN address (Windows/macOS/Linux) and passes it
in as POCKETPRONYGAMES_LAN_IP — that always wins, because inside Docker the
backend can only see its container address, never the host's WiFi one.
Native runs without the env var fall back to socket detection here.
Loopback/APIPA/CGNAT are never the phone address; when nothing usable is
found the answer is None and the UI says so plainly — never invented.
"""
from __future__ import annotations

import os
import socket


def lan_ip_usable(ip: str) -> bool:
    parts = ip.split(".")
    if len(parts) != 4 or not all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
        return False
    o1, o2 = int(parts[0]), int(parts[1])
    if o1 in (0, 127) or o1 >= 224:  # unspecified / loopback / multicast+
        return False
    if (o1, o2) == (169, 254):  # APIPA link-local
        return False
    if o1 == 100 and 64 <= o2 <= 127:  # CGNAT / Tailscale
        return False
    if (o1, o2) == (192, 0):  # special-use
        return False
    return True


def _score(ip: str) -> int:
    if not lan_ip_usable(ip):
        return -1
    o1, o2 = (int(p) for p in ip.split(".")[:2])
    if (o1, o2) == (192, 168):
        return 100
    if o1 == 10:
        return 90
    if o1 == 172 and 16 <= o2 <= 31:
        return 80
    return 10


def pick_lan_ip(candidates) -> str | None:
    best, best_score = None, -1
    for ip in candidates:
        score = _score(str(ip).strip())
        if score > best_score:
            best, best_score = str(ip).strip(), score
    return best if best_score >= 0 else None


def _socket_candidates() -> list[str]:
    found: list[str] = []
    try:  # address the default route uses; UDP connect sends nothing
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            found.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            found.append(info[4][0])
    except OSError:
        pass
    return found


def detect_lan_ip() -> str | None:
    override = os.getenv("POCKETPRONYGAMES_LAN_IP", "").strip()
    if override and lan_ip_usable(override):
        return override
    if os.path.exists("/.dockerenv"):
        # Container address is not the host's WiFi address; start.sh
        # supplies the real one via the env var above. Honest None here.
        return None
    return pick_lan_ip(_socket_candidates())
