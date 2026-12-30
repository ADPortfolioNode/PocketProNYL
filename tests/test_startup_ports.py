"""PocketPro port-conflict standard for PocketProNYGames startup.

Busy port bumps +1 with plain words, presets are checked, services
never collide, identity is verified before ready, and nothing global
is ever pruned/stopped.
"""
import os
import shutil
import socket
import subprocess

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BASH = shutil.which("bash")


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def run_resolver(env_extra):
    env = {k: v for k, v in os.environ.items()
           if "PORT" not in k}
    env.update(env_extra)
    env["SCRIPT_DIR"] = ROOT
    script = (
        '. "$SCRIPT_DIR/scripts/resolve_host_ports.sh"; '
        'resolve_compose_host_ports && '
        'echo "FE=$FRONTEND_PORT BE=$BACKEND_PORT CH=$CHROMA_PORT"'
    )
    return subprocess.run([BASH, "-c", script], capture_output=True,
                          text=True, env=env, cwd=ROOT, timeout=60)


@pytest.fixture()
def held_port():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen(1)
    yield sock.getsockname()[1]
    sock.close()


@pytest.mark.skipif(not BASH, reason="bash not available")
def test_busy_preset_bumps_plus_one_with_plain_message(held_port):
    result = run_resolver({"FRONTEND_PORT": str(held_port)})
    assert result.returncode == 0, result.stderr
    assert f"FE={held_port + 1}" in result.stdout
    assert "is busy" in result.stderr
    assert "Nothing else was stopped" in result.stderr


@pytest.mark.skipif(not BASH, reason="bash not available")
def test_services_never_collide(held_port):
    # Backend preset equals the frontend's bumped port: it must move.
    result = run_resolver({
        "FRONTEND_PORT": str(held_port),
        "BACKEND_PORT": str(held_port + 1),
    })
    assert result.returncode == 0, result.stderr
    assert f"FE={held_port + 1}" in result.stdout
    assert f"BE={held_port + 2}" in result.stdout


@pytest.mark.skipif(not BASH, reason="bash not available")
def test_invalid_preset_refused_plainly():
    result = run_resolver({"BACKEND_PORT": "not-a-port"})
    assert result.returncode != 0
    assert "not a port number" in result.stderr


def test_no_global_prune_or_foreign_stop():
    for rel in ("start.sh", "reset.sh", "start-windows.ps1",
                "scripts/resolve_host_ports.sh"):
        text = read(rel)
        assert "docker system prune" not in text, rel
        assert "docker rm -f" not in text, rel


def test_down_keeps_saved_data_and_identity_before_ready():
    start = read("start.sh")
    assert "compose_cmd down -v" not in start
    assert "verify_app_identity || {" in start
    # Identity is checked before the ready banner and startup trigger.
    assert start.index("verify_app_identity || {") < \
        start.index("PocketProNYGames is ready")
    assert start.index("verify_app_identity || {") < \
        start.rindex("trigger_startup_init")
    assert "PocketProNYGames" in start
    assert "/api/startup_status" in start


def test_defaults_match_compose():
    resolver = read("scripts/resolve_host_ports.sh")
    compose = read("docker-compose.yml")
    assert "3002" in resolver and "5002" in resolver and "8001" in resolver
    assert "${FRONTEND_PORT:-${FRONTEND_HOST_PORT:-3002}}" in compose
    assert "${BACKEND_PORT:-${BACKEND_HOST_PORT:-5002}}" in compose
    assert "${CHROMA_PORT:-${CHROMA_HOST_PORT:-8001}}" in compose


@pytest.mark.skipif(not BASH, reason="bash not available")
def test_windows_python_stub_is_skipped(tmp_path):
    import stat
    bindir = tmp_path / "bin"
    bindir.mkdir()
    stub = bindir / "python3"
    stub.write_text("#!/bin/sh\nsleep 30\n")
    stub.chmod(stub.stat().st_mode | stat.S_IEXEC)
    (bindir / "python").symlink_to(shutil.which("python3"))
    env = {k: v for k, v in os.environ.items() if "PORT" not in k}
    env["SCRIPT_DIR"] = ROOT
    env["PATH"] = f"{bindir}:{os.environ['PATH']}"
    script = ('. "$SCRIPT_DIR/scripts/resolve_host_ports.sh"; '
              'resolve_compose_host_ports && echo "FE=$FRONTEND_PORT"')
    result = subprocess.run([BASH, "-c", script], capture_output=True,
                            text=True, env=env, cwd=ROOT, timeout=60)
    assert result.returncode == 0, result.stderr
    assert "FE=" in result.stdout


def test_port_standard_shape():
    start = read("start.sh")
    resolver = read("scripts/resolve_host_ports.sh")
    assert '"0.0.0.0"' in resolver and '"127.0.0.1"' in resolver and '"::1"' in resolver
    assert "for cand in py python python3" in resolver
    assert "nyg_run_bounded" in start and "nyg_run_bounded" in resolver
    # Build separate + re-resolve after build (already), now compose-up
    # +1 retry on port-allocated for every staged service.
    assert "port is already allocated" in start
    for svc in ("chroma", "backend", "frontend"):
        assert f"compose_up_retry {svc}" in start


def test_network_wifi_primary_local_second():
    # Deo 2026-12-30 next-touch: WiFi network link primary, compose
    # ports bare (bind 0.0.0.0), identity-probed 127.0.0.1 second,
    # never localhost as a printed link.
    compose = read("docker-compose.yml")
    for svc in ("${BACKEND_PORT:-${BACKEND_HOST_PORT:-5002}}:5000",
                "${FRONTEND_PORT:-${FRONTEND_HOST_PORT:-3002}}:80",
                "${CHROMA_PORT:-${CHROMA_HOST_PORT:-8001}}:8000"):
        assert f'"{svc}"' in compose
        assert f'"127.0.0.1:{svc}"' not in compose
    start = read("start.sh")
    assert "nyg_print_links" in start
    assert "[step" in start  # verbose start, standard 7
    assert "http://localhost" not in start
    link = read("scripts/network_link.sh")
    assert link.index("Network link (share via WiFi)") < \
        link.index("Local link (this computer only)")
    assert "LAN_IP" in link and "not available" in link
    assert "PocketProNYGames</title>" in link  # identity-probed
    assert 'host="0.0.0.0"' in read("backend/main.py")
