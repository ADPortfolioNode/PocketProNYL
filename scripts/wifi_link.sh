#!/usr/bin/env bash
# PocketProNYGames WiFi phone link helpers, sourced by start.sh.
# Detection is best-effort, bounded and never fatal: no usable address
# means the honest fallback line, never an invented IP. The frontend
# binds 0.0.0.0 so a phone on the same WiFi can open it; the backend
# and Chroma stay on 127.0.0.1 and are reached only through the
# frontend proxy — anyone on the same WiFi who opens the phone link
# can use the app, so trusted networks only.
# POCKETPRONYGAMES_LAN_IP overrides detection when it holds a usable
# address. start.sh exports the detected address under that name so
# the backend (which cannot see the host WiFi address from inside
# Docker) can supply it to the clickable in-app header link.

# Bounded runner: wifi_run_bounded SECONDS LABEL command...
# Returns 124 if the command had to be stopped for taking too long.
wifi_run_bounded() {
  local limit="$1" label="$2"; shift 2
  if command -v timeout >/dev/null 2>&1; then
    timeout "$limit" "$@"
    return $?
  fi
  if command -v gtimeout >/dev/null 2>&1; then
    gtimeout "$limit" "$@"
    return $?
  fi
  "$@" &
  local pid=$! waited=0
  while kill -0 "$pid" 2>/dev/null; do
    if [ "$waited" -ge "$limit" ]; then
      kill "$pid" 2>/dev/null || true
      sleep 1
      kill -9 "$pid" 2>/dev/null || true
      wait "$pid" 2>/dev/null || true
      return 124
    fi
    sleep 1; waited=$((waited + 1))
  done
  wait "$pid"
  return $?
}

lan_ip_usable() {
    local ip="$1" o o1 o2 o3 o4 rest
    case "$ip" in
        *[!0-9.]*|'') return 1 ;;
    esac
    o1="${ip%%.*}"; rest="${ip#*.}"
    [ "$rest" != "$ip" ] || return 1
    o2="${rest%%.*}"; rest="${rest#*.}"
    o3="${rest%%.*}"; o4="${rest#*.}"
    case "$o4" in *.*|'') return 1 ;; esac
    for o in "$o1" "$o2" "$o3" "$o4"; do
        case "$o" in ''|*[!0-9]*) return 1 ;; esac
        [ "$((10#$o))" -le 255 ] || return 1
    done
    o1=$((10#$o1)); o2=$((10#$o2))
    [ "$o1" -eq 0 ] && return 1                 # 0.x.x.x unspecified
    [ "$o1" -eq 127 ] && return 1               # loopback
    [ "$o1" -ge 224 ] && return 1               # multicast / reserved / broadcast
    [ "$o1" -eq 169 ] && [ "$o2" -eq 254 ] && return 1   # APIPA link-local
    [ "$o1" -eq 100 ] && [ "$o2" -ge 64 ] && [ "$o2" -le 127 ] && return 1  # CGNAT / Tailscale
    [ "$o1" -eq 192 ] && [ "$o2" -eq 0 ] && return 1     # 192.0.x special-use
    return 0
}

# Score a candidate so the real WiFi/Ethernet address wins over a stray
# one: private ranges first (192.168 > 10 > 172.16-31), WiFi-named
# adapters over Ethernet over unnamed. Echoes -1 for unusable/virtual.
lan_ip_score() {
    local ip="$1" adapter="${2:-}" score=10 o1 o2
    lan_ip_usable "$ip" || { echo -1; return 0; }
    case "$adapter" in
        *virtual*|*vmware*|*virtualbox*|*hyper-v*|*vethernet*|*docker*|*wsl*|\
        *loopback*|*bluetooth*|*tunnel*|*tailscale*|*zerotier*|*hamachi*|\
        *pseudo*|*teredo*|*isatap*|*vpn*|*veth*|*virbr*|*br-*|*tun*|*tap*|*wg*)
            echo -1; return 0 ;;
    esac
    o1="${ip%%.*}"; o2="${ip#*.}"; o2="${o2%%.*}"
    o1=$((10#$o1)); o2=$((10#$o2))
    if [ "$o1" -eq 192 ] && [ "$o2" -eq 168 ]; then score=100;
    elif [ "$o1" -eq 10 ]; then score=90;
    elif [ "$o1" -eq 172 ] && [ "$o2" -ge 16 ] && [ "$o2" -le 31 ]; then score=80; fi
    case "$adapter" in
        *wi-fi*|*wifi*|*wireless*|*wlan*) score=$((score + 30)) ;;
        *ethernet*|*eth*|*en0*|*en1*) score=$((score + 20)) ;;
    esac
    echo "$score"
}

# stdin: whitespace-separated addresses (hostname -I, ipconfig getifaddr,
# PowerShell plain list). Echoes the best usable one, or nothing.
pick_lan_ip_from_list() {
    local best="" best_score=-1 tok score
    for tok in $(cat); do
        tok="$(printf '%s' "$tok" | tr -d ',;()[]')"
        score="$(lan_ip_score "$tok" "")"
        if [ "$score" -gt "$best_score" ]; then best="$tok"; best_score="$score"; fi
    done
    [ "$best_score" -ge 0 ] && printf '%s\n' "$best"
    return 0
}

# stdin: "adapter alias|192.168.1.42" lines (PowerShell Get-NetIPAddress).
parse_alias_ip_list() {
    local best="" best_score=-1 line alias ip score
    while IFS= read -r line; do
        case "$line" in *'|'*) ;; *) continue ;; esac
        alias="$(printf '%s' "${line%%|*}" | tr '[:upper:]' '[:lower:]')"
        ip="$(printf '%s' "${line##*|}" | tr -d ' \r')"
        score="$(lan_ip_score "$ip" "$alias")"
        if [ "$score" -gt "$best_score" ]; then best="$ip"; best_score="$score"; fi
    done
    [ "$best_score" -ge 0 ] && printf '%s\n' "$best"
    return 0
}

# stdin: Windows `ipconfig` output. Adapter headers name the interface;
# the IPv4 line under each header is its address. Virtual adapters and
# APIPA/loopback addresses are skipped, WiFi wins over Ethernet.
parse_ipconfig_lan_ip() {
    local best="" best_score=-1 line lower adapter="" ip score
    while IFS= read -r line; do
        lower="$(printf '%s' "$line" | tr '[:upper:]' '[:lower:]' | tr -d '\r')"
        case "$lower" in
            *adapter*:)
                case "$line" in ' '*|$'\t'*) ;; *) adapter="$lower" ;; esac
                continue ;;
        esac
        case "$lower" in
            *ipv4*address*:*|*ip\ address*:*)
                ip="${lower##*:}"
                ip="$(printf '%s' "$ip" | tr -d ' ()preferred')"
                score="$(lan_ip_score "$ip" "$adapter")"
                if [ "$score" -gt "$best_score" ]; then best="$ip"; best_score="$score"; fi
                ;;
        esac
    done
    [ "$best_score" -ge 0 ] && printf '%s\n' "$best"
    return 0
}

# stdin: Linux `ip route get ...` output; the address after "src" is the
# one the default route actually uses — the right LAN address.
parse_ip_route_lan_ip() {
    local tok prev=""
    for tok in $(cat); do
        if [ "$prev" = "src" ]; then
            if lan_ip_usable "$tok"; then printf '%s\n' "$tok"; fi
            return 0
        fi
        prev="$tok"
    done
    return 0
}

# stdin: Linux `ip -4 -o addr show scope global` output. The device name
# rides on each line, so docker0/veth/bridge addresses can be skipped.
parse_ip_addr_lan_ip() {
    local best="" best_score=-1 line dev ip score
    while IFS= read -r line; do
        dev="$(printf '%s' "$line" | awk '{print $2}')"
        ip="$(printf '%s' "$line" | awk '{for (i=1;i<=NF;i++) if ($i=="inet") {print $(i+1); exit}}')"
        ip="${ip%%/*}"
        [ -n "$ip" ] || continue
        score="$(lan_ip_score "$ip" "$(printf '%s' "$dev" | tr '[:upper:]' '[:lower:]')")"
        if [ "$score" -gt "$best_score" ]; then best="$ip"; best_score="$score"; fi
    done
    [ "$best_score" -ge 0 ] && printf '%s\n' "$best"
    return 0
}


# Echo this computer's LAN address, or nothing when none is found.
# Cross-platform: Windows Git Bash (PowerShell, then ipconfig), macOS
# (ipconfig getifaddr en0/en1), Linux (ip route src, then hostname -I).
detect_lan_ip() {
    local ip="" os iface
    if [ -n "${POCKETPRONYGAMES_LAN_IP:-}" ] && lan_ip_usable "${POCKETPRONYGAMES_LAN_IP}"; then
        printf '%s\n' "${POCKETPRONYGAMES_LAN_IP}"; return 0
    fi
    os="$(uname -s 2>/dev/null || echo unknown)"
    case "$os" in
        MINGW*|MSYS*|CYGWIN*)
            if command -v powershell.exe >/dev/null 2>&1; then
                ip="$(wifi_run_bounded 10 "finding your WiFi address" powershell.exe -NoProfile -NonInteractive -Command \
                    "Get-NetIPAddress -AddressFamily IPv4 | Where-Object { \$_.IPAddress -notlike '169.254.*' -and \$_.IPAddress -ne '127.0.0.1' } | ForEach-Object { \$_.InterfaceAlias + '|' + \$_.IPAddress }" \
                    2>/dev/null | parse_alias_ip_list || true)"
                [ -n "$ip" ] && { printf '%s\n' "$ip"; return 0; }
            fi
            if command -v ipconfig.exe >/dev/null 2>&1; then
                ip="$(wifi_run_bounded 10 "finding your WiFi address" ipconfig.exe 2>/dev/null | parse_ipconfig_lan_ip || true)"
                [ -n "$ip" ] && { printf '%s\n' "$ip"; return 0; }
            fi
            if command -v ipconfig >/dev/null 2>&1; then
                ip="$(wifi_run_bounded 10 "finding your WiFi address" ipconfig 2>/dev/null | parse_ipconfig_lan_ip || true)"
                [ -n "$ip" ] && { printf '%s\n' "$ip"; return 0; }
            fi
            ;;
        Darwin)
            for iface in en0 en1 en2; do
                ip="$(wifi_run_bounded 5 "finding your WiFi address" ipconfig getifaddr "$iface" 2>/dev/null | pick_lan_ip_from_list || true)"
                [ -n "$ip" ] && { printf '%s\n' "$ip"; return 0; }
            done
            ;;
        Linux)
            if command -v ip >/dev/null 2>&1; then
                ip="$(wifi_run_bounded 5 "finding your WiFi address" ip route get 1.1.1.1 2>/dev/null | parse_ip_route_lan_ip || true)"
                [ -n "$ip" ] && { printf '%s\n' "$ip"; return 0; }
                ip="$(wifi_run_bounded 5 "finding your WiFi address" ip -4 -o addr show scope global 2>/dev/null | parse_ip_addr_lan_ip || true)"
                [ -n "$ip" ] && { printf '%s\n' "$ip"; return 0; }
            fi
            if command -v hostname >/dev/null 2>&1; then
                ip="$(wifi_run_bounded 5 "finding your WiFi address" hostname -I 2>/dev/null | pick_lan_ip_from_list || true)"
                [ -n "$ip" ] && { printf '%s\n' "$ip"; return 0; }
            fi
            ;;
        *)
            if command -v hostname >/dev/null 2>&1; then
                ip="$(wifi_run_bounded 5 "finding your WiFi address" hostname -I 2>/dev/null | pick_lan_ip_from_list || true)"
                [ -n "$ip" ] && { printf '%s\n' "$ip"; return 0; }
            fi
            ;;
    esac
    return 0
}


# Print the phone lines for a resolved frontend port. $1 = port,
# $2 = optional indent. Uses $LAN_IP when start.sh already detected
# it; otherwise detects now. Never fatal.
print_wifi_link() {
    local port="$1" indent="${2:-  }" ip="${LAN_IP:-}"
    if [ -z "$ip" ]; then
        ip="$(detect_lan_ip || true)"
    fi
    if [ -n "$ip" ]; then
        echo "${indent}Open on your phone (same WiFi): http://${ip}:${port}"
        echo "${indent}Anyone on the same WiFi can open that link too — only use it on a network you trust."
    else
        echo "${indent}Open on your phone (same WiFi): could not find your WiFi address — use the localhost link on this computer"
    fi
    return 0
}
