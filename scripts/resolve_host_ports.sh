#!/usr/bin/env bash
# Resolve Docker Compose host ports for PocketProNYGames.
#
# PocketPro port standard:
# - Every candidate port is bind-tested on wildcard + 127.0.0.1 + ::1
#   (we actually try to listen on it),
#   never guessed from a process listing alone.
# - A busy port bumps +1 to the next free port, with a plain message.
#   Nothing else is ever stopped to free a port.
# - Preset ports (FRONTEND_PORT / BACKEND_PORT / CHROMA_PORT and the
#   legacy *_HOST_PORT names) are checked the same way: a busy preset
#   bumps +1 instead of sailing into a Docker bind failure.
# - Chosen ports are reserved for the rest of the run, so the frontend,
#   backend, and Chroma can never land on each other's port.
# - If a port cannot be tested at all, we say so plainly and stop
#   instead of pretending it is free.

# Space-separated list of ports already chosen in this run.
RESERVED_HOST_PORTS=""
NYG_PYTHON=""; NYG_PYTHON_CHECKED=""

# Bounded runner: nyg_run_bounded SECONDS command... (124 = timed out).
# Shell functions take the background path (timeout cannot run them).
nyg_run_bounded() {
    local limit="$1"; shift
    if [ "$(type -t "$1" 2>/dev/null)" != "function" ]; then
        if command -v timeout >/dev/null 2>&1; then timeout "$limit" "$@"; return $?; fi
        if command -v gtimeout >/dev/null 2>&1; then gtimeout "$limit" "$@"; return $?; fi
    fi
    "$@" & local pid=$! waited=0
    while kill -0 "$pid" 2>/dev/null; do
        if [ "$waited" -ge "$limit" ]; then
            kill "$pid" 2>/dev/null; sleep 2; kill -9 "$pid" 2>/dev/null
            wait "$pid" 2>/dev/null; return 124
        fi
        sleep 1; waited=$((waited + 1))
    done
    wait "$pid"; return $?
}

# Proven Python only: on Windows Git Bash "python3" can be the Microsoft
# Store stub (hangs/opens Store). Try py, python, python3; each must pass
# a bounded real run. Cached for the whole start.
nyg_python() {
    if [ -n "$NYG_PYTHON_CHECKED" ]; then printf '%s' "$NYG_PYTHON"; return 0; fi
    NYG_PYTHON_CHECKED=1
    local cand
    for cand in py python python3; do
        if command -v "$cand" >/dev/null 2>&1 && \
           nyg_run_bounded 5 "$cand" -c "pass" >/dev/null 2>&1; then
            NYG_PYTHON="$cand"; break
        fi
    done
    printf '%s' "$NYG_PYTHON"
}

port_is_reserved() {
    case " ${RESERVED_HOST_PORTS} " in
        *" $1 "*) return 0 ;;
        *) return 1 ;;
    esac
}

reserve_host_port() {
    RESERVED_HOST_PORTS="${RESERVED_HOST_PORTS} $1"
}

valid_port_number() {
    case "$1" in
        ''|*[!0-9]*) return 1 ;;
    esac
    [ "$1" -ge 1 ] && [ "$1" -le 65535 ]
}

# Bind test: actually try to listen on the port.
# Returns 0 = busy (something already listens), 1 = free,
# 2 = could not test on this machine.
bind_test_port() {
    local port="$1"
    local py
    py="$(nyg_python)"

    if [ -n "${py}" ]; then
        # Exit 0 = we could bind (free), 1 = bind refused (busy).
        # Any other exit means the test itself failed -> unknown.
        local rc=0
        nyg_run_bounded 5 "${py}" -c '
import socket, sys
port = int(sys.argv[1])
for family, host in ((socket.AF_INET, "0.0.0.0"),
                     (socket.AF_INET, "127.0.0.1"),
                     (socket.AF_INET6, "::1")):
    sock = socket.socket(family, socket.SOCK_STREAM)
    try:
        sock.bind((host, port))
    except OSError as e:
        # IPv6 simply unavailable is not a holder.
        if family == socket.AF_INET6 and getattr(e, "errno", None) in (97, 99, 10047, 10049):
            continue
        sys.exit(1)
    finally:
        sock.close()
sys.exit(0)
' "${port}" >/dev/null 2>&1 || rc=$?
        case "${rc}" in
            0) return 1 ;;
            1) return 0 ;;
            *) return 2 ;;
        esac
    fi

    case "$(uname -s 2>/dev/null || echo unknown)" in
        MINGW*|MSYS*|CYGWIN*)
            if command -v powershell.exe >/dev/null 2>&1; then
                # TcpListener bind test: exit 0 = free, 1 = busy.
                local rc=0
                nyg_run_bounded 10 powershell.exe -NoProfile -NonInteractive -Command \
                    "try { foreach (\$a in @('0.0.0.0','127.0.0.1')) { \$l=[Net.Sockets.TcpListener]::new([Net.IPAddress]::Parse(\$a),${port}); \$l.Start(); \$l.Stop() }; exit 0 } catch { exit 1 }" \
                    >/dev/null 2>&1 || rc=$?
                case "${rc}" in
                    0) return 1 ;;
                    1) return 0 ;;
                    *) return 2 ;;
                esac
            fi
            ;;
    esac

    if command -v ss >/dev/null 2>&1; then
        if nyg_run_bounded 5 ss -ltn 2>/dev/null | grep -qE ":${port}[[:space:]]"; then
            return 0
        fi
        return 1
    fi

    if command -v netstat >/dev/null 2>&1; then
        if nyg_run_bounded 5 netstat -ltn 2>/dev/null | grep -qE ":${port}[[:space:]]"; then
            return 0
        fi
        return 1
    fi

    return 2
}

# Returns 0 = busy/reserved, 1 = free, 2 = could not test.
host_port_in_use() {
    local port="$1"

    if port_is_reserved "${port}"; then
        return 0
    fi

    if command -v docker >/dev/null 2>&1; then
        # A created-but-not-running container still holds its published
        # port mapping, and Docker refuses the bind even though nothing
        # listens yet. `docker ps -a` covers running containers too.
        if nyg_run_bounded 10 docker ps -a --format '{{.Ports}}' 2>/dev/null | grep -qE ":${port}->"; then
            return 0
        fi
    fi

    bind_test_port "${port}"
    return $?
}

# Echo the first free port at or after $1 (skipping reserved ports).
# Returns 1 if none in range, 2 if ports cannot be tested here.
find_free_host_port() {
    local preferred="$1"
    local max_tries="${2:-20}"
    local port="${preferred}"
    local tries=0
    local rc

    while [ "${tries}" -lt "${max_tries}" ] && [ "${port}" -le 65535 ]; do
        host_port_in_use "${port}"
        rc=$?
        if [ "${rc}" -eq 1 ]; then
            echo "${port}"
            return 0
        fi
        if [ "${rc}" -eq 2 ]; then
            return 2
        fi
        port=$((port + 1))
        tries=$((tries + 1))
    done

    return 1
}

# resolve_one_host_port <plain name> <default> <var name> [more var names...]
# The first set variable among the names is the preset (matching
# docker-compose.yml precedence); the chosen port is exported under
# every name so compose always uses the checked port.
resolve_one_host_port() {
    local plain_name="$1"
    local preferred="$2"
    shift 2
    local var_name
    local preset=""

    for var_name in "$@"; do
        if [ -n "${!var_name:-}" ]; then
            preset="${!var_name}"
            break
        fi
        # docker compose also reads presets from .env, so check there too:
        # a busy .env preset must bump, not sail into a bind failure.
        preset=$(resolve_host_port "${var_name}" "" 2>/dev/null || true)
        if [ -n "${preset}" ]; then
            break
        fi
    done

    if [ -n "${preset}" ]; then
        if ! valid_port_number "${preset}"; then
            echo "PocketProNYGames could not start: the ${plain_name} port you set ('${preset}') is not a port number between 1 and 65535. Fix it or unset it, then run ./start.sh again." >&2
            return 1
        fi
        preferred="${preset}"
    fi

    local free_port
    local rc=0
    free_port=$(find_free_host_port "${preferred}" 20) || rc=$?
    if [ "${rc}" -eq 2 ]; then
        echo "PocketProNYGames could not start: it could not check whether port ${preferred} is free on this computer, so it will not guess. Install Python or check the port yourself, then run ./start.sh again." >&2
        return 1
    fi
    if [ "${rc}" -ne 0 ] || [ -z "${free_port}" ]; then
        echo "PocketProNYGames could not start: ports ${preferred} and the next 19 are all busy, so there is no free ${plain_name} port nearby. Nothing else was stopped. Close something using those ports, then run ./start.sh again." >&2
        return 1
    fi

    if [ "${free_port}" != "${preferred}" ]; then
        echo "Port ${preferred} is busy — another app is using it, so PocketProNYGames will use ${free_port} for the ${plain_name} instead. Nothing else was stopped." >&2
    fi

    reserve_host_port "${free_port}"
    for var_name in "$@"; do
        export "${var_name}=${free_port}"
    done
    return 0
}

resolve_compose_host_ports() {
    # Fresh reservation list each resolve: the re-check right before
    # services start re-validates every port from scratch.
    RESERVED_HOST_PORTS=""
    # Defaults match docker-compose.yml and .env.example.
    resolve_one_host_port "web page" 3002 FRONTEND_PORT FRONTEND_HOST_PORT || return 1
    resolve_one_host_port "app data" 5002 BACKEND_PORT BACKEND_HOST_PORT || return 1
    resolve_one_host_port "saved data" 8001 CHROMA_PORT CHROMA_HOST_PORT || return 1
    return 0
}

resolve_host_port() {
    local var_name="$1"
    local preferred="${2:-}"
    local value="${!var_name:-}"

    if [ -n "${value}" ]; then
        echo "${value}"
        return 0
    fi

    local env_file="${SCRIPT_DIR:-.}/.env"
    if [ -f "${env_file}" ]; then
        while IFS= read -r line; do
            case "${line}" in
                "${var_name}="*)
                    value="${line#*=}"
                    value="${value%\"}"
                    value="${value#\"}"
                    value="${value%\'}"
                    value="${value#\'}"
                    echo "${value}"
                    return 0
                    ;;
            esac
        done < "${env_file}"
    fi

    if [ -n "${preferred}" ]; then
        echo "${preferred}"
        return 0
    fi

    return 1
}
