"""Recursive endpoint spider (Deo 2027-01-01): children can be parents,
path-addressed, cycle+depth guards, dynamic counts, open-by-hand,
no invented data. Counts derive from the registry, never literals
for the real config."""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "backend"))

from config import DATASET_ENDPOINTS  # noqa: E402
from services.endpoint_spider import (  # noqa: E402
    MAX_DEPTH, _node, _walk, expand)

FAKE = {
    "alpha": ["https://data.ny.gov/api/views/aaaa-1111/rows.json?accessType=DOWNLOAD"],
    "beta": [
        "https://data.ny.gov/api/views/bbbb-2222/rows.json?accessType=DOWNLOAD",
        "https://data.ny.gov/api/views/aaaa-1111/rows.json?accessType=DOWNLOAD",
        "https://example.invalid/custom-feed",
    ],
}


def test_root_counts_are_dynamic_from_registry():
    root = expand("", depth=1, endpoints=FAKE, titles={})
    # every configured game + catalog, counted from the registry itself
    assert root["child_count"] == len(FAKE) + 1
    assert {c["path"] for c in root["children"]} == set(FAKE) | {"catalog"}
    real = expand("", depth=1)
    assert real["child_count"] == len(DATASET_ENDPOINTS) + 1


def test_child_can_be_parent_path_addressed():
    game = expand("beta", depth=1, endpoints=FAKE, titles={})
    assert game["kind"] == "game"
    assert game["child_count"] == len(FAKE["beta"])
    dataset = expand("beta/aaaa-1111", depth=1, endpoints=FAKE, titles={})
    assert dataset["kind"] == "dataset"
    forms = {c["path"]: c for c in dataset["children"]}
    assert set(forms) == {"beta/aaaa-1111/rows", "beta/aaaa-1111/metadata",
                          "beta/aaaa-1111/resource"}
    # rows form is the configured URL exactly; nothing invented
    assert forms["beta/aaaa-1111/rows"]["open_by_hand"] == FAKE["beta"][1]
    leaf = expand("beta/aaaa-1111/resource", endpoints=FAKE, titles={})
    assert leaf["child_count"] == 0
    assert leaf["open_by_hand"].endswith("/resource/aaaa-1111.json")


def test_unrecognised_configured_url_surfaced_exactly():
    game = expand("beta", depth=2, endpoints=FAKE, titles={})
    urls = [c["open_by_hand"] for c in game["children"]]
    assert "https://example.invalid/custom-feed" in urls


def test_depth_guard_clamps_and_truncates():
    deep = expand("", depth=99, endpoints=FAKE, titles={})
    assert deep["depth"] == MAX_DEPTH
    shallow = expand("", depth=1, endpoints=FAKE, titles={})
    game = next(c for c in shallow["children"] if c["path"] == "alpha")
    assert game["truncated"] is True and game["children"] == []
    assert game["child_count"] == len(FAKE["alpha"])


def test_cycle_guard():
    a = _node("a", "A", "game")
    b = _node("b", "B", "dataset", children=[a])
    a["_children"] = [b]
    rendered = _walk(a, MAX_DEPTH, frozenset())
    inner_a = rendered["children"][0]["children"][0]
    assert inner_a["cycle"] is True and inner_a["children"] == []


def test_unknown_path_is_honest_none():
    try:
        expand("nope/not-real", endpoints=FAKE, titles={})
    except ValueError as exc:
        assert "unknown spider path" in str(exc)
    else:
        raise AssertionError("unknown path must not invent a node")


def test_route_registered():
    with open(os.path.join(ROOT, "backend", "main.py"), encoding="utf-8") as fh:
        main = fh.read()
    assert "spider" in main and "include_router(spider.router)" in main
    with open(os.path.join(ROOT, "backend", "routes", "spider.py"),
              encoding="utf-8") as fh:
        assert '"/api/spider"' in fh.read()
