"""production_test.ps1 must grade the NYL stack, not fallback ports.

Regression: the production test looked for pocketpro_nyl_* containers
while docker-compose.yml creates pocketpro_nygames_* containers, so
every port lookup fell back to .env ports and the suite graded
whatever else answered there (2026-11-09 and 2026-12-02 runs). The
test script's container names and port precedence must stay aligned
with the compose file and start.sh's resolver exports.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _compose_container_names():
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    return sorted(set(re.findall(r"container_name:\s*(\S+)", compose)))


def test_production_test_targets_compose_containers():
    script = (ROOT / "production_test.ps1").read_text(encoding="utf-8")
    names = _compose_container_names()
    assert names, "docker-compose.yml should name its containers"
    for name in names:
        assert name in script, f"production_test.ps1 never checks {name}"
    assert "pocketpro_nyl_frontend" not in script
    assert "pocketpro_nyl_backend" not in script
    assert "pocketpro_nyl_chroma" not in script


def test_production_test_prefers_resolved_ports_over_dotenv():
    script = (ROOT / "production_test.ps1").read_text(encoding="utf-8")
    assert "GetEnvironmentVariable" in script
    assert 'Get-HostPortSetting "FRONTEND_HOST_PORT"' in script
    assert 'Get-HostPortSetting "BACKEND_HOST_PORT"' in script
    assert 'Get-HostPortSetting "CHROMA_HOST_PORT"' in script


def test_start_sh_fallback_container_name_matches_compose():
    start = (ROOT / "start.sh").read_text(encoding="utf-8")
    assert 'pocketpro_nygames_${svc_name}' in start
    assert 'pocketpro_nyl_${svc_name}' not in start
