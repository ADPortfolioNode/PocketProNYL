#!/usr/bin/env bash
# PocketProNYGames network (WiFi) link — Deo 2026-12-30 next-touch:
# links are for the network, shared via WiFi. The network link is
# PRIMARY (printed first); the identity-probed 127.0.0.1 link is
# second, never "localhost" (Windows can resolve it to ::1 where a
# foreign app answers). No LAN address = plain not-available first,
# never a fake link. Detection is bounded and never fatal.

# Echo a private LAN IPv4 address, or nothing. LAN_IP (or the
# app-specific POCKETPRONYGAMES_LAN_IP) override wins. Windows:
# PowerShell Get-NetIPAddress, then ipconfig. macOS: ipconfig
# getifaddr. Linux/other: routing-table source / hostname addresses
# via proven Python. Loopback, link-local (169.254), CGNAT
# (100.64/10) and virtual adapters are ignored; WiFi beats Ethernet.
nyg_lan_ip() {
    if [ -n "${LAN_IP:-}" ]; then printf '%s' "${LAN_IP}"; return 0; fi
    if [ -n "${POCKETPRONYGAMES_LAN_IP:-}" ]; then
        printf '%s' "${POCKETPRONYGAMES_LAN_IP}"; return 0
    fi
    case "$(uname -s 2>/dev/null || echo unknown)" in
        MINGW*|MSYS*|CYGWIN*)
            if command -v powershell.exe >/dev/null 2>&1; then
                local ip
                ip=$(nyg_run_bounded 10 powershell.exe -NoProfile -NonInteractive -Command \
                    "Get-NetIPAddress -AddressFamily IPv4 | Where-Object { \$_.IPAddress -notlike '127.*' -and \$_.IPAddress -notlike '169.254.*' -and \$_.InterfaceAlias -notmatch 'vEthernet|Virtual|VMware|VirtualBox|WSL|Hyper-V|Tailscale|Loopback' } | Sort-Object @{Expression={ if (\$_.InterfaceAlias -match 'Wi-?Fi|Wireless') {0} else {1} }} | Select-Object -First 1 -ExpandProperty IPAddress" \
                    2>/dev/null | tr -d '\r\n ')
                if [ -n "${ip}" ]; then printf '%s' "${ip}"; return 0; fi
            fi
            if command -v ipconfig.exe >/dev/null 2>&1; then
                nyg_run_bounded 10 ipconfig.exe 2>/dev/null \
                    | grep -i "IPv4" | grep -oE "([0-9]{1,3}\.){3}[0-9]{1,3}" \
                    | grep -vE "^(127\.|169\.254\.)" | head -n 1 | tr -d '\r\n '
                return 0
            fi
            ;;
        Darwin)
            local iface ip
            for iface in en0 en1 en2; do
                ip=$(nyg_run_bounded 5 ipconfig getifaddr "${iface}" 2>/dev/null || true)
                if [ -n "${ip}" ]; then printf '%s' "${ip}"; return 0; fi
            done
            ;;
    esac
    local py
    py="$(nyg_python)"
    [ -n "${py}" ] || return 0
    nyg_run_bounded 5 "${py}" - <<'PYEOF'
import socket
cands = []
try:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.connect(("8.8.8.8", 80)); cands.append(s.getsockname()[0]); s.close()
except OSError:
    pass
try:
    cands += socket.gethostbyname_ex(socket.gethostname())[2]
except OSError:
    pass
def score(ip):
    p = ip.split(".")
    if len(p) != 4 or not all(x.isdigit() for x in p):
        return -1
    a, b = int(p[0]), int(p[1])
    if a == 192 and b == 168:
        return 3
    if a == 10:
        return 2
    if a == 172 and 16 <= b <= 31:
        return 1
    return -1
best = max(cands, key=score, default="")
if score(best) > 0:
    print(best, end="")
PYEOF
}

# Print ready links: network WiFi PRIMARY/first (identity-probed on
# the LAN address, honest firewall status), local 127.0.0.1 second.
# $1 = frontend port.
nyg_print_links() {
    local port="$1" ip body
    ip="$(nyg_lan_ip)"
    if [ -n "${ip}" ]; then
        body=$(curl -s --max-time 5 "http://${ip}:${port}/" 2>/dev/null || true)
        if printf '%s' "${body}" | grep -q '<title>PocketProNYGames</title>'; then
            echo "  Network link (share via WiFi): http://${ip}:${port}  (verified answering as PocketProNYGames)"
        else
            echo "  Network link (share via WiFi): http://${ip}:${port}  (if it does not open on another device, allow Windows Firewall access for Docker/Python, then try again)"
        fi
        echo "  Anyone on the same WiFi can open that link too — only use it on a network you trust."
    else
        echo "  Network link (share via WiFi): not available (no LAN address found; the local link below still works on this computer)"
    fi
    echo "  Local link (this computer only): http://127.0.0.1:${port}"
}
