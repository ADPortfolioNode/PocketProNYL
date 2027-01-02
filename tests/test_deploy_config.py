"""Deploy-config guards: dynamic WiFi fix (SBA PR #42 pattern).

Private-LAN origin always same-origin /api ignoring baked/stale API
URL/backend_host; prod nginx answers on the LAN IP (server_name _)
with no-store index.html so a rebuild cannot serve a stale bundle.
"""
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def test_nginx_answers_on_lan_ip_and_never_caches_index():
    nginx = read("frontend/nginx.conf")
    assert "server_name _;" in nginx
    index_block = nginx.split("location = /index.html", 1)[1]
    assert "no-store" in index_block.split("}", 1)[0]
    # same-origin /api is proxied to the backend container
    assert "location /api/" in nginx and "backend:5000" in nginx


def test_private_lan_origin_ignores_baked_api_url():
    api_base = read("frontend/src/utils/apiBase.js")
    assert "192\\.168\\." in api_base and "172\\.(1[6-9]" in api_base
    # LAN guard runs before the baked env is ever read
    assert api_base.index("isPrivateLanHostname(hostname)") < \
        api_base.index("process.env.REACT_APP_API_BASE")
    # backend_host is never read as an override
    assert "URLSearchParams" not in api_base
    assert "location.search" not in api_base


def test_no_baked_api_url_in_compose_or_docker_context():
    compose = read("docker-compose.yml")
    assert 'REACT_APP_API_BASE: ""' in compose
    dockerignore = read("frontend/.dockerignore")
    assert ".env*" in dockerignore.splitlines()
