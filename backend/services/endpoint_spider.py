"""Recursive spider over PocketProNYGames' remote API endpoints.

Next-touch standard (Deo 2027-01-01): children can be parents.
Every node is path-addressed and can itself be expanded:

    ""                       root: every configured game + catalog
    "take5"                  a game (child of root, parent of datasets)
    "take5/dg63-4siq"        a Socrata dataset (parent of its forms)
    "take5/dg63-4siq/rows"   one endpoint form (leaf, open by hand)
    "catalog"                Socrata catalog search (leaf, open by hand)

The spider never fetches remote data and never invents any: nodes and
counts come only from the configured DATASET_ENDPOINTS registry, and
each leaf carries its real URL as ``open_by_hand`` for a human (or the
existing ingest fetch) to open. Dataset forms (rows download exactly
as configured, view metadata, pageable resource) are the same Socrata
URL forms the ingest code already uses (see services/socrata_fetch).
Cycle and depth guards bound every walk; counts are dynamic.
"""
import os
import re
from urllib.parse import urlparse

MAX_DEPTH = 4
_VIEW_RE = re.compile(r"^/api/views/([a-z0-9]{4}-[a-z0-9]{4})(?:/rows\.json)?$")


def _dataset_id(url):
    match = _VIEW_RE.match(urlparse(str(url or "")).path or "")
    return match.group(1) if match else None


def _node(path, label, kind, open_by_hand=None, children=None):
    return {
        "path": path,
        "label": label,
        "kind": kind,
        "open_by_hand": open_by_hand,
        "_children": list(children or []),
    }


def build_tree(endpoints=None, titles=None, catalog_url=None):
    """Build the endpoint tree from the configured registry only."""
    if endpoints is None:
        from config import DATASET_ENDPOINTS as endpoints
    if titles is None:
        try:
            from config import GAME_TITLES as titles
        except Exception:
            titles = {}
    catalog_url = catalog_url or os.getenv(
        "SOCRATA_CATALOG_URL", "https://api.us.socrata.com/api/catalog/v1")

    games = []
    for game in sorted(endpoints or {}):
        datasets = []
        seen = set()
        for url in endpoints.get(game) or []:
            dataset_id = _dataset_id(url)
            if dataset_id is None:
                # Unrecognised configured URL: surface it exactly as
                # configured, open by hand; invent no derived forms.
                if url in seen:
                    continue
                seen.add(url)
                datasets.append(_node(
                    f"{game}/endpoint-{len(datasets) + 1}",
                    "Configured endpoint", "endpoint", open_by_hand=url))
                continue
            if dataset_id in seen:
                continue
            seen.add(dataset_id)
            parsed = urlparse(url)
            origin = f"{parsed.scheme}://{parsed.netloc}"
            forms = [
                _node(f"{game}/{dataset_id}/rows", "Rows download (as configured)",
                      "endpoint", open_by_hand=url),
                _node(f"{game}/{dataset_id}/metadata", "Dataset metadata",
                      "endpoint",
                      open_by_hand=f"{origin}/api/views/{dataset_id}"),
                _node(f"{game}/{dataset_id}/resource",
                      "Pageable resource ($limit/$offset)", "endpoint",
                      open_by_hand=f"{origin}/resource/{dataset_id}.json"),
            ]
            datasets.append(_node(
                f"{game}/{dataset_id}", dataset_id, "dataset",
                open_by_hand=f"{origin}/api/views/{dataset_id}",
                children=forms))
        games.append(_node(game, (titles or {}).get(game) or game,
                           "game", children=datasets))
    catalog = _node("catalog", "Socrata catalog search", "endpoint",
                    open_by_hand=catalog_url)
    return _node("", "PocketProNYGames remote endpoints", "root",
                 children=games + [catalog])


def _find(node, path):
    if node["path"] == path:
        return node
    for child in node["_children"]:
        found = _find(child, path)
        if found is not None:
            return found
    return None


def _walk(node, depth, visited):
    """Render one node; children recurse while depth/cycle guards allow."""
    children = node["_children"]
    rendered = {
        "path": node["path"],
        "label": node["label"],
        "kind": node["kind"],
        "open_by_hand": node["open_by_hand"],
        "child_count": len(children),
        "children": [],
    }
    if node["path"] in visited:
        rendered["cycle"] = True
        return rendered
    if depth <= 0:
        if children:
            rendered["truncated"] = True
        return rendered
    visited = visited | {node["path"]}
    rendered["children"] = [_walk(child, depth - 1, visited)
                            for child in children]
    return rendered


def expand(path="", depth=2, endpoints=None, titles=None, catalog_url=None):
    """Expand the node at ``path`` (any child can be a parent).

    Depth is clamped to 1..MAX_DEPTH. Unknown path raises ValueError —
    honest none, never an invented node.
    """
    path = str(path or "").strip("/")
    try:
        depth = int(depth)
    except (TypeError, ValueError):
        depth = 2
    depth = max(1, min(depth, MAX_DEPTH))
    root = build_tree(endpoints=endpoints, titles=titles,
                      catalog_url=catalog_url)
    node = _find(root, path)
    if node is None:
        raise ValueError(f"unknown spider path: {path or '(root)'}")
    result = _walk(node, depth, frozenset())
    result["depth"] = depth
    result["max_depth"] = MAX_DEPTH
    result["note"] = ("Spider reads the configured endpoint registry only; "
                      "it fetches nothing remote. Open open_by_hand URLs "
                      "by hand.")
    return result
